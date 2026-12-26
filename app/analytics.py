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


# =============================================================================
# 5. 霍尔果斯核心进出口 HS 税则编码速查 & 4 场景通关单证核对清单 (v1.7.0)
# =============================================================================
KHORGOS_HS_CODES: list[dict[str, str]] = [
    {"hs": "8703.80 / 8703.23", "name": "新能源汽车 / 燃油乘用车（商品车出口）", "dir": "出口主力", "supervision": "出口许可证（部分二手车）、3C/出口检验、VIN 车架号清单", "tip": "霍尔果斯公路自驾出口与铁路 JSQ 笼车专列均为全国核心通道，需提前核验哈方 E-PTS 电子车辆护照要求。"},
    {"hs": "8541.43", "name": "光伏电池组件 / 太阳能发电板", "dir": "出口主力", "supervision": "常规商检与装箱单证，无出口配额", "tip": "中欧班列西通道高频货类，注意防水防震木托熏蒸标识（IPPC）。"},
    {"hs": "2836.91", "name": "碳酸锂 / 锂电正极化工材料", "dir": "出口主力", "supervision": "危包证 / MSDS 化学品安全技术说明书", "tip": "铁路及公路跨境运输需提前确认危化品运输资质与包装等级。"},
    {"hs": "7214 / 7208", "name": "螺纹钢 / 热轧卷板（基建钢材）", "dir": "出口主力", "supervision": "原产地证、质检报告、装箱重量明细", "tip": "重货优先考虑中欧/中亚班列 20GP 标箱或敞车，避开公路超限核查。"},
    {"hs": "0808.10", "name": "鲜苹果 / 新疆特色生鲜果蔬", "dir": "出口主力", "supervision": "出境植物检疫证书、冷链温控记录、出口果园/包装厂注册号", "tip": "走霍尔果斯农副产品「绿色通道」快速查验放行，建议提前锁定 CarGoRuqsat 排号或走巴克图绿通。"},
    {"hs": "0813.40", "name": "新疆红枣 / 干果坚果", "dir": "出口主力", "supervision": "植物检疫证、食品卫生证、俄语/哈语合规外包装标签", "tip": "进入欧亚经济联盟（EAEU）需加贴 EAC 认证标识。"},
    {"hs": "5208 / 6109", "name": "新疆棉布 / 纺织服装与百货", "dir": "出口主力", "supervision": "原产地证、发票装箱单、EAEU 轻工 EAC 符合性声明", "tip": "跨境电商与小商品班列主力，单品 SKU 繁多时建议提前做电子归类预申报。"},
    {"hs": "3901 / 3902 / 3904", "name": "聚乙烯 (PE) / 聚丙烯 (PP) / PVC 树脂", "dir": "出口主力", "supervision": "非危化工鉴定报告、原产地证", "tip": "新疆优势化工产能直供中亚建材与包装厂，铁路散改集成本优势显著。"},
    {"hs": "7403.11", "name": "精炼电解铜（自哈萨克斯坦进口）", "dir": "进口主力", "supervision": "进口自动许可证（如有）、原产地证、品质/重量检验报告", "tip": "哈萨克斯坦核心大宗进口品类，多经铁路阿腾科里换装入华，关注上期所铜价与中行美元牌价。"},
    {"hs": "7901 / 7601", "name": "精炼锌锭 / 未锻轧铝（中亚有色金属）", "dir": "进口主力", "supervision": "入境检验检疫、提单/铁路运单、成分化验单", "tip": "通过霍尔果斯「智慧铁路口岸 + 属地快速通关」可大幅压缩口岸滞留。"},
    {"hs": "1001.99", "name": "哈萨克斯坦小麦 / 食用面粉", "dir": "进口主力", "supervision": "进境动植物检疫许可证、关税配额证、哈方官方植检证、指定监管场地", "tip": "须通过海关总署准入名单内的哈方粮食企业出口，在霍尔果斯进境粮食指定监管场地查验。"},
    {"hs": "1512 / 1514", "name": "葵花籽油 / 菜籽油（中亚食用植物油）", "dir": "进口主力", "supervision": "境外生产企业 CIFER 注册编号、官方卫生证、中文标签备案", "tip": "液袋集装箱（Flexitank）经中亚班列进口增长极快，入冬需防低温凝固。"},
    {"hs": "2601.11", "name": "铁矿砂及其精矿（球团）", "dir": "进口主力", "supervision": "放射性检测、品质重量检验证、进口大宗先放后检", "tip": "重质大宗全部依赖铁路口岸，关注阿腾科里换装站大风限吊预警。"},
]

CUSTOMS_CHECKLISTS: dict[str, dict[str, Any]] = {
    "road_general": {
        "title": "公路整车 / TIR 出境核对清单",
        "desc": "经霍尔果斯公路口岸 ➔ 哈方努尔饶尔（Nur Zholy）出境必备",
        "items": [
            "哈萨克斯坦 CarGoRuqsat 电子排号预约确认单（核对车牌号、挂车号与时段）",
            "国际公路货物运输合同单（CMR 运单）或 TIR 国际公路运输证",
            "商业发票（Commercial Invoice）与装箱单（Packing List，中/俄或中/英双语）",
            "中国海关出口报关单及电子放行回执（单一窗口已申报）",
            "原产地证明书（CO）及收货方要求的 EAC / 质检合格文件",
            "国际道路运输行车许可证、车辆保险（哈国绿卡）及司机护照/签证核验",
        ],
    },
    "rail_ce": {
        "title": "中欧 / 中亚班列铁路发运核对清单",
        "desc": "经霍尔果斯国境站 ➔ 阿腾科里（Altynkol）宽轨换装必备",
        "items": [
            "国际铁路货物联运运单（SMGS 运单，仔细核对收发站代码与品名 HS 编码）",
            "集装箱号 ISO 6346 校验核对无误 + 铅封号拍照留档",
            "95306 铁路货运平台预申报及「铁路快通」转关审批回执",
            "双语商业发票、装箱单及箱内货物加固/偏载合格证明（防止阿腾科里甩箱）",
            "非危鉴定报告 / MSDS（含电池、化工品、液体货类必备）",
            "木质包装 IPPC 熏蒸标识核查（出口欧洲严查无标原木托盘）",
        ],
    },
    "auto_export": {
        "title": "国产商品车 / 二手车经霍尔果斯出口核对清单",
        "desc": "公路笼车/自驾出境或铁路 JSQ 专列出口中亚/俄罗斯",
        "items": [
            "整车 VIN 车架号与发动机号逐台核对清册（与报关单 100% 一致）",
            "新车出口授权书 / 二手车出口许可证及车辆注销/转移登记证明",
            "车辆合格证、采购发票及新能源车动力电池安全运输声明（UN3171）",
            "哈方/俄方 SBKTS 车辆安全认证与 E-PTS 电子护照预审资料",
            "CarGoRuqsat 商品车通道排号（或 JSQ 铁路笼车计划号）确认",
        ],
    },
    "agri_green": {
        "title": "农副产品 / 新疆鲜果蔬菜「绿色通道」清单",
        "desc": "高时效冷链生鲜走霍尔果斯 / 巴克图农副绿通专用",
        "items": [
            "海关出具的《植物检疫证书》（Phytosanitary Certificate）正本",
            "出口果园及包装厂海关注册登记编号（确保在哈方/俄方准入清单内）",
            "冷链车厢预冷达标与全程温度记录仪启动核验",
            "外包装俄语/哈语品名、产地、净重、生产日期及批号标签核查",
            "优先核查霍尔果斯与巴克图双口岸实时排号，遇拥堵立即启用备选绿通",
        ],
    },
}


