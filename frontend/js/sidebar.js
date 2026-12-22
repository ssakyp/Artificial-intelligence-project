import { appState, getInspectedDecision } from "./state.js";
import { formatNumber, formatSignedNumber, formatTime } from "./format.js";
import { Icon, buildIconUrl } from "./icons.js";
import { describeIncident } from "./conditions.js";
import { bindWhatIfControls, buildWhatIfMarkup, clearWhatIfPreview } from "./whatif.js";

const VISIBLE_DECISION_COUNT = 24;
const DECISION_ICON_SIZE = 16;

const BetterWhen = Object.freeze({ Higher: "higher", Lower: "lower" });
const Outcome = Object.freeze({ Better: "better", Worse: "worse", Even: "even" });

const DecisionType = Object.freeze({
  Closest: "nearest",
  Alternative: "alt_driver",
  Hold: "defer",
  Declined: "rejected",
});

const COMPARED_METRICS = Object.freeze([
  { key: "food_wasted_units", label: "Food wasted", unit: " u", differenceUnit: " u", scaleMax: null, betterWhen: BetterWhen.Lower },
  { key: "avg_delivery_time_min", label: "Avg time", unit: "m", differenceUnit: "m", scaleMax: null, betterWhen: BetterWhen.Lower },
  { key: "km_per_unit", label: "Km / unit", unit: " km", differenceUnit: " km", scaleMax: null, betterWhen: BetterWhen.Lower },
  { key: "overall_delivered_pct", label: "All orders", unit: "%", differenceUnit: " pts", scaleMax: 100, betterWhen: BetterWhen.Higher },
]);

const resultsElement = document.getElementById("results");
const heroScoreboardElement = document.getElementById("heroScoreboard");
const metricGridElement = document.getElementById("metricGrid");
const comparisonBodyElement = document.querySelector("#comparison tbody");
const verdictElement = document.getElementById("verdict");
const verdictDeltaPillElement = document.getElementById("verdictDeltaPill");
const impactStripElement = document.getElementById("impactStrip");
const oracleBannerElement = document.getElementById("oracleBanner");
const behaviorPanelElement = document.getElementById("behaviorPanel");
const workloadPanelElement = document.getElementById("workloadPanel");
const decisionInspectorElement = document.getElementById("decisionInspector");
const inspectorTipElement = document.getElementById("inspectorTip");
const decisionFiltersElement = document.getElementById("decisionFilters");
const decisionFeedElement = document.getElementById("decisionFeed");
const decisionEmptyElement = document.getElementById("decisionEmpty");
const xaiTabCountElement = document.getElementById("xaiTabCount");

let renderedFeedSignature = null;
let renderedInspectorKey = null;
let feedCallbacks = {};

export function renderComparison({ policyName, baselineName, policyMetrics, baselineMetrics, oracle, selected, baseline }) {
  const comparisons = COMPARED_METRICS.map((metric) => compareMetric(metric, { policyMetrics, baselineMetrics }));
  resultsElement.querySelectorAll("[data-policy-heading]").forEach((element) => { element.textContent = policyName.short; });
  resultsElement.querySelectorAll("[data-baseline-heading]").forEach((element) => { element.textContent = baselineName.short; });

  renderHeroScoreboard({ policyName, baselineName, policyMetrics, baselineMetrics, selected, baseline });
  metricGridElement.innerHTML = comparisons.map((comparison) => buildMetricTile(comparison, policyName, baselineName)).join("");
  comparisonBodyElement.innerHTML = comparisons.map(buildComparisonRow).join("");
  renderOracleBanner(oracle);
  renderBehaviorAnalytics(selected);
  renderWorkloadFairness(selected, baseline);
}

