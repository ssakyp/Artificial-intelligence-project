import {
  DAY_END_MINUTES, DAY_START_MINUTES, EntityKind, MapSide, appState, isSameEntity,
} from "./state.js";
import { fetchSimulation } from "./api.js";
import { attachDeliveryChart, clearDeliveryChart, renderDeliveryChart, updateDeliveryChart } from "./delivery-chart.js";
import { setTextIfChanged } from "./dom.js";
import { formatTime } from "./format.js";
import { TILE_ATTRIBUTION } from "./map-view.js";
import { loadRoadRoutes } from "./road-routes.js";
import { drawPanel } from "./render-panel.js";
import { preloadIcons } from "./icons.js";
import {
  attachDecisionFeed, clearComparison, renderComparison, resetDecisionFeed, updateDecisionFeed,
} from "./sidebar.js";

const POLICY_NAMES = Object.freeze({
  dqn: { full: "Pair-Scoring DQN", short: "DQN" },
  q_learning: { full: "Tabular Q-learning", short: "Q-learning" },
  fcfs: { full: "First come, first served", short: "FCFS" },
  random: { full: "Random driver", short: "Random" },
});
const SCENARIO_FIELDS = Object.freeze(["policy", "orders", "drivers", "k", "seed", "fresh_penalty", "reject_prob", "regime"]);
const PlayAction = Object.freeze({
  Pause: Object.freeze({ label: "Pause", icon: "pause" }),
  Play: Object.freeze({ label: "Play", icon: "play" }),
  Replay: Object.freeze({ label: "Replay day", icon: "restart" }),
});
const RunLabel = Object.freeze({ Idle: "Run simulation", Running: "Running…" });
const MILLISECONDS_PER_SECOND = 1000;
const MAX_FRAME_SECONDS = 0.25;
const STEP_MINUTES = 5;
const LARGE_STEP_MINUTES = 30;
const TOOLTIP_OFFSET_PX = 14;

const elements = Object.freeze({
  form: document.getElementById("scenarioForm"),
  runButton: document.getElementById("runButton"),
  runNote: document.getElementById("runNote"),
  runError: document.getElementById("runError"),
  verdict: document.getElementById("verdict"),
  arena: document.getElementById("arena"),
  baselineCard: document.getElementById("baselineCard"),
  policyTitle: document.getElementById("policyTitleText"),
  playButton: document.getElementById("playButton"),
  playLabel: document.getElementById("playLabel"),
  restartButton: document.getElementById("restartButton"),
  clock: document.getElementById("clock"),
  scrubber: document.getElementById("scrubber"),
  speed: document.getElementById("speed"),
  compareToggle: document.getElementById("compareToggle"),
  spoiledToggle: document.getElementById("spoiledToggle"),
  tooltip: document.getElementById("tooltip"),
});

const panels = [
  createPanel({ sideKey: MapSide.Policy, canvasId: "canvasPolicy", statsId: "policyStats", dataKey: "selectedData" }),
  createPanel({ sideKey: MapSide.Baseline, canvasId: "canvasBaseline", statsId: "baselineStats", dataKey: "baselineData" }),
];

let previousFrameTimestamp = null;

function createPanel({ sideKey, canvasId, statsId, dataKey }) {
  const canvas = document.getElementById(canvasId);
  return { sideKey, canvas, ctx: canvas.getContext("2d"), statsElement: document.getElementById(statsId), dataKey };
}

startApp();

function startApp() {
  document.querySelectorAll(".map-attrib").forEach((element) => { element.innerHTML = TILE_ATTRIBUTION; });
  preloadIcons().catch(showRunError);
  attachScenarioForm();
  attachPlaybackControls();
  attachViewToggles();
  attachKeyboardShortcuts();
  panels.forEach(attachPanel);
  attachDecisionFeed({ onHoverOrder: highlightListedOrder, onSelectOrder: selectListedOrder });
  attachDeliveryChart({ onSeek: seekTo });
  void runSimulation();
  requestAnimationFrame(tick);
}

