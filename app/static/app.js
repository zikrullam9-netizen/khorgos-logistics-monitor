/* Khorgos Port International Logistics Workbench — Clean Enterprise Client */

const state = {
  overview: null,
  activeTab: "overview",
  newsCategory: "all",
  newsQuery: "",
  fxRatesMap: { CNY: 1 },
  sse: null,
};

const PAGE_TITLES = {
  overview: ["口岸实时总览看板", "霍尔果斯公路/铁路口岸 · 排号、气象、汇率与政策一体化监测"],
  news: ["政策公告与物流资讯", "海关政策、中欧班列、公路/TIR 与哈方边境动态分类汇总"],
  alerts: ["异常预警与弹窗日志", "放号变动、拥堵约满、极端天气及重点新闻关键词实时提醒"],
  notes: ["一线现场调度台账", "记录报关行、车队群现场通报，导出简报时自动合并"],
  settings: ["数据源状态与系统设置", "配置轮询间隔、弹窗规则、预警词与自定义订阅源"],
};

const CAT_LABELS = {
  customs: "海关政策",
  railway: "中欧班列",
  highway: "公路/TIR",
  kz_border: "哈方边境",
  alert_watch: "排队通报",
  custom_rss: "自定义源",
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
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------- Theme Toggle (Default: Clean Cloud White / Optional: Warm Charcoal Dark) ----------
function applyTheme(theme) {
  const t = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("khorgos_theme_v2", t);
  const label = $("themeToggleText");
  if (label) label.textContent = t === "dark" ? "云白浅色" : "炭灰深色";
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
function switchTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".panel").forEach((p) => {
    p.classList.toggle("active", p.id === `panel-${tabName}`);
  });
  const meta = PAGE_TITLES[tabName];
  if (meta) {
    $("pageTitle").textContent = meta[0];
    $("pageSubtitle").textContent = meta[1];
  }
  if (tabName === "news") loadFilteredNews();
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
async function fetchJSON(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function loadOverview() {
  try {
    const data = await fetchJSON("/api/overview");
    state.overview = data;
    renderAll(data);
  } catch (err) {
    console.error("Failed to load overview:", err);
  }
}

function renderAll(ov) {
  if (ov.edition) {
    const eb = $("editionBadge");
    eb.textContent = ov.edition.code === "cn" ? "中国国内特供版" : "全球多语种版";
    eb.title = ov.edition.desc || "";
    eb.className = `ed-tag ed-${ov.edition.code}`;
    if (ov.app_name) document.title = ov.app_name;
  }
  if (ov.quick_links && ov.quick_links.length) {
    $("quickLinksBar").innerHTML =
      '<span class="quick-lbl">口岸官方直达</span>' +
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
  renderQueueMatrix(ov.queue);
  renderWeather(ov.weather);
  renderFX(ov.fx);
  renderAlerts(ov.alerts || []);
  renderMilestones(ov.milestones || []);
  renderOverviewNews(ov.news || []);
  renderNotes(ov.notes || []);
  renderSettings(ov.settings || {});
  renderFeedHealth(ov);

  const newsCount = (ov.news_counts && ov.news_counts.all) || (ov.news || []).length;
  $("tabNewsCount").textContent = newsCount;
  if (state.activeTab === "news") loadFilteredNews();
}

function renderPlainSummary(ov) {
  const parts = [];
  const pills = [];
  const q = ov.queue;
  const w = ov.weather;
  const fx = ov.fx;

  $("summaryUpdateTag").textContent = ov.runtime?.last_refresh_at
    ? `数据同步于 ${ov.runtime.last_refresh_at.slice(5, 16)}`
    : "正在同步";

  if (q && q.primary) {
    const p = q.primary;
    const alt = (q.ports || []).find(
      (x) => !x.is_primary && (x.today_100mrp > 0 || x.today_1mrp > 0)
    );
    if (p.today_1mrp === 0 && p.today_100mrp === 0) {
      parts.push(
        `霍尔果斯公路口岸当前 <span class="em-red">${escapeHtml(p.status_label)}（拥堵度 ${p.congestion_index}/100）</span>，今日普通/加急排号均已约满，最早可约 <strong>${escapeHtml(p.first_100mrp_date)}</strong>`
      );
      if (alt) {
        parts.push(
          `急货可考虑分流至 <span class="em-green">${escapeHtml(alt.cn_name)}（今日余号 ${alt.today_1mrp + alt.today_100mrp} 个）</span>`
        );
      }
    } else {
      parts.push(
        `霍尔果斯公路口岸当前 <span class="em-green">有余号可约</span>（今日普通号 ${p.today_1mrp} 个，加急号 ${p.today_100mrp} 个）`
      );
    }
    pills.push({
      k: "霍尔果斯排号",
      v: p.status_label,
      c: p.status_level === "critical" ? "var(--red)" : p.status_level === "low" ? "var(--green)" : "var(--amber)",
    });
  }

  if (w && w.nodes && w.nodes.length > 0) {
    const kh = w.nodes[0];
    const riskCls = w.overall_risk === "low" ? "em-green" : w.overall_risk === "medium" ? "em-amber" : "em-red";
    parts.push(
      `霍尔果斯实时气温 <strong>${kh.temp_c}°C ${escapeHtml(kh.weather_desc)}</strong>，沿线气象评估为 <span class="${riskCls}">${escapeHtml(w.overall_risk_label)}</span>`
    );
    pills.push({ k: "霍尔果斯气温", v: `${kh.temp_c}°C ${kh.weather_desc}`, c: "var(--text)" });
  }

  if (fx && fx.rates) {
    const kzt = fx.rates.find((r) => r.code === "KZT");
    if (kzt) {
      parts.push(`结算参考：<strong>100元人民币 ≈ ${Math.round(kzt.rate_per_cny * 100).toLocaleString("zh-CN")} 坚戈</strong>`);
    }
  }

  const totalNews = ov.news_counts?.all || 0;
  if (totalNews > 0) {
    pills.push({ k: "已归档情报", v: `${totalNews} 条`, c: "var(--brand)" });
  }

  $("plainSummaryText").innerHTML = parts.length ? parts.join("；") + "。" : "正在为您采集最新口岸数据...";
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
    txt.textContent = "正在更新数据...";
    $("btnRefresh").disabled = true;
  } else if (rt.paused) {
    dot.classList.add("paused");
    txt.textContent = "自动轮询已暂停";
    $("btnRefresh").disabled = false;
  } else {
    txt.textContent = "实时监测运行中";
    $("btnRefresh").disabled = false;
  }

  $("btnTogglePause").innerHTML = rt.paused ? "<span>恢复轮询</span>" : "<span>暂停轮询</span>";
  $("metaLastRefresh").textContent = rt.last_refresh_at ? rt.last_refresh_at.slice(5, 16) : "同步中";
  $("metaNextRefresh").textContent = rt.paused
    ? "已暂停"
    : rt.next_refresh_at
      ? rt.next_refresh_at.slice(11, 16)
      : "--";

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
  let tagText = "通行顺畅";
  let tagCls = "status-pill tag-low";
  let hint = "整体平稳，可正常发运";
  if (score < 45) {
    ringColor = "#d92d20";
    tagText = "偏堵 · 建议分流";
    tagCls = "status-pill tag-critical";
    hint = "排号紧张，急货关注阿拉山口";
  } else if (score < 70) {
    ringColor = "#d97706";
    tagText = "局部承压";
    tagCls = "status-pill tag-medium";
    hint = "提前约号并留意沿线天气";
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
    $("kpiToday1").textContent = `${p.today_1mrp} 个空位`;
    $("kpiToday100").textContent = `${p.today_100mrp} 个空位`;
    $("kpiFirstSlot").textContent =
      p.first_1mrp_date !== "60天内无空位"
        ? `普通号 ${p.first_1mrp_date}`
        : p.first_100mrp_date !== "60天内无空位"
          ? `加急号 ${p.first_100mrp_date}`
          : "60天内暂无空位";
  }

  const w = ov.weather;
  if (w && w.nodes && w.nodes.length > 0) {
    const kh = w.nodes[0];
    $("kpiTemp").textContent = `${kh.temp_c}°C`;
    $("kpiWeatherDesc").textContent = `${kh.weather_desc} · 体感 ${kh.feels_like_c}°C`;
    $("kpiGust").textContent = kh.gust_kmh ?? "--";
    $("kpiVis").textContent = kh.visibility_km ?? "--";
    const wc = (w.warnings || []).length;
    $("kpiWarnCountText").textContent = wc > 0 ? `${wc} 项气象提醒` : "全部适宜通行";
    $("kpiWeatherTag").textContent = w.overall_risk_label;
    $("kpiWeatherTag").className = `status-pill tag-${w.overall_risk}`;
  }

  const fx = ov.fx;
  if (fx && fx.rates) {
    if (fx.has_boc) {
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

function renderQueueMatrix(queue) {
  const box = $("queueMatrixContainer");
  if (!queue || !queue.ports || queue.ports.length === 0) {
    box.innerHTML = `<div class="empty-box">${escapeHtml(queue?.error || "正在获取 CarGoRuqsat 排队数据...")}</div>`;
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

      const firstDay = p.days && p.days[0] ? p.days[0].date_cn : "今天";
      const midDay = p.days && p.days[29] ? p.days[29].date_cn : "第30天";
      const lastDay = p.days && p.days[p.days.length - 1] ? p.days[p.days.length - 1].date_cn : "第60天";

      const roleBadge = p.is_primary
        ? '<span class="status-pill pill-blue">主力监测口岸</span>'
        : isRec
          ? '<span class="status-pill tag-low">推荐分流备选</span>'
          : `<span class="status-pill pill-neutral">${escapeHtml(p.region || "中哈口岸")}</span>`;

      return `
        <div class="port-item ${p.is_primary ? "primary" : ""} ${isRec ? "recommended" : ""}">
          <div class="port-head">
            <div class="port-left">
              <span class="port-name">${escapeHtml(p.cn_name)}</span>
              ${roleBadge}
              <span class="status-pill tag-${p.status_level}">${escapeHtml(p.status_label)} · 拥堵度 ${p.congestion_index}</span>
            </div>
            <div class="port-chips">
              <span class="p-chip">今日普通号 <strong>${p.today_1mrp}</strong></span>
              <span class="p-chip">今日加急号 <strong>${p.today_100mrp}</strong></span>
              <span class="p-chip">7天余号 <strong>${p.next7_1mrp_total + p.next7_100mrp_total}</strong></span>
              <span class="p-chip">最早可约 <strong style="color:var(--brand)">${escapeHtml(p.first_100mrp_date)}</strong></span>
            </div>
          </div>
          <div class="hm-axis">
            <span>今天：${escapeHtml(firstDay)}</span>
            <span>第30天：${escapeHtml(midDay)}</span>
            <span>第60天：${escapeHtml(lastDay)}</span>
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
      const lvlMap = { 1: "已约满（拥堵）", 2: "名额紧张", 3: "排队适中", 4: "空位宽松" };
      tooltip.innerHTML = `
        <div style="font-weight:800;margin-bottom:5px;color:var(--brand)">${escapeHtml(p.cn_name)}</div>
        <div style="margin-bottom:3px">日期：<strong>${escapeHtml(d.date_cn)}</strong>（${lvlMap[d.level] || ""}）</div>
        <div style="margin-bottom:2px">普通排号 (1 MRP)：<strong>${d.mrp_1} 个空位</strong></div>
        <div>加急排号 (100 MRP)：<strong>${d.mrp_100} 个空位</strong></div>`;
      tooltip.classList.remove("hidden");
      positionTooltip(e);
    });
    cell.addEventListener("mousemove", positionTooltip);
    cell.addEventListener("mouseleave", () => tooltip.classList.add("hidden"));
  });
}

function positionTooltip(e) {
  const tip = $("slotTooltip");
  const x = Math.min(window.innerWidth - 230, e.clientX + 14);
  const y = Math.min(window.innerHeight - 130, e.clientY + 14);
  tip.style.left = `${x}px`;
  tip.style.top = `${y}px`;
}

function renderWeather(weather) {
  const grid = $("weatherNodesGrid");
  if (!weather || !weather.nodes || weather.nodes.length === 0) {
    grid.innerHTML = `<div class="empty-box">${escapeHtml(weather?.error || "正在获取气象数据...")}</div>`;
    return;
  }

  grid.innerHTML = weather.nodes
    .map((n, idx) => {
      const warnsHtml = (n.warnings || []).length
        ? `<div class="w-warns">${n.warnings.map((w) => `<div>注意：${escapeHtml(w)}</div>`).join("")}</div>`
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
              <div class="w-name">第 ${idx + 1} 站 · ${escapeHtml(n.name)}</div>
              <div class="w-role">${escapeHtml(n.role)}</div>
            </div>
            <span class="status-pill tag-${n.risk_level}">${escapeHtml(n.risk_label)}</span>
          </div>
          <div class="w-main">
            <span class="w-temp">${n.temp_c}°C</span>
            <span class="w-desc">${escapeHtml(n.weather_desc)} · 体感 ${n.feels_like_c}°C</span>
          </div>
          <div class="w-chips">
            <span class="w-chip">风速 ${n.wind_kmh} / 阵风 ${n.gust_kmh} km/h</span>
            <span class="w-chip">能见度 ${n.visibility_km ?? "--"} km</span>
            <span class="w-chip">湿度 ${n.humidity_pct ?? "--"}%</span>
          </div>
          ${warnsHtml}
          <div class="w-fc">${fcHtml}</div>
        </div>`;
    })
    .join("");
}

function renderFX(fx) {
  const wrap = $("fxTableWrap");
  if (!fx || !fx.rates || fx.rates.length === 0) {
    wrap.innerHTML = `<div class="empty-box">${escapeHtml(fx?.error || "正在获取实时汇率...")}</div>`;
    return;
  }
  $("fxUpdatedText").textContent = `${fx.source_name || "实时汇率"} · 更新：${fx.source_updated_at || fx.fetched_at}`;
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
          <th>币种与业务用途</th>
          <th>1元人民币可换</th>
          <th>外币折合人民币</th>
          ${hasBoc ? "<th>中行买入 / 卖出价</th>" : "<th>较上次波动</th>"}
        </tr>
      </thead>
      <tbody>
        ${fx.rates
          .map((r) => {
            const hint = FX_HINTS[r.code] || "跨境结算";
            const cls = r.change_pct > 0 ? "fx-up" : r.change_pct < 0 ? "fx-down" : "";
            const sign = r.change_pct > 0 ? "+" : "";
            const bocCell =
              r.boc_buy && r.boc_sell
                ? `<td><span style="color:var(--green);font-weight:700">${r.boc_buy}</span> / <span style="color:var(--red);font-weight:700">${r.boc_sell}</span></td>`
                : `<td style="color:var(--text-dim)">${escapeHtml(r.provider || "国际中间价")}</td>`;
            return `
              <tr>
                <td>
                  <strong>${escapeHtml(r.code)}</strong>
                  <span style="color:var(--text-muted)">${escapeHtml(r.name)}</span>
                  <span class="fx-hint">${hint}</span>
                </td>
                <td><strong>${r.rate_per_cny.toFixed(4)}</strong> ${escapeHtml(r.code)}</td>
                <td>${r.unit} ${escapeHtml(r.code)} = <strong>${r.cny_per_unit.toFixed(4)}</strong> 元</td>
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

function renderAlertItems(alerts, limit) {
  const list = limit ? alerts.slice(0, limit) : alerts;
  if (!list.length) return '<div class="empty-box">当前暂无异常预警，所有通道监控正常</div>';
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
            ${a.link ? ` <a href="${escapeHtml(a.link)}" target="_blank" rel="noopener" style="color:var(--brand);margin-left:6px;font-weight:700">查看详情 ↗</a>` : ""}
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
    box.innerHTML = '<div class="empty-box">等待采集后自动提取最新班列/过货数据</div>';
    return;
  }
  box.innerHTML = items
    .map((m) => {
      const kind = m.metric.includes("列")
        ? "班列突破"
        : m.metric.includes("吨")
          ? "货运总量"
          : m.metric.includes("辆")
            ? "车辆数据"
            : "外贸指标";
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
  if (!items.length) return '<div class="empty-box">暂无匹配的物流资讯或政策公告</div>';
  return items
    .map((it) => {
      const catLabel = CAT_LABELS[it.category] || it.category;
      const tagsHtml = (it.tags || []).map((t) => `<span class="tag-mini">${escapeHtml(t)}</span>`).join("");
      const kwHtml = (it.matched_keywords || [])
        .map((k) => `<span class="tag-kw">预警词：${escapeHtml(k)}</span>`)
        .join("");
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
    box.innerHTML = '<div class="empty-box">暂无现场台账记录，可在左侧录入车队排号或口岸一线反馈</div>';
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
  showToast("已保存台账", "现场情报已写入本地数据库，导出简报时自动附带");
  loadOverview();
});

window.deleteNote = async (id) => {
  await fetchJSON(`/api/notes/${id}`, { method: "DELETE" });
  loadOverview();
};

function renderSettings(s) {
  $("setPollInterval").value = s.poll_interval_minutes ?? 10;
  $("setFxThreshold").value = s.fx_alert_threshold_pct ?? 1.0;
  $("setDesktopNotify").checked = s.desktop_notifications !== false;
  $("setSound").checked = s.sound_enabled !== false;
  $("setMinToTray").checked = s.minimize_to_tray !== false;
  $("setAlertSlot").checked = s.alert_on_slot_release !== false;
  $("setAlertWeather").checked = s.alert_on_weather_risk !== false;
  $("setAlertKeyword").checked = s.alert_on_keyword_hit !== false;
  $("setKeywords").value = (s.alert_keywords || []).join(", ");
  $("setCustomRss").value = (s.custom_rss_urls || []).join("\n");
}

function renderFeedHealth(ov) {
  const list = $("feedHealthList");
  const rows = [
    {
      name: "哈萨克斯坦 CarGoRuqsat 电子排队系统",
      status: ov.queue?.status === "ok" ? "ok" : "error",
      detail: ov.queue?.status === "ok" ? `${ov.queue.ports?.length || 0} 个中哈口岸 × 60天排号` : ov.queue?.error || "等待采集",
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
      desktop_notifications: $("setDesktopNotify").checked,
      sound_enabled: $("setSound").checked,
      minimize_to_tray: $("setMinToTray").checked,
      alert_on_slot_release: $("setAlertSlot").checked,
      alert_on_weather_risk: $("setAlertWeather").checked,
      alert_on_keyword_hit: $("setAlertKeyword").checked,
      alert_keywords: kws,
      custom_rss_urls: rss,
    }),
  });
  showToast("设置已保存", "监测频率与预警规则已生效");
  loadOverview();
});

// ---------- Actions ----------
$("btnRefresh").addEventListener("click", async () => {
  await fetchJSON("/api/refresh", { method: "POST" });
  showToast("开始刷新", "正在并发同步排号、气象、汇率与口岸资讯...");
});

$("btnTogglePause").addEventListener("click", async () => {
  const res = await fetchJSON("/api/polling/toggle", { method: "POST" });
  renderRuntime(res.status);
  showToast(res.paused ? "已暂停自动轮询" : "已恢复自动轮询", res.paused ? "可随时点击右上角「立即刷新」" : "后台定时监测已恢复");
});

$("btnExportMd").addEventListener("click", () => {
  window.open("/api/export/markdown", "_blank");
  showToast("已生成简报", "Markdown 汇总简报已下载，并同步保存在 exports/ 目录");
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
        $("liveStatusText").textContent = "正在更新数据...";
      } else if (msg.type === "data_updated") {
        loadOverview();
        if (msg.data?.reason === "manual") {
          showToast("数据已更新", `新增资讯 ${msg.data.new_news_count || 0} 条，新增预警 ${msg.data.new_alerts_count || 0} 条`);
        }
      } else if (msg.type === "alert") {
        showToast(`预警：${msg.data.title}`, msg.data.message, msg.data.severity);
        loadOverview();
      } else if (msg.type === "note_added" || msg.type === "note_deleted") {
        loadOverview();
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
