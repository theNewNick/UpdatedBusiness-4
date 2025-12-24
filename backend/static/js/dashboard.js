// dashboard.js — AlphaEdge V2 prototype
// ------------------------------------------------------------
// Goals:
// 1) 8 tiles remain blank until a ticker search
// 2) When searching, tiles show loading spinners until data arrives
// 3) Tiles can expand/collapse (3-row layout: top / middle / bottom)
// 4) News ticker optionally scrolls along the bottom
// 5) Download report button becomes active once an analysis_id exists
// ------------------------------------------------------------

let currentAnalysisId = null;

document.addEventListener("DOMContentLoaded", () => {
  initTileLayout();
  initSearch();
  initChatStub();
});

function initSearch() {
  const input = document.getElementById("ticker-input");
  const btn = document.getElementById("ticker-search-btn");

  function submit() {
    const ticker = (input.value || "").trim().toUpperCase();
    if (!ticker) return;
    startAnalysis(ticker);
  }

  btn.addEventListener("click", submit);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") submit();
  });
}

async function startAnalysis(ticker) {
  // 1) Put every tile into a loading state immediately
  setAllTilesLoading();

  // 2) Kick off an analysis run
  const res = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticker }),
  });

  const data = await res.json();
  if (!res.ok) {
    setAllTilesError(data.error || "Failed to start analysis.");
    return;
  }

  currentAnalysisId = data.analysis_id;

  // 3) Enable report download button
  const dl = document.getElementById("download-report-btn");
  dl.classList.remove("disabled");
  dl.href = `/api/analysis/${currentAnalysisId}/report.pdf`;

  // 4) Load each tile independently (parallel)
  const tileNames = [
    "company_report",
    "financial_analysis",
    "sentiment_analysis",
    "data_visualizations",
    "final_recommendation",
    "chatbot",
    "scenario_analysis",
    "company_info",
  ];

  await Promise.all(tileNames.map(loadTile));

  // 5) Load headlines
  await loadNewsTicker();
}

function setAllTilesLoading() {
  const tileIds = [
    "tile-company_report-full",
    "tile-financial_analysis-full",
    "tile-sentiment_analysis-full",
    "tile-data_visualizations-full",
    "tile-final_recommendation-full",
    "tile-scenario_analysis-full",
    "tile-company_info-full",
  ];

  tileIds.forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.innerHTML = loadingHTML("Loading…");
  });

  // Also update default state placeholders for a quick visual
  document.querySelectorAll(".placeholder-metric").forEach((el) => (el.textContent = "Loading…"));
}

function setAllTilesError(msg) {
  document.querySelectorAll(".tile-content").forEach((el) => {
    el.innerHTML = `<div class="text-danger">${escapeHtml(msg)}</div>`;
  });
}

function loadingHTML(label) {
  return `
    <div class="tile-loading">
      <div class="spinner-border" role="status" aria-hidden="true"></div>
      <div>${escapeHtml(label)}</div>
    </div>
  `;
}

async function loadTile(tileName) {
  const tileEl = document.getElementById(`tile-${tileName}-full`);
  if (!tileEl) return;

  const res = await fetch(`/api/analysis/${currentAnalysisId}/tile/${tileName}`);
  const data = await res.json();

  if (!res.ok) {
    tileEl.innerHTML = `<div class="text-danger">${escapeHtml(data.error || "Error loading tile.")}</div>`;
    return;
  }

  // Render tile-specific content
  tileEl.innerHTML = renderTile(tileName, data);
  updateDefaultState(tileName, data);
}

