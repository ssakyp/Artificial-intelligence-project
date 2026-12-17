import { DAY_END_MINUTES, DAY_START_MINUTES, RUSH_WINDOWS, appState } from "./state.js";
import { formatTime } from "./format.js";

const SVG_NAMESPACE = "http://www.w3.org/2000/svg";
const CHART_HEIGHT = 152;
const MARGIN = Object.freeze({ top: 10, right: 32, bottom: 20, left: 26 });
const HOUR_TICKS = Object.freeze([480, 600, 720, 840, 960, 1080]);
const TARGET_Y_TICK_COUNT = 3;
const NICE_STEP_FACTORS = Object.freeze([1, 2, 5, 10]);
const END_LABEL_MIN_GAP = 13;
const FLEET_STEP_MIN = 5;

const SeriesSide = Object.freeze({ Policy: "policy", Baseline: "baseline" });
export const ChartMode = Object.freeze({ Saved: "saved", Spoiled: "spoiled", Fleet: "fleet" });

const plotElement = document.getElementById("deliveryChart");
const readoutElement = document.getElementById("chartReadout");
const modeButtons = [...document.querySelectorAll(".chart-mode-btn[data-chart-mode]")];

let chartData = null;
let chartMode = ChartMode.Saved;
let chartLayout = null;
let hoveredMinute = null;
let shownMinute = null;
let drawnAtMinute = null;

export function renderDeliveryChart({ policyName, baselineName, selected, baseline, oracle }) {
  const totalFresh = selected.orders.filter((order) => order.fresh).length;
  const oracleFreshCount = oracle && !oracle.skipped && Number.isFinite(oracle.fresh_on_time_pct)
    ? Math.round((totalFresh * oracle.fresh_on_time_pct) / 100)
    : null;

  chartData = {
    regime: selected.regime ?? "mixed",
    oracleFreshCount,
    modes: {
      [ChartMode.Saved]: {
        kind: "step",
        series: [
          { side: SeriesSide.Policy, name: policyName.short, times: collectFreshDeliveryTimes(selected) },
          { side: SeriesSide.Baseline, name: baselineName.short, times: collectFreshDeliveryTimes(baseline) },
        ],
      },
      [ChartMode.Spoiled]: {
        kind: "step",
        series: [
          { side: SeriesSide.Policy, name: policyName.short, times: collectFreshSpoiledTimes(selected) },
          { side: SeriesSide.Baseline, name: baselineName.short, times: collectFreshSpoiledTimes(baseline) },
        ],
      },
      [ChartMode.Fleet]: {
        kind: "sampled",
        series: [
          { side: SeriesSide.Policy, name: policyName.short, samples: sampleBusyDrivers(selected) },
          { side: SeriesSide.Baseline, name: baselineName.short, samples: sampleBusyDrivers(baseline) },
        ],
      },
    },
  };
  drawChart();
}

export function clearDeliveryChart() {
  chartData = null;
  chartLayout = null;
  plotElement.replaceChildren();
  readoutElement.replaceChildren();
}

export function attachDeliveryChart({ onSeek }) {
  new ResizeObserver(drawChart).observe(plotElement);
  plotElement.addEventListener("pointermove", (evt) => { hoveredMinute = readPointerMinute(evt); });
  plotElement.addEventListener("pointerleave", () => { hoveredMinute = null; });
  plotElement.addEventListener("click", (evt) => {
    const minute = hoveredMinute ?? readPointerMinute(evt);
    if (minute !== null) onSeek(minute);
  });
  modeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      chartMode = btn.dataset.chartMode;
      modeButtons.forEach((b) => b.classList.toggle("is-active", b === btn));
      drawChart();
    });
  });
}

export function updateDeliveryChart() {
  if (!chartLayout) return;
  const minute = hoveredMinute ?? appState.simTime;
  if (minute === shownMinute && drawnAtMinute === appState.simTime) return;
  shownMinute = minute;
  drawnAtMinute = appState.simTime;
  movePlayhead(appState.simTime);
  moveCrosshair(hoveredMinute);
  showReadout(minute);
}

function collectFreshDeliveryTimes(trace) {
  return trace.orders
    .filter((order) => order.fresh)
    .map((order) => trace.outcomes[order.id])
    .filter((outcome) => outcome?.status === "delivered" && Number.isFinite(outcome.delivery_time))
    .map((outcome) => outcome.delivery_time)
    .sort((a, b) => a - b);
}

