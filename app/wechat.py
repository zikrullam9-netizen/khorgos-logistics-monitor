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

# 霍尔果斯口岸常用官方微信小程序清单（微信搜一搜直达）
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

# 推荐监测的霍尔果斯口岸微信公众号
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

    # Prefer 192.168.x.x -> 10.x.x.x -> 172.16-31.x.x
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

    # Fallback socket probe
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
    """Generate crisp PNG QR code as base64 data URI (100% offline)."""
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


# ================= 1. 微信公众号文章抓取 =================
def fetch_wechat_article_by_url(url: str) -> dict[str, Any]:
    """Fetch public WeChat Official Account article metadata & summary from mp.weixin.qq.com URL."""
    clean_url = (url or "").strip()
    if not clean_url.startswith("http"):
        raise ValueError("请输入以 http:// 或 https:// 开头的微信公众号文章链接")

    session = _make_session()
    resp = session.get(
        clean_url,
        timeout=15,
        verify=False,
        headers={
            "User-Agent": config.USER_AGENT,
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    resp.raise_for_status()
    resp.encoding = "utf-8"
    text = resp.text
    soup = BeautifulSoup(text, "html.parser")

    def _meta(prop: str) -> str:
        el = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        return html.unescape((el.get("content") or "").strip()) if el else ""

    title = _meta("og:title") or _meta("twitter:title")
    if not title:
        m = re.search(r'var\s+msg_title\s*=\s*[\'"]([^\'"]+)[\'"]', text)
        if m:
            title = html.unescape(m.group(1))
    if not title and soup.title:
        title = soup.title.get_text(" ", strip=True)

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
            summary = re.sub(r"\s+", " ", content_el.get_text(" ", strip=True))[:260]

    pub_time = now_bjt_iso()
    m_ct = re.search(r'var\s+ct\s*=\s*[\'"]?(\d{10})[\'"]?', text)
    if m_ct:
        from datetime import datetime
        from .database import BJT

        pub_time = datetime.fromtimestamp(int(m_ct.group(1)), tz=BJT).strftime("%Y-%m-%d %H:%M:%S")

    if not title:
        raise ValueError("未能从该链接解析到文章标题（可能需在微信内打开或链接已失效）")

    return {
        "account_name": account or "微信公众号",
        "title": title,
        "url": clean_url,
        "published_at": pub_time,
        "summary": summary[:280],
        "source_type": "manual_url",
    }


def fetch_watched_accounts_updates(account_names: list[str]) -> list[dict[str, Any]]:
    """Search public updates from watched Khorgos WeChat Official Accounts via China-direct search."""
    session = _make_session()
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for acc in [a.strip() for a in account_names if a and a.strip()][:6]:
        try:
            q = f"{acc} 霍尔果斯"
            resp = session.get(
                f"https://news.so.com/ns?q={quote(q)}&rank=pdate",
                timeout=10,
                verify=False,
            )
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for li in soup.select("li.res-list")[:4]:
                a_el = li.select_one("a[href]")
                url = (li.get("data-url") or (a_el.get("href") if a_el else "") or "").strip()
                title = html.unescape(
                    (a_el.get("title") if a_el else "")
                    or (li.select_one("h3.g-title").get_text(" ", strip=True) if li.select_one("h3.g-title") else "")
                ).strip()
                if not title or not url.startswith("http"):
                    continue
                norm = re.sub(r"\W+", "", title)[:30]
                if norm in seen:
                    continue
                seen.add(norm)
                tm = li.select_one("span.time")
                sm = li.select_one("p.summary")
                results.append(
                    {
                        "account_name": acc,
                        "title": title,
                        "url": url,
                        "published_at": tm.get_text(" ", strip=True) if tm else now_bjt_iso()[:16],
                        "summary": re.sub(r"\s+", " ", sm.get_text(" ", strip=True))[:220] if sm else "",
                        "source_type": "watched_monitor",
                    }
                )
        except Exception:
            continue

    return results


# ================= 2. 微信公众号 / 微信消息实时推送 =================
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


def send_wechat_push(settings: dict[str, Any], title: str, content: str, link: str = "") -> dict[str, Any]:
    """Dispatch real-time alerts / daily briefs to configured WeChat Official Account / Push gateways."""
    session = _make_session()
    results: list[dict[str, Any]] = []

    # 1. 微信公众号官方模板消息 API（服务号 / 微信公众平台测试号）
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
                    "keyword3": {"value": content[:180]},
                    "remark": {"value": "由霍尔果斯物流监控·国内特供版自动推送"},
                },
            }
            r = session.post(send_url, json=payload, timeout=12, verify=False).json()
            ok = r.get("errcode") == 0
            results.append({"channel": "微信公众号官方模板消息", "ok": ok, "detail": "发送成功" if ok else str(r)})
        except Exception as exc:
            results.append({"channel": "微信公众号官方模板消息", "ok": False, "detail": str(exc)})

    # 2. PushPlus 微信公众号推送（零企业资质，关注公众号即获 Token）
    pp_token = (settings.get("wechat_pushplus_token") or "").strip()
    if pp_token:
        try:
            r = session.post(
                "https://www.pushplus.plus/send",
                json={
                    "token": pp_token,
                    "title": title[:80],
                    "content": content + (f"\n\n[点击查看详情]({link})" if link else ""),
                    "template": "markdown",
                },
                timeout=12,
                verify=False,
            ).json()
            ok = r.get("code") == 200
            results.append({"channel": "PushPlus 微信公众号推送", "ok": ok, "detail": r.get("msg") or str(r)})
        except Exception as exc:
            results.append({"channel": "PushPlus 微信公众号推送", "ok": False, "detail": str(exc)})

    # 3. WxPusher 微信服务号推送
    wxp_token = (settings.get("wechat_wxpusher_token") or "").strip()
    wxp_uid = (settings.get("wechat_wxpusher_uid") or "").strip()
    if wxp_token and wxp_uid:
        try:
            r = session.post(
                "https://wxpusher.zjiecode.com/api/send/message",
                json={
                    "appToken": wxp_token,
                    "content": f"### {title}\n\n{content}",
                    "summary": title[:80],
                    "contentType": 3,
                    "uids": [u.strip() for u in wxp_uid.split(",") if u.strip()],
                    "url": link or "",
                },
                timeout=12,
                verify=False,
            ).json()
            ok = bool(r.get("success"))
            results.append({"channel": "WxPusher 微信服务号", "ok": ok, "detail": r.get("msg") or str(r)})
        except Exception as exc:
            results.append({"channel": "WxPusher 微信服务号", "ok": False, "detail": str(exc)})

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
                        "content": f"**{title}**\n{content}" + (f"\n[查看详情]({link})" if link else "")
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
        "message": "微信推送已完成" if any_ok else "推送失败，请检查凭证配置",
        "results": results,
    }