function attachScenarioForm() {
  elements.form.addEventListener("submit", (evt) => {
    evt.preventDefault();
    void runSimulation();
  });
  elements.form.addEventListener("input", () => {
    elements.runNote.hidden = !appState.selectedData;
  });
}

async function runSimulation() {
  if (!elements.form.reportValidity()) return;
  showRunning();
  try {
    applySimulation(await fetchSimulation(readScenario()));
  } catch (error) {
    showRunError(error);
  } finally {
    showRunFinished();
  }
}

function readScenario() {
  return Object.fromEntries(SCENARIO_FIELDS.map((name) => [name, elements.form.elements[name].value]));
}

function showRunning() {
  elements.runButton.disabled = true;
  elements.runButton.textContent = RunLabel.Running;
  elements.runError.hidden = true;
  elements.arena.classList.add("is-loading");
  elements.arena.setAttribute("aria-busy", "true");
}

function showRunFinished() {
  elements.runButton.disabled = false;
  elements.runButton.textContent = RunLabel.Idle;
  elements.arena.classList.remove("is-loading");
  elements.arena.removeAttribute("aria-busy");
}

function showRunError(error) {
  elements.runError.textContent = error instanceof Error ? error.message : String(error);
  elements.runError.hidden = false;
  if (!appState.selectedData) {
    clearComparison();
    clearDeliveryChart();
    elements.verdict.textContent = "No results yet.";
  }
}

function applySimulation({ selected, baseline }) {
  const policyName = POLICY_NAMES[selected.policy] ?? { full: selected.policy, short: selected.policy };
  appState.selectedData = selected;
  appState.baselineData = baseline;
  appState.sharedBounds = measureBounds(selected);
  appState.selectedEntity = null;
  elements.policyTitle.textContent = policyName.full;
  elements.runNote.hidden = true;
  renderComparison({ policyName, policyMetrics: selected.metrics, baselineMetrics: baseline.metrics });
  renderDeliveryChart({ policyName, selected, baseline });
  resetDecisionFeed();
  restartDay();
  void loadRoadRoutes();
}

function measureBounds(trace) {
  const points = [
    ...trace.orders.flatMap((order) => [{ lat: order.p_lat, lon: order.p_lon }, { lat: order.d_lat, lon: order.d_lon }]),
    ...trace.drivers.map((driver) => ({ lat: driver.s_lat, lon: driver.s_lon })),
  ];
  const lats = points.map((point) => point.lat);
  const lons = points.map((point) => point.lon);
  return { minLat: Math.min(...lats), maxLat: Math.max(...lats), minLon: Math.min(...lons), maxLon: Math.max(...lons) };
}

function attachPlaybackControls() {
  elements.playButton.addEventListener("click", togglePlayback);
  elements.restartButton.addEventListener("click", restartDay);
  elements.scrubber.addEventListener("input", () => { appState.simTime = Number(elements.scrubber.value); });
}

function togglePlayback() {
  if (isDayFinished()) {
    restartDay();
    return;
  }
  appState.isPlaying = !appState.isPlaying;
}

function restartDay() {
  appState.simTime = DAY_START_MINUTES;
  appState.isPlaying = true;
}

function isDayFinished() {
  return appState.simTime >= DAY_END_MINUTES;
}

function stepTime(minutes) {
  seekTo(appState.simTime + minutes);
}

function seekTo(minute) {
  appState.simTime = Math.min(DAY_END_MINUTES, Math.max(DAY_START_MINUTES, minute));
}

function attachViewToggles() {
  elements.compareToggle.addEventListener("change", () => {
    const isComparing = elements.compareToggle.checked;
    elements.baselineCard.hidden = !isComparing;
    elements.arena.classList.toggle("is-single", !isComparing);
  });
  elements.spoiledToggle.addEventListener("change", () => {
    appState.showSpoiled = elements.spoiledToggle.checked;
  });
}