function collectFreshSpoiledTimes(trace) {
  return trace.orders
    .filter((order) => order.fresh)
    .map((order) => ({ order, outcome: trace.outcomes[order.id] }))
    .filter(({ outcome }) => outcome?.status !== "delivered")
    .map(({ order, outcome }) => Math.min(DAY_END_MINUTES, outcome?.expire_time ?? order.deadline))
    .sort((a, b) => a - b);
}

function sampleBusyDrivers(trace) {
  const samples = [];
  for (let m = DAY_START_MINUTES; m <= DAY_END_MINUTES; m += FLEET_STEP_MIN) {
    let busy = 0;
    for (let i = 0; i < trace.trips.length; i++) {
      const tr = trace.trips[i];
      if (tr.start_time <= m && m < tr.end_time) busy += 1;
    }
    samples.push({ minute: m, value: busy });
  }
  return samples;
}

function countDeliveredBy(times, minute) {
  let low = 0;
  let high = times.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (times[middle] <= minute) low = middle + 1;
    else high = middle;
  }
  return low;
}

function valueAtMinute(modeSpec, entry, minute) {
  if (modeSpec.kind === "step") return countDeliveredBy(entry.times, minute);
  const idx = Math.min(
    entry.samples.length - 1,
    Math.max(0, Math.round((minute - DAY_START_MINUTES) / FLEET_STEP_MIN)),
  );
  return entry.samples[idx]?.value ?? 0;
}

function endValue(modeSpec, entry) {
  if (modeSpec.kind === "step") return entry.times.length;
  return Math.max(0, ...entry.samples.map((s) => s.value));
}

function drawChart() {
  if (!chartData) return;
  const width = plotElement.clientWidth;
  if (width === 0) return;
  const modeSpec = chartData.modes[chartMode];
  const oracleFreshCount = chartMode === ChartMode.Saved ? chartData.oracleFreshCount : null;
  chartLayout = buildLayout({
    width,
    modeSpec,
    regime: chartData.regime,
    oracleFreshCount,
  });
  plotElement.replaceChildren(buildSvg(chartLayout));
  shownMinute = null;
  drawnAtMinute = null;
  updateDeliveryChart();
}

function buildLayout({ width, modeSpec, regime, oracleFreshCount }) {
  const candidates = modeSpec.series.map((entry) => endValue(modeSpec, entry));
  if (oracleFreshCount !== null) candidates.push(oracleFreshCount);
  const largestTotal = Math.max(1, ...candidates);
  const yTickStep = chooseNiceStep(largestTotal / TARGET_Y_TICK_COUNT);
  const yMax = Math.ceil(largestTotal / yTickStep) * yTickStep;
  const plot = { left: MARGIN.left, right: width - MARGIN.right, top: MARGIN.top, bottom: CHART_HEIGHT - MARGIN.bottom };
  const toX = (minute) => plot.left + (minute - DAY_START_MINUTES) / (DAY_END_MINUTES - DAY_START_MINUTES) * (plot.right - plot.left);
  const toY = (count) => plot.bottom - count / yMax * (plot.bottom - plot.top);
  const toMinute = (x) => DAY_START_MINUTES + (x - plot.left) / (plot.right - plot.left) * (DAY_END_MINUTES - DAY_START_MINUTES);
  const yTicks = Array.from({ length: yMax / yTickStep + 1 }, (_, index) => index * yTickStep);
  return { width, plot, toX, toY, toMinute, yTicks, modeSpec, series: modeSpec.series, regime, oracleFreshCount };
}

function chooseNiceStep(roughStep) {
  const magnitude = 10 ** Math.floor(Math.log10(Math.max(roughStep, 1)));
  const factor = NICE_STEP_FACTORS.find((candidate) => candidate * magnitude >= roughStep);
  return factor * magnitude;
}

function buildSvg(layout) {
  const svg = createSvgElement("svg", {
    width: layout.width,
    height: CHART_HEIGHT,
    viewBox: `0 0 ${layout.width} ${CHART_HEIGHT}`,
    role: "img",
    "aria-label": describeChart(layout),
  });
  const nodes = [
    buildDefs(layout),
    buildRushBands(layout),
    buildGrid(layout),
  ];
  if (layout.oracleFreshCount !== null) {
    nodes.push(buildOracleLine(layout));
  }
  const policyEntry = layout.series.find((s) => s.side === SeriesSide.Policy);
  if (policyEntry) {
    nodes.push(buildPolicyArea({ layout, entry: policyEntry }));
  }
  nodes.push(
    ...layout.series.map((entry) => buildSeriesLines({ layout, entry })),
    ...buildEndLabels(layout),
    buildMarkerGroup({ layout, className: "chart-crosshair" }),
    buildMarkerGroup({ layout, className: "chart-playhead" }),
  );
  svg.append(...nodes);
  return svg;
}

