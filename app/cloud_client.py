"""
Dedicated Windows Desktop Cloud Client Controller for Tencent Cloud Server Edition.
Launches a clean native PyWebView window + System Tray that connects directly to the user's
Tencent Cloud server (24/7 shared dashboard, orders, quotes, alerts & mobile link).
"""
from __future__ import annotations

import json
import logging
import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pystray
import requests
import uvicorn
import webview
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import config
from .notifier import create_app_icon_image

logger = logging.getLogger(__name__)

CLOUD_CFG_PATH = config.DATA_DIR / "cloud_client.json"


def _normalize_url(raw: str) -> str:
    u = (raw or "").strip().rstrip("/")
    if u and not u.startswith(("http://", "https://")):
        u = "http://" + u
    return u


def load_cloud_config() -> dict[str, Any]:
    default = {"server_url": "", "access_key": "", "auto_connect": True, "recent_servers": []}
    try:
        if CLOUD_CFG_PATH.exists():
            data = json.loads(CLOUD_CFG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {**default, **data}
    except Exception:
        pass
    return default


def save_cloud_config(cfg: dict[str, Any]) -> None:
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        CLOUD_CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("Failed to save cloud_client.json: %s", exc)


def test_remote_server(server_url: str, access_key: str = "") -> dict[str, Any]:
    url = _normalize_url(server_url)
    if not url:
        return {"ok": False, "error": "服务器地址不能为空"}
    hdrs = {"X-Khorgos-Key": access_key.strip()} if access_key.strip() else {}
    t0 = time.time()
    try:
        s = requests.Session()
        s.trust_env = False
        r = s.get(f"{url}/api/health", headers=hdrs, timeout=6)
        ms = int((time.time() - t0) * 1000)
        if r.status_code != 200:
            return {"ok": False, "error": f"服务器返回 HTTP {r.status_code}", "latency_ms": ms}
        health = r.json()
        auth_ok = True
        if health.get("auth_required"):
            if access_key.strip():
                ra = s.post(f"{url}/api/auth/verify", json={"key": access_key.strip()}, timeout=5)
                auth_ok = ra.status_code == 200
            else:
                auth_ok = False
        return {"ok": True, "server_url": url, "latency_ms": ms, "health": health, "auth_ok": auth_ok}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _TestReq(BaseModel):
    server_url: str
    access_key: str = ""


class _ConnectReq(BaseModel):
    server_url: str
    access_key: str = ""
    auto_connect: bool = True


class CloudClientController:
    def __init__(self) -> None:
        self.port = _find_free_port()
        self.launcher_url = f"http://127.0.0.1:{self.port}/"
        self.window = None
        self.tray_icon = None
        self.last_error = ""
        self._server = None
        self._exiting = False

    def _build_target_url(self, server_url: str, access_key: str) -> str:
        base = _normalize_url(server_url)
        params = {"client": "cloud_exe"}
        if access_key.strip():
            params["key"] = access_key.strip()
        return f"{base}/?{urlencode(params)}"

    def _create_launcher_app(self) -> FastAPI:
        app = FastAPI(title="Khorgos Cloud Client Launcher")

        @app.get("/")
        async def launcher_page():
            return FileResponse(str(config.STATIC_DIR / "cloud_launcher.html"))

        @app.get("/local/config")
        async def get_cfg():
            cfg = load_cloud_config()
            return {**cfg, "last_error": self.last_error}

        @app.post("/local/test")
        async def api_test(body: _TestReq):
            return JSONResponse(test_remote_server(body.server_url, body.access_key))

        @app.post("/local/connect")
        async def api_connect(body: _ConnectReq):
            url = _normalize_url(body.server_url)
            cfg = load_cloud_config()
            recents = [u for u in (cfg.get("recent_servers") or []) if u != url]
            recents.insert(0, url)
            cfg.update({
                "server_url": url,
                "access_key": body.access_key.strip(),
                "auto_connect": bool(body.auto_connect),
                "recent_servers": recents[:6],
            })
            save_cloud_config(cfg)
            self.last_error = ""
            return {"ok": True, "target_url": self._build_target_url(url, body.access_key)}

        return app

    def _start_launcher_server(self) -> None:
        app = self._create_launcher_app()
        uv_cfg = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        self._server = uvicorn.Server(uv_cfg)
        t = threading.Thread(target=self._server.run, name="CloudLauncherServer", daemon=True)
        t.start()
        for _ in range(30):
            try:
                s = requests.Session()
                s.trust_env = False
                if s.get(f"{self.launcher_url}local/config", timeout=0.5).status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)

    def _show_window(self) -> None:
        if self.window:
            try:
                self.window.show()
                self.window.restore()
            except Exception:
                pass

    def _open_switcher(self) -> None:
        self._show_window()
        if self.window:
            try:
                self.window.load_url(self.launcher_url)
            except Exception:
                pass

    def _open_in_browser(self) -> None:
        cfg = load_cloud_config()
        url = cfg.get("server_url") or self.launcher_url
        webbrowser.open(url)

    def _quit_app(self) -> None:
        self._exiting = True
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        if self._server:
            self._server.should_exit = True
        if self.window:
            try:
                self.window.destroy()
            except Exception:
                pass

    def _start_tray(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("打开云端工作台", lambda icon, item: self._show_window(), default=True),
            pystray.MenuItem("切换 / 配置腾讯云服务器", lambda icon, item: self._open_switcher()),
            pystray.MenuItem("在浏览器中打开云端看板", lambda icon, item: self._open_in_browser()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("彻底退出", lambda icon, item: self._quit_app()),
        )
        self.tray_icon = pystray.Icon(
            "khorgos_cloud_client",
            create_app_icon_image(64, alert_badge=False),
            "霍尔果斯物流监控 · 云端接入版",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, name="CloudClientTray", daemon=True).start()

    def run(self) -> None:
        self._start_launcher_server()
        self._start_tray()

        cfg = load_cloud_config()
        initial_url = self.launcher_url
        if cfg.get("auto_connect") and cfg.get("server_url"):
            chk = test_remote_server(cfg["server_url"], cfg.get("access_key", ""))
            if chk.get("ok"):
                initial_url = self._build_target_url(chk["server_url"], cfg.get("access_key", ""))
            else:
                self.last_error = chk.get("error") or "连接超时"

        self.window = webview.create_window(
            title="霍尔果斯口岸国际物流监测中心 · 腾讯云端接入版",
            url=initial_url,
            width=1420,
            height=900,
            min_size=(1060, 700),
            resizable=True,
        )

        def _on_closing():
            if self._exiting:
                return True
            try:
                self.window.hide()
                return False
            except Exception:
                return True

        self.window.events.closing += _on_closing
        webview.start(debug=False)
        self._quit_app()
