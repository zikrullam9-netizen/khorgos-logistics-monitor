/* Khorgos Port International Logistics Workbench — Multi-Lang + Commodity Prices Client */

const state = {
  overview: null,
  editionCode: "cn",
  lang: "zh",
  activeTab: "overview",
  newsCategory: "all",
  newsQuery: "",
  commFilter: "all",
  commQuery: "",
  fxRatesMap: { CNY: 1 },
  sse: null,
};

const CAT_LABELS = {
  customs: "海关政策",
  railway: "中欧班列",
  highway: "公路/TIR",
  kz_border: "哈方边境",
  alert_watch: "排队通报",
  custom_rss: "自定义源",
};

const COMM_CAT_LABELS = {
  metals: { zh: "金属矿产", en: "Metals", ru: "Металлы", kk: "Металл", kk_arab: "مەتال", ug: "مېتال" },
  energy: { zh: "能源化工", en: "Energy/Chem", ru: "Энергия", kk: "Энергия", kk_arab: "ەنەرگيا", ug: "ئېنېرگىيە" },
  industry: { zh: "新能源/基建", en: "EV/Steel", ru: "Сталь/Литий", kk: "Өнеркәсіп", kk_arab: "ونەركاسىپ", ug: "سانائەت" },
  agri: { zh: "粮油农副", en: "Agri-Food", ru: "Агро", kk: "Агро", kk_arab: "اگرو", ug: "يېزا ئىگىلىك" },
};

const FX_HINTS = {
  KZT: "哈萨克斯坦本地结账",
  USD: "国际运费通用",
  EUR: "中欧班列常用",
  RUB: "俄语区汽运常用",
  UZS: "乌兹别克线",
  KGS: "吉尔吉斯线",
};

const ALERT_CAT_LABELS = {
  queue: "排号变动",
  weather: "气象预警",
  news: "突发资讯",
  fx: "汇率异动",
  commodity: "商品行情",
  watch_rule: "自定义盯盘",
  wechat: "微信日报",
};

const $ = (id) => document.getElementById(id);

function t(key) {
  const dict = (window.I18N && window.I18N[state.lang]) || (window.I18N && window.I18N.zh) || {};
  return dict[key] !== undefined ? dict[key] : ((window.I18N && window.I18N.zh[key]) || key);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------- Multi-Language Application (Available in BOTH CN & Global Editions, with RTL for Uyghur & CN Kazakh) ----------
const RTL_LANGS = new Set(["ug", "kk_arab"]);

function applyLanguage(lang) {
  const allowed = ["zh", "ug", "kk_arab", "kk", "en", "ru"];
  state.lang = allowed.includes(lang) ? lang : "zh";
  localStorage.setItem("khorgos_ui_lang", state.lang);

  // Set RTL direction automatically for Uyghur (ئۇيغۇرچە) and Chinese Kazakh Arabic script (قازاقشا)
  const isRtl = RTL_LANGS.has(state.lang);
  document.documentElement.setAttribute("dir", isRtl ? "rtl" : "ltr");
  document.documentElement.setAttribute("lang", state.lang === "kk_arab" ? "kk-Arab" : state.lang);

  const sel = $("langSelect");
  if (sel) sel.value = state.lang;

  // Update all declarative data-i18n elements
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    const val = t(k);
    if (typeof val === "string") el.textContent = val;
  });

  if ($("brandNameText")) $("brandNameText").textContent = t("brandName");
  if ($("navGroupMain")) $("navGroupMain").textContent = t("navGroupMain");
  if ($("navGroupOps")) $("navGroupOps").textContent = t("navGroupOps");

  // Update current page header & theme button label
  updatePageTitle();
  const curTheme = document.documentElement.getAttribute("data-theme");
  const tLbl = $("themeToggleText");
  if (tLbl) tLbl.textContent = curTheme === "dark" ? t("btnLight") : t("btnDark");

  // Re-render dynamic blocks in selected language
  if (state.overview) {
    renderAll(state.overview);
  }
}

$("langSelect").addEventListener("change", (e) => applyLanguage(e.target.value));

// ---------- Theme Toggle (Default: Cloud White / Optional: Warm Charcoal Dark) ----------
function applyTheme(theme) {
  const tMode = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", tMode);
  localStorage.setItem("khorgos_theme_v2", tMode);
  const label = $("themeToggleText");
  if (label) label.textContent = tMode === "dark" ? t("btnLight") : t("btnDark");
}
applyTheme(localStorage.getItem("khorgos_theme_v2") || "light");
$("btnThemeToggle").addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme");
  applyTheme(cur === "dark" ? "light" : "dark");
});

// ---------- Metric Guide Modal ----------
$("btnBeginnerGuide").addEventListener("click", () => $("guideModal").classList.remove("hidden"));
$("btnCloseGuide").addEventListener("click", () => $("guideModal").classList.add("hidden"));
$("guideModal").addEventListener("click", (e) => {
  if (e.target.id === "guideModal") $("guideModal").classList.add("hidden");
});

// ---------- Dual Live Clocks ----------
function updateClocks() {
  const now = new Date();
  const fmt = (tz) =>
    new Intl.DateTimeFormat("zh-CN", {
      timeZone: tz,
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }).format(now);
  $("clockBjt").textContent = fmt("Asia/Shanghai");
  $("clockKz").textContent = fmt("Asia/Almaty");
}
setInterval(updateClocks, 1000);
updateClocks();

// ---------- Sidebar Navigation ----------
function updatePageTitle() {
  const map = {
    overview: "pageOverview",
    railway: "pageRailway",
    commodities: "pageCommodities",
    planner: "pagePlanner",
    news: "pageNews",
    alerts: "pageAlerts",
    notes: "pageNotes",
    enterprise: "pageEnterprise",
    wechat: "pageWechat",
    settings: "pageSettings",
  };
  const pair = t(map[state.activeTab] || "pageOverview");
  if (Array.isArray(pair)) {
    $("pageTitle").textContent = pair[0];
    $("pageSubtitle").textContent = pair[1];
  } else if (state.activeTab === "enterprise") {
    $("pageTitle").textContent = "企业团队与权限管理";
    $("pageSubtitle").textContent = "多员工 RBAC 角色分工 · 企业品牌白标定制 · 置顶公告 · 全员操作审计日志";
  }
}

function switchTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".panel").forEach((p) => {
    p.classList.toggle("active", p.id === `panel-${tabName}`);
  });
  updatePageTitle();
  if (tabName === "news") loadFilteredNews();
  if (tabName === "wechat") loadWechatStatus();
  if (tabName === "planner") {
    runLogisticsCompare();
    loadCustomsRef();
    runLandedCostCalc();
  }
  if (tabName === "settings") loadSystemStatus();
  if (tabName === "enterprise") loadEnterpriseAdminData();
}
window.switchTab = switchTab;

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// ---------- Toast ----------
function showToast(title, msg, severity = "info") {
  const stack = $("toastStack");
  const el = document.createElement("div");
  el.className = `toast sev-${severity}`;
  el.innerHTML = `<div class="toast-title">${escapeHtml(title)}</div><div class="toast-msg">${escapeHtml(msg)}</div>`;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.2s";
    setTimeout(() => el.remove(), 220);
  }, 5000);
}

// ---------- API ----------
// Auto-capture ?key=... passed by 霍尔果斯物流监控_云端接入版.exe & hide it from URL
(function bootstrapCloudKeyFromUrl() {
  try {
    const sp = new URLSearchParams(window.location.search);
    const k = sp.get("key");
    if (k) {
      localStorage.setItem("khorgos_cloud_key", k);
      sp.delete("key");
      const clean = window.location.pathname + (sp.toString() ? "?" + sp.toString() : "");
      window.history.replaceState({}, "", clean);
      fetch("/api/auth/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: k }),
      }).catch(() => {});
    }
  } catch (_) {}
})();

async function fetchJSON(url, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  const savedKey = localStorage.getItem("khorgos_cloud_key") || "";
  const savedTok = localStorage.getItem("khorgos_session_token") || "";
  if (savedTok && !headers["X-Auth-Token"]) {
    headers["X-Auth-Token"] = savedTok;
  }
  if (savedKey && !headers["X-Khorgos-Key"]) {
    headers["X-Khorgos-Key"] = savedKey;
  }
  let res = await fetch(url, { ...opts, headers });
  if (res.status === 401) {
    let errData = {};
    try { errData = await res.clone().json(); } catch (_) {}
    if (errData.enterprise_enabled) {
      openLoginModal("请先登录企业员工账号以执行此操作");
      throw new Error("HTTP 401");
    }
    const entered = window.prompt("此腾讯云服务端已开启团队管理密钥保护，请输入 KHORGOS_ACCESS_KEY 解锁修改权限：", savedKey);
    if (entered && entered.trim()) {
      localStorage.setItem("khorgos_cloud_key", entered.trim());
      headers["X-Khorgos-Key"] = entered.trim();
      await fetch("/api/auth/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: entered.trim() }),
      }).catch(() => {});
      res = await fetch(url, { ...opts, headers });
    }
  } else if (res.status === 403) {
    let msg = "当前账号角色无权执行此操作";
    try { const d = await res.clone().json(); if (d.error) msg = d.error; } catch (_) {}
    showToast("权限不足", msg, "high");
    throw new Error(msg);
  }
  if (!res.ok) {
    let errMsg = `HTTP ${res.status}`;
    try {
      const ed = await res.clone().json();
      if (ed && ed.error) errMsg = ed.error;
      else if (ed && ed.detail) errMsg = typeof ed.detail === "string" ? ed.detail : JSON.stringify(ed.detail);
    } catch (_) {}
    throw new Error(errMsg);
  }
  return res.json();
}

async function loadOverview() {
  try {
    const data = await fetchJSON("/api/overview");
    const gate = $("enterpriseGateOverlay");
    if (gate) gate.classList.add("hidden");
    const firstBoot = !state.overview;
    state.overview = data;

    if (data.edition) {
      state.editionCode = data.edition.code || "cn";
      const sel = $("langSelect");
      const wxNav = $("navWechatBtn");
      if (state.editionCode === "cn") {
        if (wxNav) wxNav.classList.remove("hidden");
      } else {
        if (wxNav) wxNav.classList.add("hidden");
      }
      if (sel) sel.classList.remove("hidden");
      if (firstBoot) {
        const savedLang = localStorage.getItem("khorgos_ui_lang") || localStorage.getItem("khorgos_global_lang") || "zh";
        if (savedLang !== "zh") {
          applyLanguage(savedLang);
          return;
        }
      }
    }

    renderAll(data);
  } catch (err) {
    console.error("Failed to load overview:", err);
    // If server is in private enterprise mode (public_readonly=false), show full-screen login gate
    try {
      const h = await fetch("/api/health").then((r) => r.json());
      if (h && h.auth_required && h.public_readonly === false) {
        if ($("gateCompanyTitle")) $("gateCompanyTitle").textContent = h.app_name || "企业物流监测中台";
        $("enterpriseGateOverlay")?.classList.remove("hidden");
      }
    } catch (_) {}
  }
}

function renderAll(ov) {
  if (ov.edition) {
    const eb = $("editionBadge");
    eb.textContent = ov.edition.code === "cn" ? t("edCn") : t("edGlobal");
    eb.title = ov.edition.desc || "";
    eb.className = `ed-tag ed-${ov.edition.code}`;
    if (ov.app_name) document.title = ov.app_name;
  }
  const cp = $("cloudModePill");
  if (cp) {
    cp.classList.toggle("hidden", !(ov.cloud_info && ov.cloud_info.cloud_mode));
  }
  if (ov.quick_links && ov.quick_links.length) {
    $("quickLinksBar").innerHTML =
      `<span class="quick-lbl">${escapeHtml(t("quickLbl"))}</span>` +
      ov.quick_links
        .map(
          (l) =>
            `<a class="ql-link" href="${escapeHtml(l.url)}" target="_blank" rel="noopener">${escapeHtml(l.name)} ↗</a>`
        )
        .join("");
  }

  renderRuntime(ov.runtime);
  renderPlainSummary(ov);
  renderKPIs(ov);
  renderCorridorMap(ov);
  renderQueueMatrix(ov.queue);
  renderRailway(ov.railway, ov.rail_shipments || []);
  renderCommodities(ov.commodities, ov.custom_prices || []);
  renderWeather(ov.weather);
  renderFX(ov.fx);
  renderAlerts(ov.alerts || []);
  renderMilestones(ov.milestones || []);
  renderOverviewNews(ov.news || []);
  renderNotes(ov.notes || []);
  renderSettings(ov.settings || {});
  renderWechatSettings(ov.settings || {}, ov.wechat_articles || []);
  renderFeedHealth(ov);
  renderHolidays(ov.holidays || null);
  renderDbStats(ov.db_stats || null);
  renderWatchRules(ov.watch_rules || []);
  renderContacts(ov.contacts || []);
  renderOrdersBoard(ov.active_orders || []);
  renderQuoteHistory(ov.quote_history || []);
  renderEnterpriseState(ov);
  refreshWatchTargetOptions();
  loadTrends();

  const newsCount = (ov.news_counts && ov.news_counts.all) || (ov.news || []).length;
  $("tabNewsCount").textContent = newsCount;
  $("tabCommCount").textContent = (ov.commodities && ov.commodities.count) || 0;
  $("tabRailCount").textContent = (ov.railway && ov.railway.kpis && ov.railway.kpis.routes_count) || 91;
  if (state.activeTab === "news") loadFilteredNews();
}

function getCommodityName(c) {
  const key = `name_${state.lang}`;
  return c[key] || c.name_zh || c.name_en || c.symbol;
}

function getCommodityUnit(c) {
  return state.lang === "zh" ? c.unit_zh : c.unit_en || c.unit_zh;
}

function renderPlainSummary(ov) {
  const parts = [];
  const pills = [];
  const q = ov.queue;
  const w = ov.weather;
  const fx = ov.fx;
  const comm = ov.commodities;

  $("summaryUpdateTag").textContent = ov.runtime?.last_refresh_at
    ? `${t("lastUpdate")}${ov.runtime.last_refresh_at.slice(5, 16)}`
    : t("statusRefreshing");

  if (q && q.primary) {
    const p = q.primary;
    const alt = (q.ports || []).find((x) => !x.is_primary && (x.today_100mrp > 0 || x.today_1mrp > 0));
    if (state.lang === "zh") {
      if (p.today_1mrp === 0 && p.today_100mrp === 0) {
        parts.push(
          `霍尔果斯公路口岸当前 <span class="em-red">${escapeHtml(p.status_label)}（拥堵度 ${p.congestion_index}/100）</span>，今日排号已约满，最早可约 <strong>${escapeHtml(p.first_100mrp_date)}</strong>`
        );
        if (alt) {
          parts.push(`急货建议分流至 <span class="em-green">${escapeHtml(alt.cn_name)}（今日余号 ${alt.today_1mrp + alt.today_100mrp}）</span>`);
        }
      } else {
        parts.push(`霍尔果斯公路口岸当前 <span class="em-green">有余号可约</span>（普通号 ${p.today_1mrp} / 加急号 ${p.today_100mrp}）`);
      }
    } else if (state.lang === "ug") {
      parts.push(`قورغاس تاشيول ئۆچىرىتى: <strong>${p.congestion_index}/100</strong> (1MRP: ${p.today_1mrp} / 100MRP: ${p.today_100mrp})`);
    } else if (state.lang === "kk_arab") {
      parts.push(`قورعاس اۆتوكولىك كەزەگى: <strong>${p.congestion_index}/100</strong> (1MRP: ${p.today_1mrp} / 100MRP: ${p.today_100mrp})`);
    } else {
      parts.push(`Khorgos–Nur Zholy Queue: <strong>${p.congestion_index}/100</strong> (1MRP: ${p.today_1mrp}, 100MRP: ${p.today_100mrp})`);
    }
    pills.push({
      k: t("kpiQueueTitle"),
      v: `${p.congestion_index}/100`,
      c: p.status_level === "critical" ? "var(--red)" : p.status_level === "low" ? "var(--green)" : "var(--amber)",
    });
  }

  if (w && w.nodes && w.nodes.length > 0) {
    const kh = w.nodes[0];
    if (state.lang === "zh") {
      parts.push(`霍尔果斯气温 <strong>${kh.temp_c}°C ${escapeHtml(kh.weather_desc)}</strong>`);
    } else if (state.lang === "ug") {
      parts.push(`قورغاس ھاۋارايى: <strong>${kh.temp_c}°C</strong>`);
    } else if (state.lang === "kk_arab") {
      parts.push(`قورعاس اۋا رايى: <strong>${kh.temp_c}°C</strong>`);
    } else {
      parts.push(`Khorgos Weather: <strong>${kh.temp_c}°C</strong>`);
    }
    pills.push({ k: t("kpiWeatherTitle"), v: `${kh.temp_c}°C`, c: "var(--text)" });
  }

  if (comm && comm.status === "ok" && comm.top_gainer) {
    const tg = comm.top_gainer;
    if (state.lang === "zh") {
      parts.push(`进出口商品监控 <strong>${comm.count} 种</strong>（领涨：${escapeHtml(getCommodityName(tg))} <span class="em-red">${tg.change_pct >= 0 ? "+" : ""}${tg.change_pct}%</span>）`);
    } else if (state.lang === "ug") {
      parts.push(`تاۋار باھاسى: <strong>${comm.count} خىل</strong> (${escapeHtml(getCommodityName(tg))} ${tg.change_pct >= 0 ? "+" : ""}${tg.change_pct}%)`);
    } else if (state.lang === "kk_arab") {
      parts.push(`تاۋار باعاسى: <strong>${comm.count} ءتۇرلى</strong> (${escapeHtml(getCommodityName(tg))} ${tg.change_pct >= 0 ? "+" : ""}${tg.change_pct}%)`);
    } else {
      parts.push(`Commodities: <strong>${comm.count}</strong> tracked (Top: ${escapeHtml(getCommodityName(tg))} ${tg.change_pct >= 0 ? "+" : ""}${tg.change_pct}%)`);
    }
    pills.push({ k: t("navCommodities"), v: `${comm.count}`, c: "var(--brand)" });
  }

  const rail = ov.railway;
  if (rail && rail.kpis) {
    if (state.lang === "zh") {
      parts.push(`中欧班列年内累计通行 <strong>${escapeHtml(rail.kpis.ytd_label)}</strong>（${rail.kpis.routes_count}条线路，阿腾科里：${escapeHtml(rail.transfer?.label || "正常")}）`);
    } else if (state.lang === "ug") {
      parts.push(`جۇڭگو–ياۋروپا پويىزى: <strong>${rail.kpis.ytd_trains}+</strong> (${rail.kpis.routes_count} لىنىيە)`);
    } else if (state.lang === "kk_arab") {
      parts.push(`جۇڭگو–ەۋروپا پويىزى: <strong>${rail.kpis.ytd_trains}+</strong> (${rail.kpis.routes_count} باعىت)`);
    } else {
      parts.push(`China-Europe Rail YTD: <strong>${rail.kpis.ytd_trains}+</strong> (${rail.kpis.routes_count} routes)`);
    }
    pills.push({ k: t("navRailway"), v: rail.kpis.ytd_label, c: "var(--green)" });
  }

  if (fx && fx.rates) {
    const kzt = fx.rates.find((r) => r.code === "KZT");
    if (kzt) {
      parts.push(`<strong>100 CNY ≈ ${Math.round(kzt.rate_per_cny * 100).toLocaleString("zh-CN")} KZT</strong>`);
    }
  }

  $("plainSummaryText").innerHTML = parts.length ? parts.join("；") + "。" : t("statusRefreshing");
  $("summaryQuickPills").innerHTML = pills
    .map(
      (pl) => `
      <div class="brief-stat">
        <span class="brief-stat-k">${escapeHtml(pl.k)}</span>
        <span class="brief-stat-v" style="color:${pl.c}">${escapeHtml(pl.v)}</span>
      </div>`
    )
    .join("");
}

