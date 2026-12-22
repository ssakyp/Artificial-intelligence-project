import { pickConditionSettings } from "./conditions.js";
import { fetchBenchmark, fetchResearchData, streamLiveTraining } from "./api.js";
import { appState } from "./state.js";

const modalEl = document.getElementById("labModal");
const closeBtn = document.getElementById("labClose");
const tabButtons = [...document.querySelectorAll("[data-lab-tab]")];
const tabPanes = [...document.querySelectorAll("[data-lab-pane]")];

// Arena elements
const arenaScenarioPill = document.getElementById("arenaScenarioPill");
const arenaRunBtn = document.getElementById("arenaRunBtn");
const arenaCpsatCheck = document.getElementById("arenaCpsatCheck");
const arenaBody = document.getElementById("arenaBody");

// Live training elements
const trainForm = document.getElementById("liveTrainForm");
const trainStartBtn = document.getElementById("trainStartBtn");
const trainStopBtn = document.getElementById("trainStopBtn");
const trainDeployBtn = document.getElementById("trainDeployBtn");
const trainPresetsEl = document.getElementById("trainPresets");
const trainProgressEl = document.getElementById("trainProgressBar");
const trainStatsEl = document.getElementById("trainLiveStats");
const trainChartsEl = document.getElementById("trainLiveCharts");
const trainResultEl = document.getElementById("trainResultBanner");

// Research elements
const researchBody = document.getElementById("researchBody");

let callbacks = {};
let cancelStream = null;
let researchCache = null;
let researchCurveMetric = "fresh_on_time_pct";
let researchCurveSmooth = 15;
let activeLabTab = "arena";
let lastArenaSignature = null;
let trainHistory = [];
let trainBaselineNearest = null;
let trainTotalEps = 60;

const TRAIN_PRESETS = Object.freeze({
  fast_dqn: { algo: "dqn", episodes: "60", orders: "60", drivers: "12", fresh_penalty: "-15", reject_prob: "0.1", regime: "mixed", seed: "1002" },
  zero_pen_dqn: { algo: "dqn", episodes: "60", orders: "60", drivers: "12", fresh_penalty: "0", reject_prob: "0.1", regime: "mixed", seed: "1002" },
  fast_qlearn: { algo: "q_learning", episodes: "250", orders: "20", drivers: "5", fresh_penalty: "-15", reject_prob: "0.1", regime: "mixed", seed: "1002" },
});

export function attachLabModal(cbs) {
  callbacks = cbs;
  closeBtn?.addEventListener("click", closeLabModal);
  modalEl?.addEventListener("click", (evt) => {
    if (evt.target === modalEl) closeLabModal();
  });

  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchLabTab(btn.dataset.labTab));
  });

  arenaRunBtn?.addEventListener("click", () => void runArenaBenchmark());
  arenaBody?.addEventListener("click", (evt) => {
    const watchBtn = evt.target.closest("button[data-watch-policy]");
    if (!watchBtn) return;
    const policyId = watchBtn.dataset.watchPolicy;
    closeLabModal();
    callbacks.onSelectPolicy?.(policyId);
  });

  trainPresetsEl?.addEventListener("click", (evt) => {
    const btn = evt.target.closest("button[data-train-preset]");
    if (!btn) return;
    const preset = TRAIN_PRESETS[btn.dataset.trainPreset];
    if (!preset || !trainForm) return;
    Object.entries(preset).forEach(([k, v]) => {
      if (trainForm.elements[k]) trainForm.elements[k].value = v;
    });
  });

  trainForm?.addEventListener("submit", (evt) => {
    evt.preventDefault();
    startLiveTraining();
  });
  trainStopBtn?.addEventListener("click", stopLiveTraining);
  trainDeployBtn?.addEventListener("click", () => {
    const meta = appState.liveAgentMeta;
    if (!meta) return;
    closeLabModal();
    callbacks.onDeployLiveAgent?.(meta);
  });

  researchBody?.addEventListener("click", (evt) => {
    const metricBtn = evt.target.closest("button[data-curve-metric]");
    if (metricBtn) {
      researchCurveMetric = metricBtn.dataset.curveMetric;
      renderResearchView();
    }
  });
  researchBody?.addEventListener("input", (evt) => {
    if (evt.target.id === "researchSmoothSlider") {
      researchCurveSmooth = Number(evt.target.value);
      renderResearchView();
    }
  });
}