function renderHeroScoreboard({ policyName, baselineName, policyMetrics, baselineMetrics, selected, baseline }) {
  const polPct = policyMetrics.fresh_on_time_pct;
  const basePct = baselineMetrics.fresh_on_time_pct;
  const diff = polPct - basePct;
  const outcome = diff === 0 ? Outcome.Even : (diff > 0 ? Outcome.Better : Outcome.Worse);

  if (verdictDeltaPillElement) {
    verdictDeltaPillElement.className = `verdict-delta-pill is-${outcome}`;
    verdictDeltaPillElement.textContent = diff === 0 ? "Tied" : `${formatSignedNumber(diff)}%`;
  }

  const totalFresh = selected.orders.filter((o) => o.fresh).length;
  const polFresh = selected.orders.filter((o) => o.fresh && selected.outcomes[o.id]?.status === "delivered");
  const baseFresh = baseline.orders.filter((o) => o.fresh && baseline.outcomes[o.id]?.status === "delivered");

  if (heroScoreboardElement) {
    heroScoreboardElement.innerHTML = `
      <div class="score-side is-policy">
        <span class="score-name">${policyName.short}</span>
        <strong class="score-big">${formatNumber(polPct)}%</strong>
        <span class="score-sub">${polFresh.length}/${totalFresh} fresh</span>
      </div>
      <span class="score-vs">vs</span>
      <div class="score-side is-baseline">
        <span class="score-name">${baselineName.short}</span>
        <strong class="score-big">${formatNumber(basePct)}%</strong>
        <span class="score-sub">${baseFresh.length}/${totalFresh} fresh</span>
      </div>
    `;
  }

  const extraOrders = polFresh.length - baseFresh.length;
  const extraUnits = polFresh.reduce((s, o) => s + o.qty, 0) - baseFresh.reduce((s, o) => s + o.qty, 0);
  if (verdictElement) {
    if (extraOrders > 0) verdictElement.textContent = `Rescued ${extraOrders} more fresh orders (${extraUnits} extra units).`;
    else if (extraOrders < 0) verdictElement.textContent = `${Math.abs(extraOrders)} fewer fresh orders than ${baselineName.short}.`;
    else verdictElement.textContent = `Matched ${baselineName.short} on fresh food rescued.`;
  }

  if (impactStripElement) {
    const aiWinsCount = appState.savedByPolicyIds.size;
    const capTag = selected.max_trips > 0 ? `<span class="impact-chip is-cap">Cap ≤${selected.max_trips}/drv</span>` : "";
    impactStripElement.innerHTML = `
      ${aiWinsCount > 0 ? `<span class="impact-chip is-win">★ ${aiWinsCount} saved only by ${policyName.short}</span>` : ""}
      ${capTag}
    `;
    impactStripElement.hidden = !impactStripElement.innerHTML.trim();
  }
}

function renderOracleBanner(oracle) {
  if (!oracle) {
    oracleBannerElement.hidden = true;
    oracleBannerElement.innerHTML = "";
    return;
  }
  oracleBannerElement.hidden = false;
  if (oracle.skipped) {
    oracleBannerElement.innerHTML = `<span class="oracle-tag">CP-SAT</span><span>${oracle.reason}</span>`;
    return;
  }
  oracleBannerElement.innerHTML = `
    <span class="oracle-tag">CP-SAT reference</span>
    <span><strong>${formatNumber(oracle.fresh_on_time_pct)}%</strong> fresh · <strong>${formatNumber(oracle.food_wasted_units)}</strong> wasted</span>
  `;
}

function renderBehaviorAnalytics(selected) {
  const breakdown = selected?.action_breakdown;
  if (!breakdown) {
    behaviorPanelElement.innerHTML = "";
    return;
  }
  const fTot = breakdown.fresh.nearest + breakdown.fresh.alt_driver + breakdown.fresh.defer + breakdown.fresh.rejected;
  const nfTot = breakdown.non_fresh.nearest + breakdown.non_fresh.alt_driver + breakdown.non_fresh.defer + breakdown.non_fresh.rejected;
  const fDefer = fTot ? Math.round((breakdown.fresh.defer / fTot) * 100) : 0;
  const nfDefer = nfTot ? Math.round((breakdown.non_fresh.defer / nfTot) * 100) : 0;

  const summaryLine = nfDefer >= fDefer + 15
    ? `<p class="strategy-takeaway">Holds <strong>${nfDefer}%</strong> of non-fresh orders to keep drivers free for fresh food (<strong>${fDefer}%</strong> held).</p>`
    : (nfDefer === 0 && fDefer === 0
      ? `<p class="strategy-takeaway">Never waits — always dispatches immediately.</p>`
      : `<p class="strategy-takeaway">Holds <strong>${nfDefer}%</strong> non-fresh vs <strong>${fDefer}%</strong> fresh orders.</p>`);

  const rows = [
    { label: "Fresh", counts: breakdown.fresh },
    { label: "Non-fresh", counts: breakdown.non_fresh },
  ];
  behaviorPanelElement.innerHTML = `
    ${summaryLine}
    <div class="analytics-rows">
      ${rows.map(buildActionMixRow).join("")}
    </div>
    <div class="analytics-legend">
      <span><i class="dot nearest"></i>Closest</span>
      <span><i class="dot alt"></i>Alt</span>
      <span><i class="dot defer"></i>Held</span>
      <span><i class="dot rejected"></i>Declined</span>
    </div>
  `;
}

