from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

from .analytics import get_upcoming_holidays
from .collectors.cargoruqsat import fetch_cargoruqsat_queue
from .collectors.commodities import fetch_commodity_prices
from .collectors.fx import fetch_fx_rates
from .collectors.news import extract_milestones, fetch_all_news
from .collectors.railway import fetch_railway_status
from .collectors.weather import fetch_corridor_weather
from . import config
from .config import EXPORT_DIR
from .database import BJT, Database, now_bjt_iso
from .notifier import DesktopNotifier
from .wechat import (
    build_mobile_wechat_html,
    build_mobile_wechat_markdown,
    fetch_watched_accounts_updates,
    send_wechat_push,
)

logger = logging.getLogger(__name__)


class MonitorEngine:
    """Coordinates live data collection, alert rules, scheduling, and SSE broadcast."""

    def __init__(self, db: Database, notifier: DesktopNotifier) -> None:
        self.db = db
        self.notifier = notifier
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._refresh_lock = threading.Lock()
        self._thread: threading.Thread | None = None

        self.is_refreshing: bool = False
        self.paused: bool = False
        self.last_refresh_at: str | None = None
        self.next_refresh_at: str | None = None
        self.last_feed_statuses: list[dict[str, Any]] = []
        self._bootstrapped: bool = False
        self._on_badge_change = None

        # SSE subscribers: list of (loop, asyncio.Queue)
        self._sub_lock = threading.Lock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []

    def set_badge_callback(self, callback) -> None:
        self._on_badge_change = callback

    def _notify_badge(self) -> None:
        if self._on_badge_change:
            try:
                self._on_badge_change(self.db.unread_alert_count())
            except Exception:
                pass

    # ---------- SSE Pub/Sub ----------
    def subscribe(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        with self._sub_lock:
            self._subscribers.append((loop, q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._sub_lock:
            self._subscribers = [(lp, qq) for lp, qq in self._subscribers if qq is not q]

    def broadcast(self, event_type: str, data: dict[str, Any]) -> None:
        payload = {"type": event_type, "ts": now_bjt_iso(), "data": data}
        with self._sub_lock:
            subs = list(self._subscribers)
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(self._safe_put, q, payload)
            except Exception:
                pass

    @staticmethod
    def _safe_put(q: asyncio.Queue, payload: dict[str, Any]) -> None:
        try:
            if q.full():
                q.get_nowait()
            q.put_nowait(payload)
        except Exception:
            pass

    # ---------- Lifecycle ----------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="KhorgosMonitorLoop", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

    def toggle_pause(self) -> bool:
        self.paused = not self.paused
        self.broadcast("status", self.get_runtime_status())
        self._wake_event.set()
        return self.paused

    def trigger_refresh_async(self, reason: str = "manual") -> None:
        threading.Thread(
            target=self.refresh_all,
            kwargs={"reason": reason},
            name="ManualRefresh",
            daemon=True,
        ).start()

    def _loop(self) -> None:
        # Initial immediate fetch
        self.refresh_all(reason="startup")
        last_poll_ts = time.time()
        while not self._stop_event.is_set():
            settings = self.db.get_settings()
            interval_min = max(2, min(120, int(settings.get("poll_interval_minutes", 10))))
            wait_sec = interval_min * 60
            next_ts = last_poll_ts + wait_sec
            self.next_refresh_at = datetime.fromtimestamp(next_ts, tz=BJT).strftime("%Y-%m-%d %H:%M:%S")
            self.broadcast("status", self.get_runtime_status())

            # Tick every 45s so daily scheduled WeChat pushes & daily DB pruning fire accurately
            self._wake_event.clear()
            rem = max(5.0, min(45.0, next_ts - time.time()))
            self._wake_event.wait(timeout=rem)
            if self._stop_event.is_set():
                break

            self._check_scheduled_tasks(settings)

            if self.paused:
                last_poll_ts = time.time()
                continue
            if time.time() >= next_ts:
                self.refresh_all(reason="scheduled")
                last_poll_ts = time.time()

    def _check_scheduled_tasks(self, settings: dict[str, Any]) -> None:
        """Run once-a-day DB pruning and scheduled WeChat Official Account daily brief pushes."""
        now_dt = datetime.now(BJT)
        today_str = now_dt.strftime("%Y-%m-%d")

        # 1. Once-per-day automatic DB retention pruning
        try:
            if self.db.get_meta_flag("last_prune_date") != today_str:
                self.db.prune_old_snapshots(int(settings.get("db_retention_days", 90)))
                self.db.set_meta_flag("last_prune_date", today_str)
        except Exception:
            pass

        # 2. Scheduled WeChat daily brief pushes (CN edition only)
        if config.EDITION != "cn" or not settings.get("wechat_daily_schedule_enabled", False):
            return
        raw_times = settings.get("wechat_daily_times") or []
        if isinstance(raw_times, str):
            raw_times = [x.strip() for x in raw_times.replace("，", ",").split(",") if x.strip()]
        now_mins = now_dt.hour * 60 + now_dt.minute
        for t_str in raw_times:
            try:
                parts = str(t_str).strip().split(":")
                if len(parts) != 2:
                    continue
                target_mins = int(parts[0]) * 60 + int(parts[1])
                slot_key = f"{today_str}_{parts[0].zfill(2)}:{parts[1].zfill(2)}"
                # Trigger within [0, 5] minutes after scheduled time, once per slot per day
                if 0 <= (now_mins - target_mins) <= 5:
                    if self.db.get_meta_flag(f"wx_daily_{slot_key}") == "sent":
                        continue
                    self.db.set_meta_flag(f"wx_daily_{slot_key}", "sent")
                    logger.info("Triggering scheduled WeChat daily brief for slot %s", slot_key)
                    threading.Thread(
                        target=self._run_scheduled_wechat_brief,
                        args=(settings, f"{parts[0].zfill(2)}:{parts[1].zfill(2)}"),
                        name="WeChatDailyPush",
                        daemon=True,
                    ).start()
            except Exception:
                continue

    def _run_scheduled_wechat_brief(self, settings: dict[str, Any], slot_label: str) -> None:
        try:
            self.refresh_all(reason=f"wechat_daily_{slot_label}")
            ov = self.get_overview()
            title = f"霍尔果斯口岸物流定时日报（{slot_label}）"
            md = build_mobile_wechat_markdown(ov)
            html_body = build_mobile_wechat_html(ov)
            res = send_wechat_push(settings, title, md, html_content=html_body)
            self.db.add_alert(
                severity="info",
                category="wechat",
                title=f"已自动发送定时微信日报（{slot_label}）",
                message=res.get("message", "已推送完整手机版日报及文末总结"),
                fingerprint=f"wx_daily_alert_{now_bjt_iso()[:10]}_{slot_label}",
            )
            self.broadcast("data_updated", {"reason": "wechat_daily_sent"})
        except Exception as exc:
            logger.warning("Scheduled WeChat push failed: %s", exc)

    # ---------- Core Collection & Alert Engine ----------
    def refresh_all(self, reason: str = "scheduled") -> dict[str, Any]:
        if not self._refresh_lock.acquire(blocking=False):
            return {"skipped": True, "reason": "already_refreshing"}

        self.is_refreshing = True
        self.broadcast("refresh_start", {"reason": reason})
        try:
            settings = self.db.get_settings()
            prev_queue = self.db.get_latest_queue()
            prev_fx = self.db.get_latest_fx()
            had_news_before = self.db.get_news_counts().get("all", 0) > 0

            with ThreadPoolExecutor(max_workers=5) as pool:
                fut_queue = pool.submit(fetch_cargoruqsat_queue)
                fut_weather = pool.submit(fetch_corridor_weather)
                fut_fx = pool.submit(fetch_fx_rates, prev_fx)
                fut_news = pool.submit(
                    fetch_all_news,
                    settings.get("alert_keywords", []),
                    settings.get("custom_rss_urls", []),
                )
                queue_data = fut_queue.result()
                weather_data = fut_weather.result()
                fx_data = fut_fx.result()
                news_data = fut_news.result()

            # Persist news first so DB always has historical railway items as fallback
            self.last_feed_statuses = news_data.get("feed_statuses", [])
            new_news = self.db.upsert_news_items(news_data.get("items", []))
            rail_fallback_pool = list(news_data.get("items", [])) + self.db.list_news(category="railway", limit=24)

            # Fetch live import/export commodity prices & China-Europe rail status
            with ThreadPoolExecutor(max_workers=2) as pool2:
                fut_comm = pool2.submit(fetch_commodity_prices, fx_data if fx_data.get("status") == "ok" else prev_fx)
                fut_rail = pool2.submit(
                    fetch_railway_status,
                    weather_data if weather_data.get("status") == "ok" else None,
                    rail_fallback_pool,
                )
                comm_data = fut_comm.result()
                rail_data = fut_rail.result()

            # Persist snapshots
            if queue_data.get("status") == "ok":
                self.db.save_queue_snapshot(queue_data)
            if weather_data.get("status") == "ok":
                self.db.save_weather_snapshot(weather_data)
            if fx_data.get("status") == "ok":
                self.db.save_fx_snapshot(fx_data)
            if comm_data.get("status") == "ok":
                self.db.save_commodity_snapshot(comm_data)
            if rail_data.get("status") == "ok":
                self.db.save_railway_snapshot(rail_data)

            # In China Domestic Edition, also refresh watched WeChat Official Account public updates
            if config.EDITION == "cn":
                watched = settings.get("wechat_watched_accounts") or []
                if watched:
                    try:
                        wx_updates = fetch_watched_accounts_updates(watched)
                        for wu in wx_updates[:12]:
                            self.db.upsert_wechat_article(wu)
                    except Exception:
                        pass

            # Evaluate alert rules
            created_alerts = self._evaluate_alerts(
                settings=settings,
                prev_queue=prev_queue,
                queue_data=queue_data,
                weather_data=weather_data,
                fx_data=fx_data,
                comm_data=comm_data,
                new_news=new_news,
                allow_news_toast=had_news_before and self._bootstrapped,
            )

            self._bootstrapped = True
            self.last_refresh_at = now_bjt_iso()
            self._notify_badge()
            try:
                self.db.create_daily_hot_backup(keep=7)
            except Exception:
                pass

            summary = {
                "refreshed_at": self.last_refresh_at,
                "reason": reason,
                "new_news_count": len(new_news),
                "new_alerts_count": len(created_alerts),
                "queue_status": queue_data.get("status"),
                "weather_status": weather_data.get("status"),
                "fx_status": fx_data.get("status"),
                "commodities_status": comm_data.get("status"),
                "commodities_count": comm_data.get("count", 0),
                "railway_status": rail_data.get("status"),
            }
            self.broadcast("data_updated", summary)
            return summary
        except Exception as exc:
            logger.exception("Refresh cycle failed: %s", exc)
            self.broadcast("error", {"message": str(exc)})
            return {"error": str(exc)}
        finally:
            self.is_refreshing = False
            self._refresh_lock.release()
            self.broadcast("status", self.get_runtime_status())

    def _emit_alert(
        self,
        settings: dict[str, Any],
        severity: str,
        category: str,
        title: str,
        message: str,
        link: str = "",
        fingerprint: str | None = None,
        push_toast: bool = True,
    ) -> dict[str, Any] | None:
        alert = self.db.add_alert(
            severity=severity,
            category=category,
            title=title,
            message=message,
            link=link,
            fingerprint=fingerprint,
        )
        if not alert:
            return None
        self.broadcast("alert", alert)
        if push_toast and settings.get("desktop_notifications", True):
            self.notifier.notify(
                title=f"【霍尔果斯物流预警】{title}",
                message=message,
                severity=severity,
                link=link,
                sound=bool(settings.get("sound_enabled", True)),
            )
        if push_toast and config.EDITION == "cn" and settings.get("wechat_push_enabled", False):
            threading.Thread(
                target=send_wechat_push,
                args=(settings, f"【霍尔果斯物流预警】{title}", message, link),
                daemon=True,
            ).start()
        return alert

    def _evaluate_alerts(
        self,
        settings: dict[str, Any],
        prev_queue: dict[str, Any] | None,
        queue_data: dict[str, Any],
        weather_data: dict[str, Any],
        fx_data: dict[str, Any],
        comm_data: dict[str, Any],
        new_news: list[dict[str, Any]],
        allow_news_toast: bool,
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        today_tag = now_bjt_iso()[:10]

        # 1. CarGoRuqsat 放号/拥堵变动监测
        if settings.get("alert_on_slot_release", True) and queue_data.get("status") == "ok":
            cur_p = queue_data.get("primary") or {}
            prev_p = (prev_queue or {}).get("primary") or {}
            cur_7_1 = int(cur_p.get("next7_1mrp_total", 0))
            cur_7_100 = int(cur_p.get("next7_100mrp_total", 0))
            prev_7_1 = int(prev_p.get("next7_1mrp_total", 0)) if prev_p else None
            prev_7_100 = int(prev_p.get("next7_100mrp_total", 0)) if prev_p else None

            if prev_7_1 is not None and prev_7_1 == 0 and cur_7_1 > 0:
                a = self._emit_alert(
                    settings,
                    severity="high",
                    category="queue",
                    title="努尔饶尔-霍尔果斯释放 1 MRP 普通排号！",
                    message=f"未来7天新释放 {cur_7_1} 个普通排号名额，最早可约：{cur_p.get('first_1mrp_date')}",
                    link=queue_data.get("source_url", ""),
                    fingerprint=f"slot_release_1mrp:{today_tag}:{cur_7_1}",
                )
                if a:
                    alerts.append(a)
            elif prev_7_100 is not None and prev_7_100 == 0 and cur_7_100 > 0:
                a = self._emit_alert(
                    settings,
                    severity="medium",
                    category="queue",
                    title="努尔饶尔-霍尔果斯释放 100 MRP 加急名额",
                    message=f"未来7天新释放 {cur_7_100} 个加急名额，最早可约：{cur_p.get('first_100mrp_date')}",
                    link=queue_data.get("source_url", ""),
                    fingerprint=f"slot_release_100mrp:{today_tag}:{cur_7_100}",
                )
                if a:
                    alerts.append(a)
            elif cur_7_1 == 0 and cur_7_100 == 0:
                # Daily congestion heads-up if completely saturated for next 7 days
                alt = next((p for p in queue_data.get("ports", []) if not p["is_primary"] and (p["next7_100mrp_total"] > 0 or p["next7_1mrp_total"] > 0)), None)
                alt_tip = f" 备选参考：{alt['cn_name']}（7日内余号 {alt['next7_1mrp_total'] + alt['next7_100mrp_total']}）" if alt else ""
                a = self._emit_alert(
                    settings,
                    severity="high",
                    category="queue",
                    title="努尔饶尔-霍尔果斯未来7天电子排号已全部约满",
                    message=f"CarGoRuqsat 监测显示未来7日 1 MRP 与 100 MRP 均无空位，拥堵指数 {cur_p.get('congestion_index', 0)}/100。{alt_tip}",
                    link=queue_data.get("source_url", ""),
                    fingerprint=f"queue_saturated:{today_tag}",
                    push_toast=allow_news_toast,
                )
                if a:
                    alerts.append(a)

        # 2. 走廊气象高危预警
        if settings.get("alert_on_weather_risk", True) and weather_data.get("status") == "ok":
            overall_risk = weather_data.get("overall_risk", "low")
            if overall_risk in ("high", "critical"):
                warns = weather_data.get("warnings", [])[:3]
                a = self._emit_alert(
                    settings,
                    severity=overall_risk,
                    category="weather",
                    title=f"霍尔果斯走廊气象{weather_data.get('overall_risk_label')}",
                    message="；".join(warns) or "口岸周边气象条件较差，请注意公路与装卸安全。",
                    fingerprint=f"weather:{today_tag}:{overall_risk}:{len(warns)}",
                    push_toast=True,
                )
                if a:
                    alerts.append(a)

        # 3. 突发新闻/公告关键词预警
        if settings.get("alert_on_keyword_hit", True) and new_news:
            hit_items = [it for it in new_news if it.get("matched_keywords")]
            for it in hit_items[:3]:
                kws = "、".join(it["matched_keywords"][:4])
                a = self._emit_alert(
                    settings,
                    severity="medium",
                    category="news",
                    title=f"命中关键词[{kws}]：{it['title'][:46]}",
                    message=f"来源：{it['source']}（{it['published_at'][:16]}）",
                    link=it.get("url", ""),
                    fingerprint=f"news_kw:{it['id']}",
                    push_toast=allow_news_toast,
                )
                if a:
                    alerts.append(a)

        # 4. 汇率大幅波动预警
        threshold = float(settings.get("fx_alert_threshold_pct", 1.0) or 1.0)
        if fx_data.get("status") == "ok":
            for r in fx_data.get("rates", []):
                if abs(float(r.get("change_pct", 0))) >= threshold:
                    direction = "上涨" if r["change_pct"] > 0 else "下跌"
                    a = self._emit_alert(
                        settings,
                        severity="medium",
                        category="fx",
                        title=f"汇率异动：CNY/{r['code']} {direction} {abs(r['change_pct']):.2f}%",
                        message=f"当前 1 CNY = {r['rate_per_cny']} {r['code']}（{r['unit']} {r['code']} ≈ {r['cny_per_unit']} CNY）",
                        fingerprint=f"fx:{today_tag}:{r['code']}:{r['rate_per_cny']}",
                        push_toast=True,
                    )
                    if a:
                        alerts.append(a)

        # 5. 进出口商品价格大幅异动预警
        comm_th = float(settings.get("commodity_alert_threshold_pct", 3.0) or 3.0)
        if comm_data and comm_data.get("status") == "ok":
            for it in comm_data.get("items", []):
                pct = float(it.get("change_pct", 0) or 0)
                if abs(pct) >= comm_th:
                    direction = "大涨" if pct > 0 else "大跌"
                    dir_lbl = "进口重点" if it.get("direction") == "import" else "出口重点"
                    a = self._emit_alert(
                        settings,
                        severity="medium",
                        category="commodity",
                        title=f"商品行情异动：{it['name_zh']} {direction} {abs(pct):.2f}%",
                        message=f"[{dir_lbl}] 最新价 {it['price']} {it['unit_zh']}（来源：{it['exchange']}），请及时评估跨境采购与报价成本。",
                        fingerprint=f"comm:{today_tag}:{it['code']}:{round(pct, 1)}",
                        push_toast=allow_news_toast,
                    )
                    if a:
                        alerts.append(a)

        # 6. 用户自定义精准盯盘规则引擎 (v1.7.0)
        try:
            self._evaluate_custom_watch_rules(
                settings=settings,
                queue_data=queue_data,
                fx_data=fx_data,
                comm_data=comm_data,
                alerts=alerts,
            )
        except Exception as exc:
            logger.debug("Custom watch rule eval error: %s", exc)

        return alerts

    def _evaluate_custom_watch_rules(
        self,
        settings: dict[str, Any],
        queue_data: dict[str, Any],
        fx_data: dict[str, Any],
        comm_data: dict[str, Any],
        alerts: list[dict[str, Any]],
    ) -> None:
        rules = self.db.list_watch_rules()
        if not rules:
            return
        hour_bucket = now_bjt_iso()[:13]  # dedup max once per hour per rule

        def cmp_val(actual: float, op: str, thresh: float) -> bool:
            return actual >= thresh if op == ">=" else actual <= thresh

        fx_by = {r["code"]: r for r in (fx_data.get("rates") or [])}
        comm_by = {c["symbol"]: c for c in (comm_data.get("items") or [])}
        ports_by = {p["id"]: p for p in (queue_data.get("ports") or [])}

        for r in rules:
            if not r.get("enabled"):
                continue
            rtype = r.get("rule_type")
            target = r.get("target", "")
            op = r.get("operator", ">=")
            thresh = float(r.get("threshold", 0))
            extra = r.get("extra", "")
            title = ""
            msg = ""

            if rtype == "fx" and target in fx_by:
                row = fx_by[target]
                actual = float(row["rate_per_cny"]) if target in ("KZT", "RUB") else float(row["cny_per_unit"])
                unit_desc = f"1元={actual} {target}" if target in ("KZT", "RUB") else f"1{target}={actual}元"
                if cmp_val(actual, op, thresh):
                    title = f"汇率盯盘触发：{target} 达到目标价"
                    msg = f"当前 {unit_desc}，已满足自定义规则（{target} {op} {thresh}），可留意跨境结汇窗口。"

            elif rtype == "commodity" and target in comm_by:
                c = comm_by[target]
                actual = float(c["price"])
                if cmp_val(actual, op, thresh):
                    title = f"商品盯盘触发：{c['name_zh']} 达到目标价"
                    msg = f"{c['name_zh']} 最新价 {actual} {c['unit_zh']}（日涨跌 {c['change_pct']:+.2f}%），已满足规则（{op} {thresh}）。"

            elif rtype == "queue_date" and target in ports_by:
                p = ports_by[target]
                days = p.get("days") or []
                if not extra or extra == "any7":
                    free_cnt = sum(int(d.get("mrp_1", 0)) + int(d.get("mrp_100", 0)) for d in days[:7])
                    if cmp_val(float(free_cnt), op, thresh):
                        title = f"放号盯盘触发：{p['cn_name']} 未来7日放出余号"
                        msg = f"{p['cn_name']} 未来7日总余号已达 {free_cnt} 个（最早可约 {p.get('first_100mrp_date','--')}），满足规则（{op} {int(thresh)}）。"
                else:
                    matched_day = next((d for d in days if extra in str(d.get("date_cn", "")) or extra in str(d.get("date", ""))), None)
                    if matched_day:
                        free_cnt = int(matched_day.get("mrp_1", 0)) + int(matched_day.get("mrp_100", 0))
                        if cmp_val(float(free_cnt), op, thresh):
                            title = f"指定日期放号触发：{p['cn_name']} {matched_day['date_cn']}"
                            msg = f"{p['cn_name']} {matched_day['date_cn']} 当前余号 {free_cnt} 个（1 MRP: {matched_day['mrp_1']} / 100 MRP: {matched_day['mrp_100']}），请尽快前往 CarGoRuqsat 抢号！"

            if title:
                a = self._emit_alert(
                    settings,
                    severity="high",
                    category="watch_rule",
                    title=title,
                    message=msg,
                    fingerprint=f"watch_rule:{r['id']}:{hour_bucket}",
                )
                if a:
                    self.db.mark_watch_rule_triggered(r["id"])
                    alerts.append(a)

    # ---------- Read Models & Exports ----------
    def get_runtime_status(self) -> dict[str, Any]:
        return {
            "is_refreshing": self.is_refreshing,
            "paused": self.paused,
            "last_refresh_at": self.last_refresh_at,
            "next_refresh_at": self.next_refresh_at,
            "unread_alerts": self.db.unread_alert_count(),
            "feed_statuses": self.last_feed_statuses,
        }

    def get_overview(self) -> dict[str, Any]:
        queue = self.db.get_latest_queue()
        weather = self.db.get_latest_weather()
        fx = self.db.get_latest_fx()
        commodities = self.db.get_latest_commodities()
        custom_prices = self.db.list_custom_prices()
        railway = self.db.get_latest_railway()
        rail_shipments = self.db.list_rail_shipments()
        news_all = self.db.list_news(limit=80)
        news_counts = self.db.get_news_counts()
        alerts = self.db.list_alerts(limit=40)
        notes = self.db.list_notes(limit=30)
        settings = self.db.get_settings()

        # Composite Corridor Health Score (0-100)
        score = 88
        if queue and queue.get("primary"):
            cong = int(queue["primary"].get("congestion_index", 50))
            score -= int(cong * 0.45)
        if weather:
            risk_penalty = {"low": 0, "medium": 8, "high": 18, "critical": 32}.get(
                weather.get("overall_risk", "low"), 0
            )
            score -= risk_penalty
        score = max(12, min(98, score))

        return {
            "app_name": config.get_app_name(),
            "edition": config.get_edition_info(),
            "quick_links": config.PORT_QUICK_LINKS,
            "server_time": now_bjt_iso(),
            "corridor_health_score": score,
            "runtime": self.get_runtime_status(),
            "queue": queue,
            "queue_history": self.db.get_queue_history(24),
            "weather": weather,
            "fx": fx,
            "fx_history": self.db.get_fx_history(24),
            "commodities": commodities,
            "custom_prices": custom_prices,
            "railway": railway,
            "rail_shipments": rail_shipments,
            "wechat_articles": self.db.list_wechat_articles(limit=40) if config.EDITION == "cn" else [],
            "news": news_all,
            "news_counts": news_counts,
            "milestones": extract_milestones(news_all),
            "alerts": alerts,
            "notes": notes,
            "settings": settings,
            "holidays": get_upcoming_holidays(8),
            "db_stats": self.db.get_db_stats(),
            "watch_rules": self.db.list_watch_rules(),
            "contacts": self.db.list_contacts(),
            "active_orders": self.db.list_orders(),
            "quote_history": self.db.list_quotes(limit=30),
            "cloud_info": {
                "cloud_mode": config.is_cloud_server(),
                "auth_required": bool(config.get_access_key()) or (bool(settings.get("enterprise_require_login")) and self.db.count_users() > 0),
                "public_readonly": config.is_public_readonly() and bool(settings.get("enterprise_public_readonly", True)),
                "version": config.APP_VERSION,
            },
            "enterprise": {
                "company_name": settings.get("company_name") or "",
                "company_short_name": settings.get("company_short_name") or "",
                "company_contact": settings.get("company_contact") or "",
                "company_bank_info": settings.get("company_bank_info") or "",
                "company_notice": settings.get("company_notice") or "",
                "require_login": bool(settings.get("enterprise_require_login")),
                "public_readonly": bool(settings.get("enterprise_public_readonly", True)),
                "user_count": self.db.count_users(),
            },
        }

    def build_markdown_brief(self) -> tuple[str, str]:
        """Build a clean Markdown intelligence brief and also save a copy to exports/."""
        ov = self.get_overview()
        ts = now_bjt_iso()
        fname = f"霍尔果斯口岸物流汇总简报_{ts[:10]}_{ts[11:16].replace(':', '')}.md"
        ed_badge = config.get_edition_info()["badge"]
        lines = [
            f"# {config.get_app_name()}",
            f"",
            f"- **版本模式**：{ed_badge}",
            f"- **生成时间（北京时间）**：{ts}",
            f"- **走廊综合畅通指数**：{ov['corridor_health_score']} / 100",
            f"",
            f"## 一、中哈公路口岸 CarGoRuqsat 电子排号实时状态",
            f"",
        ]
        q = ov.get("queue") or {}
        if q.get("ports"):
            lines.append("| 口岸名称 | 当前状态 | 拥堵指数 | 今日1 MRP | 今日100 MRP | 7日内余号(1/100 MRP) | 最早可约(100 MRP) |")
            lines.append("|---|---|---:|---:|---:|---:|---|")
            for p in q["ports"]:
                star = "⭐ " if p.get("is_primary") else ""
                lines.append(
                    f"| {star}{p['cn_name']} | {p['status_label']} | {p['congestion_index']}/100 | "
                    f"{p['today_1mrp']} | {p['today_100mrp']} | "
                    f"{p['next7_1mrp_total']} / {p['next7_100mrp_total']} | {p['first_100mrp_date']} |"
                )
        else:
            lines.append("> 暂无最新 CarGoRuqsat 排队数据。")

        lines.extend(["", "## 二、口岸物流走廊实时气象与风险评估", ""])
        w = ov.get("weather") or {}
        if w.get("nodes"):
            lines.append(f"- **综合气象风险**：{w.get('overall_risk_label', '未知')}")
            lines.append("")
            lines.append("| 监测节点 | 天气 | 温度(体感) | 风速/阵风 | 能见度 | 风险等级 |")
            lines.append("|---|---|---:|---:|---:|---|")
            for n in w["nodes"]:
                lines.append(
                    f"| {n['name']} | {n['weather_icon']} {n['weather_desc']} | "
                    f"{n['temp_c']}°C ({n['feels_like_c']}°C) | "
                    f"{n['wind_kmh']}/{n['gust_kmh']} km/h | {n['visibility_km']} km | {n['risk_label']} |"
                )
            if w.get("warnings"):
                lines.append("")
                for wn in w["warnings"]:
                    lines.append(f"- ⚠️ {wn}")

        lines.extend(["", "## 三、跨境物流结算实时汇率（CNY 基准）", ""])
        fx = ov.get("fx") or {}
        if fx.get("rates"):
            lines.append("| 货币 | 1 CNY 兑换 | 折算人民币 | 较上次变动 |")
            lines.append("|---|---:|---:|---:|")
            for r in fx["rates"]:
                lines.append(
                    f"| {r['code']} {r['name']} | {r['rate_per_cny']} {r['code']} | "
                    f"{r['unit']} {r['code']} = {r['cny_per_unit']} CNY | {r['change_pct']:+.3f}% |"
                )

        lines.extend(["", "## 四、重点预警与最新动态汇总", ""])
        if ov.get("alerts"):
            lines.append("### 最新触发预警")
            for a in ov["alerts"][:10]:
                lines.append(f"- `[{a['severity'].upper()}]` **{a['title']}** — {a['message']} ({a['created_at']})")
            lines.append("")

        cat_titles = {
            "customs": "海关政策与口岸公告",
            "railway": "中欧/中亚班列与铁路口岸",
            "highway": "公路口岸与国际物流",
            "kz_border": "哈方边境与国际资讯",
            "alert_watch": "口岸预警与专项动态",
        }
        for cat_key, cat_label in cat_titles.items():
            sub = [n for n in ov.get("news", []) if n["category"] == cat_key][:8]
            if not sub:
                continue
            lines.append(f"### {cat_label}")
            for it in sub:
                tags = f" `{' / '.join(it['tags'])}`" if it.get("tags") else ""
                lines.append(f"- [{it['published_at'][:10]}] [{it['title']}]({it['url']}) — *{it['source']}*{tags}")
            lines.append("")

        if ov.get("notes"):
            lines.append("## 五、一线调度备注与人工情报")
            for nt in ov["notes"][:15]:
                lines.append(f"- `[{nt['tag']}]` ({nt['created_at']} · {nt['author']}) {nt['content']}")

        comm = ov.get("commodities") or {}
        if comm.get("items"):
            lines.extend(["", "## 六、进出口商品实时价格汇总", ""])
            lines.append("| 方向 | 商品名称 | 最新价格 | 涨跌幅 | 折合人民币 | 折合美元 | 交易所 |")
            lines.append("|---|---|---:|---:|---:|---:|---|")
            for c in comm["items"]:
                d_lbl = "进口" if c["direction"] == "import" else "出口"
                lines.append(
                    f"| {d_lbl} | {c['name_zh']} | {c['price']} {c['unit_zh']} | {c['change_pct']:+.2f}% | "
                    f"{c.get('price_cny') or '--'} | {c.get('price_usd') or '--'} | {c['exchange']} |"
                )

        rail = ov.get("railway") or {}
        if rail.get("kpis"):
            rk = rail["kpis"]
            rt = rail.get("transfer") or {}
            lines.extend([
                "",
                "## 七、霍尔果斯铁路口岸 · 中欧（中亚）班列实施情况",
                "",
                f"- **年度累计通行量**：{rk.get('ytd_label', '--')}（日均约 {rk.get('avg_daily_trains', '--')} 列）",
                f"- **常态化开行线路**：{rk.get('routes_count', '--')} 条（通达 {rk.get('countries_count', '--')} 国 {rk.get('cities_count', '--')} 城，含 {rk.get('timetable_routes', '--')} 条全程时刻表线路）",
                f"- **阿腾科里换装作业状态**：{rt.get('label', '--')} — {rt.get('detail', '')}",
                "",
            ])

        content = "\n".join(lines)
        try:
            (EXPORT_DIR / fname).write_text(content, encoding="utf-8")
        except Exception:
            pass
        return fname, content

    def build_news_csv(self) -> tuple[str, str]:
        ts = now_bjt_iso()
        fname = f"霍尔果斯物流动态明细_{ts[:10]}.csv"
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["发布时间", "分类", "来源", "标题", "标签", "命中预警词", "原文链接"])
        for it in self.db.list_news(limit=300):
            writer.writerow(
                [
                    it["published_at"],
                    it["category"],
                    it["source"],
                    it["title"],
                    ",".join(it.get("tags", [])),
                    ",".join(it.get("matched_keywords", [])),
                    it["url"],
                ]
            )
        return fname, "\ufeff" + buf.getvalue()

    def build_commodities_csv(self) -> tuple[str, str]:
        ts = now_bjt_iso()
        fname = f"霍尔果斯进出口商品实时价格_{ts[:10]}.csv"
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["类型", "进出口方向", "品类", "商品名称", "最新报价", "单位", "日涨跌幅(%)", "折合人民币", "折合美元", "折合坚戈(KZT)", "交易所/条款", "说明"])
        comm = self.db.get_latest_commodities() or {}
        for c in comm.get("items", []):
            writer.writerow([
                "实时行情",
                "进口主力" if c["direction"] == "import" else "出口主力",
                c["category"],
                c["name_zh"],
                c["price"],
                c["unit_zh"],
                f"{c['change_pct']:+.2f}%",
                c.get("price_cny") or "",
                c.get("price_usd") or "",
                c.get("price_kzt") or "",
                c["exchange"],
                c.get("note_zh", ""),
            ])
        for cp in self.db.list_custom_prices():
            writer.writerow([
                "企业自维护报价",
                "进口" if cp["direction"] == "import" else "出口",
                cp["category"],
                cp["name"],
                cp["price"],
                cp["unit"],
                "--",
                cp["price"] if cp["currency"] == "CNY" else "",
                cp["price"] if cp["currency"] == "USD" else "",
                cp["price"] if cp["currency"] == "KZT" else "",
                cp["terms"],
                cp.get("note", ""),
            ])
        return fname, "\ufeff" + buf.getvalue()

    def build_full_export_zip(self) -> tuple[str, bytes]:
        """Build a comprehensive ZIP analytics bundle (7 UTF-8-BOM Excel CSVs + Markdown Brief)."""
        ts = now_bjt_iso()
        fname = f"霍尔果斯口岸全量历史分析数据包_{ts[:10]}_{ts[11:16].replace(':', '')}.zip"
        trends = self.db.get_history_trends(limit=200)
        zbuf = io.BytesIO()

        def write_csv(zf: zipfile.ZipFile, name: str, header: list[str], rows: list[list[Any]]):
            s = io.StringIO()
            w = csv.writer(s)
            w.writerow(header)
            for r in rows:
                w.writerow(r)
            zf.writestr(name, ("\ufeff" + s.getvalue()).encode("utf-8"))

        with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 1. Queue historical trend
            write_csv(
                zf,
                "01_霍尔果斯排号历史趋势.csv",
                ["采集时间", "霍尔果斯拥堵指数(0-100)", "霍尔果斯未来7天总余号", "最优备选口岸", "备选口岸拥堵指数"],
                [
                    [x["at"], x["khorgos_congestion"], x["khorgos_next7"], x["best_alt_name"], x["best_alt_congestion"]]
                    for x in trends.get("queue", [])
                ],
            )
            # 2. FX historical trend
            write_csv(
                zf,
                "02_跨境汇率历史趋势.csv",
                ["采集时间", "1人民币兑坚戈(KZT)", "1美元兑人民币(CNY)", "1欧元兑人民币(CNY)", "1人民币兑卢布(RUB)"],
                [
                    [x["at"], x["kzt"], x["usd_cny"], x["eur_cny"], x["rub"]]
                    for x in trends.get("fx", [])
                ],
            )
            # 3. 27 Commodities + Custom quotes
            _, comm_csv = self.build_commodities_csv()
            zf.writestr("03_进出口商品实时价格与自维护报价.csv", comm_csv.encode("utf-8"))

            # 4. Rail container shipments
            write_csv(
                zf,
                "04_中欧班列箱号跟踪台账.csv",
                ["更新时间", "集装箱号/运单号", "线路", "货物说明", "当前节点状态", "预计到达(ETA)", "备注"],
                [
                    [s["updated_at"], s["container_no"], s["route_name"], s["cargo_desc"], s["stage"], s["eta"], s["note"]]
                    for s in self.db.list_rail_shipments()
                ],
            )
            # 5. News intelligence
            _, news_csv = self.build_news_csv()
            zf.writestr("05_口岸最新权威资讯明细.csv", news_csv.encode("utf-8"))

            # 6. Dispatch notes
            write_csv(
                zf,
                "06_现场调度通报台账.csv",
                ["记录时间", "记录人", "标签", "通报内容"],
                [
                    [n["created_at"], n["author"], n["tag"], n["content"]]
                    for n in self.db.list_notes(limit=200)
                ],
            )
            # 7. Alerts history
            write_csv(
                zf,
                "07_异常预警历史记录.csv",
                ["时间", "级别", "类别", "标题", "详情", "链接"],
                [
                    [a["created_at"], a["severity"], a["category"], a["title"], a["message"], a["link"]]
                    for a in self.db.list_alerts(limit=200)
                ],
            )
            # 8. Today's Markdown brief
            _, md_txt = self.build_markdown_brief()
            zf.writestr("08_今日口岸综合汇总简报.md", md_txt.encode("utf-8"))

            # 9. Partner contacts directory
            write_csv(
                zf,
                "09_合作车队报关行通讯录.csv",
                ["更新时间", "公司/联系人", "业务角色", "常跑口岸", "联系电话", "微信/WhatsApp", "备注"],
                [
                    [c["updated_at"], c["name"], c["role"], c["port_focus"], c["phone"], c["im_handle"], c["note"]]
                    for c in self.db.list_contacts()
                ],
            )
            # 10. Active Orders & Truck/Rail Pipeline
            from .analytics import ORDER_STAGES
            pay_lbl = {"unpaid": "未收款", "partial": "已收定金", "paid": "已结清"}
            write_csv(
                zf,
                "10_在途发运与车队排号台账.csv",
                ["更新时间", "追踪码", "车牌/箱号", "运输方式", "客户名称", "货物品名", "目的地", "排号日期", "预计到达(ETA)", "当前进度节点", "运费报价(元)", "成本支出(元)", "预估毛利(元)", "回款状态", "负责员工", "备注"],
                [
                    [
                        o["updated_at"], o.get("track_code", ""), o["ref_no"], o["mode"], o["client_name"], o["cargo_desc"],
                        o["destination"], o["slot_date"], o["eta"],
                        ORDER_STAGES[o["stage_idx"]] if 0 <= o["stage_idx"] < len(ORDER_STAGES) else str(o["stage_idx"]),
                        o["freight_cny"], o.get("cost_cny", 0), round(float(o["freight_cny"] or 0) - float(o.get("cost_cny") or 0), 2),
                        pay_lbl.get(o.get("payment_status", "unpaid"), "未收款"),
                        o.get("owner_name", ""), o["note"],
                    ]
                    for o in self.db.list_orders()
                ],
            )
            # 11. Commercial Quotes / Proforma Invoices History (v2.1.0)
            write_csv(
                zf,
                "11_对外报价单历史台账.csv",
                ["生成时间", "报价单号", "语种模板", "卖方/承运方", "买方/客户", "贸易术语", "运输方式", "结算币种", "人民币总额(元)", "外币报价总额", "制单员工"],
                [
                    [
                        q["created_at"], q["quote_no"], q["lang"], q["seller"], q["buyer"],
                        q["incoterm"], q["mode"], q["currency"], q["total_cny"], q["total_foreign"], q.get("owner_name", ""),
                    ]
                    for q in self.db.list_quotes(limit=200)
                ],
            )
            # 12. Enterprise Operation Audit Logs (v2.3.0)
            write_csv(
                zf,
                "12_企业操作审计日志.csv",
                ["操作时间", "员工账号", "员工姓名", "角色", "动作类型", "操作对象", "详情说明", "来源IP"],
                [
                    [
                        lg["created_at"], lg["username"], lg["display_name"], lg["role"],
                        lg["action"], lg["target"], lg["detail"], lg["ip_addr"],
                    ]
                    for lg in self.db.list_audit_logs(limit=500)
                ],
            )

        data = zbuf.getvalue()
        try:
            (EXPORT_DIR / fname).write_bytes(data)
        except Exception:
            pass
        return fname, data
