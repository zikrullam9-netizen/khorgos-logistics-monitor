from __future__ import annotations

import base64
import html
import io
import ipaddress
import re
import socket
import time
import warnings
from typing import Any
from urllib.parse import quote

import qrcode
import requests
from bs4 import BeautifulSoup

from . import config
from .database import now_bjt_iso

warnings.filterwarnings("ignore")

OFFICIAL_MINI_PROGRAMS = [
    {
        "name": "掌上海关",
        "org": "海关总署官方小程序",
        "use": "报关单状态查询、海关公告、通关参数与检验检疫信息查询",
        "search_kw": "掌上海关",
    },
    {
        "name": "中国国际贸易单一窗口",
        "org": "国家口岸办官方",
        "use": "进出口申报状态、舱单与放行回执移动查询",
        "search_kw": "单一窗口",
    },
    {
        "name": "铁路12306 / 95306货运",
        "org": "中国国家铁路集团",
        "use": "中欧班列与铁路货运运单追踪、集装箱在途查询",
        "search_kw": "95306",
    },
    {
        "name": "霍尔果斯微口岸 / 霍尔果斯发布",
        "org": "霍尔果斯政务与口岸服务",
        "use": "口岸通关时间通知、节假日安排与本地营商政策",
        "search_kw": "霍尔果斯发布",
    },
]

DEFAULT_WATCHED_ACCOUNTS = [
    "霍尔果斯发布",
    "乌鲁木齐海关12360",
    "霍尔果斯零距离",
    "新疆铁路",
    "霍尔果斯口岸",
]


def _make_session() -> requests.Session:
    s = requests.Session()
    if config.is_direct_no_proxy():
        s.trust_env = False
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


def get_lan_ip() -> str:
    """Detect real local Wi-Fi / Ethernet IPv4 (preferring RFC1918 over VPN TUN adapters)."""
    candidates: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                candidates.append(ip)
    except Exception:
        pass

    for prefix in ("192.168.", "10."):
        for ip in candidates:
            if ip.startswith(prefix):
                return ip
    for ip in candidates:
        try:
            obj = ipaddress.ip_address(ip)
            if obj.is_private and not ip.startswith("198.18.") and not ip.startswith("28."):
                return ip
        except ValueError:
            continue

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("28.") and not ip.startswith("198.18."):
            return ip
    except Exception:
        pass

    return candidates[0] if candidates else "127.0.0.1"


def generate_qr_base64(text: str) -> str:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=7,
        border=2,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111827", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


# ================= 1. 微信公众号文章抓取（支持直接粘贴整段微信分享文本） =================
def fetch_wechat_article_by_url(raw_input: str) -> dict[str, Any]:
    """Extract URL from pasted WeChat share text or raw URL and fetch article metadata reliably."""
    raw = (raw_input or "").strip()
    m_url = re.search(r"https?://[^\s<>'\"）)】，,]+", raw)
    if not m_url:
        raise ValueError("未检测到有效的链接（请粘贴包含 https://mp.weixin.qq.com/s/... 的链接或分享文本）")
    clean_url = m_url.group(0).rstrip("。.,;!?")

    session = _make_session()
    user_agents = [
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.50 NetType/WIFI Language/zh_CN",
        config.USER_AGENT,
    ]
    text = ""
    last_err = ""
    for ua in user_agents:
        try:
            resp = session.get(
                clean_url,
                timeout=15,
                verify=False,
                headers={
                    "User-Agent": ua,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                    "Referer": "https://mp.weixin.qq.com/",
                },
            )
            resp.raise_for_status()
            resp.encoding = "utf-8"
            if len(resp.text) > 800:
                text = resp.text
                if "msg_title" in text or "og:title" in text or "activity-name" in text:
                    break
        except Exception as exc:
            last_err = str(exc)

    if not text:
        raise ValueError(f"无法访问该文章链接：{last_err or '网络超时'}")

    soup = BeautifulSoup(text, "html.parser")

    def _meta(prop: str) -> str:
        el = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        return html.unescape((el.get("content") or "").strip()) if el else ""

    title = _meta("og:title") or _meta("twitter:title")
    if not title:
        h1 = soup.select_one("#activity-name, .rich_media_title")
        if h1:
            title = h1.get_text(" ", strip=True)
    if not title:
        m = re.search(r"var\s+msg_title\s*=\s*['\"]([^'\"]+)['\"]", text)
        if m:
            title = html.unescape(m.group(1))
    if not title and soup.title:
        title = soup.title.get_text(" ", strip=True)

    # Filter out WeChat anti-bot verification page title
    if not title or "环境异常" in title or "验证" == title.strip():
        raise ValueError("微信端触发了临时防爬验证，请使用下方「快速手动粘贴归档」直接粘贴标题与内容即可！")

    account = _meta("og:article:author")
    if not account:
        el_acc = soup.select_one("#js_name, .profile_nickname")
        if el_acc:
            account = el_acc.get_text(" ", strip=True)
    if not account:
        m = re.search(r'var\s+nickname\s*=\s*htmlDecode\("([^"]+)"\)', text)
        if m:
            account = html.unescape(m.group(1))

    summary = _meta("og:description") or _meta("description")
    if not summary:
        content_el = soup.select_one("#js_content")
        if content_el:
            summary = re.sub(r"\s+", " ", content_el.get_text(" ", strip=True))[:280]

    pub_time = now_bjt_iso()
    m_ct = re.search(r'var\s+ct\s*=\s*[\'"]?(\d{10})[\'"]?', text)
    if m_ct:
        from datetime import datetime
        from .database import BJT

        pub_time = datetime.fromtimestamp(int(m_ct.group(1)), tz=BJT).strftime("%Y-%m-%d %H:%M:%S")

    return {
        "account_name": account or "微信公众号",
        "title": title,
        "url": clean_url,
        "published_at": pub_time,
        "summary": summary[:300],
        "source_type": "manual_url",
    }


