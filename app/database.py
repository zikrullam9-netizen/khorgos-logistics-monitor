from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
from datetime import datetime, timezone, timedelta
from typing import Any

from . import config
from .config import DEFAULT_SETTINGS

BJT = timezone(timedelta(hours=8))

ROLE_LABELS = {
    "admin": "企业管理员",
    "operator": "调度/业务员",
    "viewer": "只读成员",
}


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256$120000${salt}${dk}"


def verify_password(password: str, stored: str) -> bool:
    try:
        parts = stored.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iters = int(parts[1])
        salt = parts[2]
        expected = parts[3]
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iters).hex()
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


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

                CREATE TABLE IF NOT EXISTS custom_watch_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    rule_type TEXT NOT NULL,
                    target TEXT NOT NULL,
                    operator TEXT NOT NULL DEFAULT '>=',
                    threshold REAL NOT NULL,
                    extra TEXT DEFAULT '',
                    label TEXT DEFAULT '',
                    enabled INTEGER DEFAULT 1,
                    last_triggered_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS partner_contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    updated_at TEXT NOT NULL,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT '跨境车队',
                    port_focus TEXT DEFAULT '霍尔果斯',
                    phone TEXT DEFAULT '',
                    im_handle TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS active_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    updated_at TEXT NOT NULL,
                    ref_no TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT '公路整车',
                    client_name TEXT DEFAULT '',
                    cargo_desc TEXT DEFAULT '',
                    destination TEXT DEFAULT '阿拉木图',
                    slot_date TEXT DEFAULT '',
                    eta TEXT DEFAULT '',
                    stage_idx INTEGER NOT NULL DEFAULT 0,
                    freight_cny REAL DEFAULT 0,
                    cost_cny REAL DEFAULT 0,
                    note TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS quote_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    quote_no TEXT NOT NULL,
                    lang TEXT NOT NULL DEFAULT 'zh_ru',
                    seller TEXT DEFAULT '',
                    buyer TEXT DEFAULT '',
                    incoterm TEXT DEFAULT 'DAP 阿拉木图',
                    mode TEXT DEFAULT '公路整车',
                    currency TEXT DEFAULT 'USD',
                    total_cny REAL DEFAULT 0,
                    total_foreign REAL DEFAULT 0,
                    owner_name TEXT DEFAULT '',
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'operator',
                    department TEXT DEFAULT '跨境调度部',
                    phone TEXT DEFAULT '',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS user_sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    ip_addr TEXT DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions(user_id);

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    username TEXT DEFAULT '',
                    display_name TEXT DEFAULT '',
                    role TEXT DEFAULT '',
                    action TEXT NOT NULL,
                    target TEXT DEFAULT '',
                    detail TEXT DEFAULT '',
                    ip_addr TEXT DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(id DESC);
                """
            )
            # Safe column migrations for pre-v3.0 databases
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(active_orders)").fetchall()}
            if "cost_cny" not in cols:
                conn.execute("ALTER TABLE active_orders ADD COLUMN cost_cny REAL DEFAULT 0")
            if "owner_name" not in cols:
                conn.execute("ALTER TABLE active_orders ADD COLUMN owner_name TEXT DEFAULT ''")
            if "track_code" not in cols:
                conn.execute("ALTER TABLE active_orders ADD COLUMN track_code TEXT DEFAULT ''")
            if "payment_status" not in cols:
                conn.execute("ALTER TABLE active_orders ADD COLUMN payment_status TEXT DEFAULT 'unpaid'")
            # Backfill tracking codes for legacy orders
            for row in conn.execute("SELECT id FROM active_orders WHERE track_code IS NULL OR track_code = ''").fetchall():
                conn.execute(
                    "UPDATE active_orders SET track_code = ? WHERE id = ?",
                    (f"KH-{secrets.token_hex(3).upper()}", row["id"]),
                )
            qcols = {r["name"] for r in conn.execute("PRAGMA table_info(quote_history)").fetchall()}
            if "owner_name" not in qcols:
                conn.execute("ALTER TABLE quote_history ADD COLUMN owner_name TEXT DEFAULT ''")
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

    # ---------- Historical Trends, Meta Flags & Auto Pruning (v1.6.0) ----------
    def get_meta_flag(self, key: str, default: str = "") -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (f"__meta_{key}",)).fetchone()
            return str(row["value"]) if row else default

    def set_meta_flag(self, key: str, value: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (f"__meta_{key}", str(value), now_bjt_iso()),
            )

    def get_history_trends(self, limit: int = 48) -> dict[str, Any]:
        """Return clean chronological time-series for queue congestion, FX rates, and 27 commodities."""
        with self._lock, self._connect() as conn:
            q_rows = conn.execute(
                """
                SELECT fetched_at, primary_congestion, primary_today_1mrp, primary_today_100mrp,
                       primary_next7_1mrp, primary_next7_100mrp, payload_json
                FROM queue_snapshots ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()

            fx_rows = conn.execute(
                """
                SELECT fetched_at, cny_kzt, cny_usd, cny_eur, cny_rub
                FROM fx_snapshots ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()

            c_rows = conn.execute(
                """
                SELECT fetched_at, payload_json
                FROM commodity_snapshots ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()

        queue_series: list[dict[str, Any]] = []
        for r in reversed(q_rows):
            best_alt_cong = None
            best_alt_name = ""
            try:
                pl = json.loads(r["payload_json"])
                alts = [p for p in (pl.get("ports") or []) if not p.get("is_primary")]
                if alts:
                    ba = min(alts, key=lambda x: x.get("congestion_index", 99))
                    best_alt_cong = ba.get("congestion_index")
                    best_alt_name = ba.get("cn_name", "")
            except Exception:
                pass
            queue_series.append({
                "at": r["fetched_at"],
                "label": r["fetched_at"][5:16],
                "khorgos_congestion": r["primary_congestion"],
                "khorgos_next7": (r["primary_next7_1mrp"] or 0) + (r["primary_next7_100mrp"] or 0),
                "best_alt_congestion": best_alt_cong,
                "best_alt_name": best_alt_name,
            })

        fx_series: list[dict[str, Any]] = []
        for r in reversed(fx_rows):
            cny_usd = r["cny_usd"]
            usd_cny = round(1.0 / cny_usd, 4) if cny_usd and cny_usd > 0 else None
            cny_eur = r["cny_eur"]
            eur_cny = round(1.0 / cny_eur, 4) if cny_eur and cny_eur > 0 else None
            fx_series.append({
                "at": r["fetched_at"],
                "label": r["fetched_at"][5:16],
                "kzt": round(r["cny_kzt"], 2) if r["cny_kzt"] else None,
                "usd_cny": usd_cny,
                "eur_cny": eur_cny,
                "rub": round(r["cny_rub"], 2) if r["cny_rub"] else None,
            })

        # Build commodity series indexed by symbol
        comm_by_sym: dict[str, list[dict[str, Any]]] = {}
        comm_meta: dict[str, dict[str, str]] = {}
        for r in reversed(c_rows):
            try:
                pl = json.loads(r["payload_json"])
                for it in pl.get("items") or []:
                    sym = it.get("symbol") or it.get("code")
                    if not sym:
                        continue
                    comm_meta[sym] = {
                        "symbol": sym,
                        "name_zh": it.get("name_zh", sym),
                        "unit_zh": it.get("unit_zh", ""),
                        "direction": it.get("direction", "import"),
                    }
                    comm_by_sym.setdefault(sym, []).append({
                        "at": r["fetched_at"],
                        "label": r["fetched_at"][5:16],
                        "price": it.get("price"),
                        "change_pct": it.get("change_pct"),
                    })
            except Exception:
                pass

        return {
            "queue": queue_series,
            "fx": fx_series,
            "commodities": comm_by_sym,
            "commodity_catalog": list(comm_meta.values()),
        }

    def prune_old_snapshots(self, retention_days: int = 90) -> dict[str, Any]:
        """Prune old snapshots & news beyond retention_days to keep SQLite lean and fast."""
        retention_days = max(7, min(365, int(retention_days or 90)))
        cutoff = (datetime.now(BJT) - timedelta(days=retention_days)).strftime("%Y-%m-%d %H:%M:%S")
        deleted: dict[str, int] = {}
        with self._lock, self._connect() as conn:
            for tbl, col in [
                ("queue_snapshots", "fetched_at"),
                ("weather_snapshots", "fetched_at"),
                ("fx_snapshots", "fetched_at"),
                ("commodity_snapshots", "fetched_at"),
                ("railway_snapshots", "fetched_at"),
                ("news_items", "fetched_at"),
                ("alerts", "created_at"),
            ]:
                # Always keep at least the latest 20 rows in snapshot tables
                if tbl.endswith("_snapshots"):
                    cur = conn.execute(
                        f"DELETE FROM {tbl} WHERE {col} < ? AND id NOT IN (SELECT id FROM {tbl} ORDER BY id DESC LIMIT 20)",
                        (cutoff,),
                    )
                else:
                    cur = conn.execute(f"DELETE FROM {tbl} WHERE {col} < ?", (cutoff,))
                deleted[tbl] = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            try:
                conn.execute("PRAGMA optimize;")
            except Exception:
                pass
        return {"ok": True, "cutoff": cutoff, "retention_days": retention_days, "deleted": deleted, "stats": self.get_db_stats()}

    def get_db_stats(self) -> dict[str, Any]:
        import os
        size_kb = round(os.path.getsize(self.db_path) / 1024.0, 1) if os.path.exists(self.db_path) else 0.0
        counts: dict[str, int] = {}
        with self._lock, self._connect() as conn:
            for tbl in ["queue_snapshots", "fx_snapshots", "commodity_snapshots", "news_items", "alerts", "dispatch_notes", "rail_shipments"]:
                row = conn.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()
                counts[tbl] = int(row["c"]) if row else 0
        return {"db_size_kb": size_kb, "counts": counts}

    # ---------- Custom Watch Rules (v1.7.0) ----------
    def list_watch_rules(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM custom_watch_rules ORDER BY id DESC LIMIT 100").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["enabled"] = bool(d.get("enabled", 1))
                out.append(d)
            return out

    def add_watch_rule(
        self,
        rule_type: str,
        target: str,
        operator: str,
        threshold: float,
        extra: str = "",
        label: str = "",
    ) -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO custom_watch_rules (created_at, rule_type, target, operator, threshold, extra, label, enabled)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (ts, rule_type.strip(), target.strip(), operator.strip(), float(threshold), extra.strip(), label.strip()),
            )
            return {
                "id": cur.lastrowid,
                "created_at": ts,
                "rule_type": rule_type.strip(),
                "target": target.strip(),
                "operator": operator.strip(),
                "threshold": float(threshold),
                "extra": extra.strip(),
                "label": label.strip(),
                "enabled": True,
                "last_triggered_at": "",
            }

    def toggle_watch_rule(self, rule_id: int, enabled: bool) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE custom_watch_rules SET enabled = ? WHERE id = ?", (1 if enabled else 0, rule_id))

    def mark_watch_rule_triggered(self, rule_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE custom_watch_rules SET last_triggered_at = ? WHERE id = ?", (now_bjt_iso(), rule_id))

    def delete_watch_rule(self, rule_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM custom_watch_rules WHERE id = ?", (rule_id,))

    # ---------- Partner Contacts Directory (v1.9.0) ----------
    def list_contacts(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM partner_contacts ORDER BY id DESC LIMIT 200").fetchall()
            return [dict(r) for r in rows]

    def add_contact(
        self,
        name: str,
        role: str = "跨境车队",
        port_focus: str = "霍尔果斯",
        phone: str = "",
        im_handle: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        ts = now_bjt_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO partner_contacts (updated_at, name, role, port_focus, phone, im_handle, note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (ts, name.strip(), role.strip(), port_focus.strip(), phone.strip(), im_handle.strip(), note.strip()),
            )
            return {
                "id": cur.lastrowid,
                "updated_at": ts,
                "name": name.strip(),
                "role": role.strip(),
                "port_focus": port_focus.strip(),
                "phone": phone.strip(),
                "im_handle": im_handle.strip(),
                "note": note.strip(),
            }

    def delete_contact(self, item_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM partner_contacts WHERE id = ?", (item_id,))

    # ---------- Active Orders & Truck/Rail Pipeline (v2.0.0) ----------
    def list_orders(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM active_orders ORDER BY stage_idx ASC, id DESC LIMIT 200").fetchall()
            return [dict(r) for r in rows]

    def get_order_by_track_code(self, code: str) -> dict[str, Any] | None:
        c = (code or "").strip()
        if not c:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM active_orders WHERE UPPER(track_code) = UPPER(?) OR ref_no = ? ORDER BY id DESC LIMIT 1",
                (c, c),
            ).fetchone()
            return dict(row) if row else None

    def add_order(
        self,
        ref_no: str,
        mode: str = "公路整车",
        client_name: str = "",
        cargo_desc: str = "",
        destination: str = "阿拉木图",
        slot_date: str = "",
        eta: str = "",
        stage_idx: int = 0,
        freight_cny: float = 0.0,
        cost_cny: float = 0.0,
        note: str = "",
        owner_name: str = "",
        payment_status: str = "unpaid",
    ) -> dict[str, Any]:
        ts = now_bjt_iso()
        stage_idx = max(0, min(5, int(stage_idx)))
        pay_st = payment_status if payment_status in ("unpaid", "partial", "paid") else "unpaid"
        track_code = f"KH-{secrets.token_hex(3).upper()}"
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO active_orders
                (updated_at, ref_no, mode, client_name, cargo_desc, destination, slot_date, eta, stage_idx, freight_cny, cost_cny, note, owner_name, track_code, payment_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    ref_no.strip(),
                    mode.strip(),
                    client_name.strip(),
                    cargo_desc.strip(),
                    destination.strip(),
                    slot_date.strip(),
                    eta.strip(),
                    stage_idx,
                    float(freight_cny or 0.0),
                    float(cost_cny or 0.0),
                    note.strip(),
                    owner_name.strip(),
                    track_code,
                    pay_st,
                ),
            )
            return {
                "id": cur.lastrowid,
                "updated_at": ts,
                "ref_no": ref_no.strip(),
                "mode": mode.strip(),
                "client_name": client_name.strip(),
                "cargo_desc": cargo_desc.strip(),
                "destination": destination.strip(),
                "slot_date": slot_date.strip(),
                "eta": eta.strip(),
                "stage_idx": stage_idx,
                "freight_cny": float(freight_cny or 0.0),
                "cost_cny": float(cost_cny or 0.0),
                "note": note.strip(),
                "owner_name": owner_name.strip(),
                "track_code": track_code,
                "payment_status": pay_st,
            }

    def update_order_stage(
        self,
        item_id: int,
        stage_idx: int | None = None,
        eta: str | None = None,
        freight_cny: float | None = None,
        cost_cny: float | None = None,
        note: str | None = None,
        payment_status: str | None = None,
    ) -> None:
        sets = ["updated_at = ?"]
        vals: list[Any] = [now_bjt_iso()]
        if stage_idx is not None:
            sets.append("stage_idx = ?")
            vals.append(max(0, min(5, int(stage_idx))))
        if eta is not None:
            sets.append("eta = ?")
            vals.append(eta.strip())
        if freight_cny is not None:
            sets.append("freight_cny = ?")
            vals.append(float(freight_cny or 0.0))
        if cost_cny is not None:
            sets.append("cost_cny = ?")
            vals.append(float(cost_cny or 0.0))
        if note is not None:
            sets.append("note = ?")
            vals.append(note.strip())
        if payment_status in ("unpaid", "partial", "paid"):
            sets.append("payment_status = ?")
            vals.append(payment_status)
        vals.append(item_id)
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE active_orders SET {', '.join(sets)} WHERE id = ?", vals)

    def delete_order(self, item_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM active_orders WHERE id = ?", (item_id,))

    # ---------- Commercial Quote & Proforma Invoice History (v2.1.0) ----------
    def list_quotes(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM quote_history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["payload"] = json.loads(d.get("payload_json") or "{}")
                except Exception:
                    d["payload"] = {}
                out.append(d)
            return out

    def get_quote(self, item_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM quote_history WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                d["payload"] = json.loads(d.get("payload_json") or "{}")
            except Exception:
                d["payload"] = {}
            return d

    def add_quote(
        self,
        quote_no: str,
        lang: str,
        seller: str,
        buyer: str,
        incoterm: str,
        mode: str,
        currency: str,
        total_cny: float,
        total_foreign: float,
        payload: dict[str, Any],
        owner_name: str = "",
    ) -> dict[str, Any]:
        ts = now_bjt_iso()
        pjson = json.dumps(payload, ensure_ascii=False)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO quote_history
                (created_at, quote_no, lang, seller, buyer, incoterm, mode, currency, total_cny, total_foreign, owner_name, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts, quote_no.strip(), lang.strip(), seller.strip(), buyer.strip(),
                    incoterm.strip(), mode.strip(), currency.strip(),
                    round(float(total_cny or 0.0), 2), round(float(total_foreign or 0.0), 2),
                    owner_name.strip(), pjson,
                ),
            )
            return {
                "id": cur.lastrowid,
                "created_at": ts,
                "quote_no": quote_no.strip(),
                "lang": lang.strip(),
                "seller": seller.strip(),
                "buyer": buyer.strip(),
                "incoterm": incoterm.strip(),
                "mode": mode.strip(),
                "currency": currency.strip(),
                "total_cny": round(float(total_cny or 0.0), 2),
                "total_foreign": round(float(total_foreign or 0.0), 2),
                "owner_name": owner_name.strip(),
                "payload": payload,
            }

    def delete_quote(self, item_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM quote_history WHERE id = ?", (item_id,))

    # ---------- Enterprise RBAC Users, Sessions & Audit Logs (v2.3.0) ----------
    def count_users(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM users WHERE active = 1").fetchone()
            return int(row["c"]) if row else 0

    def list_users(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, username, display_name, role, department, phone, active, created_at, last_login_at
                FROM users ORDER BY CASE role WHEN 'admin' THEN 0 WHEN 'operator' THEN 1 ELSE 2 END, id ASC
                """
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["role_label"] = ROLE_LABELS.get(d["role"], d["role"])
                out.append(d)
            return out

    def create_user(
        self,
        username: str,
        display_name: str,
        password: str,
        role: str = "operator",
        department: str = "跨境调度部",
        phone: str = "",
    ) -> dict[str, Any]:
        uname = username.strip().lower()
        if not uname:
            raise ValueError("登录账号不能为空")
        if len(password or "") < 4:
            raise ValueError("密码至少 4 位字符")
        role_clean = role if role in ("admin", "operator", "viewer") else "operator"
        ts = now_bjt_iso()
        phash = hash_password(password)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (username, display_name, password_hash, role, department, phone, active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (uname, display_name.strip() or uname, phash, role_clean, department.strip() or "跨境调度部", phone.strip(), ts),
            )
            return {
                "id": cur.lastrowid,
                "username": uname,
                "display_name": display_name.strip() or uname,
                "role": role_clean,
                "role_label": ROLE_LABELS.get(role_clean, role_clean),
                "department": department.strip() or "跨境调度部",
                "phone": phone.strip(),
                "active": 1,
                "created_at": ts,
                "last_login_at": "",
            }

    def update_user(
        self,
        user_id: int,
        display_name: str | None = None,
        role: str | None = None,
        department: str | None = None,
        phone: str | None = None,
        active: int | None = None,
        password: str | None = None,
    ) -> None:
        sets: list[str] = []
        vals: list[Any] = []
        if display_name is not None:
            sets.append("display_name = ?")
            vals.append(display_name.strip())
        if role in ("admin", "operator", "viewer"):
            sets.append("role = ?")
            vals.append(role)
        if department is not None:
            sets.append("department = ?")
            vals.append(department.strip())
        if phone is not None:
            sets.append("phone = ?")
            vals.append(phone.strip())
        if active is not None:
            sets.append("active = ?")
            vals.append(1 if active else 0)
        if password and len(password) >= 4:
            sets.append("password_hash = ?")
            vals.append(hash_password(password))
        if not sets:
            return
        vals.append(user_id)
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", vals)
            if active == 0:
                conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))

    def delete_user(self, user_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))

    def authenticate_user(self, username: str, password: str) -> dict[str, Any] | None:
        uname = (username or "").strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ? AND active = 1", (uname,)).fetchone()
            if not row:
                return None
            if not verify_password(password or "", row["password_hash"]):
                return None
            ts = now_bjt_iso()
            conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (ts, row["id"]))
            return {
                "id": row["id"],
                "username": row["username"],
                "display_name": row["display_name"],
                "role": row["role"],
                "role_label": ROLE_LABELS.get(row["role"], row["role"]),
                "department": row["department"],
                "phone": row["phone"],
                "last_login_at": ts,
            }

    def create_session(self, user_id: int, ip_addr: str = "", days: int = 14) -> str:
        token = secrets.token_urlsafe(32)
        now_dt = datetime.now(BJT)
        exp_str = (now_dt + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO user_sessions (token, user_id, created_at, expires_at, ip_addr) VALUES (?, ?, ?, ?, ?)",
                (token, user_id, now_dt.strftime("%Y-%m-%d %H:%M:%S"), exp_str, ip_addr[:64]),
            )
            conn.execute("DELETE FROM user_sessions WHERE expires_at < ?", (now_dt.strftime("%Y-%m-%d %H:%M:%S"),))
        return token

    def get_session_user(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        now_str = now_bjt_iso()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.role, u.department, u.phone, u.active, s.expires_at
                FROM user_sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ? AND u.active = 1 AND s.expires_at >= ?
                """,
                (token.strip(), now_str),
            ).fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "username": row["username"],
                "display_name": row["display_name"],
                "role": row["role"],
                "role_label": ROLE_LABELS.get(row["role"], row["role"]),
                "department": row["department"],
                "phone": row["phone"],
            }

    def delete_session(self, token: str) -> None:
        if not token:
            return
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM user_sessions WHERE token = ?", (token.strip(),))

    def add_audit_log(
        self,
        action: str,
        target: str = "",
        detail: str = "",
        user: dict[str, Any] | None = None,
        ip_addr: str = "",
    ) -> None:
        ts = now_bjt_iso()
        u = user or {}
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (created_at, username, display_name, role, action, target, detail, ip_addr)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    str(u.get("username") or "system")[:64],
                    str(u.get("display_name") or "本机/系统")[:64],
                    str(u.get("role") or "admin")[:24],
                    str(action)[:64],
                    str(target)[:120],
                    str(detail)[:300],
                    str(ip_addr)[:64],
                ),
            )
            conn.execute("DELETE FROM audit_logs WHERE id NOT IN (SELECT id FROM audit_logs ORDER BY id DESC LIMIT 1000)")

    def list_audit_logs(self, limit: int = 120, query: str = "") -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if query and query.strip():
                like = f"%{query.strip()}%"
                rows = conn.execute(
                    """
                    SELECT * FROM audit_logs
                    WHERE username LIKE ? OR display_name LIKE ? OR action LIKE ? OR target LIKE ? OR detail LIKE ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (like, like, like, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def create_daily_hot_backup(self, keep: int = 7) -> str | None:
        """Create a safe online SQLite hot backup once per day in data/auto_backups/."""
        from pathlib import Path
        today = datetime.now(BJT).strftime("%Y-%m-%d")
        bdir = Path(self.db_path).resolve().parent / "auto_backups"
        bdir.mkdir(parents=True, exist_ok=True)
        target = bdir / f"khorgos_auto_{today}.db"
        if target.exists():
            return str(target)
        try:
            with self._lock, self._connect() as src:
                dst = sqlite3.connect(str(target))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            # Keep only latest N backups
            old_files = sorted(bdir.glob("khorgos_auto_*.db"), reverse=True)[keep:]
            for f in old_files:
                try:
                    f.unlink()
                except Exception:
                    pass
            return str(target)
        except Exception:
            return None

    # ---------- Full Personal Data Backup & Restore (v3.0.0) ----------
    def export_personal_backup(self) -> dict[str, Any]:
        return {
            "schema_version": "3.0.0",
            "exported_at": now_bjt_iso(),
            "edition": config.EDITION,
            "settings": self.get_settings(),
            "watch_rules": self.list_watch_rules(),
            "custom_prices": self.list_custom_prices(),
            "rail_shipments": self.list_rail_shipments(),
            "active_orders": self.list_orders(),
            "dispatch_notes": self.list_notes(limit=500),
            "contacts": self.list_contacts(),
            "quote_history": self.list_quotes(limit=200),
        }

    def import_personal_backup(self, data: dict[str, Any]) -> dict[str, Any]:
        restored = {"settings": 0, "watch_rules": 0, "custom_prices": 0, "rail_shipments": 0, "active_orders": 0, "dispatch_notes": 0, "contacts": 0, "quote_history": 0}
        if isinstance(data.get("settings"), dict):
            clean_set = {k: v for k, v in data["settings"].items() if not str(k).startswith("__meta_")}
            if clean_set:
                self.update_settings(clean_set)
                restored["settings"] = len(clean_set)
        for r in data.get("watch_rules") or []:
            try:
                self.add_watch_rule(r.get("rule_type", "fx"), r.get("target", "KZT"), r.get("operator", ">="), float(r.get("threshold", 0)), r.get("extra", ""), r.get("label", ""))
                restored["watch_rules"] += 1
            except Exception:
                pass
        for cp in data.get("custom_prices") or []:
            try:
                self.add_custom_price(cp.get("name", ""), cp.get("direction", "export"), cp.get("category", "general"), float(cp.get("price", 0)), cp.get("currency", "CNY"), cp.get("unit", "元/吨"), cp.get("terms", "DAP 霍尔果斯"), cp.get("note", ""))
                restored["custom_prices"] += 1
            except Exception:
                pass
        for rs in data.get("rail_shipments") or []:
            try:
                self.add_rail_shipment(rs.get("container_no", ""), rs.get("route_name", ""), rs.get("cargo_desc", ""), rs.get("stage", "已发运"), rs.get("eta", ""), rs.get("note", ""))
                restored["rail_shipments"] += 1
            except Exception:
                pass
        for o in data.get("active_orders") or []:
            try:
                self.add_order(o.get("ref_no", ""), o.get("mode", "公路整车"), o.get("client_name", ""), o.get("cargo_desc", ""), o.get("destination", "阿拉木图"), o.get("slot_date", ""), o.get("eta", ""), int(o.get("stage_idx", 0)), float(o.get("freight_cny", 0)), float(o.get("cost_cny", 0)), o.get("note", ""))
                restored["active_orders"] += 1
            except Exception:
                pass
        for n in data.get("dispatch_notes") or []:
            try:
                if n.get("content"):
                    self.add_note(n["content"], n.get("author", "一线调度"), n.get("tag", "现场通报"))
                    restored["dispatch_notes"] += 1
            except Exception:
                pass
        for c in data.get("contacts") or []:
            try:
                if c.get("name"):
                    self.add_contact(c["name"], c.get("role", "跨境车队"), c.get("port_focus", "霍尔果斯"), c.get("phone", ""), c.get("im_handle", ""), c.get("note", ""))
                    restored["contacts"] += 1
            except Exception:
                pass
        for q in data.get("quote_history") or []:
            try:
                if q.get("quote_no"):
                    pl = q.get("payload") if isinstance(q.get("payload"), dict) else {}
                    self.add_quote(q["quote_no"], q.get("lang", "zh_ru"), q.get("seller", ""), q.get("buyer", ""), q.get("incoterm", "DAP 阿拉木图"), q.get("mode", "公路整车"), q.get("currency", "USD"), float(q.get("total_cny", 0)), float(q.get("total_foreign", 0)), pl)
                    restored["quote_history"] += 1
            except Exception:
                pass
        return {"ok": True, "restored": restored}
