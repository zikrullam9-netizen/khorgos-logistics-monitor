"""Analytics, China-Kazakhstan holiday alerts, road-vs-rail cost/transit planner, ISO 6346 validator & Windows autostart."""
from __future__ import annotations

import os
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from . import config
from .database import BJT

# =============================================================================
# 1. 中哈双边法定节假日与霍尔果斯口岸开关预警日历（2026–2028）
# =============================================================================
# impact: "closed" (公路口岸通常闭关或限流，铁路班列不停) | "busy" (节前集中抢号高峰)
CN_KZ_HOLIDAYS: list[dict[str, Any]] = [
    # 2026 年底
    {"date": "2026-12-16", "end": "2026-12-17", "side": "哈方", "name": "哈萨克斯坦独立日", "impact": "closed",
     "advice": "哈方努尔饶尔公路口岸节日期间可能调整通关或暂停查验，铁路班列正常换装；请提前 5 天锁定排号。"},
    # 2027 年
    {"date": "2027-01-01", "end": "2027-01-02", "side": "中哈双方", "name": "元旦假期", "impact": "closed",
     "advice": "中哈双边法定假日，公路口岸通常会安排闭关或缩减通关时段，请避开 1月1日–2日发车。"},
    {"date": "2027-02-06", "end": "2027-02-12", "side": "中方", "name": "中国春节假期", "impact": "closed",
     "advice": "春节前 10 天为霍尔果斯全年排号最高峰，公路口岸初一至初三惯例闭关，急货建议提前 2 周走铁路班列或分流。"},
    {"date": "2027-03-08", "end": "2027-03-08", "side": "哈方", "name": "哈国国际妇女节", "impact": "busy",
     "advice": "哈萨克斯坦法定公休日，公路通关窗口可能缩短，建议提前确认哈方清关代理值班安排。"},
    {"date": "2027-03-21", "end": "2027-03-23", "side": "哈方", "name": "哈萨克斯坦纳吾鲁孜节 (Nauryz)", "impact": "closed",
     "advice": "哈萨克斯坦最重要传统新年连休 3–5 天，哈方海关/仓库/银行普遍休假，公路口岸极易压车，务必提前清关。"},
    {"date": "2027-05-01", "end": "2027-05-05", "side": "中哈双方", "name": "五一劳动节 / 哈国民族团结日", "impact": "closed",
     "advice": "中哈双方假期重叠（含5月7日哈国保卫者日、5月9日胜利日），5月上旬公路排号极度紧张，建议提前锁定。"},
    {"date": "2027-05-07", "end": "2027-05-09", "side": "哈方", "name": "哈国祖国保卫者日 & 胜利日", "impact": "busy",
     "advice": "哈方连续公休，边境银行结汇与货场装卸效率下降，建议预留 2–3 天缓冲期。"},
    {"date": "2027-06-09", "end": "2027-06-09", "side": "中方", "name": "中国端午节", "impact": "busy",
     "advice": "中方公路口岸可能安排单日闭关或限时通关，铁路班列正常开行。"},
    {"date": "2027-07-06", "end": "2027-07-06", "side": "哈方", "name": "哈萨克斯坦首都日", "impact": "busy",
     "advice": "哈方法定假日，阿斯塔纳/阿拉木图收货仓与海关代理可能休假。"},
    {"date": "2027-08-30", "end": "2027-08-30", "side": "哈方", "name": "哈萨克斯坦宪法日", "impact": "busy",
     "advice": "哈方法定假日，请提前核对哈方收货与换装计划。"},
    {"date": "2027-09-15", "end": "2027-09-15", "side": "中方", "name": "中国中秋节", "impact": "busy",
     "advice": "中方传统节日，公路口岸可能单日调整放行节奏，建议提前申报。"},
    {"date": "2027-10-01", "end": "2027-10-07", "side": "中方", "name": "中国国庆黄金周", "impact": "closed",
     "advice": "国庆前一周公路排号激增、10月1日–3日公路口岸惯例闭关，中欧班列常态化不停运。"},
    {"date": "2027-10-25", "end": "2027-10-25", "side": "哈方", "name": "哈萨克斯坦共和国日", "impact": "closed",
     "advice": "哈方重要国庆假日，哈方公路海关与口岸机构放假，请注意错峰发运。"},
    {"date": "2027-12-16", "end": "2027-12-17", "side": "哈方", "name": "哈萨克斯坦独立日", "impact": "closed",
     "advice": "哈方法定长假，叠加年底备货高峰，建议提前 7 天预约 CarGoRuqsat 排号或改走中欧班列。"},
    # 2028 年初
    {"date": "2028-01-01", "end": "2028-01-02", "side": "中哈双方", "name": "2028 年元旦假期", "impact": "closed",
     "advice": "中哈双边元旦休关，公路请提前发运，铁路班列正常换装。"},
    {"date": "2028-01-26", "end": "2028-02-01", "side": "中方", "name": "2028 年中国春节", "impact": "closed",
     "advice": "春节前排号高峰，公路初一至初三惯例闭关，大宗货物建议提前走铁路。"},
]