function renderRuntime(rt) {
  if (!rt) return;
  const dot = $("liveStatusDot");
  const txt = $("liveStatusText");
  dot.classList.remove("refreshing", "paused");

  if (rt.is_refreshing) {
    dot.classList.add("refreshing");
    txt.textContent = t("statusRefreshing");
    $("btnRefresh").disabled = true;
  } else if (rt.paused) {
    dot.classList.add("paused");
    txt.textContent = t("statusPaused");
    $("btnRefresh").disabled = false;
  } else {
    txt.textContent = t("statusLive");
    $("btnRefresh").disabled = false;
  }

  $("btnTogglePause").innerHTML = `<span>${escapeHtml(rt.paused ? t("btnResume") : t("btnPause"))}</span>`;
  $("metaLastRefresh").textContent = rt.last_refresh_at ? rt.last_refresh_at.slice(5, 16) : "--";
  $("metaNextRefresh").textContent = rt.paused ? "--" : rt.next_refresh_at ? rt.next_refresh_at.slice(11, 16) : "--";

  const unread = rt.unread_alerts || 0;
  $("tabAlertCount").textContent = unread;
  const badge = $("unreadBadge");
  if (unread > 0) {
    badge.textContent = unread > 99 ? "99+" : unread;
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }
}

function renderKPIs(ov) {
  const score = Number(ov.corridor_health_score || 0);
  $("kpiHealthScore").textContent = score || "--";
  const ring = $("healthRing");
  const circ = 201;
  ring.style.strokeDashoffset = String(circ - (circ * score) / 100);
  let ringColor = "#0f8a5f";
  let tagText = state.lang === "zh" ? "通行顺畅" : "Smooth";
  let tagCls = "status-pill tag-low";
  let hint = state.lang === "zh" ? "整体平稳，可正常发运" : "Normal operations";
  if (score < 45) {
    ringColor = "#d92d20";
    tagText = state.lang === "zh" ? "偏堵 · 建议分流" : "Congested";
    tagCls = "status-pill tag-critical";
    hint = state.lang === "zh" ? "排号紧张，急货关注阿拉山口" : "Consider Alashankou/Baktu";
  } else if (score < 70) {
    ringColor = "#d97706";
    tagText = state.lang === "zh" ? "局部承压" : "Moderate";
    tagCls = "status-pill tag-medium";
    hint = state.lang === "zh" ? "提前约号并留意沿线天气" : "Book slots early";
  }
  ring.style.stroke = ringColor;
  $("kpiHealthTag").textContent = tagText;
  $("kpiHealthTag").className = tagCls;
  $("kpiHealthHint").textContent = hint;

  const p = ov.queue && ov.queue.primary;
  if (p) {
    $("kpiQueueCong").textContent = `${p.congestion_index}`;
    $("kpiQueueTag").textContent = p.status_label;
    $("kpiQueueTag").className = `status-pill tag-${p.status_level}`;
    $("kpiToday1").textContent = `${p.today_1mrp} ${t("dirSlotFree")}`;
    $("kpiToday100").textContent = `${p.today_100mrp} ${t("dirSlotFree")}`;
    $("kpiFirstSlot").textContent =
      p.first_1mrp_date !== "60天内无空位"
        ? `1MRP ${p.first_1mrp_date}`
        : p.first_100mrp_date !== "60天内无空位"
          ? `100MRP ${p.first_100mrp_date}`
          : "--";
  }

  const w = ov.weather;
  if (w && w.nodes && w.nodes.length > 0) {
    const kh = w.nodes[0];
    $("kpiTemp").textContent = `${kh.temp_c}°C`;
    $("kpiWeatherDesc").textContent = `${kh.weather_desc} · ${kh.feels_like_c}°C`;
    $("kpiGust").textContent = kh.gust_kmh ?? "--";
    $("kpiVis").textContent = kh.visibility_km ?? "--";
    const wc = (w.warnings || []).length;
    $("kpiWarnCountText").textContent = wc > 0 ? `${wc}` : state.lang === "zh" ? "全部适宜通行" : "Clear";
    $("kpiWeatherTag").textContent = w.overall_risk_label;
    $("kpiWeatherTag").className = `status-pill tag-${w.overall_risk}`;
  }

  const fx = ov.fx;
  if (fx && fx.rates) {
    if (fx.has_boc && state.lang === "zh") {
      $("kpiFxBadge").textContent = "中国银行牌价";
      $("kpiFxExplain").textContent = "直连中行官方外汇牌价";
    }
    const byCode = Object.fromEntries(fx.rates.map((r) => [r.code, r]));
    if (byCode.KZT) $("kpiKzt").textContent = byCode.KZT.rate_per_cny.toFixed(2);
    if (byCode.USD) $("kpiUsd").textContent = byCode.USD.cny_per_unit.toFixed(4);
    if (byCode.EUR) $("kpiEur").textContent = byCode.EUR.cny_per_unit.toFixed(4);
    if (byCode.RUB) $("kpiRub").textContent = byCode.RUB.cny_per_unit.toFixed(2);
  }
}

// ---------- China-Europe Freight Train Operations ----------
function renderRailway(rail, shipments) {
  const ovStrip = $("overviewRailStrip");
  const kpiStrip = $("railKpiStrip");
  const routesWrap = $("railRoutesWrap");
  const reformsBox = $("railReformsList");
  const bulletinsBox = $("railBulletinsList");

  if (!rail || !rail.kpis) {
    ovStrip.innerHTML = '<div class="empty-box">正在同步霍尔果斯铁路口岸中欧班列数据...</div>';
    kpiStrip.innerHTML = "";
    routesWrap.innerHTML = '<div class="empty-box">暂无线路数据</div>';
    renderRailShipments(shipments);
    return;
  }

  const k = rail.kpis;
  const tr = rail.transfer || {};
  const trCls = tr.level === "critical" ? "tag-critical" : tr.level === "high" ? "tag-high" : tr.level === "medium" ? "tag-medium" : "tag-low";

  const cardsHtml = `
    <div class="cs-card" style="cursor:pointer" onclick="switchTab('railway')">
      <div class="cs-k">年内累计通行中欧（中亚）班列</div>
      <div class="cs-v" style="color:var(--brand)">${escapeHtml(k.ytd_label)}</div>
      <div class="cs-sub">日均约 ${k.avg_daily_trains} 列 · 来源：${escapeHtml(k.ytd_source)}</div>
    </div>
    <div class="cs-card" style="cursor:pointer" onclick="switchTab('railway')">
      <div class="cs-k">常态化开行线路与覆盖网络</div>
      <div class="cs-v">${k.routes_count} 条 <span style="font-size:12px;color:var(--text-muted)">${k.countries_count}国 ${k.cities_count}城</span></div>
      <div class="cs-sub">含 ${k.timetable_routes} 条固定全程时刻表标杆线路</div>
    </div>
    <div class="cs-card" style="cursor:pointer" onclick="switchTab('railway')">
      <div class="cs-k">单列最大编组与牵引载重</div>
      <div class="cs-v">${k.max_cars_per_train} 辆 <span style="font-size:12px;color:var(--text-muted)">/ ${k.max_tons_per_train} 吨</span></div>
      <div class="cs-sub">扩编提质运能提升 10% · 智慧口岸放行</div>
    </div>
    <div class="cs-card" style="cursor:pointer" onclick="switchTab('railway')">
      <div class="cs-k">霍尔果斯 ⇄ 阿腾科里换装作业</div>
      <div style="margin-top:5px"><span class="status-pill ${trCls}">${escapeHtml(tr.label || "正常高效")}</span></div>
      <div class="cs-sub" style="margin-top:5px">${escapeHtml(tr.gauge_info || "1435mm ⇄ 1520mm")} · 站距 ${tr.distance_km || 14.3} km</div>
    </div>`;

  ovStrip.innerHTML = cardsHtml;
  kpiStrip.innerHTML = cardsHtml;

  // Routes Table
  const routes = rail.routes || [];
  routesWrap.innerHTML = `
    <table class="comm-table">
      <thead>
        <tr>
          <th>开行线路与通道类型</th>
          <th>国内集结中心 ➔ 哈方换装站</th>
          <th>目的国家/地区</th>
          <th>参考时效与班期</th>
          <th>主力承运货类</th>
          <th>通道状态</th>
        </tr>
      </thead>
      <tbody>
        ${routes
          .map((r) => {
            const rName = r[`name_${state.lang}`] || r.name_zh;
            return `
              <tr>
                <td>
                  <div style="font-weight:700;color:var(--text)">${escapeHtml(rName)}</div>
                  <div class="comm-note">
                    ${escapeHtml(r.corridor)}
                    ${r.is_timetable ? '<span class="status-pill pill-blue" style="margin-left:5px;padding:0 6px;font-size:10px">全程时刻表</span>' : ""}
                  </div>
                </td>
                <td>
                  <div style="font-weight:600;color:var(--text-2)">${escapeHtml(r.hub_cn)}</div>
                  <div class="comm-note">换装：${escapeHtml(r.transfer_kz)}</div>
                </td>
                <td style="white-space:nowrap;font-weight:600">${escapeHtml(r.dest)}</td>
                <td style="white-space:nowrap">
                  <div style="font-weight:800;color:var(--brand)">${escapeHtml(r.transit_days)}</div>
                  <div class="comm-note">${escapeHtml(r.frequency)}</div>
                </td>
                <td style="max-width:240px;font-size:12px;color:var(--text-muted)">${escapeHtml(r.cargo_focus)}</td>
                <td style="white-space:nowrap">
                  <span class="status-pill tag-${r.status_level || "low"}">${escapeHtml(r.status_label || "正常开行")}</span>
                </td>
              </tr>`;
          })
          .join("")}
      </tbody>
    </table>`;

  // Reforms
  reformsBox.innerHTML = (rail.reforms || [])
    .map(
      (rf) => `
      <div class="note-item">
        <div class="note-top">
          <strong style="color:var(--text);font-size:13px">${escapeHtml(rf.title)}</strong>
          <span class="status-pill tag-low">${escapeHtml(rf.status)}</span>
        </div>
        <div style="font-size:12px;color:var(--text-muted);margin-top:3px">${escapeHtml(rf.impact)}</div>
      </div>`
    )
    .join("");

  // Live Bulletins
  const bList = rail.bulletins || [];
  bulletinsBox.innerHTML = bList.length
    ? bList
        .slice(0, 12)
        .map(
          (b) => `
          <a class="news-card" href="${escapeHtml(b.url)}" target="_blank" rel="noopener">
            <div class="news-title">${escapeHtml(b.title)}</div>
            ${b.summary ? `<div class="news-summary">${escapeHtml(b.summary)}</div>` : ""}
            <div class="news-meta">
              <span class="news-src">${escapeHtml(b.source)}</span>
              <span>· ${escapeHtml(b.date)}</span>
            </div>
          </a>`
        )
        .join("")
    : '<div class="empty-box">暂无专项班列动态</div>';

  renderRailShipments(shipments);
}

function renderRailShipments(items) {
  const box = $("railShipmentsList");
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty-box">暂无登记的在途班列，可在左侧录入集装箱号/运单号以便实时跟踪节点</div>';
    return;
  }
  const stages = ["国内已发运", "抵霍尔果斯待放行", "阿腾科里换装中", "境外铁路在途", "已抵目的站"];
  box.innerHTML = items
    .map(
      (s) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <strong style="color:var(--brand);font-size:13.5px">${escapeHtml(s.container_no)}</strong>
            <span style="margin-left:8px;font-weight:700;color:var(--text)">${escapeHtml(s.route_name)}</span>
          </div>
          <button class="link-btn" style="color:var(--red)" onclick="deleteRailShipment(${s.id})">删除</button>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:6px">
          <select class="input" style="padding:3px 8px;font-size:12px;font-weight:700" onchange="updateRailStage(${s.id}, this.value)">
            ${stages.map((st) => `<option value="${st}" ${s.stage === st ? "selected" : ""}>${st}</option>`).join("")}
          </select>
          ${s.cargo_desc ? `<span class="status-pill pill-neutral">${escapeHtml(s.cargo_desc)}</span>` : ""}
          ${s.eta ? `<span class="status-pill pill-blue">预计到达：${escapeHtml(s.eta)}</span>` : ""}
        </div>
        <div style="font-size:11.5px;color:var(--text-muted);margin-top:5px">${escapeHtml(s.note || "无备注")} · 更新于 ${escapeHtml(s.updated_at.slice(5, 16))}</div>
      </div>`
    )
    .join("");
}

$("railShipmentForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const container_no = $("rsContainer").value.trim();
  const route_name = $("rsRoute").value.trim();
  if (!container_no || !route_name) return;
  await fetchJSON("/api/rail-shipments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      container_no,
      route_name,
      cargo_desc: $("rsCargo").value.trim(),
      stage: $("rsStage").value,
      eta: $("rsEta").value.trim(),
      note: $("rsNote").value.trim(),
    }),
  });
  $("rsContainer").value = "";
  $("rsRoute").value = "";
  $("rsCargo").value = "";
  $("rsEta").value = "";
  $("rsNote").value = "";
  showToast("已登记在途班列", `${container_no} 已加入跟踪台账`);
  loadOverview();
});

window.updateRailStage = async (id, stage) => {
  await fetchJSON(`/api/rail-shipments/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ stage }),
  });
  showToast("节点已更新", `当前状态已变更：${stage}`);
  loadOverview();
};

window.deleteRailShipment = async (id) => {
  await fetchJSON(`/api/rail-shipments/${id}`, { method: "DELETE" });
  loadOverview();
};

// ---------- Commodities Section (Overview Preview + Full Tab + Custom Quotes) ----------
function renderCommodities(comm, customPrices) {
  const preview = $("overviewCommGrid");
  const summaryStrip = $("commSummaryStrip");
  const tableWrap = $("commTableWrap");

  if (!comm || !comm.items || comm.items.length === 0) {
    preview.innerHTML = `<div class="empty-box">${escapeHtml(comm?.error || "正在采集进出口商品实时价格...")}</div>`;
    summaryStrip.innerHTML = "";
    tableWrap.innerHTML = `<div class="empty-box">${escapeHtml(comm?.error || "暂无商品行情数据")}</div>`;
    renderCustomPrices(customPrices);
    return;
  }

  $("commSourceDesc").textContent = `${comm.source_name} · ${t("lastUpdate")}${comm.fetched_at}`;

  // 1. Overview 6 Key Benchmark Commodities Preview
  const featuredCodes = ["nf_CU0", "hf_OIL", "nf_LC0", "nf_RB0", "hf_W", "nf_AP0"];
  const featured = featuredCodes
    .map((code) => comm.items.find((x) => x.code === code))
    .filter(Boolean);
  const previewItems = featured.length >= 4 ? featured : comm.items.slice(0, 6);

  preview.innerHTML = previewItems
    .map((c) => {
      const chgCls = c.change_pct > 0 ? "chg-up" : c.change_pct < 0 ? "chg-down" : "chg-flat";
      const sign = c.change_pct > 0 ? "+" : "";
      const dirLbl = c.direction === "import" ? t("commDirImport") : t("commDirExport");
      const dirCls = c.direction === "import" ? "pill-blue" : "tag-low";
      return `
        <div class="comm-mini-card" onclick="switchTab('commodities')">
          <div class="cm-top">
            <span class="cm-name">${escapeHtml(getCommodityName(c))}</span>
            <span class="status-pill ${dirCls}" style="padding:1px 6px;font-size:10px">${escapeHtml(dirLbl)}</span>
          </div>
          <div class="cm-price">${Number(c.price).toLocaleString("zh-CN")}</div>
          <div class="cm-unit">${escapeHtml(getCommodityUnit(c))} · ${escapeHtml(c.exchange)}</div>
          <div class="cm-foot">
            <span class="chg-pill ${chgCls}">${sign}${c.change_pct.toFixed(2)}%</span>
            <span style="color:var(--text-dim)">${c.price_usd ? `$${Number(c.price_usd).toLocaleString("en-US")}` : ""}</span>
          </div>
        </div>`;
    })
    .join("");

  // 2. Commodities Tab Summary Strip
  const tg = comm.top_gainer;
  const tl = comm.top_loser;
  summaryStrip.innerHTML = `
    <div class="cs-card">
      <div class="cs-k">${escapeHtml(t("commAll"))}</div>
      <div class="cs-v">${comm.count} <span style="font-size:12px;color:var(--text-muted)">+ ${customPrices.length}</span></div>
      <div class="cs-sub">实时大宗/农副 + 企业自维护报价</div>
    </div>
    <div class="cs-card">
      <div class="cs-k">今日涨跌分布</div>
      <div class="cs-v"><span style="color:var(--red)">▲ ${comm.up_count}</span> <span style="color:var(--green);margin-left:10px">▼ ${comm.down_count}</span></div>
      <div class="cs-sub">平盘 ${comm.flat_count} 种（红涨绿跌）</div>
    </div>
    <div class="cs-card">
      <div class="cs-k">今日领涨商品</div>
      <div class="cs-v" style="color:var(--red);font-size:17px">${tg ? `${escapeHtml(getCommodityName(tg))} +${tg.change_pct}%` : "--"}</div>
      <div class="cs-sub">${tg ? `${tg.price} ${getCommodityUnit(tg)}` : ""}</div>
    </div>
    <div class="cs-card">
      <div class="cs-k">今日领跌商品</div>
      <div class="cs-v" style="color:var(--green);font-size:17px">${tl ? `${escapeHtml(getCommodityName(tl))} ${tl.change_pct}%` : "--"}</div>
      <div class="cs-sub">${tl ? `${tl.price} ${getCommodityUnit(tl)}` : ""}</div>
    </div>`;

  // 3. Filter & Render Full Table
  const filtered = comm.items.filter((c) => {
    if (state.commFilter.startsWith("dir:")) {
      if (c.direction !== state.commFilter.slice(4)) return false;
    } else if (state.commFilter.startsWith("cat:")) {
      if (c.category !== state.commFilter.slice(4)) return false;
    }
    if (state.commQuery) {
      const q = state.commQuery.toLowerCase();
      const hay = `${c.name_zh} ${c.name_en} ${c.name_ru} ${c.name_kk} ${c.symbol} ${c.exchange} ${c.note_zh}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (!filtered.length) {
    tableWrap.innerHTML = '<div class="empty-box">暂无符合筛选条件的商品价格</div>';
  } else {
    tableWrap.innerHTML = `
      <table class="comm-table">
        <thead>
          <tr>
            <th>${escapeHtml(t("commThDir"))}</th>
            <th>${escapeHtml(t("commThName"))}</th>
            <th>${escapeHtml(t("commThPrice"))}</th>
            <th>${escapeHtml(t("commThChg"))}</th>
            <th>${escapeHtml(t("commThConv"))}</th>
            <th>${escapeHtml(t("commThEx"))}</th>
          </tr>
        </thead>
        <tbody>
          ${filtered
            .map((c) => {
              const dirLbl = c.direction === "import" ? t("commDirImport") : t("commDirExport");
              const dirCls = c.direction === "import" ? "pill-blue" : "tag-low";
              const catMap = COMM_CAT_LABELS[c.category] || { zh: c.category };
              const catLbl = catMap[state.lang] || catMap.zh;
              const chgCls = c.change_pct > 0 ? "chg-up" : c.change_pct < 0 ? "chg-down" : "chg-flat";
              const sign = c.change_pct > 0 ? "+" : "";
              const cnyStr = c.price_cny != null ? `¥${Number(c.price_cny).toLocaleString("zh-CN")}` : "--";
              const usdStr = c.price_usd != null ? `$${Number(c.price_usd).toLocaleString("en-US")}` : "--";
              const kztStr = c.price_kzt != null ? `${Number(c.price_kzt).toLocaleString("zh-CN")} ₸` : "--";
              const rangeStr = c.high_price && c.low_price ? `低 ${c.low_price} / 高 ${c.high_price}` : "";
              return `
                <tr>
                  <td style="white-space:nowrap">
                    <span class="status-pill ${dirCls}">${escapeHtml(dirLbl)}</span>
                    <span class="status-pill pill-neutral" style="margin-left:4px">${escapeHtml(catLbl)}</span>
                  </td>
                  <td>
                    <div style="font-weight:700;color:var(--text)">${escapeHtml(getCommodityName(c))} <span style="color:var(--text-dim);font-weight:500">(${escapeHtml(c.symbol)})</span></div>
                    <div class="comm-note">${escapeHtml(c.note_zh || "")}</div>
                  </td>
                  <td style="white-space:nowrap">
                    <div style="font-size:14.5px;font-weight:800;color:var(--text)">${Number(c.price).toLocaleString("zh-CN")} <span style="font-size:11px;font-weight:600;color:var(--text-muted)">${escapeHtml(getCommodityUnit(c))}</span></div>
                    <div class="comm-note">${escapeHtml(rangeStr || c.extra_ton_hint || "")}</div>
                  </td>
                  <td style="white-space:nowrap">
                    <span class="chg-pill ${chgCls}">${sign}${c.change_pct.toFixed(2)}%</span>
                  </td>
                  <td style="white-space:nowrap;font-size:12px">
                    <div><strong>${cnyStr}</strong> · ${usdStr}</div>
                    <div class="comm-note">${kztStr}${c.currency === "USX" ? " (按每吨折算)" : ""}</div>
                  </td>
                  <td style="white-space:nowrap">
                    <div style="font-weight:600;color:var(--text-2)">${escapeHtml(c.exchange)}</div>
                    <div class="comm-note">${escapeHtml(c.quote_date || "")}</div>
                  </td>
                </tr>`;
            })
            .join("")}
        </tbody>
      </table>`;
  }

  renderCustomPrices(customPrices);
}

function renderCustomPrices(items) {
  const box = $("customPriceList");
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty-box">暂无企业自维护口岸报价，可在左侧录入新能源汽车、百货、机电或鲜果日报价</div>';
    return;
  }
  box.innerHTML = items
    .map(
      (cp) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill ${cp.direction === "import" ? "pill-blue" : "tag-low"}">${cp.direction === "import" ? t("commDirImport") : t("commDirExport")}</span>
            <strong style="margin-left:6px;color:var(--text)">${escapeHtml(cp.name)}</strong>
            <span class="status-pill pill-neutral" style="margin-left:6px">${escapeHtml(cp.terms)}</span>
          </div>
          <button class="link-btn" style="color:var(--red)" onclick="deleteCustomPrice(${cp.id})">删除</button>
        </div>
        <div style="font-size:15px;font-weight:800;color:var(--brand);margin:4px 0">${Number(cp.price).toLocaleString("zh-CN")} ${escapeHtml(cp.unit)} (${escapeHtml(cp.currency)})</div>
        <div style="font-size:11.5px;color:var(--text-muted)">${escapeHtml(cp.note || "无备注")} · 更新于 ${escapeHtml(cp.updated_at.slice(5, 16))}</div>
      </div>`
    )
    .join("");
}

document.querySelectorAll("#commFilterPills .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#commFilterPills .seg-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.commFilter = btn.dataset.filter;
    if (state.overview) renderCommodities(state.overview.commodities, state.overview.custom_prices || []);
  });
});

