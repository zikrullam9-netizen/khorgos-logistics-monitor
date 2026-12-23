from __future__ import annotations

import hashlib
import html
import re
import warnings
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from .. import config
from ..database import BJT, now_bjt_iso

warnings.filterwarnings("ignore")

TAG_RULES = [
    ("中欧班列", r"中欧班列|中亚班列|铁路口岸|阿腾科里|换装|铁海联运|rail|train"),
    ("海关政策", r"海关|通关|查验|保税|单一窗口|改革|便利化|公告|边检|customs"),
    ("公路/TIR", r"公路口岸|努尔饶尔|TIR|汽运|卡车|货车|商品车|自驾出口|摆渡|Nur Zholy|Нур Жолы"),
    ("排队/拥堵", r"排队|拥堵|滞留|CarGoRuqsat|预约|放号|очередь|задерж|queue|congestion"),
    ("汽车出口", r"商品车|新能源汽?车|整车|二手车|汽车出口"),
    ("农副/冷链", r"果蔬|农产品|冷链|绿通|生鲜|粮食"),
    ("气象/突发", r"暴雪|大风|大雾|闭关|暂停|节假日|放假|预警|辟谣|不实|закрыт"),
    ("外贸数据", r"突破|增长|亿元|万吨|列！|列次|万辆|创新高|纪录"),
]


def _make_session() -> requests.Session:
    s = requests.Session()
    if config.is_direct_no_proxy():
        s.trust_env = False
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


def _normalize_title(title: str) -> str:
    t = re.sub(r"\s+[-–—|]\s+[^-–—|]{2,25}$", "", title or "").strip()
    t = re.sub(r"[\s\W_]+", "", t.lower())
    return t[:64]


def _clean_title_and_source(raw_title: str, raw_source: str) -> tuple[str, str]:
    title = html.unescape(raw_title or "").strip()
    source = html.unescape(raw_source or "").strip()
    m = re.match(r"^(.*)\s+[-–—]\s+([^-–—]{2,30})$", title)
    if m:
        clean_t = m.group(1).strip()
        tail_s = m.group(2).strip()
        if not source or source == tail_s:
            return clean_t, source or tail_s
        return clean_t, source
    return title, source or "网络资讯"


def _parse_pubdate(raw_date: str) -> str:
    if not raw_date:
        return now_bjt_iso()
    s = raw_date.strip()
    now = datetime.now(BJT)

    # Chinese relative timestamps (from 360 News): "15分钟前", "3小时前", "2天前", "昨天 14:20"
    m_min = re.search(r"(\d+)\s*分钟前", s)
    if m_min:
        return (now - timedelta(minutes=int(m_min.group(1)))).strftime("%Y-%m-%d %H:%M:%S")
    m_hr = re.search(r"(\d+)\s*小时前", s)
    if m_hr:
        return (now - timedelta(hours=int(m_hr.group(1)))).strftime("%Y-%m-%d %H:%M:%S")
    m_day = re.search(r"(\d+)\s*天前", s)
    if m_day:
        return (now - timedelta(days=int(m_day.group(1)))).strftime("%Y-%m-%d %H:%M:%S")
    if "刚刚" in s:
        return now.strftime("%Y-%m-%d %H:%M:%S")

    # Standard YYYY-MM-DD HH:MM or YYYY-MM-DD
    m_cn = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})(?:[日\s]+(\d{1,2}):(\d{2}))?", s)
    if m_cn:
        y, mo, d = int(m_cn.group(1)), int(m_cn.group(2)), int(m_cn.group(3))
        hh = int(m_cn.group(4)) if m_cn.group(4) else 8
        mm = int(m_cn.group(5)) if m_cn.group(5) else 0
        try:
            return datetime(y, mo, d, hh, mm, 0, tzinfo=BJT).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass

    # RFC 2822 (RSS pubDate)
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(BJT).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass

    # ISO-8601
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(BJT).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return now_bjt_iso()


def _build_feed_url(feed: dict[str, Any]) -> str:
    ftype = feed.get("type", "rss")
    q = feed.get("query", "")
    if ftype == "google_rss":
        return f"https://news.google.com/rss/search?q={quote(q)}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
    if ftype == "google_rss_kz":
        return f"https://news.google.com/rss/search?q={quote(q)}&hl=ru&gl=KZ&ceid=KZ:ru"
    if ftype == "google_rss_en":
        return f"https://news.google.com/rss/search?q={quote(q)}&hl=en-US&gl=US&ceid=US:en"
    if ftype == "bing_rss":
        return f"https://www.bing.com/news/search?q={quote(q)}&format=rss"
    return feed.get("url", "")


