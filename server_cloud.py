"""
Dedicated 24/7 Cloud Server Entrypoint for Tencent Cloud (CVM / Lighthouse / Docker).
Runs purely headless with zero Windows GUI dependencies (no pywebview / pystray / winotify).

Usage:
    python server_cloud.py
    KHORGOS_PORT=18620 KHORGOS_ACCESS_KEY=mysecret python server_cloud.py
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys

# Activate cloud server mode BEFORE importing app modules
os.environ.setdefault("KHORGOS_CLOUD_MODE", "1")
os.environ.setdefault("KHORGOS_EDITION", "cn")

import uvicorn

from app import config
from app.database import Database
from app.engine import MonitorEngine
from app.notifier import DesktopNotifier
from app.server import create_app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("khorgos.cloud")

    parser = argparse.ArgumentParser(description="霍尔果斯口岸国际物流监测中心 · 腾讯云服务端")
    parser.add_argument(
        "--edition",
        choices=["cn", "global"],
        default=os.environ.get("KHORGOS_EDITION", "cn"),
        help="采集版本：cn（推荐，100%国内免代理直连）或 global（全球多语种）",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("KHORGOS_HOST", "0.0.0.0"),
        help="监听地址（默认 0.0.0.0）",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("KHORGOS_PORT", os.environ.get("PORT", "18620"))),
        help="监听端口（默认 18620）",
    )
    args = parser.parse_args()

    config.set_edition(args.edition)
    db = Database(config.DB_PATH)
    notifier = DesktopNotifier()
    engine = MonitorEngine(db, notifier)
    engine.start()

    fastapi_app = create_app(engine)

    def _handle_exit(*_args):
        logger.info("Stopping Khorgos Cloud Monitor Engine...")
        engine.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _handle_exit)
    signal.signal(signal.SIGINT, _handle_exit)

    ak = config.get_access_key()
    logger.info(
        "============================================================\n"
        "  霍尔果斯口岸国际物流实时监测中心 · 腾讯云服务端 v%s\n"
        "  Edition : %s | DataDir : %s\n"
        "  Listen  : http://%s:%d\n"
        "  Mobile  : http://%s:%d/mobile\n"
        "  Auth    : %s\n"
        "============================================================",
        config.APP_VERSION,
        config.EDITION,
        config.DATA_DIR,
        args.host,
        args.port,
        args.host,
        args.port,
        f"已开启管理密钥 (公开只读={'是' if config.is_public_readonly() else '否'})" if ak else "开放模式（未设置 KHORGOS_ACCESS_KEY）",
    )

    try:
        uvicorn.run(
            fastapi_app,
            host=args.host,
            port=args.port,
            log_level="info",
            proxy_headers=True,
            forwarded_allow_ips="*",
        )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