$("commSearchInput").addEventListener("input", (e) => {
  state.commQuery = e.target.value.trim();
  if (state.overview) renderCommodities(state.overview.commodities, state.overview.custom_prices || []);
});

$("customPriceForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("cpName").value.trim();
  const price = parseFloat($("cpPrice").value);
  if (!name || isNaN(price)) return;
  await fetchJSON("/api/custom-prices", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name,
      direction: $("cpDirection").value,
      category: "general",
      price,
      currency: $("cpCurrency").value,
      unit: $("cpUnit").value.trim() || "元/吨",
      terms: $("cpTerms").value.trim() || "DAP 霍尔果斯",
      note: $("cpNote").value.trim(),
    }),
  });
  $("cpName").value = "";
  $("cpPrice").value = "";
  $("cpNote").value = "";
  showToast("报价已添加", `${name} 已保存到本地报价表`);
  loadOverview();
});

window.deleteCustomPrice = async (id) => {
  await fetchJSON(`/api/custom-prices/${id}`, { method: "DELETE" });
  loadOverview();
};

$("btnExportCommCsv").addEventListener("click", () => window.open("/api/export/commodities-csv", "_blank"));

// ---------- Queue Matrix ----------
function renderQueueMatrix(queue) {
  const box = $("queueMatrixContainer");
  if (!queue || !queue.ports || queue.ports.length === 0) {
    box.innerHTML = `<div class="empty-box">${escapeHtml(queue?.error || "Loading CarGoRuqsat...")}</div>`;
    return;
  }

  let bestAltId = null;
  let bestAltSlots = 0;
  queue.ports.forEach((p) => {
    const s = (p.next7_1mrp_total || 0) + (p.next7_100mrp_total || 0);
    if (!p.is_primary && s > bestAltSlots) {
      bestAltSlots = s;
      bestAltId = p.id;
    }
  });

  box.innerHTML = queue.ports
    .map((p, pIdx) => {
      const isRec = p.id === bestAltId && bestAltSlots > 0;
      const cells = (p.days || [])
        .map((d, dIdx) => `<div class="hm-cell lv${d.level}" data-p="${pIdx}" data-d="${dIdx}"></div>`)
        .join("");

      const firstDay = p.days && p.days[0] ? p.days[0].date_cn : "D1";
      const midDay = p.days && p.days[29] ? p.days[29].date_cn : "D30";
      const lastDay = p.days && p.days[p.days.length - 1] ? p.days[p.days.length - 1].date_cn : "D60";

      const pName = state.lang === "ru" || state.lang === "kk" ? p.ru_name : p.cn_name;
      const roleBadge = p.is_primary
        ? '<span class="status-pill pill-blue">主力监测口岸</span>'
        : isRec
          ? '<span class="status-pill tag-low">推荐分流备选</span>'
          : `<span class="status-pill pill-neutral">${escapeHtml(p.region || "中哈口岸")}</span>`;

      return `
        <div class="port-item ${p.is_primary ? "primary" : ""} ${isRec ? "recommended" : ""}">
          <div class="port-head">
            <div class="port-left">
              <span class="port-name">${escapeHtml(pName)}</span>
              ${roleBadge}
              <span class="status-pill tag-${p.status_level}">${escapeHtml(p.status_label)} · ${p.congestion_index}</span>
            </div>
            <div class="port-chips">
              <span class="p-chip">1MRP <strong>${p.today_1mrp}</strong></span>
              <span class="p-chip">100MRP <strong>${p.today_100mrp}</strong></span>
              <span class="p-chip">7D <strong>${p.next7_1mrp_total + p.next7_100mrp_total}</strong></span>
              <span class="p-chip"><strong style="color:var(--brand)">${escapeHtml(p.first_100mrp_date)}</strong></span>
            </div>
          </div>
          <div class="hm-axis">
            <span>${escapeHtml(firstDay)}</span>
            <span>${escapeHtml(midDay)}</span>
            <span>${escapeHtml(lastDay)}</span>
          </div>
          <div class="hm-grid">${cells}</div>
        </div>`;
    })
    .join("");

  const tooltip = $("slotTooltip");
  box.querySelectorAll(".hm-cell").forEach((cell) => {
    cell.addEventListener("mouseenter", (e) => {
      const p = queue.ports[Number(cell.dataset.p)];
      const d = p.days[Number(cell.dataset.d)];
      const lvlMap = { 1: t("lgFull"), 2: t("lgTight"), 3: t("lgMid"), 4: t("lgFree") };
      tooltip.innerHTML = `
        <div style="font-weight:800;margin-bottom:5px;color:var(--brand)">${escapeHtml(p.cn_name)}</div>
        <div style="margin-bottom:3px">${escapeHtml(d.date_cn)} · <strong>${lvlMap[d.level] || ""}</strong></div>
        <div style="margin-bottom:2px">1 MRP: <strong>${d.mrp_1}</strong></div>
        <div>100 MRP: <strong>${d.mrp_100}</strong></div>`;
      tooltip.classList.remove("hidden");
      positionTooltip(e);
    });
    cell.addEventListener("mousemove", positionTooltip);
    cell.addEventListener("mouseleave", () => tooltip.classList.add("hidden"));
  });
}

function positionTooltip(e) {
  const tip = $("slotTooltip");
  tip.style.left = `${Math.min(window.innerWidth - 230, e.clientX + 14)}px`;
  tip.style.top = `${Math.min(window.innerHeight - 130, e.clientY + 14)}px`;
}

// ---------- Weather ----------
function renderWeather(weather) {
  const grid = $("weatherNodesGrid");
  if (!weather || !weather.nodes || weather.nodes.length === 0) {
    grid.innerHTML = `<div class="empty-box">${escapeHtml(weather?.error || "Loading weather...")}</div>`;
    return;
  }

  grid.innerHTML = weather.nodes
    .map((n, idx) => {
      const warnsHtml = (n.warnings || []).length
        ? `<div class="w-warns">${n.warnings.map((w) => `<div>${escapeHtml(w)}</div>`).join("")}</div>`
        : "";
      const fcHtml = (n.forecast || [])
        .map(
          (f) => `
          <div>
            <div>${escapeHtml(f.date)}</div>
            <div style="font-weight:700;color:var(--text-2);margin:2px 0">${escapeHtml(f.desc.slice(0, 2))}</div>
            <div>${Math.round(f.t_min)}°/${Math.round(f.t_max)}°</div>
          </div>`
        )
        .join("");
      return `
        <div class="w-node risk-${n.risk_level}">
          <div class="w-top">
            <div>
              <div class="w-name">#${idx + 1} · ${escapeHtml(n.name)}</div>
              <div class="w-role">${escapeHtml(n.role)}</div>
            </div>
            <span class="status-pill tag-${n.risk_level}">${escapeHtml(n.risk_label)}</span>
          </div>
          <div class="w-main">
            <span class="w-temp">${n.temp_c}°C</span>
            <span class="w-desc">${escapeHtml(n.weather_desc)} · ${n.feels_like_c}°C</span>
          </div>
          <div class="w-chips">
            <span class="w-chip">${t("kpiGust")} ${n.wind_kmh}/${n.gust_kmh} km/h</span>
            <span class="w-chip">${t("kpiVis")} ${n.visibility_km ?? "--"} km</span>
            <span class="w-chip">RH ${n.humidity_pct ?? "--"}%</span>
          </div>
          ${warnsHtml}
          <div class="w-fc">${fcHtml}</div>
        </div>`;
    })
    .join("");
}

// ---------- FX ----------
function renderFX(fx) {
  const wrap = $("fxTableWrap");
  if (!fx || !fx.rates || fx.rates.length === 0) {
    wrap.innerHTML = `<div class="empty-box">${escapeHtml(fx?.error || "Loading FX...")}</div>`;
    return;
  }
  $("fxUpdatedText").textContent = `${fx.source_name || "FX"} · ${fx.source_updated_at || fx.fetched_at}`;
  state.fxRatesMap = { CNY: 1 };
  fx.rates.forEach((r) => {
    state.fxRatesMap[r.code] = r.rate_per_cny;
  });
  recalcFx();

  const hasBoc = Boolean(fx.has_boc);
  wrap.innerHTML = `
    <table class="fx-table">
      <thead>
        <tr>
          <th>币种 / Currency</th>
          <th>1 CNY =</th>
          <th>折合人民币 / CNY</th>
          ${hasBoc ? "<th>中行买入 / 卖出价</th>" : "<th>波动 / Δ%</th>"}
        </tr>
      </thead>
      <tbody>
        ${fx.rates
          .map((r) => {
            const hint = FX_HINTS[r.code] || "";
            const cls = r.change_pct > 0 ? "fx-up" : r.change_pct < 0 ? "fx-down" : "";
            const sign = r.change_pct > 0 ? "+" : "";
            const bocCell =
              r.boc_buy && r.boc_sell
                ? `<td><span style="color:var(--green);font-weight:700">${r.boc_buy}</span> / <span style="color:var(--red);font-weight:700">${r.boc_sell}</span></td>`
                : `<td style="color:var(--text-dim)">${escapeHtml(r.provider || "Mid")}</td>`;
            return `
              <tr>
                <td>
                  <strong>${escapeHtml(r.code)}</strong>
                  <span style="color:var(--text-muted)">${escapeHtml(r.name)}</span>
                  ${state.lang === "zh" && hint ? `<span class="fx-hint">${hint}</span>` : ""}
                </td>
                <td><strong>${r.rate_per_cny.toFixed(4)}</strong> ${escapeHtml(r.code)}</td>
                <td>${r.unit} ${escapeHtml(r.code)} = <strong>${r.cny_per_unit.toFixed(4)}</strong> CNY</td>
                ${hasBoc ? bocCell : `<td class="${cls}">${sign}${r.change_pct.toFixed(3)}%</td>`}
              </tr>`;
          })
          .join("")}
      </tbody>
    </table>`;
}

function recalcFx() {
  const amt = parseFloat($("fxAmount").value) || 0;
  const from = $("fxFrom").value;
  const to = $("fxTo").value;
  const rFrom = state.fxRatesMap[from];
  const rTo = state.fxRatesMap[to];
  if (!rFrom || !rTo) {
    $("fxResult").textContent = "= --";
    return;
  }
  const out = (amt / rFrom) * rTo;
  $("fxResult").textContent = `= ${out.toLocaleString("zh-CN", { maximumFractionDigits: 2 })} ${to}`;
}
["fxAmount", "fxFrom", "fxTo"].forEach((id) => $(id).addEventListener("input", recalcFx));

// ---------- Alerts, Milestones, News, Notes, Settings ----------
function renderAlertItems(alerts, limit) {
  const list = limit ? alerts.slice(0, limit) : alerts;
  if (!list.length) return '<div class="empty-box">暂无异常预警</div>';
  return list
    .map((a) => {
      const catTag = ALERT_CAT_LABELS[a.category] || "系统提醒";
      return `
        <div class="alert-item sev-${a.severity}">
          <div class="alert-head">
            <span>
              <span class="status-pill tag-${a.severity}" style="margin-right:6px">${catTag}</span>
              ${a.is_read ? "" : "● "}${escapeHtml(a.title)}
            </span>
            <span class="alert-time">${escapeHtml(a.created_at.slice(5, 16))}</span>
          </div>
          <div class="alert-body">
            ${escapeHtml(a.message)}
            ${a.link ? ` <a href="${escapeHtml(a.link)}" target="_blank" rel="noopener" style="color:var(--brand);margin-left:6px;font-weight:700">↗</a>` : ""}
          </div>
        </div>`;
    })
    .join("");
}

function renderAlerts(alerts) {
  $("overviewAlerts").innerHTML = renderAlertItems(alerts, 6);
  $("fullAlertsList").innerHTML = renderAlertItems(alerts, 50);
}

function renderMilestones(items) {
  const box = $("milestonesBox");
  if (!items.length) {
    box.innerHTML = '<div class="empty-box">等待采集后自动提取班列/过货数据</div>';
    return;
  }
  box.innerHTML = items
    .map((m) => {
      const kind = m.metric.includes("列") ? "班列" : m.metric.includes("吨") ? "货量" : m.metric.includes("辆") ? "车辆" : "外贸";
      return `
        <a class="ms-item" href="${escapeHtml(m.url)}" target="_blank" rel="noopener">
          <div class="ms-top">
            <span class="ms-val">${escapeHtml(m.metric)}</span>
            <span class="status-pill pill-blue">${kind}</span>
          </div>
          <div class="ms-title">${escapeHtml(m.title)}</div>
          <div class="ms-meta">${escapeHtml(m.source)} · ${escapeHtml(m.published_at)}</div>
        </a>`;
    })
    .join("");
}

function renderNewsCards(items) {
  if (!items.length) return '<div class="empty-box">暂无匹配的物流资讯</div>';
  return items
    .map((it) => {
      const catLabel = CAT_LABELS[it.category] || it.category;
      const tagsHtml = (it.tags || []).map((tTag) => `<span class="tag-mini">${escapeHtml(tTag)}</span>`).join("");
      const kwHtml = (it.matched_keywords || []).map((k) => `<span class="tag-kw">${escapeHtml(k)}</span>`).join("");
      const sumHtml = it.summary ? `<div class="news-summary">${escapeHtml(it.summary)}</div>` : "";
      return `
        <a class="news-card ${it.is_important ? "important" : ""}" href="${escapeHtml(it.url)}" target="_blank" rel="noopener">
          <div class="news-title">${escapeHtml(it.title)}</div>
          ${sumHtml}
          <div class="news-meta">
            <span class="status-pill pill-neutral">${escapeHtml(catLabel)}</span>
            <span class="news-src">${escapeHtml(it.source)}</span>
            <span>· ${escapeHtml(it.published_at.slice(0, 16))}</span>
            ${tagsHtml}
            ${kwHtml}
          </div>
        </a>`;
    })
    .join("");
}

function renderOverviewNews(items) {
  $("overviewNewsList").innerHTML = renderNewsCards(items.slice(0, 8));
}

async function loadFilteredNews() {
  const isImp = state.newsCategory === "important";
  const cat = isImp ? "all" : state.newsCategory;
  const q = encodeURIComponent(state.newsQuery);
  try {
    const data = await fetchJSON(`/api/news?category=${cat}&important_only=${isImp}&q=${q}&limit=120`);
    $("fullNewsList").innerHTML = renderNewsCards(data.items || []);
  } catch (err) {
    console.error(err);
  }
}

document.querySelectorAll("#newsCatPills .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#newsCatPills .seg-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.newsCategory = btn.dataset.cat;
    loadFilteredNews();
  });
});

let searchTimer = null;
$("newsSearchInput").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  state.newsQuery = e.target.value.trim();
  searchTimer = setTimeout(loadFilteredNews, 220);
});