def fetch_watched_accounts_updates(account_names: list[str]) -> list[dict[str, Any]]:
    """Fetch public updates for watched Khorgos accounts using reliable CCTV + ThePaper JSON APIs."""
    session = _make_session()
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Reliable CCTV JSON search for official Khorgos / Xinjiang Railway / Customs announcements
    for acc in [a.strip() for a in account_names if a and a.strip()][:4]:
        kw = acc.replace("12360", "").replace("发布", "").replace("零距离", "").strip() or "霍尔果斯"
        q = f"{kw} 霍尔果斯" if "霍尔果斯" not in kw else f"{kw} 口岸"
        try:
            r = session.get(
                f"https://search.cctv.com/ifsearch.php?page=1&qtext={quote(q)}&sort=date&pageSize=6&type=web",
                timeout=10,
                verify=False,
            )
            if r.status_code == 200:
                for row in (r.json().get("list") or []):
                    title = html.unescape(re.sub(r"<[^>]+>", "", row.get("all_title") or row.get("title") or "")).strip()
                    link = (row.get("urllink") or "").strip()
                    if not title or not link.startswith("http"):
                        continue
                    if title.startswith("《") and len(title) < 22:
                        continue
                    norm = re.sub(r"\W+", "", title)[:28]
                    if norm in seen:
                        continue
                    seen.add(norm)
                    results.append(
                        {
                            "account_name": acc,
                            "title": title,
                            "url": link,
                            "published_at": row.get("uploadtime") or now_bjt_iso(),
                            "summary": f"来源频道：{row.get('channel') or '央视网'}",
                            "source_type": "watched_monitor",
                        }
                    )
        except Exception:
            continue

    # 2. ThePaper JSON API for Khorgos port public reports
    try:
        r2 = session.post(
            "https://api.thepaper.cn/search/web/news",
            json={"word": "霍尔果斯", "orderType": 3, "pageNum": 1, "pageSize": 8, "searchType": 1},
            timeout=10,
            verify=False,
        )
        if r2.status_code == 200:
            for row in ((r2.json().get("data") or {}).get("list") or []):
                title = html.unescape(re.sub(r"<[^>]+>", "", row.get("name") or "")).strip()
                cid = str(row.get("contId") or "").strip()
                link = f"https://www.thepaper.cn/newsDetail_forward_{cid}" if cid else ""
                if not title or not link:
                    continue
                norm = re.sub(r"\W+", "", title)[:28]
                if norm in seen:
                    continue
                seen.add(norm)
                node_name = ((row.get("nodeInfo") or {}).get("name") or "澎湃政务").strip()
                results.append(
                    {
                        "account_name": f"霍尔果斯动态·{node_name}",
                        "title": title,
                        "url": link,
                        "published_at": row.get("pubTime") or now_bjt_iso()[:10],
                        "summary": "国内权威媒体同步监测",
                        "source_type": "watched_monitor",
                    }
                )
    except Exception:
        pass

    return results[:18]


