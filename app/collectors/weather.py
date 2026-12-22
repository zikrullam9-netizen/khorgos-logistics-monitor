from __future__ import annotations

import warnings
from typing import Any

import requests

from .. import config
from ..database import now_bjt_iso

warnings.filterwarnings("ignore")

WMO_WEATHER_MAP = {
    0: ("晴朗", "☀️", "low"),
    1: ("大部晴朗", "🌤️", "low"),
    2: ("多云", "⛅", "low"),
    3: ("阴天", "☁️", "low"),
    45: ("大雾", "🌫️", "high"),
    48: ("冻雾/雾凇", "🌫️", "high"),
    51: ("小毛毛雨", "🌦️", "low"),
    53: ("中等毛毛雨", "🌦️", "low"),
    55: ("浓毛毛雨", "🌧️", "medium"),
    56: ("轻微冻雨", "🧊", "high"),
    57: ("强冻雨", "🧊", "critical"),
    61: ("小雨", "🌧️", "low"),
    63: ("中雨", "🌧️", "medium"),
    65: ("大雨", "⛈️", "high"),
    66: ("冻雨", "🧊", "high"),
    67: ("强冻雨", "🧊", "critical"),
    71: ("小雪", "🌨️", "medium"),
    73: ("中雪", "🌨️", "high"),
    75: ("大雪/暴雪", "❄️", "critical"),
    77: ("雪粒", "🌨️", "medium"),
    80: ("阵雨", "🌦️", "low"),
    81: ("强阵雨", "🌧️", "medium"),
    82: ("暴雨", "⛈️", "high"),
    85: ("阵雪", "🌨️", "medium"),
    86: ("强阵雪/暴风雪", "❄️", "critical"),
    95: ("雷暴", "⛈️", "high"),
    96: ("雷暴伴小冰雹", "⛈️", "critical"),
    99: ("强雷暴伴冰雹", "⛈️", "critical"),
}

RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
RISK_LABELS = {
    "low": "适宜通行",
    "medium": "关注气象",
    "high": "通行受限预警",
    "critical": "极端天气高危",
}


def _evaluate_node_risk(cur: dict[str, Any], daily: dict[str, Any]) -> tuple[str, list[str]]:
    warnings_list: list[str] = []
    code = int(cur.get("weather_code", 0) or 0)
    w_desc, _, base_risk = WMO_WEATHER_MAP.get(code, ("未知", "🌡️", "low"))
    risk = base_risk

    def bump(new_level: str) -> None:
        nonlocal risk
        if RISK_ORDER[new_level] > RISK_ORDER[risk]:
            risk = new_level

    temp = cur.get("temperature_2m")
    wind = cur.get("wind_speed_10m") or 0
    gust = cur.get("wind_gusts_10m") or 0
    vis = cur.get("visibility")
    snow_today = (daily.get("snowfall_sum") or [0])[0] or 0

    if base_risk in ("high", "critical"):
        warnings_list.append(f"当前{w_desc}，影响装卸与公路能见度")
    if gust >= 60 or wind >= 45:
        bump("critical")
        warnings_list.append(f"强风/阵风预警（阵风 {gust:.0f} km/h），高箱集卡及龙门吊作业风险高")
    elif gust >= 40 or wind >= 30:
        bump("high")
        warnings_list.append(f"大风提示（风速 {wind:.0f} / 阵风 {gust:.0f} km/h）")

    if vis is not None and vis < 1000:
        bump("critical")
        warnings_list.append(f"极低能见度（{vis:.0f} m），口岸公路可能限行")
    elif vis is not None and vis < 3000:
        bump("high")
        warnings_list.append(f"能见度偏低（{vis / 1000:.1f} km）")

    if temp is not None and temp <= -22:
        bump("high")
        warnings_list.append(f"极寒低温（{temp:.1f}°C），注意柴油标号、冷链保温及设备防冻")
    elif temp is not None and temp <= -15:
        bump("medium")
        warnings_list.append(f"严寒低温（{temp:.1f}°C），注意防寒防滑")

    if snow_today >= 8:
        bump("critical")
        warnings_list.append(f"今日预计强降雪（{snow_today:.1f} cm），警惕连霍高速及哈方公路积雪封路")
    elif snow_today >= 2:
        bump("high")
        warnings_list.append(f"今日有降雪（{snow_today:.1f} cm），注意路面结冰")

    return risk, warnings_list


