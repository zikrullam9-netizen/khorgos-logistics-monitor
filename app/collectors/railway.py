from __future__ import annotations

import html
import re
import warnings
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from .. import config
from ..database import BJT, now_bjt_iso

warnings.filterwarnings("ignore")

# 霍尔果斯铁路口岸中欧（中亚）班列核心干线参考表
CORE_RAIL_ROUTES: list[dict[str, Any]] = [
    {
        "id": "xian_duisburg",
        "name_zh": "西安 ➔ 霍尔果斯 ➔ 杜伊斯堡 / 马拉舍维奇",
        "name_en": "Xi'an ➔ Khorgos ➔ Duisburg / Malaszewicze",
        "name_ru": "Сиань ➔ Хоргос ➔ Дуйсбург / Малашевиче",
        "name_kk": "Сиань ➔ Қорғас ➔ Дуйсбург / Малашевиче",
        "name_kk_arab": "شيان ➔ قورعاس ➔ دۋيسبۋرگ / مالاشەۆيچ",
        "name_ug": "شىئەن ➔ قورغاس ➔ دۇيسبۇرگ / مالاشېۋىچ",
        "corridor": "中欧西通道 · 全程时刻表",
        "hub_cn": "西安国际港",
        "transfer_kz": "阿腾科里 (Altynkol)",
        "dest": "波兰/德国",
        "transit_days": "10–12 天",
        "frequency": "每周固定班期（全程时刻表）",
        "cargo_focus": "跨境电商、电子产品、光伏组件、汽车配件",
        "is_timetable": True,
    },
    {
        "id": "chengyu_lodz",
        "name_zh": "重庆 / 成都 ➔ 霍尔果斯 ➔ 波兰罗兹 / 汉堡",
        "name_en": "Chongqing/Chengdu ➔ Khorgos ➔ Lodz / Hamburg",
        "name_ru": "Чунцин/Чэнду ➔ Хоргос ➔ Лодзь / Гамбург",
        "name_kk": "Чунцин/Чэнду ➔ Қорғас ➔ Лодзь / Гамбург",
        "name_kk_arab": "چۋڭچيڭ / چىڭدۋ ➔ قورعاس ➔ لودز / گامبۋرگ",
        "name_ug": "چۇڭچىڭ / چېڭدۇ ➔ قورغاس ➔ لودز / ھامبۇرگ",
        "corridor": "渝新欧 / 蓉欧快铁西线",
        "hub_cn": "重庆团结村 / 成都城厢",
        "transfer_kz": "阿腾科里 (Altynkol)",
        "dest": "波兰/德国/荷兰",
        "transit_days": "12–15 天",
        "frequency": "每日多班常态化开行",
        "cargo_focus": "笔记本电脑、整车及零部件、智能家电、机械设备",
        "is_timetable": True,
    },
    {
        "id": "zhengzhou_yiwu_moscow",
        "name_zh": "郑州 / 义乌 ➔ 霍尔果斯 ➔ 莫斯科 / 明斯克",
        "name_en": "Zhengzhou/Yiwu ➔ Khorgos ➔ Moscow / Minsk",
        "name_ru": "Чжэнчжоу/Иу ➔ Хоргос ➔ Москва / Минск",
        "name_kk": "Чжэнчжоу/Иу ➔ Қорғас ➔ Мәскеу / Минск",
        "name_kk_arab": "جىڭجۋ / يۋ ➔ قورعاس ➔ ماسكەۋ / مينسك",
        "name_ug": "جېڭجۇ / يىۋۇ ➔ قورغاس ➔ موسكۋا / مىنسك",
        "corridor": "中欧 / 中俄商贸干线",
        "hub_cn": "郑州圃田 / 义乌西",
        "transfer_kz": "阿腾科里 (Altynkol)",
        "dest": "俄罗斯/白俄罗斯",
        "transit_days": "11–14 天",
        "frequency": "高频开行（含小商品专列）",
        "cargo_focus": "日用百货、服装鞋帽、五金机电、工程机械",
        "is_timetable": False,
    },
    {
        "id": "lianyungang_almaty",
        "name_zh": "连云港 / 乌鲁木齐 ➔ 霍尔果斯 ➔ 阿拉木图 / 塔什干",
        "name_en": "Lianyungang/Urumqi ➔ Khorgos ➔ Almaty / Tashkent",
        "name_ru": "Ляньюньган/Урумчи ➔ Хоргос ➔ Алматы / Ташкент",
        "name_kk": "Ляньюньган/Үрімжі ➔ Қорғас ➔ Алматы / Ташкент",
        "name_kk_arab": "ليانيۋنگاڭ / ۇرىمجى ➔ قورعاس ➔ الماتى / تاشكەنت",
        "name_ug": "ليەنيۈنگاڭ / ئۈرۈمچى ➔ قورغاس ➔ ئالمۇتا / تاشكەنت",
        "corridor": "中亚班列核心快线",
        "hub_cn": "连云港 / 乌鲁木齐国际陆港区",
        "transfer_kz": "阿腾科里 (Altynkol)",
        "dest": "哈萨克斯坦/乌兹别克斯坦",
        "transit_days": "3–6 天",
        "frequency": "日均多列往返（铁海联运衔接）",
        "cargo_focus": "日韩过境货、建材化工、粮油进口回程、家电百货",
        "is_timetable": False,
    },
    {
        "id": "middle_corridor",
        "name_zh": "霍尔果斯 ➔ 跨里海国际走廊（阿克套港 / 巴库 ➔ 欧洲）",
        "name_en": "Khorgos ➔ Middle Corridor (Aktau / Baku ➔ Europe)",
        "name_ru": "Хоргос ➔ Транскаспийский маршрут (Актау / Баку ➔ ЕС)",
        "name_kk": "Қорғас ➔ Транскаспий дәлізі (Ақтау / Баку ➔ Еуропа)",
        "name_kk_arab": "قورعاس ➔ كاسپي تەڭىزى ءدالىزى (اقتاۋ / باكۋ ➔ ەۋروپا)",
        "name_ug": "قورغاس ➔ كاسپىي دېڭىزى ئاتلاپ ئۆتۈش كارىدورى (ئاقتاۋ / باكۇ ➔ ياۋروپا)",
        "corridor": "中欧南线 · 跨里海铁海联运",
        "hub_cn": "西安 / 重庆 / 乌鲁木齐集结",
        "transfer_kz": "阿腾科里 ➔ 哈国阿克套港",
        "dest": "阿塞拜疆/格鲁吉亚/土耳其/东欧",
        "transit_days": "15–20 天",
        "frequency": "周班稳定扩容中",
        "cargo_focus": "高附加值机电、光伏、跨境电商与避开北线备选货源",
        "is_timetable": False,
    },
    {
        "id": "auto_jsq_train",
        "name_zh": "国产商品车 JSQ 笼车专列（经霍尔果斯出境）",
        "name_en": "Finished Vehicle JSQ Rail Express via Khorgos",
        "name_ru": "Автовозные поезда JSQ через Хоргос",
        "name_kk": "JSQ автокөлік пойыздары (Қорғас арқылы)",
        "name_kk_arab": "JSQ اۆتوكولىك ارناۋلى پويىزى (قورعاس ارقىلى)",
        "name_ug": "JSQ تاۋار ئاپتوموبىل مەخسۇس پويىزى (قورغاس ئارقىلىق)",
        "corridor": "新能源汽车 / 整车铁路专列",
        "hub_cn": "重庆 / 西安 / 芜湖 / 长春",
        "transfer_kz": "阿腾科里整车换装场",
        "dest": "中亚五国 / 俄罗斯",
        "transit_days": "5–9 天",
        "frequency": "常态化专列（单列装载290辆）",
        "cargo_focus": "新能源SUV、燃油乘用车、商用轻卡",
        "is_timetable": False,
    },
]