# ================= 2. 智能总结生成器 & 手机端精美排版 HTML（原版内容完整适配手机 + 文末总结） =================
def build_executive_summary(ov: dict[str, Any]) -> list[dict[str, str]]:
    """Generate 4 concise, plain-Chinese, actionable operational takeaways for the end of mobile push & dashboard."""
    points: list[dict[str, str]] = []
    q = ov.get("queue") or {}
    p = q.get("primary") or {}
    ports = q.get("ports") or []
    rail = ov.get("railway") or {}
    rk = rail.get("kpis") or {}
    rt = rail.get("transfer") or {}
    comm = ov.get("commodities") or {}
    w = ov.get("weather") or {}
    fx = ov.get("fx") or {}

    # 1. 公路排号与分流建议
    if p:
        alt = next(
            (x for x in ports if not x.get("is_primary") and ((x.get("today_100mrp") or 0) + (x.get("today_1mrp") or 0) > 0)),
            None,
        )
        if (p.get("today_1mrp") or 0) == 0 and (p.get("today_100mrp") or 0) == 0:
            alt_txt = (
                f"；急货强烈建议分流至「{alt['cn_name']}」（今日余号 {(alt.get('today_1mrp') or 0) + (alt.get('today_100mrp') or 0)} 个，7天余号 {(alt.get('next7_1mrp_total') or 0) + (alt.get('next7_100mrp_total') or 0)} 个）。"
                if alt
                else "，请提前做好滞留缓冲。"
            )
            points.append(
                {
                    "tag": "公路通道研判",
                    "level": "red",
                    "text": f"努尔饶尔-霍尔果斯当前「{p.get('status_label')}」（拥堵度 {p.get('congestion_index')}/100），未来7日普通/加急排号均已约满，最早可约 {p.get('first_100mrp_date')}{alt_txt}",
                }
            )
        else:
            points.append(
                {
                    "tag": "公路通道研判",
                    "level": "green",
                    "text": f"努尔饶尔-霍尔果斯当前有空位可约（今日普通号 {p.get('today_1mrp')} 个，加急号 {p.get('today_100mrp')} 个，拥堵度 {p.get('congestion_index')}/100），可按计划发运。",
                }
            )

    # 2. 中欧班列与铁路换装研判
    if rk:
        points.append(
            {
                "tag": "铁路班列研判",
                "level": "blue",
                "text": f"霍尔果斯铁路口岸年内累计通行中欧（中亚）班列已达 {rk.get('ytd_label', '9,000+ 列')}（日均约 {rk.get('avg_daily_trains', '--')} 列，{rk.get('routes_count', 91)} 条干线，含 {rk.get('timetable_routes', 4)} 条全程时刻表）；阿腾科里换装站当前状态「{rt.get('label', '正常高效')}」，大宗及商品车可优先考虑“公转铁”。",
            }
        )

    # 3. 进出口商品价格与跨境汇率研判
    fx_rates = {r["code"]: r for r in (fx.get("rates") or [])}
    kzt = fx_rates.get("KZT")
    usd = fx_rates.get("USD")
    tg = comm.get("top_gainer")
    tl = comm.get("top_loser")
    fx_part = (
        f"今日100元人民币约兑 {round(kzt['rate_per_cny'] * 100):,} 坚戈，1美元={usd['cny_per_unit']:.4f}元"
        if kzt and usd
        else "跨境结算汇率整体平稳"
    )
    comm_part = (
        f"；监测 {comm.get('count', 0)} 种进出口商品中 {comm.get('up_count', 0)} 涨 {comm.get('down_count', 0)} 跌（领涨：{tg['name_zh']} +{tg['change_pct']}%；领跌：{tl['name_zh']} {tl['change_pct']}%），报价请留意大宗成本波动。"
        if tg and tl
        else "。"
    )
    points.append({"tag": "行情与汇率研判", "level": "amber", "text": fx_part + comm_part})

    # 4. 气象安全与综合提醒
    nodes = w.get("nodes") or []
    kh = nodes[0] if nodes else {}
    warns = w.get("warnings") or []
    points.append(
        {
            "tag": "气象与安全提示",
            "level": "green" if w.get("overall_risk") == "low" else "amber",
            "text": f"霍尔果斯实时 {kh.get('temp_c', '--')}°C {kh.get('weather_desc', '')}（阵风 {kh.get('gust_kmh', '--')} km/h，能见度 {kh.get('visibility_km', '--')} km），全走廊气象风险「{w.get('overall_risk_label', '适宜通行')}」"
            + (f"，需关注：{warns[0]}" if warns else "，冬季运输请注意柴油防凝与冷链保温。"),
        }
    )

    return points