function updateDefaultState(tileName, apiData) {
  // Small, quick surface-level numbers on default/collapsed states.
  // Keep it intentionally minimal and consistent with “no clutter”.
  const tileRoot = document.getElementById(`tile-${tileName}`);
  if (!tileRoot) return;

  const tile = apiData.tile || {};

  // Replace placeholder metric (default) with something meaningful if present.
  const metricEl = tileRoot.querySelector(".state-default .placeholder-metric");
  const collapsedEl = tileRoot.querySelector(".state-collapsed .tiny-data");

  if (!metricEl || !collapsedEl) return;

  let metric = "—";

  if (tileName === "final_recommendation" && tile.total_score != null) {
    metric = `Score: ${tile.total_score}`;
    const fill = document.getElementById("final-score-gauge-fill");
    if (fill) {
      const pct = Math.max(0, Math.min(100, (tile.total_score / 10) * 100));
      fill.style.width = `${pct}%`;
    }
  } else if (tileName === "company_info" && tile.sector) {
    metric = tile.sector;
  } else if (tileName === "sentiment_analysis" && tile.composite_score != null) {
    metric = `Composite: ${tile.composite_score}`;
  } else if (tileName === "financial_analysis" && tile.intrinsic_value_per_share != null) {
    metric = `$${tile.intrinsic_value_per_share}`;
  } else if (tileName === "company_report" && tile.stock_price != null) {
    metric = `$${tile.stock_price}`;
  }

  metricEl.textContent = metric;
  collapsedEl.textContent = metric;
}

function renderTile(tileName, apiData) {
  const meta = apiData.meta || {};
  const tile = apiData.tile || {};
  const ticker = meta.ticker || "—";

  switch (tileName) {
    case "company_report":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Company Report</div>
        <div class="text-muted small mb-2">Prototype payload. Replace with real company snapshot + key points.</div>
        <div><strong>Summary:</strong> ${escapeHtml(tile.summary || "")}</div>
      `;

    case "financial_analysis":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Financial Analysis</div>
        <div class="text-muted small mb-2">DCF + ratios will be populated from the valuation engine.</div>
        <ul class="mb-0">
          <li><strong>Intrinsic value / share:</strong> ${formatMaybeMoney(tile.intrinsic_value_per_share)}</li>
          <li><strong>DCF intrinsic value:</strong> ${formatMaybeMoney(tile.dcf_intrinsic_value)}</li>
          <li><strong>Stock price:</strong> ${formatMaybeMoney(tile.stock_price)}</li>
        </ul>
      `;

    case "sentiment_analysis":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Sentiment</div>
        <div class="text-muted small mb-2">Composite score from multiple sources.</div>
        <div><strong>Composite:</strong> ${formatMaybe(tile.composite_score)}</div>
        <div class="mt-2 small">
          <div><strong>Earnings call:</strong> ${formatMaybe(tile?.sources?.earnings_call?.score)}</div>
          <div><strong>Industry:</strong> ${formatMaybe(tile?.sources?.industry?.score)}</div>
          <div><strong>Macro:</strong> ${formatMaybe(tile?.sources?.macro?.score)}</div>
        </div>
      `;

    case "data_visualizations":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Visualizations</div>
        <div class="text-muted small">Charts will render here once time-series connectors are wired.</div>
      `;

    case "final_recommendation":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Recommendation</div>
        <div><strong>Recommendation:</strong> ${escapeHtml(tile.recommendation || "—")}</div>
        <div><strong>Score:</strong> ${formatMaybe(tile.total_score)}</div>
        <div class="mt-2 text-muted small">Rationale + factor breakdown will appear here.</div>
      `;

    case "scenario_analysis":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Scenario Analysis</div>
        <div class="text-muted small mb-2">This is where WACC / growth / margins scenario controls will live.</div>
        <div><strong>Base case:</strong> ${escapeHtml(tile?.base_case?.scenario || "Neutral")}</div>
        <div><strong>Intrinsic value / share:</strong> ${formatMaybeMoney(tile?.base_case?.intrinsic_value_per_share)}</div>
      `;

    case "company_info":
      return `
        <div class="mb-2"><strong>${escapeHtml(ticker)}</strong> — Company Info</div>
        <ul class="mb-0">
          <li><strong>Sector:</strong> ${escapeHtml(tile.sector || "—")}</li>
          <li><strong>Industry:</strong> ${escapeHtml(tile.industry || "—")}</li>
          <li><strong>Shares outstanding:</strong> ${formatMaybe(tile.shares_outstanding)}</li>
          <li><strong>WACC:</strong> ${formatMaybe(tile.wacc)}</li>
        </ul>
      `;

    default:
      return `<div class="text-muted">Loaded.</div>`;
  }
}

