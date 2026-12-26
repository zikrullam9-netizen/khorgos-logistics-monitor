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
    build_client_statement_html,
    build_packing_list_html,
    build_printable_report_html,
    build_public_tracking_html,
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
    payment_status: str = "unpaid"
    note: str = ""


class OrderStagePatch(BaseModel):
    stage_idx: int | None = None
    eta: str | None = None
    freight_cny: float | None = None
    cost_cny: float | None = None
    payment_status: str | None = None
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


class LoginReq(BaseModel):
    username: str
    password: str


class BootstrapAdminReq(BaseModel):
    username: str = "admin"
    display_name: str = "企业管理员"
    password: str
    company_name: str = ""
    enable_login: bool = True


class UserCreateReq(BaseModel):
    username: str
    display_name: str
    password: str
    role: str = "operator"  # admin | operator | viewer
    department: str = "跨境调度部"
    phone: str = ""


class UserPatchReq(BaseModel):
    display_name: str | None = None
    role: str | None = None
    department: str | None = None
    phone: str | None = None
    active: int | None = None
    password: str | None = None


class EnterpriseBrandingReq(BaseModel):
    company_name: str = ""
    company_short_name: str = ""
    company_contact: str = ""
    company_bank_info: str = ""
    company_notice: str = ""
    enterprise_require_login: bool = False
    enterprise_public_readonly: bool = True


