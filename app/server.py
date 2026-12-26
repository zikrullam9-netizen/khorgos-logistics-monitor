from __future__ import annotations

import asyncio
import json
import time
from typing import Any
from urllib.parse import quote

import requests as _requests
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .analytics import (
    CARGO_TYPES,
    CUSTOMS_CHECKLISTS,
    DESTINATIONS,
    KHORGOS_HS_CODES,
    MULTILANG_PHRASES,
    ORDER_STAGES,
    TAX_PRESETS,
    build_printable_report_html,
    build_quote_document_html,
    calculate_container_load,
    calculate_landed_cost,
    compare_road_vs_rail,
    compute_quote_totals,
    get_autostart_enabled,
    get_upcoming_holidays,
    set_autostart_enabled,
    validate_iso6346_container,
)
from .config import STATIC_DIR
from .engine import MonitorEngine
from .wechat import (
    OFFICIAL_MINI_PROGRAMS,
    build_executive_summary,
    build_mobile_wechat_html,
    build_mobile_wechat_markdown,
    fetch_watched_accounts_updates,
    fetch_wechat_article_by_url,
    generate_qr_base64,
    get_lan_ip,
    send_wechat_push,
)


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
    wechat_push_enabled: bool | None = None
    wechat_mp_appid: str | None = None
    wechat_mp_appsecret: str | None = None
    wechat_mp_template_id: str | None = None
    wechat_mp_openid: str | None = None
    wechat_pushplus_token: str | None = None
    wechat_wxpusher_token: str | None = None
    wechat_wxpusher_uid: str | None = None
    wechat_serverchan_key: str | None = None
    wechat_wecom_webhook: str | None = None
    wechat_watched_accounts: list[str] | None = None
    wechat_daily_schedule_enabled: bool | None = None
    wechat_daily_times: list[str] | None = None
    db_retention_days: int | None = None
    miniprogram_api_key: str | None = None


class LogisticsCompareReq(BaseModel):
    dest_key: str = "almaty"
    cargo_type: str = "40hq"
    weight_tons: float = 20.0
    cargo_value_cny: float = 300000.0


class AutostartPatch(BaseModel):
    enabled: bool


class PruneReq(BaseModel):
    retention_days: int = 90


class WatchRuleCreate(BaseModel):
    rule_type: str
    target: str
    operator: str = ">="
    threshold: float
    extra: str = ""
    label: str = ""


class WatchRuleToggle(BaseModel):
    enabled: bool


class LandedCostReq(BaseModel):
    preset_key: str = "export_kz_general"
    goods_value_cny: float = 200000.0
    freight_cny: float = 18000.0
    insurance_cny: float = 500.0
    broker_fee_cny: float = 3500.0
    duty_pct: float | None = None
    vat_pct: float | None = None
    margin_pct: float = 12.0
    quantity_tons: float = 20.0


class ContactCreate(BaseModel):
    name: str
    role: str = "跨境车队"
    port_focus: str = "霍尔果斯"
    phone: str = ""
    im_handle: str = ""
    note: str = ""


class LoadCalcReq(BaseModel):
    box_l_cm: float = 60.0
    box_w_cm: float = 40.0
    box_h_cm: float = 45.0
    box_kg: float = 24.0
    box_count: int = 320


class OrderCreate(BaseModel):
    ref_no: str
    mode: str = "公路整车"
    client_name: str = ""
    cargo_desc: str = ""
    destination: str = "阿拉木图"
    slot_date: str = ""
    eta: str = ""
    stage_idx: int = 0
    freight_cny: float = 0.0
    cost_cny: float = 0.0
    note: str = ""


class OrderStagePatch(BaseModel):
    stage_idx: int | None = None
    eta: str | None = None
    freight_cny: float | None = None
    cost_cny: float | None = None
    note: str | None = None


