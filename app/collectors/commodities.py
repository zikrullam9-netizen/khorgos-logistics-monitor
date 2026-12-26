from __future__ import annotations

import warnings
from typing import Any

import requests

from .. import config
from ..database import now_bjt_iso

warnings.filterwarnings("ignore")

# 霍尔果斯口岸核心进出口大宗与农副商品实时监控清单
# direction: "import" (自哈萨克斯坦/中亚进口主力) | "export" (自中国经霍尔果斯出口主力)
COMMODITY_CATALOG: list[dict[str, Any]] = [
    # ---- 金属与矿产 (哈萨克斯坦矿产进口主力) ----
    {"code": "nf_CU0", "symbol": "CU", "name_zh": "电解铜", "name_en": "Copper (SHFE)", "name_ru": "Медь (SHFE)", "name_kk": "Мыс (SHFE)", "name_kk_arab": "مىس (SHFE)", "name_ug": "ئېلېكترولىتلىق مىس", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "上期所", "note_zh": "哈国核心出口有色金属，经霍尔果斯/阿拉山口大量入华"},
    {"code": "nf_AL0", "symbol": "AL", "name_zh": "电解铝", "name_en": "Aluminum (SHFE)", "name_ru": "Алюминий (SHFE)", "name_kk": "Алюминий (SHFE)", "name_kk_arab": "اليۋميني (SHFE)", "name_ug": "ئېلېكترولىتلىق ئاليۇمىن", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "上期所", "note_zh": "中哈铝锭及铝材双向贸易基准价"},
    {"code": "nf_ZN0", "symbol": "ZN", "name_zh": "精炼锌", "name_en": "Zinc (SHFE)", "name_ru": "Цинк (SHFE)", "name_kk": "Мырыш (SHFE)", "name_kk_arab": "مىرىش (SHFE)", "name_ug": "ساپ سىنىك", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "上期所", "note_zh": "哈萨克斯坦锌锭及锌精矿进口主力品种"},
    {"code": "nf_NI0", "symbol": "NI", "name_zh": "电解镍", "name_en": "Nickel (SHFE)", "name_ru": "Никель (SHFE)", "name_kk": "Никель (SHFE)", "name_kk_arab": "نيكەل (SHFE)", "name_ug": "ئېلېكترولىتلىق نىكېل", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "上期所", "note_zh": "中亚/俄语区有色金属与电池材料进口基准"},
    {"code": "nf_I0", "symbol": "I", "name_zh": "铁矿石", "name_en": "Iron Ore (DCE)", "name_ru": "Железная руда", "name_kk": "Темір кені", "name_kk_arab": "تەمىر كەنى", "name_ug": "تۆمۈر رۇدىسى", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "哈萨克斯坦铁矿球团铁路进口重要参考"},
    {"code": "nf_AU0", "symbol": "AU", "name_zh": "黄金", "name_en": "Gold (SHFE)", "name_ru": "Золото (SHFE)", "name_kk": "Алтын (SHFE)", "name_kk_arab": "التىن (SHFE)", "name_ug": "ئالتۇن", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/克", "unit_en": "CNY/g", "exchange": "上期所", "note_zh": "中亚贵金属采掘与避险计价参考"},
    {"code": "nf_AG0", "symbol": "AG", "name_zh": "白银", "name_en": "Silver (SHFE)", "name_ru": "Серебро (SHFE)", "name_kk": "Күміс (SHFE)", "name_kk_arab": "كۇمىس (SHFE)", "name_ug": "كۈمۈش", "category": "metals", "direction": "import", "currency": "CNY", "unit_zh": "元/千克", "unit_en": "CNY/kg", "exchange": "上期所", "note_zh": "工业银与中亚伴生矿价格指标"},

    # ---- 能源与化工 ----
    {"code": "hf_OIL", "symbol": "BRENT", "name_zh": "布伦特原油", "name_en": "Brent Crude Oil", "name_ru": "Нефть Brent", "name_kk": "Brent мұнайы", "name_kk_arab": "Brent مۇنايى", "name_ug": "برېنت خام نېفىتى", "category": "energy", "direction": "import", "currency": "USD", "unit_zh": "美元/桶", "unit_en": "USD/bbl", "exchange": "ICE国际", "note_zh": "中哈原油管道及国际成品油运费风向标"},
    {"code": "nf_SC0", "symbol": "SC", "name_zh": "上海原油", "name_en": "Shanghai Crude", "name_ru": "Нефть (INE)", "name_kk": "Шанхай мұнайы", "name_kk_arab": "شاڭحاي مۇنايى", "name_ug": "شاڭخەي خام نېفىتى", "category": "energy", "direction": "import", "currency": "CNY", "unit_zh": "元/桶", "unit_en": "CNY/bbl", "exchange": "上期能源", "note_zh": "国内人民币计价原油与柴油成本基准"},
    {"code": "hf_NG", "symbol": "NG", "name_zh": "国际天然气", "name_en": "Natural Gas", "name_ru": "Природный газ", "name_kk": "Табиғи газ", "name_kk_arab": "تابيعي گاز", "name_ug": "خەلقئارا تەبىئىي گاز", "category": "energy", "direction": "import", "currency": "USD", "unit_zh": "美元/百万英热", "unit_en": "USD/MMBtu", "exchange": "NYMEX", "note_zh": "中国-中亚天然气管道（霍尔果斯首站）国际气价参考"},
    {"code": "nf_JM0", "symbol": "JM", "name_zh": "焦煤", "name_en": "Coking Coal", "name_ru": "Коксующийся уголь", "name_kk": "Кокстелетін көмір", "name_kk_arab": "كوكس كومىرى", "name_ug": "كوكس كۆمۈرى", "category": "energy", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "中亚煤炭与冶金燃料进口参考价"},
    {"code": "nf_PP0", "symbol": "PP", "name_zh": "聚丙烯 (PP)", "name_en": "Polypropylene (PP)", "name_ru": "Полипропилен (PP)", "name_kk": "Полипропилен (PP)", "name_kk_arab": "پوليپروپيلەن (PP)", "name_ug": "پولىپروپىلېن (PP)", "category": "energy", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "中国出口中亚包装、编织袋、日用塑料制品核心原料"},
    {"code": "nf_L0", "symbol": "PE", "name_zh": "聚乙烯 (PE)", "name_en": "Polyethylene (PE)", "name_ru": "Полиэтилен (PE)", "name_kk": "Полиэтилен (PE)", "name_kk_arab": "پوليەتيلەن (PE)", "name_ug": "پولىئېتىلېن (PE)", "category": "energy", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "农膜、管材及跨境化工原料出口主力"},
    {"code": "nf_V0", "symbol": "PVC", "name_zh": "PVC 建材树脂", "name_en": "PVC Resin", "name_ru": "ПВХ смола", "name_kk": "ПВХ шайыры", "name_kk_arab": "PVC شايىرى", "name_ug": "PVC قۇرۇلۇش دېۋىرقىيى", "category": "energy", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "新疆优势化工产能，大量经霍尔果斯出口中亚建材市场"},

    # ---- 新能源与基建制造 (中国出口主力) ----
    {"code": "nf_LC0", "symbol": "LC", "name_zh": "碳酸锂", "name_en": "Lithium Carbonate", "name_ru": "Карбонат лития", "name_kk": "Литий карбонаты", "name_kk_arab": "ليتي كاربوناتى", "name_ug": "لىتىي كاربونات", "category": "industry", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "广期所", "note_zh": "霍尔果斯新能源汽车与锂电出口产业链核心价格指标"},
    {"code": "nf_RB0", "symbol": "RB", "name_zh": "螺纹钢", "name_en": "Rebar Steel", "name_ru": "Арматура (Сталь)", "name_kk": "Арматура болаты", "name_kk_arab": "ارماتۋرا بولاتى", "name_ug": "قۇرۇلۇش پولات چىۋىقى", "category": "industry", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "上期所", "note_zh": "中亚基础设施建设钢材出口报价基准"},
    {"code": "nf_HC0", "symbol": "HC", "name_zh": "热轧卷板", "name_en": "Hot-Rolled Coil", "name_ru": "Горячекатаный прокат", "name_kk": "Ыстықтай илектелген болат", "name_kk_arab": "ىستىقتاي بولات تاباقشا", "name_ug": "ئىسسىق يۆگەلمە پولات تاختا", "category": "industry", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "上期所", "note_zh": "汽车制造、机械设备与钢结构出口原料"},
    {"code": "nf_FG0", "symbol": "FG", "name_zh": "平板玻璃", "name_en": "Flat Glass", "name_ru": "Листовое стекло", "name_kk": "Табақ шыны", "name_kk_arab": "تاباق شىنى", "name_ug": "تەكشى ئەينەك", "category": "industry", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "郑商所", "note_zh": "中亚地产与建材出口风向标"},

    # ---- 粮油与农副产品 (中亚粮油进口 + 新疆果蔬绿通出口) ----
    {"code": "hf_W", "symbol": "WHEAT", "name_zh": "国际小麦", "name_en": "CBOT Wheat", "name_ru": "Пшеница (CBOT)", "name_kk": "Бидай (CBOT)", "name_kk_arab": "بيداي (CBOT)", "name_ug": "خەلقئارا بۇغداي", "category": "agri", "direction": "import", "currency": "USX", "unit_zh": "美分/蒲式耳", "unit_en": "US¢/bu", "exchange": "CBOT国际", "note_zh": "哈萨克斯坦小麦/面粉经霍尔果斯铁路进口国际基准"},
    {"code": "nf_OI0", "symbol": "OI", "name_zh": "菜籽油", "name_en": "Rapeseed Oil", "name_ru": "Рапсовое масло", "name_kk": "Рапс майы", "name_kk_arab": "راپس مايى", "name_ug": "قىچا مېيى", "category": "agri", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "郑商所", "note_zh": "哈萨克斯坦植物油/葵花籽油进口国内对标价"},
    {"code": "nf_Y0", "symbol": "Y", "name_zh": "豆油", "name_en": "Soybean Oil", "name_ru": "Соевое масло", "name_kk": "Соя майы", "name_kk_arab": "سويا مايى", "name_ug": "دادۇر مېيى", "category": "agri", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "食用植物油进口行情参考"},
    {"code": "nf_C0", "symbol": "C", "name_zh": "玉米", "name_en": "Corn (DCE)", "name_ru": "Кукуруза (DCE)", "name_kk": "Жүгері (DCE)", "name_kk_arab": "جۇگەرى (DCE)", "name_ug": "قوناق", "category": "agri", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "中亚饲料谷物（大麦/玉米）进口参考"},
    {"code": "nf_M0", "symbol": "M", "name_zh": "豆粕", "name_en": "Soybean Meal", "name_ru": "Соевый шрот", "name_kk": "Соя күнжарасы", "name_kk_arab": "سويا كۇنجاراسى", "name_ug": "دادۇر كۈنجۈرىسى", "category": "agri", "direction": "import", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "中亚油籽粕类饲料进口价格参考"},
    {"code": "nf_CF0", "symbol": "CF", "name_zh": "新疆棉花", "name_en": "Cotton (CZCE)", "name_ru": "Хлопок (CZCE)", "name_kk": "Мақта (CZCE)", "name_kk_arab": "شىنجاڭ ماقتاسى", "name_ug": "شىنجاڭ پاختىسى", "category": "agri", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "郑商所", "note_zh": "新疆纺织服装及棉纱经霍尔果斯西行出口核心原料"},
    {"code": "nf_AP0", "symbol": "AP", "name_zh": "鲜苹果", "name_en": "Fresh Apples", "name_ru": "Свежие яблоки", "name_kk": "Жаңа алма", "name_kk_arab": "جاڭا الما", "name_ug": "يېڭى ئالما", "category": "agri", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "郑商所", "note_zh": "霍尔果斯农副产品“绿色通道”主打出口果蔬"},
    {"code": "nf_CJ0", "symbol": "CJ", "name_zh": "新疆红枣", "name_en": "Red Dates (Jujube)", "name_ru": "Финики / Унаби", "name_kk": "Қызыл құрма", "name_kk_arab": "شىنجاڭ شىلانى", "name_ug": "شىنجاڭ چىلىنى", "category": "agri", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "郑商所", "note_zh": "新疆特色干果出口中亚及俄罗斯市场代表品类"},
    {"code": "nf_LH0", "symbol": "LH", "name_zh": "生猪 / 冷链肉类", "name_en": "Live Hogs / Meat", "name_ru": "Свинина / Мясо", "name_kk": "Ет өнімдері", "name_kk_arab": "سۋىق تىزبەك ەت ونىمدەرى", "name_ug": "سوغۇق زەنجىر گۆش مەھسۇلاتلىرى", "category": "agri", "direction": "export", "currency": "CNY", "unit_zh": "元/吨", "unit_en": "CNY/t", "exchange": "大商所", "note_zh": "跨境冷链肉禽与农牧产品贸易价格参考"},
]


def _safe_float(val: str) -> float | None:
    try:
        f = float(val)
        return f if f > 0 else None
    except Exception:
        return None


def fetch_commodity_prices(fx_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch live real-time prices for all 27 Khorgos import/export commodities via Sina Finance API."""
    fetched_at = now_bjt_iso()
    rates_map = {"CNY": 1.0, "USD": 0.149, "KZT": 68.96}
    if fx_snapshot and fx_snapshot.get("rates"):
        for r in fx_snapshot["rates"]:
            rates_map[r["code"]] = float(r["rate_per_cny"])

    usd_per_cny = rates_map.get("USD", 0.149)
    cny_per_usd = 1.0 / usd_per_cny if usd_per_cny > 0 else 6.71
    kzt_per_cny = rates_map.get("KZT", 68.96)

    session = requests.Session()
    if config.is_direct_no_proxy():
        session.trust_env = False
    session.headers.update(
        {
            "User-Agent": config.USER_AGENT,
            "Referer": "https://finance.sina.com.cn/",
        }
    )

    codes = [c["code"] for c in COMMODITY_CATALOG]
    url = "https://hq.sinajs.cn/list=" + ",".join(codes)
    meta_map = {c["code"]: c for c in COMMODITY_CATALOG}

    try:
        resp = session.get(url, timeout=14, verify=False)
        resp.raise_for_status()
        resp.encoding = "gbk"

        parsed: dict[str, dict[str, Any]] = {}
        for line in resp.text.strip().splitlines():
            if "hq_str_" not in line or '="' not in line:
                continue
            key = line.split("hq_str_", 1)[1].split("=", 1)[0].strip()
            val = line.split('="', 1)[1].rstrip('";').strip()
            if not val or key not in meta_map:
                continue
            parts = val.split(",")
            meta = meta_map[key]

            last_price: float | None = None
            prev_price: float | None = None
            high_price: float | None = None
            low_price: float | None = None
            quote_date = fetched_at[:10]

            if key.startswith("nf_") and len(parts) >= 11:
                last_price = _safe_float(parts[8]) or _safe_float(parts[6]) or _safe_float(parts[7])
                prev_price = _safe_float(parts[10]) or _safe_float(parts[5])
                high_price = _safe_float(parts[3])
                low_price = _safe_float(parts[4])
                if len(parts) > 17 and parts[17]:
                    quote_date = parts[17]
            elif key.startswith("hf_") and len(parts) >= 8:
                last_price = _safe_float(parts[0])
                prev_price = _safe_float(parts[7])
                high_price = _safe_float(parts[4])
                low_price = _safe_float(parts[5])
                if len(parts) > 12 and parts[12]:
                    quote_date = parts[12]

            if not last_price:
                continue

            change_abs = round(last_price - prev_price, 3) if prev_price else 0.0
            change_pct = round(((last_price - prev_price) / prev_price) * 100.0, 2) if prev_price else 0.0

            # Multi-currency conversion for easy comparison
            cur = meta["currency"]
            price_cny: float | None = None
            price_usd: float | None = None
            price_kzt: float | None = None
            extra_ton_hint = ""

            if cur == "CNY":
                price_cny = round(last_price, 2)
                price_usd = round(last_price * usd_per_cny, 2)
                price_kzt = round(last_price * kzt_per_cny, 0)
            elif cur == "USD":
                price_usd = round(last_price, 2)
                price_cny = round(last_price * cny_per_usd, 2)
                price_kzt = round(price_cny * kzt_per_cny, 0)
            elif cur == "USX":
                # CBOT Wheat is in US cents per bushel; 1 metric ton wheat ≈ 36.7437 bushels
                usd_per_ton = (last_price / 100.0) * 36.7437
                price_usd = round(usd_per_ton, 2)
                price_cny = round(usd_per_ton * cny_per_usd, 2)
                price_kzt = round(price_cny * kzt_per_cny, 0)
                extra_ton_hint = f"≈ {price_cny:,.0f} 元/吨"

            parsed[key] = {
                **meta,
                "price": round(last_price, 3 if last_price < 20 else 2),
                "prev_price": round(prev_price, 3 if (prev_price or 0) < 20 else 2) if prev_price else None,
                "high_price": round(high_price, 2) if high_price else None,
                "low_price": round(low_price, 2) if low_price else None,
                "change_abs": change_abs,
                "change_pct": change_pct,
                "price_cny": price_cny,
                "price_usd": price_usd,
                "price_kzt": price_kzt,
                "extra_ton_hint": extra_ton_hint,
                "quote_date": quote_date,
            }

        items = [parsed[c["code"]] for c in COMMODITY_CATALOG if c["code"] in parsed]
        up_count = sum(1 for x in items if x["change_pct"] > 0)
        down_count = sum(1 for x in items if x["change_pct"] < 0)
        top_gainer = max(items, key=lambda x: x["change_pct"]) if items else None
        top_loser = min(items, key=lambda x: x["change_pct"]) if items else None

        return {
            "status": "ok" if items else "empty",
            "source_name": "上期所 / 大商所 / 郑商所 / 广期所 / ICE / CBOT 实时行情",
            "fetched_at": fetched_at,
            "count": len(items),
            "up_count": up_count,
            "down_count": down_count,
            "flat_count": len(items) - up_count - down_count,
            "top_gainer": top_gainer,
            "top_loser": top_loser,
            "items": items,
            "error": None if items else "未获取到商品实时行情",
        }
    except Exception as exc:
        return {
            "status": "error",
            "source_name": "进出口大宗与农副商品实时行情",
            "fetched_at": fetched_at,
            "count": 0,
            "up_count": 0,
            "down_count": 0,
            "flat_count": 0,
            "top_gainer": None,
            "top_loser": None,
            "items": [],
            "error": f"{type(exc).__name__}: {exc}",
        }