def build_mobile_wechat_html(ov: dict[str, Any]) -> str:
    """Render FULL desktop dashboard content cleanly adapted for mobile WeChat screens, ending with Executive Summary."""
    esc = html.escape
    ts = ov.get("runtime", {}).get("last_refresh_at") or ov.get("server_time") or now_bjt_iso()
    score = ov.get("corridor_health_score") or 0
    score_bg = "#0f8a5f" if score >= 70 else ("#d97706" if score >= 45 else "#d92d20")
    score_txt = "通行顺畅" if score >= 70 else ("局部承压" if score >= 45 else "偏堵 · 建议分流")

    q = ov.get("queue") or {}
    p = q.get("primary") or {}
    ports = q.get("ports") or []
    w = ov.get("weather") or {}
    nodes = w.get("nodes") or []
    kh = nodes[0] if nodes else {}
    fx = ov.get("fx") or {}
    fx_rates = fx.get("rates") or []
    fx_by = {r["code"]: r for r in fx_rates}
    rail = ov.get("railway") or {}
    rk = rail.get("kpis") or {}
    rt = rail.get("transfer") or {}
    comm = ov.get("commodities") or {}
    comm_items = comm.get("items") or []
    alerts = ov.get("alerts") or []
    news = ov.get("news") or []
    summary_pts = build_executive_summary(ov)

    # Helper for 14-day mini heatmap bar inside WeChat HTML (uses inline span blocks, renders crisply in WeChat!)
    lv_colors = {0: "#cbd5e1", 1: "#e5484d", 2: "#f59e0b", 3: "#3b82f6", 4: "#10b981", 5: "#059669"}

    ports_html = []
    for pt in ports:
        days14 = (pt.get("days") or [])[:14]
        squares = "".join(
            f'<span style="display:inline-block;width:6.2%;height:9px;margin-right:0.8%;border-radius:2px;background:{lv_colors.get(d.get("level",1), "#e5484d")};"></span>'
            for d in days14
        )
        c_idx = pt.get("congestion_index", 0)
        pill_bg = "#fef2f2" if c_idx >= 80 else ("#fffbeb" if c_idx >= 55 else "#ecfdf5")
        pill_fg = "#d92d20" if c_idx >= 80 else ("#b45309" if c_idx >= 55 else "#0f8a5f")
        star = "★ " if pt.get("is_primary") else ""
        n7 = (pt.get("next7_1mrp_total") or 0) + (pt.get("next7_100mrp_total") or 0)
        ports_html.append(
            f"""
            <div style="padding:10px 12px;margin-bottom:8px;border-radius:9px;background:#f8fafc;border:1px solid {'#93c5fd' if pt.get('is_primary') else '#e5e9f0'};">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
                <span style="font-size:13.5px;font-weight:700;color:#111827;">{star}{esc(str(pt.get('cn_name','')))}</span>
                <span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:5px;background:{pill_bg};color:{pill_fg};">{esc(str(pt.get('status_label','')))} {c_idx}</span>
              </div>
              <div style="font-size:11.5px;color:#64748b;margin-bottom:6px;">
                今日余号：<b style="color:#111827;">{pt.get('today_1mrp',0)}/{pt.get('today_100mrp',0)}</b> · 7日余号：<b style="color:#111827;">{n7}</b> · 最早可约：<b style="color:#165dff;">{esc(str(pt.get('first_100mrp_date','--')))}</b>
              </div>
              <div style="line-height:0;">{squares}</div>
            </div>
            """
        )

    # Rail routes compact cards
    routes_html = []
    for r in (rail.get("routes") or [])[:6]:
        routes_html.append(
            f"""
            <div style="padding:9px 11px;margin-bottom:7px;border-radius:8px;background:#f8fafc;border:1px solid #e5e9f0;">
              <div style="font-size:13px;font-weight:700;color:#111827;">{esc(str(r.get('name_zh','')))}</div>
              <div style="font-size:11.5px;color:#64748b;margin-top:3px;">
                参考时效：<b style="color:#165dff;">{esc(str(r.get('transit_days','')))}</b> · {esc(str(r.get('corridor','')))}
              </div>
            </div>
            """
        )

    # Top 12 import & export commodities
    comm_rows = []
    for c in comm_items[:12]:
        chg = float(c.get("change_pct") or 0)
        chg_bg = "#fef2f2" if chg > 0 else ("#ecfdf5" if chg < 0 else "#f1f5f9")
        chg_fg = "#d92d20" if chg > 0 else ("#0f8a5f" if chg < 0 else "#64748b")
        dir_lbl = "进口" if c.get("direction") == "import" else "出口"
        dir_bg = "#edf3ff" if c.get("direction") == "import" else "#ecfdf5"
        dir_fg = "#165dff" if c.get("direction") == "import" else "#0f8a5f"
        comm_rows.append(
            f"""
            <tr style="border-bottom:1px solid #eef2f6;">
              <td style="padding:8px 4px;">
                <span style="display:inline-block;padding:1px 5px;border-radius:4px;font-size:10px;font-weight:700;background:{dir_bg};color:{dir_fg};margin-right:4px;">{dir_lbl}</span>
                <span style="font-size:12.5px;font-weight:700;color:#111827;">{esc(str(c.get('name_zh','')))}</span>
                <div style="font-size:10.5px;color:#8c96a5;">{esc(str(c.get('exchange','')))} · ≈${c.get('price_usd','--')}</div>
              </td>
              <td style="padding:8px 4px;text-align:right;white-space:nowrap;">
                <div style="font-size:13px;font-weight:700;color:#111827;">{c.get('price')} <span style="font-size:10.5px;color:#64748b;font-weight:400;">{esc(str(c.get('unit_zh','')))}</span></div>
              </td>
              <td style="padding:8px 4px;text-align:right;white-space:nowrap;">
                <span style="display:inline-block;padding:2px 6px;border-radius:4px;font-size:11px;font-weight:700;background:{chg_bg};color:{chg_fg};">{chg:+.2f}%</span>
              </td>
            </tr>
            """
        )

    # 4-node weather
    weather_rows = []
    for n in nodes:
        weather_rows.append(
            f"""
            <div style="padding:8px 10px;border-radius:8px;background:#f8fafc;border:1px solid #e5e9f0;">
              <div style="font-size:12px;font-weight:700;color:#111827;">{esc(str(n.get('name','')))}</div>
              <div style="font-size:16px;font-weight:800;color:#165dff;margin:2px 0;">{n.get('temp_c','--')}°C <span style="font-size:11.5px;font-weight:600;color:#475569;">{esc(str(n.get('weather_desc','')))}</span></div>
              <div style="font-size:10.5px;color:#64748b;">阵风 {n.get('gust_kmh','--')}km/h · {esc(str(n.get('risk_label','')))}</div>
            </div>
            """
        )

    # FX rows
    fx_html_rows = []
    for r in fx_rates[:4]:
        boc = f"买入 {r['boc_buy']} / 卖出 {r['boc_sell']}" if r.get("boc_buy") and r.get("boc_sell") else r.get("provider", "")
        fx_html_rows.append(
            f"""
            <tr style="border-bottom:1px solid #eef2f6;">
              <td style="padding:7px 4px;font-weight:700;color:#111827;">{esc(str(r['code']))} <span style="font-weight:400;font-size:11px;color:#64748b;">{esc(str(r['name']))}</span></td>
              <td style="padding:7px 4px;text-align:right;font-weight:700;">1元 = {r['rate_per_cny']}</td>
              <td style="padding:7px 4px;text-align:right;font-size:11px;color:#475569;">{r['unit']}{r['code']}={r['cny_per_unit']}元<div style="font-size:10px;color:#8c96a5;">{esc(str(boc))}</div></td>
            </tr>
            """
        )

    # News
    news_html = []
    for it in news[:6]:
        news_html.append(
            f"""
            <div style="padding:8px 0;border-bottom:1px solid #eef2f6;">
              <a href="{esc(str(it.get('url','#')))}" style="font-size:13px;font-weight:700;color:#111827;text-decoration:none;line-height:1.45;display:block;">{esc(str(it.get('title','')))}</a>
              <div style="font-size:11px;color:#8c96a5;margin-top:3px;">{esc(str(it.get('source','')))} · {esc(str((it.get('published_at') or '')[:16]))}</div>
            </div>
            """
        )

    # End-of-article Executive Summary cards
    sum_colors = {
        "red": ("#fef2f2", "#d92d20", "#fecaca"),
        "green": ("#ecfdf5", "#0f8a5f", "#bbf7d0"),
        "blue": ("#edf3ff", "#165dff", "#c5d9ff"),
        "amber": ("#fffbeb", "#b45309", "#fde68a"),
    }
    summary_html = []
    for idx, pt in enumerate(summary_pts, 1):
        bg, fg, bd = sum_colors.get(pt["level"], ("#f8fafc", "#111827", "#e5e9f0"))
        summary_html.append(
            f"""
            <div style="padding:10px 12px;margin-bottom:8px;border-radius:9px;background:{bg};border:1px solid {bd};">
              <div style="font-size:12px;font-weight:800;color:{fg};margin-bottom:3px;">{idx}. {esc(pt['tag'])}</div>
              <div style="font-size:12.5px;color:#1f2937;line-height:1.6;">{esc(pt['text'])}</div>
            </div>
            """
        )

    kzt_val = fx_by.get("KZT", {}).get("rate_per_cny")
    usd_val = fx_by.get("USD", {}).get("cny_per_unit")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width,initial-scale=1.0" /></head>
