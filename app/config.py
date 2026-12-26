from __future__ import annotations

import os
import sys
from pathlib import Path

# Active edition: "global" or "cn"
# Can be set via env KHORGOS_EDITION or configured before importing engine via set_edition()
EDITION = os.environ.get("KHORGOS_EDITION", "cn").strip().lower()
if EDITION not in ("global", "cn"):
    EDITION = "cn"

EDITION_META = {
    "global": {
        "code": "global",
        "badge": "🌍 全球版 Global",
        "title": "霍尔果斯口岸国际物流实时监测中心（全球版）",
        "short_name": "霍尔果斯物流监控·全球版",
        "desc": "融合 Google/Bing 全球多语种（中/俄/英）源、CarGoRuqsat 排号与国际外汇中间价",
        "direct_no_proxy": False,
        "db_filename": "khorgos_global.db",
    },
    "cn": {
        "code": "cn",
        "badge": "🇨🇳 国内特供版 CN",
        "title": "霍尔果斯口岸国际物流实时监测中心（中国国内特供版）",
        "short_name": "霍尔果斯物流监控·国内特供版",
        "desc": "100% 国内免代理直连 · 集成央视网/澎湃权威资讯、中行外汇牌价、公众号与小程序手机端联动、CarGoRuqsat 排号与走廊气象",
        "direct_no_proxy": True,
        "db_filename": "khorgos_cn.db",
    },
}


def get_edition_info() -> dict:
    return EDITION_META.get(EDITION, EDITION_META["cn"])


def get_app_name() -> str:
    return get_edition_info()["title"]


def get_app_short_name() -> str:
    return get_edition_info()["short_name"]


def is_direct_no_proxy() -> bool:
    return bool(get_edition_info()["direct_no_proxy"])


def set_edition(edition: str) -> None:
    global EDITION, APP_NAME, APP_SHORT_NAME, DB_PATH
    ed = (edition or "cn").strip().lower()
    if ed not in ("global", "cn"):
        ed = "cn"
    EDITION = ed
    os.environ["KHORGOS_EDITION"] = ed
    APP_NAME = get_app_name()
    APP_SHORT_NAME = get_app_short_name()
    DB_PATH = DATA_DIR / get_edition_info()["db_filename"]