function buildActionMixRow({ label, counts }) {
  const total = counts.nearest + counts.alt_driver + counts.defer + counts.rejected;
  if (total === 0) {
    return `<div class="mix-row"><span class="mix-label">${label}</span><span class="mix-meta">—</span></div>`;
  }
  const segs = [
    { val: counts.nearest, cls: "nearest", name: "Closest" },
    { val: counts.alt_driver, cls: "alt", name: "Alt" },
    { val: counts.defer, cls: "defer", name: "Held" },
    { val: counts.rejected, cls: "rejected", name: "Declined" },
  ];
  const deferPct = Math.round((counts.defer / total) * 100);
  return `
    <div class="mix-row">
      <div class="mix-head">
        <span class="mix-label">${label}</span>
        <span class="mix-meta">${deferPct}% held</span>
      </div>
      <div class="mix-track">
        ${segs
          .filter((s) => s.val > 0)
          .map((s) => {
            const pct = ((s.val / total) * 100).toFixed(1);
            return `<span class="mix-seg ${s.cls}" style="width: ${pct}%" title="${s.name}: ${s.val} (${pct}%)"></span>`;
          })
          .join("")}
      </div>
    </div>
  `;
}

function renderWorkloadFairness(selected, baseline) {
  const workload = selected?.driver_workload;
  if (!workload?.length) {
    workloadPanelElement.innerHTML = "";
    return;
  }
  const counts = workload.map((d) => d.orders);
  const maxTrips = Math.max(1, ...counts);
  const avgTrips = counts.reduce((a, b) => a + b, 0) / counts.length;
  const shown = workload.slice(0, 8);

  const policyGini = selected?.metrics?.workload_gini ?? 0;
  const baseGini = baseline?.metrics?.workload_gini ?? null;
  const giniStatus = policyGini <= 0.25 ? { cls: "is-better", text: "Balanced" }
    : (policyGini <= 0.38 ? { cls: "is-even", text: "Moderate" } : { cls: "is-worse", text: "Uneven" });
  const baseNote = baseGini !== null ? ` · Base ${baseGini.toFixed(2)}` : "";
  const capBadge = selected.max_trips > 0 ? `<span class="gini-cap-tag">Cap ${selected.max_trips}</span>` : "";

  workloadPanelElement.innerHTML = `
    <div class="fairness-bar">
      <span class="gini-pill ${giniStatus.cls}" title="0 = equal workload, 1 = burnout skew">Gini ${policyGini.toFixed(2)} · ${giniStatus.text}${baseNote}</span>
      ${capBadge}
    </div>
    <p class="workload-summary">
      Max <strong>${maxTrips}</strong> · Avg <strong>${avgTrips.toFixed(1)}</strong> trips/driver · click to inspect
    </p>
    <div class="workload-bars">
      ${shown
        .map((d) => {
          const pct = Math.max(5, Math.round((d.orders / maxTrips) * 100));
          const isCapped = selected.max_trips > 0 && d.orders >= selected.max_trips;
          return `
            <button type="button" class="wl-item${isCapped ? " is-capped" : ""}" data-select-driver="${d.driver_id}" title="D${d.driver_id}: ${d.orders} trips (${d.fresh_orders} fresh), ${d.km} km">
              <span class="wl-id">D${d.driver_id}</span>
              <span class="wl-track"><span class="wl-fill" style="width: ${pct}%"></span></span>
              <span class="wl-val">${d.orders}</span>
            </button>
          `;
        })
        .join("")}
    </div>
  `;
}

