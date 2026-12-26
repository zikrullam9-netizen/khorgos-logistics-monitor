from __future__ import annotations

import logging
import os
import socket
import threading
import time
import webbrowser

import pystray
import requests
import uvicorn
import webview

from . import config
from .config import DEFAULT_HOST, DEFAULT_PORT, EXPORT_DIR
from .database import Database
from .engine import MonitorEngine
from .notifier import DesktopNotifier, create_app_icon_image
from .server import create_app

logger = logging.getLogger(__name__)


def find_available_port(preferred: int = DEFAULT_PORT, host: str = DEFAULT_HOST) -> int:
    for port in [preferred, 0]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return preferred


def get_edition_preferred_port() -> int:
    # CN edition uses 18620, Global edition uses 18621 so both can coexist cleanly
    return DEFAULT_PORT if config.EDITION == "cn" else DEFAULT_PORT + 1


def try_wake_existing_instance(host: str = DEFAULT_HOST) -> bool:
    """Single-instance guard: if this edition is already running, restore its window & exit cleanly."""
    port = get_edition_preferred_port()
    try:
        sess = requests.Session()
        sess.trust_env = False
        r = sess.post(
            f"http://{host}:{port}/api/window/show",
            json={"edition": config.EDITION},
            timeout=1.5,
        )
        if r.status_code == 200 and (r.json() or {}).get("ok"):
            return True
    except Exception:
        pass
    return False


class DesktopController:
    """Manages local FastAPI server, PyWebView desktop window, and Windows system tray."""

    def __init__(self, host: str = DEFAULT_HOST, port: int | None = None) -> None:
        self.host = host
        self.port = port or find_available_port(get_edition_preferred_port(), host)
        self.url = f"http://{self.host}:{self.port}"

        self.db = Database()
        self.notifier = DesktopNotifier()
        self.engine = MonitorEngine(self.db, self.notifier)
        self.fastapi_app = create_app(self.engine, on_show_window=self.show_window)

        self._uvicorn_server: uvicorn.Server | None = None
        self._server_thread: threading.Thread | None = None
        self._window = None
        self._tray: pystray.Icon | None = None
        self._quitting = False
        self._tray_hint_shown = False

        self.engine.set_badge_callback(self._update_tray_badge)
        self.notifier.set_tray_fallback(self._tray_balloon_fallback)

    def _start_server(self) -> None:
        # In China Domestic Edition, bind 0.0.0.0 so phone WeChat & Mini Program on same LAN can scan & connect
        bind_host = "0.0.0.0" if config.EDITION == "cn" else self.host
        config_uv = uvicorn.Config(
            self.fastapi_app,
            host=bind_host,
            port=self.port,
            log_level="warning",
            access_log=False,
        )
        self._uvicorn_server = uvicorn.Server(config_uv)
        self._server_thread = threading.Thread(
            target=self._uvicorn_server.run,
            name="KhorgosHTTPServer",
            daemon=True,
        )
        self._server_thread.start()

        # Wait until local server socket accepts connections
        deadline = time.time() + 10.0
        while time.time() < deadline:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex((self.host, self.port)) == 0:
                    return
            time.sleep(0.1)

    def _tray_balloon_fallback(self, title: str, message: str) -> None:
        if self._tray:
            try:
                self._tray.notify(message, title)
            except Exception:
                pass

    def _update_tray_badge(self, unread_count: int) -> None:
        if not self._tray:
            return
        try:
            self._tray.icon = create_app_icon_image(64, alert_badge=unread_count > 0)
            short = config.get_app_short_name()
            self._tray.title = (
                f"{short}（{unread_count} 条未读预警）"
                if unread_count > 0
                else f"{short} - 实时监测中"
            )
        except Exception:
            pass

    # ---------- Window & Tray Actions ----------
    def show_window(self, *_args) -> None:
        if self._window:
            try:
                self._window.show()
                self._window.restore()
            except Exception:
                pass

    def hide_window(self, *_args) -> None:
        if self._window:
            try:
                self._window.hide()
            except Exception:
                pass

    def _on_window_closing(self) -> bool:
        if self._quitting:
            return True
        settings = self.db.get_settings()
        if settings.get("minimize_to_tray", True):
            self.hide_window()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.notifier.notify(
                    title=config.get_app_short_name(),
                    message="窗口已最小化至系统托盘，后台持续监测霍尔果斯口岸物流动态。双击托盘图标可随时恢复。",
                    severity="info",
                    sound=False,
                )
            return False
        self.quit_app()
        return True

    def _action_refresh(self, *_args) -> None:
        self.engine.trigger_refresh_async(reason="tray_manual")

    def _action_toggle_pause(self, *_args) -> None:
        paused = self.engine.toggle_pause()
        self.notifier.notify(
            title=config.get_app_short_name(),
            message="自动轮询已暂停" if paused else "自动轮询已恢复运行",
            severity="info",
            sound=False,
        )

    def _action_export_brief(self, *_args) -> None:
        fname, _ = self.engine.build_markdown_brief()
        self.notifier.notify(
            title="已导出霍尔果斯口岸汇总简报",
            message=f"文件已保存至 exports/{fname}",
            severity="info",
            sound=False,
        )
        try:
            os.startfile(str(EXPORT_DIR))
        except Exception:
            pass

    def _action_open_browser(self, *_args) -> None:
        webbrowser.open(self.url)

    def _action_test_alert(self, *_args) -> None:
        self.notifier.notify(
            title="【测试提醒】霍尔果斯口岸物流监测中心",
            message="系统托盘与桌面弹窗通知运行正常！",
            severity="medium",
            sound=True,
        )

    def quit_app(self, *_args) -> None:
        if self._quitting:
            return
        self._quitting = True
        try:
            self.engine.stop()
        except Exception:
            pass
        if self._tray:
            try:
                self._tray.stop()
            except Exception:
                pass
        if self._window:
            try:
                self._window.destroy()
            except Exception:
                pass
        if self._uvicorn_server:
            self._uvicorn_server.should_exit = True

    def _start_tray(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("打开监控大屏", self.show_window, default=True),
            pystray.MenuItem("立即刷新全部数据", self._action_refresh),
            pystray.MenuItem(
                lambda _item: "恢复自动轮询" if self.engine.paused else "暂停自动轮询",
                self._action_toggle_pause,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("导出今日汇总简报", self._action_export_brief),
            pystray.MenuItem("在浏览器中打开", self._action_open_browser),
            pystray.MenuItem("测试桌面弹窗提醒", self._action_test_alert),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出程序", self.quit_app),
        )
        self._tray = pystray.Icon(
            f"khorgos_logistics_monitor_{config.EDITION}",
            create_app_icon_image(64, alert_badge=self.db.unread_alert_count() > 0),
            f"{config.get_app_short_name()} - 实时监测中",
            menu,
        )
        threading.Thread(target=self._tray.run, name="KhorgosSystemTray", daemon=True).start()

    # ---------- Run Modes ----------
    def run_desktop(self) -> None:
        self._start_server()
        self.engine.start()
        self._start_tray()

        self._window = webview.create_window(
            title=config.get_app_name(),
            url=self.url,
            width=1380,
            height=860,
            min_size=(1060, 680),
            background_color="#f4f6f9",
            text_select=True,
        )
        self._window.events.closing += self._on_window_closing

        try:
            webview.start(gui="edgechromium", debug=False)
        finally:
            self.quit_app()

    def run_web(self, open_browser: bool = True) -> None:
        self._start_server()
        self.engine.start()
        print(f"[{config.get_app_name()}] 服务已启动：{self.url}")
        if open_browser:
            webbrowser.open(self.url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            self.quit_app()
