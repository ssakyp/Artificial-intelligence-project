import { DAY_END_MINUTES, DAY_START_MINUTES, appState } from "./state.js";
import { formatTime } from "./format.js";

const SVG_NAMESPACE = "http://www.w3.org/2000/svg";
const CHART_HEIGHT = 140;
const MARGIN = Object.freeze({ top: 8, right: 30, bottom: 20, left: 28 });
const HOUR_TICKS = Object.freeze([480, 600, 720, 840, 960, 1080]);
const TARGET_Y_TICK_COUNT = 3;
const NICE_STEP_FACTORS = Object.freeze([1, 2, 5, 10]);
const END_LABEL_MIN_GAP = 13;
const BASELINE_NAME = "Nearest driver";

const SeriesSide = Object.freeze({ Policy: "policy", Baseline: "baseline" });

const plotElement = document.getElementById("deliveryChart");
const readoutElement = document.getElementById("chartReadout");

let chart = null;
let hoveredMinute = null;
let shownMinute = null;

export function renderDeliveryChart({ policyName, selected, baseline }) {
  const series = [
    { side: SeriesSide.Policy, name: policyName.short, times: collectFreshDeliveryTimes(selected) },
    { side: SeriesSide.Baseline, name: BASELINE_NAME, times: collectFreshDeliveryTimes(baseline) },
  ];
  chart = { series };
  drawChart();
}

export function clearDeliveryChart() {
  chart = null;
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
}

export function updateDeliveryChart() {
  if (!chart?.layout) return;
  const minute = hoveredMinute ?? appState.simTime;
  if (minute === shownMinute && chart.drawnAt === appState.simTime) return;
  shownMinute = minute;
  chart.drawnAt = appState.simTime;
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

function drawChart() {
  if (!chart) return;
  const width = plotElement.clientWidth;
  if (width === 0) return;
  chart.layout = buildLayout({ width, series: chart.series });
  plotElement.replaceChildren(buildSvg(chart.layout));
  shownMinute = null;
  updateDeliveryChart();
}

function buildLayout({ width, series }) {
  const largestTotal = Math.max(1, ...series.map((entry) => entry.times.length));
  const yTickStep = chooseNiceStep(largestTotal / TARGET_Y_TICK_COUNT);
  const yMax = Math.ceil(largestTotal / yTickStep) * yTickStep;
  const plot = { left: MARGIN.left, right: width - MARGIN.right, top: MARGIN.top, bottom: CHART_HEIGHT - MARGIN.bottom };
  const toX = (minute) => plot.left + (minute - DAY_START_MINUTES) / (DAY_END_MINUTES - DAY_START_MINUTES) * (plot.right - plot.left);
  const toY = (count) => plot.bottom - count / yMax * (plot.bottom - plot.top);
  const toMinute = (x) => DAY_START_MINUTES + (x - plot.left) / (plot.right - plot.left) * (DAY_END_MINUTES - DAY_START_MINUTES);
  const yTicks = Array.from({ length: yMax / yTickStep + 1 }, (_, index) => index * yTickStep);
  return { width, plot, toX, toY, toMinute, yTicks, series };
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
    "aria-label": describeChart(layout.series),
  });
  svg.append(
    buildGrid(layout),
    buildClipPath(layout),
    ...layout.series.map((entry) => buildSeriesLines({ layout, entry })),
    ...buildEndLabels(layout),
    buildMarkerGroup({ layout, className: "chart-crosshair" }),
    buildMarkerGroup({ layout, className: "chart-playhead" }),
  );
  return svg;
}

function describeChart(series) {
  const totals = series.map((entry) => `${entry.name} ${entry.times.length}`).join(", ");
  return `Fresh orders delivered over the day. By 18:00: ${totals}.`;
}

