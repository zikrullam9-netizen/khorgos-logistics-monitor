"""Generate a standalone mobile dashboard JSON snapshot for GitHub Pages PWA & APK fallback."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["KHORGOS_EDITION"] = "cn"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.analytics import get_upcoming_holidays
from app.database import Database
from app.engine import MonitorEngine
from app.notifier import DesktopNotifier
from app.wechat import build_executive_summary


def build_snapshot(output_path: Path) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        db = Database(os.path.join(td, "snapshot.db"))
        notifier = DesktopNotifier()
        engine = MonitorEngine(db=db, notifier=notifier)
        engine.refresh_all(reason="cloud_pwa_sync")
        ov = engine.get_overview()
        try:
            db.conn.close()
        except Exception:
            pass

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

    payload = {
        "app_name": "霍尔果斯口岸国际物流监测中心",
        "mode": "cloud_snapshot",
        "server_time": ov.get("server_time"),
        "updated_at": (ov.get("runtime") or {}).get("last_refresh_at") or ov.get("server_time"),
        "is_refreshing": False,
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
            for n in (ov.get("news") or [])[:18]
        ],
        "wechat_articles": (ov.get("wechat_articles") or [])[:12],
        "executive_summary": build_executive_summary(ov),
        "holidays": get_upcoming_holidays(4),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"Snapshot written -> {output_path} "
        f"(ports={len(ports_compact)}, comm={len(payload['all_commodities'])}, "
        f"news={len(payload['latest_news'])}, summary={len(payload['executive_summary'])})"
    )
    return payload


if __name__ == "__main__":
    out = ROOT / "docs" / "data" / "dashboard.json"
    build_snapshot(out)