<body style="margin:0;padding:12px;background:#f2f5f9;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;color:#111827;line-height:1.55;">
  <div style="max-width:600px;margin:0 auto;">

    <!-- Hero Header Card -->
    <div style="background:linear-gradient(135deg,#0f2b5b,#165dff);border-radius:14px;padding:18px 16px;color:#ffffff;margin-bottom:12px;">
      <div style="font-size:11px;opacity:0.85;letter-spacing:0.5px;">霍尔果斯口岸国际物流实时监测中心 · 手机专版</div>
      <div style="font-size:19px;font-weight:800;margin-top:4px;">霍尔果斯口岸物流全维度监测日报</div>
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-top:12px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.2);">
        <span style="font-size:11.5px;opacity:0.9;white-space:nowrap;">更新：{esc(str(ts))}</span>
        <span style="background:{score_bg};color:#fff;padding:3px 10px;border-radius:99px;font-size:11px;font-weight:700;white-space:nowrap;flex-shrink:0;">畅通评分 {score}/100 · {score_txt}</span>
      </div>
    </div>

    <!-- 4 Core KPI Tiles -->
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:9px;margin-bottom:12px;">
      <div style="background:#fff;border-radius:11px;padding:12px;border:1px solid #e5e9f0;">
        <div style="font-size:11px;color:#64748b;">霍尔果斯公路排号</div>
        <div style="font-size:21px;font-weight:800;color:#d92d20;margin-top:2px;">{p.get('congestion_index','--')}<span style="font-size:11px;color:#64748b;font-weight:500;">/100 拥堵</span></div>
        <div style="font-size:11px;color:#475569;margin-top:3px;">最早可约：{esc(str(p.get('first_100mrp_date','--')))}</div>
      </div>
      <div style="background:#fff;border-radius:11px;padding:12px;border:1px solid #e5e9f0;">
        <div style="font-size:11px;color:#64748b;">中欧（中亚）班列</div>
        <div style="font-size:21px;font-weight:800;color:#165dff;margin-top:2px;">{esc(str(rk.get('ytd_label','9,000+ 列')))}</div>
        <div style="font-size:11px;color:#475569;margin-top:3px;">{rk.get('routes_count',91)} 条线路 · 日均 {rk.get('avg_daily_trains','--')} 列</div>
      </div>
      <div style="background:#fff;border-radius:11px;padding:12px;border:1px solid #e5e9f0;">
        <div style="font-size:11px;color:#64748b;">霍尔果斯实时气象</div>
        <div style="font-size:21px;font-weight:800;color:#111827;margin-top:2px;">{kh.get('temp_c','--')}°C</div>
        <div style="font-size:11px;color:#475569;margin-top:3px;">{esc(str(kh.get('weather_desc','--')))} · {esc(str(w.get('overall_risk_label','适宜通行')))}</div>
      </div>
      <div style="background:#fff;border-radius:11px;padding:12px;border:1px solid #e5e9f0;">
        <div style="font-size:11px;color:#64748b;">中行跨境参考汇率</div>
        <div style="font-size:21px;font-weight:800;color:#0f8a5f;margin-top:2px;">{f'{kzt_val:.2f}' if kzt_val else '--'}<span style="font-size:11px;color:#64748b;font-weight:500;"> 坚戈/元</span></div>
        <div style="font-size:11px;color:#475569;margin-top:3px;">1美元 = {f'{usd_val:.4f}' if usd_val else '--'} 元</div>
      </div>
    </div>

    <!-- Module 1: 5 CN-KZ Ports 14-day Heatmap -->
    <div style="background:#fff;border-radius:12px;padding:14px;border:1px solid #e5e9f0;margin-bottom:12px;">
      <div style="font-size:14.5px;font-weight:800;color:#111827;margin-bottom:3px;">一、中哈 5 大公路口岸 CarGoRuqsat 排号实况</div>
      <div style="font-size:11px;color:#64748b;margin-bottom:10px;">红=约满 · 橙=紧张 · 蓝=适中 · 绿=宽松（色块为未来14天余号走势）</div>
      {''.join(ports_html) or '<div style="color:#8c96a5;font-size:12px;">暂无排号数据</div>'}
    </div>

    <!-- Module 2: China-Europe Freight Train -->
    <div style="background:#fff;border-radius:12px;padding:14px;border:1px solid #e5e9f0;margin-bottom:12px;">
      <div style="font-size:14.5px;font-weight:800;color:#111827;margin-bottom:3px;">二、中欧（中亚）班列实施与核心干线</div>
      <div style="font-size:11.5px;color:#0f8a5f;font-weight:700;margin-bottom:9px;">阿腾科里换装作业：{esc(str(rt.get('label','正常高效')))} · 单列 {rk.get('max_cars_per_train',55)} 辆 / {rk.get('max_tons_per_train',3000)} 吨</div>
      {''.join(routes_html)}
    </div>

    <!-- Module 3: Import & Export Commodity Prices -->
    <div style="background:#fff;border-radius:12px;padding:14px;border:1px solid #e5e9f0;margin-bottom:12px;">
      <div style="font-size:14.5px;font-weight:800;color:#111827;margin-bottom:3px;">三、进出口核心商品实时价格（共监测 {comm.get('count',0)} 种）</div>
      <div style="font-size:11px;color:#64748b;margin-bottom:8px;">红涨绿跌 · 已自动折算美元参考价</div>
      <table style="width:100%;border-collapse:collapse;">
        <tbody>{''.join(comm_rows)}</tbody>
      </table>
    </div>

    <!-- Module 4: 4-Node Weather & BOC FX -->
    <div style="background:#fff;border-radius:12px;padding:14px;border:1px solid #e5e9f0;margin-bottom:12px;">
      <div style="font-size:14.5px;font-weight:800;color:#111827;margin-bottom:9px;">四、走廊 4 节点气象 &amp; 中国银行外汇牌价</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">{''.join(weather_rows)}</div>
      <table style="width:100%;border-collapse:collapse;"><tbody>{''.join(fx_html_rows)}</tbody></table>
    </div>

    <!-- Module 5: Latest Port News -->
    <div style="background:#fff;border-radius:12px;padding:14px;border:1px solid #e5e9f0;margin-bottom:12px;">
      <div style="font-size:14.5px;font-weight:800;color:#111827;margin-bottom:6px;">五、霍尔果斯口岸最新政策与情报</div>
      {''.join(news_html) or '<div style="color:#8c96a5;font-size:12px;">暂无最新资讯</div>'}
    </div>

    <!-- Module 6: Executive Summary at the Very End (User-Requested!) -->
    <div style="background:#ffffff;border-radius:12px;padding:15px 14px;border:2px solid #165dff;margin-bottom:14px;">
      <div style="font-size:15px;font-weight:800;color:#165dff;margin-bottom:4px;">六、本期霍尔果斯口岸物流综合总结与操作建议</div>
      <div style="font-size:11px;color:#64748b;margin-bottom:10px;">基于实时排号、班列、商品价格与气象数据自动研判</div>
      {''.join(summary_html)}
    </div>

    <div style="text-align:center;font-size:11px;color:#8c96a5;padding-bottom:10px;">
      由「霍尔果斯口岸国际物流实时监测中心」自动生成并适配移动端阅读
    </div>
  </div>