def fetch_corridor_weather() -> dict[str, Any]:
    """Fetch real-time weather & 5-day forecast for all 4 Khorgos corridor nodes."""
    fetched_at = now_bjt_iso()
    lats = ",".join(str(n["lat"]) for n in config.CORRIDOR_NODES)
    lons = ",".join(str(n["lon"]) for n in config.CORRIDOR_NODES)
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lats}&longitude={lons}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
        "precipitation,weather_code,wind_speed_10m,wind_gusts_10m,visibility"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_sum,snowfall_sum,wind_speed_10m_max"
        "&timezone=Asia%2FShanghai&forecast_days=5"
    )
    session = requests.Session()
    if config.is_direct_no_proxy():
        session.trust_env = False
    try:
        resp = session.get(url, timeout=14, verify=False, headers={"User-Agent": config.USER_AGENT})
        resp.raise_for_status()
        raw = resp.json()
        if isinstance(raw, dict):
            raw = [raw]

        nodes_out: list[dict[str, Any]] = []
        overall_risk = "low"
        all_warnings: list[str] = []

        for meta, item in zip(config.CORRIDOR_NODES, raw):
            cur = item.get("current", {})
            daily = item.get("daily", {})
            code = int(cur.get("weather_code", 0) or 0)
            w_desc, w_icon, _ = WMO_WEATHER_MAP.get(code, ("未知", "🌡️", "low"))
            risk, warns = _evaluate_node_risk(cur, daily)

            if RISK_ORDER[risk] > RISK_ORDER[overall_risk]:
                overall_risk = risk
            for w in warns:
                all_warnings.append(f"[{meta['name']}] {w}")

            forecast = []
            dates = daily.get("time") or []
            for idx, d_str in enumerate(dates):
                dc = int((daily.get("weather_code") or [0] * len(dates))[idx] or 0)
                ddesc, dicon, _ = WMO_WEATHER_MAP.get(dc, ("未知", "🌡️", "low"))
                forecast.append(
                    {
                        "date": d_str[5:],
                        "desc": ddesc,
                        "icon": dicon,
                        "t_max": (daily.get("temperature_2m_max") or [None])[idx],
                        "t_min": (daily.get("temperature_2m_min") or [None])[idx],
                        "snow_cm": (daily.get("snowfall_sum") or [0])[idx] or 0,
                        "precip_mm": (daily.get("precipitation_sum") or [0])[idx] or 0,
                        "wind_max": (daily.get("wind_speed_10m_max") or [0])[idx] or 0,
                    }
                )

            vis_m = cur.get("visibility")
            nodes_out.append(
                {
                    **meta,
                    "weather_desc": w_desc,
                    "weather_icon": w_icon,
                    "temp_c": cur.get("temperature_2m"),
                    "feels_like_c": cur.get("apparent_temperature"),
                    "humidity_pct": cur.get("relative_humidity_2m"),
                    "wind_kmh": cur.get("wind_speed_10m"),
                    "gust_kmh": cur.get("wind_gusts_10m"),
                    "precip_mm": cur.get("precipitation"),
                    "visibility_km": round(vis_m / 1000, 1) if vis_m is not None else None,
                    "risk_level": risk,
                    "risk_label": RISK_LABELS[risk],
                    "warnings": warns,
                    "forecast": forecast,
                }
            )

        return {
            "status": "ok",
            "source_name": "Open-Meteo 实时气象卫星与数值预报",
            "fetched_at": fetched_at,
            "overall_risk": overall_risk,
            "overall_risk_label": RISK_LABELS[overall_risk],
            "warnings": all_warnings,
            "nodes": nodes_out,
            "error": None,
        }
    except Exception as exc:
        return {
            "status": "error",
            "source_name": "Open-Meteo 实时气象卫星与数值预报",
            "fetched_at": fetched_at,
            "overall_risk": "low",
            "overall_risk_label": "数据获取失败",
            "warnings": [],
            "nodes": [],
            "error": f"{type(exc).__name__}: {exc}",
        }