function compareMetric(metric, { policyMetrics, baselineMetrics }) {
  const policyValue = policyMetrics[metric.key];
  const baselineValue = baselineMetrics[metric.key];
  const difference = policyValue - baselineValue;
  return { metric, policyValue, baselineValue, difference, outcome: classifyOutcome(metric, difference) };
}

function classifyOutcome(metric, difference) {
  if (difference === 0) return Outcome.Even;
  const isHigher = difference > 0;
  return isHigher === (metric.betterWhen === BetterWhen.Higher) ? Outcome.Better : Outcome.Worse;
}

function buildMetricTile(comparison, policyName, baselineName) {
  const { metric, policyValue, baselineValue } = comparison;
  const scaleMax = metric.scaleMax ?? Math.max(policyValue, baselineValue);
  return `<div class="metric-tile">
    <div class="metric-label">${metric.label}</div>
    ${buildMetricBar({ side: "policy", name: policyName.short, value: policyValue, metric, scaleMax })}
    ${buildMetricBar({ side: "baseline", name: baselineName.short, value: baselineValue, metric, scaleMax })}
    <div class="metric-outcome is-${comparison.outcome}">${describeOutcome(comparison)}</div>
  </div>`;
}

function buildMetricBar({ side, name, value, metric, scaleMax }) {
  const share = scaleMax > 0 ? Math.min(1, value / scaleMax) : 0;
  const valueText = `${formatNumber(value)}${metric.unit}`;
  return `<div class="metric-bar ${side}" title="${name}: ${valueText}">
    <span class="metric-track"><span class="metric-fill" style="width: ${(share * 100).toFixed(1)}%"></span></span>
    <span class="metric-value">${valueText}</span>
  </div>`;
}

function describeOutcome({ metric, difference, outcome }) {
  if (outcome === Outcome.Even) return "Same";
  return `${formatNumber(Math.abs(difference))}${metric.differenceUnit} ${outcome}`;
}

function buildComparisonRow({ metric, policyValue, baselineValue, difference }) {
  return `<tr>
    <th scope="row">${metric.label}</th>
    <td>${formatNumber(policyValue)}${metric.unit}</td>
    <td>${formatNumber(baselineValue)}${metric.unit}</td>
    <td>${formatSignedNumber(difference)}${metric.differenceUnit}</td>
  </tr>`;
}

export function clearComparison() {
  if (heroScoreboardElement) heroScoreboardElement.innerHTML = "";
  metricGridElement.innerHTML = "";
  comparisonBodyElement.innerHTML = "";
  verdictElement.textContent = "";
  if (verdictDeltaPillElement) verdictDeltaPillElement.textContent = "—";
  if (impactStripElement) impactStripElement.innerHTML = "";
  oracleBannerElement.hidden = true;
  oracleBannerElement.innerHTML = "";
  behaviorPanelElement.innerHTML = "";
  workloadPanelElement.innerHTML = "";
}

export function resetDecisionFeed() {
  renderedFeedSignature = null;
  renderedInspectorKey = null;
  clearWhatIfPreview();
  if (xaiTabCountElement) xaiTabCountElement.textContent = "0";
  renderDecisionInspector();
}

export function updateDecisionFeed() {
  const decisions = appState.selectedData?.decision_events ?? [];
  const pastDecisions = decisions.filter((decision) => decision.time <= appState.simTime);
  const pastIncidents = (appState.selectedData?.incident_events ?? []).filter(({ time }) => time <= appState.simTime);
  const filtered = filterFeed({ decisions: pastDecisions, incidents: pastIncidents }, appState.decisionFilter);
  const selectedId = appState.selectedDecisionId;
  const signature = `${pastDecisions.length}:${filtered.length}:${appState.decisionFilter}:${selectedId}`;

  if (signature !== renderedFeedSignature) {
    renderedFeedSignature = signature;
    if (xaiTabCountElement) xaiTabCountElement.textContent = String(pastDecisions.length);
    decisionEmptyElement.hidden = filtered.length > 0;
    decisionEmptyElement.textContent = pastDecisions.length === 0
      ? "Press Play or scrub forward to see decisions."
      : "No matching decisions yet.";
    decisionFeedElement.innerHTML = filtered
      .slice(-VISIBLE_DECISION_COUNT)
      .reverse()
      .map((item) => (item.kind ? buildIncidentItem(item) : buildDecisionItem(item, item.id === selectedId)))
      .join("");
  }

  const inspected = getInspectedDecision();
  const isMasked = Boolean(
    inspected
    && appState.challengeState?.active
    && !appState.challengeState.revealed
    && appState.challengeState.decisionId === inspected.id,
  );
  const inspKey = inspected ? `${inspected.id}:${inspected.order_id}:${isMasked}` : "none";
  if (inspKey !== renderedInspectorKey) {
    renderedInspectorKey = inspKey;
    renderDecisionInspector(inspected, { masked: isMasked });
  }
}