function renderNotes(notes) {
  const box = $("notesList");
  if (!notes.length) {
    box.innerHTML = '<div class="empty-box">暂无现场台账记录</div>';
    return;
  }
  box.innerHTML = notes
    .map(
      (n) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill pill-blue">${escapeHtml(n.tag)}</span>
            <strong style="margin-left:6px;color:var(--text)">${escapeHtml(n.author)}</strong>
            <span style="margin-left:6px">${escapeHtml(n.created_at)}</span>
          </div>
          <button class="link-btn" style="color:var(--red)" onclick="deleteNote(${n.id})">删除</button>
        </div>
        <div class="note-body">${escapeHtml(n.content)}</div>
      </div>`
    )
    .join("");
}

$("noteForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const content = $("noteContent").value.trim();
  if (!content) return;
  await fetchJSON("/api/notes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tag: $("noteTag").value,
      author: $("noteAuthor").value.trim() || "一线调度",
      content,
    }),
  });
  $("noteContent").value = "";
  showToast("已保存台账", "现场情报已写入本地数据库");
  loadOverview();
});

window.deleteNote = async (id) => {
  await fetchJSON(`/api/notes/${id}`, { method: "DELETE" });
  loadOverview();
};

function renderSettings(s) {
  $("setPollInterval").value = s.poll_interval_minutes ?? 10;
  $("setFxThreshold").value = s.fx_alert_threshold_pct ?? 1.0;
  $("setCommThreshold").value = s.commodity_alert_threshold_pct ?? 3.0;
  $("setDesktopNotify").checked = s.desktop_notifications !== false;
  $("setSound").checked = s.sound_enabled !== false;
  $("setMinToTray").checked = s.minimize_to_tray !== false;
  $("setAlertSlot").checked = s.alert_on_slot_release !== false;
  $("setAlertWeather").checked = s.alert_on_weather_risk !== false;
  $("setAlertKeyword").checked = s.alert_on_keyword_hit !== false;
  $("setKeywords").value = (s.alert_keywords || []).join(", ");
  $("setCustomRss").value = (s.custom_rss_urls || []).join("\n");
  if ($("setRetentionDays")) $("setRetentionDays").value = s.db_retention_days ?? 90;
}

// ---------- WeChat Official Account & Mini Program Panel (CN Edition) ----------
function renderWechatSettings(s, articles) {
  if (state.editionCode !== "cn") return;
  $("wxPushEnabled").checked = Boolean(s.wechat_push_enabled);
  if ($("wxDailyEnabled")) $("wxDailyEnabled").checked = Boolean(s.wechat_daily_schedule_enabled);
  if ($("wxDailyTimes")) {
    const times = Array.isArray(s.wechat_daily_times) ? s.wechat_daily_times : ["08:30", "17:30"];
    $("wxDailyTimes").value = times.join(", ");
  }
  $("wxPushplusToken").value = s.wechat_pushplus_token || "";
  $("wxWxpToken").value = s.wechat_wxpusher_token || "";
  $("wxWxpUid").value = s.wechat_wxpusher_uid || "";
  $("wxServerchanKey").value = s.wechat_serverchan_key || "";
  $("wxWecomWebhook").value = s.wechat_wecom_webhook || "";
  $("wxMpAppid").value = s.wechat_mp_appid || "";
  $("wxMpSecret").value = s.wechat_mp_appsecret || "";
  $("wxMpTemplateId").value = s.wechat_mp_template_id || "";
  $("wxMpOpenid").value = s.wechat_mp_openid || "";
  $("wxWatchedAccounts").value = (s.wechat_watched_accounts || []).join(", ");
  $("wxMpApiKey").value = s.miniprogram_api_key || "";
  renderWechatArticles(articles || []);
}

function renderWechatArticles(items) {
  const box = $("wxArticlesList");
  if (!box) return;
  if (!items.length) {
    box.innerHTML = '<div class="empty-box">暂无已归档的微信公众号文章，可在左侧粘贴链接抓取或点击“立即检索”</div>';
    return;
  }
  box.innerHTML = items
    .map(
      (a) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill tag-low">${escapeHtml(a.account_name)}</span>
            <span style="margin-left:6px">${escapeHtml((a.published_at || "").slice(0, 16))}</span>
          </div>
          <button class="link-btn" style="color:var(--red)" onclick="deleteWxArticle(${a.id})">删除</button>
        </div>
        <a href="${escapeHtml(a.url)}" target="_blank" rel="noopener" style="display:block;font-weight:700;color:var(--text);text-decoration:none;margin-top:4px">${escapeHtml(a.title)} ↗</a>
        ${a.summary ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:3px">${escapeHtml(a.summary)}</div>` : ""}
      </div>`
    )
    .join("");
}

async function loadWechatStatus() {
  if (state.editionCode !== "cn") return;
  try {
    const d = await fetchJSON("/api/wechat/status");
    $("wxMobileQr").src = d.mobile_qr;
    $("wxMobileUrl").textContent = d.mobile_url;
    $("wxMobileUrl").href = d.mobile_url;
    $("wxMpApiUrl").textContent = d.miniprogram_api_url;
    $("wxMpDir").textContent = d.miniprogram_project_dir;
    $("wxOfficialMpList").innerHTML = (d.official_miniprograms || [])
      .map(
        (m) => `
        <div class="note-item">
          <div class="note-top">
            <strong style="color:var(--text);font-size:13.5px">${escapeHtml(m.name)}</strong>
            <span class="status-pill pill-blue">微信搜一搜：${escapeHtml(m.search_kw)}</span>
          </div>
          <div style="font-size:11.5px;color:var(--text-muted);margin-top:3px">${escapeHtml(m.org)} · ${escapeHtml(m.use)}</div>
        </div>`
      )
      .join("");
    renderWechatArticles(d.articles || []);
  } catch (err) {
    console.error("Failed to load wechat status:", err);
  }
}

$("btnSaveMpKey").addEventListener("click", async () => {
  await fetchJSON("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ miniprogram_api_key: $("wxMpApiKey").value.trim() }),
  });
  showToast("已保存密钥", "微信小程序 API 访问密钥已更新");
});

$("wxPushForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const dailyTimes = ($("wxDailyTimes")?.value || "08:30, 17:30")
    .split(/[,，\s]+/)
    .map((x) => x.trim())
    .filter((x) => /^\d{1,2}:\d{2}$/.test(x));
  await fetchJSON("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      wechat_push_enabled: $("wxPushEnabled").checked,
      wechat_daily_schedule_enabled: Boolean($("wxDailyEnabled")?.checked),
      wechat_daily_times: dailyTimes.length ? dailyTimes : ["08:30", "17:30"],
      wechat_pushplus_token: $("wxPushplusToken").value.trim(),
      wechat_wxpusher_token: $("wxWxpToken").value.trim(),
      wechat_wxpusher_uid: $("wxWxpUid").value.trim(),
      wechat_serverchan_key: $("wxServerchanKey").value.trim(),
      wechat_wecom_webhook: $("wxWecomWebhook").value.trim(),
      wechat_mp_appid: $("wxMpAppid").value.trim(),
      wechat_mp_appsecret: $("wxMpSecret").value.trim(),
      wechat_mp_template_id: $("wxMpTemplateId").value.trim(),
      wechat_mp_openid: $("wxMpOpenid").value.trim(),
    }),
  });
  showToast("已保存微信推送配置", $("wxDailyEnabled")?.checked ? `定时日报已开启（${(dailyTimes.length ? dailyTimes : ["08:30", "17:30"]).join(" / ")}）` : "现在可点击右上角发送测试消息验证连通性");
});

async function triggerWxPush(mode) {
  const res = await fetchJSON("/api/wechat/push", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode }),
  });
  if (res.ok) {
    const okChs = (res.results || []).filter((x) => x.ok).map((x) => x.channel).join("、");
    showToast("微信推送成功", `已成功送达：${okChs}`);
  } else {
    showToast("推送未完成", res.message || (res.results || []).map((x) => `${x.channel}:${x.detail}`).join("；"), "high");
  }
}
$("btnWxTestPush").addEventListener("click", () => triggerWxPush("test"));
$("btnWxPushBrief").addEventListener("click", () => triggerWxPush("brief"));

$("wxArticleImportForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const url = $("wxArticleUrl").value.trim();
  if (!url) return;
  try {
    const resp = await fetch("/api/wechat/articles/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const res = await resp.json();
    if (res.ok) {
      $("wxArticleUrl").value = "";
      showToast("抓取成功", `已归档【${res.article.account_name}】${res.article.title}`);
      loadWechatStatus();
    } else {
      showToast("抓取提示", res.error || "请改用下方「快速手动粘贴归档」", "high");
    }
  } catch (err) {
    showToast("抓取失败", "网络异常，请改用下方「快速手动粘贴归档」", "high");
  }
});

$("wxArticleManualForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const title = $("wxManTitle").value.trim();
  if (!title) return;
  const res = await fetchJSON("/api/wechat/articles/manual", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      account_name: $("wxManAcc").value.trim() || "微信公众号",
      title,
      summary: $("wxManSummary").value.trim(),
    }),
  });
  if (res.ok) {
    $("wxManTitle").value = "";
    $("wxManSummary").value = "";
    showToast("归档成功", `已保存【${res.article.account_name}】${res.article.title}`);
    loadWechatStatus();
  }
});

$("wxWatchedForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const list = $("wxWatchedAccounts").value.split(/[,，\n]+/).map((x) => x.trim()).filter(Boolean);
  await fetchJSON("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ wechat_watched_accounts: list }),
  });
  showToast("已更新监测名单", `当前共监测 ${list.length} 个霍尔果斯重点微信公众号`);
});

$("btnWxRefreshWatched").addEventListener("click", async () => {
  showToast("开始检索", "正在抓取重点微信公众号最新公开动态...");
  const res = await fetchJSON("/api/wechat/articles/refresh", { method: "POST" });
  showToast("检索完成", `已同步 ${res.count || 0} 条公众号公开动态`);
  renderWechatArticles(res.articles || []);
});

window.deleteWxArticle = async (id) => {
  await fetchJSON(`/api/wechat/articles/${id}`, { method: "DELETE" });
  loadWechatStatus();
};

function renderFeedHealth(ov) {
  const list = $("feedHealthList");
  const rows = [
    {
      name: "哈萨克斯坦 CarGoRuqsat 电子排队系统",
      status: ov.queue?.status === "ok" ? "ok" : "error",
      detail: ov.queue?.status === "ok" ? `${ov.queue.ports?.length || 0} 个中哈口岸 × 60天排号` : ov.queue?.error || "等待采集",
    },
    {
      name: "霍尔果斯铁路口岸 · 中欧（中亚）班列监测",
      status: ov.railway?.status === "ok" ? "ok" : "error",
      detail: ov.railway?.status === "ok" ? `累计 ${ov.railway.kpis?.ytd_label} · ${ov.railway.kpis?.routes_count} 条线路 · ${ov.railway.bulletins?.length || 0} 条专项动态` : ov.railway?.error || "等待采集",
    },
    {
      name: "进出口大宗与农副商品实时价格源",
      status: ov.commodities?.status === "ok" ? "ok" : "error",
      detail: ov.commodities?.status === "ok" ? `${ov.commodities.count || 0} 种重点商品实时行情` : ov.commodities?.error || "等待采集",
    },
    {
      name: "Open-Meteo 中哈走廊气象预报",
      status: ov.weather?.status === "ok" ? "ok" : "error",
      detail: ov.weather?.status === "ok" ? `${ov.weather.nodes?.length || 0} 个物流节点` : ov.weather?.error || "等待采集",
    },
    {
      name: ov.fx?.source_name || "跨境结算汇率源",
      status: ov.fx?.status === "ok" ? "ok" : "error",
      detail: ov.fx?.status === "ok" ? `${ov.fx.rates?.length || 0} 个结算币种` : ov.fx?.error || "等待采集",
    },
    ...(ov.runtime?.feed_statuses || []).map((f) => ({
      name: f.name,
      status: f.status,
      detail: f.status === "ok" ? `成功获取 ${f.count} 条资讯` : f.error || "连接异常",
    })),
  ];

  list.innerHTML = rows
    .map(
      (r) => `
      <div class="health-row">
        <div>
          <div style="font-weight:700;color:var(--text)">${escapeHtml(r.name)}</div>
          <div style="font-size:11.5px;color:var(--text-muted)">${escapeHtml(r.detail)}</div>
        </div>
        <span class="status-pill ${r.status === "ok" ? "tag-low" : "tag-critical"}">
          ${r.status === "ok" ? "连通正常" : "异常"}
        </span>
      </div>`
    )
    .join("");
}

$("settingsForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const kws = $("setKeywords").value.split(/[,，\n]+/).map((x) => x.trim()).filter(Boolean);
  const rss = $("setCustomRss").value.split(/\n+/).map((x) => x.trim()).filter((x) => x.startsWith("http"));
  await fetchJSON("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      poll_interval_minutes: Math.max(2, Math.min(120, Number($("setPollInterval").value) || 10)),
      fx_alert_threshold_pct: Math.max(0.1, Number($("setFxThreshold").value) || 1.0),
      commodity_alert_threshold_pct: Math.max(0.5, Number($("setCommThreshold").value) || 3.0),
      desktop_notifications: $("setDesktopNotify").checked,
      sound_enabled: $("setSound").checked,
      minimize_to_tray: $("setMinToTray").checked,
      alert_on_slot_release: $("setAlertSlot").checked,
      alert_on_weather_risk: $("setAlertWeather").checked,
      alert_on_keyword_hit: $("setAlertKeyword").checked,
      alert_keywords: kws,
      custom_rss_urls: rss,
      db_retention_days: Math.max(7, Math.min(365, Number($("setRetentionDays")?.value) || 90)),
    }),
  });
  showToast("设置已保存", "监测频率与预警规则已生效");
  loadOverview();
});

// ---------- v1.6.0: Historical SVG Trend Charts ----------
const trendState = { data: null, active: "queue", commSym: "CU" };

async function loadTrends() {
  try {
    const data = await fetchJSON("/api/trends?limit=48");
    trendState.data = data;
    const sel = $("trendCommSelect");
    if (sel && Array.isArray(data.commodity_catalog) && data.commodity_catalog.length) {
      const prev = sel.value || trendState.commSym;
      sel.innerHTML = data.commodity_catalog
        .map((c) => `<option value="${escapeHtml(c.symbol)}">${escapeHtml(c.name_zh)} (${escapeHtml(c.unit_zh)})</option>`)
        .join("");
      if (data.commodity_catalog.some((c) => c.symbol === prev)) {
        sel.value = prev;
        trendState.commSym = prev;
      } else {
        trendState.commSym = data.commodity_catalog[0].symbol;
        sel.value = trendState.commSym;
      }
    }
    renderActiveTrendChart();
  } catch (err) {
    console.error("Failed to load trends:", err);
  }
}

function renderSvgLineChart(points, seriesDefs, unitSuffix = "") {
  const wrap = $("trendChartWrap");
  if (!wrap) return;
  if (!points || !points.length) {
    wrap.innerHTML = '<div class="empty-box">正在积累历史数据点，每次自动或手动刷新后将自动绘制走势曲线...</div>';
    return;
  }
  const W = 900, H = 220, padL = 54, padR = 26, padT = 22, padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const allVals = [];
  seriesDefs.forEach((s) => {
    points.forEach((pt) => {
      const v = Number(pt[s.key]);
      if (Number.isFinite(v)) allVals.push(v);
    });
  });
  if (!allVals.length) {
    wrap.innerHTML = '<div class="empty-box">暂无有效历史数值</div>';
    return;
  }
  let minV = Math.min(...allVals);
  let maxV = Math.max(...allVals);
  if (maxV - minV < 0.0001) {
    const pad = Math.max(1, Math.abs(maxV) * 0.05);
    minV -= pad;
    maxV += pad;
  } else {
    const span = maxV - minV;
    minV -= span * 0.12;
    maxV += span * 0.12;
  }
  const xFor = (i) => (points.length === 1 ? padL + plotW / 2 : padL + (i / (points.length - 1)) * plotW);
  const yFor = (v) => padT + plotH - ((v - minV) / (maxV - minV)) * plotH;

  let gridSvg = "";
  for (let g = 0; g <= 3; g++) {
    const frac = g / 3;
    const val = maxV - frac * (maxV - minV);
    const y = padT + frac * plotH;
    const lbl = Math.abs(val) >= 100 ? val.toFixed(0) : val.toFixed(2);
    gridSvg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="3,4" stroke-width="1"/>`;
    gridSvg += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="var(--text-muted)">${lbl}</text>`;
  }

  let xSvg = "";
  const step = Math.max(1, Math.floor((points.length - 1) / 5));
  for (let i = 0; i < points.length; i += step) {
    const x = xFor(i);
    xSvg += `<text x="${x.toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--text-muted)">${escapeHtml(points[i].label || "")}</text>`;
  }
  if ((points.length - 1) % step !== 0 && points.length > 1) {
    const last = points.length - 1;
    xSvg += `<text x="${xFor(last).toFixed(1)}" y="${H - 8}" text-anchor="end" font-size="10.5" fill="var(--text-muted)">${escapeHtml(points[last].label || "")}</text>`;
  }

  let seriesSvg = "";
  seriesDefs.forEach((s) => {
    const coords = [];
    points.forEach((pt, idx) => {
      const v = Number(pt[s.key]);
      if (Number.isFinite(v)) coords.push({ x: xFor(idx), y: yFor(v), v, label: pt.label || pt.at });
    });
    if (!coords.length) return;
    if (coords.length > 1) {
      const dPath = coords.map((c, idx) => `${idx === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
      if (s.fill) {
        const areaD = `${dPath} L${coords[coords.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${coords[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`;
        seriesSvg += `<path d="${areaD}" fill="${s.color}" opacity="0.10"/>`;
      }
      seriesSvg += `<path d="${dPath}" fill="none" stroke="${s.color}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>`;
    }
    coords.forEach((c, idx) => {
      const isLast = idx === coords.length - 1;
      const r = isLast ? 5 : 3.2;
      seriesSvg += `<circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="${r}" fill="${s.color}" stroke="#ffffff" stroke-width="1.5"><title>${escapeHtml(s.name)} (${escapeHtml(c.label)}): ${c.v}${unitSuffix}</title></circle>`;
      if (isLast) {
        seriesSvg += `<text x="${Math.min(W - 8, c.x + 8).toFixed(1)}" y="${Math.max(16, c.y - 6).toFixed(1)}" text-anchor="${c.x > W - 95 ? "end" : "start"}" font-size="11.5" font-weight="700" fill="${s.color}">${c.v}${unitSuffix}</text>`;
      }
    });
  });

  wrap.innerHTML = `<svg class="trend-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${gridSvg}${xSvg}${seriesSvg}</svg>`;
}

function renderActiveTrendChart() {
  const d = trendState.data;
  const bar = $("trendSummaryBar");
  const commSel = $("trendCommSelect");
  if (!d) return;
  if (commSel) commSel.classList.toggle("hidden", trendState.active !== "comm");

  if (trendState.active === "queue") {
    const pts = d.queue || [];
    renderSvgLineChart(
      pts,
      [
        { key: "khorgos_congestion", name: "霍尔果斯拥堵度", color: "#d92d20", fill: true },
        { key: "best_alt_congestion", name: "最优备选口岸拥堵度", color: "#0f8a5f", fill: false },
      ],
      "/100"
    );
    const last = pts[pts.length - 1];
    if (bar) {
      bar.innerHTML = last
        ? `<span><strong style="color:#d92d20">● 霍尔果斯拥堵度：</strong>${last.khorgos_congestion}/100</span><span><strong style="color:#0f8a5f">● 最优备选（${escapeHtml(last.best_alt_name || "--")}）：</strong>${last.best_alt_congestion ?? "--"}/100</span><span><strong>累计记录点：</strong>${pts.length} 次采集</span>`
        : "<span>等待首次排号快照入库...</span>";
    }
  } else if (trendState.active === "fx") {
    const pts = d.fx || [];
    renderSvgLineChart(pts, [{ key: "kzt", name: "1人民币兑坚戈(KZT)", color: "#165dff", fill: true }], " ₸");
    const last = pts[pts.length - 1];
    if (bar) {
      bar.innerHTML = last
        ? `<span><strong style="color:#165dff">● 1元人民币兑坚戈：</strong>${last.kzt ?? "--"} ₸</span><span><strong>1美元兑人民币：</strong>${last.usd_cny ?? "--"} 元</span><span><strong>1欧元兑人民币：</strong>${last.eur_cny ?? "--"} 元</span><span><strong>累计记录点：</strong>${pts.length} 次</span>`
        : "<span>等待首次汇率快照入库...</span>";
    }
  } else {
    const sym = trendState.commSym;
    const pts = (d.commodities && d.commodities[sym]) || [];
    const meta = (d.commodity_catalog || []).find((c) => c.symbol === sym) || { name_zh: sym, unit_zh: "" };
    renderSvgLineChart(pts, [{ key: "price", name: meta.name_zh, color: "#d97706", fill: true }], ` ${meta.unit_zh}`);
    const last = pts[pts.length - 1];
    if (bar) {
      bar.innerHTML = last
        ? `<span><strong style="color:#d97706">● ${escapeHtml(meta.name_zh)}最新价：</strong>${last.price} ${escapeHtml(meta.unit_zh)}</span><span><strong>当日涨跌：</strong>${last.change_pct > 0 ? "+" : ""}${last.change_pct}%</span><span><strong>历史记录点：</strong>${pts.length} 次</span>`
        : "<span>等待该商品历史快照入库...</span>";
    }
  }
}

document.querySelectorAll("#trendTabs .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#trendTabs .seg-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    trendState.active = btn.dataset.trend;
    renderActiveTrendChart();
  });
});
if ($("trendCommSelect")) {
  $("trendCommSelect").addEventListener("change", (e) => {
    trendState.commSym = e.target.value;
    renderActiveTrendChart();
  });
}

// ---------- v1.6.0: CN-KZ Holidays & Border Closure Countdown ----------
function renderHolidays(hData) {
  const banner = $("holidayBanner");
  const listEl = $("holidayCalendarList");
  if (!hData) return;

  if (banner && hData.banner) {
    const b = hData.banner;
    banner.className = `holiday-banner hb-${b.level || "blue"}`;
    banner.innerHTML = `
      <div>
        <div style="font-weight:800;">${escapeHtml(b.title)}</div>
        <div style="font-size:12px;opacity:0.9;margin-top:2px;">${escapeHtml(b.advice)}</div>
      </div>
      <button class="btn btn-outline btn-sm" onclick="switchTab('planner')" style="white-space:nowrap;">查看全年节假日日历 →</button>
    `;
  }

  if (listEl) {
    const items = hData.upcoming || [];
    if (!items.length) {
      listEl.innerHTML = '<div class="empty-box">暂无近期节假日记录</div>';
      return;
    }
    listEl.innerHTML = items
      .map((h) => {
        const pillCls = h.status === "ongoing" || h.status === "urgent" ? "tag-critical" : h.impact === "closed" ? "tag-high" : "pill-blue";
        const cdTxt = h.is_ongoing ? "正在假期中" : `还有 ${h.days_until} 天`;
        return `
          <div class="note-item">
            <div class="note-top">
              <div>
                <strong style="color:var(--text);font-size:13.5px;">${escapeHtml(h.name)}</strong>
                <span class="status-pill ${pillCls}" style="margin-left:6px;">${escapeHtml(h.side)} · ${cdTxt}</span>
              </div>
              <span style="font-size:12px;color:var(--text-muted);">${escapeHtml(h.date)}${h.end !== h.date ? " ~ " + escapeHtml(h.end) : ""}</span>
            </div>
            <div class="note-body" style="font-size:12px;color:var(--text-muted);margin-top:4px;">${escapeHtml(h.advice)}</div>
          </div>`;
      })
      .join("");
  }
}