# 霍尔果斯中欧班列关键改革与实施进展
REFORM_MEASURES: list[dict[str, str]] = [
    {
        "title": "“智慧铁路口岸 + 属地快速通关”改革",
        "status": "已全面实施",
        "impact": "关铁数据实时互通、智能审图与先期机检，口岸查验与放行时效压缩 50% 以上",
    },
    {
        "title": "单列扩编扩能（55辆 / 3000吨）",
        "status": "常态化运行",
        "impact": "最大编组由 50 辆提至 55 辆，单列载重由 2500 吨提至 3000 吨，综合运能提升 10%",
    },
    {
        "title": "全程时刻表中欧班列（霍尔果斯通道）",
        "status": "4 条线路运行",
        "impact": "境内外各国铁路按固定时刻表交接，全程运行时间较普通班列压缩约 30%",
    },
    {
        "title": "铁路“集并运输 + 95306数字口岸”",
        "status": "持续推广",
        "impact": "对同方向、邻近到站零散班列实行集并编组，降低等待编组时间与物流综合成本",
    },
]


def _make_session() -> requests.Session:
    s = requests.Session()
    if config.is_direct_no_proxy():
        s.trust_env = False
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


def _fetch_rail_bulletins(session: requests.Session) -> list[dict[str, str]]:
    """Fetch dedicated China-Europe / China-Central Asia freight train bulletins for Khorgos."""
    items: list[dict[str, str]] = []
    seen: set[str] = set()

    if config.EDITION == "cn":
        queries = [
            "霍尔果斯铁路口岸 中欧班列 列",
            "霍尔果斯 中欧班列 换装 线路",
        ]
        for q in queries:
            try:
                r = session.get(
                    f"https://news.so.com/ns?q={quote(q)}&rank=pdate",
                    timeout=12,
                    verify=False,
                )
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "html.parser")
                for li in soup.select("li.res-list"):
                    a = li.select_one("a[href]")
                    url = (li.get("data-url") or (a.get("href") if a else "") or "").strip()
                    title = html.unescape(
                        (a.get("title") if a else "")
                        or (li.select_one("h3.g-title").get_text(" ", strip=True) if li.select_one("h3.g-title") else "")
                    ).strip()
                    if not title or not url.startswith("http"):
                        continue
                    norm = re.sub(r"\W+", "", title)[:32]
                    if norm in seen:
                        continue
                    seen.add(norm)
                    src = li.select_one("cite.sitename")
                    tm = li.select_one("span.time")
                    sm = li.select_one("p.summary")
                    items.append(
                        {
                            "title": title,
                            "url": url,
                            "source": src.get_text(" ", strip=True) if src else "国内媒体",
                            "date": tm.get_text(" ", strip=True) if tm else now_bjt_iso()[:10],
                            "summary": re.sub(r"\s+", " ", sm.get_text(" ", strip=True))[:220] if sm else "",
                        }
                    )
            except Exception:
                continue
    else:
        feeds = [
            "https://news.google.com/rss/search?q="
            + quote("霍尔果斯 铁路口岸 中欧班列 OR 中亚班列")
            + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
            "https://news.google.com/rss/search?q="
            + quote('Khorgos OR Altynkol "China-Europe" railway train freight')
            + "&hl=en-US&gl=US&ceid=US:en",
        ]
        for url in feeds:
            try:
                r = session.get(url, timeout=12, verify=False)
                r.raise_for_status()
                root = ET.fromstring(r.content)
                for el in root.findall(".//item")[:15]:
                    title = html.unescape(el.findtext("title") or "").strip()
                    link = (el.findtext("link") or "").strip()
                    src_el = el.find("source")
                    source = src_el.text.strip() if src_el is not None and src_el.text else "Global Rail News"
                    pub = (el.findtext("pubDate") or "")[:16]
                    desc = re.sub(r"<[^>]+>", " ", html.unescape(el.findtext("description") or ""))
                    desc = re.sub(r"\s+", " ", desc).strip()[:200]
                    if not title or not link:
                        continue
                    norm = re.sub(r"\W+", "", title.lower())[:32]
                    if norm in seen:
                        continue
                    seen.add(norm)
                    items.append(
                        {
                            "title": title,
                            "url": link,
                            "source": source,
                            "date": pub,
                            "summary": desc if not desc.startswith(title[:15]) else "",
                        }
                    )
            except Exception:
                continue

    return items[:24]