function filterFeed({ decisions, incidents }, filter) {
  if (filter === "incidents") return incidents;
  if (filter !== "all") return filterDecisions(decisions, filter);
  return [...decisions, ...incidents].sort((first, second) => first.time - second.time);
}

function buildIncidentItem(incident) {
  return `<li>
    <button type="button" class="decision is-incident" data-order-id="${incident.order_id}" data-decision-id="${incident.decision_id}">
      <time>${formatTime(incident.time)}</time>
      <span class="decision-order">⚠ #${incident.order_id}</span>
      <span class="decision-text rejected">${describeIncident(incident)}</span>
    </button>
  </li>`;
}

function filterDecisions(list, filter) {
  if (filter === "fresh") return list.filter((d) => d.fresh);
  if (filter === "alt") return list.filter((d) => d.action_type === DecisionType.Alternative);
  if (filter === "defer") return list.filter((d) => d.action_type === DecisionType.Hold);
  if (filter === "rejected") return list.filter((d) => d.action_type === DecisionType.Declined);
  return list;
}

function buildDecisionItem(decision, isSelected) {
  const icon = decision.fresh ? Icon.OrderFresh : Icon.OrderShelfStable;
  const kind = decision.fresh ? "fresh" : "non-fresh";
  return `<li>
    <button type="button" class="decision${isSelected ? " is-selected" : ""}" data-order-id="${decision.order_id}" data-decision-id="${decision.id}">
      <time>${formatTime(decision.time)}</time>
      <span class="decision-order"><img src="${buildIconUrl(icon.file)}" width="${DECISION_ICON_SIZE}" height="${DECISION_ICON_SIZE}" alt="" /><span class="visually-hidden">${kind}</span>#${decision.order_id}</span>
      <span class="decision-text ${decision.action_type}">${describeDecision(decision)}</span>
    </button>
  </li>`;
}

function describeDecision(decision) {
  if (decision.action_type === DecisionType.Closest) return `→ D${decision.driver_id} (closest)`;
  if (decision.action_type === DecisionType.Alternative) return `→ D${decision.driver_id} (alt)`;
  if (decision.action_type === DecisionType.Hold) return `Held ${findHoldMinutes(decision)}m`;
  return `D${decision.driver_id} declined`;
}

function describePlainWhy(decision) {
  const xai = decision.xai;
  const closest = xai.candidates?.[0];
  if (decision.action_type === DecisionType.Hold) {
    return decision.fresh
      ? "Held 10m — waiting for a better driver option."
      : "Held 10m to keep drivers free for fresh food.";
  }
  if (decision.action_type === DecisionType.Alternative) {
    return `Picked D${decision.driver_id} over closer D${closest?.driver_id ?? "?"} for higher long-term value.`;
  }
  if (decision.action_type === DecisionType.Declined) {
    return `D${decision.driver_id} declined offer (5m cooldown).`;
  }
  return `Dispatched closest driver D${decision.driver_id} right away.`;
}

function findHoldMinutes(decision) {
  const interval = (appState.selectedData.wait_intervals ?? [])
    .find((candidate) => candidate.order_id === decision.order_id && candidate.start === decision.time);
  return interval ? formatNumber(interval.end - interval.start) : "10";
}

function describeCandidateRisk(candidate) {
  if (candidate.breakdown_risk === undefined) return "";
  return ` · ${candidate.experience_years}y · ${candidate.vehicle} · ${(candidate.breakdown_risk * 100).toFixed(0)}% risk`;
}