// ---------- v1.6.0: Road vs Rail Live Cost & Transit Planner ----------
async function runLogisticsCompare() {
  const grid = $("plannerGrid");
  const banner = $("plannerBanner");
  if (!grid) return;
  try {
    const res = await fetchJSON("/api/tools/compare-logistics", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        dest_key: $("plDest")?.value || "almaty",
        cargo_type: $("plCargoType")?.value || "40hq",
        weight_tons: Number($("plWeight")?.value) || 20,
        cargo_value_cny: Number($("plValue")?.value) || 300000,
      }),
    });
    if (banner) {
      banner.classList.remove("hidden");
      banner.textContent = `${res.recommended_reason}（${res.weather_note}；参考汇率 1美元=${res.fx_ref.usd_cny}元，1元=${res.fx_ref.kzt_per_cny}坚戈）`;
    }
    grid.innerHTML = (res.plans || [])
      .map(
        (p) => `
        <div class="plan-card ${p.recommended ? "recommended" : ""}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <strong style="font-size:15px;color:var(--text);">${escapeHtml(p.title)}</strong>
            <span class="status-pill ${p.recommended ? "pill-blue" : "pill-neutral"}">${p.recommended ? "★ 智能推荐" : escapeHtml(p.badge)}</span>
          </div>
          <div class="plan-kpi-row">
            <div>
              <div class="plan-kpi-lbl">预估全程总耗时</div>
              <div class="plan-kpi-val" style="color:var(--brand);">${p.total_days} <span style="font-size:12px;font-weight:500;">天</span></div>
            </div>
            <div>
              <div class="plan-kpi-lbl">估算总费用（含参考险）</div>
              <div class="plan-kpi-val" style="color:#0f8a5f;">¥${Number(p.total_cny).toLocaleString("zh-CN")}</div>
            </div>
          </div>
          <div style="font-size:12px;color:var(--text-muted);">
            折合：<strong>$${Number(p.total_usd).toLocaleString("en-US")}</strong> ｜ <strong>${Number(p.total_kzt).toLocaleString("zh-CN")} ₸</strong>
          </div>
          <ul class="plan-bullets">
            ${(p.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("")}
          </ul>
          <div style="font-size:11.5px;padding-top:6px;border-top:1px solid var(--border);color:var(--text-muted);">
            风险评估：<strong>${escapeHtml(p.risk)}</strong>
          </div>
        </div>`
      )
      .join("");
  } catch (err) {
    grid.innerHTML = '<div class="empty-box">测算失败，请先刷新获取最新口岸排号与汇率数据</div>';
  }
}
if ($("plannerForm")) {
  $("plannerForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runLogisticsCompare();
  });
}

// ---------- v1.6.0: ISO 6346 Container Number Validator ----------
async function checkIsoContainer(val, targetEl, isInlineHint = false) {
  if (!targetEl) return;
  const trimmed = (val || "").trim();
  if (!trimmed) {
    targetEl.textContent = isInlineHint ? "" : "输入任意 11 位集装箱号即可自动验算末位校验码。";
    targetEl.className = isInlineHint ? "iso-hint" : "iso-result-box";
    return;
  }
  try {
    const res = await fetchJSON(`/api/tools/validate-container?no=${encodeURIComponent(trimmed)}`);
    targetEl.textContent = res.message;
    targetEl.className = `${isInlineHint ? "iso-hint" : "iso-result-box"} ${res.valid ? "ok" : "bad"}`;
  } catch (_) {}
}
if ($("rsContainer")) {
  $("rsContainer").addEventListener("input", (e) => {
    const v = e.target.value.replace(/[^A-Za-z0-9]/g, "");
    if (v.length >= 10) checkIsoContainer(v, $("rsContainerHint"), true);
    else if ($("rsContainerHint")) {
      $("rsContainerHint").textContent = "";
      $("rsContainerHint").className = "iso-hint";
    }
  });
}
if ($("btnIsoCheck")) {
  $("btnIsoCheck").addEventListener("click", () => checkIsoContainer($("isoCheckInput")?.value, $("isoCheckBox"), false));
}
if ($("isoCheckInput")) {
  $("isoCheckInput").addEventListener("input", (e) => {
    const v = e.target.value.replace(/[^A-Za-z0-9]/g, "");
    if (v.length >= 11) checkIsoContainer(v, $("isoCheckBox"), false);
  });
}

// ---------- v1.6.0: Windows Autostart, DB Pruning & Full ZIP Bundle Export ----------
function renderDbStats(stats) {
  const el = $("dbStatsText");
  if (!el || !stats) return;
  const c = stats.counts || {};
  el.textContent = `当前本地数据库占用 ${stats.db_size_kb} KB ｜ 排号快照 ${c.queue_snapshots || 0} 条 · 汇率快照 ${c.fx_snapshots || 0} 条 · 商品快照 ${c.commodity_snapshots || 0} 条 · 资讯 ${c.news_items || 0} 条 · 班列台账 ${c.rail_shipments || 0} 条`;
}

async function loadSystemStatus() {
  try {
    const d = await fetchJSON("/api/system/autostart");
    if ($("setAutostart")) $("setAutostart").checked = Boolean(d.enabled);
    renderDbStats(d.db_stats);
  } catch (_) {}
}
if ($("setAutostart")) {
  $("setAutostart").addEventListener("change", async (e) => {
    const res = await fetchJSON("/api/system/autostart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: e.target.checked }),
    });
    e.target.checked = Boolean(res.enabled);
    showToast(res.ok ? "开机自启已更新" : "设置提示", res.message, res.ok ? "info" : "high");
  });
}
if ($("btnPruneDb")) {
  $("btnPruneDb").addEventListener("click", async () => {
    const days = Math.max(7, Math.min(365, Number($("setRetentionDays")?.value) || 90));
    const res = await fetchJSON("/api/system/prune", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ retention_days: days }),
    });
    renderDbStats(res.stats);
    const totalDel = Object.values(res.deleted || {}).reduce((a, b) => a + b, 0);
    showToast("数据库清理完成", `已按保留 ${days} 天策略清理 ${totalDel} 条过期记录，当前体积 ${res.stats?.db_size_kb || "--"} KB`);
  });
}
function triggerZipExport() {
  window.open("/api/export/bundle.zip", "_blank");
  showToast("正在导出全量分析数据包", "包含 7 张 Excel CSV 历史表 + 今日 Markdown 汇总简报 (.zip)");
}
if ($("btnExportZip")) $("btnExportZip").addEventListener("click", triggerZipExport);
if ($("btnExportZipSettings")) $("btnExportZipSettings").addEventListener("click", triggerZipExport);
if ($("btnPrintReport")) {
  $("btnPrintReport").addEventListener("click", () => {
    window.open("/api/export/report-html", "_blank");
    showToast("已打开 A4 汇报打印页", "点击页面右上角「打印 / 另存为 PDF」即可保存高清 PDF 日报");
  });
}

// ---------- v1.7.0: Custom Watch Rules Engine ----------
function refreshWatchTargetOptions() {
  const typeEl = $("wrType");
  const targetEl = $("wrTarget");
  const extraWrap = $("wrExtraWrap");
  const thrEl = $("wrThreshold");
  if (!typeEl || !targetEl) return;
  const tp = typeEl.value;
  if (extraWrap) extraWrap.style.display = tp === "queue_date" ? "" : "none";

  const prevVal = targetEl.value;
  if (tp === "queue_date") {
    const ports = (state.overview?.queue?.ports || [
      { id: "nur_zholy", cn_name: "努尔饶尔 - 霍尔果斯" },
      { id: "dostyk", cn_name: "多斯特克 - 阿拉山口" },
      { id: "bakhty", cn_name: "巴克图 - 巴克图" },
      { id: "kalzhat", cn_name: "卡拉扎特 - 都拉塔" },
      { id: "maykapchagay", cn_name: "迈卡普恰盖 - 吉木乃" },
    ]);
    targetEl.innerHTML = ports.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.cn_name)}</option>`).join("");
    if (thrEl && (!thrEl.dataset.userEdited || tp !== typeEl.dataset.prevType)) thrEl.value = "5";
  } else if (tp === "fx") {
    const opts = [
      ["KZT", "1元人民币兑坚戈 (KZT)"],
      ["USD", "1美元兑人民币 (CNY)"],
      ["EUR", "1欧元兑人民币 (CNY)"],
      ["RUB", "1元人民币兑卢布 (RUB)"],
    ];
    targetEl.innerHTML = opts.map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
    if (thrEl && tp !== typeEl.dataset.prevType) thrEl.value = "70.0";
  } else {
    const comms = state.overview?.commodities?.items || [
      { symbol: "CU", name_zh: "电解铜", unit_zh: "元/吨" },
      { symbol: "LC", name_zh: "碳酸锂", unit_zh: "元/吨" },
      { symbol: "BRENT", name_zh: "布伦特原油", unit_zh: "美元/桶" },
    ];
    targetEl.innerHTML = comms.map((c) => `<option value="${escapeHtml(c.symbol)}">${escapeHtml(c.name_zh)} (${escapeHtml(c.unit_zh || "")})</option>`).join("");
    if (thrEl && tp !== typeEl.dataset.prevType) thrEl.value = comms[0]?.price || "80000";
  }
  if (prevVal && Array.from(targetEl.options).some((o) => o.value === prevVal)) {
    targetEl.value = prevVal;
  }
  typeEl.dataset.prevType = tp;
}
if ($("wrType")) $("wrType").addEventListener("change", refreshWatchTargetOptions);

function formatWatchRuleText(r) {
  const opTxt = r.operator === "<=" ? "≤" : "≥";
  if (r.rule_type === "queue_date") {
    const portMap = {
      nur_zholy: "努尔饶尔-霍尔果斯",
      dostyk: "多斯特克-阿拉山口",
      bakhty: "巴克图-巴克图",
      kalzhat: "卡拉扎特-都拉塔",
      maykapchagay: "迈卡普恰盖-吉木乃",
    };
    const dt = r.extra ? `【${r.extra}】` : "【未来7天合计】";
    return `放号盯盘 · ${portMap[r.target] || r.target} ${dt} 余号 ${opTxt} ${r.threshold} 个`;
  }
  if (r.rule_type === "fx") {
    return `汇率盯盘 · ${r.target} ${opTxt} ${r.threshold}`;
  }
  return `商品盯盘 · ${r.label || r.target} 价格 ${opTxt} ${r.threshold}`;
}

function renderWatchRules(rules) {
  const box = $("watchRulesList");
  if (!box) return;
  if (!rules || !rules.length) {
    box.innerHTML = '<div class="empty-box">暂无自定义盯盘规则，可在上方一键添加放号、汇率或商品目标价提醒</div>';
    return;
  }
  box.innerHTML = rules
    .map(
      (r) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill ${r.enabled ? "tag-low" : "pill-neutral"}">${r.enabled ? "监测中" : "已暂停"}</span>
            <strong style="margin-left:8px;color:var(--text);">${escapeHtml(formatWatchRuleText(r))}</strong>
          </div>
          <div class="btn-group">
            <button class="link-btn" onclick="toggleWatchRule(${r.id}, ${!r.enabled})">${r.enabled ? "暂停" : "启用"}</button>
            <button class="link-btn" style="color:var(--red)" onclick="deleteWatchRule(${r.id})">删除</button>
          </div>
        </div>
        <div style="font-size:11.5px;color:var(--text-muted);margin-top:4px;">
          创建时间：${escapeHtml(r.created_at)}${r.last_triggered_at ? ` ｜ 最近触发：${escapeHtml(r.last_triggered_at)}` : " ｜ 尚未触发"}
        </div>
      </div>`
    )
    .join("");
}

if ($("watchRuleForm")) {
  $("watchRuleForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const tp = $("wrType").value;
    const sel = $("wrTarget");
    const target = sel.value;
    const label = sel.options[sel.selectedIndex]?.textContent || target;
    await fetchJSON("/api/watch-rules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rule_type: tp,
        target,
        operator: $("wrOp").value,
        threshold: Number($("wrThreshold").value),
        extra: tp === "queue_date" ? ($("wrExtra")?.value || "").trim() : "",
        label,
      }),
    });
    if ($("wrExtra")) $("wrExtra").value = "";
    showToast("已添加自定义盯盘规则", "下次刷新或自动轮询命中阈值时将立即弹窗/微信提醒");
    loadOverview();
  });
}

window.toggleWatchRule = async (id, enabled) => {
  await fetchJSON(`/api/watch-rules/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
  loadOverview();
};
window.deleteWatchRule = async (id) => {
  await fetchJSON(`/api/watch-rules/${id}`, { method: "DELETE" });
  loadOverview();
};

// ---------- v1.7.0: Interactive Customs Checklists & HS Code Quick Reference ----------
const customsState = { loaded: false, hsCodes: [], checklists: {}, phrases: [], taxPresets: [], activeCl: "road_general", hsQuery: "", phraseLang: "ru", lastTaxQuote: "" };

async function loadCustomsRef() {
  if (!customsState.loaded) {
    try {
      const d = await fetchJSON("/api/tools/customs-ref");
      customsState.hsCodes = d.hs_codes || [];
      customsState.checklists = d.checklists || {};
      customsState.phrases = d.phrases || [];
      customsState.taxPresets = d.tax_presets || [];
      customsState.loaded = true;
    } catch (err) {
      console.error("Failed to load customs ref:", err);
      return;
    }
  }
  renderCustomsChecklist();
  renderHsCodes();
  renderPhrases();
}

function getChecklistSaved(key) {
  try {
    return JSON.parse(localStorage.getItem(`khorgos_cl_${key}`) || "[]");
  } catch (_) {
    return [];
  }
}

function renderCustomsChecklist() {
  const box = $("checklistItems");
  const prog = $("checklistProgress");
  if (!box) return;
  const cl = customsState.checklists[customsState.activeCl];
  if (!cl) return;
  const saved = new Set(getChecklistSaved(customsState.activeCl));
  const total = cl.items.length;
  const done = cl.items.filter((_, idx) => saved.has(idx)).length;
  if (prog) {
    prog.textContent = `${cl.title}：已核对 ${done} / ${total} 项${done === total ? " ✓ 单证齐备，可安排发运！" : "（" + cl.desc + "）"}`;
  }
  box.innerHTML = cl.items
    .map(
      (txt, idx) => `
      <label class="check-item" style="padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--subtle-bg);${saved.has(idx) ? "opacity:0.72;text-decoration:line-through;" : ""}">
        <input type="checkbox" ${saved.has(idx) ? "checked" : ""} onchange="toggleChecklistItem(${idx}, this.checked)" />
        <span>${escapeHtml(txt)}</span>
      </label>`
    )
    .join("");
}

window.toggleChecklistItem = (idx, checked) => {
  const key = customsState.activeCl;
  const set = new Set(getChecklistSaved(key));
  if (checked) set.add(idx);
  else set.delete(idx);
  localStorage.setItem(`khorgos_cl_${key}`, JSON.stringify(Array.from(set)));
  renderCustomsChecklist();
};

document.querySelectorAll("#checklistTabs .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#checklistTabs .seg-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    customsState.activeCl = btn.dataset.cl;
    renderCustomsChecklist();
  });
});
if ($("btnResetChecklist")) {
  $("btnResetChecklist").addEventListener("click", () => {
    localStorage.removeItem(`khorgos_cl_${customsState.activeCl}`);
    renderCustomsChecklist();
    showToast("已重置核对清单", "可以开始新一票货物的单证核对");
  });
}

function renderHsCodes() {
  const box = $("hsCodeList");
  if (!box) return;
  const q = customsState.hsQuery.toLowerCase();
  const list = customsState.hsCodes.filter((it) => !q || `${it.hs} ${it.name} ${it.supervision} ${it.tip}`.toLowerCase().includes(q));
  if (!list.length) {
    box.innerHTML = '<div class="empty-box">未找到匹配的 HS 编码或品名</div>';
    return;
  }
  box.innerHTML = list
    .map(
      (it) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill ${it.dir === "进口主力" ? "pill-blue" : "tag-low"}">${escapeHtml(it.dir)}</span>
            <strong style="margin-left:6px;color:var(--text);">${escapeHtml(it.name)}</strong>
          </div>
          <code style="font-weight:800;color:var(--brand);background:var(--brand-soft);padding:2px 7px;border-radius:5px;">HS ${escapeHtml(it.hs)}</code>
        </div>
        <div style="font-size:12px;color:var(--text-sec);margin-top:4px;"><strong>监管要点：</strong>${escapeHtml(it.supervision)}</div>
        <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px;">提示：${escapeHtml(it.tip)}</div>
      </div>`
    )
    .join("");
}
if ($("hsSearchInput")) {
  $("hsSearchInput").addEventListener("input", (e) => {
    customsState.hsQuery = e.target.value.trim();
    renderHsCodes();
  });
}

// ---------- v1.9.0: Planner Sub-Tabs, Landed Cost Tax Calculator, Multilingual Phrases, Contacts, Ctrl+K Search & Voice Briefing ----------
document.querySelectorAll("#plannerSubTabs .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.dataset.psub;
    document.querySelectorAll("#plannerSubTabs .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".psub-pane").forEach((p) => p.classList.toggle("active", p.id === `psub-${key}`));
    if (key === "tax") runLandedCostCalc();
    if (key === "customs" || key === "phrases") loadCustomsRef();
    if (key === "load") runLoadCalc();
    if (key === "quote") initQuoteItemsIfEmpty();
  });
});

if ($("txPreset")) {
  $("txPreset").addEventListener("change", () => {
    const p = (customsState.taxPresets || []).find((x) => x.key === $("txPreset").value);
    if (p) {
      if ($("txDutyPct")) $("txDutyPct").value = p.duty_pct;
      if ($("txVatPct")) $("txVatPct").value = p.vat_pct;
    }
    runLandedCostCalc();
  });
}

async function runLandedCostCalc() {
  const wrap = $("taxResultWrap");
  if (!wrap) return;
  try {
    const res = await fetchJSON("/api/tools/landed-cost", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        preset_key: $("txPreset")?.value || "export_kz_general",
        goods_value_cny: Number($("txGoodsVal")?.value) || 0,
        freight_cny: Number($("txFreight")?.value) || 0,
        insurance_cny: Number($("txInsurance")?.value) || 0,
        broker_fee_cny: Number($("txBroker")?.value) || 0,
        duty_pct: Number($("txDutyPct")?.value),
        vat_pct: Number($("txVatPct")?.value),
        margin_pct: Number($("txMarginPct")?.value) || 0,
        quantity_tons: Number($("txTons")?.value) || 1,
      }),
    });
    customsState.lastTaxQuote = res.copy_quote_text || "";
    wrap.innerHTML = `
      <div class="tax-kpi-grid">
        <div class="tax-kpi">
          <div class="tax-kpi-l">预估总税费（关税 ${res.duty_pct}% + VAT ${res.vat_pct}%）</div>
          <div class="tax-kpi-v" style="color:#d97706;">¥${Number(res.total_tax_cny).toLocaleString("zh-CN")}</div>
          <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">关税 ¥${Number(res.duty_cny).toLocaleString("zh-CN")} · 增值税 ¥${Number(res.vat_cny).toLocaleString("zh-CN")}</div>
        </div>
        <div class="tax-kpi">
          <div class="tax-kpi-l">完税落地总成本（单吨 ¥${Number(res.unit_landed_cny).toLocaleString("zh-CN")}）</div>
          <div class="tax-kpi-v">¥${Number(res.landed_cost.cny).toLocaleString("zh-CN")}</div>
          <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">$${Number(res.landed_cost.usd).toLocaleString("en-US")} ｜ ${Number(res.landed_cost.kzt).toLocaleString("zh-CN")} ₸</div>
        </div>
        <div class="tax-kpi accent">
          <div class="tax-kpi-l">含 ${res.margin_pct}% 毛利对外报价（单吨 ¥${Number(res.unit_quote_cny).toLocaleString("zh-CN")}）</div>
          <div class="tax-kpi-v">¥${Number(res.quote.cny).toLocaleString("zh-CN")}</div>
          <div style="font-size:11px;color:var(--brand);margin-top:2px;">$${Number(res.quote.usd).toLocaleString("en-US")} ｜ ${Number(res.quote.kzt).toLocaleString("zh-CN")} ₸</div>
        </div>
        <div class="tax-kpi">
          <div class="tax-kpi-l">预估毛利 &amp; 卢布折算报价</div>
          <div class="tax-kpi-v" style="color:#0f8a5f;">¥${Number(res.profit_cny).toLocaleString("zh-CN")}</div>
          <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">卢布报价：${Number(res.quote.rub).toLocaleString("zh-CN")} ₽</div>
        </div>
      </div>
      <pre class="tax-quote-pre">${escapeHtml(res.copy_quote_text)}</pre>
    `;
  } catch (err) {
    wrap.innerHTML = '<div class="empty-box">核算失败，请检查输入金额</div>';
  }
}

