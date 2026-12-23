from __future__ import annotations

import pathlib
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import uvicorn
from playwright.sync_api import sync_playwright

from app import config
from app.database import Database
from app.engine import MonitorEngine
from app.notifier import DesktopNotifier
from app.server import create_app

ASSETS = ROOT / "promo" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def start_edition_server(edition: str, port: int):
    config.set_edition(edition)
    db = Database()
    engine = MonitorEngine(db, DesktopNotifier())
    # Ensure snapshot exists in DB; refresh once if missing
    ov = engine.get_overview()
    if not ov.get("queue") or not ov.get("commodities") or not ov.get("railway"):
        engine.refresh_all(reason="promo_capture")
    app = create_app(engine)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    time.sleep(1.5)
    return srv


def capture_all() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)

        # ---- 1. China Domestic Edition (Light Cloud White) ----
        srv_cn = start_edition_server("cn", 18710)
        try:
            ctx = browser.new_context(viewport={"width": 1480, "height": 880}, device_scale_factor=2)
            page = ctx.new_page()
            page.goto("http://127.0.0.1:18710/", wait_until="networkidle")
            page.wait_for_timeout(1200)

            # Shot 1: Overview top (Summary + 4 KPIs + 60-day Queue top)
            page.screenshot(path=str(ASSETS / "01_overview_light.png"))
            print("Saved 01_overview_light.png")

            # Shot 2: Scroll down to Queue Matrix + Weather + FX
            page.evaluate("document.querySelector('.main-scroll').scrollTop = 430")
            page.wait_for_timeout(500)
            page.screenshot(path=str(ASSETS / "02_queue_weather.png"))
            print("Saved 02_queue_weather.png")

            # Shot 3: China-Europe Freight Train tab
            page.click('button[data-tab="railway"]')
            page.wait_for_timeout(700)
            page.evaluate("document.querySelector('.main-scroll').scrollTop = 0")
            page.wait_for_timeout(300)
            page.screenshot(path=str(ASSETS / "03_railway.png"))
            print("Saved 03_railway.png")

            # Shot 4: Import/Export Commodity Prices tab
            page.click('button[data-tab="commodities"]')
            page.wait_for_timeout(700)
            page.evaluate("document.querySelector('.main-scroll').scrollTop = 0")
            page.wait_for_timeout(300)
            page.screenshot(path=str(ASSETS / "04_commodities.png"))
            print("Saved 04_commodities.png")

            # Shot 5: Policy & News tab
            page.click('button[data-tab="news"]')
            page.wait_for_timeout(900)
            page.evaluate("document.querySelector('.main-scroll').scrollTop = 0")
            page.wait_for_timeout(300)
            page.screenshot(path=str(ASSETS / "05_news.png"))
            print("Saved 05_news.png")

            ctx.close()
        finally:
            srv_cn.should_exit = True
            time.sleep(0.5)

        # ---- 2. Global Edition (Dark Charcoal + Multi-Language) ----
        srv_gl = start_edition_server("global", 18711)
        try:
            ctx = browser.new_context(viewport={"width": 1480, "height": 880}, device_scale_factor=2)
            page = ctx.new_page()
            page.goto("http://127.0.0.1:18711/", wait_until="networkidle")
            page.wait_for_timeout(1200)

            # Switch to Warm Charcoal Dark theme + English
            page.click("#btnThemeToggle")
            page.wait_for_timeout(300)
            page.select_option("#langSelect", "en")
            page.wait_for_timeout(600)
            page.screenshot(path=str(ASSETS / "06_global_dark_en.png"))
            print("Saved 06_global_dark_en.png")

            # Switch to Russian on Commodities tab
            page.select_option("#langSelect", "ru")
            page.click('button[data-tab="commodities"]')
            page.wait_for_timeout(600)
            page.screenshot(path=str(ASSETS / "07_global_dark_ru.png"))
            print("Saved 07_global_dark_ru.png")

            ctx.close()
        finally:
            srv_gl.should_exit = True

        browser.close()
    print("ALL 7 ULTRA-HD SCREENSHOTS CAPTURED!")


if __name__ == "__main__":
    capture_all()
