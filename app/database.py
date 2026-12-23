from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone, timedelta
from typing import Any

from . import config
from .config import DEFAULT_SETTINGS

BJT = timezone(timedelta(hours=8))


def now_bjt_iso() -> str:
    return datetime.now(BJT).strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Thread-safe SQLite persistence for Khorgos logistics monitoring."""

    def __init__(self, db_path=None):
        self.db_path = str(db_path or config.DB_PATH)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS news_items (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    title_norm TEXT NOT NULL,
                    url TEXT NOT NULL,
                    source TEXT NOT NULL,
                    feed_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    lang TEXT NOT NULL DEFAULT 'zh',
                    published_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    summary TEXT DEFAULT '',
                    tags_json TEXT DEFAULT '[]',
                    matched_keywords_json TEXT DEFAULT '[]',
                    is_important INTEGER DEFAULT 0,
                    is_read INTEGER DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_news_published ON news_items(published_at DESC);
                CREATE INDEX IF NOT EXISTS idx_news_category ON news_items(category);
                CREATE INDEX IF NOT EXISTS idx_news_title_norm ON news_items(title_norm);

                CREATE TABLE IF NOT EXISTS queue_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    primary_today_1mrp INTEGER DEFAULT 0,
                    primary_today_100mrp INTEGER DEFAULT 0,
                    primary_next7_1mrp INTEGER DEFAULT 0,
                    primary_next7_100mrp INTEGER DEFAULT 0,
                    primary_congestion INTEGER DEFAULT 0,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_queue_fetched ON queue_snapshots(fetched_at DESC);

                CREATE TABLE IF NOT EXISTS weather_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at TEXT NOT NULL,
                    max_risk_level TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_weather_fetched ON weather_snapshots(fetched_at DESC);

                CREATE TABLE IF NOT EXISTS fx_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at TEXT NOT NULL,
                    source_updated_at TEXT NOT NULL,
                    cny_kzt REAL,
                    cny_usd REAL,
                    cny_eur REAL,
                    cny_rub REAL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_fx_fetched ON fx_snapshots(fetched_at DESC);

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    link TEXT DEFAULT '',
                    is_read INTEGER DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC);

                CREATE TABLE IF NOT EXISTS dispatch_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    author TEXT DEFAULT '调度员',
                    tag TEXT DEFAULT '现场通报',
                    content TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS commodity_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at TEXT NOT NULL,
                    item_count INTEGER DEFAULT 0,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_comm_fetched ON commodity_snapshots(fetched_at DESC);

                CREATE TABLE IF NOT EXISTS custom_commodity_prices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    updated_at TEXT NOT NULL,
                    name TEXT NOT NULL,
                    direction TEXT NOT NULL DEFAULT 'export',
                    category TEXT NOT NULL DEFAULT 'general',
                    price REAL NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'CNY',
                    unit TEXT NOT NULL DEFAULT '元/吨',
                    terms TEXT NOT NULL DEFAULT 'DAP 霍尔果斯',
                    note TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS railway_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at TEXT NOT NULL,
                    ytd_trains INTEGER DEFAULT 0,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rail_fetched ON railway_snapshots(fetched_at DESC);

                CREATE TABLE IF NOT EXISTS rail_shipments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    updated_at TEXT NOT NULL,
                    container_no TEXT NOT NULL,
                    route_name TEXT NOT NULL,
                    cargo_desc TEXT DEFAULT '',
                    stage TEXT NOT NULL DEFAULT '已发运',
                    eta TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS wechat_articles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at TEXT NOT NULL,
                    account_name TEXT NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT UNIQUE NOT NULL,
                    published_at TEXT NOT NULL,
                    summary TEXT DEFAULT '',
                    source_type TEXT DEFAULT 'manual_url'
                );
                CREATE INDEX IF NOT EXISTS idx_wx_pub ON wechat_articles(published_at DESC);
                """
            )
            # Ensure defaults exist
            for key, val in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, json.dumps(val, ensure_ascii=False), now_bjt_iso()),
                )

    # ---------- Settings ----------
    def get_settings(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            result = dict(DEFAULT_SETTINGS)
            for r in rows:
                try:
                    result[r["key"]] = json.loads(r["value"])
                except Exception:
                    result[r["key"]] = r["value"]
            return result

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            for k, v in patch.items():
                if k in DEFAULT_SETTINGS:
                    conn.execute(
                        "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                        (k, json.dumps(v, ensure_ascii=False), ts),
                    )
        return self.get_settings()

    # ---------- News ----------
    def upsert_news_items(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Insert new news items; returns list of newly inserted items."""
        inserted: list[dict[str, Any]] = []
        with self._lock, self._connect() as conn:
            for item in items:
                title_norm = item["title_norm"]
                existing = conn.execute(
                    "SELECT id FROM news_items WHERE id = ? OR title_norm = ?",
                    (item["id"], title_norm),
                ).fetchone()
                if existing:
                    continue
                conn.execute(
                    """
                    INSERT INTO news_items (
                        id, title, title_norm, url, source, feed_id, category, lang,
                        published_at, fetched_at, summary, tags_json, matched_keywords_json,
                        is_important, is_read
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        item["id"],
                        item["title"],
                        title_norm,
                        item["url"],
                        item["source"],
                        item["feed_id"],
                        item["category"],
                        item.get("lang", "zh"),
                        item["published_at"],
                        item["fetched_at"],
                        item.get("summary", ""),
                        json.dumps(item.get("tags", []), ensure_ascii=False),
                        json.dumps(item.get("matched_keywords", []), ensure_ascii=False),
                        1 if item.get("is_important") else 0,
                    ),
                )
                inserted.append(item)
            # Prune very old items beyond 1500
            conn.execute(
                """
                DELETE FROM news_items WHERE id NOT IN (
                    SELECT id FROM news_items ORDER BY published_at DESC LIMIT 1500
                )
                """
            )
        return inserted

    def list_news(
        self,
        category: str | None = None,
        keyword: str | None = None,
        important_only: bool = False,
        limit: int = 80,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if category and category != "all":
            clauses.append("category = ?")
            params.append(category)
        if important_only:
            clauses.append("is_important = 1")
        if keyword:
            clauses.append("(title LIKE ? OR source LIKE ? OR tags_json LIKE ?)")
            like = f"%{keyword}%"
            params.extend([like, like, like])
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM news_items {where_sql} ORDER BY published_at DESC, fetched_at DESC LIMIT ?"
        params.append(limit)
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["tags"] = json.loads(d.pop("tags_json") or "[]")
                d["matched_keywords"] = json.loads(d.pop("matched_keywords_json") or "[]")
                d["is_important"] = bool(d["is_important"])
                d["is_read"] = bool(d["is_read"])
                out.append(d)
            return out

    def get_news_counts(self) -> dict[str, int]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT category, COUNT(*) AS cnt FROM news_items GROUP BY category"
            ).fetchall()
            counts = {r["category"]: r["cnt"] for r in rows}
            total = sum(counts.values())
            imp = conn.execute(
                "SELECT COUNT(*) FROM news_items WHERE is_important = 1"
            ).fetchone()[0]
            counts["all"] = total
            counts["important"] = imp
            return counts

    # ---------- Queue Snapshots ----------
    def save_queue_snapshot(self, payload: dict[str, Any]) -> None:
        primary = payload.get("primary") or {}
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO queue_snapshots (
                    fetched_at, status, primary_today_1mrp, primary_today_100mrp,
                    primary_next7_1mrp, primary_next7_100mrp, primary_congestion, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.get("fetched_at", now_bjt_iso()),
                    payload.get("status", "ok"),
                    int(primary.get("today_1mrp", 0)),
                    int(primary.get("today_100mrp", 0)),
                    int(primary.get("next7_1mrp_total", 0)),
                    int(primary.get("next7_100mrp_total", 0)),
                    int(primary.get("congestion_index", 0)),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                DELETE FROM queue_snapshots WHERE id NOT IN (
                    SELECT id FROM queue_snapshots ORDER BY id DESC LIMIT 300
                )
                """
            )

    def get_latest_queue(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM queue_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    def get_queue_history(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT fetched_at, primary_today_1mrp, primary_today_100mrp,
                       primary_next7_1mrp, primary_next7_100mrp, primary_congestion
                FROM queue_snapshots ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    # ---------- Weather Snapshots ----------
    def save_weather_snapshot(self, payload: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO weather_snapshots (fetched_at, max_risk_level, payload_json) VALUES (?, ?, ?)",
                (
                    payload.get("fetched_at", now_bjt_iso()),
                    payload.get("overall_risk", "low"),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                DELETE FROM weather_snapshots WHERE id NOT IN (
                    SELECT id FROM weather_snapshots ORDER BY id DESC LIMIT 200
                )
                """
            )

    def get_latest_weather(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM weather_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    # ---------- FX Snapshots ----------
    def save_fx_snapshot(self, payload: dict[str, Any]) -> None:
        rates = {r["code"]: r["rate_per_cny"] for r in payload.get("rates", [])}
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO fx_snapshots (
                    fetched_at, source_updated_at, cny_kzt, cny_usd, cny_eur, cny_rub, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.get("fetched_at", now_bjt_iso()),
                    payload.get("source_updated_at", ""),
                    rates.get("KZT"),
                    rates.get("USD"),
                    rates.get("EUR"),
                    rates.get("RUB"),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                DELETE FROM fx_snapshots WHERE id NOT IN (
                    SELECT id FROM fx_snapshots ORDER BY id DESC LIMIT 300
                )
                """
            )

    def get_latest_fx(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM fx_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    def get_fx_history(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT fetched_at, cny_kzt, cny_usd, cny_eur, cny_rub
                FROM fx_snapshots ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    # ---------- Alerts ----------
    def add_alert(
        self,
        severity: str,
        category: str,
        title: str,
        message: str,
        link: str = "",
        fingerprint: str | None = None,
    ) -> dict[str, Any] | None:
        """Inserts an alert if fingerprint is unseen; returns created alert dict or None."""
        fp = fingerprint or hashlib.md5(f"{category}:{title}:{message[:80]}".encode("utf-8")).hexdigest()
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT id FROM alerts WHERE fingerprint = ?", (fp,)).fetchone()
            if existing:
                return None
            cur = conn.execute(
                """
                INSERT INTO alerts (fingerprint, created_at, severity, category, title, message, link, is_read)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (fp, ts, severity, category, title, message, link),
            )
            alert_id = cur.lastrowid
            conn.execute(
                "DELETE FROM alerts WHERE id NOT IN (SELECT id FROM alerts ORDER BY id DESC LIMIT 300)"
            )
            return {
                "id": alert_id,
                "created_at": ts,
                "severity": severity,
                "category": category,
                "title": title,
                "message": message,
                "link": link,
                "is_read": False,
            }

    def list_alerts(self, limit: int = 50, unread_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM alerts"
        if unread_only:
            sql += " WHERE is_read = 0"
        sql += " ORDER BY id DESC LIMIT ?"
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, (limit,)).fetchall()
            return [
                {
                    "id": r["id"],
                    "created_at": r["created_at"],
                    "severity": r["severity"],
                    "category": r["category"],
                    "title": r["title"],
                    "message": r["message"],
                    "link": r["link"],
                    "is_read": bool(r["is_read"]),
                }
                for r in rows
            ]

    def mark_alerts_read(self, alert_id: int | None = None) -> None:
        with self._lock, self._connect() as conn:
            if alert_id is None:
                conn.execute("UPDATE alerts SET is_read = 1")
            else:
                conn.execute("UPDATE alerts SET is_read = 1 WHERE id = ?", (alert_id,))

    def unread_alert_count(self) -> int:
        with self._lock, self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM alerts WHERE is_read = 0").fetchone()[0])

    # ---------- Dispatch Notes (现场人工情报/车队群记录) ----------
    def add_note(self, content: str, author: str = "一线调度", tag: str = "现场通报") -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO dispatch_notes (created_at, author, tag, content) VALUES (?, ?, ?, ?)",
                (ts, author.strip() or "一线调度", tag.strip() or "现场通报", content.strip()),
            )
            return {
                "id": cur.lastrowid,
                "created_at": ts,
                "author": author.strip() or "一线调度",
                "tag": tag.strip() or "现场通报",
                "content": content.strip(),
            }

    def list_notes(self, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM dispatch_notes ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_note(self, note_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM dispatch_notes WHERE id = ?", (note_id,))

    # ---------- Commodity Snapshots & Custom Port Quotes ----------
    def save_commodity_snapshot(self, payload: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO commodity_snapshots (fetched_at, item_count, payload_json) VALUES (?, ?, ?)",
                (
                    payload.get("fetched_at", now_bjt_iso()),
                    int(payload.get("count", 0)),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            conn.execute(
                "DELETE FROM commodity_snapshots WHERE id NOT IN (SELECT id FROM commodity_snapshots ORDER BY id DESC LIMIT 120)"
            )

    def get_latest_commodities(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM commodity_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    def add_custom_price(
        self,
        name: str,
        direction: str,
        category: str,
        price: float,
        currency: str,
        unit: str,
        terms: str = "DAP 霍尔果斯",
        note: str = "",
    ) -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO custom_commodity_prices (
                    updated_at, name, direction, category, price, currency, unit, terms, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ts, name.strip(), direction, category, float(price), currency, unit.strip(), terms.strip(), note.strip()),
            )
            return {
                "id": cur.lastrowid,
                "updated_at": ts,
                "name": name.strip(),
                "direction": direction,
                "category": category,
                "price": float(price),
                "currency": currency,
                "unit": unit.strip(),
                "terms": terms.strip(),
                "note": note.strip(),
            }

    def list_custom_prices(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM custom_commodity_prices ORDER BY id DESC LIMIT 100"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_custom_price(self, item_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM custom_commodity_prices WHERE id = ?", (item_id,))

    # ---------- China-Europe Railway Snapshots & Shipment Tracking ----------
    def save_railway_snapshot(self, payload: dict[str, Any]) -> None:
        ytd = int((payload.get("kpis") or {}).get("ytd_trains", 0))
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO railway_snapshots (fetched_at, ytd_trains, payload_json) VALUES (?, ?, ?)",
                (payload.get("fetched_at", now_bjt_iso()), ytd, json.dumps(payload, ensure_ascii=False)),
            )
            conn.execute(
                "DELETE FROM railway_snapshots WHERE id NOT IN (SELECT id FROM railway_snapshots ORDER BY id DESC LIMIT 100)"
            )

    def get_latest_railway(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM railway_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    def add_rail_shipment(
        self,
        container_no: str,
        route_name: str,
        cargo_desc: str = "",
        stage: str = "已发运",
        eta: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO rail_shipments (updated_at, container_no, route_name, cargo_desc, stage, eta, note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (ts, container_no.strip(), route_name.strip(), cargo_desc.strip(), stage.strip(), eta.strip(), note.strip()),
            )
            return {
                "id": cur.lastrowid,
                "updated_at": ts,
                "container_no": container_no.strip(),
                "route_name": route_name.strip(),
                "cargo_desc": cargo_desc.strip(),
                "stage": stage.strip(),
                "eta": eta.strip(),
                "note": note.strip(),
            }

    def list_rail_shipments(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM rail_shipments ORDER BY id DESC LIMIT 100").fetchall()
            return [dict(r) for r in rows]

    def update_rail_shipment_stage(self, item_id: int, stage: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE rail_shipments SET stage = ?, updated_at = ? WHERE id = ?",
                (stage.strip(), now_bjt_iso(), item_id),
            )

    def delete_rail_shipment(self, item_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM rail_shipments WHERE id = ?", (item_id,))

    # ---------- WeChat Official Account Articles ----------
    def upsert_wechat_article(self, item: dict[str, Any]) -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO wechat_articles (fetched_at, account_name, title, url, published_at, summary, source_type)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    account_name=excluded.account_name,
                    title=excluded.title,
                    summary=excluded.summary,
                    fetched_at=excluded.fetched_at
                """,
                (
                    ts,
                    item.get("account_name", "微信公众号"),
                    item.get("title", ""),
                    item.get("url", ""),
                    item.get("published_at", ts),
                    item.get("summary", ""),
                    item.get("source_type", "manual_url"),
                ),
            )
            row = conn.execute("SELECT * FROM wechat_articles WHERE url = ?", (item.get("url", ""),)).fetchone()
            return dict(row) if row else {**item, "fetched_at": ts}

    def list_wechat_articles(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM wechat_articles ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_wechat_article(self, item_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM wechat_articles WHERE id = ?", (item_id,))