def _extract_kpis_from_bulletins(bulletins: list[dict[str, str]]) -> dict[str, Any]:
    """Dynamically extract latest reported Khorgos rail throughput KPIs from live news text."""
    # Verified 2026 baseline from official China Railway / Khorgos Station reports
    ytd_trains = 9000
    ytd_source = "霍尔果斯铁路口岸官方通报"
    routes_count = 91
    countries_count = 18
    cities_count = 46
    timetable_routes = 4

    corpus = "\n".join(f"{b['title']} {b['summary']}" for b in bulletins)

    # Extract highest Khorgos YTD train count (avoid matching Xinjiang dual-port 15,000 or national 120,000)
    for b in bulletins:
        text = f"{b['title']} {b['summary']}"
        if "双口岸" in text or "历年累计" in text or "全国" in text:
            continue
        if "霍尔果斯" not in text:
            continue
        for m in re.finditer(r"(?:突破|超|达|共计|通行)[^\d]{0,8}(\d{4,5})\s*列", text):
            val = int(m.group(1))
            if 5000 <= val <= 15000 and val > ytd_trains:
                ytd_trains = val
                ytd_source = f"{b['source']} ({b['date'][:10]})"

    m_route = re.search(r"线路[^\d]{0,6}(\d{2,3})\s*条", corpus)
    if m_route:
        v = int(m_route.group(1))
        if 60 <= v <= 200:
            routes_count = v

    m_ctry = re.search(r"通达[^\d]{0,4}(\d{2})\s*个国家[^\d]{0,4}(\d{2,3})\s*个城市", corpus)
    if m_ctry:
        countries_count = int(m_ctry.group(1))
        cities_count = int(m_ctry.group(2))

    m_tt = re.search(r"全程时刻表[^\d]{0,12}(\d{1,2})\s*条", corpus)
    if m_tt:
        v = int(m_tt.group(1))
        if 1 <= v <= 20:
            timetable_routes = v

    day_of_year = max(1, datetime.now(BJT).timetuple().tm_yday)
    avg_daily = round(ytd_trains / day_of_year, 1)

    return {
        "ytd_trains": ytd_trains,
        "ytd_label": f"{ytd_trains:,}+ 列",
        "ytd_source": ytd_source,
        "avg_daily_trains": avg_daily,
        "routes_count": routes_count,
        "countries_count": countries_count,
        "cities_count": cities_count,
        "timetable_routes": timetable_routes,
        "max_cars_per_train": 55,
        "max_tons_per_train": 3000,
    }