def _classify_tags_and_category(
    title: str, default_cat: str, alert_keywords: list[str]
) -> tuple[str, list[str], list[str]]:
    tags = []
    for label, pattern in TAG_RULES:
        if re.search(pattern, title, re.IGNORECASE):
            tags.append(label)

    cat = default_cat
    if cat == "custom_rss":
        if "中欧班列" in tags:
            cat = "railway"
        elif "海关政策" in tags:
            cat = "customs"
        elif "公路/TIR" in tags or "排队/拥堵" in tags:
            cat = "highway"

    matched_kw = [kw for kw in alert_keywords if kw and kw.lower() in title.lower()]
    return cat, tags[:4], matched_kw


def _fetch_so360_feed(
    feed: dict[str, Any], alert_keywords: list[str]
) -> tuple[str, list[dict[str, Any]], str | None]:
    """China-direct news collector via 360 News search (zero proxy needed)."""
    fetched_at = now_bjt_iso()
    q = feed.get("query", "")
    pages = int(feed.get("pages", 1))
    session = _make_session()
    items_out: list[dict[str, Any]] = []

    try:
        for pn in range(1, pages + 1):
            url = f"https://news.so.com/ns?q={quote(q)}&rank=pdate&pn={pn}"
            resp = session.get(url, timeout=12, verify=False)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            lis = soup.select("li.res-list")
            if not lis:
                break

            for li in lis:
                a_el = li.select_one("a[href]")
                link = (li.get("data-url") or (a_el.get("href") if a_el else "") or "").strip()
                raw_title = (
                    (a_el.get("title") if a_el else "")
                    or (li.select_one("h3.g-title").get_text(" ", strip=True) if li.select_one("h3.g-title") else "")
                )
                title = html.unescape(re.sub(r"\s+", " ", raw_title or "")).strip()
                if not title or not link or not link.startswith("http"):
                    continue

                src_el = li.select_one("cite.sitename")
                source = src_el.get_text(" ", strip=True) if src_el else "国内媒体"
                time_el = li.select_one("span.time")
                pub_raw = time_el.get_text(" ", strip=True) if time_el else ""
                sum_el = li.select_one("p.summary")
                summary = re.sub(r"\s+", " ", sum_el.get_text(" ", strip=True))[:220] if sum_el else ""

                pub_iso = _parse_pubdate(pub_raw)
                cat, tags, matched_kw = _classify_tags_and_category(title, feed["category"], alert_keywords)
                title_norm = _normalize_title(title)
                item_id = hashlib.sha1(f"{title_norm}:{link[:80]}".encode("utf-8")).hexdigest()[:16]

                items_out.append(
                    {
                        "id": item_id,
                        "title": title,
                        "title_norm": title_norm,
                        "url": link,
                        "source": source,
                        "feed_id": feed["id"],
                        "category": cat,
                        "lang": feed.get("lang", "zh"),
                        "published_at": pub_iso,
                        "fetched_at": fetched_at,
                        "summary": summary,
                        "tags": tags,
                        "matched_keywords": matched_kw,
                        "is_important": len(matched_kw) > 0 or feed["category"] == "alert_watch",
                    }
                )

        return feed["id"], items_out, None
    except Exception as exc:
        return feed["id"], items_out, f"{type(exc).__name__}: {exc}"


def _fetch_cctv_feed(
    feed: dict[str, Any], alert_keywords: list[str]
) -> tuple[str, list[dict[str, Any]], str | None]:
    """Rock-solid China-direct collector via CCTV official search JSON API (zero anti-bot)."""
    fetched_at = now_bjt_iso()
    q = feed.get("query", "霍尔果斯口岸")
    session = _make_session()
    items_out: list[dict[str, Any]] = []
    # Require Khorgos / Xinjiang / China-Europe / Central Asia logistics context (exclude unrelated southern ports)
    relevance_pat = re.compile(
        r"霍尔果斯|伊犁|阿拉山口|巴克图|都拉塔|新疆|中欧班列|中亚班列|哈萨克|阿腾科里|努尔饶尔|努尔卓尔|乌鲁木齐海关|中亚|中哈|丝路|跨里海|欧亚班列"
    )
    skip_pat = re.compile(r"^《(?:新闻联播|朝闻天下|中国新闻|今日环球|晚间新闻|东方时空|新闻30分)》")

    try:
        url = f"https://search.cctv.com/ifsearch.php?page=1&qtext={quote(q)}&sort=date&pageSize=25&type=web"
        resp = session.get(url, timeout=12, verify=False)
        resp.raise_for_status()
        data = resp.json()
        for row in data.get("list") or []:
            raw_title = (row.get("all_title") or row.get("title") or "").strip()
            title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
            link = (row.get("urllink") or "").strip()
            if not title or not link.startswith("http"):
                continue
            if skip_pat.match(title):
                continue
            if not relevance_pat.search(title):
                continue
            source = (row.get("channel") or "央视网").strip()
            pub_iso = _parse_pubdate(row.get("uploadtime") or "")
            cat, tags, matched_kw = _classify_tags_and_category(title, feed["category"], alert_keywords)
            title_norm = _normalize_title(title)
            item_id = hashlib.sha1(f"{title_norm}:{link[:80]}".encode("utf-8")).hexdigest()[:16]
            items_out.append(
                {
                    "id": item_id,
                    "title": title,
                    "title_norm": title_norm,
                    "url": link,
                    "source": source,
                    "feed_id": feed["id"],
                    "category": cat,
                    "lang": "zh",
                    "published_at": pub_iso,
                    "fetched_at": fetched_at,
                    "summary": "",
                    "tags": tags,
                    "matched_keywords": matched_kw,
                    "is_important": len(matched_kw) > 0 or feed["category"] == "alert_watch",
                }
            )
        return feed["id"], items_out, None
    except Exception as exc:
        return feed["id"], items_out, f"{type(exc).__name__}: {exc}"