APP_VERSION = "2.3.0"
APP_NAME = get_app_name()
APP_SHORT_NAME = get_app_short_name()
APP_ID = "Khorgos.Logistics.Monitor"
DEFAULT_HOST = os.environ.get("KHORGOS_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("KHORGOS_PORT", os.environ.get("PORT", "18620")))


def is_cloud_server() -> bool:
    return os.environ.get("KHORGOS_CLOUD_MODE", "").strip().lower() in ("1", "true", "yes", "on")


def get_access_key() -> str:
    return os.environ.get("KHORGOS_ACCESS_KEY", "").strip()


def is_public_readonly() -> bool:
    raw = os.environ.get("KHORGOS_PUBLIC_READONLY", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "app"
    return Path(__file__).resolve().parent


BASE_DIR = get_base_dir()
RESOURCE_DIR = get_resource_dir()
STATIC_DIR = RESOURCE_DIR / "static"
_CUSTOM_DATA = os.environ.get("KHORGOS_DATA_DIR", "").strip()
DATA_DIR = Path(_CUSTOM_DATA) if _CUSTOM_DATA else (BASE_DIR / "data")
EXPORT_DIR = DATA_DIR / "exports" if _CUSTOM_DATA else (BASE_DIR / "exports")
DB_PATH = DATA_DIR / get_edition_info()["db_filename"]

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# 常用口岸与物流官方快捷入口
PORT_QUICK_LINKS = [
    {"name": "CarGoRuqsat 哈方电子排号", "url": "https://cgr.qoldau.kz/ru/start"},
    {"name": "中国国际贸易单一窗口", "url": "https://www.singlewindow.cn/"},
    {"name": "铁路 95306 货运平台", "url": "https://www.95306.cn/"},
    {"name": "乌鲁木齐海关（霍尔果斯）", "url": "http://urumqi.customs.gov.cn/"},
    {"name": "霍尔果斯市人民政府网", "url": "https://www.xjhegs.gov.cn/"},
    {"name": "中国银行外汇牌价", "url": "https://www.boc.cn/sourcedb/whpj/"},
]

# 物流走廊气象监测节点
CORRIDOR_NODES = [
    {
        "id": "khorgos",
        "name": "霍尔果斯口岸（中方）",
        "role": "公路/铁路综合枢纽",
        "lat": 44.214,
        "lon": 80.409,
        "country": "CN",
    },
    {
        "id": "nur_zholy",
        "name": "努尔饶尔口岸（哈方）",
        "role": "对应霍尔果斯公路口岸",
        "lat": 44.180,
        "lon": 80.358,
        "country": "KZ",
    },
    {
        "id": "altynkol",
        "name": "阿腾科里站（哈方）",
        "role": "中欧/中亚班列铁路换装站",
        "lat": 44.142,
        "lon": 80.240,
        "country": "KZ",
    },
    {
        "id": "almaty",
        "name": "阿拉木图枢纽（哈方）",
        "role": "中亚核心分拨与集散中心",
        "lat": 43.255,
        "lon": 76.945,
        "country": "KZ",
    },
]

# CarGoRuqsat 哈中边境 5 大公路口岸映射
CN_KZ_PORTS_MAP = {
    "Нур Жолы - Хоргос": {
        "id": "nur_zholy_khorgos",
        "cn_name": "努尔饶尔 - 霍尔果斯",
        "cn_port": "霍尔果斯公路口岸",
        "kz_port": "Нур Жолы (努尔饶尔)",
        "is_primary": True,
        "region": "伊犁州",
    },
    "Достык - Алашанькоу": {
        "id": "dostyk_alashankou",
        "cn_name": "多斯特克 - 阿拉山口",
        "cn_port": "阿拉山口公路口岸",
        "kz_port": "Достык (多斯特克)",
        "is_primary": False,
        "region": "博州",
    },
    "Бахты - Покиту": {
        "id": "bakhty_baktu",
        "cn_name": "巴克图 - 巴克图",
        "cn_port": "巴克图公路口岸",
        "kz_port": "Бахты (巴克图)",
        "is_primary": False,
        "region": "塔城地区",
    },
    "Калжат - Дулаты": {
        "id": "kalzhat_dulata",
        "cn_name": "卡尔扎特 - 都拉塔",
        "cn_port": "都拉塔公路口岸",
        "kz_port": "Калжат (卡尔扎特)",
        "is_primary": False,
        "region": "伊犁州（霍尔果斯分流备选）",
    },
    "Майкапчагай - Зимунай": {
        "id": "maikapshagai_jeminay",
        "cn_name": "迈卡普恰盖 - 吉木乃",
        "cn_port": "吉木乃公路口岸",
        "kz_port": "Майкапчагай (迈卡普恰盖)",
        "is_primary": False,
        "region": "阿勒泰地区",
    },
}

# 全球版新闻与公告采集源
GLOBAL_NEWS_FEEDS = [
    {
        "id": "gnews_customs",
        "name": "海关政策与通关动态 (Google)",
        "category": "customs",
        "lang": "zh",
        "type": "google_rss",
        "query": "霍尔果斯海关 OR 霍尔果斯口岸 通关 政策 公告",
    },
    {
        "id": "gnews_railway",
        "name": "中欧/中亚班列与铁路口岸 (Google)",
        "category": "railway",
        "lang": "zh",
        "type": "google_rss",
        "query": "霍尔果斯 中欧班列 OR 中亚班列 OR 铁路口岸 OR 阿腾科里",
    },
    {
        "id": "gnews_highway",
        "name": "公路口岸与TIR国际物流 (Google)",
        "category": "highway",
        "lang": "zh",
        "type": "google_rss",
        "query": "霍尔果斯 公路口岸 OR 努尔饶尔 OR TIR OR 国际物流 OR 跨境货运",
    },
    {
        "id": "gnews_alert",
        "name": "口岸预警/节假日/滞留监测 (Google)",
        "category": "alert_watch",
        "lang": "zh",
        "type": "google_rss",
        "query": "霍尔果斯口岸 闭关 OR 节假日 OR 暂停 OR 滞留 OR 拥堵 OR 暴雪 OR 辟谣",
    },
    {
        "id": "bing_logistics",
        "name": "必应国际资讯·霍尔果斯物流",
        "category": "highway",
        "lang": "zh",
        "type": "bing_rss",
        "query": "霍尔果斯 口岸 国际物流 通关 班列",
    },
    {
        "id": "gnews_kz_ru",
        "name": "哈方媒体·努尔饶尔边境动态(俄语)",
        "category": "kz_border",
        "lang": "ru",
        "type": "google_rss_kz",
        "query": 'Хоргос OR "Нур Жолы" граница очередь груз',
    },
    {
        "id": "gnews_en",
        "name": "国际物流英文快讯 (Khorgos)",
        "category": "kz_border",
        "lang": "en",
        "type": "google_rss_en",
        "query": 'Khorgos OR "Nur Zholy" OR Altynkol border freight logistics rail',
    },
]

# 中国国内特供版新闻与公告采集源（100% 国内免代理直连 · 多引擎容灾防限流）
CN_NEWS_FEEDS = [
    {
        "id": "cctv_khorgos_rail",
        "name": "央视网直连·霍尔果斯与中欧班列",
        "category": "railway",
        "lang": "zh",
        "type": "cctv_json",
        "query": "霍尔果斯 中欧班列",
    },
    {
        "id": "cctv_khorgos_customs",
        "name": "央视网直连·霍尔果斯海关与口岸通关",
        "category": "customs",
        "lang": "zh",
        "type": "cctv_json",
        "query": "霍尔果斯 口岸 海关",
    },
    {
        "id": "cctv_khorgos_highway",
        "name": "央视网直连·霍尔果斯公路与外贸物流",
        "category": "highway",
        "lang": "zh",
        "type": "cctv_json",
        "query": "霍尔果斯 货运 汽车 出口",
    },
    {
        "id": "thepaper_khorgos",
        "name": "澎湃新闻直连·霍尔果斯口岸与中亚通道",
        "category": "kz_border",
        "lang": "zh",
        "type": "thepaper_json",
        "query": "霍尔果斯口岸",
    },
    {
        "id": "thepaper_rail",
        "name": "澎湃新闻直连·中欧班列与丝路物流",
        "category": "railway",
        "lang": "zh",
        "type": "thepaper_json",
        "query": "霍尔果斯 中欧班列",
    },
    {
        "id": "so360_customs",
        "name": "360资讯直连·海关政策与公路排队",
        "category": "alert_watch",
        "lang": "zh",
        "type": "so360_html",
        "query": "霍尔果斯口岸 通关 排队",
        "pages": 1,
    },
    {
        "id": "so360_logistics",
        "name": "360资讯直连·国际物流与商品车出口",
        "category": "highway",
        "lang": "zh",
        "type": "so360_html",
        "query": "霍尔果斯口岸 国际物流",
        "pages": 1,
    },
]


def get_default_news_feeds() -> list[dict]:
    return CN_NEWS_FEEDS if EDITION == "cn" else GLOBAL_NEWS_FEEDS


# 重点监控货币（以人民币 CNY 为基准）
FX_CURRENCIES = [
    {"code": "KZT", "name": "哈萨克斯坦坚戈", "boc_name": "哈萨克斯坦坚戈", "symbol": "₸", "unit": 100, "primary": True},
    {"code": "USD", "name": "美元", "boc_name": "美元", "symbol": "$", "unit": 1, "primary": True},
    {"code": "EUR", "name": "欧元", "boc_name": "欧元", "symbol": "€", "unit": 1, "primary": True},
    {"code": "RUB", "name": "俄罗斯卢布", "boc_name": "卢布", "symbol": "₽", "unit": 100, "primary": True},
    {"code": "UZS", "name": "乌兹别克斯坦苏姆", "boc_name": "", "symbol": "so'm", "unit": 1000, "primary": False},
    {"code": "KGS", "name": "吉尔吉斯斯坦索姆", "boc_name": "", "symbol": "с", "unit": 100, "primary": False},
]

DEFAULT_ALERT_KEYWORDS = [
    "闭关",
    "暂停",
    "滞留",
    "拥堵",
    "暴雪",
    "大风",
    "管制",
    "节假日",
    "放假",
    "调整通关",
    "口岸关闭",
    "排长队",
    "运费暴跌",
    "突破",
    "新纪录",
    "очередь",
    "закрыт",
    "задержка",
]

DEFAULT_SETTINGS = {
    "poll_interval_minutes": 10,
    "desktop_notifications": True,
    "minimize_to_tray": True,
    "alert_on_slot_release": True,
    "alert_on_weather_risk": True,
    "alert_on_keyword_hit": True,
    "fx_alert_threshold_pct": 1.0,
    "commodity_alert_threshold_pct": 3.0,
    "alert_keywords": DEFAULT_ALERT_KEYWORDS,
    "custom_rss_urls": [],
    "sound_enabled": True,
    # 微信生态联动配置（国内特供版）
    "wechat_push_enabled": False,
    "wechat_mp_appid": "",
    "wechat_mp_appsecret": "",
    "wechat_mp_template_id": "",
    "wechat_mp_openid": "",
    "wechat_pushplus_token": "",
    "wechat_wxpusher_token": "",
    "wechat_wxpusher_uid": "",
    "wechat_serverchan_key": "",
    "wechat_wecom_webhook": "",
    "wechat_watched_accounts": [
        "霍尔果斯发布",
        "乌鲁木齐海关12360",
        "霍尔果斯零距离",
        "新疆铁路",
        "霍尔果斯口岸",
    ],
    "wechat_daily_schedule_enabled": False,
    "wechat_daily_times": ["08:30", "17:30"],
    "db_retention_days": 90,
    "miniprogram_api_key": "",
    # v2.3.0 企业版白标定制与团队权限配置
    "company_name": "",
    "company_short_name": "",
    "company_contact": "",
    "company_bank_info": "",
    "company_notice": "",
    "enterprise_require_login": False,
    "enterprise_public_readonly": True,
}
