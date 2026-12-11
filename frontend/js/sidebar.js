import { appState } from "./state.js";
import { formatNumber, formatSignedNumber, formatTime } from "./format.js";
import { Icon, buildIconUrl } from "./icons.js";

const VISIBLE_DECISION_COUNT = 12;
const DECISION_ICON_SIZE = 18;
const BASELINE_NAME = "Nearest driver";

const BetterWhen = Object.freeze({ Higher: "higher", Lower: "lower" });
const Outcome = Object.freeze({ Better: "better", Worse: "worse", Even: "even" });

const DecisionType = Object.freeze({
  Closest: "nearest",
  Alternative: "alt_driver",
  Hold: "defer",
  Declined: "rejected",
});

const COMPARED_METRICS = Object.freeze([
  { key: "fresh_on_time_pct", label: "Fresh on time", unit: "%", differenceUnit: " pts", scaleMax: 100, betterWhen: BetterWhen.Higher },
  { key: "food_wasted_units", label: "Units wasted", unit: "", differenceUnit: " units", scaleMax: null, betterWhen: BetterWhen.Lower },
  { key: "avg_delivery_time_min", label: "Avg. delivery", unit: " min", differenceUnit: " min", scaleMax: null, betterWhen: BetterWhen.Lower },
  { key: "km_per_unit", label: "Km per unit", unit: " km", differenceUnit: " km", scaleMax: null, betterWhen: BetterWhen.Lower },
]);

const resultsElement = document.getElementById("results");
const metricGridElement = document.getElementById("metricGrid");
const comparisonBodyElement = document.querySelector("#comparison tbody");
const verdictElement = document.getElementById("verdict");
const decisionFeedElement = document.getElementById("decisionFeed");
const decisionEmptyElement = document.getElementById("decisionEmpty");

let renderedDecisionCount = null;

export function renderComparison({ policyName, policyMetrics, baselineMetrics }) {
  const comparisons = COMPARED_METRICS.map((metric) => compareMetric(metric, { policyMetrics, baselineMetrics }));
  resultsElement.querySelectorAll("[data-policy-heading]").forEach((element) => { element.textContent = policyName.short; });
  metricGridElement.innerHTML = comparisons.map((comparison) => buildMetricTile(comparison, policyName)).join("");
  comparisonBodyElement.innerHTML = comparisons.map(buildComparisonRow).join("");
  verdictElement.textContent = describeVerdict({ policyLabel: policyName.full, policyMetrics, baselineMetrics });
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

function buildMetricTile(comparison, policyName) {
  const { metric, policyValue, baselineValue } = comparison;
  const scaleMax = metric.scaleMax ?? Math.max(policyValue, baselineValue);
  return `<div class="metric-tile">
    <div class="metric-label">${metric.label}</div>
    ${buildMetricBar({ side: "policy", name: policyName.short, value: policyValue, metric, scaleMax })}
    ${buildMetricBar({ side: "baseline", name: BASELINE_NAME, value: baselineValue, metric, scaleMax })}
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
  if (outcome === Outcome.Even) return "No difference";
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

function describeVerdict({ policyLabel, policyMetrics, baselineMetrics }) {
  const [headline] = COMPARED_METRICS;
  const difference = policyMetrics[headline.key] - baselineMetrics[headline.key];
  if (difference === 0) return `${policyLabel} gets fresh food there on time as often as the nearest driver does.`;
  const direction = difference > 0 ? "more" : "less";
  return `${policyLabel} gets fresh food there on time ${formatNumber(Math.abs(difference))} points ${direction} often than the nearest driver.`;
}

export function clearComparison() {
  metricGridElement.innerHTML = "";
  comparisonBodyElement.innerHTML = "";
  verdictElement.textContent = "";
}


export function resetDecisionFeed() {
  renderedDecisionCount = null;
}

export function updateDecisionFeed() {
  const decisions = appState.selectedData?.decision_events ?? [];
  const pastDecisions = decisions.filter((decision) => decision.time <= appState.simTime);
  if (pastDecisions.length === renderedDecisionCount) return;
  renderedDecisionCount = pastDecisions.length;
  decisionEmptyElement.hidden = pastDecisions.length > 0;
  decisionFeedElement.innerHTML = pastDecisions
    .slice(-VISIBLE_DECISION_COUNT)
    .reverse()
    .map(buildDecisionItem)
    .join("");
}

function buildDecisionItem(decision) {
  const icon = decision.fresh ? Icon.OrderFresh : Icon.OrderShelfStable;
  const kind = decision.fresh ? "fresh" : "shelf-stable";
  return `<li>
    <button type="button" class="decision" data-order-id="${decision.order_id}">
      <time>${formatTime(decision.time)}</time>
      <span class="decision-order"><img src="${buildIconUrl(icon.file)}" width="${DECISION_ICON_SIZE}" height="${DECISION_ICON_SIZE}" alt="" /><span class="visually-hidden">${kind} order</span>#${decision.order_id}</span>
      <span class="decision-text ${decision.action_type}">${describeDecision(decision)}</span>
    </button>
  </li>`;
}

function describeDecision(decision) {
  if (decision.action_type === DecisionType.Closest) return `Sent to D${decision.driver_id}, the closest driver`;
  if (decision.action_type === DecisionType.Alternative) return `Sent to D${decision.driver_id} over the closest`;
  if (decision.action_type === DecisionType.Hold) return `Held back for ${findHoldMinutes(decision)} min`;
  return `D${decision.driver_id} declined it`;
}

function findHoldMinutes(decision) {
  const interval = (appState.selectedData.wait_intervals ?? [])
    .find((candidate) => candidate.order_id === decision.order_id && candidate.start === decision.time);
  return interval ? formatNumber(interval.end - interval.start) : "a few";
}

export function attachDecisionFeed({ onHoverOrder, onSelectOrder }) {
  const readOrderId = (evt) => {
    const button = evt.target.closest("button[data-order-id]");
    return button ? Number(button.dataset.orderId) : null;
  };
  decisionFeedElement.addEventListener("pointerover", (evt) => onHoverOrder(readOrderId(evt)));
  decisionFeedElement.addEventListener("pointerleave", () => onHoverOrder(null));
  decisionFeedElement.addEventListener("focusin", (evt) => onHoverOrder(readOrderId(evt)));
  decisionFeedElement.addEventListener("focusout", () => onHoverOrder(null));
  decisionFeedElement.addEventListener("click", (evt) => {
    const orderId = readOrderId(evt);
    if (orderId !== null) onSelectOrder(orderId);
  });
}