def _fetch_thepaper_feed(
    feed: dict[str, Any], alert_keywords: list[str]
) -> tuple[str, list[dict[str, Any]], str | None]:
    """Rock-solid China-direct collector via ThePaper (澎湃新闻) official JSON API."""
    fetched_at = now_bjt_iso()
    q = feed.get("query", "霍尔果斯口岸")
    session = _make_session()
    items_out: list[dict[str, Any]] = []
    try:
        resp = session.post(
            "https://api.thepaper.cn/search/web/news",
            json={"word": q, "orderType": 3, "pageNum": 1, "pageSize": 20, "searchType": 1},
            timeout=12,
            verify=False,
        )
        resp.raise_for_status()
        data = resp.json()
        for row in ((data.get("data") or {}).get("list") or []):
            raw_title = row.get("name") or ""
            title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
            cid = str(row.get("contId") or "").strip()
            link = (row.get("link") or "").strip()
            if not link.startswith("http") and cid:
                link = f"https://www.thepaper.cn/newsDetail_forward_{cid}"
            if not title or not link:
                continue
            node_name = ((row.get("nodeInfo") or {}).get("name") or "").strip()
            source = f"澎湃·{node_name}" if node_name else "澎湃新闻"
            pub_iso = _parse_pubdate(row.get("pubTime") or "")
            cat, tags, matched_kw = _classify_tags_and_category(title, feed["category"], alert_keywords)
            title_norm = _normalize_title(title)
            item_id = hashlib.sha1(f"{title_norm}:{link[:80]}".encode("utf-8")).hexdigest()[:16]
            items_out.append(
                {
                    "id": item_id,
                    "title": title,
                    "title_norm": title_norm,
                    "url": link,
                    "source": source,
                    "feed_id": feed["id"],
                    "category": cat,
                    "lang": "zh",
                    "published_at": pub_iso,
                    "fetched_at": fetched_at,
                    "summary": "",
                    "tags": tags,
                    "matched_keywords": matched_kw,
                    "is_important": len(matched_kw) > 0 or feed["category"] == "alert_watch",
                }
            )
        return feed["id"], items_out, None
    except Exception as exc:
        return feed["id"], items_out, f"{type(exc).__name__}: {exc}"