async function loadNewsTicker() {
  const tickerEl = document.getElementById("news-ticker");
  const content = document.getElementById("news-marquee-content");
  if (!tickerEl || !content) return;

  const res = await fetch(`/api/analysis/${currentAnalysisId}/news`);
  const data = await res.json();
  if (!res.ok) return;

  const headlines = data.headlines || [];
  content.innerHTML = headlines.map(h => `<span class="news-item">${escapeHtml(h)}</span>`).join("");

  if (headlines.length) {
    tickerEl.classList.remove("hidden");
  }
}

function initChatStub() {
  const btn = document.getElementById("chat-send-btn");
  const input = document.getElementById("chat-input");
  const out = document.getElementById("chat-output");

  if (!btn || !input || !out) return;

  btn.addEventListener("click", () => {
    const q = (input.value || "").trim();
    if (!q) return;
    out.innerHTML = `
      <div class="small text-muted">Prototype:</div>
      <div><strong>You:</strong> ${escapeHtml(q)}</div>
      <div class="mt-2"><strong>AI:</strong> Chat pipeline will be wired in after ingestion + retrieval are redesigned.</div>
    `;
  });
}

// ------------------------------------------------------------
// Tile layout: click header to expand into middle row
// ------------------------------------------------------------
function initTileLayout() {
  const tileOrder = [
    "tile-company_report",
    "tile-financial_analysis",
    "tile-sentiment_analysis",
    "tile-data_visualizations",
    "tile-final_recommendation",
    "tile-chatbot",
    "tile-scenario_analysis",
    "tile-company_info",
  ];

  let expandedId = null;

  tileOrder.forEach((id) => {
    const tile = document.getElementById(id);
    if (!tile) return;
    const header = tile.querySelector(".card-header");
    if (!header) return;

    header.addEventListener("click", () => expandTile(id));
  });

  function expandTile(tileId) {
    const grid = document.getElementById("dashboardGrid");

    if (expandedId === tileId) {
      collapseAll();
      expandedId = null;
      return;
    }

    expandedId = tileId;
    grid.classList.add("expanded-layout");

    const others = tileOrder.filter((id) => id !== tileId);
    const top = others.slice(0, 4);
    const bottom = others.slice(4);

    top.forEach((id) => {
      const t = document.getElementById(id);
      if (!t) return;
      t.classList.remove("expanded", "middle-row", "bottom-row", "enlarged");
      t.classList.add("top-row", "collapsed");
    });

    const mid = document.getElementById(tileId);
    mid.classList.remove("top-row", "bottom-row", "collapsed");
    mid.classList.add("middle-row", "expanded", "enlarged");

    bottom.forEach((id) => {
      const t = document.getElementById(id);
      if (!t) return;
      t.classList.remove("expanded", "middle-row", "top-row", "enlarged");
      t.classList.add("bottom-row", "collapsed");
    });
  }

  function collapseAll() {
    const grid = document.getElementById("dashboardGrid");
    grid.classList.remove("expanded-layout");

    tileOrder.forEach((id) => {
      const t = document.getElementById(id);
      if (!t) return;
      t.classList.remove("expanded", "middle-row", "bottom-row", "top-row", "collapsed", "enlarged");
    });
  }
}

// ------------------------------------------------------------
// Helpers
// ------------------------------------------------------------
function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatMaybe(v) {
  if (v === null || v === undefined || v === "") return "—";
  return escapeHtml(v);
}

function formatMaybeMoney(v) {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  if (Number.isFinite(n)) return `$${n.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  return escapeHtml(v);
}
