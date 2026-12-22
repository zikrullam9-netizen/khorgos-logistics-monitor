from __future__ import annotations

import re
import warnings
from typing import Any

import requests
from bs4 import BeautifulSoup

from .. import config
from ..database import now_bjt_iso

warnings.filterwarnings("ignore")

RU_MONTH_MAP = {
    "янв": "01",
    "фев": "02",
    "мар": "03",
    "апр": "04",
    "май": "05",
    "мая": "05",
    "июн": "06",
    "июл": "07",
    "авг": "08",
    "сен": "09",
    "окт": "10",
    "ноя": "11",
    "дек": "12",
}

CARGORUQSAT_URL = "https://cgr.qoldau.kz/ru/start"


def _parse_tooltip(title_html: str, classes: list[str]) -> dict[str, Any]:
    clean = re.sub(r"<[^>]+>", " ", title_html or "")
    clean = re.sub(r"\s+", " ", clean).strip()

    date_m = re.search(r"на\s+(\d{1,2})\s+([а-яА-Яa-zA-Z]+)", clean)
    day_str = date_m.group(1).zfill(2) if date_m else "--"
    mon_raw = date_m.group(2).lower()[:3] if date_m else ""
    mon_num = RU_MONTH_MAP.get(mon_raw, "??")
    date_label = f"{mon_num}-{day_str}" if mon_num != "??" else clean[:10]
    date_cn = f"{int(mon_num)}月{int(day_str)}日" if mon_num != "??" and day_str.isdigit() else date_label

    m1 = re.search(r"1\s*МРП\s*:\s*(\d+)", clean)
    m100 = re.search(r"100\s*МРП\s*:\s*(\d+)", clean)
    mrp_1 = int(m1.group(1)) if m1 else 0
    mrp_100 = int(m100.group(1)) if m100 else 0

    level = 1
    for c in classes:
        lm = re.match(r"zag-level-(\d+)", c)
        if lm:
            level = int(lm.group(1))
            break

    return {
        "date": date_label,
        "date_cn": date_cn,
        "mrp_1": mrp_1,
        "mrp_100": mrp_100,
        "total_free": mrp_1 + mrp_100,
        "level": level,
    }


def _summarize_port(ru_name: str, days: list[dict[str, Any]]) -> dict[str, Any]:
    meta = config.CN_KZ_PORTS_MAP.get(
        ru_name,
        {
            "id": re.sub(r"[^a-z0-9]+", "_", ru_name.lower()).strip("_"),
            "cn_name": ru_name,
            "cn_port": ru_name,
            "kz_port": ru_name,
            "is_primary": "Хоргос" in ru_name or "Нур Жолы" in ru_name,
            "region": "中哈边境",
        },
    )

    today = days[0] if days else {"date": "--", "date_cn": "--", "mrp_1": 0, "mrp_100": 0, "level": 1}
    next7 = days[:7]
    next14 = days[:14]
    next30 = days[:30]

    first_1mrp_idx = next((i for i, d in enumerate(days) if d["mrp_1"] > 0), None)
    first_100mrp_idx = next((i for i, d in enumerate(days) if d["mrp_100"] > 0), None)

    if next14:
        lvl_weight = {1: 100, 2: 72, 3: 38, 4: 12}
        avg_cong = sum(lvl_weight.get(d["level"], 85) for d in next14) / len(next14)
        congestion_index = int(round(avg_cong))
    else:
        congestion_index = 0

    if congestion_index >= 85:
        status_label, status_level = "极度拥堵", "critical"
    elif congestion_index >= 60:
        status_label, status_level = "排号紧张", "high"
    elif congestion_index >= 35:
        status_label, status_level = "排队适中", "medium"
    else:
        status_label, status_level = "通行顺畅", "low"

    return {
        **meta,
        "ru_name": ru_name,
        "days_count": len(days),
        "today_date": today["date_cn"],
        "today_1mrp": today["mrp_1"],
        "today_100mrp": today["mrp_100"],
        "next7_1mrp_total": sum(d["mrp_1"] for d in next7),
        "next7_100mrp_total": sum(d["mrp_100"] for d in next7),
        "next30_1mrp_total": sum(d["mrp_1"] for d in next30),
        "next30_100mrp_total": sum(d["mrp_100"] for d in next30),
        "first_1mrp_date": days[first_1mrp_idx]["date_cn"] if first_1mrp_idx is not None else "60天内无空位",
        "first_100mrp_date": days[first_100mrp_idx]["date_cn"] if first_100mrp_idx is not None else "60天内无空位",
        "wait_days_1mrp": first_1mrp_idx if first_1mrp_idx is not None else 60,
        "wait_days_100mrp": first_100mrp_idx if first_100mrp_idx is not None else 60,
        "congestion_index": congestion_index,
        "status_label": status_label,
        "status_level": status_level,
        "days": days,
    }


def fetch_cargoruqsat_queue() -> dict[str, Any]:
    """Fetch live 60-day electronic queue slots for all 5 CN-KZ border checkpoints."""
    fetched_at = now_bjt_iso()
    session = requests.Session()
    if config.is_direct_no_proxy():
        session.trust_env = False
    try:
        resp = session.get(
            CARGORUQSAT_URL,
            timeout=18,
            verify=False,
            headers={"User-Agent": config.USER_AGENT, "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8"},
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        cn_flags = soup.select(".country-flag-cn")
        ports: list[dict[str, Any]] = []
        seen_names: set[str] = set()

        for flag in cn_flags:
            ru_name = flag.parent.get_text(" ", strip=True)
            if not ru_name or ru_name in seen_names:
                continue
            seen_names.add(ru_name)
            row = flag.find_parent("div", class_="row") or flag.parent.parent
            tooltips = row.find_all(attrs={"data-toggle": "tooltip"})
            days = [_parse_tooltip(el.get("title", ""), el.get("class") or []) for el in tooltips]
            ports.append(_summarize_port(ru_name, days))

        ports.sort(key=lambda p: (not p["is_primary"], p["congestion_index"]))
        primary = next((p for p in ports if p["is_primary"]), ports[0] if ports else None)

        return {
            "status": "ok" if ports else "empty",
            "source_name": "哈萨克斯坦 CarGoRuqsat 官方电子排队系统",
            "source_url": CARGORUQSAT_URL,
            "fetched_at": fetched_at,
            "primary": primary,
            "ports": ports,
            "error": None if ports else "未解析到中哈口岸排队数据",
        }
    except Exception as exc:
        return {
            "status": "error",
            "source_name": "哈萨克斯坦 CarGoRuqsat 官方电子排队系统",
            "source_url": CARGORUQSAT_URL,
            "fetched_at": fetched_at,
            "primary": None,
            "ports": [],
            "error": f"{type(exc).__name__}: {exc}",
        }