function buildDefs(layout) {
  const defs = createSvgElement("defs");
  const clipPath = createSvgElement("clipPath", { id: "chartPlayedClip" });
  clipPath.append(createSvgElement("rect", { x: 0, y: 0, width: layout.plot.left, height: CHART_HEIGHT, class: "chart-played-rect" }));

  const grad = createSvgElement("linearGradient", { id: "policyAreaGrad", x1: "0", y1: "0", x2: "0", y2: "1" });
  grad.append(
    createSvgElement("stop", { offset: "0%", "stop-color": "var(--policy)", "stop-opacity": "0.24" }),
    createSvgElement("stop", { offset: "100%", "stop-color": "var(--policy)", "stop-opacity": "0.0" }),
  );

  defs.append(clipPath, grad);
  return defs;
}

function buildRushBands(layout) {
  const group = createSvgElement("g", { class: "chart-rush-bands", "aria-hidden": "true" });
  if (layout.regime === "quiet") return group;
  const { plot, toX } = layout;
  RUSH_WINDOWS.forEach((win) => {
    const x1 = toX(win.start);
    const x2 = toX(win.end);
    group.append(
      createSvgElement("rect", {
        x: x1.toFixed(1),
        y: plot.top,
        width: Math.max(1, x2 - x1).toFixed(1),
        height: plot.bottom - plot.top,
        class: "chart-rush-band",
      }),
    );
  });
  return group;
}

function buildOracleLine(layout) {
  const { plot, toY, oracleFreshCount } = layout;
  const y = toY(oracleFreshCount).toFixed(1);
  const group = createSvgElement("g", { class: "chart-oracle", "aria-hidden": "true" });
  group.append(
    createSvgElement("line", { x1: plot.left, x2: plot.right, y1: y, y2: y }),
    createSvgText({ x: plot.left + 4, y: Number(y) - 3, text: `CP-SAT ${oracleFreshCount}`, className: "chart-oracle-label" }),
  );
  return group;
}

function buildSeriesPath({ layout, entry }) {
  const { toX, toY, modeSpec } = layout;
  if (modeSpec.kind === "step") {
    const steps = entry.times.map((minute, index) => `H${toX(minute).toFixed(1)}V${toY(index + 1).toFixed(1)}`);
    return `M${toX(DAY_START_MINUTES)},${toY(0)}${steps.join("")}H${toX(DAY_END_MINUTES)}`;
  }
  return entry.samples
    .map((pt, idx) => `${idx === 0 ? "M" : "L"}${toX(pt.minute).toFixed(1)},${toY(pt.value).toFixed(1)}`)
    .join("");
}

function buildPolicyArea({ layout, entry }) {
  const linePath = buildSeriesPath({ layout, entry });
  const areaPath = `${linePath}L${layout.plot.right.toFixed(1)},${layout.plot.bottom.toFixed(1)}L${layout.plot.left.toFixed(1)},${layout.plot.bottom.toFixed(1)}Z`;
  return createSvgElement("path", {
    d: areaPath,
    class: "chart-area",
    "clip-path": "url(#chartPlayedClip)",
    "aria-hidden": "true",
  });
}

function describeChart(layout) {
  const totals = layout.series.map((entry) => `${entry.name} ${endValue(layout.modeSpec, entry)}`).join(", ");
  return `Chart (${chartMode}): ${totals}.`;
}

function buildGrid(layout) {
  const { plot, toX, toY } = layout;
  const grid = createSvgElement("g", { class: "chart-grid", "aria-hidden": "true" });
  layout.yTicks.forEach((count) => {
    grid.append(
      createSvgElement("line", { x1: plot.left, x2: plot.right, y1: toY(count), y2: toY(count), class: count === 0 ? "chart-baseline" : "" }),
      createSvgText({ x: plot.left - 6, y: toY(count) + 3.5, text: String(count), className: "chart-y-label" }),
    );
  });
  HOUR_TICKS.forEach((minute) => {
    grid.append(createSvgText({ x: toX(minute), y: CHART_HEIGHT - 4, text: formatTime(minute), className: "chart-x-label" }));
  });
  return grid;
}