function buildQListHtml(xai, whatIfResult = null) {
  const ctx = xai.context;
  const chosenSlot = whatIfResult ? whatIfResult.chosen_slot : xai.chosen_slot;
  const rows = [
    ...xai.candidates.map((c, idx) => ({
      label: `D${c.driver_id}${c.slot === 0 ? " (closest)" : ""}`,
      meta: `${c.pickup_km}km · ${c.total_min}m${describeCandidateRisk(c)}`,
      q: whatIfResult ? whatIfResult.q_values[idx] : c.q_value,
      delta: whatIfResult ? whatIfResult.q_deltas[idx] : null,
      chosen: chosenSlot === c.slot,
      isWait: false,
    })),
  ];
  if (xai.wait_allowed && xai.wait_q !== null) {
    rows.push({
      label: "Hold 10m",
      meta: ctx.wait_count > 0 ? `held ${ctx.wait_count}×` : "wait",
      q: whatIfResult ? whatIfResult.wait_q : xai.wait_q,
      delta: whatIfResult ? whatIfResult.wait_delta : null,
      chosen: chosenSlot >= xai.candidates.length,
      isWait: true,
    });
  }
  const vals = rows.map((r) => r.q).filter((v) => Number.isFinite(v));
  const minQ = Math.min(...vals);
  const maxQ = Math.max(...vals);
  const span = Math.max(0.001, maxQ - minQ);

  return rows
    .map((row) => {
      const fillPct = vals.length > 1 ? Math.max(8, Math.round(((row.q - minQ) / span) * 100)) : 100;
      const sign = row.q >= 0 ? "+" : "";
      let deltaHtml = "";
      if (row.delta !== null && Math.abs(row.delta) >= 0.05) {
        const dSign = row.delta >= 0 ? "+" : "";
        const dCls = row.delta > 0 ? "is-pos" : "is-neg";
        deltaHtml = `<span class="xai-q-delta ${dCls}">${dSign}${row.delta.toFixed(1)}</span>`;
      }
      const badge = whatIfResult && row.chosen ? "⚡ " : (row.chosen ? "★ " : "");
      return `
        <div class="xai-q-row${row.chosen ? " is-chosen" : ""}${row.isWait ? " is-wait" : ""}">
          <div class="xai-q-head">
            <span class="xai-q-name">${badge}${row.label}</span>
            <span class="xai-q-meta">${row.meta}</span>
            <span class="xai-q-vals">${deltaHtml}<strong class="xai-q-val">${sign}${row.q.toFixed(2)}</strong></span>
          </div>
          <div class="xai-q-track"><span class="xai-q-fill" style="width: ${fillPct}%"></span></div>
        </div>
      `;
    })
    .join("");
}