export function isLabModalOpen() {
  return Boolean(modalEl && !modalEl.hidden);
}

export function openLabModal(tab = "arena") {
  if (!modalEl) return;
  modalEl.hidden = false;
  syncArenaHeader();
  switchLabTab(tab);
}

export function closeLabModal() {
  if (!modalEl) return;
  stopLiveTraining();
  modalEl.hidden = true;
}

function switchLabTab(tab) {
  activeLabTab = tab;
  tabButtons.forEach((btn) => {
    const active = btn.dataset.labTab === tab;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  tabPanes.forEach((pane) => {
    pane.hidden = pane.dataset.labPane !== tab;
  });

  if (tab === "arena") {
    const sig = JSON.stringify(callbacks.getScenario?.() ?? {});
    if (sig !== lastArenaSignature) void runArenaBenchmark();
  } else if (tab === "research") {
    void loadAndRenderResearch();
  }
}

function syncArenaHeader() {
  const s = callbacks.getScenario?.();
  if (!s || !arenaScenarioPill) return;
  const capNote = Number(s.max_trips) > 0 ? ` · cap ${s.max_trips}/drv` : "";
  arenaScenarioPill.textContent = `${s.orders} ord · ${s.drivers} drv · ${s.regime} · rej ${Math.round(Number(s.reject_prob) * 100)}% · pen ${s.fresh_penalty} · seed ${s.seed}${capNote} · ${s.mode}`;
}

async function runArenaBenchmark() {
  const scenario = callbacks.getScenario?.();
  if (!scenario || !arenaBody) return;
  syncArenaHeader();
  const withCpsat = Boolean(arenaCpsatCheck?.checked);
  arenaRunBtn.disabled = true;
  arenaRunBtn.textContent = "Running…";
  arenaBody.innerHTML = `<div class="lab-loading"><span class="lab-spinner"></span>Running all models on seed ${scenario.seed}…</div>`;

  try {
    const result = await fetchBenchmark({
      orders: Number(scenario.orders),
      drivers: Number(scenario.drivers),
      k: Number(scenario.k),
      fresh_penalty: Number(scenario.fresh_penalty),
      reject_prob: Number(scenario.reject_prob),
      regime: scenario.regime,
      seed: Number(scenario.seed),
      max_trips: Number(scenario.max_trips ?? 0),
      ...pickConditionSettings(scenario),
      with_cpsat: withCpsat,
    });
    lastArenaSignature = JSON.stringify(scenario);
    renderArenaResults(result);
  } catch (error) {
    arenaBody.innerHTML = `<p class="run-error">${error.message}</p>`;
  } finally {
    arenaRunBtn.disabled = false;
    arenaRunBtn.textContent = "Run All";
  }
}

function renderArenaResults({ oracle, rows, total_ms }) {
  const oracleBanner = oracle
    ? `<div class="arena-oracle-card">
         <span class="oracle-tag">CP-SAT offline reference</span>
         <div class="arena-oracle-metrics">
           <span><strong>${oracle.fresh_on_time_pct.toFixed(1)}%</strong> fresh</span>
           <span><strong>${oracle.food_wasted_units.toFixed(0)}</strong> wasted</span>
           <span><strong>${oracle.km_per_unit.toFixed(1)}</strong> km/u</span>
         </div>
       </div>`
    : "";

  const nearestRow = rows.find((r) => r.id === "nearest");
  const nearestFresh = nearestRow?.metrics?.fresh_on_time_pct ?? 0;

  arenaBody.innerHTML = `
    ${oracleBanner}
    <div class="arena-table-wrap">
      <table class="arena-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Model</th>
            <th>Fresh Rescued</th>
            <th>vs Nearest</th>
            <th>Wasted</th>
            <th>Held</th>
            <th>Gini</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map((row, idx) => {
              const m = row.metrics;
              const delta = m.fresh_on_time_pct - nearestFresh;
              const deltaCls = delta > 0.5 ? "is-better" : (delta < -0.5 ? "is-worse" : "is-even");
              const deltaStr = row.id === "nearest" ? "baseline" : `${delta >= 0 ? "+" : ""}${delta.toFixed(1)}%`;
              const barCls = row.group === "live" ? "is-live" : (row.group === "rl" ? "is-rl" : (row.group === "ablation" ? "is-ablation" : "is-heur"));
              return `
                <tr class="${idx === 0 ? "is-winner" : ""}">
                  <td class="mono">${idx === 0 ? "★" : idx + 1}</td>
                  <td>
                    <div class="arena-pol-cell">
                      <strong>${row.label}</strong>
                      <span class="arena-group-pill ${barCls}">${row.group}</span>
                    </div>
                  </td>
                  <td>
                    <div class="arena-bar-cell">
                      <span class="arena-bar-track"><span class="arena-bar-fill ${barCls}" style="width: ${Math.min(100, m.fresh_on_time_pct)}%"></span></span>
                      <strong class="mono">${m.fresh_on_time_pct.toFixed(1)}%</strong>
                    </div>
                  </td>
                  <td><span class="arena-delta ${deltaCls}">${deltaStr}</span></td>
                  <td class="mono">${m.food_wasted_units.toFixed(0)} u</td>
                  <td class="mono">${m.wait_pct.toFixed(0)}%</td>
                  <td class="mono">${m.workload_gini.toFixed(2)}</td>
                  <td><button type="button" class="arena-watch-btn" data-watch-policy="${row.id}">Map →</button></td>
                </tr>
              `;
            })
            .join("")}
        </tbody>
      </table>
    </div>
    <p class="arena-meta-row">Evaluated ${rows.length} models in <strong>${(total_ms / 1000).toFixed(2)}s</strong></p>
  `;
}

/* ================= LIVE TRAINING STUDIO ================= */

function startLiveTraining() {
  if (!trainForm) return;
  stopLiveTraining();

  const params = {
    ...Object.fromEntries(new FormData(trainForm).entries()),
    ...pickConditionSettings(callbacks.getScenario()),
  };
  trainHistory = [];
  trainBaselineNearest = null;
  trainTotalEps = Number(params.episodes) || 60;

  trainStartBtn.disabled = true;
  trainStopBtn.hidden = false;
  trainDeployBtn.hidden = true;
  trainResultEl.hidden = true;
  if (trainProgressEl) trainProgressEl.style.width = "0%";
  if (trainStatsEl) {
    trainStatsEl.innerHTML = `<div class="train-stat"><span>Status</span><strong>Initializing PyTorch…</strong></div>`;
  }
  if (trainChartsEl) {
    trainChartsEl.innerHTML = `<div class="lab-loading"><span class="lab-spinner"></span>Starting live reinforcement learning loop…</div>`;
  }

  cancelStream = streamLiveTraining(params, {
    onStart(info) {
      trainBaselineNearest = info.baseline_nearest;
      trainTotalEps = info.episodes;
      renderLiveTrainStats({ ep: 0, total: info.episodes, epsilon: 1.0, fresh_pct: 0, reward: 0, defer_pct: 0, elapsed_sec: 0 });
    },
    onProgress(frame) {
      trainHistory.push(frame);
      const pct = Math.min(100, (frame.ep / Math.max(1, frame.total)) * 100);
      if (trainProgressEl) trainProgressEl.style.width = `${pct.toFixed(1)}%`;
      renderLiveTrainStats(frame);
      renderLiveTrainCharts();
    },
    onDone(payload) {
      cancelStream = null;
      trainStartBtn.disabled = false;
      trainStopBtn.hidden = true;
      appState.liveAgentMeta = payload.meta;
      callbacks.onLiveAgentReady?.(payload.meta);

      const fm = payload.final_metrics;
      const bm = payload.baseline_nearest;
      const d = payload.delta_fresh_pct;
      const cls = d >= 0 ? "is-better" : "is-worse";
      trainResultEl.hidden = false;
      trainResultEl.className = `train-result-banner ${cls}`;
      trainResultEl.innerHTML = `
        <strong>✓ Trained in ${payload.meta.elapsed_sec}s: ${fm.fresh_on_time_pct.toFixed(1)}% fresh vs Nearest ${bm.fresh_on_time_pct.toFixed(1)}% (${d >= 0 ? "+" : ""}${d.toFixed(1)}%)</strong>
        <span> · ${fm.wait_pct.toFixed(0)}% held · Click <strong>Show on Map →</strong> to watch it live.</span>
      `;
      trainDeployBtn.hidden = false;
      lastArenaSignature = null; // refresh arena next time to include live_trained
    },
    onError(err) {
      cancelStream = null;
      trainStartBtn.disabled = false;
      trainStopBtn.hidden = true;
      trainResultEl.hidden = false;
      trainResultEl.className = "train-result-banner is-worse";
      trainResultEl.innerHTML = `<strong>Training interrupted:</strong> ${err.message}`;
    },
  });
}

function stopLiveTraining() {
  if (cancelStream) {
    cancelStream();
    cancelStream = null;
  }
  if (trainStartBtn) trainStartBtn.disabled = false;
  if (trainStopBtn) trainStopBtn.hidden = true;
}

function renderLiveTrainStats(frame) {
  if (!trainStatsEl) return;
  const nearText = trainBaselineNearest ? `${trainBaselineNearest.fresh_on_time_pct.toFixed(1)}%` : "—";
  trainStatsEl.innerHTML = `
    <div class="train-stat"><span>Episode</span><strong>${frame.ep} / ${frame.total}</strong></div>
    <div class="train-stat"><span>Fresh On-Time</span><strong class="accent-policy">${frame.fresh_pct.toFixed(1)}%</strong></div>
    <div class="train-stat"><span>Nearest Target</span><strong class="accent-base">${nearText}</strong></div>
    <div class="train-stat"><span>Exploration ε</span><strong>${frame.epsilon.toFixed(2)}</strong></div>
    <div class="train-stat"><span>Defer Rate</span><strong>${frame.defer_pct.toFixed(0)}%</strong></div>
    <div class="train-stat"><span>Elapsed</span><strong>${frame.elapsed_sec.toFixed(1)}s</strong></div>
  `;
}

function renderLiveTrainCharts() {
  if (!trainChartsEl || trainHistory.length < 2) return;
  const freshPoints = trainHistory.map((d) => ({ x: d.ep, y: d.fresh_pct }));
  const rewardPoints = trainHistory.map((d) => ({ x: d.ep, y: d.reward }));
  const nearestFresh = trainBaselineNearest?.fresh_on_time_pct ?? null;
  const nearestReward = trainBaselineNearest?.episode_reward ?? null;

  trainChartsEl.innerHTML = `
    <div class="live-chart-card">
      <div class="live-chart-head">
        <h4>Fresh Food On-Time (%)</h4>
        <span class="micro-tag">Rolling avg + raw</span>
      </div>
      ${buildLineSvg({
        points: freshPoints,
        xMax: trainTotalEps,
        yMin: 0,
        yMax: 100,
        refY: nearestFresh,
        refLabel: nearestFresh !== null ? `Nearest ${nearestFresh.toFixed(0)}%` : null,
        color: "var(--policy)",
        smoothWindow: Math.max(3, Math.round(trainHistory.length / 8)),
        unit: "%",
      })}
    </div>
    <div class="live-chart-card">
      <div class="live-chart-head">
        <h4>Episode Reward</h4>
        <span class="micro-tag">MDP return</span>
      </div>
      ${buildLineSvg({
        points: rewardPoints,
        xMax: trainTotalEps,
        refY: nearestReward,
        refLabel: nearestReward !== null ? `Nearest ${nearestReward.toFixed(0)}` : null,
        color: "var(--oracle)",
        smoothWindow: Math.max(3, Math.round(trainHistory.length / 8)),
        unit: "",
      })}
    </div>
  `;
}

/* ================= 30-SEED RESEARCH LAB ================= */

async function loadAndRenderResearch() {
  if (!researchBody) return;
  if (researchCache) {
    renderResearchView();
    return;
  }
  researchBody.innerHTML = `<div class="lab-loading"><span class="lab-spinner"></span>Loading 30-seed benchmarks &amp; training logs…</div>`;
  try {
    researchCache = await fetchResearchData();
    renderResearchView();
  } catch (error) {
    researchBody.innerHTML = `<p class="run-error">${error.message}</p>`;
  }
}

function buildRealisticCards(rows) {
  return ["ideal", "realistic"]
    .map((mode) => {
      const bars = rows.filter((row) => row.n_orders === 100 && row.mode === mode).map(buildRealisticBar).join("");
      const title = mode === "ideal" ? "Ideal Conditions" : "Realistic Conditions";
      return bars === "" ? "" : `<div class="res-subcard"><h4>${title} (100 ord · 30 seeds)</h4>${bars}</div>`;
    })
    .join("");
}

function buildRealisticBar({ policy, fresh_on_time_pct_mean: freshPercent }) {
  const barClass = policy === "Nearest Driver" ? "is-heur" : "is-rl";
  return `
    <div class="res-bar-row">
      <span class="res-bar-name">${policy}</span>
      <span class="res-bar-track"><span class="res-bar-fill ${barClass}" style="width: ${freshPercent}%"></span></span>
      <strong class="mono">${freshPercent.toFixed(1)}%</strong>
    </div>
  `;
}

function renderResearchView() {
  if (!researchCache || !researchBody) return;
  const { training_curves: curves, summary_30_seeds: s30, summary_regimes: sReg, summary_ablation: sAbl, summary_realistic: realisticRows } = researchCache;

  const curveSpecs = [
    { key: "dqn_100", label: "Pair-Scoring DQN (100 ord)", color: "#ff7b5c" },
    { key: "dqn_100_no_fresh_feat", label: "Ablation: No Fresh Feat", color: "#fbbf24" },
    { key: "dqn_100_no_spoil_pen", label: "Ablation: No Spoil Pen", color: "#a78bfa" },
    { key: "q_learning_20", label: "Tabular Q-Learning (20 ord, scaled)", color: "#2dd4bf" },
  ].filter((c) => curves[c.key]?.[researchCurveMetric]?.length);

  const curveSvg = buildMultiCurveSvg({
    series: curveSpecs.map((spec) => ({
      ...spec,
      values: curves[spec.key][researchCurveMetric],
    })),
    smoothWindow: researchCurveSmooth,
    isPct: researchCurveMetric === "fresh_on_time_pct",
  });

  const scales = [20, 100, 500];
  const scaleCards = scales
    .map((n) => {
      const subset = s30.filter((r) => r.n_orders === n);
      if (!subset.length) return "";
      return `
        <div class="res-subcard">
          <h4>${n} Orders (30 seeds)</h4>
          ${subset
            .map((r) => {
              const isDqn = r.policy.includes("DQN");
              const isOracle = r.policy.includes("CP-SAT");
              const isQl = r.policy.includes("Q-Learning");
              const cls = isOracle ? "is-oracle" : (isDqn ? "is-rl" : (isQl ? "is-live" : "is-heur"));
              return `
                <div class="res-bar-row">
                  <span class="res-bar-name">${r.policy.replace(" (Oracle)", "")}</span>
                  <span class="res-bar-track"><span class="res-bar-fill ${cls}" style="width: ${Math.min(100, r.fresh_on_time_pct_mean)}%"></span></span>
                  <strong class="mono">${r.fresh_on_time_pct_mean.toFixed(1)}%</strong>
                </div>
              `;
            })
            .join("")}
        </div>
      `;
    })
    .join("");

  const regimeHtml = ["quiet", "busy"]
    .map((reg) => {
      const subset = sReg.filter((r) => r.regime === reg);
      return `
        <div class="res-subcard">
          <h4>${reg === "quiet" ? "Quiet Hours" : "Busy Rush Hours"} (100 ord)</h4>
          ${subset
            .map((r) => {
              const cls = r.policy.includes("CP-SAT") ? "is-oracle" : (r.policy.includes("DQN") ? "is-rl" : "is-heur");
              return `
                <div class="res-bar-row">
                  <span class="res-bar-name">${r.policy.replace(" (Oracle)", "")}</span>
                  <span class="res-bar-track"><span class="res-bar-fill ${cls}" style="width: ${Math.min(100, r.fresh_on_time_pct_mean)}%"></span></span>
                  <strong class="mono">${r.fresh_on_time_pct_mean.toFixed(1)}%</strong>
                </div>
              `;
            })
            .join("")}
        </div>
      `;
    })
    .join("");

  const ablationHtml = `
    <div class="res-subcard">
      <h4>Remove-One-Part Ablation (100 ord · 30 seeds)</h4>
      ${sAbl
        .map((r) => {
          const cls = r.variant === "Full DQN" ? "is-rl" : (r.variant === "Nearest Driver" ? "is-heur" : "is-ablation");
          return `
            <div class="res-bar-row is-wide">
              <span class="res-bar-name">${r.variant}</span>
              <span class="res-bar-track"><span class="res-bar-fill ${cls}" style="width: ${Math.min(100, r.fresh_on_time_pct_mean)}%"></span></span>
              <strong class="mono">${r.fresh_on_time_pct_mean.toFixed(1)}%</strong>
              <span class="res-defer-tag">defer ${r.wait_pct_mean.toFixed(0)}%</span>
            </div>
          `;
        })
        .join("")}
    </div>
  `;

  researchBody.innerHTML = `
    <div class="res-curve-card">
      <div class="res-curve-head">
        <div>
          <h4>Saved Training Convergence Curves</h4>
          <p class="res-sub">Loaded directly from <code>results/training_curves.json</code> (normalized 0–100% progress)</p>
        </div>
        <div class="res-curve-controls">
          <div class="chart-mode-bar">
            <button type="button" class="chart-mode-btn${researchCurveMetric === "fresh_on_time_pct" ? " is-active" : ""}" data-curve-metric="fresh_on_time_pct">Fresh %</button>
            <button type="button" class="chart-mode-btn${researchCurveMetric === "rewards" ? " is-active" : ""}" data-curve-metric="rewards">Reward</button>
          </div>
          <label class="res-smooth">
            Smooth <strong>${researchCurveSmooth}</strong>
            <input id="researchSmoothSlider" type="range" min="1" max="35" step="2" value="${researchCurveSmooth}" />
          </label>
        </div>
      </div>
      ${curveSvg}
      <div class="res-legend">
        ${curveSpecs.map((s) => `<span><i style="background:${s.color}"></i>${s.label}</span>`).join("")}
      </div>
    </div>

    <div class="res-grid-3">${scaleCards}</div>
    <div class="res-grid-2">${regimeHtml}</div>
    <div class="res-grid-2">${buildRealisticCards(realisticRows)}</div>
    ${ablationHtml}
  `;
}

/* ================= SVG CHART HELPERS ================= */

function rollingMean(values, win) {
  const w = Math.max(1, win);
  return values.map((_, idx) => {
    const start = Math.max(0, idx - w + 1);
    let sum = 0;
    for (let i = start; i <= idx; i++) sum += values[i];
    return sum / (idx - start + 1);
  });
}

function buildLineSvg({ points, xMax, yMin = null, yMax = null, refY = null, refLabel = null, color, smoothWindow = 5, unit = "" }) {
  const W = 420;
  const H = 175;
  const m = { top: 14, right: 16, bottom: 24, left: 38 };
  const ys = points.map((p) => p.y);
  if (refY !== null) ys.push(refY);
  const lo = yMin !== null ? yMin : Math.floor(Math.min(...ys) - 10);
  const hi = yMax !== null ? yMax : Math.ceil(Math.max(...ys) + 10);
  const spanY = Math.max(1, hi - lo);
  const toX = (x) => m.left + (x / Math.max(1, xMax)) * (W - m.left - m.right);
  const toY = (y) => H - m.bottom - ((y - lo) / spanY) * (H - m.top - m.bottom);

  const smoothVals = rollingMean(points.map((p) => p.y), smoothWindow);
  const rawPath = points.map((p, i) => `${i === 0 ? "M" : "L"}${toX(p.x).toFixed(1)},${toY(p.y).toFixed(1)}`).join("");
  const smoothPath = points.map((p, i) => `${i === 0 ? "M" : "L"}${toX(p.x).toFixed(1)},${toY(smoothVals[i]).toFixed(1)}`).join("");

  const yTicks = [lo, lo + spanY * 0.5, hi];
  const grid = yTicks
    .map((val) => {
      const y = toY(val).toFixed(1);
      return `<line x1="${m.left}" x2="${W - m.right}" y1="${y}" y2="${y}" class="svg-grid-line" />
              <text x="${m.left - 6}" y="${Number(y) + 3}" class="svg-axis-label" text-anchor="end">${Math.round(val)}${unit}</text>`;
    })
    .join("");

  const refSvg = refY !== null
    ? `<line x1="${m.left}" x2="${W - m.right}" y1="${toY(refY).toFixed(1)}" y2="${toY(refY).toFixed(1)}" class="svg-ref-line" />
       <text x="${W - m.right - 2}" y="${(toY(refY) - 4).toFixed(1)}" class="svg-ref-label" text-anchor="end">${refLabel}</text>`
    : "";

  const last = points[points.length - 1];
  const lastSmooth = smoothVals[smoothVals.length - 1];

  return `
    <svg class="lab-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      ${grid}
      ${refSvg}
      <path d="${rawPath}" fill="none" stroke="${color}" stroke-width="1.2" opacity="0.28" />
      <path d="${smoothPath}" fill="none" stroke="${color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
      <circle cx="${toX(last.x).toFixed(1)}" cy="${toY(lastSmooth).toFixed(1)}" r="4" fill="${color}" stroke="var(--surface)" stroke-width="2" />
      <text x="${m.left}" y="${H - 6}" class="svg-axis-label">Ep 1</text>
      <text x="${W - m.right}" y="${H - 6}" class="svg-axis-label" text-anchor="end">Ep ${xMax}</text>
    </svg>
  `;
}

function buildMultiCurveSvg({ series, smoothWindow, isPct }) {
  const W = 820;
  const H = 200;
  const m = { top: 14, right: 20, bottom: 26, left: 42 };
  const smoothed = series.map((s) => ({ ...s, vals: rollingMean(s.values, smoothWindow) }));
  const allVals = smoothed.flatMap((s) => s.vals);
  const lo = isPct ? 0 : Math.floor(Math.min(...allVals) - 10);
  const hi = isPct ? 100 : Math.ceil(Math.max(...allVals) + 10);
  const spanY = Math.max(1, hi - lo);
  const toX = (frac) => m.left + frac * (W - m.left - m.right);
  const toY = (y) => H - m.bottom - ((y - lo) / spanY) * (H - m.top - m.bottom);

  const yTicks = isPct ? [0, 25, 50, 75, 100] : [lo, lo + spanY * 0.5, hi];
  const grid = yTicks
    .map((val) => {
      const y = toY(val).toFixed(1);
      return `<line x1="${m.left}" x2="${W - m.right}" y1="${y}" y2="${y}" class="svg-grid-line" />
              <text x="${m.left - 6}" y="${Number(y) + 3}" class="svg-axis-label" text-anchor="end">${Math.round(val)}${isPct ? "%" : ""}</text>`;
    })
    .join("");

  const paths = smoothed
    .map((s) => {
      const n = Math.max(1, s.vals.length - 1);
      // Subsample up to 120 points for crisp SVG rendering
      const step = Math.max(1, Math.floor(s.vals.length / 120));
      const dParts = [];
      for (let i = 0; i < s.vals.length; i += step) {
        dParts.push(`${dParts.length === 0 ? "M" : "L"}${toX(i / n).toFixed(1)},${toY(s.vals[i]).toFixed(1)}`);
      }
      if ((s.vals.length - 1) % step !== 0) {
        dParts.push(`L${toX(1).toFixed(1)},${toY(s.vals[s.vals.length - 1]).toFixed(1)}`);
      }
      return `<path d="${dParts.join("")}" fill="none" stroke="${s.color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />`;
    })
    .join("");

  const xTicks = [0, 0.25, 0.5, 0.75, 1]
    .map((f) => `<text x="${toX(f).toFixed(1)}" y="${H - 6}" class="svg-axis-label" text-anchor="middle">${Math.round(f * 100)}%</text>`)
    .join("");

  return `<svg class="lab-svg is-wide" viewBox="0 0 ${W} ${H}">${grid}${paths}${xTicks}</svg>`;
}