if ($("taxCalcForm")) {
  $("taxCalcForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runLandedCostCalc();
  });
}
if ($("btnCopyTaxQuote")) {
  $("btnCopyTaxQuote").addEventListener("click", async () => {
    if (!customsState.lastTaxQuote) await runLandedCostCalc();
    try {
      await navigator.clipboard.writeText(customsState.lastTaxQuote);
      showToast("报价单已复制", "可直接粘贴发给哈方/中亚客户或微信群");
    } catch (_) {
      showToast("复制提示", "请直接选中下方报价单文本按 Ctrl+C 复制");
    }
  });
}

// Multilingual operational phrases
function renderPhrases() {
  const box = $("phrasesList");
  if (!box) return;
  const lang = customsState.phraseLang || "ru";
  const isRtl = lang === "ug" || lang === "kk_arab";
  const list = customsState.phrases || [];
  if (!list.length) {
    box.innerHTML = '<div class="empty-box">正在加载沟通模板...</div>';
    return;
  }
  box.innerHTML = list
    .map(
      (p, idx) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill pill-blue">${escapeHtml(p.scene)}</span>
            <strong style="margin-left:6px;color:var(--text);">${escapeHtml(p.title)}</strong>
          </div>
          <div class="btn-group">
            <button class="btn btn-outline btn-sm" onclick="copyPhrase(${idx}, false)">仅复制外语</button>
            <button class="btn btn-primary btn-sm" onclick="copyPhrase(${idx}, true)">复制双语</button>
          </div>
        </div>
        <div style="font-size:12.5px;color:var(--text-sec);margin-top:6px;">${escapeHtml(p.zh)}</div>
        <div class="phrase-trans ${isRtl ? "rtl-txt" : ""}">${escapeHtml(p[lang] || p.ru)}</div>
      </div>`
    )
    .join("");
}

window.copyPhrase = async (idx, bilingual) => {
  const p = (customsState.phrases || [])[idx];
  if (!p) return;
  const target = p[customsState.phraseLang] || p.ru;
  const txt = bilingual ? `${p.zh}\n\n${target}` : target;
  try {
    await navigator.clipboard.writeText(txt);
    showToast("已复制到剪贴板", bilingual ? "已复制中文+外语双语沟通模板" : "已复制外语模板，可直接粘贴发送");
  } catch (_) {
    showToast("复制提示", "浏览器限制剪贴板权限，请手动复制文本");
  }
};

document.querySelectorAll("#phraseLangTabs .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#phraseLangTabs .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    customsState.phraseLang = btn.dataset.plang;
    renderPhrases();
  });
});

// Partner Contacts Directory
let contactQuery = "";
function renderContacts(list) {
  const box = $("contactsList");
  if (!box) return;
  const filtered = (list || []).filter((c) => !contactQuery || `${c.name} ${c.role} ${c.port_focus} ${c.phone} ${c.im_handle} ${c.note}`.toLowerCase().includes(contactQuery.toLowerCase()));
  if (!filtered.length) {
    box.innerHTML = '<div class="empty-box">暂无合作通讯录记录，可在左侧登记常用车队、报关行或哈方清关代理</div>';
    return;
  }
  box.innerHTML = filtered
    .map(
      (c) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill pill-blue">${escapeHtml(c.role)}</span>
            <strong style="margin-left:6px;color:var(--text);">${escapeHtml(c.name)}</strong>
            <span class="status-pill pill-neutral" style="margin-left:6px;">${escapeHtml(c.port_focus || "霍尔果斯")}</span>
          </div>
          <button class="link-btn" style="color:var(--red)" onclick="deleteContact(${c.id})">删除</button>
        </div>
        <div style="font-size:12.5px;color:var(--text-sec);margin-top:5px;">
          ${c.phone ? `📞 ${escapeHtml(c.phone)}` : ""}${c.phone && c.im_handle ? " ｜ " : ""}${c.im_handle ? `💬 ${escapeHtml(c.im_handle)}` : ""}
        </div>
        ${c.note ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:3px;">${escapeHtml(c.note)}</div>` : ""}
      </div>`
    )
    .join("");
}

if ($("contactForm")) {
  $("contactForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("ctName").value.trim();
    if (!name) return;
    await fetchJSON("/api/contacts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        role: $("ctRole").value,
        port_focus: $("ctPort").value.trim() || "霍尔果斯",
        phone: $("ctPhone").value.trim(),
        im_handle: $("ctIm").value.trim(),
        note: $("ctNote").value.trim(),
      }),
    });
    $("ctName").value = "";
    $("ctPhone").value = "";
    $("ctIm").value = "";
    $("ctNote").value = "";
    showToast("已保存联系人", "该合作方已加入本地通讯录与全量数据包");
    loadOverview();
  });
}
if ($("contactSearchInput")) {
  $("contactSearchInput").addEventListener("input", (e) => {
    contactQuery = e.target.value.trim();
    renderContacts(state.overview?.contacts || []);
  });
}
window.deleteContact = async (id) => {
  await fetchJSON(`/api/contacts/${id}`, { method: "DELETE" });
  loadOverview();
};

// Voice Briefing Playback (Web Speech API, zero extra binary bloat)
let isSpeaking = false;
if ($("btnSpeakBrief")) {
  $("btnSpeakBrief").addEventListener("click", () => {
    if (!("speechSynthesis" in window)) {
      showToast("暂不支持语音播报", "当前系统 WebView 未启用语音合成引擎");
      return;
    }
    if (isSpeaking) {
      window.speechSynthesis.cancel();
      isSpeaking = false;
      $("btnSpeakBrief").textContent = "🔊 语音播报";
      return;
    }
    const text = ($("plainSummaryText")?.textContent || "").replace(/\s+/g, " ").trim();
    if (!text) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(`霍尔果斯口岸实时播报：${text}`);
    utter.lang = "zh-CN";
    utter.rate = 1.08;
    utter.onend = utter.onerror = () => {
      isSpeaking = false;
      if ($("btnSpeakBrief")) $("btnSpeakBrief").textContent = "🔊 语音播报";
    };
    isSpeaking = true;
    $("btnSpeakBrief").textContent = "⏹ 停止播报";
    window.speechSynthesis.speak(utter);
  });
}

// Global Instant Search Modal (Ctrl+K)
function openGlobalSearch() {
  const modal = $("globalSearchModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  loadCustomsRef();
  const inp = $("globalSearchInput");
  if (inp) {
    inp.focus();
    inp.select();
  }
}
function closeGlobalSearch() {
  $("globalSearchModal")?.classList.add("hidden");
}
if ($("btnGlobalSearch")) $("btnGlobalSearch").addEventListener("click", openGlobalSearch);
if ($("btnCloseSearch")) $("btnCloseSearch").addEventListener("click", closeGlobalSearch);
if ($("globalSearchModal")) {
  $("globalSearchModal").addEventListener("click", (e) => {
    if (e.target.id === "globalSearchModal") closeGlobalSearch();
  });
}
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    openGlobalSearch();
  } else if (e.key === "Escape") {
    closeGlobalSearch();
  }
});

function runGlobalSearch(qRaw) {
  const box = $("globalSearchResults");
  if (!box) return;
  const q = (qRaw || "").trim().toLowerCase();
  if (!q) {
    box.innerHTML = '<div class="empty-box">输入任意关键词即可跨全站 7 大模块瞬间检索并直达</div>';
    return;
  }
  const ov = state.overview || {};
  const hits = [];

  (ov.queue?.ports || []).forEach((p) => {
    if (`${p.cn_name} ${p.region} ${p.status_label}`.toLowerCase().includes(q)) {
      hits.push({ tag: "公路排号", title: `${p.cn_name}（拥堵 ${p.congestion_index}/100）`, sub: `今日余号 ${p.today_1mrp}/${p.today_100mrp} · 最早可约 ${p.first_100mrp_date}`, tab: "overview" });
    }
  });
  (ov.commodities?.items || []).forEach((c) => {
    if (`${c.name_zh} ${c.name_en} ${c.name_ug || ""} ${c.name_kk_arab || ""} ${c.symbol} ${c.exchange}`.toLowerCase().includes(q)) {
      hits.push({ tag: "商品价格", title: `${getCommodityName(c)}：${c.price} ${c.unit_zh} (${c.change_pct >= 0 ? "+" : ""}${c.change_pct}%)`, sub: `${c.exchange} · ≈$${c.price_usd}`, tab: "commodities" });
    }
  });
  (ov.railway?.routes || []).forEach((r) => {
    if (`${r.name_zh} ${r.corridor} ${r.cargo_focus}`.toLowerCase().includes(q)) {
      hits.push({ tag: "中欧班列", title: r.name_zh, sub: `${r.corridor} · 时效 ${r.transit_days}`, tab: "railway" });
    }
  });
  (customsState.hsCodes || []).forEach((h) => {
    if (`${h.hs} ${h.name} ${h.supervision}`.toLowerCase().includes(q)) {
      hits.push({ tag: "HS编码", title: `HS ${h.hs} · ${h.name}`, sub: h.supervision, tab: "planner", psub: "customs" });
    }
  });
  (ov.contacts || []).forEach((c) => {
    if (`${c.name} ${c.role} ${c.port_focus} ${c.phone} ${c.note}`.toLowerCase().includes(q)) {
      hits.push({ tag: "通讯录", title: `${c.name}（${c.role}）`, sub: `${c.port_focus} · ${c.phone || c.im_handle || c.note}`, tab: "notes" });
    }
  });
  (ov.news || []).slice(0, 60).forEach((n) => {
    if (`${n.title} ${n.source}`.toLowerCase().includes(q)) {
      hits.push({ tag: "口岸资讯", title: n.title, sub: `${n.source} · ${(n.published_at || "").slice(0, 16)}`, tab: "news", url: n.url });
    }
  });

  if (!hits.length) {
    box.innerHTML = `<div class="empty-box">未找到包含「${escapeHtml(qRaw)}」的内容</div>`;
    return;
  }
  box.innerHTML = hits
    .slice(0, 20)
    .map(
      (h, idx) => `
      <div class="note-item" style="cursor:pointer;" onclick="jumpSearchHit(${idx})">
        <div class="note-top">
          <div><span class="status-pill pill-blue">${escapeHtml(h.tag)}</span> <strong style="margin-left:6px;color:var(--text);">${escapeHtml(h.title)}</strong></div>
          <span style="font-size:11.5px;color:var(--brand);">直达 →</span>
        </div>
        <div style="font-size:12px;color:var(--text-muted);margin-top:3px;">${escapeHtml(h.sub)}</div>
      </div>`
    )
    .join("");
  window._lastSearchHits = hits.slice(0, 20);
}
window.jumpSearchHit = (idx) => {
  const h = (window._lastSearchHits || [])[idx];
  if (!h) return;
  closeGlobalSearch();
  if (h.url) {
    window.open(h.url, "_blank", "noopener");
    return;
  }
  switchTab(h.tab || "overview");
  if (h.psub) {
    const b = document.querySelector(`#plannerSubTabs .seg-btn[data-psub="${h.psub}"]`);
    if (b) b.click();
  }
};
if ($("globalSearchInput")) {
  $("globalSearchInput").addEventListener("input", (e) => runGlobalSearch(e.target.value));
}

// ---------- v2.0.0: Container/Truck Load & KZ Overweight Calculator ----------
async function runLoadCalc() {
  const grid = $("loadOptionsGrid");
  const banner = $("loadSummaryBanner");
  const stats = $("loadStatsBar");
  if (!grid) return;
  try {
    const res = await fetchJSON("/api/tools/container-load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        box_l_cm: Number($("ldL")?.value) || 60,
        box_w_cm: Number($("ldW")?.value) || 40,
        box_h_cm: Number($("ldH")?.value) || 45,
        box_kg: Number($("ldKg")?.value) || 24,
        box_count: Number($("ldCount")?.value) || 320,
      }),
    });
    if (banner) {
      banner.classList.remove("hidden");
      banner.textContent = res.recommended_summary;
    }
    if (stats) {
      stats.innerHTML = `
        <div class="tax-kpi"><div class="tax-kpi-l">货物总体积</div><div class="tax-kpi-v">${res.total_vol_m3} m³</div><div style="font-size:11px;color:var(--text-muted)">单箱 ${res.unit_vol_m3} m³ (${res.box_dim_cm})</div></div>
        <div class="tax-kpi"><div class="tax-kpi-l">货物总毛重</div><div class="tax-kpi-v">${res.total_tons} 吨</div><div style="font-size:11px;color:var(--text-muted)">${Number(res.total_kg).toLocaleString("zh-CN")} kg</div></div>
        <div class="tax-kpi"><div class="tax-kpi-l">拼箱计费重 (1:333)</div><div class="tax-kpi-v" style="color:var(--brand)">${Number(res.chargeable_kg).toLocaleString("zh-CN")} kg</div><div style="font-size:11px;color:var(--text-muted)">体积重 ${Number(res.vol_weight_kg).toLocaleString("zh-CN")} kg</div></div>
        <div class="tax-kpi"><div class="tax-kpi-l">货物属性 / 密度</div><div class="tax-kpi-v" style="font-size:16px;color:#0f8a5f">${escapeHtml(res.cargo_nature)}</div><div style="font-size:11px;color:var(--text-muted)">密度约 ${res.cargo_density} kg/m³</div></div>
      `;
    }
    grid.innerHTML = (res.options || [])
      .map(
        (o) => `
        <div class="plan-card ${o.recommended ? "recommended" : ""}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <strong style="font-size:14.5px;color:var(--text);">${escapeHtml(o.name)}</strong>
            <span class="status-pill ${o.recommended ? "pill-blue" : o.kz_overweight ? "tag-critical" : "pill-neutral"}">${o.recommended ? "★ 最优推荐" : o.kz_overweight ? "超重预警" : `需 ${o.units_needed} 台/柜`}</span>
          </div>
          <div class="plan-kpi-row">
            <div>
              <div class="plan-kpi-lbl">所需车辆/柜数</div>
              <div class="plan-kpi-val" style="color:var(--brand);">${o.units_needed} <span style="font-size:12px;">台/柜</span></div>
            </div>
            <div>
              <div class="plan-kpi-lbl">单台最多装 / 均重</div>
              <div class="plan-kpi-val" style="font-size:17px;">${o.max_boxes_per_unit} 箱 · ${o.avg_tons_per_unit}t</div>
            </div>
          </div>
          <div style="font-size:12px;">
            <div style="display:flex;justify-content:space-between;"><span>容积利用率</span><strong>${o.vol_util_pct}%</strong></div>
            <div class="util-bar-bg"><div class="util-bar-fill" style="width:${o.vol_util_pct}%"></div></div>
          </div>
          <div style="font-size:12px;">
            <div style="display:flex;justify-content:space-between;"><span>载重利用率（${escapeHtml(o.limit_reason)}）</span><strong>${o.wt_util_pct}%</strong></div>
            <div class="util-bar-bg"><div class="util-bar-fill ${o.kz_overweight ? "warn" : "ok"}" style="width:${o.wt_util_pct}%"></div></div>
          </div>
          <div style="font-size:12px;font-weight:700;color:${o.kz_overweight ? "#d92d20" : "#0f8a5f"};">${escapeHtml(o.kz_warning)}</div>
          <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(o.note)}</div>
        </div>`
      )
      .join("");
  } catch (err) {
    grid.innerHTML = '<div class="empty-box">测算失败，请检查尺寸与重量输入</div>';
  }
}
if ($("loadCalcForm")) {
  $("loadCalcForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runLoadCalc();
  });
}

// ---------- v2.0.0: 6-Stage Active Orders Pipeline Board ----------
const ORDER_STAGE_NAMES = ["待排号", "已约排号/订舱", "中方放行", "哈方清关/换装", "境外在途", "已签收"];
let orderFilterMode = "active";

function renderOrdersBoard(orders) {
  const box = $("ordersBoardList");
  const strip = $("orderFinanceStrip");
  const all = orders || [];

  if (strip) {
    const curUser = state.overview?.current_user;
    const ent = state.overview?.enterprise || {};
    const hideFin = (curUser && curUser.role === "viewer") || (ent.require_login && ent.user_count > 0 && !curUser);
    strip.classList.toggle("hidden", Boolean(hideFin));
    const activeCnt = all.filter((o) => Number(o.stage_idx) < 5).length;
    const customsCnt = all.filter((o) => Number(o.stage_idx) === 2 || Number(o.stage_idx) === 3).length;
    const doneCnt = all.filter((o) => Number(o.stage_idx) >= 5).length;
    const totalRev = all.reduce((s, o) => s + (Number(o.freight_cny) || 0), 0);
    const totalCost = all.reduce((s, o) => s + (Number(o.cost_cny) || 0), 0);
    const totalPaid = all.filter((o) => o.payment_status === "paid").reduce((s, o) => s + (Number(o.freight_cny) || 0), 0);
    const totalUnpaid = Math.max(0, totalRev - totalPaid);
    const totalProfit = totalRev - totalCost;
    const marginPct = totalRev > 0 ? ((totalProfit / totalRev) * 100).toFixed(1) : "0.0";
    strip.innerHTML = `
      <div class="fin-tile"><div class="ft-l">当前在途 / 已签收</div><div class="ft-v" style="color:var(--brand)">${activeCnt} <span style="font-size:13px;color:var(--text-muted)">/ ${doneCnt} 票</span></div><div class="ft-s">口岸查验/换装中 ${customsCnt} 票</div></div>
      <div class="fin-tile"><div class="ft-l">台账运费总营收</div><div class="ft-v">¥${totalRev.toLocaleString("zh-CN", { maximumFractionDigits: 0 })}</div><div class="ft-s">成本支出 ¥${totalCost.toLocaleString("zh-CN", { maximumFractionDigits: 0 })}</div></div>
      <div class="fin-tile"><div class="ft-l">预估总毛利 / 毛利率</div><div class="ft-v" style="color:${totalProfit >= 0 ? "#0f8a5f" : "#d92d20"}">¥${totalProfit.toLocaleString("zh-CN", { maximumFractionDigits: 0 })}</div><div class="ft-s">综合毛利率 ${marginPct}%</div></div>
      <div class="fin-tile"><div class="ft-l">已回款结清</div><div class="ft-v" style="color:#0f8a5f">¥${totalPaid.toLocaleString("zh-CN", { maximumFractionDigits: 0 })}</div><div class="ft-s">已结清订单回款</div></div>
      <div class="fin-tile"><div class="ft-l">待收应收款</div><div class="ft-v" style="color:${totalUnpaid > 0 ? "#d97706" : "#0f8a5f"}">¥${totalUnpaid.toLocaleString("zh-CN", { maximumFractionDigits: 0 })}</div><div class="ft-s">点击单据胶囊切换回款</div></div>
    `;
  }

  if (!box) return;
  const filtered = all.filter((o) => {
    if (orderFilterMode === "active") return Number(o.stage_idx) < 5;
    if (orderFilterMode === "unpaid") return (o.payment_status || "unpaid") !== "paid";
    if (orderFilterMode === "done") return Number(o.stage_idx) >= 5;
    return true;
  });
  if (!filtered.length) {
    box.innerHTML = '<div class="empty-box">暂无符合条件的在途发运单，可在上方录入车牌号或集装箱号一键追踪</div>';
    return;
  }
  const payMeta = {
    unpaid: { lbl: "未收款", next: "partial", cls: "tag-high" },
    partial: { lbl: "已收定金", next: "paid", cls: "tag-medium" },
    paid: { lbl: "已结清", next: "unpaid", cls: "tag-low" },
  };
  box.innerHTML = filtered
    .map((o) => {
      const idx = Math.max(0, Math.min(5, Number(o.stage_idx || 0)));
      const isDone = idx >= 5;
      const rev = Number(o.freight_cny) || 0;
      const cost = Number(o.cost_cny) || 0;
      const pm = payMeta[o.payment_status || "unpaid"] || payMeta.unpaid;
      const finBadge = rev > 0
        ? `<span class="status-pill ${rev - cost >= 0 ? "tag-low" : "tag-critical"}" style="margin-left:6px;">报价 ¥${rev.toLocaleString("zh-CN")}${cost > 0 ? ` · 毛利 ¥${(rev - cost).toLocaleString("zh-CN")}` : ""}</span>`
        : "";
      const payBtn = `<button type="button" class="status-pill ${pm.cls}" style="margin-left:6px;border:none;cursor:pointer;" title="点击切换回款状态" onclick="cycleOrderPayment(${o.id}, '${pm.next}')">${pm.lbl}</button>`;
      const trackBtn = o.track_code
        ? `<button class="btn btn-outline btn-sm" onclick="copyTrackLink('${escapeHtml(o.track_code)}')" title="复制中俄英三语客户自助查单链接">🔗 查单链接</button>`
        : "";
      const trackHtml = ORDER_STAGE_NAMES.map((sn, si) => {
        const cls = si < idx ? "done" : si === idx ? "current" : "";
        return `<div class="stage-step ${cls}" style="cursor:pointer;" title="点击切换至此阶段" onclick="setOrderStage(${o.id}, ${si})">${si + 1}.${sn}</div>`;
      }).join("");
      return `
        <div class="note-item">
          <div class="note-top">
            <div>
              <span class="status-pill ${isDone ? "tag-low" : "pill-blue"}">${escapeHtml(o.mode)}</span>
              <strong style="margin-left:6px;font-size:14px;color:var(--text);">${escapeHtml(o.ref_no)}</strong>
              ${o.track_code ? `<code style="margin-left:5px;font-size:11px;color:var(--brand);background:var(--brand-soft);padding:1px 6px;border-radius:5px;">${escapeHtml(o.track_code)}</code>` : ""}
              <span style="margin-left:8px;font-size:12.5px;color:var(--text-sec);">${escapeHtml(o.client_name || o.cargo_desc || "")} ➔ ${escapeHtml(o.destination || "阿拉木图")}</span>
              ${o.owner_name ? `<span class="status-pill pill-neutral" style="margin-left:6px;">👤 ${escapeHtml(o.owner_name)}</span>` : ""}
              ${o.eta ? `<span class="status-pill pill-neutral" style="margin-left:6px;">ETA: ${escapeHtml(o.eta)}</span>` : ""}
              ${finBadge}
              ${payBtn}
            </div>
            <div class="btn-group">
              ${!isDone ? `<button class="btn btn-primary btn-sm" onclick="setOrderStage(${o.id}, ${idx + 1})">推进下一节点 →</button>` : ""}
              ${trackBtn}
              <button class="btn btn-outline btn-sm" onclick="copyOrderClientNotice(${o.id})">复制双语</button>
              <button class="link-btn" style="color:var(--red)" onclick="deleteOrder(${o.id})">删除</button>
            </div>
          </div>
          <div class="stage-track">${trackHtml}</div>
        </div>`;
    })
    .join("");
}