# =============================================================================
# 6. A4 专业汇报打印 / PDF 导出 HTML 生成器 (v1.7.0)
# =============================================================================
def build_printable_report_html(ov: dict[str, Any]) -> str:
    """Build a crisp A4 print-ready executive report page (supports browser Print -> Save as PDF)."""
    import html as _html
    from .wechat import build_executive_summary

    esc = _html.escape
    ts = (ov.get("runtime") or {}).get("last_refresh_at") or ov.get("server_time") or ""
    score = ov.get("corridor_health_score", "--")
    q = ov.get("queue") or {}
    ports = q.get("ports") or []
    w = ov.get("weather") or {}
    nodes = w.get("nodes") or []
    fx = ov.get("fx") or {}
    fx_rates = fx.get("rates") or []
    rail = ov.get("railway") or {}
    rk = rail.get("kpis") or {}
    rt = rail.get("transfer") or {}
    comm = ov.get("commodities") or {}
    comm_items = comm.get("items") or []
    holidays = get_upcoming_holidays(4)
    summary_pts = build_executive_summary(ov)

    port_rows = []
    for p in ports:
        n7 = (p.get("next7_1mrp_total") or 0) + (p.get("next7_100mrp_total") or 0)
        port_rows.append(
            f"<tr><td>{'★ ' if p.get('is_primary') else ''}{esc(str(p.get('cn_name','')))}</td>"
            f"<td><b>{p.get('congestion_index',0)}/100</b>（{esc(str(p.get('status_label','')))}）</td>"
            f"<td>{p.get('today_1mrp',0)} / {p.get('today_100mrp',0)}</td>"
            f"<td>{n7} 个</td><td>{esc(str(p.get('first_100mrp_date','--')))}</td></tr>"
        )

    comm_rows = []
    for c in comm_items[:12]:
        chg = float(c.get("change_pct") or 0)
        col = "#d92d20" if chg > 0 else ("#0f8a5f" if chg < 0 else "#475569")
        comm_rows.append(
            f"<tr><td>{'进口' if c.get('direction')=='import' else '出口'}</td>"
            f"<td><b>{esc(str(c.get('name_zh','')))}</b></td>"
            f"<td>{c.get('price')} {esc(str(c.get('unit_zh','')))}</td>"
            f"<td style='color:{col};font-weight:700;'>{chg:+.2f}%</td>"
            f"<td>${c.get('price_usd','--')}</td><td>{esc(str(c.get('exchange','')))}</td></tr>"
        )

    fx_rows = []
    for r in fx_rates[:5]:
        fx_rows.append(
            f"<tr><td><b>{esc(str(r['code']))}</b> {esc(str(r['name']))}</td>"
            f"<td>1 元 = {r['rate_per_cny']}</td>"
            f"<td>{r['unit']} {r['code']} = {r['cny_per_unit']} 元</td>"
            f"<td>{esc(str(r.get('provider','')))}</td></tr>"
        )

    w_rows = []
    for n in nodes:
        w_rows.append(
            f"<tr><td><b>{esc(str(n.get('name','')))}</b></td>"
            f"<td>{n.get('temp_c','--')}°C · {esc(str(n.get('weather_desc','')))}</td>"
            f"<td>阵风 {n.get('gust_kmh','--')} km/h</td>"
            f"<td>能见度 {n.get('visibility_km','--')} km</td>"
            f"<td>{esc(str(n.get('risk_label','')))}</td></tr>"
        )

    sum_blocks = "".join(
        f"<div class='sum-item'><b>{idx}. {esc(pt['tag'])}：</b>{esc(pt['text'])}</div>"
        for idx, pt in enumerate(summary_pts, 1)
    )

    hol_banner = holidays.get("banner")
    hol_html = (
        f"<div class='hol-box'><b>节假日与闭关提醒：</b>{esc(hol_banner['title'])} —— {esc(hol_banner['advice'])}</div>"
        if hol_banner
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>霍尔果斯口岸国际物流监测日报 - {esc(str(ts)[:10])}</title>
  <style>
    @page {{ size: A4; margin: 14mm 14mm 14mm 14mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 24px;
      font-family: "Microsoft YaHei", "PingFang SC", -apple-system, sans-serif;
      color: #111827; background: #eef2f7; font-size: 12.5px; line-height: 1.55;
    }}
    .print-bar {{
      max-width: 820px; margin: 0 auto 14px; display: flex; justify-content: space-between; align-items: center;
      padding: 10px 16px; background: #0f2b5b; color: #fff; border-radius: 10px;
    }}
    .print-bar button {{
      background: #165dff; color: #fff; border: none; padding: 7px 18px; border-radius: 7px;
      font-weight: 700; font-size: 13px; cursor: pointer;
    }}
    .sheet {{
      max-width: 820px; margin: 0 auto; background: #fff; padding: 26px 28px;
      border-radius: 10px; box-shadow: 0 4px 20px rgba(15,23,42,0.08);
    }}
    .doc-head {{
      display: flex; justify-content: space-between; align-items: flex-end;
      border-bottom: 2.5px solid #0f2b5b; padding-bottom: 12px; margin-bottom: 14px;
    }}
    .doc-title {{ font-size: 21px; font-weight: 800; color: #0f2b5b; }}
    .doc-meta {{ font-size: 11.5px; color: #64748b; text-align: right; }}
    .hol-box {{
      padding: 8px 12px; border-radius: 7px; background: #fef2f2; border: 1px solid #fecaca;
      color: #991b1b; font-size: 12px; margin-bottom: 14px;
    }}
    .kpi-strip {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px; }}
    .kpi-b {{ border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; background: #f8fafc; }}
    .kpi-b .l {{ font-size: 11px; color: #64748b; }}
    .kpi-b .v {{ font-size: 19px; font-weight: 800; color: #0f2b5b; margin-top: 2px; }}
    h2 {{
      font-size: 14px; font-weight: 800; color: #0f2b5b; margin: 16px 0 7px;
      padding-left: 9px; border-left: 4px solid #165dff;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 10px; }}
    th, td {{ border: 1px solid #e2e8f0; padding: 6px 8px; text-align: left; }}
    th {{ background: #f1f5f9; font-weight: 700; color: #334155; }}
    .sum-box {{
      border: 1.5px solid #93c5fd; background: #f8fbff; border-radius: 8px; padding: 12px 14px; margin-top: 12px;
    }}
    .sum-item {{ margin-bottom: 6px; }}
    .sum-item:last-child {{ margin-bottom: 0; }}
    .foot {{ margin-top: 16px; padding-top: 8px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8; text-align: center; }}
    @media print {{
      body {{ background: #fff; padding: 0; }}
      .print-bar {{ display: none !important; }}
      .sheet {{ box-shadow: none; padding: 0; max-width: 100%; }}
    }}
  </style>
</head>
<body>
  <div class="print-bar">
    <span>A4 专业汇报排版已就绪（点击右侧按钮可直接打印或选择「另存为 PDF」）</span>
    <button onclick="window.print()">打印 / 另存为 PDF</button>
  </div>
  <div class="sheet">
    <div class="doc-head">
      <div>
        <div class="doc-title">霍尔果斯口岸国际物流全维度监测日报</div>
        <div style="font-size:12px;color:#475569;margin-top:3px;">公路 CarGoRuqsat 排号 · 中欧班列 · 进出口商品价格 · 走廊气象 · 中行牌价</div>
      </div>
      <div class="doc-meta">
        <div>数据时间（北京时间）：{esc(str(ts))}</div>
        <div>走廊综合畅通评分：<b>{score} / 100</b></div>
      </div>
    </div>

    {hol_html}

    <div class="kpi-strip">
      <div class="kpi-b"><div class="l">走廊综合畅通评分</div><div class="v">{score}/100</div></div>
      <div class="kpi-b"><div class="l">霍尔果斯公路拥堵度</div><div class="v">{(q.get('primary') or {}).get('congestion_index','--')}/100</div></div>
      <div class="kpi-b"><div class="l">中欧（中亚）班列年内累计</div><div class="v">{esc(str(rk.get('ytd_label','9,000+ 列')))}</div></div>
      <div class="kpi-b"><div class="l">进出口商品实时监测</div><div class="v">{comm.get('count',0)} 种</div></div>
    </div>

    <h2>一、中哈 5 大公路口岸 CarGoRuqsat 电子排号实况</h2>
    <table>
      <thead><tr><th>口岸名称</th><th>拥堵指数 / 状态</th><th>今日余号 (1/100 MRP)</th><th>未来7日总余号</th><th>最早可约 (100 MRP)</th></tr></thead>
      <tbody>{''.join(port_rows)}</tbody>
    </table>

    <h2>二、中欧（中亚）班列运行概况</h2>
    <div style="font-size:12px;margin-bottom:8px;">
      常态化开行线路 <b>{rk.get('routes_count',91)} 条</b>（覆盖 {rk.get('countries_count',18)} 国 {rk.get('cities_count',46)} 城，含 {rk.get('timetable_routes',4)} 条全程时刻表），日均约 <b>{rk.get('avg_daily_trains','--')} 列</b>；阿腾科里换装站当前状态：<b>{esc(str(rt.get('label','正常高效')))}</b>（{esc(str(rt.get('detail','')))}）。
    </div>

    <h2>三、重点进出口商品实时价格（节选前 12 种）</h2>
    <table>
      <thead><tr><th>方向</th><th>商品名称</th><th>最新报价</th><th>日涨跌幅</th><th>折合美元</th><th>交易所</th></tr></thead>
      <tbody>{''.join(comm_rows)}</tbody>
    </table>

    <h2>四、走廊 4 节点实时气象与跨境结算汇率</h2>
    <table>
      <thead><tr><th>监测节点</th><th>实时天气</th><th>阵风</th><th>能见度</th><th>通行评级</th></tr></thead>
      <tbody>{''.join(w_rows)}</tbody>
    </table>
    <table>
      <thead><tr><th>币种</th><th>1 元人民币兑换</th><th>外币折合人民币</th><th>数据源</th></tr></thead>
      <tbody>{''.join(fx_rows)}</tbody>
    </table>

    <h2>五、本期霍尔果斯口岸综合研判与操作建议</h2>
    <div class="sum-box">{sum_blocks}</div>

    <div class="foot">由「霍尔果斯口岸国际物流实时监测中心」自动生成 · 数据实时直连各官方及公开权威接口</div>
  </div>
</body>
</html>"""


# =============================================================================
# 7. 中哈进出口「关税 + 增值税 + 落地总成本 & 报价」核算模型 (v1.9.0)
# =============================================================================
TAX_PRESETS: dict[str, dict[str, Any]] = {
    "export_kz_general": {"label": "出口哈萨克斯坦 · 普货/机电百货（EAEU 约 5% 关税 + 哈国 12% VAT）", "direction": "export_kz", "duty_pct": 5.0, "vat_pct": 12.0},
    "export_kz_auto": {"label": "出口哈萨克斯坦 · 商品车/新能源车（参考 15% 关税 + 12% VAT）", "direction": "export_kz", "duty_pct": 15.0, "vat_pct": 12.0},
    "export_kz_steel": {"label": "出口哈萨克斯坦 · 建材钢材/化工树脂（参考 5% 关税 + 12% VAT）", "direction": "export_kz", "duty_pct": 5.0, "vat_pct": 12.0},
    "export_kz_agri": {"label": "出口哈萨克斯坦 · 新疆果蔬/农副（参考 3% 关税 + 12% VAT）", "direction": "export_kz", "duty_pct": 3.0, "vat_pct": 12.0},
    "import_cn_metals": {"label": "自哈国进口入华 · 电解铜/铝/锌矿产（0% 关税 + 中国 13% VAT）", "direction": "import_cn", "duty_pct": 0.0, "vat_pct": 13.0},
    "import_cn_agri": {"label": "自哈国进口入华 · 小麦/葵花籽油/粮油（参考 1%–9% 关税 + 中国 9% VAT）", "direction": "import_cn", "duty_pct": 5.0, "vat_pct": 9.0},
}


def calculate_landed_cost(
    overview: dict[str, Any],
    preset_key: str = "export_kz_general",
    goods_value_cny: float = 200000.0,
    freight_cny: float = 18000.0,
    insurance_cny: float = 500.0,
    broker_fee_cny: float = 3500.0,
    duty_pct: float | None = None,
    vat_pct: float | None = None,
    margin_pct: float = 12.0,
    quantity_tons: float = 20.0,
) -> dict[str, Any]:
    """Calculate customs duty, VAT, total landed cost, and customer quote across CNY/USD/KZT/RUB."""
    preset = TAX_PRESETS.get(preset_key, TAX_PRESETS["export_kz_general"])
    d_pct = float(preset["duty_pct"] if duty_pct is None else duty_pct)
    v_pct = float(preset["vat_pct"] if vat_pct is None else vat_pct)
    goods_value_cny = max(0.0, float(goods_value_cny))
    freight_cny = max(0.0, float(freight_cny))
    insurance_cny = max(0.0, float(insurance_cny))
    broker_fee_cny = max(0.0, float(broker_fee_cny))
    margin_pct = max(0.0, min(80.0, float(margin_pct)))
    quantity_tons = max(0.01, float(quantity_tons or 1.0))

    # Customs value (CIF / DAP border) = Goods + Freight + Insurance
    customs_value = goods_value_cny + freight_cny + insurance_cny
    duty_cny = round(customs_value * (d_pct / 100.0), 2)
    # Standard VAT base = Customs Value + Duty
    vat_cny = round((customs_value + duty_cny) * (v_pct / 100.0), 2)
    total_tax_cny = round(duty_cny + vat_cny, 2)
    landed_cost_cny = round(customs_value + total_tax_cny + broker_fee_cny, 2)
    quote_cny = round(landed_cost_cny * (1.0 + margin_pct / 100.0), 2)
    profit_cny = round(quote_cny - landed_cost_cny, 2)
    unit_landed_cny = round(landed_cost_cny / quantity_tons, 2)
    unit_quote_cny = round(quote_cny / quantity_tons, 2)

    # Pull live FX
    fx_rates = {r["code"]: r for r in (overview.get("fx") or {}).get("rates", [])}
    kzt_per_cny = float((fx_rates.get("KZT") or {}).get("rate_per_cny") or 68.0)
    usd_cny = float((fx_rates.get("USD") or {}).get("cny_per_unit") or 6.71)
    rub_per_cny = float((fx_rates.get("RUB") or {}).get("rate_per_cny") or 12.2)

    def multi_fx(cny: float) -> dict[str, Any]:
        return {
            "cny": round(cny, 2),
            "usd": round(cny / usd_cny, 2) if usd_cny > 0 else 0,
            "kzt": int(round(cny * kzt_per_cny)),
            "rub": int(round(cny * rub_per_cny)),
        }

    q_fx = multi_fx(quote_cny)
    l_fx = multi_fx(landed_cost_cny)
    dir_txt = "出口哈萨克斯坦/中亚（DDP/完税落地参考）" if preset["direction"] == "export_kz" else "自哈萨克斯坦进口入华（完税到岸参考）"

    copy_quote_text = (
        f"【霍尔果斯跨境贸易报价单参考】\n"
        f"贸易方向：{dir_txt}\n"
        f"货值：¥{goods_value_cny:,.2f} ｜ 跨境运费+保险：¥{freight_cny + insurance_cny:,.2f}\n"
        f"预估关税({d_pct}%) + 增值税({v_pct}%)：¥{total_tax_cny:,.2f} ｜ 清关杂费：¥{broker_fee_cny:,.2f}\n"
        f"完税落地总成本：¥{landed_cost_cny:,.2f}（约 ${l_fx['usd']:,.2f} / {l_fx['kzt']:,} ₸）\n"
        f"含 {margin_pct}% 毛利对外报价：¥{quote_cny:,.2f} ｜ ${q_fx['usd']:,.2f} ｜ {q_fx['kzt']:,} KZT ｜ {q_fx['rub']:,} RUB\n"
        f"折合单吨报价：¥{unit_quote_cny:,.2f}/吨（参考汇率 1USD={usd_cny:.4f}CNY，1CNY={kzt_per_cny:.2f}KZT）"
    )

    return {
        "preset_label": preset["label"],
        "direction_text": dir_txt,
        "duty_pct": d_pct,
        "vat_pct": v_pct,
        "margin_pct": margin_pct,
        "quantity_tons": quantity_tons,
        "customs_value_cny": round(customs_value, 2),
        "duty_cny": duty_cny,
        "vat_cny": vat_cny,
        "total_tax_cny": total_tax_cny,
        "broker_fee_cny": broker_fee_cny,
        "landed_cost": l_fx,
        "quote": q_fx,
        "profit_cny": profit_cny,
        "unit_landed_cny": unit_landed_cny,
        "unit_quote_cny": unit_quote_cny,
        "fx_ref": {"usd_cny": round(usd_cny, 4), "kzt_per_cny": round(kzt_per_cny, 2), "rub_per_cny": round(rub_per_cny, 2)},
        "copy_quote_text": copy_quote_text,
    }


# =============================================================================
# 8. 中哈跨境高频实战沟通模板（中 / 俄 / 哈老文字 / 哈西里尔 / 维 / 英）(v1.9.0)
# =============================================================================
MULTILANG_PHRASES: list[dict[str, str]] = [
    {
        "id": "ask_queue_ticket",
        "title": "催要 CarGoRuqsat 排号确认单与车牌",
        "scene": "公路发车",
        "zh": "您好！请尽快发一下本次出境货车的 CarGoRuqsat 电子排号确认单、车牌号和司机联系方式，我们要核对霍尔果斯报关资料。",
        "ru": "Здравствуйте! Пожалуйста, отправьте подтверждение электронной очереди CarGoRuqsat, номер машины и контакты водителя для сверки таможенных документов на Хоргосе.",
        "kk_arab": "سالەمەتسىز بە! قورعاس كەدەن قۇجاتتارىن تەكسەرۋ ءۇشىن CarGoRuqsat ەلەكتروندى كەزەك انىقتاماسىن، كولىك ءنومىرىن جانە جۇرگىزۋشى بايلانىس ءنومىرىن تەز جىبەرىڭىزشى.",
        "kk": "Сәлеметсіз бе! Қорғас кеден құжаттарын тексеру үшін CarGoRuqsat электронды кезек растамасын, көлік нөмірін және жүргізуші байланысын жіберіңізші.",
        "ug": "ياخشىمۇسىز! قورغاس تاموژنا ماتېرىياللىرىنى سېلىشتۇرۇش ئۈچۈن CarGoRuqsat ئېلېكترونلۇق ئۆچىرەت ئىسپاتى، ماشىنا نومۇرى ۋە شوپۇرنىڭ ئالاقىلىشىش نومۇرىنى تېزرەك ئەۋەتىپ بېرىڭ.",
        "en": "Hello! Please send the CarGoRuqsat e-queue booking confirmation, truck plate number, and driver contact ASAP so we can verify Khorgos customs documents.",
    },
    {
        "id": "cn_released_go_kz",
        "title": "中方已放行，通知哈方努尔饶尔清关",
        "scene": "公路通关",
        "zh": "通知：我方货物已从中国霍尔果斯海关放行出境，预计很快抵达哈方努尔饶尔口岸，请贵司提前安排哈方清关代理对接。",
        "ru": "Уведомление: груз выпущен китайской таможней Хоргос и скоро прибудет на пост Нур Жолы. Просим заранее подготовить таможенное оформление со стороны РК.",
        "kk_arab": "حابارلاما: جۇك جۇڭگو قورعاس كەدەنىنەن وتىپ شىقتى، جۋىق ارادا نۇر جولى بەكەتىنە جەتەدى. قازاقستان جاق كەدەندىك راسىمدەۋدى الدىن الا دايىنداپ قويىڭىزدار.",
        "kk": "Хабарлама: жүк Қытайдың Қорғас кеденінен өтіп шықты, жақында Нұр Жолы бекетіне жетеді. Қазақстан тарапынан кедендік рәсімдеуді алдын ала дайындаңыз.",
        "ug": "ئۇقتۇرۇش: يۈك جۇڭگو قورغاس تاموژنىسىدىن ئۆتۈپ چىقتى، پات ئارىدا قازاقىستان نۇرجول ئېغىزىغا يېتىپ بارىدۇ. قازاقىستان تەرەپ تاموژنا رەسمىيىتىنى ئالدىن ئورۇنلاشتۇرۇپ قويۇڭلار.",
        "en": "Update: Cargo has been released by China Khorgos Customs and is heading to Nur Zholy checkpoint. Please arrange Kazakhstan customs clearance in advance.",
    },
    {
        "id": "divert_port",
        "title": "霍尔果斯拥堵，协商改道备选口岸分流",
        "scene": "分流调度",
        "zh": "目前霍尔果斯 CarGoRuqsat 排号非常紧张，为保证交期不延误，建议这批急货改走阿拉山口/巴克图口岸，请问贵司收货端是否方便配合？",
        "ru": "Сейчас очередь CarGoRuqsat на Хоргосе сильно перегружена. Чтобы не сорвать сроки, предлагаем перенаправить срочный груз через Достык / Бахты. Подходит ли вам этот вариант?",
        "kk_arab": "قازىر قورعاستاعى CarGoRuqsat كەزەگى وتە تىعىز. مەرزىمدى كەشىكتىرمەۋ ءۇشىن وسى شۇعىل جۇكتى دوستىق / باقتى وتكەلى ارقىلى جىبەرۋدى ۇسىنامىز، سىزدەرگە قولايلى ما؟",
        "kk": "Қазір Қорғастағы CarGoRuqsat кезегі өте тығыз. Мерзімді кешіктірмеу үшін бұл шұғыл жүкті Достық / Бахты арқылы жіберуді ұсынамыз, сіздерге ыңғайлы ма?",
        "ug": "ھازىر قورغاستىكى CarGoRuqsat ئۆچىرىتى بەك جىددىي. ۋاقىتنى كېچىكتۈرمەسلىك ئۈچۈن بۇ جىددىي يۈكنى ئالاتاۋ / باقتى ئېغىزىغا يۆتكەشنى تەۋسىيە قىلىمىز، سىلەرگە قولايلىقمۇ؟",
        "en": "Khorgos CarGoRuqsat queue is heavily congested right now. To protect delivery time, we recommend diverting this urgent shipment via Dostyk / Bakhty. Does that work for your receiving side?",
    },
    {
        "id": "rail_altynkol_check",
        "title": "查询阿腾科里换装站宽轨换装进度",
        "scene": "中欧班列",
        "zh": "您好！请问我司这批中欧/中亚班列集装箱（箱号见下）在哈方阿腾科里站是否已完成宽轨换装？预计何时发车前往下一站？",
        "ru": "Здравствуйте! Подскажите, пожалуйста, завершён ли перегруз нашего контейнера (номер ниже) на широкую колею на станции Алтынколь и когда планируется отправка дальше?",
        "kk_arab": "سالەمەتسىز بە! ءبىزدىڭ كونتەينەر (ءنومىرى تومەندە) التىنكول ستانساسىندا كەڭ تاباندى جولعا اۋىستىرىلىپ بولدى ما؟ كەلەسى بەكەتكە قاشان جونەلتىلەدى؟",
        "kk": "Сәлеметсіз бе! Біздің контейнер (нөмірі төменде) Алтынкөл станциясында кең табанды жолға ауыстырылып бітті ме? Келесі бекетке қашан жөнелтіледі?",
        "ug": "ياخشىمۇسىز! بىزنىڭ كونتېينېرىمىز (نومۇرى تۆۋەندە) ئالتۇنكۆل بېكىتىدە كەڭ رېلىسقا ئالماشتۇرۇلۇپ بولدىمۇ؟ كېيىنكى بېكەتكە قاچان يولغا چىقىدۇ؟",
        "en": "Hello! Could you confirm whether our container (number below) has finished gauge-change transfer at Altynkol station and its estimated departure time?",
    },
    {
        "id": "check_cmr_invoice",
        "title": "核对商业发票、装箱单与 CMR/SMGS 金额一致",
        "scene": "单证核对",
        "zh": "请务必核对随车商业发票、装箱单与 CMR/SMGS 运单上的件数、毛重、净重及 HS 编码完全一致，如有差异请发车前立刻告知修改。",
        "ru": "Пожалуйста, обязательно проверьте точное совпадение количества мест, веса брутто/нетто и кодов ТН ВЭД в инвойсе, упаковочном листе и CMR/SMGS до отправки машины.",
        "kk_arab": "جۇك شىقپاس بۇرىن ينۆويس، وراۋ پاراعى جانە CMR/SMGS جۇكقۇجاتىنداعى ورىن سانى، سالماق جانە HS كودتارىنىڭ تولىق سايكەستىگىن تەكسەرىڭىز.",
        "kk": "Жүк шықпас бұрын инвойс, орау парағы және CMR/SMGS құжаттарындағы орын саны, салмақ және СЭҚ ТН кодтарының толық сәйкестігін тексеріңіз.",
        "ug": "ماشىنا يولغا چىقىشتىن بۇرۇن سودا تالونى، قاچىلاش تىزىملىكى ۋە CMR/SMGS يۈك تالونىدىكى سان، ئېغىرلىق ۋە HS كودلىرىنىڭ تولۇق بىردەكلىكىنى جەزملەشتۈرۈڭ.",
        "en": "Please verify that piece count, gross/net weight, and HS codes match 100% across the Commercial Invoice, Packing List, and CMR/SMGS waybill before departure.",
    },
    {
        "id": "holiday_heads_up",
        "title": "节假日口岸闭关提前备货/锁定排号提醒",
        "scene": "假期预警",
        "zh": "温馨提醒：临近中哈法定节假日，霍尔果斯公路口岸将安排闭关或缩减通关时段，请抓紧提前备货、锁号并完成预申报，避免节日期间压车。",
        "ru": "Напоминаем: в связи с предстоящими праздниками КНР/РК на автопереходе Хоргос возможны выходные и сокращённый график. Просим заранее забронировать очередь и подать декларации.",
        "kk_arab": "ەسكەرتۋ: قىتاي–قازاقستان مەرەكەسىنە بايلانىستى قورعاس اۆتوكولىك وتكەلى جابىلۋى مۇمكىن. كەزەكتى الدىن الا برونداپ، قۇجاتتاردى ەرتە تاپسىرىڭىزدار.",
        "kk": "Ескерту: ҚХР–ҚР мерекесіне байланысты Қорғас автоөткелі уақытша жабылуы мүмкін. Кезекті алдын ала брондап, құжаттарды ерте тапсырыңыз.",
        "ug": "سەمىمىي ئەسكەرتىش: جۇڭگو–قازاقىستان بايرىمى يېقىنلاشقانلىقتىن قورغاس تاشيول ئېغىزى ۋاقىتلىق تاقىلىشى مۇمكىن. ئۆچىرەت نومۇرىنى بالدۇر بېكىتىپ مالنى تەييارلاڭلار.",
        "en": "Heads-up: Upcoming CN/KZ public holidays may close or restrict Khorgos road checkpoint. Please prepare cargo, lock queue slots, and pre-declare early.",
    },
]


# =============================================================================
# 9. 中哈跨境「智能装箱配载 & 哈萨克斯坦公路防超重测算器」 (v2.0.0)
# =============================================================================
VEHICLE_SPECS: list[dict[str, Any]] = [
    {"id": "20gp", "name": "20GP 铁路/海运小柜", "inner_l_cm": 589, "inner_w_cm": 235, "inner_h_cm": 239, "max_vol_m3": 28.0, "max_kg": 21500, "kz_road_limit_kg": 21500, "note": "适合钢材、矿产、化工树脂等重货（铁路/公铁联运）"},
    {"id": "40gp", "name": "40GP 标准干货柜", "inner_l_cm": 1203, "inner_w_cm": 235, "inner_h_cm": 239, "max_vol_m3": 58.0, "max_kg": 26000, "kz_road_limit_kg": 22000, "note": "普货标准大柜；走哈国公路建议净重控在 22 吨内防超轴重"},
    {"id": "40hq", "name": "40HQ 高柜（中欧班列主力）", "inner_l_cm": 1203, "inner_w_cm": 235, "inner_h_cm": 269, "max_vol_m3": 68.0, "max_kg": 26200, "kz_road_limit_kg": 22000, "note": "电商百货、家电、光伏组件首选；走铁路最高可装 26.2 吨"},
    {"id": "truck_135", "name": "13.5m 跨境高栏/厢式挂车", "inner_l_cm": 1350, "inner_w_cm": 245, "inner_h_cm": 270, "max_vol_m3": 86.0, "max_kg": 22000, "kz_road_limit_kg": 22000, "note": "霍尔果斯公路主力车型；哈方地磅严查轴重，强烈建议 ≤ 22 吨"},
    {"id": "cold_135", "name": "13.5m 跨境冷链温控车", "inner_l_cm": 1320, "inner_w_cm": 240, "inner_h_cm": 250, "max_vol_m3": 74.0, "max_kg": 20000, "kz_road_limit_kg": 20000, "note": "新疆鲜苹果/果蔬/冷链肉类绿通专用，需预留风道间隙"},
]

ORDER_STAGES: list[str] = [
    "待排号",
    "已约CarGoRuqsat/订舱",
    "中方报关放行",
    "哈方清关/阿腾科里换装",
    "境外在途",
    "已签收完成",
]


def calculate_container_load(
    box_l_cm: float = 60.0,
    box_w_cm: float = 40.0,
    box_h_cm: float = 45.0,
    box_kg: float = 24.0,
    box_count: int = 320,
) -> dict[str, Any]:
    """Calculate exact loading capacity, utilization %, chargeable weight, and KZ highway overweight alerts."""
    bl = max(5.0, float(box_l_cm or 60.0))
    bw = max(5.0, float(box_w_cm or 40.0))
    bh = max(5.0, float(box_h_cm or 45.0))
    bkg = max(0.1, float(box_kg or 24.0))
    cnt = max(1, int(box_count or 1))

    unit_vol_m3 = (bl * bw * bh) / 1_000_000.0
    total_vol_m3 = round(unit_vol_m3 * cnt, 2)
    total_kg = round(bkg * cnt, 1)
    total_tons = round(total_kg / 1000.0, 2)
    # Standard cross-border LTL volumetric conversion: 1 CBM = 333 kg (1:3)
    vol_weight_kg = round(total_vol_m3 * 333.0, 1)
    chargeable_kg = max(total_kg, vol_weight_kg)
    cargo_density = round(total_kg / total_vol_m3, 1) if total_vol_m3 > 0 else 0.0
    cargo_nature = "重货（按实重计费）" if total_kg >= vol_weight_kg else "泡货 / 轻抛货（按体积重计费）"

    options: list[dict[str, Any]] = []
    for sp in VEHICLE_SPECS:
        # Check both horizontal orientations (L along length vs W along length)
        fit_a = int(sp["inner_l_cm"] // bl) * int(sp["inner_w_cm"] // bw) * int(sp["inner_h_cm"] // bh)
        fit_b = int(sp["inner_l_cm"] // bw) * int(sp["inner_w_cm"] // bl) * int(sp["inner_h_cm"] // bh)
        max_by_space = max(fit_a, fit_b, 1)
        # Apply realistic 92% practical packing efficiency cap
        max_by_vol = max(1, int(sp["max_vol_m3"] / unit_vol_m3))
        max_by_geom = min(max_by_space, max_by_vol)
        max_by_weight = max(1, int(sp["max_kg"] // bkg))
        max_boxes_per_unit = min(max_by_geom, max_by_weight)

        units_needed = (cnt + max_boxes_per_unit - 1) // max_boxes_per_unit
        avg_vol_per_unit = total_vol_m3 / units_needed
        avg_kg_per_unit = total_kg / units_needed
        vol_util = min(100.0, round((avg_vol_per_unit / sp["max_vol_m3"]) * 100.0, 1))
        wt_util = min(100.0, round((avg_kg_per_unit / sp["max_kg"]) * 100.0, 1))

        kz_overweight = avg_kg_per_unit > sp["kz_road_limit_kg"]
        limit_reason = "受载重限制（重货）" if max_by_weight < max_by_geom else "受容积限制（轻泡货）"
        options.append({
            "id": sp["id"],
            "name": sp["name"],
            "max_boxes_per_unit": max_boxes_per_unit,
            "units_needed": units_needed,
            "vol_util_pct": vol_util,
            "wt_util_pct": wt_util,
            "avg_tons_per_unit": round(avg_kg_per_unit / 1000.0, 2),
            "kz_overweight": kz_overweight,
            "kz_warning": "⚠ 超过哈萨克斯坦公路 22 吨建议限重，走公路易触发地磅罚款，建议走中欧班列或分车！" if kz_overweight else "✓ 符合哈国公路载重安全范围",
            "limit_reason": limit_reason,
            "note": sp["note"],
            "recommended": False,
        })

    # Pick fewest units needed with highest combined utilization and no KZ overweight
    best = min(options, key=lambda x: (x["units_needed"], 1 if x["kz_overweight"] else 0, -(x["vol_util_pct"] + x["wt_util_pct"])))
    best["recommended"] = True

    return {
        "box_dim_cm": f"{bl:g} × {bw:g} × {bh:g} cm",
        "box_kg": bkg,
        "box_count": cnt,
        "unit_vol_m3": round(unit_vol_m3, 4),
        "total_vol_m3": total_vol_m3,
        "total_kg": total_kg,
        "total_tons": total_tons,
        "vol_weight_kg": vol_weight_kg,
        "chargeable_kg": chargeable_kg,
        "cargo_density": cargo_density,
        "cargo_nature": cargo_nature,
        "recommended_name": best["name"],
        "recommended_summary": f"共 {cnt} 箱（{total_vol_m3} m³ / {total_tons} 吨，{cargo_nature}），最推荐【{best['name']}】：需 {best['units_needed']} 台/柜（单柜最多装 {best['max_boxes_per_unit']} 箱，容积率 {best['vol_util_pct']}% · 载重率 {best['wt_util_pct']}%）。",
        "options": options,
    }


# =============================================================================
# 10. 正式对外报价单 & 形式发票 (PI) / 装箱单 A4 多语打印生成器 (v2.1.0)
# =============================================================================
def compute_quote_totals(overview: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Compute line subtotals, freight/customs extras, and live FX conversion for a formal quotation."""
    fx_rates = {r["code"]: r for r in ((overview.get("fx") or {}).get("rates") or [])}
    usd_per_cny = float(fx_rates.get("USD", {}).get("rate_per_cny") or 0.148)
    kzt_per_cny = float(fx_rates.get("KZT", {}).get("rate_per_cny") or 69.0)
    eur_per_cny = float(fx_rates.get("EUR", {}).get("rate_per_cny") or 0.136)
    rub_per_cny = float(fx_rates.get("RUB", {}).get("rate_per_cny") or 13.5)
    rate_map = {"CNY": 1.0, "USD": usd_per_cny, "KZT": kzt_per_cny, "EUR": eur_per_cny, "RUB": rub_per_cny}
    sym_map = {"CNY": "¥", "USD": "$", "KZT": "₸", "EUR": "€", "RUB": "₽"}

    curr = str(payload.get("currency") or "USD").upper()
    if curr not in rate_map:
        curr = "USD"
    fx_rate = rate_map[curr]

    items_raw = payload.get("items") or []
    items_calc: list[dict[str, Any]] = []
    goods_cny = 0.0
    total_pkgs = 0
    total_weight_kg = 0.0
    for it in items_raw:
        name = str(it.get("name") or "").strip()
        if not name:
            continue
        hs = str(it.get("hs_code") or "").strip()
        qty = max(0.0, float(it.get("qty") or 1))
        unit = str(it.get("unit") or "件").strip()
        wt_kg = max(0.0, float(it.get("weight_kg") or 0))
        unit_cny = max(0.0, float(it.get("unit_price_cny") or 0))
        sub_cny = round(qty * unit_cny, 2)
        goods_cny += sub_cny
        total_pkgs += int(round(qty))
        total_weight_kg += wt_kg
        items_calc.append({
            "name": name,
            "hs_code": hs,
            "qty": qty,
            "unit": unit,
            "weight_kg": round(wt_kg, 1),
            "unit_price_cny": round(unit_cny, 2),
            "subtotal_cny": sub_cny,
            "subtotal_foreign": round(sub_cny * fx_rate, 0 if curr == "KZT" else 2),
        })

    freight_cny = max(0.0, float(payload.get("freight_cny") or 0))
    customs_cny = max(0.0, float(payload.get("customs_cny") or 0))
    insurance_cny = max(0.0, float(payload.get("insurance_cny") or 0))
    total_cny = round(goods_cny + freight_cny + customs_cny + insurance_cny, 2)
    total_foreign = round(total_cny * fx_rate, 0 if curr == "KZT" else 2)

    return {
        "currency": curr,
        "symbol": sym_map[curr],
        "fx_rate": fx_rate,
        "fx_source": (overview.get("fx") or {}).get("source_name") or "中国银行实时牌价",
        "items": items_calc,
        "goods_cny": round(goods_cny, 2),
        "freight_cny": round(freight_cny, 2),
        "customs_cny": round(customs_cny, 2),
        "insurance_cny": round(insurance_cny, 2),
        "total_cny": total_cny,
        "total_foreign": total_foreign,
        "total_pkgs": total_pkgs,
        "total_weight_kg": round(total_weight_kg, 1),
    }


def build_quote_document_html(overview: dict[str, Any], payload: dict[str, Any], quote_no: str = "") -> str:
    """Generate a crisp print-ready A4 Commercial Quotation / Proforma Invoice (CN-RU / CN-EN / CN)."""
    import html as _html
    from datetime import timedelta

    now_dt = datetime.now(BJT)
    if not quote_no:
        quote_no = f"KHQ-{now_dt.strftime('%Y%m%d-%H%M')}"
    valid_days = max(1, min(90, int(payload.get("valid_days") or 7)))
    valid_until = (now_dt + timedelta(days=valid_days)).strftime("%Y-%m-%d")
    lang = str(payload.get("lang") or "zh_ru")
    calc = compute_quote_totals(overview, payload)

    titles = {
        "zh_ru": ("商业报价单 / 形式发票", "КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ / PROFORMA INVOICE"),
        "zh_en": ("商业报价单 / 形式发票", "COMMERCIAL QUOTATION / PROFORMA INVOICE"),
        "zh": ("跨境物流与进出口正式报价单", "KHORGOS CROSS-BORDER QUOTATION"),
    }
    t_main, t_sub = titles.get(lang, titles["zh_ru"])
    L = {
        "zh_ru": {
            "seller": "卖方 / 承运方 (Продавец / Экспедитор)",
            "buyer": "买方 / 客户 (Покупатель / Клиент)",
            "incoterm": "贸易术语 (Инкотермс)",
            "mode": "运输方式 (Вид транспорта)",
            "route": "发运口岸 / 目的地 (Маршрут)",
            "valid": "报价有效期 (Действительно до)",
            "th_name": "货物品名与规格 / Наименование",
            "th_hs": "HS 编码 / ТН ВЭД",
            "th_qty": "数量 / Кол-во",
            "th_wt": "毛重(kg) / Вес",
            "th_up": "单价(CNY) / Цена",
            "th_sub": f"小计 ({calc['currency']}) / Сумма",
            "goods": "货值小计 / Стоимость товара",
            "freight": "跨境干线运费 / Международный фрахт",
            "customs": "报关/清关及口岸杂费 / Таможенное оформление",
            "ins": "货运保险费 / Страхование груза",
            "total": "报价总计 / ИТОГО К ОПЛАТЕ",
            "notes": "交付条款与备注 / Условия и примечания",
            "sig_s": "卖方 / 承运方签章 (Подпись и печать продавца)",
            "sig_b": "买方确认签章 (Подпись и печать покупателя)",
        },
        "zh_en": {
            "seller": "卖方 / 承运方 (Seller / Forwarder)",
            "buyer": "买方 / 客户 (Buyer / Consignee)",
            "incoterm": "贸易术语 (Incoterms)",
            "mode": "运输方式 (Transport Mode)",
            "route": "口岸 / 路线 (Route)",
            "valid": "有效期至 (Valid Until)",
            "th_name": "品名规格 / Description of Goods",
            "th_hs": "HS 编码 / HS Code",
            "th_qty": "数量 / Qty",
            "th_wt": "毛重(kg) / Gross Wt",
            "th_up": "单价(CNY) / Unit Price",
            "th_sub": f"小计 ({calc['currency']}) / Amount",
            "goods": "货值小计 / Goods Subtotal",
            "freight": "跨境运费 / International Freight",
            "customs": "报关清关杂费 / Customs & Port Charges",
            "ins": "货运保险费 / Cargo Insurance",
            "total": "报价总计 / GRAND TOTAL",
            "notes": "备注与结算条款 / Terms & Remarks",
            "sig_s": "卖方签章 (Authorized Signature - Seller)",
            "sig_b": "买方确认 (Confirmed By - Buyer)",
        },
        "zh": {
            "seller": "卖方 / 承运方",
            "buyer": "买方 / 委托客户",
            "incoterm": "贸易条款 (Incoterms)",
            "mode": "运输方式",
            "route": "发运口岸与目的地",
            "valid": "报价有效期至",
            "th_name": "货物品名与规格",
            "th_hs": "HS 编码",
            "th_qty": "数量",
            "th_wt": "毛重 (kg)",
            "th_up": "单价 (元)",
            "th_sub": f"小计 ({calc['currency']})",
            "goods": "货值小计",
            "freight": "跨境干线运费",
            "customs": "报关清关及口岸杂费",
            "ins": "货运保险费",
            "total": "报价总计",
            "notes": "交付条款与备注",
            "sig_s": "卖方 / 承运方签章",
            "sig_b": "买方确认签章",
        },
    }.get(lang, {})

    esc = _html.escape
    ent = overview.get("enterprise") or {}
    default_seller = ent.get("company_name") or "霍尔果斯丝路国际物流有限公司"
    raw_seller = str(payload.get("seller") or "").strip()
    if not raw_seller or (raw_seller == "霍尔果斯丝路国际物流有限公司" and ent.get("company_name")):
        raw_seller = default_seller
    seller = esc(raw_seller)
    buyer = esc(str(payload.get("buyer") or "ALMATY SILKWAY TRADE LLP"))
    incoterm = esc(str(payload.get("incoterm") or "DAP 阿拉木图"))
    mode = esc(str(payload.get("mode") or "公路整车 (霍尔果斯-努尔饶尔)"))
    route = esc(str(payload.get("route") or "中国霍尔果斯口岸 ➔ 哈萨克斯坦阿拉木图"))
    extra_footer = ""
    if ent.get("company_bank_info"):
        extra_footer += "\n收款账户 / Bank Details：" + str(ent["company_bank_info"])
    if ent.get("company_contact"):
        extra_footer += "\n企业联系 / Contact：" + str(ent["company_contact"])
    base_remarks = str(payload.get("remarks") or "1. 报价按出单当日中国银行牌价折算，汇率波动超±1.5%按实结算；\n2. 含中方出口报关与装卸协调，哈方目的港查验/滞箱费实报实销；\n3. 确认后请回传盖章件并安排定金，以便锁定 CarGoRuqsat 排号或班列舱位。")
    remarks = esc(base_remarks + extra_footer).replace("\n", "<br/>")

    def fmt_f(val: float) -> str:
        return f"{calc['symbol']} {val:,.0f}" if calc["currency"] == "KZT" else f"{calc['symbol']} {val:,.2f}"

    rows_html = ""
    for idx, it in enumerate(calc["items"], 1):
        rows_html += (
            f"<tr>"
            f"<td class='c'>{idx}</td>"
            f"<td><b>{esc(it['name'])}</b></td>"
            f"<td class='c mono'>{esc(it['hs_code'] or '--')}</td>"
            f"<td class='r'>{it['qty']:g} {esc(it['unit'])}</td>"
            f"<td class='r'>{it['weight_kg']:,.1f}</td>"
            f"<td class='r'>¥ {it['unit_price_cny']:,.2f}</td>"
            f"<td class='r'><b>{fmt_f(it['subtotal_foreign'])}</b><div class='sub'>¥ {it['subtotal_cny']:,.2f}</div></td>"
            f"</tr>"
        )
    if not rows_html:
        rows_html = "<tr><td colspan='7' class='c' style='color:#6b7280;padding:18px;'>（仅含物流运费报价 / Freight-Only Quotation）</td></tr>"

    fx_note = f"1 CNY = {calc['fx_rate']:.4f} {calc['currency']}（参考源：{esc(calc['fx_source'])} · {now_dt.strftime('%Y-%m-%d %H:%M')} BJT）"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{esc(quote_no)} - {t_main}</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif; color: #111827; background: #edf1f7; font-size: 12.5px; line-height: 1.55; }}
  .toolbar {{ position: sticky; top: 0; background: #0f2b5b; color: #fff; padding: 10px 20px; display: flex; justify-content: space-between; align-items: center; z-index: 99; box-shadow: 0 2px 10px rgba(0,0,0,0.18); }}
  .toolbar button {{ background: #165dff; color: #fff; border: none; padding: 8px 16px; border-radius: 7px; font-weight: 700; cursor: pointer; font-size: 13px; }}
  .sheet {{ max-width: 210mm; min-height: 280mm; margin: 18px auto 30px; background: #fff; padding: 16mm 16mm 14mm; box-shadow: 0 8px 30px rgba(15,43,91,0.12); border-radius: 4px; }}
  .doc-head {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #0f2b5b; padding-bottom: 12px; margin-bottom: 14px; }}
  .doc-title {{ font-size: 21px; font-weight: 800; color: #0f2b5b; }}
  .doc-sub {{ font-size: 11px; color: #4b5563; letter-spacing: 0.6px; margin-top: 2px; font-weight: 700; }}
  .doc-meta {{ text-align: right; font-size: 12px; color: #374151; }}
  .doc-meta b {{ color: #0f2b5b; font-size: 13px; }}
  .parties {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }}
  .box {{ border: 1px solid #d7e0ec; border-radius: 6px; padding: 10px 12px; background: #f8fafd; }}
  .box-lbl {{ font-size: 10.5px; color: #64748b; font-weight: 700; margin-bottom: 3px; text-transform: uppercase; }}
  .box-val {{ font-size: 13.5px; font-weight: 800; color: #111827; }}
  .meta-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 14px; }}
  .meta-cell {{ border: 1px solid #e5eaf1; border-radius: 6px; padding: 7px 10px; }}
  .meta-cell span {{ display: block; font-size: 10.5px; color: #64748b; }}
  .meta-cell strong {{ font-size: 12px; color: #0f2b5b; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 14px; }}
  th {{ background: #0f2b5b; color: #fff; font-size: 11.5px; padding: 8px 7px; text-align: left; border: 1px solid #0f2b5b; }}
  td {{ padding: 8px 7px; border: 1px solid #dce3ee; vertical-align: middle; }}
  tbody tr:nth-child(even) {{ background: #fafcff; }}
  .c {{ text-align: center; }}
  .r {{ text-align: right; }}
  .mono {{ font-family: Consolas, monospace; }}
  .sub {{ font-size: 10.5px; color: #6b7280; font-weight: 400; }}
  .totals-wrap {{ display: flex; justify-content: flex-end; margin-bottom: 16px; }}
  .totals-box {{ width: 410px; border: 1px solid #cbd5e1; border-radius: 6px; overflow: hidden; }}
  .t-row {{ display: flex; justify-content: space-between; gap: 12px; padding: 6px 12px; border-bottom: 1px solid #e5eaf1; font-size: 12px; }}
  .t-row span:last-child {{ white-space: nowrap; flex-shrink: 0; }}
  .t-row.grand {{ background: #edf3ff; color: #0f2b5b; font-weight: 800; font-size: 14px; border-bottom: none; padding: 10px 12px; }}
  .notes {{ border: 1px solid #e5eaf1; border-left: 4px solid #165dff; padding: 10px 12px; border-radius: 4px; background: #f9fbff; margin-bottom: 22px; }}
  .notes h4 {{ font-size: 11.5px; color: #0f2b5b; margin-bottom: 4px; }}
  .fx-foot {{ font-size: 11px; color: #475569; margin-bottom: 18px; }}
  .sigs {{ display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin-top: 20px; }}
  .sig-box {{ border-top: 1px dashed #94a3b8; padding-top: 8px; font-size: 11.5px; color: #475569; min-height: 68px; }}
  @media print {{
    body {{ background: #fff; }}
    .toolbar {{ display: none !important; }}
    .sheet {{ margin: 0; box-shadow: none; padding: 0; width: 100%; max-width: none; min-height: auto; }}
  }}
</style>
</head>
<body>
  <div class="toolbar">
    <span>📄 A4 正式对外报价单 / 形式发票预览（单号：{esc(quote_no)}）</span>
    <div style="display:flex;gap:10px;">
      <button onclick="window.print()">🖨️ 打印 / 另存为 PDF</button>
    </div>
  </div>
  <div class="sheet">
    <div class="doc-head">
      <div>
        <div class="doc-title">{t_main}</div>
        <div class="doc-sub">{t_sub}</div>
      </div>
      <div class="doc-meta">
        <div>单号 No.：<b>{esc(quote_no)}</b></div>
        <div>日期 Date：{now_dt.strftime('%Y-%m-%d')}</div>
        <div>总件数/总毛重：{calc['total_pkgs']} 件 · {calc['total_weight_kg']:,.1f} kg</div>
      </div>
    </div>

    <div class="parties">
      <div class="box"><div class="box-lbl">{L['seller']}</div><div class="box-val">{seller}</div></div>
      <div class="box"><div class="box-lbl">{L['buyer']}</div><div class="box-val">{buyer}</div></div>
    </div>

    <div class="meta-grid">
      <div class="meta-cell"><span>{L['incoterm']}</span><strong>{incoterm}</strong></div>
      <div class="meta-cell"><span>{L['mode']}</span><strong>{mode}</strong></div>
      <div class="meta-cell"><span>{L['route']}</span><strong>{route}</strong></div>
      <div class="meta-cell"><span>{L['valid']}</span><strong>{valid_until}（{valid_days}天）</strong></div>
    </div>

    <table>
      <thead>
        <tr>
          <th class="c" style="width:36px;">#</th>
          <th>{L['th_name']}</th>
          <th class="c" style="width:92px;">{L['th_hs']}</th>
          <th class="r" style="width:82px;">{L['th_qty']}</th>
          <th class="r" style="width:86px;">{L['th_wt']}</th>
          <th class="r" style="width:96px;">{L['th_up']}</th>
          <th class="r" style="width:128px;">{L['th_sub']}</th>
        </tr>
      </thead>
      <tbody>{rows_html}</tbody>
    </table>

    <div class="totals-wrap">
      <div class="totals-box">
        <div class="t-row"><span>{L['goods']}</span><span>¥ {calc['goods_cny']:,.2f}</span></div>
        <div class="t-row"><span>{L['freight']}</span><span>¥ {calc['freight_cny']:,.2f}</span></div>
        <div class="t-row"><span>{L['customs']}</span><span>¥ {calc['customs_cny']:,.2f}</span></div>
        <div class="t-row"><span>{L['ins']}</span><span>¥ {calc['insurance_cny']:,.2f}</span></div>
        <div class="t-row grand">
          <span>{L['total']}</span>
          <span style="text-align:right;">{fmt_f(calc['total_foreign'])}<div class="sub">折合人民币 ¥ {calc['total_cny']:,.2f}</div></span>
        </div>
      </div>
    </div>

    <div class="fx-foot">💱 实时折算汇率：{fx_note}</div>

    <div class="notes">
      <h4>{L['notes']}</h4>
      <div>{remarks}</div>
    </div>

    <div class="sigs">
      <div class="sig-box">{L['sig_s']}<br/><br/>日期 Date：________________</div>
      <div class="sig-box">{L['sig_b']}<br/><br/>日期 Date：________________</div>
    </div>
  </div>
</body>
</html>"""


# =============================================================================
# 11. 公开客户自助查单追踪页 /track/{code} (中俄英三语 · 零敏感财务泄露) (v3.0.0)
# =============================================================================
def build_public_tracking_html(overview: dict[str, Any], order: dict[str, Any] | None, query_code: str = "") -> str:
    """Render a clean FedEx/DHL-style public shipment tracking page branded with company info."""
    import html as _html

    esc = _html.escape
    ent = overview.get("enterprise") or {}
    company = esc(ent.get("company_name") or "霍尔果斯丝路国际物流监测中心")
    contact = esc(ent.get("company_contact") or "霍尔果斯跨境公铁联运实时追踪服务")
    p_q = (overview.get("queue") or {}).get("primary") or {}
    w0 = ((overview.get("weather") or {}).get("nodes") or [{}])[0] or {}
    kh_weather = f"{w0.get('temp_c', '--')}°C {w0.get('weather_desc', '')}"
    kh_cong = p_q.get("congestion_index", "--")
    kh_stat = p_q.get("status_label", "监测中")

    stages_tri = [
        ("1. 待排号 / 备货", "Ожидание очереди / Ready"),
        ("2. 已约排号 / 订舱", "Очередь / Букинг подтвержден"),
        ("3. 中方海关放行", "Выпуск таможней КНР / CN Cleared"),
        ("4. 哈方清关 / 换装", "Таможня РК / Перегруз Алтынколь"),
        ("5. 境外干线在途", "В пути за рубежом / In Transit"),
        ("6. 已签收交付", "Доставлено / Delivered"),
    ]

    if not order:
        body_html = f"""
        <div class="card" style="text-align:center;padding:38px 20px;">
          <div style="font-size:34px;margin-bottom:10px;">🔎</div>
          <h2 style="font-size:18px;color:#0f2b5b;">未找到追踪单号：{esc(query_code)}</h2>
          <p style="color:#64748b;font-size:13px;margin-top:8px;">请核对追踪码（如 KH-8A3F29）或车牌号/集装箱号是否准确，也可直接联系承运方客服查询。<br/>Track code not found. Please check your tracking ID or container/plate number.</p>
        </div>"""
    else:
        idx = max(0, min(5, int(order.get("stage_idx") or 0)))
        steps_html = ""
        for si, (zh_s, ru_s) in enumerate(stages_tri):
            cls = "done" if si < idx else ("current" if si == idx else "todo")
            dot = "✓" if si < idx else ("●" if si == idx else str(si + 1))
            steps_html += f"""
            <div class="step {cls}">
              <div class="s-dot">{dot}</div>
              <div class="s-body">
                <div class="s-zh">{esc(zh_s)}</div>
                <div class="s-ru">{esc(ru_s)}</div>
              </div>
            </div>"""
        pct = int(((idx + 1) / 6.0) * 100)
        body_html = f"""
        <div class="card">
          <div class="top-row">
            <div>
              <div class="code-badge">TRACKING NO. {esc(order.get('track_code') or query_code)}</div>
              <h2 class="ref-title">{esc(order.get('ref_no') or '')}</h2>
              <div class="route-line">中国霍尔果斯口岸 ➔ <strong>{esc(order.get('destination') or '阿拉木图')}</strong> · {esc(order.get('mode') or '公路整车')}</div>
            </div>
            <div class="status-box {'done' if idx >= 5 else ''}">
              <div class="sb-lbl">当前最新状态 / Current Status</div>
              <div class="sb-val">{esc(stages_tri[idx][0].split('. ', 1)[1])}</div>
              <div class="sb-sub">{esc(stages_tri[idx][1])}</div>
            </div>
          </div>

          <div class="prog-wrap">
            <div class="prog-track"><div class="prog-fill" style="width:{pct}%"></div></div>
            <div class="prog-meta">
              <span>全程进度 {pct}%</span>
              <span>预计到达 ETA：<b>{esc(order.get('eta') or '按口岸放行更新')}</b></span>
              <span>更新时间：{esc((order.get('updated_at') or '')[:16])} BJT</span>
            </div>
          </div>

          <div class="timeline">{steps_html}</div>

          <div class="info-grid">
            <div class="info-cell"><span>收货方 / 货物品名 (Consignee / Cargo)</span><strong>{esc(order.get('client_name') or order.get('cargo_desc') or '跨境托运货物')}</strong></div>
            <div class="info-cell"><span>霍尔果斯口岸实时路况 (Port Status)</span><strong>排号拥堵 {esc(str(kh_cong))}/100 ({esc(str(kh_stat))}) · {esc(kh_weather)}</strong></div>
          </div>
          {f'<div class="remark-box"><strong>调度说明 / Remarks：</strong>{esc(order.get("note"))}</div>' if order.get("note") else ''}
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>跨境货物实时追踪 · {esc(query_code)} - {company}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif; background: #f2f5fa; color: #0f172a; min-height: 100vh; padding-bottom: 40px; }}
  .hero {{ background: linear-gradient(135deg, #0f2b5b 0%, #165dff 100%); color: #fff; padding: 26px 18px 44px; }}
  .hero-in {{ max-width: 820px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap; }}
  .brand {{ font-size: 19px; font-weight: 800; }}
  .brand-sub {{ font-size: 12px; opacity: 0.85; margin-top: 3px; }}
  .search-bar {{ display: flex; gap: 6px; }}
  .search-bar input {{ padding: 8px 12px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.35); background: rgba(255,255,255,0.16); color: #fff; font-size: 13px; width: 200px; outline: none; }}
  .search-bar input::placeholder {{ color: rgba(255,255,255,0.75); }}
  .search-bar button {{ padding: 8px 14px; border-radius: 8px; border: none; background: #fff; color: #0f2b5b; font-weight: 800; cursor: pointer; font-size: 12.5px; }}
  .wrap {{ max-width: 820px; margin: -24px auto 0; padding: 0 14px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 22px; box-shadow: 0 10px 30px rgba(15,43,91,0.08); }}
  .top-row {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; flex-wrap: wrap; margin-bottom: 18px; }}
  .code-badge {{ display: inline-block; background: #edf3ff; color: #165dff; font-weight: 800; font-size: 11.5px; padding: 3px 9px; border-radius: 6px; letter-spacing: 0.5px; }}
  .ref-title {{ font-size: 24px; font-weight: 800; color: #0f2b5b; margin-top: 6px; }}
  .route-line {{ font-size: 13.5px; color: #475569; margin-top: 4px; }}
  .status-box {{ background: #edf3ff; border: 1px solid #bfdbfe; border-radius: 12px; padding: 10px 14px; min-width: 220px; }}
  .status-box.done {{ background: #ecfdf5; border-color: #bbf7d0; }}
  .sb-lbl {{ font-size: 10.5px; color: #64748b; font-weight: 700; }}
  .sb-val {{ font-size: 17px; font-weight: 800; color: #165dff; margin-top: 2px; }}
  .status-box.done .sb-val {{ color: #0f8a5f; }}
  .sb-sub {{ font-size: 11px; color: #475569; margin-top: 2px; }}
  .prog-wrap {{ margin-bottom: 20px; }}
  .prog-track {{ height: 8px; background: #e2e8f0; border-radius: 99px; overflow: hidden; }}
  .prog-fill {{ height: 100%; background: linear-gradient(90deg, #165dff, #0f8a5f); border-radius: 99px; }}
  .prog-meta {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; font-size: 12px; color: #64748b; margin-top: 7px; }}
  .timeline {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 18px; }}
  .step {{ border: 1px solid #e2e8f0; border-radius: 12px; padding: 10px 12px; display: flex; align-items: center; gap: 10px; background: #f8fafc; }}
  .step.done {{ background: #ecfdf5; border-color: #bbf7d0; }}
  .step.current {{ background: #edf3ff; border-color: #165dff; box-shadow: 0 0 0 2px rgba(22,93,255,0.12); }}
  .s-dot {{ width: 26px; height: 26px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 12px; flex-shrink: 0; background: #e2e8f0; color: #64748b; }}
  .step.done .s-dot {{ background: #0f8a5f; color: #fff; }}
  .step.current .s-dot {{ background: #165dff; color: #fff; }}
  .s-zh {{ font-size: 12.5px; font-weight: 800; color: #0f172a; }}
  .s-ru {{ font-size: 10.5px; color: #64748b; margin-top: 2px; }}
  .info-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
  .info-cell {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 12px; }}
  .info-cell span {{ display: block; font-size: 11px; color: #64748b; }}
  .info-cell strong {{ font-size: 13px; color: #0f172a; margin-top: 3px; display: block; }}
  .remark-box {{ margin-top: 12px; padding: 10px 12px; border-radius: 10px; background: #fffbeb; border: 1px solid #fde68a; font-size: 12.5px; color: #92400e; }}
  .foot {{ text-align: center; font-size: 12px; color: #64748b; margin-top: 18px; }}
  @media (max-width: 680px) {{ .timeline {{ grid-template-columns: 1fr 1fr; }} .info-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
  <header class="hero">
    <div class="hero-in">
      <div>
        <div class="brand">{company}</div>
        <div class="brand-sub">中哈跨境物流实时追踪 / Отслеживание груза / Live Shipment Tracking</div>
      </div>
      <form class="search-bar" onsubmit="event.preventDefault(); const v=document.getElementById('tkInp').value.trim(); if(v) location.href='/track/'+encodeURIComponent(v);">
        <input id="tkInp" value="{esc(query_code)}" placeholder="输入追踪码 / 车牌 / 箱号" />
        <button type="submit">查询</button>
      </form>
    </div>
  </header>
  <main class="wrap">
    {body_html}
    <div class="foot">{company} · {contact}</div>
  </main>
</body>
</html>"""


# =============================================================================
# 12. A4 正式装箱单 (Packing List) & 客户月度应收对账单生成器 (v3.0.0)
# =============================================================================
def build_packing_list_html(overview: dict[str, Any], payload: dict[str, Any], quote_no: str = "") -> str:
    """Render a print-ready A4 Trilingual Packing List (Zero prices, ready for customs & warehouse)."""
    import html as _html

    esc = _html.escape
    now_dt = datetime.now(BJT)
    pl_no = (quote_no or f"KHPL-{now_dt.strftime('%Y%m%d')}").replace("KHQ-", "KHPL-")
    ent = overview.get("enterprise") or {}
    seller = esc(str(payload.get("seller") or ent.get("company_name") or "霍尔果斯丝路国际物流有限公司"))
    buyer = esc(str(payload.get("buyer") or "ALMATY SILKWAY TRADE LLP"))
    mode = esc(str(payload.get("mode") or "公路整车 (霍尔果斯-努尔饶尔)"))
    route = esc(str(payload.get("route") or "中国霍尔果斯口岸 ➔ 哈萨克斯坦阿拉木图"))
    items = payload.get("items") or []

    rows_html = ""
    tot_qty = 0.0
    tot_gw = 0.0
    tot_nw = 0.0
    for idx, it in enumerate(items, 1):
        name = str(it.get("name") or "").strip()
        if not name:
            continue
        qty = max(0.0, float(it.get("qty") or 1))
        gw = max(0.0, float(it.get("weight_kg") or 0))
        nw = round(gw * 0.94, 1)
        tot_qty += qty
        tot_gw += gw
        tot_nw += nw
        rows_html += (
            f"<tr><td class='c'>{idx}</td>"
            f"<td><b>{esc(name)}</b></td>"
            f"<td class='c mono'>{esc(str(it.get('hs_code') or '--'))}</td>"
            f"<td class='c'>N/M</td>"
            f"<td class='r'>{qty:g} {esc(str(it.get('unit') or '件'))}</td>"
            f"<td class='r'>{nw:,.1f} kg</td>"
            f"<td class='r'><b>{gw:,.1f} kg</b></td></tr>"
        )
    if not rows_html:
        rows_html = "<tr><td colspan='7' class='c' style='padding:18px;color:#64748b;'>暂无明细行</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{esc(pl_no)} - 装箱单 PACKING LIST</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "PingFang SC", "Microsoft YaHei", sans-serif; color: #111827; background: #edf1f7; font-size: 12.5px; line-height: 1.55; }}
  .toolbar {{ position: sticky; top: 0; background: #0f2b5b; color: #fff; padding: 10px 20px; display: flex; justify-content: space-between; align-items: center; }}
  .toolbar button {{ background: #165dff; color: #fff; border: none; padding: 8px 16px; border-radius: 7px; font-weight: 700; cursor: pointer; }}
  .sheet {{ max-width: 210mm; min-height: 270mm; margin: 18px auto 30px; background: #fff; padding: 16mm; box-shadow: 0 8px 30px rgba(15,43,91,0.12); }}
  .head {{ display: flex; justify-content: space-between; border-bottom: 3px solid #0f2b5b; padding-bottom: 12px; margin-bottom: 14px; }}
  .title {{ font-size: 22px; font-weight: 800; color: #0f2b5b; }}
  .sub {{ font-size: 11px; color: #475569; font-weight: 700; letter-spacing: 0.6px; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 14px; }}
  .box {{ border: 1px solid #d7e0ec; border-radius: 6px; padding: 10px 12px; background: #f8fafd; }}
  .lbl {{ font-size: 10.5px; color: #64748b; font-weight: 700; margin-bottom: 3px; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 16px; }}
  th {{ background: #0f2b5b; color: #fff; font-size: 11.5px; padding: 8px 7px; border: 1px solid #0f2b5b; text-align: left; }}
  td {{ padding: 8px 7px; border: 1px solid #dce3ee; }}
  .c {{ text-align: center; }} .r {{ text-align: right; white-space: nowrap; }} .mono {{ font-family: Consolas, monospace; }}
  tfoot td {{ background: #edf3ff; font-weight: 800; color: #0f2b5b; }}
  .sigs {{ display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin-top: 32px; }}
  .sig {{ border-top: 1px dashed #94a3b8; padding-top: 8px; font-size: 11.5px; color: #475569; }}
  @media print {{ body {{ background: #fff; }} .toolbar {{ display: none !important; }} .sheet {{ margin: 0; box-shadow: none; padding: 0; max-width: none; }} }}
</style>
</head>
<body>
  <div class="toolbar">
    <span>📦 A4 正式装箱单预览（单号：{esc(pl_no)}，不含价格可直接交报关/仓库/司机）</span>
    <button onclick="window.print()">🖨️ 打印 / 另存为 PDF</button>
  </div>
  <div class="sheet">
    <div class="head">
      <div>
        <div class="title">装箱单 / PACKING LIST</div>
        <div class="sub">УПАКОВОЧНЫЙ ЛИСТ · CROSS-BORDER CUSTOMS HANDOVER</div>
      </div>
      <div style="text-align:right;font-size:12px;">
        <div>单号 No.：<b>{esc(pl_no)}</b></div>
        <div>日期 Date：{now_dt.strftime('%Y-%m-%d')}</div>
        <div>运输方式：{mode}</div>
      </div>
    </div>
    <div class="grid2">
      <div class="box"><div class="lbl">发货人 / SHIPPER (Отправитель)</div><div style="font-weight:800;">{seller}</div></div>
      <div class="box"><div class="lbl">收货人 / CONSIGNEE (Получатель)</div><div style="font-weight:800;">{buyer}</div></div>
    </div>
    <div style="margin-bottom:12px;font-size:12px;color:#334155;"><b>路线 Route：</b>{route}</div>
    <table>
      <thead>
        <tr>
          <th class="c" style="width:36px;">#</th>
          <th>品名与规格 / Description</th>
          <th class="c" style="width:92px;">HS 编码</th>
          <th class="c" style="width:68px;">唛头 Marks</th>
          <th class="r" style="width:90px;">数量 / Qty</th>
          <th class="r" style="width:96px;">净重 / N.W.</th>
          <th class="r" style="width:96px;">毛重 / G.W.</th>
        </tr>
      </thead>
      <tbody>{rows_html}</tbody>
      <tfoot>
        <tr>
          <td colspan="4" class="r">合计 TOTAL / ИТОГО：</td>
          <td class="r">{tot_qty:g} 件</td>
          <td class="r">{tot_nw:,.1f} kg</td>
          <td class="r">{tot_gw:,.1f} kg</td>
        </tr>
      </tfoot>
    </table>
    <div class="sigs">
      <div class="sig">发货人 / 仓库签章 (Shipper / Warehouse)<br/><br/>日期 Date：________________</div>
      <div class="sig">承运司机 / 接货签收 (Driver / Receiver)<br/><br/>车牌/箱号：________________</div>
    </div>
  </div>
</body>
</html>"""


def build_client_statement_html(overview: dict[str, Any], orders: list[dict[str, Any]], client_filter: str = "") -> str:
    """Render a print-ready A4 Enterprise Monthly Billing & Receivables Statement."""
    import html as _html

    esc = _html.escape
    now_dt = datetime.now(BJT)
    ent = overview.get("enterprise") or {}
    company = esc(ent.get("company_name") or "霍尔果斯丝路国际物流有限公司")
    bank = esc(ent.get("company_bank_info") or "请联系我司财务核对对公收款账户")
    contact = esc(ent.get("company_contact") or "")
    flt = (client_filter or "").strip()
    rows = [o for o in orders if not flt or flt.lower() in (o.get("client_name") or "").lower()]

    pay_map = {"unpaid": ("未收款", "#d92d20"), "partial": ("已收定金", "#d97706"), "paid": ("已结清", "#0f8a5f")}
    tot_rev = 0.0
    tot_paid = 0.0
    tot_unpaid = 0.0
    tr_html = ""
    for i, o in enumerate(rows, 1):
        rev = float(o.get("freight_cny") or 0)
        pst = o.get("payment_status") or "unpaid"
        plbl, pcol = pay_map.get(pst, ("未收款", "#d92d20"))
        tot_rev += rev
        if pst == "paid":
            tot_paid += rev
        else:
            tot_unpaid += rev
        st_lbl = ORDER_STAGES[o["stage_idx"]] if 0 <= int(o.get("stage_idx") or 0) < len(ORDER_STAGES) else "--"
        tr_html += (
            f"<tr><td class='c'>{i}</td>"
            f"<td class='mono'>{esc(o.get('track_code') or '')}</td>"
            f"<td><b>{esc(o.get('ref_no') or '')}</b><div style='font-size:10.5px;color:#64748b;'>{esc(o.get('mode') or '')}</div></td>"
            f"<td>{esc(o.get('client_name') or '--')}</td>"
            f"<td>霍尔果斯 ➔ {esc(o.get('destination') or '')}</td>"
            f"<td>{esc(st_lbl)}</td>"
            f"<td class='r'><b>¥ {rev:,.2f}</b></td>"
            f"<td class='c' style='color:{pcol};font-weight:700;'>{plbl}</td></tr>"
        )
    if not tr_html:
        tr_html = "<tr><td colspan='8' class='c' style='padding:20px;color:#64748b;'>暂无符合条件的发运对账记录</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>运费对账单 - {company}</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "PingFang SC", "Microsoft YaHei", sans-serif; color: #111827; background: #edf1f7; font-size: 12px; line-height: 1.5; }}
  .toolbar {{ position: sticky; top: 0; background: #0f2b5b; color: #fff; padding: 10px 20px; display: flex; justify-content: space-between; align-items: center; }}
  .toolbar button {{ background: #165dff; color: #fff; border: none; padding: 8px 16px; border-radius: 7px; font-weight: 700; cursor: pointer; }}
  .sheet {{ max-width: 210mm; min-height: 270mm; margin: 18px auto 30px; background: #fff; padding: 15mm; box-shadow: 0 8px 30px rgba(15,43,91,0.12); }}
  .head {{ display: flex; justify-content: space-between; border-bottom: 3px solid #0f2b5b; padding-bottom: 10px; margin-bottom: 14px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 14px; }}
  .kpi {{ border: 1px solid #d7e0ec; border-radius: 8px; padding: 10px 12px; background: #f8fafd; }}
  .kpi span {{ display: block; font-size: 11px; color: #64748b; }}
  .kpi strong {{ font-size: 18px; color: #0f2b5b; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 16px; }}
  th {{ background: #0f2b5b; color: #fff; padding: 7px 6px; border: 1px solid #0f2b5b; font-size: 11px; text-align: left; }}
  td {{ padding: 7px 6px; border: 1px solid #dce3ee; }}
  .c {{ text-align: center; }} .r {{ text-align: right; white-space: nowrap; }} .mono {{ font-family: Consolas, monospace; font-size: 11px; }}
  .bank {{ border: 1px solid #bfdbfe; background: #edf3ff; border-radius: 8px; padding: 10px 12px; color: #1e3a8a; font-size: 12px; }}
  @media print {{ body {{ background: #fff; }} .toolbar {{ display: none !important; }} .sheet {{ margin: 0; box-shadow: none; padding: 0; max-width: none; }} }}
</style>
</head>
<body>
  <div class="toolbar">
    <span>🧾 A4 跨境物流运费月度对账单（共 {len(rows)} 票{f' · 客户：{esc(flt)}' if flt else ''}）</span>
    <button onclick="window.print()">🖨️ 打印 / 另存为 PDF</button>
  </div>
  <div class="sheet">
    <div class="head">
      <div>
        <div style="font-size:20px;font-weight:800;color:#0f2b5b;">{company} · 跨境运费对账单</div>
        <div style="font-size:11px;color:#475569;font-weight:700;">MONTHLY FREIGHT BILLING STATEMENT{f' — {esc(flt)}' if flt else ''}</div>
      </div>
      <div style="text-align:right;">
        <div>出单日期：{now_dt.strftime('%Y-%m-%d')}</div>
        <div>统计票数：{len(rows)} 票</div>
      </div>
    </div>
    <div class="kpis">
      <div class="kpi"><span>账单运费总额 (Total Billed)</span><strong>¥ {tot_rev:,.2f}</strong></div>
      <div class="kpi"><span>已回款结清 (Paid)</span><strong style="color:#0f8a5f;">¥ {tot_paid:,.2f}</strong></div>
      <div class="kpi"><span>待收应收款 (Receivable)</span><strong style="color:#d92d20;">¥ {tot_unpaid:,.2f}</strong></div>
    </div>
    <table>
      <thead>
        <tr><th class="c">#</th><th>追踪码</th><th>车牌 / 箱号</th><th>客户 / 货品</th><th>运输路线</th><th>当前进度</th><th class="r">运费金额</th><th class="c">回款状态</th></tr>
      </thead>
      <tbody>{tr_html}</tbody>
    </table>
    <div class="bank">
      <b>对公收款账户信息：</b>{bank}{f'<br/><b>联系方式：</b>{contact}' if contact else ''}
    </div>
  </div>
</body>
</html>"""