function attachKeyboardShortcuts() {
  document.addEventListener("keydown", (evt) => {
    if (evt.key === "Escape") {
      appState.selectedEntity = null;
      return;
    }
    if (isInteractiveTarget(evt.target) || evt.ctrlKey || evt.metaKey || evt.altKey) return;
    const action = findShortcut(evt);
    if (!action) return;
    evt.preventDefault();
    action();
  });
}

function isInteractiveTarget(target) {
  return target instanceof Element && target.closest("input, select, textarea, button, summary, a") !== null;
}

function findShortcut(evt) {
  const step = evt.shiftKey ? LARGE_STEP_MINUTES : STEP_MINUTES;
  const shortcuts = {
    " ": togglePlayback,
    ArrowRight: () => stepTime(step),
    ArrowLeft: () => stepTime(-step),
    Home: restartDay,
  };
  return shortcuts[evt.key] ?? null;
}

function attachPanel(panel) {
  observeCanvasSize(panel);
  panel.canvas.addEventListener("pointermove", (evt) => { appState.pointer = readPointer(panel, evt); });
  panel.canvas.addEventListener("pointerleave", () => {
    appState.pointer = null;
    appState.mapHoveredEntity = null;
  });
  panel.canvas.addEventListener("click", (evt) => {
    const hit = findHit(readPointer(panel, evt));
    appState.selectedEntity = hit ? { ...hit.entity, sideKey: panel.sideKey } : null;
  });
}

function observeCanvasSize(panel) {
  const observer = new ResizeObserver(([entry]) => resizeCanvas(panel, entry));
  try {
    observer.observe(panel.canvas, { box: "device-pixel-content-box" });
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    observer.observe(panel.canvas);
  }
}

function resizeCanvas(panel, entry) {
  const { width: cssWidth, height: cssHeight } = entry.contentRect;
  if (cssWidth === 0 || cssHeight === 0) return;
  const devicePixelBox = entry.devicePixelContentBoxSize?.[0];
  const pixelWidth = devicePixelBox?.inlineSize ?? Math.round(cssWidth * devicePixelRatio);
  const pixelHeight = devicePixelBox?.blockSize ?? Math.round(cssHeight * devicePixelRatio);
  panel.canvas.width = pixelWidth;
  panel.canvas.height = pixelHeight;
  panel.ctx.setTransform(pixelWidth / cssWidth, 0, 0, pixelHeight / cssHeight, 0, 0);
}

function readPointer(panel, evt) {
  const rect = panel.canvas.getBoundingClientRect();
  return { sideKey: panel.sideKey, x: evt.clientX - rect.left, y: evt.clientY - rect.top, clientX: evt.clientX, clientY: evt.clientY };
}

function findHit(pointer) {
  return appState.hoverHitboxes[pointer.sideKey]
    .find((hitbox) => Math.hypot(hitbox.x - pointer.x, hitbox.y - pointer.y) <= hitbox.radius) ?? null;
}

function highlightListedOrder(orderId) {
  appState.listHoveredEntity = orderId === null ? null : { kind: EntityKind.Order, id: orderId };
}

function selectListedOrder(orderId) {
  appState.selectedEntity = { kind: EntityKind.Order, id: orderId, sideKey: MapSide.Policy };
}

function tick(frameTimestamp) {
  const elapsedSeconds = measureFrameSeconds(frameTimestamp);
  if (appState.isPlaying && appState.selectedData) advanceTime(elapsedSeconds);
  renderFrame();
  requestAnimationFrame(tick);
}

function measureFrameSeconds(frameTimestamp) {
  const elapsedSeconds = previousFrameTimestamp === null
    ? 0
    : (frameTimestamp - previousFrameTimestamp) / MILLISECONDS_PER_SECOND;
  previousFrameTimestamp = frameTimestamp;
  return Math.min(elapsedSeconds, MAX_FRAME_SECONDS);
}