document.querySelectorAll("#orderFilterTabs .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#orderFilterTabs .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    orderFilterMode = btn.dataset.of;
    renderOrdersBoard(state.overview?.active_orders || []);
  });
});

if ($("orderForm")) {
  $("orderForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const ref_no = $("ordRef").value.trim();
    if (!ref_no) return;
    await fetchJSON("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ref_no,
        mode: $("ordMode").value,
        client_name: $("ordClientCargo").value.trim(),
        destination: $("ordDest").value.trim() || "阿拉木图",
        eta: $("ordEta").value.trim(),
        freight_cny: Number($("ordFreight")?.value) || 0,
        cost_cny: Number($("ordCost")?.value) || 0,
      }),
    });
    $("ordRef").value = "";
    $("ordClientCargo").value = "";
    $("ordEta").value = "";
    if ($("ordFreight")) $("ordFreight").value = "";
    if ($("ordCost")) $("ordCost").value = "";
    showToast("已新建在途跟踪", "已计入经营汇总，点击节点可一键推进状态");
    loadOverview();
  });
}

// ---------- v2.1.0: Interactive Live Corridor SVG Map ----------
function renderCorridorMap(ov) {
  const wrap = $("corridorMapSvgWrap");
  if (!wrap || !ov) return;
  const p = ov.queue?.primary || {};
  const cong = Number(p.congestion_index ?? 50);
  const wNodes = ov.weather?.nodes || [];
  const khW = wNodes[0] || {};
  const nrW = wNodes[1] || {};
  const alW = wNodes[3] || wNodes[wNodes.length - 1] || {};
  const rail = ov.railway || {};
  const tr = rail.transfer || {};
  const activeOrders = (ov.active_orders || []).filter((o) => Number(o.stage_idx) < 5);

  const colorByLevel = (lv) => (lv === "bad" ? "#d92d20" : lv === "warn" ? "#d97706" : "#0f8a5f");
  const bgByLevel = (lv) => (lv === "bad" ? "#fef2f2" : lv === "warn" ? "#fffbeb" : "#ecfdf5");

  const khLv = cong >= 80 || khW.risk_level === "critical" || khW.risk_level === "high" ? "bad" : cong >= 55 || khW.risk_level === "medium" ? "warn" : "ok";
  const trLv = tr.level === "critical" || tr.level === "high" ? "bad" : tr.level === "medium" ? "warn" : "ok";
  const alLv = alW.risk_level === "critical" || alW.risk_level === "high" ? "bad" : alW.risk_level === "medium" ? "warn" : "ok";

  const cntPre = activeOrders.filter((o) => Number(o.stage_idx) <= 1).length;
  const cntPort = activeOrders.filter((o) => Number(o.stage_idx) === 2).length;
  const cntKzPort = activeOrders.filter((o) => Number(o.stage_idx) === 3).length;
  const cntAbroad = activeOrders.filter((o) => Number(o.stage_idx) === 4).length;

  const nodes = [
    {
      x: 110, title: "中国集结中心", sub: "乌鲁木齐 / 西安 / 义乌",
      metric: `${rail.kpis?.routes_count || 91} 条班列干线`,
      detail: cntPre ? `您的待发/排号：${cntPre} 票` : "日均开行约 25.2 列",
      lv: "ok", tab: "railway",
    },
    {
      x: 315, title: "霍尔果斯口岸 (中方)", sub: "公路排号 + 铁路准轨 1435mm",
      metric: `排号拥堵 ${cong}/100 · ${khW.temp_c ?? "--"}°C`,
      detail: cntPort ? `您的中方放行中：${cntPort} 票` : `最早约 ${p.first_100mrp_date || "--"}`,
      lv: khLv, tab: "overview",
    },
    {
      x: 520, title: "努尔饶尔 / 阿腾科里", sub: "哈方清关 + 1520mm 宽轨换装",
      metric: `${tr.label || "换装高效"} · ${nrW.temp_c ?? "--"}°C`,
      detail: cntKzPort ? `您的哈方清关中：${cntKzPort} 票` : "站距 14.3km · 全天候换装",
      lv: trLv, tab: "railway",
    },
    {
      x: 725, title: "阿拉木图枢纽", sub: "哈国第一大商贸分拨中心",
      metric: `${alW.temp_c ?? "--"}°C ${alW.weather_desc || ""}`,
      detail: cntAbroad ? `您的境外在途：${cntAbroad} 票` : "公路约 4-6 天 · 班列约 5 天",
      lv: alLv, tab: "planner",
    },
    {
      x: 930, title: "中亚 / 欧洲终端", sub: "塔什干 · 莫斯科 · 杜伊斯堡",
      metric: `${rail.kpis?.countries_count || 18} 国 ${rail.kpis?.cities_count || 46} 城`,
      detail: activeOrders.length ? `全线在途共 ${activeOrders.length} 票` : "中欧班列常态化稳定交付",
      lv: "ok", tab: "notes",
    },
  ];

  let linesSvg = "";
  for (let i = 0; i < nodes.length - 1; i++) {
    const a = nodes[i], b = nodes[i + 1];
    const stroke = colorByLevel(b.lv);
    linesSvg += `<line x1="${a.x + 86}" y1="68" x2="${b.x - 86}" y2="68" stroke="${stroke}" stroke-width="3" stroke-dasharray="${i === 1 ? "6,4" : "none"}" opacity="0.65"/>`;
    linesSvg += `<polygon points="${b.x - 86},68 ${b.x - 94},63 ${b.x - 94},73" fill="${stroke}" opacity="0.8"/>`;
  }

  const cardsSvg = nodes.map((n, idx) => {
    const c = colorByLevel(n.lv);
    const bg = bgByLevel(n.lv);
    const bx = n.x - 86;
    return `
      <g class="corridor-node" onclick="switchTab('${n.tab}')">
        <rect x="${bx}" y="14" width="172" height="108" rx="12" fill="var(--card-bg)" stroke="${c}" stroke-width="1.8"/>
        <rect x="${bx + 10}" y="22" width="152" height="22" rx="6" fill="${bg}"/>
        <circle cx="${bx + 22}" cy="33" r="4.5" fill="${c}"/>
        <text x="${bx + 32}" y="37" font-size="11.5" font-weight="800" fill="${c}">${idx + 1}. ${escapeHtml(n.title)}</text>
        <text x="${n.x}" y="58" text-anchor="middle" font-size="10.5" fill="var(--text-muted)">${escapeHtml(n.sub)}</text>
        <text x="${n.x}" y="81" text-anchor="middle" font-size="12.5" font-weight="800" fill="var(--text)">${escapeHtml(n.metric)}</text>
        <text x="${n.x}" y="104" text-anchor="middle" font-size="11" font-weight="600" fill="var(--brand)">${escapeHtml(n.detail)}</text>
      </g>`;
  }).join("");

  wrap.innerHTML = `<svg class="corridor-svg" viewBox="0 0 1040 136" xmlns="http://www.w3.org/2000/svg">${linesSvg}${cardsSvg}</svg>`;
}

// ---------- v2.1.0: Formal Commercial Quotation / Proforma Invoice Generator ----------
function addQuoteItemRow(preset = {}) {
  const wrap = $("quoteItemsWrap");
  if (!wrap) return;
  const row = document.createElement("div");
  row.className = "quote-item-row";
  row.innerHTML = `
    <input type="text" class="input qi-name" placeholder="货物品名 (如: 光伏组件 550W)" value="${escapeHtml(preset.name || "")}" required />
    <input type="text" class="input qi-hs" placeholder="HS编码 (如: 854143)" value="${escapeHtml(preset.hs_code || "")}" />
    <input type="number" class="input qi-qty" placeholder="数量" value="${preset.qty ?? 100}" min="0" step="any" />
    <input type="number" class="input qi-wt" placeholder="毛重kg" value="${preset.weight_kg ?? 18000}" min="0" step="any" />
    <input type="number" class="input qi-price" placeholder="单价(元)" value="${preset.unit_price_cny ?? 2000}" min="0" step="any" />
    <button type="button" class="link-btn" style="color:var(--red)" onclick="this.parentElement.remove()">删</button>
  `;
  wrap.appendChild(row);
}

function initQuoteItemsIfEmpty() {
  const wrap = $("quoteItemsWrap");
  if (wrap && wrap.children.length === 0) {
    addQuoteItemRow({ name: "光伏组件 / 机电设备 (40HQ整柜)", hs_code: "85414300", qty: 100, weight_kg: 18500, unit_price_cny: 2000 });
  }
}

if ($("btnAddQuoteItem")) {
  $("btnAddQuoteItem").addEventListener("click", () => addQuoteItemRow({ qty: 1, weight_kg: 1000, unit_price_cny: 0 }));
}

if ($("btnTaxToQuote")) {
  $("btnTaxToQuote").addEventListener("click", () => {
    const gVal = Number($("txGoodsVal")?.value) || 200000;
    const fr = Number($("txFreight")?.value) || 18000;
    const ins = Number($("txInsurance")?.value) || 500;
    const brk = Number($("txBroker")?.value) || 3500;
    const tons = Number($("txTons")?.value) || 20;
    const presetTxt = $("txPreset")?.selectedOptions?.[0]?.textContent || "跨境贸易货物";
    if ($("qtFreight")) $("qtFreight").value = fr;
    if ($("qtCustoms")) $("qtCustoms").value = brk;
    if ($("qtIns")) $("qtIns").value = ins;
    const wrap = $("quoteItemsWrap");
    if (wrap) {
      wrap.innerHTML = "";
      addQuoteItemRow({ name: presetTxt.split("（")[0].trim(), hs_code: "", qty: tons, weight_kg: tons * 1000, unit_price_cny: Math.round(gVal / Math.max(1, tons)) });
    }
    const qBtn = document.querySelector('#plannerSubTabs button[data-psub="quote"]');
    if (qBtn) qBtn.click();
    showToast("已带入关税核算数据", "可直接填写买方公司名并点击生成 A4 正式报价单");
  });
}

if ($("quoteForm")) {
  initQuoteItemsIfEmpty();
  $("quoteForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const items = [];
    document.querySelectorAll("#quoteItemsWrap .quote-item-row").forEach((r) => {
      const name = r.querySelector(".qi-name")?.value.trim();
      if (!name) return;
      items.push({
        name,
        hs_code: r.querySelector(".qi-hs")?.value.trim() || "",
        qty: Number(r.querySelector(".qi-qty")?.value) || 1,
        unit: "件/吨",
        weight_kg: Number(r.querySelector(".qi-wt")?.value) || 0,
        unit_price_cny: Number(r.querySelector(".qi-price")?.value) || 0,
      });
    });
    const res = await fetchJSON("/api/quotes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        lang: $("qtLang").value,
        currency: $("qtCurr").value,
        incoterm: $("qtIncoterm").value,
        valid_days: Number($("qtValidDays").value) || 7,
        seller: $("qtSeller").value.trim(),
        buyer: $("qtBuyer").value.trim() || "ALMATY PARTNER LLP",
        mode: $("qtMode").value,
        route: $("qtRoute").value.trim(),
        freight_cny: Number($("qtFreight").value) || 0,
        customs_cny: Number($("qtCustoms").value) || 0,
        insurance_cny: Number($("qtIns").value) || 0,
        remarks: $("qtRemarks").value.trim(),
        items,
      }),
    });
    if (res.ok && res.print_url) {
      window.open(res.print_url, "_blank");
      showToast("正式报价单已生成", `单号 ${res.quote.quote_no} 已存档并打开 A4 打印预览`);
      loadOverview();
    }
  });
}

function renderQuoteHistory(quotes) {
  const box = $("quoteHistoryList");
  if (!box) return;
  if (!quotes || !quotes.length) {
    box.innerHTML = '<div class="empty-box">暂无历史报价单，在左侧填写并点击生成即可自动归档</div>';
    return;
  }
  const langLabel = { zh_ru: "中俄双语", zh_en: "中英双语", zh: "纯中文" };
  box.innerHTML = quotes
    .map(
      (q) => `
      <div class="note-item">
        <div class="note-top">
          <div>
            <span class="status-pill pill-blue">${escapeHtml(langLabel[q.lang] || q.lang)}</span>
            <strong style="margin-left:6px;color:var(--text);">${escapeHtml(q.quote_no)}</strong>
          </div>
          <div class="btn-group">
            <a class="btn btn-primary btn-sm" href="${authUrl(`/api/export/quote-html/${q.id}`)}" target="_blank">A4 报价单</a>
            <a class="btn btn-outline btn-sm" href="${authUrl(`/api/export/packing-list-html/${q.id}`)}" target="_blank">📦 装箱单</a>
            <button class="link-btn" style="color:var(--red)" onclick="deleteQuote(${q.id})">删除</button>
          </div>
        </div>
        <div style="font-size:12.5px;color:var(--text-sec);margin-top:5px;">
          客户：<strong>${escapeHtml(q.buyer)}</strong> · ${escapeHtml(q.incoterm)} · ${escapeHtml(q.mode)}
        </div>
        <div style="font-size:12px;color:var(--brand);font-weight:700;margin-top:3px;">
          总价：${escapeHtml(q.currency)} ${Number(q.total_foreign).toLocaleString("zh-CN")}（折合 ¥${Number(q.total_cny).toLocaleString("zh-CN")}）
          ${q.owner_name ? `<span style="color:var(--text-sec);font-weight:600;margin-left:8px;">👤 ${escapeHtml(q.owner_name)}</span>` : ""}
          <span style="color:var(--text-muted);font-weight:400;margin-left:8px;">${escapeHtml((q.created_at || "").slice(0, 16))}</span>
        </div>
      </div>`
    )
    .join("");
}
window.deleteQuote = async (id) => {
  await fetchJSON(`/api/quotes/${id}`, { method: "DELETE" });
  loadOverview();
};