function buildGrid(layout) {
  const { plot, toX, toY } = layout;
  const grid = createSvgElement("g", { class: "chart-grid", "aria-hidden": "true" });
  layout.yTicks.forEach((count) => {
    grid.append(
      createSvgElement("line", { x1: plot.left, x2: plot.right, y1: toY(count), y2: toY(count), class: count === 0 ? "chart-baseline" : "" }),
      createSvgText({ x: plot.left - 6, y: toY(count) + 4, text: String(count), className: "chart-y-label" }),
    );
  });
  HOUR_TICKS.forEach((minute) => {
    grid.append(createSvgText({ x: toX(minute), y: CHART_HEIGHT - 4, text: formatTime(minute), className: "chart-x-label" }));
  });
  return grid;
}

function buildClipPath(layout) {
  const definitions = createSvgElement("defs");
  const clipPath = createSvgElement("clipPath", { id: "chartPlayedClip" });
  clipPath.append(createSvgElement("rect", { x: 0, y: 0, width: layout.plot.left, height: CHART_HEIGHT, class: "chart-played-rect" }));
  definitions.append(clipPath);
  return definitions;
}

function buildSeriesLines({ layout, entry }) {
  const path = buildStepPath({ layout, times: entry.times });
  const group = createSvgElement("g", { class: `chart-series ${entry.side}`, "aria-hidden": "true" });
  group.append(
    createSvgElement("path", { d: path, class: "chart-line is-ahead" }),
    createSvgElement("path", { d: path, class: "chart-line", "clip-path": "url(#chartPlayedClip)" }),
  );
  return group;
}

function buildStepPath({ layout, times }) {
  const { toX, toY } = layout;
  const steps = times.map((minute, index) => `H${toX(minute).toFixed(1)}V${toY(index + 1).toFixed(1)}`);
  return `M${toX(DAY_START_MINUTES)},${toY(0)}${steps.join("")}H${toX(DAY_END_MINUTES)}`;
}

function buildEndLabels(layout) {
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
  playedRect.setAttribute("width", String(chart.layout.toX(minute)));
  moveMarker({ group: plotElement.querySelector(".chart-playhead"), minute });
}

function moveCrosshair(minute) {
  const group = plotElement.querySelector(".chart-crosshair");
  group.classList.toggle("is-visible", minute !== null);
  if (minute !== null) moveMarker({ group, minute });
}

function moveMarker({ group, minute }) {
  const { toX, toY, series } = chart.layout;
  const x = toX(minute).toFixed(1);
  const line = group.querySelector("line");
  line.setAttribute("x1", x);
  line.setAttribute("x2", x);
  group.querySelectorAll("circle").forEach((circle, index) => {
    circle.setAttribute("cx", x);
    circle.setAttribute("cy", toY(countDeliveredBy(series[index].times, minute)).toFixed(1));
  });
}

function showReadout(minute) {
  const parts = chart.series.map((entry) => ({ entry, count: countDeliveredBy(entry.times, minute) }));
  const readoutText = `${formatTime(minute)} ${parts.map(({ entry, count }) => `${entry.name} ${count}`).join(" ")}`;
  if (readoutElement.dataset.text === readoutText) return;
  readoutElement.dataset.text = readoutText;
  readoutElement.replaceChildren(
    createReadoutTime(minute),
    ...parts.map(createReadoutValue),
  );
}

function createReadoutTime(minute) {
  const time = document.createElement("strong");
  time.textContent = formatTime(minute);
  return time;
}

function createReadoutValue({ entry, count }) {
  const item = document.createElement("span");
  item.className = "chart-readout-value";
  const swatch = document.createElement("span");
  swatch.className = `swatch-line ${entry.side}`;
  const value = document.createElement("strong");
  value.textContent = String(count);
  item.append(swatch, `${entry.name} `, value);
  return item;
}

function readPointerMinute(evt) {
  if (!chart?.layout) return null;
  const bounds = plotElement.getBoundingClientRect();
  const minute = chart.layout.toMinute(evt.clientX - bounds.left);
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