def get_upcoming_holidays(limit: int = 8) -> dict[str, Any]:
    """Return upcoming CN-KZ border holidays with exact days-left countdown and alert banner."""
    today = datetime.now(BJT).date()
    upcoming: list[dict[str, Any]] = []
    for h in CN_KZ_HOLIDAYS:
        d_start = date.fromisoformat(h["date"])
        d_end = date.fromisoformat(h["end"])
        if d_end < today:
            continue
        days_until = (d_start - today).days
        is_ongoing = d_start <= today <= d_end
        status = "ongoing" if is_ongoing else ("urgent" if days_until <= 7 else ("soon" if days_until <= 21 else "normal"))
        upcoming.append({
            **h,
            "days_until": max(0, days_until),
            "is_ongoing": is_ongoing,
            "status": status,
        })

    upcoming.sort(key=lambda x: x["date"])
    top = upcoming[0] if upcoming else None
    banner = None
    if top:
        if top["is_ongoing"]:
            banner = {
                "level": "red",
                "title": f"正在假期中：{top['name']}（{top['side']}，{top['date']} 至 {top['end']}）",
                "advice": top["advice"],
                "days_until": 0,
            }
        elif top["days_until"] <= 7:
            banner = {
                "level": "red" if top["impact"] == "closed" else "amber",
                "title": f"口岸假期预警：距离「{top['name']}（{top['side']}）」仅剩 {top['days_until']} 天（{top['date']}）",
                "advice": top["advice"],
                "days_until": top["days_until"],
            }
        else:
            banner = {
                "level": "blue",
                "title": f"下一个中哈口岸重要假日：{top['name']}（{top['side']}，{top['date']}，还有 {top['days_until']} 天）",
                "advice": top["advice"],
                "days_until": top["days_until"],
            }
    return {
        "today": today.isoformat(),
        "next_holiday": top,
        "banner": banner,
        "upcoming": upcoming[:limit],
    }


# =============================================================================
# 2. 国际集装箱箱号 ISO 6346 校验位核验器
# =============================================================================
_ISO6346_LETTER_VALS: dict[str, int] = {}
_val = 10
for _ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    if _val % 11 == 0:
        _val += 1
    _ISO6346_LETTER_VALS[_ch] = _val
    _val += 1


