import { appState } from "./state.js";
import { formatNumber, formatSignedNumber, formatTime } from "./format.js";
import { Icon, buildIconUrl } from "./icons.js";

const VISIBLE_DECISION_COUNT = 12;
const DECISION_ICON_SIZE = 18;

const BetterWhen = Object.freeze({ Higher: "higher", Lower: "lower" });

const DecisionType = Object.freeze({
  Closest: "nearest",
  Alternative: "alt_driver",
  Hold: "defer",
  Declined: "rejected",
});

const COMPARED_METRICS = Object.freeze([
  { key: "fresh_on_time_pct", label: "Fresh on time", unit: "%", differenceUnit: " pts", betterWhen: BetterWhen.Higher },
  { key: "food_wasted_units", label: "Units wasted", unit: "", differenceUnit: "", betterWhen: BetterWhen.Lower },
  { key: "avg_delivery_time_min", label: "Avg. delivery", unit: " min", differenceUnit: " min", betterWhen: BetterWhen.Lower },
  { key: "km_per_unit", label: "Km per unit", unit: "", differenceUnit: "", betterWhen: BetterWhen.Lower },
]);

const comparisonElement = document.getElementById("comparison");
const verdictElement = document.getElementById("verdict");
const decisionFeedElement = document.getElementById("decisionFeed");
const decisionEmptyElement = document.getElementById("decisionEmpty");

let renderedDecisionCount = null;

export function renderComparison({ policyLabel, policyMetrics, baselineMetrics }) {
  comparisonElement.querySelector("[data-policy-heading]").textContent = policyLabel;
  comparisonElement.querySelector("tbody").innerHTML = COMPARED_METRICS
    .map((metric) => buildComparisonRow(metric, { policyMetrics, baselineMetrics }))
    .join("");
  verdictElement.textContent = describeVerdict({ policyLabel, policyMetrics, baselineMetrics });
}

function buildComparisonRow(metric, { policyMetrics, baselineMetrics }) {
  const policyValue = policyMetrics[metric.key];
  const baselineValue = baselineMetrics[metric.key];
  const difference = policyValue - baselineValue;
  return `<tr>
    <th scope="row">${metric.label}</th>
    <td>${formatNumber(policyValue)}${metric.unit}</td>
    <td>${formatNumber(baselineValue)}${metric.unit}</td>
    <td class="difference ${classifyDifference(metric, difference)}">${formatSignedNumber(difference)}${metric.differenceUnit}</td>
  </tr>`;
}

function classifyDifference(metric, difference) {
  if (difference === 0) return "is-even";
  const isHigher = difference > 0;
  return isHigher === (metric.betterWhen === BetterWhen.Higher) ? "is-better" : "is-worse";
}

function describeVerdict({ policyLabel, policyMetrics, baselineMetrics }) {
  const [headline] = COMPARED_METRICS;
  const difference = policyMetrics[headline.key] - baselineMetrics[headline.key];
  if (difference === 0) return `${policyLabel} gets fresh food there on time as often as the nearest driver does.`;
  const direction = difference > 0 ? "more" : "less";
  return `${policyLabel} gets fresh food there on time ${formatNumber(Math.abs(difference))} points ${direction} often than the nearest driver.`;
}

export function clearComparison() {
  comparisonElement.querySelector("tbody").innerHTML = "";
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
