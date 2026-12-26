from __future__ import annotations

import argparse
import logging
import os

from app import config


def run_cli(forced_edition: str | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    parser = argparse.ArgumentParser(description="霍尔果斯口岸国际物流实时监测中心")
    parser.add_argument(
        "--edition",
        choices=["global", "cn"],
        default=forced_edition or os.environ.get("KHORGOS_EDITION", "cn"),
        help="运行版本：global（全球版）或 cn（中国国内特供版）",
    )
    parser.add_argument("--web", action="store_true", help="仅以本地 Web 服务模式启动并打开浏览器")
    parser.add_argument("--headless", action="store_true", help="无界面后台服务模式（不打开浏览器/桌面窗口）")
    parser.add_argument("--port", type=int, default=None, help="指定监听端口（默认自动分配）")
    args = parser.parse_args()

    config.set_edition(forced_edition or args.edition)

    from app.desktop import DesktopController, try_wake_existing_instance

    # Single-instance guard in desktop mode: restore existing tray window instead of launching a duplicate
    if not args.headless and not args.web and not args.port:
        if try_wake_existing_instance():
            return

    preferred_port = args.port or (18621 if config.EDITION == "global" else 18620)
    controller = DesktopController(port=preferred_port)
    if args.headless:
        controller.run_web(open_browser=False)
    elif args.web:
        controller.run_web(open_browser=True)
    else:
        controller.run_desktop()


if __name__ == "__main__":
    run_cli()