window.setOrderStage = async (id, stageIdx) => {
  await fetchJSON(`/api/orders/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ stage_idx: stageIdx }),
  });
  loadOverview();
};
window.deleteOrder = async (id) => {
  await fetchJSON(`/api/orders/${id}`, { method: "DELETE" });
  loadOverview();
};
window.copyOrderClientNotice = async (id) => {
  const o = (state.overview?.active_orders || []).find((x) => x.id === id);
  if (!o) return;
  const stName = ORDER_STAGE_NAMES[o.stage_idx] || "在途";
  const txt = `【霍尔果斯跨境发运进度通报】\n车牌/箱号：${o.ref_no}（${o.mode}）\n路线：霍尔果斯 ➔ ${o.destination}\n当前进度：${stName}${o.eta ? `\n预计到达(ETA)：${o.eta}` : ""}\n---\nСтатус груза (${o.ref_no}): ${stName}. Направление: Хоргос ➔ ${o.destination}.`;
  try {
    await navigator.clipboard.writeText(txt);
    showToast("已复制客户进度通报", "含中文+俄语双语状态，可直接粘贴发送");
  } catch (_) {}
};

// ---------- v2.0.0: Personal Backup & Restore JSON ----------
if ($("btnBackupJson")) {
  $("btnBackupJson").addEventListener("click", () => {
    window.open("/api/system/backup", "_blank");
    showToast("正在导出个人台账备份", "已打包设置、盯盘规则、自维护报价、在途订单、调度记录与通讯录 (.json)");
  });
}

// ---------- v2.2.0: Tencent Cloud Server Test & Bidirectional Sync ----------
(function initCloudSyncCard() {
  const urlEl = $("cloudServerUrl");
  const keyEl = $("cloudAccessKey");
  const stEl = $("cloudSyncStatus");
  if (!urlEl) return;
  urlEl.value = localStorage.getItem("khorgos_cloud_server_url") || "";
  if (keyEl) keyEl.value = localStorage.getItem("khorgos_cloud_key") || "";

  const saveInputs = () => {
    const u = urlEl.value.trim().replace(/\/+$/, "");
    const k = (keyEl?.value || "").trim();
    localStorage.setItem("khorgos_cloud_server_url", u);
    if (k) localStorage.setItem("khorgos_cloud_key", k);
    return { server_url: u, access_key: k };
  };

  if ($("btnCloudTest")) {
    $("btnCloudTest").addEventListener("click", async () => {
      const cfg = saveInputs();
      if (!cfg.server_url) {
        if (stEl) stEl.textContent = "请先填写腾讯云服务器地址（例如 http://你的公网IP:18620）";
        return;
      }
      if (stEl) stEl.textContent = "正在检测腾讯云服务器连通性...";
      try {
        const res = await fetch("/api/cloud/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(cfg),
        });
        const d = await res.json();
        if (!d.ok) {
          if (stEl) stEl.innerHTML = `<span style="color:#d92d20;font-weight:700;">✕ 连接失败：${escapeHtml(d.error || "请检查安全组 18620 端口")}</span>`;
          return;
        }
        const h = d.health || {};
        if (stEl) {
          stEl.innerHTML = `<span style="color:#0f8a5f;font-weight:700;">✓ 腾讯云连通正常（延迟 ${d.latency_ms}ms · 服务端 v${escapeHtml(h.version || "2.2.0")} · 手机直连：${escapeHtml(d.server_url)}/mobile）</span>`;
        }
        showToast("腾讯云连通正常", `延迟 ${d.latency_ms}ms，可一键双向同步台账`);
      } catch (e) {
        if (stEl) stEl.textContent = "检测请求失败：" + e.message;
      }
    });
  }

  if ($("btnCloudPush")) {
    $("btnCloudPush").addEventListener("click", async () => {
      const cfg = saveInputs();
      if (!cfg.server_url) return showToast("请填写腾讯云地址", "例如 http://你的公网IP:18620", "high");
      if (stEl) stEl.textContent = "正在上传本地台账到腾讯云服务器...";
      const res = await fetch("/api/cloud/push", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
      });
      const d = await res.json();
      if (d.ok) {
        const r = d.remote?.restored || {};
        if (stEl) stEl.innerHTML = `<span style="color:#0f8a5f;font-weight:700;">✓ 上传成功：已同步在途单 ${r.active_orders || 0} 条、报价单 ${r.quote_history || 0} 条、通讯录 ${r.contacts || 0} 条到腾讯云</span>`;
        showToast("云端上传完成", "手机端与云端接入版现已同步最新台账");
      } else {
        if (stEl) stEl.innerHTML = `<span style="color:#d92d20;font-weight:700;">✕ 上传失败：${escapeHtml(d.error || "")}</span>`;
      }
    });
  }

  if ($("btnCloudPull")) {
    $("btnCloudPull").addEventListener("click", async () => {
      const cfg = saveInputs();
      if (!cfg.server_url) return showToast("请填写腾讯云地址", "例如 http://你的公网IP:18620", "high");
      if (stEl) stEl.textContent = "正在从腾讯云拉取同步台账...";
      const res = await fetch("/api/cloud/pull", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
      });
      const d = await res.json();
      if (d.ok) {
        const r = d.restored || {};
        if (stEl) stEl.innerHTML = `<span style="color:#0f8a5f;font-weight:700;">✓ 拉取成功：已同步在途单 ${r.active_orders || 0} 条、报价单 ${r.quote_history || 0} 条、通讯录 ${r.contacts || 0} 条到本地</span>`;
        showToast("云端拉取完成", "本地数据库已与腾讯云保持同步");
        loadOverview();
      } else {
        if (stEl) stEl.innerHTML = `<span style="color:#d92d20;font-weight:700;">✕ 拉取失败：${escapeHtml(d.error || "")}</span>`;
      }
    });
  }

  if ($("btnCloudOpen")) {
    $("btnCloudOpen").addEventListener("click", () => {
      const cfg = saveInputs();
      if (!cfg.server_url) return showToast("请先填写腾讯云地址", "", "high");
      const u = cfg.server_url.startsWith("http") ? cfg.server_url : "http://" + cfg.server_url;
      window.open(u, "_blank");
    });
  }
})();

// ---------- v2.3.0: Enterprise Multi-User RBAC, White-Label Branding & Audit Trail ----------
function openLoginModal(hintMsg = "") {
  const modal = $("loginModal");
  if (!modal) return;
  const u = state.overview?.current_user;
  const profBox = $("loggedInProfileBox");
  const errBox = $("loginErrBox");
  if (errBox) {
    errBox.style.display = hintMsg ? "block" : "none";
    errBox.textContent = hintMsg || "";
  }
  if (u && profBox) {
    profBox.classList.remove("hidden");
    $("profName").textContent = `${u.display_name}（${u.role_label || u.role}）`;
    $("profMeta").textContent = `账号：${u.username} · 部门：${u.department || "跨境调度部"}`;
  } else if (profBox) {
    profBox.classList.add("hidden");
  }
  modal.classList.remove("hidden");
  setTimeout(() => $("lgUsername")?.focus(), 60);
}

if ($("btnAuthStatus")) $("btnAuthStatus").addEventListener("click", () => openLoginModal());
if ($("btnCloseLogin")) $("btnCloseLogin").addEventListener("click", () => $("loginModal")?.classList.add("hidden"));
if ($("loginModal")) {
  $("loginModal").addEventListener("click", (e) => {
    if (e.target.id === "loginModal") $("loginModal").classList.add("hidden");
  });
}

if ($("loginForm")) {
  $("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = $("loginErrBox");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: $("lgUsername").value.trim(),
          password: $("lgPassword").value,
        }),
      });
      const d = await res.json();
      if (!res.ok || !d.ok) {
        if (errBox) { errBox.style.display = "block"; errBox.textContent = d.error || "账号或密码错误"; }
        return;
      }
      if (d.token) localStorage.setItem("khorgos_session_token", d.token);
      $("lgPassword").value = "";
      $("loginModal").classList.add("hidden");
      showToast("登录成功", `欢迎回来，${d.user.display_name}（${d.user.role_label}）`);
      await loadOverview();
      if (state.activeTab === "enterprise") loadEnterpriseAdminData();
    } catch (err) {
      if (errBox) { errBox.style.display = "block"; errBox.textContent = "登录请求异常：" + err.message; }
    }
  });
}

if ($("btnDoLogout")) {
  $("btnDoLogout").addEventListener("click", async () => {
    await fetchJSON("/api/auth/logout", { method: "POST" }).catch(() => {});
    localStorage.removeItem("khorgos_session_token");
    $("loginModal").classList.add("hidden");
    showToast("已退出登录", "已切换为访客视图");
    loadOverview();
  });
}

function renderEnterpriseState(ov) {
  const ent = ov.enterprise || {};
  const u = ov.current_user || null;

  // 1. White-label company name
  if (ent.company_short_name || ent.company_name) {
    const label = ent.company_short_name || ent.company_name;
    if ($("brandNameText")) $("brandNameText").textContent = label;
    document.title = ent.company_name || label;
  }
  if (ent.company_name && $("qtSeller") && $("qtSeller").value === "霍尔果斯丝路国际物流有限公司") {
    $("qtSeller").value = ent.company_name;
  }

  // 2. Company pinned notice banner
  const nBar = $("companyNoticeBar");
  if (nBar) {
    if (ent.company_notice) {
      nBar.classList.remove("hidden");
      nBar.innerHTML = `<strong>📢 企业内部通知：</strong><span>${escapeHtml(ent.company_notice)}</span>`;
    } else {
      nBar.classList.add("hidden");
    }
  }

  // 3. Toolbar user identity button & sidebar user badge
  if ($("tabUsersCount")) $("tabUsersCount").textContent = ent.user_count || 0;
  if ($("authStatusText")) {
    $("authStatusText").textContent = u ? `${u.display_name}` : "员工登录";
  }

  // 4. Enterprise setup / branding form values
  if ($("entBootstrapCard")) {
    $("entBootstrapCard").classList.toggle("hidden", (ent.user_count || 0) > 0);
  }
  if ($("entCompanyName") && document.activeElement !== $("entCompanyName")) $("entCompanyName").value = ent.company_name || "";
  if ($("entShortName") && document.activeElement !== $("entShortName")) $("entShortName").value = ent.company_short_name || "";
  if ($("entContact") && document.activeElement !== $("entContact")) $("entContact").value = ent.company_contact || "";
  if ($("entBankInfo") && document.activeElement !== $("entBankInfo")) $("entBankInfo").value = ent.company_bank_info || "";
  if ($("entNotice") && document.activeElement !== $("entNotice")) $("entNotice").value = ent.company_notice || "";
  if ($("entRequireLogin")) $("entRequireLogin").checked = Boolean(ent.require_login);
  if ($("entPublicReadonly")) $("entPublicReadonly").checked = ent.public_readonly !== false;
}

async function loadEnterpriseAdminData() {
  const uList = $("entUsersList");
  const aList = $("entAuditList");
  try {
    const [ur, ar] = await Promise.all([
      fetchJSON("/api/enterprise/users"),
      fetchJSON(`/api/enterprise/audit?q=${encodeURIComponent($("entAuditSearch")?.value.trim() || "")}`),
    ]);
    if (uList) {
      const users = ur.users || [];
      if (!users.length) {
        uList.innerHTML = '<div class="empty-box">暂未创建企业员工账号，可在上方初始化管理员后开始添加</div>';
      } else {
        uList.innerHTML = users
          .map((u) => {
            const roleCls = u.role === "admin" ? "pill-blue" : u.role === "operator" ? "tag-low" : "pill-neutral";
            return `
              <div class="note-item" style="${u.active ? "" : "opacity:0.55;"}">
                <div class="note-top">
                  <div>
                    <span class="status-pill ${roleCls}">${escapeHtml(u.role_label)}</span>
                    <strong style="margin-left:6px;color:var(--text);">${escapeHtml(u.display_name)}</strong>
                    <code style="margin-left:6px;font-size:11.5px;color:var(--text-muted);">@${escapeHtml(u.username)}</code>
                    <span style="margin-left:8px;font-size:12px;color:var(--text-muted);">${escapeHtml(u.department || "")}</span>
                  </div>
                  <div class="btn-group">
                    <button class="btn btn-outline btn-sm" onclick="resetUserPass(${u.id}, '${escapeHtml(u.username)}')">重置密码</button>
                    <button class="btn btn-outline btn-sm" onclick="toggleUserActive(${u.id}, ${u.active ? 0 : 1})">${u.active ? "停用" : "启用"}</button>
                    <button class="link-btn" style="color:var(--red)" onclick="deleteEnterpriseUser(${u.id})">删除</button>
                  </div>
                </div>
                <div style="font-size:11.5px;color:var(--text-muted);margin-top:4px;">
                  状态：${u.active ? "正常启用" : "已停用"} · 最近登录：${escapeHtml(u.last_login_at || "尚未登录")}
                </div>
              </div>`;
          })
          .join("");
      }
    }
    if (aList) {
      const logs = ar.logs || [];
      if (!logs.length) {
        aList.innerHTML = '<div class="empty-box">暂无操作审计日志</div>';
      } else {
        aList.innerHTML = logs
          .map(
            (lg) => `
            <div class="note-item" style="padding:8px 12px;">
              <div class="note-top">
                <div>
                  <span class="status-pill pill-neutral">${escapeHtml(lg.action)}</span>
                  <strong style="margin-left:6px;color:var(--text);">${escapeHtml(lg.display_name)}</strong>
                  <span style="margin-left:6px;font-size:12px;color:var(--brand);">${escapeHtml(lg.target || "")}</span>
                </div>
                <span style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(lg.created_at)} · ${escapeHtml(lg.ip_addr || "local")}</span>
              </div>
              ${lg.detail ? `<div style="font-size:12px;color:var(--text-sec);margin-top:3px;">${escapeHtml(lg.detail)}</div>` : ""}
            </div>`
          )
          .join("");
      }
    }
  } catch (err) {
    if (uList) uList.innerHTML = '<div class="empty-box">需要「企业管理员」登录后才能查看与管理员工账号及操作审计日志</div>';
    if (aList) aList.innerHTML = '<div class="empty-box">仅限「企业管理员」查阅审计日志</div>';
  }
}

if ($("entBootstrapForm")) {
  $("entBootstrapForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/auth/bootstrap-admin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_name: $("bsCompany").value.trim(),
        username: $("bsUser").value.trim() || "admin",
        display_name: $("bsName").value.trim() || "企业管理员",
        password: $("bsPass").value,
        enable_login: true,
      }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) return showToast("初始化失败", d.error || "", "high");
    if (d.token) localStorage.setItem("khorgos_session_token", d.token);
    $("bsPass").value = "";
    showToast("企业管理员初始化成功", "已自动登录管理员并开启企业权限管理，可立即添加员工");
    await loadOverview();
    loadEnterpriseAdminData();
  });
}

if ($("entBrandingForm")) {
  $("entBrandingForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await fetchJSON("/api/enterprise/branding", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company_name: $("entCompanyName").value.trim(),
          company_short_name: $("entShortName").value.trim(),
          company_contact: $("entContact").value.trim(),
          company_bank_info: $("entBankInfo").value.trim(),
          company_notice: $("entNotice").value.trim(),
          enterprise_require_login: $("entRequireLogin").checked,
          enterprise_public_readonly: $("entPublicReadonly").checked,
        }),
      });
      showToast("企业定制已保存", "公司抬头、置顶公告与权限策略已向全员同步生效");
      loadOverview();
    } catch (_) {}
  });
}

if ($("entUserForm")) {
  $("entUserForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await fetchJSON("/api/enterprise/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: $("nuUsername").value.trim(),
          display_name: $("nuDisplay").value.trim(),
          role: $("nuRole").value,
          department: $("nuDept").value.trim(),
          password: $("nuPass").value,
        }),
      });
      if (res.ok) {
        $("nuUsername").value = "";
        $("nuDisplay").value = "";
        $("nuPass").value = "";
        showToast("已添加企业员工", `账号 @${res.user.username}（${res.user.role_label}）已生效`);
        loadOverview();
        loadEnterpriseAdminData();
      }
    } catch (err) {
      showToast("添加失败", err.message, "high");
    }
  });
}

window.toggleUserActive = async (id, active) => {
  await fetchJSON(`/api/enterprise/users/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ active }),
  });
  showToast(active ? "账号已启用" : "账号已停用", "");
  loadEnterpriseAdminData();
};
window.resetUserPass = async (id, uname) => {
  const np = window.prompt(`为员工 @${uname} 设置新密码（至少4位）：`);
  if (!np || np.trim().length < 4) return;
  await fetchJSON(`/api/enterprise/users/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: np.trim() }),
  });
  showToast("密码已重置", `员工 @${uname} 请使用新密码登录`);
};
window.deleteEnterpriseUser = async (id) => {
  if (!window.confirm("确认永久删除该员工账号？")) return;
  await fetchJSON(`/api/enterprise/users/${id}`, { method: "DELETE" });
  showToast("员工账号已删除", "");
  loadOverview();
  loadEnterpriseAdminData();
};
if ($("btnRefreshAudit")) $("btnRefreshAudit").addEventListener("click", loadEnterpriseAdminData);
if ($("entAuditSearch")) $("entAuditSearch").addEventListener("input", () => { clearTimeout(window._audT); window._audT = setTimeout(loadEnterpriseAdminData, 250); });

// ---------- v3.0.0: Payment Toggle, Public Client Tracking Link, Statement PDF, Wallboard & Private Gate ----------
window.cycleOrderPayment = async (id, nextStatus) => {
  await fetchJSON(`/api/orders/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ payment_status: nextStatus }),
  });
  showToast("回款状态已更新", nextStatus === "paid" ? "已标记为「已结清」" : nextStatus === "partial" ? "已标记为「已收定金」" : "已重置为「未收款」");
  loadOverview();
};

window.copyTrackLink = async (code) => {
  const url = `${window.location.origin}/track/${encodeURIComponent(code)}`;
  try {
    await navigator.clipboard.writeText(url);
    showToast("客户自助查单链接已复制", `${url}（免登录可查，绝不泄露公司内部成本与毛利）`);
  } catch (_) {
    window.open(url, "_blank");
  }
};

function authUrl(path) {
  const tok = localStorage.getItem("khorgos_session_token") || "";
  const key = localStorage.getItem("khorgos_cloud_key") || "";
  const sep = path.includes("?") ? "&" : "?";
  const qs = [];
  if (tok) qs.push("token=" + encodeURIComponent(tok));
  if (key) qs.push("key=" + encodeURIComponent(key));
  return qs.length ? `${path}${sep}${qs.join("&")}` : path;
}

if ($("btnExportStatement")) {
  $("btnExportStatement").addEventListener("click", () => {
    const client = window.prompt("输入要筛选的客户名称（留空则导出全部发运月度对账单）：", "") || "";
    window.open(authUrl(`/api/export/statement-html?client=${encodeURIComponent(client.trim())}`), "_blank");
  });
}

if ($("btnWallboard")) {
  $("btnWallboard").addEventListener("click", () => {
    const on = document.body.classList.toggle("wallboard-mode");
    $("btnWallboard").innerHTML = on ? "<span>✕ 退出大屏</span>" : "<span>📺 大屏</span>";
    if (on) {
      switchTab("overview");
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else if (document.fullscreenElement) {
      document.exitFullscreen?.().catch(() => {});
    }
  });
}

if ($("gateLoginForm")) {
  $("gateLoginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = $("gateErr");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: $("gateUser").value.trim(),
          password: $("gatePass").value,
        }),
      });
      const d = await res.json();
      if (!res.ok || !d.ok) {
        if (errEl) { errEl.style.display = "block"; errEl.textContent = d.error || "账号或密码错误"; }
        return;
      }
      if (d.token) localStorage.setItem("khorgos_session_token", d.token);
      $("gatePass").value = "";
      $("enterpriseGateOverlay").classList.add("hidden");
      showToast("登录成功", `欢迎进入企业工作台，${d.user.display_name}`);
      loadOverview();
    } catch (err) {
      if (errEl) { errEl.style.display = "block"; errEl.textContent = "登录异常：" + err.message; }
    }
  });
}
if ($("btnRestoreJson") && $("restoreFileInput")) {
  $("btnRestoreJson").addEventListener("click", () => $("restoreFileInput").click());
  $("restoreFileInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const res = await fetchJSON("/api/system/restore", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      const r = res.restored || {};
      showToast("备份恢复成功", `已恢复：设置 ${r.settings || 0} 项、盯盘 ${r.watch_rules || 0} 条、在途单 ${r.active_orders || 0} 条、通讯录 ${r.contacts || 0} 条`);
      loadOverview();
    } catch (err) {
      showToast("恢复失败", "请确认选择的是本程序导出的合法 JSON 备份文件", "high");
    } finally {
      e.target.value = "";
    }
  });
}

// ---------- Actions ----------
$("btnRefresh").addEventListener("click", async () => {
  await fetchJSON("/api/refresh", { method: "POST" });
  showToast("开始刷新", "正在并发同步排号、商品价格、气象、汇率与资讯...");
});

$("btnTogglePause").addEventListener("click", async () => {
  const res = await fetchJSON("/api/polling/toggle", { method: "POST" });
  renderRuntime(res.status);
  showToast(res.paused ? t("statusPaused") : t("statusLive"), "");
});

$("btnExportMd").addEventListener("click", () => {
  window.open("/api/export/markdown", "_blank");
  showToast("已生成简报", "Markdown 汇总简报已开始下载");
});
$("btnExportCsv").addEventListener("click", () => window.open("/api/export/csv", "_blank"));
$("btnAlertBell").addEventListener("click", () => switchTab("alerts"));

async function markAllAlertsRead() {
  await fetchJSON("/api/alerts/read", { method: "POST" });
  loadOverview();
}
$("btnQuickMarkRead").addEventListener("click", markAllAlertsRead);
$("btnMarkAllRead").addEventListener("click", markAllAlertsRead);

async function triggerTestToast() {
  await fetchJSON("/api/alerts/test", { method: "POST" });
  showToast("测试弹窗已触发", "请留意 Windows 右下角系统通知弹窗");
}
$("btnTestToast").addEventListener("click", triggerTestToast);
$("btnSettingsTestToast").addEventListener("click", triggerTestToast);

// ---------- SSE ----------
function connectSSE() {
  if (state.sse) state.sse.close();
  const es = new EventSource("/api/stream");
  state.sse = es;
  es.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "status" || msg.type === "connected") {
        renderRuntime(msg.data);
      } else if (msg.type === "refresh_start") {
        $("liveStatusDot").classList.add("refreshing");
        $("liveStatusText").textContent = t("statusRefreshing");
      } else if (msg.type === "data_updated") {
        loadOverview();
        if (msg.data?.reason === "manual") {
          showToast("数据已更新", `商品 ${msg.data.commodities_count || 0} 种，新增资讯 ${msg.data.new_news_count || 0} 条`);
        }
      } else if (msg.type === "alert") {
        showToast(`预警：${msg.data.title}`, msg.data.message, msg.data.severity);
        loadOverview();
      } else if (msg.type === "note_added" || msg.type === "note_deleted" || msg.type === "custom_price_updated" || msg.type === "rail_shipment_updated" || msg.type === "wechat_updated" || msg.type === "watch_rule_updated" || msg.type === "contact_updated" || msg.type === "order_updated" || msg.type === "quote_updated" || msg.type === "enterprise_updated") {
        loadOverview();
        if (state.activeTab === "wechat") loadWechatStatus();
        if (state.activeTab === "enterprise") loadEnterpriseAdminData();
      }
    } catch (err) {
      console.error("SSE parse error:", err);
    }
  };
  es.onerror = () => {
    es.close();
    setTimeout(connectSSE, 4000);
  };
}

loadOverview();
connectSSE();