function buildSeriesLines({ layout, entry }) {
  const path = buildSeriesPath({ layout, entry });
  const group = createSvgElement("g", { class: `chart-series ${entry.side}`, "aria-hidden": "true" });
  group.append(
    createSvgElement("path", { d: path, class: "chart-line is-ahead" }),
    createSvgElement("path", { d: path, class: "chart-line", "clip-path": "url(#chartPlayedClip)" }),
  );
  return group;
}

function buildEndLabels(layout) {
  if (layout.modeSpec.kind !== "step") return [];
  const desiredPositions = layout.series.map((entry) => layout.toY(entry.times.length));
  const positions = spreadApart(desiredPositions);
  return layout.series.map((entry, index) => createSvgText({
    x: layout.plot.right + 6,
    y: positions[index] + 4,
    text: String(entry.times.length),
    className: "chart-end-label",
  }));
}

function spreadApart([first, second]) {
  const gap = Math.abs(first - second);
  if (gap >= END_LABEL_MIN_GAP) return [first, second];
  const middle = (first + second) / 2;
  const half = END_LABEL_MIN_GAP / 2;
  return first <= second ? [middle - half, middle + half] : [middle + half, middle - half];
}

function buildMarkerGroup({ layout, className }) {
  const group = createSvgElement("g", { class: className, "aria-hidden": "true" });
  group.append(createSvgElement("line", { x1: 0, x2: 0, y1: layout.plot.top, y2: layout.plot.bottom }));
  layout.series.forEach((entry) => group.append(createSvgElement("circle", { r: 4, cx: 0, cy: 0, class: entry.side })));
  return group;
}

function movePlayhead(minute) {
  const playedRect = plotElement.querySelector(".chart-played-rect");
  playedRect.setAttribute("width", String(chartLayout.toX(minute)));
  moveMarker({ group: plotElement.querySelector(".chart-playhead"), minute });
}

function moveCrosshair(minute) {
  const group = plotElement.querySelector(".chart-crosshair");
  group.classList.toggle("is-visible", minute !== null);
  if (minute !== null) moveMarker({ group, minute });
}

function moveMarker({ group, minute }) {
  const { toX, toY, series, modeSpec } = chartLayout;
  const x = toX(minute).toFixed(1);
  const line = group.querySelector("line");
  line.setAttribute("x1", x);
  line.setAttribute("x2", x);
  group.querySelectorAll("circle").forEach((circle, index) => {
    circle.setAttribute("cx", x);
    circle.setAttribute("cy", toY(valueAtMinute(modeSpec, series[index], minute)).toFixed(1));
  });
}

function showReadout(minute) {
  const { series, modeSpec } = chartLayout;
  const parts = series.map((entry) => ({ entry, count: valueAtMinute(modeSpec, entry, minute) }));
  const suffix = chartMode === ChartMode.Fleet ? " busy" : "";
  const readoutText = `${formatTime(minute)} ${parts.map(({ entry, count }) => `${entry.name} ${count}${suffix}`).join(" ")}`;
  if (readoutElement.dataset.text === readoutText) return;
  readoutElement.dataset.text = readoutText;
  readoutElement.replaceChildren(
    createReadoutTime(minute),
    ...parts.map((p) => createReadoutValue(p, suffix)),
  );
}

function createReadoutTime(minute) {
  const time = document.createElement("strong");
  time.textContent = formatTime(minute);
  return time;
}

function createReadoutValue({ entry, count }, suffix) {
  const item = document.createElement("span");
  item.className = "chart-readout-value";
  const swatch = document.createElement("span");
  swatch.className = `swatch-line ${entry.side}`;
  const value = document.createElement("strong");
  value.textContent = `${count}${suffix}`;
  item.append(swatch, `${entry.name} `, value);
  return item;
}

function readPointerMinute(evt) {
  if (!chartLayout) return null;
  const bounds = plotElement.getBoundingClientRect();
  const minute = chartLayout.toMinute(evt.clientX - bounds.left);
  return Math.min(DAY_END_MINUTES, Math.max(DAY_START_MINUTES, Math.round(minute)));
}

function createSvgElement(tagName, attributes = {}) {
  const element = document.createElementNS(SVG_NAMESPACE, tagName);
  Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, String(value)));
  return element;
}

function createSvgText({ x, y, text, className }) {
  const element = createSvgElement("text", { x, y, class: className });
  element.textContent = text;
  return element;
}
