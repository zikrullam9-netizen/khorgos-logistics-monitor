from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .config import STATIC_DIR
from .engine import MonitorEngine


class SettingsPatch(BaseModel):
    poll_interval_minutes: int | None = None
    desktop_notifications: bool | None = None
    minimize_to_tray: bool | None = None
    alert_on_slot_release: bool | None = None
    alert_on_weather_risk: bool | None = None
    alert_on_keyword_hit: bool | None = None
    fx_alert_threshold_pct: float | None = None
    commodity_alert_threshold_pct: float | None = None
    alert_keywords: list[str] | None = None
    custom_rss_urls: list[str] | None = None
    sound_enabled: bool | None = None


class NoteCreate(BaseModel):
    content: str
    author: str = "一线调度"
    tag: str = "现场通报"


class CustomPriceCreate(BaseModel):
    name: str
    direction: str = "export"
    category: str = "general"
    price: float
    currency: str = "CNY"
    unit: str = "元/吨"
    terms: str = "DAP 霍尔果斯"
    note: str = ""


class RailShipmentCreate(BaseModel):
    container_no: str
    route_name: str
    cargo_desc: str = ""
    stage: str = "已发运"
    eta: str = ""
    note: str = ""


class RailShipmentStagePatch(BaseModel):
    stage: str


def create_app(engine: MonitorEngine) -> FastAPI:
    app = FastAPI(title=config.get_app_name(), version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def index():
        return FileResponse(str(STATIC_DIR / "index.html"))

    @app.get("/api/overview")
    async def api_overview():
        return JSONResponse(engine.get_overview())

    @app.get("/api/news")
    async def api_news(
        category: str = Query("all"),
        q: str = Query(""),
        important_only: bool = Query(False),
        limit: int = Query(100, ge=1, le=300),
    ):
        items = engine.db.list_news(
            category=category,
            keyword=q.strip() or None,
            important_only=important_only,
            limit=limit,
        )
        return {"items": items, "counts": engine.db.get_news_counts()}

    @app.post("/api/refresh")
    async def api_refresh():
        engine.trigger_refresh_async(reason="manual")
        return {"ok": True, "status": engine.get_runtime_status()}

    @app.post("/api/polling/toggle")
    async def api_toggle_polling():
        paused = engine.toggle_pause()
        return {"paused": paused, "status": engine.get_runtime_status()}

    @app.get("/api/alerts")
    async def api_alerts(limit: int = 50):
        return {
            "alerts": engine.db.list_alerts(limit=limit),
            "unread": engine.db.unread_alert_count(),
        }

    @app.post("/api/alerts/read")
    async def api_alerts_read(alert_id: int | None = None):
        engine.db.mark_alerts_read(alert_id)
        engine._notify_badge()
        engine.broadcast("status", engine.get_runtime_status())
        return {"ok": True, "unread": engine.db.unread_alert_count()}

    @app.post("/api/alerts/test")
    async def api_alerts_test():
        ok = engine.notifier.notify(
            title="【测试提醒】霍尔果斯口岸物流监测中心",
            message="桌面弹窗与系统托盘通知工作正常！放号变动、极端天气与突发公告将实时弹出提醒。",
            severity="medium",
            sound=bool(engine.db.get_settings().get("sound_enabled", True)),
        )
        return {"ok": ok}

    @app.get("/api/settings")
    async def api_get_settings():
        return engine.db.get_settings()

    @app.put("/api/settings")
    async def api_update_settings(patch: SettingsPatch):
        data = {k: v for k, v in patch.model_dump().items() if v is not None}
        updated = engine.db.update_settings(data)
        engine._wake_event.set()
        engine.broadcast("settings_updated", updated)
        return updated

    @app.get("/api/notes")
    async def api_list_notes():
        return {"notes": engine.db.list_notes(limit=50)}

    @app.post("/api/notes")
    async def api_add_note(body: NoteCreate):
        if not body.content.strip():
            return JSONResponse({"error": "内容不能为空"}, status_code=400)
        note = engine.db.add_note(body.content, body.author, body.tag)
        engine.broadcast("note_added", note)
        return note

    @app.delete("/api/notes/{note_id}")
    async def api_delete_note(note_id: int):
        engine.db.delete_note(note_id)
        engine.broadcast("note_deleted", {"id": note_id})
        return {"ok": True}

    @app.get("/api/commodities")
    async def api_commodities():
        return {
            "commodities": engine.db.get_latest_commodities(),
            "custom_prices": engine.db.list_custom_prices(),
        }

    @app.post("/api/custom-prices")
    async def api_add_custom_price(body: CustomPriceCreate):
        if not body.name.strip():
            return JSONResponse({"error": "商品名称不能为空"}, status_code=400)
        item = engine.db.add_custom_price(
            name=body.name,
            direction=body.direction,
            category=body.category,
            price=body.price,
            currency=body.currency,
            unit=body.unit,
            terms=body.terms,
            note=body.note,
        )
        engine.broadcast("custom_price_updated", item)
        return item

    @app.delete("/api/custom-prices/{item_id}")
    async def api_delete_custom_price(item_id: int):
        engine.db.delete_custom_price(item_id)
        engine.broadcast("custom_price_updated", {"deleted_id": item_id})
        return {"ok": True}

    @app.get("/api/export/commodities-csv")
    async def api_export_commodities_csv():
        fname, content = engine.build_commodities_csv()
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"
        }
        return PlainTextResponse(content, media_type="text/csv; charset=utf-8", headers=headers)

    @app.get("/api/railway")
    async def api_railway():
        return {
            "railway": engine.db.get_latest_railway(),
            "shipments": engine.db.list_rail_shipments(),
        }

    @app.post("/api/rail-shipments")
    async def api_add_rail_shipment(body: RailShipmentCreate):
        if not body.container_no.strip():
            return JSONResponse({"error": "箱号/运单号不能为空"}, status_code=400)
        item = engine.db.add_rail_shipment(
            container_no=body.container_no,
            route_name=body.route_name,
            cargo_desc=body.cargo_desc,
            stage=body.stage,
            eta=body.eta,
            note=body.note,
        )
        engine.broadcast("rail_shipment_updated", item)
        return item

    @app.patch("/api/rail-shipments/{item_id}")
    async def api_patch_rail_shipment(item_id: int, body: RailShipmentStagePatch):
        engine.db.update_rail_shipment_stage(item_id, body.stage)
        engine.broadcast("rail_shipment_updated", {"id": item_id, "stage": body.stage})
        return {"ok": True}

    @app.delete("/api/rail-shipments/{item_id}")
    async def api_delete_rail_shipment(item_id: int):
        engine.db.delete_rail_shipment(item_id)
        engine.broadcast("rail_shipment_updated", {"deleted_id": item_id})
        return {"ok": True}

    @app.get("/api/export/markdown")
    async def api_export_markdown():
        fname, content = engine.build_markdown_brief()
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"
        }
        return PlainTextResponse(content, media_type="text/markdown; charset=utf-8", headers=headers)

    @app.get("/api/export/csv")
    async def api_export_csv():
        fname, content = engine.build_news_csv()
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"
        }
        return PlainTextResponse(content, media_type="text/csv; charset=utf-8", headers=headers)

    @app.get("/api/stream")
    async def api_stream(request: Request):
        loop = asyncio.get_running_loop()
        q = engine.subscribe(loop)

        async def event_gen():
            try:
                # Initial hello with status
                init_payload = json.dumps(
                    {"type": "connected", "data": engine.get_runtime_status()},
                    ensure_ascii=False,
                )
                yield f"data: {init_payload}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=20.0)
                        yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                engine.unsubscribe(q)

        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app