def validate_iso6346_container(raw_no: str) -> dict[str, Any]:
    """Validate an ISO 6346 international shipping container number (e.g., CSNU1234565)."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", (raw_no or "")).upper()
    if not cleaned:
        return {"valid": False, "normalized": "", "message": "请输入集装箱号（如 CSNU1234565）"}
    if not re.match(r"^[A-Z]{4}\d{7}$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "message": f"格式不符：国际标准箱号应为 4 位英文字母 + 7 位数字（共 11 位），当前为 {len(cleaned)} 位。",
        }

    owner_code = cleaned[:3]
    category = cleaned[3]
    cat_desc = {"U": "标准货运集装箱", "J": "集装箱附属设备", "Z": "拖车与底盘"}.get(category, "非标准设备类别")

    total = 0
    for idx, ch in enumerate(cleaned[:10]):
        num = _ISO6346_LETTER_VALS[ch] if ch.isalpha() else int(ch)
        total += num * (2 ** idx)
    expected = (total % 11) % 10
    actual = int(cleaned[10])
    ok = actual == expected

    if ok:
        return {
            "valid": True,
            "normalized": f"{cleaned[:4]} {cleaned[4:10]}-{cleaned[10]}",
            "owner_code": owner_code,
            "category": category,
            "category_desc": cat_desc,
            "expected_check": expected,
            "actual_check": actual,
            "message": f"校验通过 ✓（箱主 {owner_code} · {cat_desc} · 校验位 {actual} 正确）",
        }
    return {
        "valid": False,
        "normalized": f"{cleaned[:4]} {cleaned[4:10]}-{cleaned[10]}",
        "owner_code": owner_code,
        "category": category,
        "category_desc": cat_desc,
        "expected_check": expected,
        "actual_check": actual,
        "message": f"校验位错误 ✕：末位输入为 {actual}，按 ISO 6346 计算应为 {expected}，请核对运单是否录错！",
    }


# =============================================================================
# 3. 中哈公铁联运时效与运费智能对比模型（联动实时排号 + 天气 + 中行汇率）
# =============================================================================
DESTINATIONS: dict[str, dict[str, Any]] = {
    "almaty": {
        "name": "阿拉木图（哈萨克斯坦）",
        "road_km_from_khorgos": 360,
        "road_drive_days": 1.5,
        "road_base_cny": 13500,
        "alt_extra_days": 1.8,
        "alt_extra_cny": 3200,
        "rail_days": 4.5,
        "rail_base_cny": 15800,
    },
    "astana": {
        "name": "阿斯塔纳（哈萨克斯坦）",
        "road_km_from_khorgos": 1480,
        "road_drive_days": 3.5,
        "road_base_cny": 24500,
        "alt_extra_days": 1.2,
        "alt_extra_cny": 2200,
        "rail_days": 6.0,
        "rail_base_cny": 21500,
    },
    "tashkent": {
        "name": "塔什干（乌兹别克斯坦）",
        "road_km_from_khorgos": 1180,
        "road_drive_days": 4.0,
        "road_base_cny": 27500,
        "alt_extra_days": 2.0,
        "alt_extra_cny": 3800,
        "rail_days": 7.0,
        "rail_base_cny": 24800,
    },
    "bishkek": {
        "name": "比什凯克（吉尔吉斯斯坦）",
        "road_km_from_khorgos": 620,
        "road_drive_days": 2.5,
        "road_base_cny": 18500,
        "alt_extra_days": 2.2,
        "alt_extra_cny": 3600,
        "rail_days": 6.5,
        "rail_base_cny": 22000,
    },
    "moscow": {
        "name": "莫斯科（俄罗斯）",
        "road_km_from_khorgos": 4300,
        "road_drive_days": 9.5,
        "road_base_cny": 62000,
        "alt_extra_days": 1.5,
        "alt_extra_cny": 2800,
        "rail_days": 13.0,
        "rail_base_cny": 36500,
    },
    "duisburg": {
        "name": "杜伊斯堡 / 马拉舍维奇（欧洲）",
        "road_km_from_khorgos": 6200,
        "road_drive_days": 14.0,
        "road_base_cny": 98000,
        "alt_extra_days": 1.5,
        "alt_extra_cny": 3500,
        "rail_days": 12.5,
        "rail_base_cny": 46000,
    },
}

CARGO_TYPES: dict[str, dict[str, Any]] = {
    "40hq": {"label": "40HQ 高柜 / 普货整车", "road_mult": 1.0, "rail_mult": 1.0, "rail_supported": True},
    "20gp": {"label": "20GP 小柜 / 标箱重货", "road_mult": 0.78, "rail_mult": 0.76, "rail_supported": True},
    "cold": {"label": "冷链温控车 / 果蔬生鲜", "road_mult": 1.38, "rail_mult": 1.48, "rail_supported": True},
    "auto": {"label": "商品车 / 新能源整车", "road_mult": 1.15, "rail_mult": 0.92, "rail_supported": True},
    "lcl": {"label": "零担拼箱（按吨/方计）", "road_mult": 0.42, "rail_mult": 0.48, "rail_supported": True},
}


def compare_road_vs_rail(
    overview: dict[str, Any],
    dest_key: str = "almaty",
    cargo_type: str = "40hq",
    weight_tons: float = 20.0,
    cargo_value_cny: float = 300000.0,
) -> dict[str, Any]:
    """Compare Khorgos direct road vs best alternative road port vs China-Europe/CA rail using live data."""
    dest = DESTINATIONS.get(dest_key, DESTINATIONS["almaty"])
    ctype = CARGO_TYPES.get(cargo_type, CARGO_TYPES["40hq"])
    weight_tons = max(1.0, min(68.0, float(weight_tons or 20.0)))
    cargo_value_cny = max(0.0, float(cargo_value_cny or 0.0))

    # Pull live FX
    fx_rates = {r["code"]: r for r in (overview.get("fx") or {}).get("rates", [])}
    kzt_per_cny = float((fx_rates.get("KZT") or {}).get("rate_per_cny") or 68.96)
    usd_cny = float((fx_rates.get("USD") or {}).get("cny_per_unit") or 6.72)

    # Pull live queue wait days
    q = overview.get("queue") or {}
    ports = q.get("ports") or []
    primary = q.get("primary") or {}
    alts = [p for p in ports if not p.get("is_primary")]
    best_alt = min(alts, key=lambda x: x.get("congestion_index", 99)) if alts else None

    kh_cong = int(primary.get("congestion_index") or 50)
    kh_wait_days = min(14.0, float(primary.get("wait_days_100mrp") or 0))
    if kh_wait_days == 0 and kh_cong >= 80:
        kh_wait_days = 2.5
    elif kh_wait_days == 0 and kh_cong >= 60:
        kh_wait_days = 1.0

    alt_name = (best_alt or {}).get("cn_name", "多斯特克 - 阿拉山口")
    alt_cong = int((best_alt or {}).get("congestion_index") or 45)
    alt_wait_days = min(10.0, float((best_alt or {}).get("wait_days_100mrp") or 0))

    # Live weather delay penalty
    w = overview.get("weather") or {}
    w_risk = str(w.get("overall_risk_label") or "")
    road_weather_delay = 1.5 if "高危" in w_risk else (0.5 if "注意" in w_risk else 0.0)

    rail = overview.get("railway") or {}
    rail_transfer = str((rail.get("transfer") or {}).get("label") or "换装作业正常高效")
    rail_weather_delay = 1.0 if ("限吊" in rail_transfer or "受阻" in rail_transfer) else 0.0

    # Weight adjustment factor
    w_factor = 1.0 if cargo_type == "lcl" else max(0.85, min(1.35, 0.72 + weight_tons / 65.0))
    if cargo_type == "lcl":
        w_factor = max(0.35, min(1.8, weight_tons / 8.0))

    # Plan A: Khorgos Direct Road
    kh_days = round(kh_wait_days + dest["road_drive_days"] + road_weather_delay + 0.8, 1)
    # Congestion premium (demurrage / 100 MRP urgent booking fee ~2500 CNY when crowded)
    kh_cong_surcharge = 2800 if kh_cong >= 80 else (1200 if kh_cong >= 60 else 0)
    kh_cost_cny = round(dest["road_base_cny"] * ctype["road_mult"] * w_factor + kh_cong_surcharge)

    # Plan B: Best Alternative CN-KZ Road Port
    alt_days = round(alt_wait_days + dest["road_drive_days"] + dest["alt_extra_days"] + road_weather_delay * 0.7 + 0.8, 1)
    alt_cost_cny = round((dest["road_base_cny"] + dest["alt_extra_cny"]) * ctype["road_mult"] * w_factor)

    # Plan C: China-Europe / Central Asia Freight Train via Khorgos -> Altynkol
    rail_days = round(dest["rail_days"] + rail_weather_delay + 1.5, 1)  # +1.5d集结/换装
    rail_cost_cny = round(dest["rail_base_cny"] * ctype["rail_mult"] * (1.0 if cargo_type != "lcl" else w_factor))

    # Insurance reference (~0.15% of cargo value)
    ins_cny = round(cargo_value_cny * 0.0015)

    def pack_plan(pid: str, title: str, badge: str, days: float, cost: int, highlights: list[str], risk: str) -> dict[str, Any]:
        total = cost + ins_cny
        return {
            "id": pid,
            "title": title,
            "badge": badge,
            "total_days": days,
            "freight_cny": cost,
            "insurance_cny": ins_cny,
            "total_cny": total,
            "total_usd": round(total / usd_cny, 1) if usd_cny > 0 else 0,
            "total_kzt": int(round(total * kzt_per_cny)),
            "highlights": highlights,
            "risk": risk,
            "recommended": False,
        }

    plans = [
        pack_plan(
            "khorgos_road",
            "方案 A：霍尔果斯公路直达",
            f"拥堵度 {kh_cong}/100",
            kh_days,
            kh_cost_cny,
            [
                f"预计排号等待 {kh_wait_days:.1f} 天 + 境外干线 {dest['road_drive_days']} 天",
                "门到门灵活直达，无需铁路二次短驳",
                f"含当前高峰排号/压车溢价约 ¥{kh_cong_surcharge}" if kh_cong_surcharge else "当前排号顺畅，无额外压车成本",
            ],
            "高危：当前霍尔果斯排号拥堵" if kh_cong >= 80 else ("中等：需关注实时天气" if road_weather_delay > 0 else "低风险"),
        ),
        pack_plan(
            "alt_road",
            f"方案 B：分流至「{alt_name}」",
            f"备选拥堵 {alt_cong}/100",
            alt_days,
            alt_cost_cny,
            [
                f"预计排号等待 {alt_wait_days:.1f} 天（绕行增耗约 {dest['alt_extra_days']} 天）",
                "避开霍尔果斯排队高峰，车队发运确定性更高",
                f"适合急货、冷链果蔬或霍尔果斯 7 日无号时切换",
            ],
            "低至中等：绕行里程略有增加",
        ),
        pack_plan(
            "rail",
            "方案 C：霍尔果斯中欧/中亚班列（公转铁）",
            rail_transfer,
            rail_days,
            rail_cost_cny,
            [
                f"班列干线约 {dest['rail_days']} 天 + 集结换装 1.5 天",
                "受公路排号与雨雪封路影响极小，大宗/远距极具性价比",
                "阿腾科里站宽准轨换装，支持 40HQ/20GP/JSQ 商品车专列",
            ],
            "低风险：全年稳定开行" if rail_weather_delay == 0 else "注意：阿腾科里大风可能影响换装节奏",
        ),
    ]

    # Pick smartest recommendation balancing speed + cost
    best_plan = min(plans, key=lambda x: x["total_days"] * 2200 + x["total_cny"] * 0.65)
    best_plan["recommended"] = True

    return {
        "destination": dest["name"],
        "cargo_type_label": ctype["label"],
        "weight_tons": weight_tons,
        "cargo_value_cny": cargo_value_cny,
        "fx_ref": {"usd_cny": round(usd_cny, 4), "kzt_per_cny": round(kzt_per_cny, 2)},
        "weather_note": f"当前全走廊气象「{w_risk or '适宜通行'}」，已自动计入时效浮动",
        "recommended_id": best_plan["id"],
        "recommended_reason": f"综合当前实时排号、天气与三币种运费测算，优先推荐【{best_plan['title']}】（约 {best_plan['total_days']} 天，合计约 ¥{best_plan['total_cny']:,}）。",
        "plans": plans,
    }


# =============================================================================
# 4. Windows 开机自动启动（HKCU Run 注册表，零管理员权限）
# =============================================================================
def _autostart_reg_name() -> str:
    return f"KhorgosLogisticsMonitor_{config.EDITION.upper()}"


def _autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    entry = "entry_cn.py" if config.EDITION == "cn" else "entry_global.py"
    entry_path = Path(config.BASE_DIR) / entry
    pyw = Path(sys.executable).with_name("pythonw.exe")
    py_exe = str(pyw) if pyw.exists() else sys.executable
    return f'"{py_exe}" "{entry_path}"'


def get_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, _autostart_reg_name())
            return bool(val)
    except Exception:
        return False


def set_autostart_enabled(enabled: bool) -> dict[str, Any]:
    if os.name != "nt":
        return {"ok": False, "enabled": False, "message": "仅 Windows 系统支持一键开机自启"}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            name = _autostart_reg_name()
            if enabled:
                cmd = _autostart_command()
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, cmd)
                return {"ok": True, "enabled": True, "message": "已开启 Windows 开机自动启动", "command": cmd}
            else:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
                return {"ok": True, "enabled": False, "message": "已关闭 Windows 开机自动启动"}
    except Exception as exc:
        return {"ok": False, "enabled": get_autostart_enabled(), "message": f"设置失败：{exc}"}