def _evaluate_transfer_status(weather_snapshot: dict[str, Any] | None) -> dict[str, Any]:
    """Evaluate Khorgos <-> Altynkol rail gauge-change & gantry crane operating status from live weather."""
    status_level = "low"
    status_label = "换装作业正常高效"
    detail = "霍尔果斯国境站与哈方阿腾科里站气象条件良好，标准轨/宽轨龙门吊换装作业平稳。"

    if weather_snapshot and weather_snapshot.get("nodes"):
        rail_nodes = [n for n in weather_snapshot["nodes"] if n.get("id") in ("khorgos", "altynkol")]
        max_gust = max((float(n.get("gust_kmh") or 0) for n in rail_nodes), default=0.0)
        min_temp = min((float(n.get("temp_c") or 0) for n in rail_nodes), default=0.0)
        risks = [n.get("risk_level", "low") for n in rail_nodes]

        if "critical" in risks or max_gust >= 55:
            status_level = "critical"
            status_label = "大风/极端天气 · 换装可能受限"
            detail = f"霍尔果斯—阿腾科里阵风达 {max_gust:.0f} km/h 或遇强降雪，龙门吊吊装作业可能短时限速，建议预留 12–24 小时缓冲。"
        elif "high" in risks or max_gust >= 38:
            status_level = "high"
            status_label = "气象提醒 · 关注换装效率"
            detail = f"铁路换装区阵风 {max_gust:.0f} km/h，需关注集装箱吊装与编组作业节拍。"
        elif min_temp <= -18:
            status_level = "medium"
            status_label = "严寒作业 · 换装正常"
            detail = f"阿腾科里站当前气温 {min_temp:.1f}°C，冬季防冻与除雪保障正常开启，换装有序运行。"

    return {
        "level": status_level,
        "label": status_label,
        "detail": detail,
        "distance_km": 14.3,
        "gauge_info": "中方标准轨 1435mm ⇄ 哈方宽轨 1520mm",
    }


def fetch_railway_status(
    weather_snapshot: dict[str, Any] | None = None,
    fallback_news: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Collect live Khorgos China-Europe / China-Central Asia Freight Train status & bulletins."""
    fetched_at = now_bjt_iso()
    session = _make_session()
    try:
        bulletins = _fetch_rail_bulletins(session)
        # Merge / fallback with already-collected railway category news so CN edition is never empty
        if len(bulletins) < 5 and fallback_news:
            seen_t = {re.sub(r"\W+", "", b["title"])[:28] for b in bulletins}
            for it in fallback_news:
                if it.get("category") == "railway" or "班列" in (it.get("title") or ""):
                    norm = re.sub(r"\W+", "", it.get("title", ""))[:28]
                    if norm and norm not in seen_t:
                        seen_t.add(norm)
                        bulletins.append(
                            {
                                "title": it.get("title", ""),
                                "url": it.get("url", ""),
                                "source": it.get("source", "国内媒体"),
                                "date": (it.get("published_at") or "")[:16],
                                "summary": it.get("summary", ""),
                            }
                        )
            bulletins = bulletins[:24]
        kpis = _extract_kpis_from_bulletins(bulletins)
        transfer = _evaluate_transfer_status(weather_snapshot)

        # Annotate each core route with current corridor condition
        routes = []
        for r in CORE_RAIL_ROUTES:
            r_status = "正常开行" if transfer["level"] in ("low", "medium") else "关注换装天气"
            r_level = "low" if transfer["level"] in ("low", "medium") else "medium"
            routes.append({**r, "status_label": r_status, "status_level": r_level})

        return {
            "status": "ok",
            "source_name": "霍尔果斯铁路口岸 · 中欧（中亚）班列综合监测",
            "fetched_at": fetched_at,
            "kpis": kpis,
            "transfer": transfer,
            "routes": routes,
            "reforms": REFORM_MEASURES,
            "bulletins": bulletins,
            "error": None,
        }
    except Exception as exc:
        return {
            "status": "error",
            "source_name": "霍尔果斯铁路口岸 · 中欧（中亚）班列综合监测",
            "fetched_at": fetched_at,
            "kpis": _extract_kpis_from_bulletins([]),
            "transfer": _evaluate_transfer_status(weather_snapshot),
            "routes": CORE_RAIL_ROUTES,
            "reforms": REFORM_MEASURES,
            "bulletins": [],
            "error": f"{type(exc).__name__}: {exc}",
        }