</body>
</html>"""


def build_mobile_wechat_markdown(ov: dict[str, Any]) -> str:
    """Clean, phone-readable Markdown version with executive summary at the end (for ServerChan / WeCom)."""
    ts = ov.get("runtime", {}).get("last_refresh_at") or now_bjt_iso()
    q = ov.get("queue") or {}
    p = q.get("primary") or {}
    rk = (ov.get("railway") or {}).get("kpis") or {}
    rt = (ov.get("railway") or {}).get("transfer") or {}
    comm = ov.get("commodities") or {}
    fx_by = {r["code"]: r for r in ((ov.get("fx") or {}).get("rates") or [])}
    summary_pts = build_executive_summary(ov)

    lines = [
        f"## 霍尔果斯口岸国际物流实时监测日报",
        f"> 更新时间：{ts} ｜ 综合畅通评分：**{ov.get('corridor_health_score', '--')}/100**",
        "",
        "### 一、中哈公路口岸排号（CarGoRuqsat）",
    ]
    for pt in (q.get("ports") or []):
        n7 = (pt.get("next7_1mrp_total") or 0) + (pt.get("next7_100mrp_total") or 0)
        lines.append(
            f"- **{pt.get('cn_name')}**：{pt.get('status_label')}（拥堵度 {pt.get('congestion_index')}）｜今日余号 {pt.get('today_1mrp')}/{pt.get('today_100mrp')} ｜ 7日余号 {n7} ｜ 最早 {pt.get('first_100mrp_date')}"
        )

    lines.extend([
        "",
        "### 二、中欧（中亚）班列实施实况",
        f"- 年内累计通行：**{rk.get('ytd_label', '9,000+ 列')}**（日均约 {rk.get('avg_daily_trains', '--')} 列，{rk.get('routes_count', 91)} 条线路 / {rk.get('timetable_routes', 4)} 条全程时刻表）",
        f"- 阿腾科里换装站：**{rt.get('label', '正常高效')}**",
        "",
        "### 三、进出口重点商品实时行情",
    ])
    for c in (comm.get("items") or [])[:8]:
        d_lbl = "进口" if c.get("direction") == "import" else "出口"
        lines.append(f"- [{d_lbl}] **{c['name_zh']}**：{c['price']} {c['unit_zh']}（`{c['change_pct']:+.2f}%`）")

    if fx_by.get("KZT") and fx_by.get("USD"):
        lines.extend([
            "",
            "### 四、跨境结算参考汇率",
            f"- 1 CNY = **{fx_by['KZT']['rate_per_cny']} KZT** ｜ 1 USD = **{fx_by['USD']['cny_per_unit']} CNY**",
        ])

    lines.extend(["", "### 五、本期综合总结与操作建议"])
    for idx, pt in enumerate(summary_pts, 1):
        lines.append(f"{idx}. **{pt['tag']}**：{pt['text']}")

    return "\n".join(lines)


# ================= 3. 微信公众号 / 微信消息实时推送 =================
_MP_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def _get_wechat_mp_access_token(appid: str, appsecret: str, session: requests.Session) -> str:
    cache_key = f"{appid}:{appsecret[:6]}"
    cached = _MP_TOKEN_CACHE.get(cache_key)
    if cached and cached[1] > time.time() + 120:
        return cached[0]

    url = (
        "https://api.weixin.qq.com/cgi-bin/token"
        f"?grant_type=client_credential&appid={quote(appid)}&secret={quote(appsecret)}"
    )
    resp = session.get(url, timeout=12, verify=False)
    resp.raise_for_status()
    data = resp.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"获取微信 access_token 失败：{data.get('errmsg') or data}")
    expires = int(data.get("expires_in", 7200))
    _MP_TOKEN_CACHE[cache_key] = (token, time.time() + expires)
    return token


def send_wechat_push(
    settings: dict[str, Any],
    title: str,
    content: str,
    link: str = "",
    html_content: str = "",
) -> dict[str, Any]:
    """Dispatch mobile-adapted HTML / Markdown messages to configured WeChat channels."""
    session = _make_session()
    results: list[dict[str, Any]] = []

    # 1. 微信公众号官方模板消息 API
    mp_appid = (settings.get("wechat_mp_appid") or "").strip()
    mp_secret = (settings.get("wechat_mp_appsecret") or "").strip()
    mp_tpl = (settings.get("wechat_mp_template_id") or "").strip()
    mp_openid = (settings.get("wechat_mp_openid") or "").strip()
    if mp_appid and mp_secret and mp_tpl and mp_openid:
        try:
            token = _get_wechat_mp_access_token(mp_appid, mp_secret, session)
            send_url = f"https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={token}"
            payload = {
                "touser": mp_openid,
                "template_id": mp_tpl,
                "url": link or "",
                "data": {
                    "first": {"value": title[:80]},
                    "keyword1": {"value": "霍尔果斯口岸国际物流监测"},
                    "keyword2": {"value": now_bjt_iso()},
                    "keyword3": {"value": re.sub(r"[#*_`>]", "", content)[:180]},
                    "remark": {"value": "点击查看完整手机适配版霍尔果斯口岸日报"},
                },
            }
            r = session.post(send_url, json=payload, timeout=12, verify=False).json()
            ok = r.get("errcode") == 0
            results.append({"channel": "微信公众号官方模板消息", "ok": ok, "detail": "发送成功" if ok else str(r)})
        except Exception as exc:
            results.append({"channel": "微信公众号官方模板消息", "ok": False, "detail": str(exc)})

    # 2. PushPlus 微信公众号推送（优先发精美手机适配 HTML 卡片！）
    pp_token = (settings.get("wechat_pushplus_token") or "").strip()
    if pp_token:
        try:
            use_html = bool(html_content)
            body_text = html_content if use_html else (content + (f"\n\n[点击查看详情]({link})" if link else ""))
            r = session.post(
                "https://www.pushplus.plus/send",
                json={
                    "token": pp_token,
                    "title": title[:80],
                    "content": body_text,
                    "template": "html" if use_html else "markdown",
                },
                timeout=15,
                verify=False,
            ).json()
            ok = r.get("code") == 200
            results.append({"channel": "PushPlus 微信公众号(手机卡片版)", "ok": ok, "detail": r.get("msg") or str(r)})
        except Exception as exc:
            results.append({"channel": "PushPlus 微信公众号(手机卡片版)", "ok": False, "detail": str(exc)})

    # 3. WxPusher 微信服务号推送（优先 contentType=2 HTML 精美排版！）
    wxp_token = (settings.get("wechat_wxpusher_token") or "").strip()
    wxp_uid = (settings.get("wechat_wxpusher_uid") or "").strip()
    if wxp_token and wxp_uid:
        try:
            use_html = bool(html_content)
            r = session.post(
                "https://wxpusher.zjiecode.com/api/send/message",
                json={
                    "appToken": wxp_token,
                    "content": html_content if use_html else f"### {title}\n\n{content}",
                    "summary": title[:80],
                    "contentType": 2 if use_html else 3,
                    "uids": [u.strip() for u in wxp_uid.split(",") if u.strip()],
                    "url": link or "",
                },
                timeout=15,
                verify=False,
            ).json()
            ok = bool(r.get("success"))
            results.append({"channel": "WxPusher 微信服务号(手机卡片版)", "ok": ok, "detail": r.get("msg") or str(r)})
        except Exception as exc:
            results.append({"channel": "WxPusher 微信服务号(手机卡片版)", "ok": False, "detail": str(exc)})

    # 4. Server酱 Turbo 微信推送
    sc_key = (settings.get("wechat_serverchan_key") or "").strip()
    if sc_key:
        try:
            r = session.post(
                f"https://sctapi.ftqq.com/{quote(sc_key)}.send",
                data={"title": title[:80], "desp": content + (f"\n\n[原文链接]({link})" if link else "")},
                timeout=12,
                verify=False,
            ).json()
            ok = r.get("code") == 0
            results.append({"channel": "Server酱 微信推送", "ok": ok, "detail": r.get("message") or str(r)})
        except Exception as exc:
            results.append({"channel": "Server酱 微信推送", "ok": False, "detail": str(exc)})

    # 5. 企业微信群机器人 Webhook
    wecom = (settings.get("wechat_wecom_webhook") or "").strip()
    if wecom:
        try:
            r = session.post(
                wecom,
                json={
                    "msgtype": "markdown",
                    "markdown": {
                        "content": f"**{title}**\n{content[:3800]}" + (f"\n[查看详情]({link})" if link else "")
                    },
                },
                timeout=12,
                verify=False,
            ).json()
            ok = r.get("errcode") == 0
            results.append({"channel": "企业微信群机器人", "ok": ok, "detail": "发送成功" if ok else str(r)})
        except Exception as exc:
            results.append({"channel": "企业微信群机器人", "ok": False, "detail": str(exc)})

    if not results:
        return {
            "ok": False,
            "configured": False,
            "message": "尚未填写任何微信公众号或微信推送凭证（请至少配置 PushPlus / WxPusher / Server酱 / 官方服务号 / 企业微信群机器人 之一）",
            "results": [],
        }

    any_ok = any(x["ok"] for x in results)
    return {
        "ok": any_ok,
        "configured": True,
        "message": "手机适配版内容与总结已推送到微信" if any_ok else "推送失败，请检查凭证配置",
        "results": results,
    }