def _normalize_server_url(raw: str) -> str:
    url = (raw or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if fwd:
        return fwd
    return request.client.host if request.client else ""


def _resolve_request_user(request: Request, engine: MonitorEngine) -> dict[str, Any] | None:
    # 1. Session token (header, query param for new-tab print/exports, or cookie)
    tok = (
        request.headers.get("X-Auth-Token", "").strip()
        or request.query_params.get("token", "").strip()
        or request.cookies.get("khorgos_session", "").strip()
    )
    if tok:
        u = engine.db.get_session_user(tok)
        if u:
            return u
    # 2. Server Access Key (backward compatible super-admin)
    ak = config.get_access_key()
    if ak:
        provided = (
            request.headers.get("X-Khorgos-Key", "").strip()
            or request.query_params.get("key", "").strip()
            or request.cookies.get("khorgos_key", "").strip()
        )
        if provided == ak:
            return {
                "id": 0,
                "username": "key_admin",
                "display_name": "密钥管理员",
                "role": "admin",
                "role_label": "企业管理员",
                "department": "系统运维",
            }
    return None


def create_app(engine: MonitorEngine, on_show_window=None) -> FastAPI:
    started_at = time.time()
    app = FastAPI(title=config.get_app_name(), version=config.APP_VERSION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Unified Enterprise RBAC & Cloud Access Key Middleware (v2.3.0)
    @app.middleware("http")
    async def enterprise_auth_guard(request: Request, call_next):
        user = _resolve_request_user(request, engine)
        request.state.user = user
        path = request.url.path
        method = request.method.upper()

        ak = config.get_access_key()
        settings = engine.db.get_settings()
        user_cnt = engine.db.count_users()
        ent_active = bool(settings.get("enterprise_require_login")) and user_cnt > 0
        auth_enforced = bool(ak) or ent_active
        public_ro = config.is_public_readonly() and bool(settings.get("enterprise_public_readonly", True))

        is_open_path = (
            path in ("/", "/mobile", "/api/health", "/api/auth/verify", "/api/auth/login", "/api/auth/logout", "/api/auth/me", "/api/auth/bootstrap-admin", "/api/window/show")
            or path.startswith("/static/")
            or path.startswith("/api/tools/")
            or path.startswith("/track/")
        )

        if auth_enforced and not is_open_path and method != "OPTIONS":
            is_admin_path = (
                path.startswith("/api/enterprise/")
                or path.startswith("/api/system/")
                or path.startswith("/api/cloud/")
                or path == "/api/settings"
                or path.startswith("/api/wechat/push")
            )
            need_auth = is_admin_path or (method != "GET") or (not public_ro)
            if need_auth:
                if not user:
                    return JSONResponse(
                        {
                            "ok": False,
                            "error": "请先登录企业员工账号（或输入团队管理密钥）",
                            "auth_required": True,
                            "enterprise_enabled": ent_active,
                        },
                        status_code=401,
                    )
                role = user.get("role", "viewer")
                if is_admin_path and role != "admin":
                    return JSONResponse(
                        {"ok": False, "error": "权限不足：此操作仅限「企业管理员」执行"},
                        status_code=403,
                    )
                if method != "GET" and role == "viewer":
                    return JSONResponse(
                        {"ok": False, "error": "权限不足：「只读成员」仅可查看看板与使用测算工具，不可修改企业台账"},
                        status_code=403,
                    )
        return await call_next(request)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/api/health")
    async def api_health():
        rt = engine.get_runtime_status()
        settings = engine.db.get_settings()
        ucnt = engine.db.count_users()
        ent_active = bool(settings.get("enterprise_require_login")) and ucnt > 0
        return {
            "ok": True,
            "app_name": settings.get("company_name") or config.get_app_name(),
            "version": config.APP_VERSION,
            "edition": config.EDITION,
            "cloud_mode": config.is_cloud_server(),
            "auth_required": bool(config.get_access_key()) or ent_active,
            "enterprise_enabled": ent_active,
            "user_count": ucnt,
            "public_readonly": config.is_public_readonly() and bool(settings.get("enterprise_public_readonly", True)),
            "uptime_sec": int(time.time() - started_at),
            "last_refresh_at": rt.get("last_refresh_at"),
            "is_refreshing": rt.get("is_refreshing"),
            "db_stats": engine.db.get_db_stats(),
        }

    @app.get("/api/auth/me")
    async def api_auth_me(request: Request):
        user = getattr(request.state, "user", None)
        settings = engine.db.get_settings()
        ucnt = engine.db.count_users()
        ent_active = bool(settings.get("enterprise_require_login")) and ucnt > 0
        return {
            "authenticated": bool(user),
            "user": user,
            "user_count": ucnt,
            "enterprise_enabled": ent_active,
            "auth_required": bool(config.get_access_key()) or ent_active,
            "public_readonly": config.is_public_readonly() and bool(settings.get("enterprise_public_readonly", True)),
        }

    @app.post("/api/auth/bootstrap-admin")
    async def api_bootstrap_admin(body: BootstrapAdminReq, request: Request):
        if engine.db.count_users() > 0:
            return JSONResponse({"ok": False, "error": "企业管理员已初始化，请使用管理员账号登录后添加员工"}, status_code=400)
        try:
            user = engine.db.create_user(
                username=body.username or "admin",
                display_name=body.display_name or "企业管理员",
                password=body.password,
                role="admin",
                department="管理层",
            )
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        patch: dict[str, Any] = {"enterprise_require_login": bool(body.enable_login)}
        if body.company_name.strip():
            patch["company_name"] = body.company_name.strip()
        engine.db.update_settings(patch)
        tok = engine.db.create_session(user["id"], ip_addr=_client_ip(request))
        engine.db.add_audit_log("初始化企业管理员", user["username"], f"启用企业登录={body.enable_login}", user=user, ip_addr=_client_ip(request))
        resp = JSONResponse({"ok": True, "token": tok, "user": user})
        resp.set_cookie("khorgos_session", tok, max_age=86400 * 14, httponly=False, samesite="lax")
        engine.broadcast("enterprise_updated", {"reason": "bootstrap"})
        return resp

    @app.post("/api/auth/login")
    async def api_auth_login(body: LoginReq, request: Request):
        user = engine.db.authenticate_user(body.username, body.password)
        if not user:
            return JSONResponse({"ok": False, "error": "账号或密码错误，或该账号已被停用"}, status_code=401)
        tok = engine.db.create_session(user["id"], ip_addr=_client_ip(request))
        engine.db.add_audit_log("员工登录", user["username"], f"角色={user['role_label']}", user=user, ip_addr=_client_ip(request))
        resp = JSONResponse({"ok": True, "token": tok, "user": user})
        resp.set_cookie("khorgos_session", tok, max_age=86400 * 14, httponly=False, samesite="lax")
        return resp

    @app.post("/api/auth/logout")
    async def api_auth_logout(request: Request):
        tok = request.headers.get("X-Auth-Token", "").strip() or request.cookies.get("khorgos_session", "").strip()
        user = getattr(request.state, "user", None)
        if tok:
            engine.db.delete_session(tok)
        if user:
            engine.db.add_audit_log("退出登录", user.get("username", ""), "", user=user, ip_addr=_client_ip(request))
        resp = JSONResponse({"ok": True})
        resp.delete_cookie("khorgos_session")
        return resp

    @app.get("/api/enterprise/users")
    async def api_list_users():
        return {"users": engine.db.list_users()}

    @app.post("/api/enterprise/users")
    async def api_create_user(body: UserCreateReq, request: Request):
        try:
            u = engine.db.create_user(
                username=body.username,
                display_name=body.display_name,
                password=body.password,
                role=body.role,
                department=body.department,
                phone=body.phone,
            )
            engine.db.add_audit_log("新增员工账号", u["username"], f"{u['display_name']} ({u['role_label']})", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
            engine.broadcast("enterprise_updated", {"reason": "user_created"})
            return {"ok": True, "user": u}
        except Exception as exc:
            msg = "该登录账号已存在，请换一个账号名" if "UNIQUE" in str(exc).upper() else str(exc)
            return JSONResponse({"ok": False, "error": msg}, status_code=400)

    @app.patch("/api/enterprise/users/{user_id}")
    async def api_patch_user(user_id: int, body: UserPatchReq, request: Request):
        engine.db.update_user(
            user_id,
            display_name=body.display_name,
            role=body.role,
            department=body.department,
            phone=body.phone,
            active=body.active,
            password=body.password,
        )
        engine.db.add_audit_log("修改员工权限/状态", f"user#{user_id}", f"role={body.role} active={body.active}", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
        engine.broadcast("enterprise_updated", {"reason": "user_updated"})
        return {"ok": True}

    @app.delete("/api/enterprise/users/{user_id}")
    async def api_delete_user(user_id: int, request: Request):
        users = engine.db.list_users()
        admins = [x for x in users if x["role"] == "admin" and x["active"] == 1]
        target = next((x for x in users if x["id"] == user_id), None)
        if target and target["role"] == "admin" and len(admins) <= 1:
            return JSONResponse({"ok": False, "error": "至少保留 1 个启用的企业管理员账号"}, status_code=400)
        engine.db.delete_user(user_id)
        engine.db.add_audit_log("删除员工账号", target["username"] if target else f"user#{user_id}", "", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
        engine.broadcast("enterprise_updated", {"reason": "user_deleted"})
        return {"ok": True}

    @app.put("/api/enterprise/branding")
    async def api_update_branding(body: EnterpriseBrandingReq, request: Request):
        if body.enterprise_require_login and engine.db.count_users() == 0:
            return JSONResponse({"ok": False, "error": "请先创建一个企业管理员账号，再开启企业全员登录保护"}, status_code=400)
        patch = body.model_dump()
        engine.db.update_settings(patch)
        engine.db.add_audit_log("更新企业品牌与权限配置", body.company_name or "默认名称", f"require_login={body.enterprise_require_login}", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
        engine.broadcast("enterprise_updated", {"reason": "branding_updated"})
        return {"ok": True, "settings": patch}

    @app.get("/api/enterprise/audit")
    async def api_list_audit(q: str = Query(""), limit: int = Query(120, ge=10, le=500)):
        return {"logs": engine.db.list_audit_logs(limit=limit, query=q)}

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

    @app.get("/track/{code}")
    async def public_track_page(code: str):
        ov = engine.get_overview()
        order = engine.db.get_order_by_track_code(code)
        return HTMLResponse(build_public_tracking_html(ov, order, query_code=code))

    @app.get("/api/overview")
    async def api_overview(request: Request):
        ov = engine.get_overview()
        user = getattr(request.state, "user", None)
        ov["current_user"] = user
        # Hide internal carrier cost/profit margin from viewer-role or anonymous public-readonly users
        ent_active = bool((ov.get("enterprise") or {}).get("require_login")) and (ov.get("enterprise") or {}).get("user_count", 0) > 0
        hide_fin = (user and user.get("role") == "viewer") or (ent_active and not user)
        if hide_fin:
            for o in ov.get("active_orders") or []:
                o["cost_cny"] = 0
                o["freight_cny"] = 0
        return JSONResponse(ov)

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
            "enterprise": ov.get("enterprise") or {},
            "active_orders": [
                {
                    "id": o["id"], "ref_no": o["ref_no"], "track_code": o.get("track_code", ""),
                    "mode": o["mode"], "client_name": o.get("client_name", ""),
                    "destination": o.get("destination", ""), "eta": o.get("eta", ""),
                    "stage_idx": o.get("stage_idx", 0), "owner_name": o.get("owner_name", ""),
                }
                for o in (ov.get("active_orders") or [])[:25]
            ],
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
    async def api_add_order(body: OrderCreate, request: Request):
        if not body.ref_no.strip():
            return JSONResponse({"error": "车牌号或箱号不能为空"}, status_code=400)
        u = getattr(request.state, "user", None)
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
            owner_name=(u or {}).get("display_name", ""),
            payment_status=body.payment_status,
        )
        engine.db.add_audit_log("新建在途发运", item["ref_no"], f"{item['mode']} ➔ {item['destination']}", user=u, ip_addr=_client_ip(request))
        engine.broadcast("order_updated", item)
        return {"ok": True, "order": item}

    @app.patch("/api/orders/{item_id}")
    async def api_patch_order(item_id: int, body: OrderStagePatch, request: Request):
        engine.db.update_order_stage(
            item_id,
            stage_idx=body.stage_idx,
            eta=body.eta,
            freight_cny=body.freight_cny,
            cost_cny=body.cost_cny,
            note=body.note,
            payment_status=body.payment_status,
        )
        st_lbl = ORDER_STAGES[body.stage_idx] if body.stage_idx is not None and 0 <= body.stage_idx < len(ORDER_STAGES) else (body.payment_status or "更新")
        engine.db.add_audit_log("更新在途进度/回款", f"order#{item_id}", f"变更={st_lbl}", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
        engine.broadcast("order_updated", {"id": item_id, "stage_idx": body.stage_idx})
        return {"ok": True}

    @app.delete("/api/orders/{item_id}")
    async def api_delete_order(item_id: int, request: Request):
        engine.db.delete_order(item_id)
        engine.db.add_audit_log("删除在途发运", f"order#{item_id}", "", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
        engine.broadcast("order_updated", {"id": item_id, "deleted": True})
        return {"ok": True}

    @app.get("/api/quotes")
    async def api_list_quotes():
        return {"quotes": engine.db.list_quotes(limit=50)}

    @app.post("/api/quotes")
    async def api_create_quote(body: QuoteCreate, request: Request):
        from datetime import datetime
        from .database import BJT
        ov = engine.get_overview()
        payload = body.model_dump()
        calc = compute_quote_totals(ov, payload)
        qno = f"KHQ-{datetime.now(BJT).strftime('%Y%m%d-%H%M%S')}"
        u = getattr(request.state, "user", None)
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
            owner_name=(u or {}).get("display_name", ""),
        )
        engine.db.add_audit_log("生成对外报价单", qno, f"客户={saved['buyer']} 总额={saved['currency']} {saved['total_foreign']}", user=u, ip_addr=_client_ip(request))
        engine.broadcast("quote_updated", saved)
        return {"ok": True, "quote": saved, "calc": calc, "print_url": f"/api/export/quote-html/{saved['id']}"}

    @app.delete("/api/quotes/{item_id}")
    async def api_delete_quote(item_id: int, request: Request):
        engine.db.delete_quote(item_id)
        engine.db.add_audit_log("删除对外报价单", f"quote#{item_id}", "", user=getattr(request.state, "user", None), ip_addr=_client_ip(request))
        engine.broadcast("quote_updated", {"id": item_id, "deleted": True})
        return {"ok": True}

    @app.get("/api/export/quote-html/{item_id}")
    async def api_export_quote_html(item_id: int):
        q = engine.db.get_quote(item_id)
        if not q:
            return HTMLResponse("<h3>未找到该报价单记录</h3>", status_code=404)
        ov = engine.get_overview()
        return HTMLResponse(build_quote_document_html(ov, q.get("payload") or {}, quote_no=q["quote_no"]))

    @app.get("/api/export/packing-list-html/{item_id}")
    async def api_export_packing_list_html(item_id: int):
        q = engine.db.get_quote(item_id)
        if not q:
            return HTMLResponse("<h3>未找到该单据记录</h3>", status_code=404)
        ov = engine.get_overview()
        return HTMLResponse(build_packing_list_html(ov, q.get("payload") or {}, quote_no=q["quote_no"]))

    @app.get("/api/export/statement-html")
    async def api_export_statement_html(client: str = Query("")):
        ov = engine.get_overview()
        orders = engine.db.list_orders()
        return HTMLResponse(build_client_statement_html(ov, orders, client_filter=client))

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