function renderDecisionInspector(decision = null, { masked = false } = {}) {
  clearWhatIfPreview();
  if (!decision?.xai) {
    decisionInspectorElement.hidden = true;
    decisionInspectorElement.innerHTML = "";
    if (inspectorTipElement) inspectorTipElement.hidden = false;
    return;
  }
  if (inspectorTipElement) inspectorTipElement.hidden = true;
  const { xai } = decision;
  const ctx = xai.context;
  const kindBadge = decision.fresh
    ? `<span class="xai-pill fresh">Fresh · ${decision.qty}u</span>`
    : `<span class="xai-pill other">Non-fresh · ${decision.qty}u</span>`;

  const statePills = [
    ctx.is_rush ? `<span class="xai-pill rush">Rush</span>` : `<span class="xai-pill muted">Off-peak</span>`,
    `<span class="xai-pill muted">${ctx.free_drivers}/${ctx.total_drivers} free</span>`,
    `<span class="xai-pill muted">${ctx.slack_min}m left</span>`,
    xai.method !== "heuristic" && Number.isFinite(xai.q_margin) ? `<span class="xai-pill margin">ΔQ ${xai.q_margin.toFixed(1)}</span>` : "",
  ].filter(Boolean).join("");

  if (masked) {
    decisionInspectorElement.hidden = false;
    decisionInspectorElement.innerHTML = `
      <div class="xai-head">
        <div class="xai-title"><strong>#${decision.order_id}</strong> <time>${formatTime(decision.time)}</time> ${kindBadge}</div>
      </div>
      <div class="xai-pills">${statePills}</div>
      <p class="xai-reason">🔒 Pick an option in the Quiz card to reveal Q-values.</p>
    `;
    return;
  }

  const qSection = xai.method === "heuristic"
    ? `<p class="xai-reason">${xai.reason}</p>`
    : `<div class="xai-q-list" data-xai-q-list>${buildQListHtml(xai, null)}</div>`;

  const discreteBlock = xai.discrete_state
    ? `<div class="xai-discrete"><span>Q-Table state:</span> <code>(${xai.discrete_state.has_driver},${xai.discrete_state.dist_bin},${xai.discrete_state.is_fresh},${xai.discrete_state.other_fresh},${xai.discrete_state.is_rush},${xai.discrete_state.free_bin},${xai.discrete_state.slack_bin})</code></div>`
    : "";

  const whatIfMarkup = buildWhatIfMarkup(decision);

  decisionInspectorElement.hidden = false;
  decisionInspectorElement.innerHTML = `
    <div class="xai-head">
      <div class="xai-title">
        <strong>Order #${decision.order_id}</strong> <time>${formatTime(decision.time)}</time>
        ${kindBadge}
      </div>
      <div class="xai-actions">
        <button type="button" class="xai-jump" data-jump-minute="${decision.time}" title="Jump map here">${formatTime(decision.time)}</button>
        <button type="button" class="xai-close" data-close-inspector aria-label="Close">×</button>
      </div>
    </div>
    <p class="xai-plain-why">${describePlainWhy(decision)}</p>
    <div class="xai-pills">${statePills}</div>
    ${discreteBlock}
    ${qSection}
    ${whatIfMarkup}
  `;

  if (whatIfMarkup) {
    const qListEl = decisionInspectorElement.querySelector("[data-xai-q-list]");
    bindWhatIfControls(decisionInspectorElement, decision, {
      onQRowsUpdate(whatIfResult) {
        if (qListEl) qListEl.innerHTML = buildQListHtml(xai, whatIfResult);
      },
    });
  }
}

export function attachDecisionFeed({ onHoverOrder, onSelectDecision, onSelectDriver, onJumpToMinute, onClearInspector }) {
  feedCallbacks = { onHoverOrder, onSelectDecision, onSelectDriver, onJumpToMinute, onClearInspector };
  const readButton = (evt) => evt.target.closest("button[data-order-id]");

  decisionFeedElement.addEventListener("pointerover", (evt) => {
    const btn = readButton(evt);
    onHoverOrder(btn ? Number(btn.dataset.orderId) : null);
  });
  decisionFeedElement.addEventListener("pointerleave", () => onHoverOrder(null));
  decisionFeedElement.addEventListener("focusin", (evt) => {
    const btn = readButton(evt);
    onHoverOrder(btn ? Number(btn.dataset.orderId) : null);
  });
  decisionFeedElement.addEventListener("focusout", () => onHoverOrder(null));
  decisionFeedElement.addEventListener("click", (evt) => {
    const btn = readButton(evt);
    if (!btn) return;
    onSelectDecision({
      orderId: Number(btn.dataset.orderId),
      decisionId: Number(btn.dataset.decisionId),
    });
  });

  workloadPanelElement?.addEventListener("click", (evt) => {
    const btn = evt.target.closest("button[data-select-driver]");
    if (!btn) return;
    feedCallbacks.onSelectDriver?.(Number(btn.dataset.selectDriver));
  });

  decisionFiltersElement?.addEventListener("click", (evt) => {
    const chip = evt.target.closest("button[data-filter]");
    if (!chip) return;
    appState.decisionFilter = chip.dataset.filter;
    decisionFiltersElement.querySelectorAll("button[data-filter]").forEach((b) => {
      b.classList.toggle("is-active", b === chip);
    });
    renderedFeedSignature = null;
    updateDecisionFeed();
  });

  decisionInspectorElement?.addEventListener("click", (evt) => {
    if (evt.target.closest("[data-close-inspector]")) {
      onClearInspector();
      return;
    }
    const jumpBtn = evt.target.closest("[data-jump-minute]");
    if (jumpBtn) {
      onJumpToMinute(Number(jumpBtn.dataset.jumpMinute));
    }
  });
}