def _fetch_single_feed(
    feed: dict[str, Any], alert_keywords: list[str]
) -> tuple[str, list[dict[str, Any]], str | None]:
    ftype = feed.get("type", "rss")
    if ftype == "cctv_json":
        return _fetch_cctv_feed(feed, alert_keywords)
    if ftype == "thepaper_json":
        return _fetch_thepaper_feed(feed, alert_keywords)
    if ftype == "so360_html":
        return _fetch_so360_feed(feed, alert_keywords)

    url = _build_feed_url(feed)
    if not url:
        return feed["id"], [], "Empty URL"
    fetched_at = now_bjt_iso()
    session = _make_session()
    try:
        resp = session.get(
            url,
            timeout=14,
            verify=False,
            headers={"Accept": "application/rss+xml, application/xml, text/xml, */*"},
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        items_out: list[dict[str, Any]] = []

        entries = root.findall(".//item")
        is_atom = False
        if not entries:
            entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")
            is_atom = True

        for el in entries[:25]:
            if not is_atom:
                raw_title = el.findtext("title") or ""
                link = (el.findtext("link") or "").strip()
                pub = el.findtext("pubDate") or ""
                desc = el.findtext("description") or ""
                src_el = el.find("source")
                raw_src = src_el.text if src_el is not None and src_el.text else feed["name"]
            else:
                ns = "{http://www.w3.org/2005/Atom}"
                raw_title = el.findtext(f"{ns}title") or ""
                link_el = el.find(f"{ns}link")
                link = link_el.get("href", "") if link_el is not None else ""
                pub = el.findtext(f"{ns}updated") or el.findtext(f"{ns}published") or ""
                desc = el.findtext(f"{ns}summary") or ""
                raw_src = feed["name"]

            title, source = _clean_title_and_source(raw_title, raw_src)
            if not title or not link:
                continue

            summary = re.sub(r"<[^>]+>", " ", html.unescape(desc))
            summary = re.sub(r"\s+", " ", summary).strip()[:220]
            if summary.lower().startswith(title.lower()[:20]):
                summary = ""

            pub_iso = _parse_pubdate(pub)
            cat, tags, matched_kw = _classify_tags_and_category(title, feed["category"], alert_keywords)
            title_norm = _normalize_title(title)
            item_id = hashlib.sha1(f"{title_norm}:{link[:80]}".encode("utf-8")).hexdigest()[:16]

            items_out.append(
                {
                    "id": item_id,
                    "title": title,
                    "title_norm": title_norm,
                    "url": link,
                    "source": source,
                    "feed_id": feed["id"],
                    "category": cat,
                    "lang": feed.get("lang", "zh"),
                    "published_at": pub_iso,
                    "fetched_at": fetched_at,
                    "summary": summary,
                    "tags": tags,
                    "matched_keywords": matched_kw,
                    "is_important": len(matched_kw) > 0 or feed["category"] == "alert_watch",
                }
            )

        return feed["id"], items_out, None
    except Exception as exc:
        return feed["id"], [], f"{type(exc).__name__}: {exc}"


def extract_milestones(news_items: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Extract numeric logistics milestones (e.g. '9000列', '万吨', '万辆') from recent headlines."""
    milestones = []
    seen = set()
    pattern = re.compile(r"(\d+(?:\.\d+)?\s*(?:万)?(?:列|万吨|吨|万辆|辆|亿元|亿美元|标箱|TEU))")
    for item in news_items[:60]:
        m = pattern.search(item["title"])
        if m:
            val = m.group(1).replace(" ", "")
            if val in seen:
                continue
            seen.add(val)
            milestones.append(
                {
                    "metric": val,
                    "title": item["title"],
                    "source": item["source"],
                    "published_at": item["published_at"][:10],
                    "url": item["url"],
                }
            )
            if len(milestones) >= 6:
                break
    return milestones


def fetch_all_news(
    alert_keywords: list[str],
    custom_rss_urls: list[str] | None = None,
) -> dict[str, Any]:
    """Fetch all edition-specific feeds + custom RSS feeds in parallel."""
    fetched_at = now_bjt_iso()
    feeds = list(config.get_default_news_feeds())
    for idx, url in enumerate(custom_rss_urls or []):
        u = (url or "").strip()
        if u.startswith("http"):
            feeds.append(
                {
                    "id": f"custom_rss_{idx}",
                    "name": f"自定义订阅 #{idx + 1}",
                    "category": "custom_rss",
                    "lang": "zh",
                    "type": "rss",
                    "url": u,
                }
            )

    all_items: list[dict[str, Any]] = []
    feed_statuses: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_fetch_single_feed, f, alert_keywords): f for f in feeds}
        for fut in as_completed(futures):
            f = futures[fut]
            fid, items, err = fut.result()
            all_items.extend(items)
            feed_statuses.append(
                {
                    "id": fid,
                    "name": f["name"],
                    "category": f["category"],
                    "count": len(items),
                    "status": "ok" if err is None else "error",
                    "error": err,
                }
            )

    dedup: dict[str, dict[str, Any]] = {}
    for it in sorted(all_items, key=lambda x: x["published_at"], reverse=True):
        if it["title_norm"] not in dedup:
            dedup[it["title_norm"]] = it
        else:
            prev = dedup[it["title_norm"]]
            prev["tags"] = list(dict.fromkeys(prev["tags"] + it["tags"]))[:4]
            prev["matched_keywords"] = list(dict.fromkeys(prev["matched_keywords"] + it["matched_keywords"]))
            prev["is_important"] = prev["is_important"] or it["is_important"]

    return {
        "fetched_at": fetched_at,
        "items": list(dedup.values()),
        "feed_statuses": feed_statuses,
    }
