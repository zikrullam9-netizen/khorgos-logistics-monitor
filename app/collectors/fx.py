from __future__ import annotations

import warnings
from typing import Any

import requests
from bs4 import BeautifulSoup

from .. import config
from ..database import now_bjt_iso

warnings.filterwarnings("ignore")

BOC_WHPJ_URL = "https://www.boc.cn/sourcedb/whpj/"
FX_ENDPOINTS = [
    "https://open.er-api.com/v6/latest/CNY",
    "https://api.exchangerate-api.com/v4/latest/CNY",
]


def _make_session() -> requests.Session:
    s = requests.Session()
    if config.is_direct_no_proxy():
        s.trust_env = False
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


def _fetch_boc_rates(session: requests.Session) -> tuple[dict[str, dict[str, Any]], str]:
    """Fetch official Bank of China (中国银行) foreign exchange table (per 100 foreign units -> CNY)."""
    out: dict[str, dict[str, Any]] = {}
    updated_at = ""
    try:
        resp = session.get(BOC_WHPJ_URL, timeout=12, verify=False)
        resp.raise_for_status()
        resp.encoding = "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")
        boc_map = {c["boc_name"]: c for c in config.FX_CURRENCIES if c.get("boc_name")}
        for tr in soup.select("table tr"):
            tds = [td.get_text(strip=True) for td in tr.select("td")]
            if len(tds) < 7:
                continue
            cname = tds[0]
            if cname not in boc_map:
                continue
            meta = boc_map[cname]
            # BOC columns: [货币名称, 现汇买入价, 现钞买入价, 现汇卖出价, 现钞卖出价, 中行折算价, 发布时间]
            # All BOC prices are CNY per 100 units of foreign currency!
            def _to_f(val: str) -> float | None:
                try:
                    return float(val) if val else None
                except ValueError:
                    return None

            buy_100 = _to_f(tds[1]) or _to_f(tds[2])
            sell_100 = _to_f(tds[3]) or _to_f(tds[4])
            mid_100 = _to_f(tds[5]) or ((buy_100 + sell_100) / 2 if buy_100 and sell_100 else None)
            if not mid_100 or mid_100 <= 0:
                continue

            updated_at = tds[6] or updated_at
            # 1 CNY = 100 / mid_100 foreign currency
            rate_per_cny = 100.0 / mid_100
            scale = meta["unit"] / 100.0
            out[meta["code"]] = {
                "rate_per_cny": round(rate_per_cny, 4),
                "cny_per_unit": round(mid_100 * scale, 4),
                "boc_buy": round(buy_100 * scale, 4) if buy_100 else None,
                "boc_sell": round(sell_100 * scale, 4) if sell_100 else None,
                "provider": "中国银行牌价",
            }
    except Exception:
        pass
    return out, updated_at


def _fetch_er_api_rates(session: requests.Session) -> tuple[dict[str, float], str, str]:
    last_err = ""
    for url in FX_ENDPOINTS:
        try:
            resp = session.get(url, timeout=12, verify=False)
            resp.raise_for_status()
            data = resp.json()
            raw_rates = data.get("rates") or {}
            if raw_rates:
                updated = data.get("time_last_update_utc") or data.get("date") or ""
                return raw_rates, updated, ""
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
    return {}, "", last_err


def fetch_fx_rates(previous_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch live cross-border logistics FX rates anchored to CNY.
    In China Domestic Edition, prioritizes official Bank of China (中行外汇牌价) for KZT/USD/EUR/RUB.
    """
    fetched_at = now_bjt_iso()
    prev_map: dict[str, float] = {}
    if previous_snapshot:
        for item in previous_snapshot.get("rates", []):
            prev_map[item["code"]] = float(item["rate_per_cny"])

    session = _make_session()
    boc_rates: dict[str, dict[str, Any]] = {}
    boc_updated = ""
    if config.EDITION == "cn":
        boc_rates, boc_updated = _fetch_boc_rates(session)

    er_rates, er_updated, er_err = _fetch_er_api_rates(session)

    out_rates: list[dict[str, Any]] = []
    for cur in config.FX_CURRENCIES:
        code = cur["code"]
        unit = cur["unit"]
        boc_info = boc_rates.get(code)
        if boc_info:
            r_float = boc_info["rate_per_cny"]
            cny_per_unit = boc_info["cny_per_unit"]
            boc_buy = boc_info["boc_buy"]
            boc_sell = boc_info["boc_sell"]
            provider = boc_info["provider"]
        else:
            raw_r = er_rates.get(code)
            if not raw_r:
                continue
            r_float = round(float(raw_r), 4)
            cny_per_unit = round(unit / float(raw_r), 4)
            boc_buy = None
            boc_sell = None
            provider = "国际中间价"

        prev_r = prev_map.get(code)
        change_pct = 0.0
        if prev_r and prev_r > 0:
            change_pct = round(((r_float - prev_r) / prev_r) * 100.0, 3)

        out_rates.append(
            {
                "code": code,
                "name": cur["name"],
                "symbol": cur["symbol"],
                "unit": unit,
                "primary": cur["primary"],
                "rate_per_cny": r_float,
                "cny_per_unit": cny_per_unit,
                "boc_buy": boc_buy,
                "boc_sell": boc_sell,
                "provider": provider,
                "change_pct": change_pct,
            }
        )

    if out_rates:
        source_name = (
            "中国银行官方外汇牌价 + 国际外汇中间价（国内直连）"
            if boc_rates
            else "Open Exchange Rates (国际外汇中间价)"
        )
        return {
            "status": "ok",
            "base": "CNY",
            "has_boc": bool(boc_rates),
            "source_name": source_name,
            "source_updated_at": boc_updated or er_updated or fetched_at,
            "fetched_at": fetched_at,
            "rates": out_rates,
            "error": None,
        }

    return {
        "status": "error",
        "base": "CNY",
        "has_boc": False,
        "source_name": "跨境结算汇率数据源",
        "source_updated_at": "",
        "fetched_at": fetched_at,
        "rates": [],
        "error": er_err or "汇率数据源暂不可用",
    }