class QuoteCreate(BaseModel):
    lang: str = "zh_ru"
    seller: str = "霍尔果斯丝路国际物流有限公司"
    buyer: str = ""
    incoterm: str = "DAP 阿拉木图"
    mode: str = "公路整车 (霍尔果斯-努尔饶尔)"
    route: str = "中国霍尔果斯口岸 ➔ 哈萨克斯坦阿拉木图"
    currency: str = "USD"
    valid_days: int = 7
    freight_cny: float = 18000.0
    customs_cny: float = 3500.0
    insurance_cny: float = 500.0
    remarks: str = ""
    items: list[dict[str, Any]] = []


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


class WeChatArticleImport(BaseModel):
    url: str


class WeChatArticleManual(BaseModel):
    account_name: str = "微信公众号"
    title: str
    summary: str = ""
    url: str = ""


class WeChatPushRequest(BaseModel):
    title: str = ""
    content: str = ""
    mode: str = "test"  # "test" | "brief" | "custom"


class AuthVerifyReq(BaseModel):
    key: str = ""


class CloudSyncReq(BaseModel):
    server_url: str
    access_key: str = ""


def _normalize_server_url(raw: str) -> str:
    url = (raw or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url


def create_app(engine: MonitorEngine, on_show_window=None) -> FastAPI:
    started_at = time.time()
    app = FastAPI(title=config.get_app_name(), version=config.APP_VERSION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Optional Team Access Key protection for Cloud Server deployments
    @app.middleware("http")
    async def access_key_guard(request: Request, call_next):
        ak = config.get_access_key()
        if ak:
            path = request.url.path
            method = request.method.upper()
            is_open_path = (
                path in ("/", "/mobile", "/api/health", "/api/auth/verify", "/api/window/show")
                or path.startswith("/static/")
                or path.startswith("/api/tools/")
            )
            if not is_open_path and method != "OPTIONS":
                need_auth = (method != "GET") or (not config.is_public_readonly()) or path == "/api/system/backup"
                if need_auth:
                    provided = (
                        request.headers.get("X-Khorgos-Key", "").strip()
                        or request.query_params.get("key", "").strip()
                        or request.cookies.get("khorgos_key", "").strip()
                    )
                    if provided != ak:
                        return JSONResponse(
                            {"ok": False, "error": "需要输入腾讯云服务端管理密钥 (X-Khorgos-Key)", "auth_required": True},
                            status_code=401,
                        )
        return await call_next(request)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/api/health")
    async def api_health():
        rt = engine.get_runtime_status()
        return {
            "ok": True,
            "app_name": config.get_app_name(),
            "version": config.APP_VERSION,
            "edition": config.EDITION,
            "cloud_mode": config.is_cloud_server(),
            "auth_required": bool(config.get_access_key()),
            "public_readonly": config.is_public_readonly(),
            "uptime_sec": int(time.time() - started_at),
            "last_refresh_at": rt.get("last_refresh_at"),
            "is_refreshing": rt.get("is_refreshing"),
            "db_stats": engine.db.get_db_stats(),
        }

    @app.post("/api/auth/verify")
    async def api_auth_verify(body: AuthVerifyReq):
        ak = config.get_access_key()
        if not ak or body.key.strip() == ak:
            resp = JSONResponse({"ok": True, "auth_required": bool(ak)})
            if ak:
                resp.set_cookie("khorgos_key", ak, max_age=86400 * 30, httponly=False, samesite="lax")
            return resp
        return JSONResponse({"ok": False, "error": "管理密钥不正确，请核对腾讯云服务器 KHORGOS_ACCESS_KEY"}, status_code=401)

    @app.post("/api/cloud/test")
    async def api_cloud_test(body: CloudSyncReq):
        url = _normalize_server_url(body.server_url)
        if not url:
            return JSONResponse({"ok": False, "error": "请填写腾讯云服务器地址（例如 http://你的IP:18620）"}, status_code=400)
        hdrs = {"X-Khorgos-Key": body.access_key.strip()} if body.access_key.strip() else {}
        t0 = time.time()
        try:
            s = _requests.Session()
            s.trust_env = False
            r = s.get(f"{url}/api/health", headers=hdrs, timeout=8)
            ms = int((time.time() - t0) * 1000)
            if r.status_code != 200:
                return JSONResponse({"ok": False, "error": f"服务器返回 HTTP {r.status_code}", "latency_ms": ms}, status_code=502)
            health = r.json()
            auth_ok = True
            if health.get("auth_required") and body.access_key.strip():
                ra = s.post(f"{url}/api/auth/verify", json={"key": body.access_key.strip()}, timeout=6)
                auth_ok = ra.status_code == 200
            return {"ok": True, "server_url": url, "latency_ms": ms, "health": health, "auth_ok": auth_ok}
        except Exception as exc:
            return JSONResponse({"ok": False, "error": f"无法连接服务器：{exc}"}, status_code=502)

    @app.post("/api/cloud/push")
    async def api_cloud_push(body: CloudSyncReq):
        url = _normalize_server_url(body.server_url)
        if not url:
            return JSONResponse({"ok": False, "error": "请填写腾讯云服务器地址"}, status_code=400)
        payload = engine.db.export_personal_backup()
        hdrs = {"X-Khorgos-Key": body.access_key.strip()} if body.access_key.strip() else {}
        try:
            s = _requests.Session()
            s.trust_env = False
            r = s.post(f"{url}/api/system/restore", json=payload, headers=hdrs, timeout=20)
            if r.status_code == 401:
                return JSONResponse({"ok": False, "error": "腾讯云服务端开启了密钥保护，请填写正确的管理密钥"}, status_code=401)
            r.raise_for_status()
            return {"ok": True, "direction": "push", "remote": r.json()}
        except Exception as exc:
            return JSONResponse({"ok": False, "error": f"上传同步失败：{exc}"}, status_code=502)

    @app.post("/api/cloud/pull")
    async def api_cloud_pull(body: CloudSyncReq):
        url = _normalize_server_url(body.server_url)
        if not url:
            return JSONResponse({"ok": False, "error": "请填写腾讯云服务器地址"}, status_code=400)
        hdrs = {"X-Khorgos-Key": body.access_key.strip()} if body.access_key.strip() else {}
        try:
            s = _requests.Session()
            s.trust_env = False
            r = s.get(f"{url}/api/system/backup", headers=hdrs, timeout=20)
            if r.status_code == 401:
                return JSONResponse({"ok": False, "error": "腾讯云服务端开启了密钥保护，请填写正确的管理密钥"}, status_code=401)
            r.raise_for_status()
            data = r.json()
            res = engine.db.import_personal_backup(data)
            engine.broadcast("data_updated", {"reason": "cloud_pull"})
            return {"ok": True, "direction": "pull", "restored": res.get("restored")}
        except Exception as exc:
            return JSONResponse({"ok": False, "error": f"拉取同步失败：{exc}"}, status_code=502)

    @app.get("/")
    async def index():
        return FileResponse(str(STATIC_DIR / "index.html"))

    @app.get("/mobile")
    async def mobile_view():
        return FileResponse(str(STATIC_DIR / "mobile.html"))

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

    # ---------- WeChat Official Account & Mini Program Integration (China Edition) ----------
    def _check_mp_key(request: Request) -> bool:
        expected = (engine.db.get_settings().get("miniprogram_api_key") or "").strip()
        if not expected:
            return True
        got = (request.headers.get("X-API-Key") or request.query_params.get("key") or "").strip()
        return got == expected

    @app.get("/api/wechat/status")
    async def api_wechat_status(request: Request):
        lan_ip = get_lan_ip()
        port = request.url.port or 18620
        base_lan = f"http://{lan_ip}:{port}"
        mobile_url = f"{base_lan}/mobile"
        mp_api_url = f"{base_lan}/api/miniprogram/dashboard"
        settings = engine.db.get_settings()
        return {
            "edition": config.EDITION,
            "lan_ip": lan_ip,
            "port": port,
            "mobile_url": mobile_url,
            "mobile_qr": generate_qr_base64(mobile_url),
            "miniprogram_api_url": mp_api_url,
            "miniprogram_project_dir": str(config.BASE_DIR / "wechat-miniprogram"),
            "official_miniprograms": OFFICIAL_MINI_PROGRAMS,
            "articles": engine.db.list_wechat_articles(limit=40),
            "push_configured": any(
                bool((settings.get(k) or "").strip())
                for k in (
                    "wechat_mp_appid",
                    "wechat_pushplus_token",
                    "wechat_wxpusher_token",
                    "wechat_serverchan_key",
                    "wechat_wecom_webhook",
                )
            ),
        }

    @app.post("/api/wechat/articles/import")
    async def api_wechat_import_article(body: WeChatArticleImport):
        try:
            art = fetch_wechat_article_by_url(body.url)
            saved = engine.db.upsert_wechat_article(art)
            engine.broadcast("wechat_updated", saved)
            return {"ok": True, "article": saved}
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/wechat/articles/manual")
    async def api_wechat_manual_article(body: WeChatArticleManual):
        if not body.title.strip():
            return JSONResponse({"ok": False, "error": "标题不能为空"}, status_code=400)
        import hashlib

        fallback_url = body.url.strip() or f"manual://wechat/{hashlib.md5(body.title.encode('utf-8')).hexdigest()[:12]}"
        saved = engine.db.upsert_wechat_article(
            {
                "account_name": body.account_name.strip() or "微信公众号",
                "title": body.title.strip(),
                "url": fallback_url,
                "summary": body.summary.strip()[:300],
                "source_type": "manual_paste",
            }
        )
        engine.broadcast("wechat_updated", saved)
        return {"ok": True, "article": saved}

    @app.get("/api/wechat/preview-html")
    async def api_wechat_preview_html():
        ov = engine.get_overview()
        return HTMLResponse(build_mobile_wechat_html(ov))

    @app.post("/api/wechat/articles/refresh")
    async def api_wechat_refresh_watched():
        watched = engine.db.get_settings().get("wechat_watched_accounts") or []
        items = fetch_watched_accounts_updates(watched)
        saved_count = 0
        for it in items:
            engine.db.upsert_wechat_article(it)
            saved_count += 1
        engine.broadcast("wechat_updated", {"count": saved_count})
        return {"ok": True, "count": saved_count, "articles": engine.db.list_wechat_articles(limit=40)}

    @app.delete("/api/wechat/articles/{item_id}")
    async def api_wechat_delete_article(item_id: int):
        engine.db.delete_wechat_article(item_id)
        engine.broadcast("wechat_updated", {"deleted_id": item_id})
        return {"ok": True}

    @app.post("/api/wechat/push")
    async def api_wechat_push(body: WeChatPushRequest):
        settings = engine.db.get_settings()
        ov = engine.get_overview()
        html_body = ""
        if body.mode == "brief":
            title = f"霍尔果斯口岸物流监测日报（畅通评分 {ov.get('corridor_health_score', '--')}/100）"
            content = build_mobile_wechat_markdown(ov)
            html_body = build_mobile_wechat_html(ov)
        elif body.mode == "custom" and body.content.strip():
            title = body.title.strip() or "霍尔果斯口岸物流通知"
            content = body.content.strip()
        else:
            title = "【测试】霍尔果斯口岸国际物流监测 · 手机专版"
            content = build_mobile_wechat_markdown(ov)
            html_body = build_mobile_wechat_html(ov)
        return send_wechat_push(settings, title, content, html_content=html_body)

    @app.get("/api/miniprogram/dashboard")
    async def api_miniprogram_dashboard(request: Request):
        if not _check_mp_key(request):
            return JSONResponse({"error": "Invalid API Key"}, status_code=401)
        ov = engine.get_overview()
        q = ov.get("queue") or {}
        w = ov.get("weather") or {}
        fx = ov.get("fx") or {}
        rail = ov.get("railway") or {}
        comm = ov.get("commodities") or {}

        fx_by = {r["code"]: r for r in fx.get("rates", [])}
        ports_compact = [
            {
                "id": p.get("id"),
                "cn_name": p.get("cn_name"),
                "region": p.get("region"),
                "is_primary": p.get("is_primary"),
                "congestion_index": p.get("congestion_index"),
                "status_label": p.get("status_label"),
                "status_level": p.get("status_level"),
                "today_1mrp": p.get("today_1mrp"),
                "today_100mrp": p.get("today_100mrp"),
                "next7_total": (p.get("next7_1mrp_total") or 0) + (p.get("next7_100mrp_total") or 0),
                "first_100mrp_date": p.get("first_100mrp_date"),
                "days30": (p.get("days") or [])[:30],
            }
            for p in q.get("ports", [])
        ]

        return {
            "app_name": ov.get("app_name"),
            "server_time": ov.get("server_time"),
            "updated_at": (ov.get("runtime") or {}).get("last_refresh_at"),
            "is_refreshing": (ov.get("runtime") or {}).get("is_refreshing", False),
            "corridor_health_score": ov.get("corridor_health_score"),
            "primary_queue": q.get("primary"),
            "ports": ports_compact,
            "khorgos_weather": (w.get("nodes") or [None])[0],
            "weather_nodes": w.get("nodes") or [],
            "weather_overall_risk": w.get("overall_risk_label"),
            "fx_rates": fx.get("rates") or [],
            "fx_source": fx.get("source_name"),
            "fx_summary": {
                "has_boc": fx.get("has_boc"),
                "kzt": fx_by.get("KZT", {}).get("rate_per_cny"),
                "usd_cny": fx_by.get("USD", {}).get("cny_per_unit"),
                "eur_cny": fx_by.get("EUR", {}).get("cny_per_unit"),
                "rub100_cny": fx_by.get("RUB", {}).get("cny_per_unit"),
            },
            "railway": {
                **(rail.get("kpis") or {}),
                "transfer_label": (rail.get("transfer") or {}).get("label"),
                "transfer_detail": (rail.get("transfer") or {}).get("detail"),
                "gauge_info": (rail.get("transfer") or {}).get("gauge_info"),
                "routes": rail.get("routes") or [],
                "reforms": rail.get("reforms") or [],
            },
            "commodities_meta": {
                "count": comm.get("count", 0),
                "up_count": comm.get("up_count", 0),
                "down_count": comm.get("down_count", 0),
                "top_gainer": comm.get("top_gainer"),
                "top_loser": comm.get("top_loser"),
            },
            "top_commodities": (comm.get("items") or [])[:10],
            "all_commodities": comm.get("items") or [],
            "latest_alerts": (ov.get("alerts") or [])[:8],
            "latest_news": [
                {
                    "title": n.get("title"),
                    "source": n.get("source"),
                    "category": n.get("category"),
                    "published_at": n.get("published_at"),
                    "url": n.get("url"),
                }
                for n in (ov.get("news") or [])[:15]
            ],
            "wechat_articles": (ov.get("wechat_articles") or [])[:12],
            "executive_summary": build_executive_summary(ov),
            "holidays": get_upcoming_holidays(4),
        }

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

    @app.get("/api/export/bundle.zip")
    async def api_export_bundle_zip():
        fname, data = engine.build_full_export_zip()
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"
        }
        return Response(content=data, media_type="application/zip", headers=headers)

    @app.get("/api/export/report-html")
    async def api_export_report_html():
        ov = engine.get_overview()
        return HTMLResponse(build_printable_report_html(ov))

    @app.get("/api/tools/customs-ref")
    async def api_customs_ref():
        return {
            "hs_codes": KHORGOS_HS_CODES,
            "checklists": CUSTOMS_CHECKLISTS,
            "phrases": MULTILANG_PHRASES,
            "tax_presets": [{"key": k, **v} for k, v in TAX_PRESETS.items()],
        }

    @app.post("/api/tools/landed-cost")
    async def api_landed_cost(body: LandedCostReq):
        ov = engine.get_overview()
        return calculate_landed_cost(
            ov,
            preset_key=body.preset_key,
            goods_value_cny=body.goods_value_cny,
            freight_cny=body.freight_cny,
            insurance_cny=body.insurance_cny,
            broker_fee_cny=body.broker_fee_cny,
            duty_pct=body.duty_pct,
            vat_pct=body.vat_pct,
            margin_pct=body.margin_pct,
            quantity_tons=body.quantity_tons,
        )

    @app.get("/api/contacts")
    async def api_list_contacts():
        return {"contacts": engine.db.list_contacts()}

    @app.post("/api/contacts")
    async def api_add_contact(body: ContactCreate):
        if not body.name.strip():
            return JSONResponse({"error": "联系人或公司名称不能为空"}, status_code=400)
        item = engine.db.add_contact(
            name=body.name,
            role=body.role,
            port_focus=body.port_focus,
            phone=body.phone,
            im_handle=body.im_handle,
            note=body.note,
        )
        engine.broadcast("contact_updated", item)
        return {"ok": True, "contact": item}

    @app.delete("/api/contacts/{item_id}")
    async def api_delete_contact(item_id: int):
        engine.db.delete_contact(item_id)
        engine.broadcast("contact_updated", {"id": item_id, "deleted": True})
        return {"ok": True}

    @app.post("/api/tools/container-load")
    async def api_container_load(body: LoadCalcReq):
        return calculate_container_load(
            box_l_cm=body.box_l_cm,
            box_w_cm=body.box_w_cm,
            box_h_cm=body.box_h_cm,
            box_kg=body.box_kg,
            box_count=body.box_count,
        )

    @app.get("/api/orders")
    async def api_list_orders():
        return {"orders": engine.db.list_orders(), "stages": ORDER_STAGES}

    @app.post("/api/orders")
    async def api_add_order(body: OrderCreate):
        if not body.ref_no.strip():
            return JSONResponse({"error": "车牌号或箱号不能为空"}, status_code=400)
        item = engine.db.add_order(
            ref_no=body.ref_no,
            mode=body.mode,
            client_name=body.client_name,
            cargo_desc=body.cargo_desc,
            destination=body.destination,
            slot_date=body.slot_date,
            eta=body.eta,
            stage_idx=body.stage_idx,
            freight_cny=body.freight_cny,
            cost_cny=body.cost_cny,
            note=body.note,
        )
        engine.broadcast("order_updated", item)
        return {"ok": True, "order": item}

    @app.patch("/api/orders/{item_id}")
    async def api_patch_order(item_id: int, body: OrderStagePatch):
        engine.db.update_order_stage(
            item_id,
            stage_idx=body.stage_idx,
            eta=body.eta,
            freight_cny=body.freight_cny,
            cost_cny=body.cost_cny,
            note=body.note,
        )
        engine.broadcast("order_updated", {"id": item_id, "stage_idx": body.stage_idx})
        return {"ok": True}

    @app.delete("/api/orders/{item_id}")
    async def api_delete_order(item_id: int):
        engine.db.delete_order(item_id)
        engine.broadcast("order_updated", {"id": item_id, "deleted": True})
        return {"ok": True}

    @app.get("/api/quotes")
    async def api_list_quotes():
        return {"quotes": engine.db.list_quotes(limit=50)}

    @app.post("/api/quotes")
    async def api_create_quote(body: QuoteCreate):
        from datetime import datetime
        from .database import BJT
        ov = engine.get_overview()
        payload = body.model_dump()
        calc = compute_quote_totals(ov, payload)
        qno = f"KHQ-{datetime.now(BJT).strftime('%Y%m%d-%H%M%S')}"
        saved = engine.db.add_quote(
            quote_no=qno,
            lang=body.lang,
            seller=body.seller,
            buyer=body.buyer or "中亚合作客户",
            incoterm=body.incoterm,
            mode=body.mode,
            currency=calc["currency"],
            total_cny=calc["total_cny"],
            total_foreign=calc["total_foreign"],
            payload=payload,
        )
        engine.broadcast("quote_updated", saved)
        return {"ok": True, "quote": saved, "calc": calc, "print_url": f"/api/export/quote-html/{saved['id']}"}

    @app.delete("/api/quotes/{item_id}")
    async def api_delete_quote(item_id: int):
        engine.db.delete_quote(item_id)
        engine.broadcast("quote_updated", {"id": item_id, "deleted": True})
        return {"ok": True}

    @app.get("/api/export/quote-html/{item_id}")
    async def api_export_quote_html(item_id: int):
        q = engine.db.get_quote(item_id)
        if not q:
            return HTMLResponse("<h3>未找到该报价单记录</h3>", status_code=404)
        ov = engine.get_overview()
        return HTMLResponse(build_quote_document_html(ov, q.get("payload") or {}, quote_no=q["quote_no"]))

    @app.get("/api/system/backup")
    async def api_export_backup():
        payload = engine.db.export_personal_backup()
        raw = json.dumps(payload, ensure_ascii=False, indent=2)
        fname = f"霍尔果斯物流监控_个人台账备份_{payload['exported_at'][:10]}.json"
        headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"}
        return PlainTextResponse(raw, media_type="application/json; charset=utf-8", headers=headers)

    @app.post("/api/system/restore")
    async def api_restore_backup(request: Request):
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "备份文件格式无效，请上传本程序导出的 JSON 备份文件"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "备份内容必须为 JSON 对象"}, status_code=400)
        res = engine.db.import_personal_backup(body)
        engine.broadcast("data_updated", {"reason": "backup_restored"})
        return res

    @app.get("/api/watch-rules")
    async def api_list_watch_rules():
        return {"rules": engine.db.list_watch_rules()}

    @app.post("/api/watch-rules")
    async def api_add_watch_rule(body: WatchRuleCreate):
        item = engine.db.add_watch_rule(
            rule_type=body.rule_type,
            target=body.target,
            operator=body.operator,
            threshold=body.threshold,
            extra=body.extra,
            label=body.label,
        )
        engine.broadcast("watch_rule_updated", item)
        return {"ok": True, "rule": item}

    @app.patch("/api/watch-rules/{rule_id}")
    async def api_toggle_watch_rule(rule_id: int, body: WatchRuleToggle):
        engine.db.toggle_watch_rule(rule_id, body.enabled)
        engine.broadcast("watch_rule_updated", {"id": rule_id, "enabled": body.enabled})
        return {"ok": True}

    @app.delete("/api/watch-rules/{rule_id}")
    async def api_delete_watch_rule(rule_id: int):
        engine.db.delete_watch_rule(rule_id)
        engine.broadcast("watch_rule_updated", {"id": rule_id, "deleted": True})
        return {"ok": True}

    @app.get("/api/trends")
    async def api_trends(limit: int = Query(48, ge=5, le=200)):
        return engine.db.get_history_trends(limit=limit)

    @app.get("/api/holidays")
    async def api_holidays():
        return get_upcoming_holidays(limit=12)

    @app.get("/api/tools/compare-meta")
    async def api_compare_meta():
        return {
            "destinations": [{"key": k, "name": v["name"]} for k, v in DESTINATIONS.items()],
            "cargo_types": [{"key": k, "label": v["label"]} for k, v in CARGO_TYPES.items()],
        }

    @app.post("/api/tools/compare-logistics")
    async def api_compare_logistics(req: LogisticsCompareReq):
        ov = engine.get_overview()
        return compare_road_vs_rail(
            ov,
            dest_key=req.dest_key,
            cargo_type=req.cargo_type,
            weight_tons=req.weight_tons,
            cargo_value_cny=req.cargo_value_cny,
        )

    @app.get("/api/tools/validate-container")
    async def api_validate_container(no: str = Query("")):
        return validate_iso6346_container(no)

    @app.get("/api/system/autostart")
    async def api_get_autostart():
        return {"enabled": get_autostart_enabled(), "db_stats": engine.db.get_db_stats()}

    @app.post("/api/system/autostart")
    async def api_set_autostart(body: AutostartPatch):
        return set_autostart_enabled(body.enabled)

    @app.post("/api/system/prune")
    async def api_prune_db(body: PruneReq):
        return engine.db.prune_old_snapshots(body.retention_days)

    @app.post("/api/window/show")
    async def api_window_show(request: Request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        req_ed = body.get("edition")
        if req_ed and req_ed != config.EDITION:
            return {"ok": False, "edition": config.EDITION}
        if on_show_window:
            try:
                on_show_window()
            except Exception:
                pass
        return {"ok": True, "edition": config.EDITION}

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