function advanceTime(elapsedSeconds) {
  appState.simTime = Math.min(DAY_END_MINUTES, appState.simTime + Number(elements.speed.value) * elapsedSeconds);
  if (isDayFinished()) appState.isPlaying = false;
}

function renderFrame() {
  syncPlaybackControls();
  listVisiblePanels().forEach(renderPanel);
  updateDecisionFeed();
  updateDeliveryChart();
  updateHover();
}

function syncPlaybackControls() {
  const clockText = formatTime(appState.simTime);
  setTextIfChanged(elements.clock, clockText);
  showPlayAction(choosePlayAction());
  if (Number(elements.scrubber.value) !== appState.simTime) elements.scrubber.value = String(appState.simTime);
  elements.scrubber.style.setProperty("--progress", `${measureDayProgress() * 100}%`);
  elements.scrubber.setAttribute("aria-valuetext", clockText);
}

function choosePlayAction() {
  if (isDayFinished()) return PlayAction.Replay;
  return appState.isPlaying ? PlayAction.Pause : PlayAction.Play;
}

function showPlayAction(action) {
  setTextIfChanged(elements.playLabel, action.label);
  elements.playButton.dataset.icon = action.icon;
}

function measureDayProgress() {
  return (appState.simTime - DAY_START_MINUTES) / (DAY_END_MINUTES - DAY_START_MINUTES);
}

function listVisiblePanels() {
  return elements.compareToggle.checked ? panels : panels.filter((panel) => panel.sideKey === MapSide.Policy);
}

function renderPanel(panel) {
  const stats = drawPanel(panel.canvas, { ctx: panel.ctx, data: appState[panel.dataKey], sideKey: panel.sideKey });
  if (stats) renderPanelStats(panel.statsElement, stats);
}

function renderPanelStats(statsElement, stats) {
  const texts = {
    freshDelivered: String(stats.freshDelivered),
    freshSpoiled: String(stats.freshSpoiled),
    busyDrivers: `${stats.busyDrivers} of ${stats.totalDrivers}`,
    waiting: String(stats.waiting),
  };
  Object.entries(texts).forEach(([key, text]) => {
    setTextIfChanged(statsElement.querySelector(`[data-stat="${key}"]`), text);
  });
}

function updateHover() {
  const pointer = appState.pointer;
  const hoverHit = pointer ? findHit(pointer) : null;
  appState.mapHoveredEntity = hoverHit?.entity ?? null;
  panels.forEach((panel) => { panel.canvas.style.cursor = hoverHit && panel.sideKey === pointer.sideKey ? "pointer" : ""; });
  if (hoverHit) {
    showTooltip(hoverHit.description, { clientX: pointer.clientX, clientY: pointer.clientY });
    return;
  }
  const selectedHit = findSelectedHit();
  if (selectedHit) {
    showTooltip(selectedHit.hitbox.description, locateHitOnScreen(selectedHit));
    return;
  }
  elements.tooltip.hidden = true;
}

function findSelectedHit() {
  const selected = appState.selectedEntity;
  const panel = listVisiblePanels().find((candidate) => candidate.sideKey === selected?.sideKey);
  if (!panel) return null;
  const hitbox = appState.hoverHitboxes[panel.sideKey].find((candidate) => isSameEntity(candidate.entity, selected));
  return hitbox ? { panel, hitbox } : null;
}

function locateHitOnScreen({ panel, hitbox }) {
  const rect = panel.canvas.getBoundingClientRect();
  return { clientX: rect.left + hitbox.x, clientY: rect.top + hitbox.y };
}

function showTooltip(text, { clientX, clientY }) {
  setTextIfChanged(elements.tooltip, text);
  elements.tooltip.style.left = `${clientX + TOOLTIP_OFFSET_PX}px`;
  elements.tooltip.style.top = `${clientY + TOOLTIP_OFFSET_PX}px`;
  elements.tooltip.hidden = false;
}
