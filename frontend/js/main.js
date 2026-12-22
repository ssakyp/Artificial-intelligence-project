import {
  DAY_END_MINUTES, DAY_START_MINUTES, EntityKind, MapSide, ThemeMode, ViewMode, appState,
  computeDiffWins, detectKeyMoments, isRushHour,
} from "./state.js";
import { fetchSimulation } from "./api.js";
import { attachDeliveryChart, clearDeliveryChart, renderDeliveryChart, updateDeliveryChart } from "./delivery-chart.js";
import { applyScenarioFromUrl, buildMomentLink, readLinkedMoment, showScenarioInUrl } from "./scenario-link.js";
import { setTextIfChanged } from "./dom.js";
import { formatTime } from "./format.js";
import { TILE_ATTRIBUTION } from "./map-view.js";
import { RouteLoadResult, loadRoadRoutes } from "./road-routes.js";
import { hideRunProgress, showSimulationStep } from "./run-progress.js";
import { drawPanel } from "./render-panel.js";
import { drawSimplePanel } from "./simple-panel.js";
import { attachSimpleView, isSimpleView, readSavedView, showView, syncSimpleView } from "./simple-view.js";
import { flyToPoint, resetCamera, smoothResetCamera, stepCameraAnimation } from "./map-camera.js";
import { MapZoomAction, attachMapGestures, attachZoomControls, syncZoomControls, zoomFirstMap } from "./map-gestures.js";
import { preloadIcons } from "./icons.js";
import {
  attachDecisionFeed, clearComparison, renderComparison, resetDecisionFeed, updateDecisionFeed,
} from "./sidebar.js";
import { attachLabModal, closeLabModal, isLabModalOpen, openLabModal } from "./lab-modal.js";
import { attachChallengeMode, buildChallengeQuestions, exitChallenge, isChallengeActive, startChallenge } from "./challenge.js";
import { clearWhatIfPreview } from "./whatif.js";
import {
  CONDITION_SETTING_NAMES, DEFAULT_CONDITION_SETTINGS, ScenarioMode, describeDriverProfile, describeWeatherAt,
  isBrokenDown, listActiveZones, renderConditionsPanel, syncConditionOptions,
} from "./conditions.js";

const POLICY_NAMES = {
  dqn: { full: "Pair-Scoring DQN", short: "DQN" },
  dqn_original: { full: "DQN (trained on ideal)", short: "Ideal DQN" },
  dqn_no_fresh: { full: "DQN (No Fresh Feat)", short: "DQN-NF" },
  dqn_no_spoil: { full: "DQN (No Spoil Pen)", short: "DQN-NP" },
  q_learning: { full: "Tabular Q-learning", short: "Q-learning" },
  nearest: { full: "Nearest driver", short: "Nearest" },
  fcfs: { full: "First come, first served", short: "FCFS" },
  random: { full: "Random driver", short: "Random" },
  live_trained: { full: "Live-Trained RL", short: "Live RL" },
};

const DEMO_PRESETS = Object.freeze({
  realistic_day: {
    policy: "dqn", baseline: "nearest", orders: "100", drivers: "20", regime: "mixed", mode: ScenarioMode.Realistic,
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "0",
  },
  snowstorm: {
    policy: "dqn", baseline: "nearest", orders: "100", drivers: "20", regime: "busy", mode: ScenarioMode.Realistic,
    weather: "snow",
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "0",
  },
  busy_rush: {
    policy: "dqn", baseline: "nearest", orders: "100", drivers: "20", regime: "busy",
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "1",
  },
  ablation_duel: {
    policy: "dqn", baseline: "dqn_no_spoil", orders: "100", drivers: "20", regime: "busy",
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "0",
  },
  q_small: {
    policy: "q_learning", baseline: "nearest", orders: "20", drivers: "5", regime: "mixed",
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "1",
  },
  fairness_cap: {
    policy: "dqn", baseline: "nearest", orders: "100", drivers: "20", regime: "busy",
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "5", with_cpsat: "0",
  },
  city_500: {
    policy: "dqn", baseline: "nearest", orders: "500", drivers: "50", regime: "mixed",
    k: "5", reject_prob: "0.1", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "0",
  },
  stress_reject: {
    policy: "dqn", baseline: "nearest", orders: "100", drivers: "20", regime: "busy",
    k: "5", reject_prob: "0.3", fresh_penalty: "-15", seed: "1002", max_trips: "0", with_cpsat: "0",
  },
});

const SCENARIO_FIELDS = Object.freeze([
  "policy", "baseline", "orders", "drivers", "k", "seed", "fresh_penalty", "reject_prob", "regime", "max_trips", "with_cpsat",
  ...CONDITION_SETTING_NAMES,
]);
const THEME_STORAGE_KEY = "food-rescue-theme";

const PlayAction = Object.freeze({
  Pause: Object.freeze({ label: "Pause", icon: "pause" }),
  Play: Object.freeze({ label: "Play", icon: "play" }),
  Replay: Object.freeze({ label: "Replay", icon: "restart" }),
});
const RunLabel = Object.freeze({ Idle: "Run", Running: "Running…" });
const CopyLabel = Object.freeze({ Idle: "Link", Copied: "Copied!", Failed: "Error" });
const COPY_FEEDBACK_MS = 2000;
const MILLISECONDS_PER_SECOND = 1000;
const MAX_FRAME_SECONDS = 0.25;
const STEP_MINUTES = 5;
const LARGE_STEP_MINUTES = 30;
const TOOLTIP_OFFSET_PX = 14;
const DETAILED_VIEW_KEYS = Object.freeze(["n", "t", "c", "l", "h", "w"]);

const elements = Object.freeze({
  sidebar: document.getElementById("sidebar"),
  sidebarToggle: document.getElementById("sidebarToggle"),
  helpButton: document.getElementById("helpButton"),
  helpModal: document.getElementById("helpModal"),
  helpClose: document.getElementById("helpClose"),
  form: document.getElementById("scenarioForm"),
  presetBar: document.getElementById("presetBar"),
  runButton: document.getElementById("runButton"),
  copyLinkButton: document.getElementById("copyLinkButton"),
  exportJsonButton: document.getElementById("exportJsonButton"),
  copyStatus: document.getElementById("copyStatus"),
  runNote: document.getElementById("runNote"),
  runError: document.getElementById("runError"),
  verdict: document.getElementById("verdict"),
  arena: document.getElementById("arena"),
  baselineCard: document.getElementById("baselineCard"),
  policyTitle: document.getElementById("policyTitleText"),
  baselineTitle: document.getElementById("baselineTitleText"),
  policyProgressBar: document.getElementById("policyProgressBar"),
  baselineProgressBar: document.getElementById("baselineProgressBar"),
  liveAdvantageBadge: document.getElementById("liveAdvantageBadge"),
  mdpHud: document.getElementById("mdpHud"),
  driverHud: document.getElementById("driverHud"),
  liveTicker: document.getElementById("liveTicker"),
  playButton: document.getElementById("playButton"),
  playLabel: document.getElementById("playLabel"),
  restartButton: document.getElementById("restartButton"),
  demoTourButton: document.getElementById("demoTourButton"),
  demoTourLabel: document.getElementById("demoTourLabel"),
  challengeButton: document.getElementById("challengeButton"),
  challengeLabel: document.getElementById("challengeLabel"),
  labButton: document.getElementById("labButton"),
  tourBanner: document.getElementById("tourBanner"),
  tourStepPill: document.getElementById("tourStepPill"),
  tourTitle: document.getElementById("tourTitle"),
  tourDesc: document.getElementById("tourDesc"),
  tourPrev: document.getElementById("tourPrev"),
  tourNext: document.getElementById("tourNext"),
  tourClose: document.getElementById("tourClose"),
  timelineMoments: document.getElementById("timelineMoments"),
  clock: document.getElementById("clock"),
  rushBadge: document.getElementById("rushBadge"),
  timelineRushBands: document.getElementById("timelineRushBands"),
  scrubber: document.getElementById("scrubber"),
  speed: document.getElementById("speed"),
  diffWinsToggle: document.getElementById("diffWinsToggle"),
  heatmapToggle: document.getElementById("heatmapToggle"),
  compareToggle: document.getElementById("compareToggle"),
  spoiledToggle: document.getElementById("spoiledToggle"),
  themeToggle: document.getElementById("themeToggle"),
  themeIcon: document.getElementById("themeIcon"),
  themeLabel: document.getElementById("themeLabel"),
  tooltip: document.getElementById("tooltip"),
});

const panels = [
  createPanel({ sideKey: MapSide.Policy, canvasId: "canvasPolicy", statsId: "policyStats", progressBar: elements.policyProgressBar, dataKey: "selectedData" }),
  createPanel({ sideKey: MapSide.Baseline, canvasId: "canvasBaseline", statsId: "baselineStats", progressBar: elements.baselineProgressBar, dataKey: "baselineData" }),
];

let previousFrameTimestamp = null;
let shownScenario = null;
let copyFeedbackTimer = null;
let lastTooltipKey = null;
let lastDriverHudKey = null;
let lastTickerId = null;
let lastMdpHudKey = null;
let activeTourIndex = -1;

function createPanel({ sideKey, canvasId, statsId, progressBar, dataKey }) {
  const canvas = document.getElementById(canvasId);
  return { sideKey, canvas, ctx: canvas.getContext("2d"), statsElement: document.getElementById(statsId), progressBar, dataKey };
}

startApp();

function startApp() {
  document.querySelectorAll(".map-attrib").forEach((element) => { element.innerHTML = TILE_ATTRIBUTION; });
  preloadIcons().catch(showRunError);
  initTheme();
  attachTabs();
  attachViewModes();
  attachSidebarToggle();
  attachHelpModal();
  applyScenarioFromUrl({ form: elements.form, fieldNames: SCENARIO_FIELDS });
  attachScenarioForm();
  attachPresets();
  attachCopyLink();
  attachPlaybackControls();
  attachKeyMomentControls();
  attachChallengeAndLab();
  attachSpeedPills();
  attachViewToggles();
  attachKeyboardShortcuts();
  attachDriverHudAndTicker();
  panels.forEach(attachPanel);
  attachZoomControls();
  attachDecisionFeed({
    onHoverOrder: highlightListedOrder,
    onSelectDecision: selectListedDecision,
    onSelectDriver: focusDriverById,
    onJumpToMinute: pauseAt,
    onClearInspector: clearSelection,
  });
  attachDeliveryChart({ onSeek: seekTo });
  void runScenario(readLinkedMoment());
  requestAnimationFrame(tick);
}

function initTheme() {
  const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
  applyTheme(saved === ThemeMode.Light ? ThemeMode.Light : ThemeMode.Dark);
  elements.themeToggle.addEventListener("click", toggleTheme);
}

function toggleTheme() {
  const next = appState.theme === ThemeMode.Dark ? ThemeMode.Light : ThemeMode.Dark;
  applyTheme(next);
  window.localStorage.setItem(THEME_STORAGE_KEY, next);
}

function applyTheme(theme) {
  appState.theme = theme;
  document.documentElement.dataset.theme = theme;
  const isDark = theme === ThemeMode.Dark;
  elements.themeToggle.setAttribute("aria-pressed", String(isDark));
  elements.themeIcon.textContent = isDark ? "☀" : "☾";
  elements.themeLabel.textContent = isDark ? "Light" : "Dark";
}

function attachTabs() {
  document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchSidebarTab(btn.dataset.tab));
  });
}

function switchSidebarTab(tabName) {
  document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".tab-pane[data-pane]").forEach((pane) => {
    pane.hidden = pane.dataset.pane !== tabName;
  });
}

function attachViewModes() {
  showView(readSavedView());
  attachSimpleView({
    onViewChange: changeView,
    onClearSelection: clearSelection,
    onTryRealisticDay: () => runPreset("realistic_day"),
  });
}

function changeView(viewMode) {
  clearSelection();
  if (viewMode === ViewMode.Simple) {
    exitDemoTour();
    exitChallenge();
    switchSidebarTab("insights");
    showBothMaps();
  }
  showView(viewMode);
}

function showBothMaps() {
  elements.compareToggle.checked = true;
  syncMapLayout();
}

function ensureSidebarVisible() {
  if (elements.sidebar.classList.contains("is-collapsed")) {
    elements.sidebar.classList.remove("is-collapsed");
    document.body.classList.remove("is-focus");
    elements.sidebarToggle.setAttribute("aria-expanded", "true");
  }
}

function toggleFocusMode() {
  const collapsed = elements.sidebar.classList.toggle("is-collapsed");
  document.body.classList.toggle("is-focus", collapsed);
  elements.sidebarToggle.setAttribute("aria-expanded", String(!collapsed));
}

function attachSidebarToggle() {
  elements.sidebarToggle?.addEventListener("click", toggleFocusMode);
}

function attachHelpModal() {
  const close = () => { elements.helpModal.hidden = true; };
  elements.helpButton?.addEventListener("click", () => { elements.helpModal.hidden = false; });
  elements.helpClose?.addEventListener("click", close);
  elements.helpModal?.addEventListener("click", (evt) => {
    if (evt.target === elements.helpModal) close();
  });
}

function attachSpeedPills() {
  document.querySelectorAll(".speed-pill[data-speed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      elements.speed.value = btn.dataset.speed;
      document.querySelectorAll(".speed-pill[data-speed]").forEach((b) => {
        b.classList.toggle("is-active", b === btn);
      });
    });
  });
}

function attachPresets() {
  elements.presetBar?.addEventListener("click", (evt) => {
    const btn = evt.target.closest("button[data-preset]");
    if (btn) runPreset(btn.dataset.preset);
  });
}

function runPreset(presetKey) {
  const preset = { ...DEFAULT_CONDITION_SETTINGS, ...DEMO_PRESETS[presetKey] };
  Object.entries(preset).forEach(([name, value]) => {
    const field = elements.form.elements[name];
    if (field.type === "checkbox") field.checked = value === "1";
    else field.value = value;
  });
  syncConditionOptions(elements.form);
  markActivePreset(presetKey);
  void runScenario();
}

function markActivePreset(activeKey = null) {
  elements.presetBar?.querySelectorAll("button[data-preset]").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.preset === activeKey);
  });
}

function attachKeyMomentControls() {
  elements.demoTourButton?.addEventListener("click", () => {
    if (activeTourIndex >= 0) exitDemoTour();
    else startDemoTour();
  });
  elements.tourPrev?.addEventListener("click", () => stepDemoTour(-1));
  elements.tourNext?.addEventListener("click", () => stepDemoTour(1));
  elements.tourClose?.addEventListener("click", exitDemoTour);
  elements.timelineMoments?.addEventListener("click", (evt) => {
    const pin = evt.target.closest("button[data-moment-idx]");
    if (!pin) return;
    const moment = appState.keyMoments[Number(pin.dataset.momentIdx)];
    if (moment) activateKeyMoment(moment, { fly: true });
  });
}

function attachChallengeAndLab() {
  elements.labButton?.addEventListener("click", () => openLabModal("arena"));
  attachLabModal({
    getScenario: readScenario,
    onSelectPolicy(policyId) {
      elements.form.elements.policy.value = policyId;
      markActivePreset(null);
      void runScenario();
    },
    onLiveAgentReady(meta) {
      syncLiveAgentOption(meta);
    },
    onDeployLiveAgent(meta) {
      syncLiveAgentOption(meta);
      const mapFields = {
        policy: "live_trained",
        baseline: "nearest",
        orders: String(meta.orders),
        drivers: String(meta.drivers),
        k: String(meta.k),
        fresh_penalty: String(meta.fresh_penalty),
        reject_prob: String(meta.reject_prob),
        regime: meta.regime,
        seed: String(meta.seed),
        max_trips: String(meta.max_trips ?? 0),
        with_cpsat: meta.orders <= 100 ? "1" : "0",
      };
      Object.entries(mapFields).forEach(([name, value]) => {
        const field = elements.form.elements[name];
        if (!field) return;
        if (field.type === "checkbox") field.checked = value === "1";
        else field.value = value;
      });
      markActivePreset(null);
      void runScenario();
    },
  });

  elements.challengeButton?.addEventListener("click", () => {
    if (isChallengeActive()) {
      exitChallenge();
      return;
    }
    exitDemoTour();
    const started = startChallenge();
    if (started && elements.challengeLabel) elements.challengeLabel.textContent = "Stop";
  });

  attachChallengeMode({
    onFocusDecision(decision) {
      pauseAt(decision.time);
      appState.selectedEntity = { kind: EntityKind.Order, id: decision.order_id, sideKey: MapSide.Policy };
      appState.selectedDecisionId = decision.id;
      const order = appState.selectedData?.orders?.find((o) => o.id === decision.order_id);
      if (order) flyToPoint({ lat: order.p_lat, lon: order.p_lon, zoom: 2.4 });
    },
    onReveal(decision) {
      appState.selectedEntity = { kind: EntityKind.Order, id: decision.order_id, sideKey: MapSide.Policy };
      appState.selectedDecisionId = decision.id;
      ensureSidebarVisible();
      switchSidebarTab("xai");
    },
    onExit() {
      if (elements.challengeLabel) elements.challengeLabel.textContent = "Quiz";
    },
    onFinish() {
      if (elements.challengeLabel) elements.challengeLabel.textContent = "Quiz";
      smoothResetCamera();
    },
  });
}

function syncLiveAgentOption(meta) {
  if (!meta) return;
  appState.liveAgentMeta = meta;
  POLICY_NAMES.live_trained = { full: meta.label, short: "Live RL" };
  ["policy", "baseline"].forEach((selectId) => {
    const sel = elements.form?.elements?.[selectId];
    const opt = sel?.querySelector('option[value="live_trained"]');
    if (opt) {
      opt.hidden = false;
      opt.textContent = `★ ${meta.label}`;
    }
  });
}

function focusDriverById(driverId) {
  const data = appState.selectedData;
  if (!data) return;
  const driver = data.drivers.find((d) => d.id === driverId);
  if (!driver) return;
  appState.selectedEntity = { kind: EntityKind.Driver, id: driverId, sideKey: MapSide.Policy };
  appState.selectedDecisionId = null;
  lastDriverHudKey = null;
  // Find driver's current or start coordinates to fly smoothly to them
  const latestTrip = data.trips.filter((t) => t.driver_id === driverId && t.start_time <= appState.simTime).at(-1);
  const target = latestTrip
    ? (appState.simTime < latestTrip.pickup_time
      ? { lat: latestTrip.p_lat, lon: latestTrip.p_lon }
      : { lat: latestTrip.d_lat, lon: latestTrip.d_lon })
    : { lat: driver.s_lat, lon: driver.s_lon };
  flyToPoint({ lat: target.lat, lon: target.lon, zoom: 2.25 });
}

function renderKeyMoments() {
  const moments = appState.keyMoments;
  elements.demoTourButton.disabled = moments.length === 0;
  exitDemoTour();
  exitChallenge();
  if (elements.challengeButton) {
    const hasQuiz = buildChallengeQuestions(appState.selectedData, appState.baselineData).length > 0;
    elements.challengeButton.disabled = !hasQuiz;
  }
  if (!elements.timelineMoments) return;
  elements.timelineMoments.innerHTML = moments
    .map((m, idx) => {
      const pct = ((m.time - DAY_START_MINUTES) / (DAY_END_MINUTES - DAY_START_MINUTES)) * 100;
      return `<button type="button" class="moment-pin kind-${m.kind}" data-moment-idx="${idx}" style="left: ${pct.toFixed(2)}%" title="${formatTime(m.time)} · ${m.label}" aria-label="${formatTime(m.time)} ${m.label}"></button>`;
    })
    .join("");
}

function startDemoTour() {
  if (!appState.keyMoments.length) return;
  exitChallenge();
  activeTourIndex = 0;
  showTourStop(0);
}

function stepDemoTour(delta) {
  const total = appState.keyMoments.length;
  if (!total) return;
  if (activeTourIndex < 0) {
    startDemoTour();
    return;
  }
  const nextIdx = activeTourIndex + delta;
  if (nextIdx >= total) {
    exitDemoTour();
    smoothResetCamera();
    return;
  }
  activeTourIndex = Math.max(0, nextIdx);
  showTourStop(activeTourIndex);
}

function showTourStop(index) {
  const moments = appState.keyMoments;
  const moment = moments[index];
  if (!moment) return;
  elements.tourBanner.hidden = false;
  elements.tourStepPill.textContent = `${index + 1} / ${moments.length}`;
  elements.tourTitle.textContent = `${formatTime(moment.time)} · ${moment.shortLabel}`;
  elements.tourDesc.textContent = describeTourStop(moment);
  elements.tourPrev.disabled = index === 0;
  elements.tourNext.textContent = index === moments.length - 1 ? "Finish ✓" : "Next →";
  elements.demoTourLabel.textContent = "Exit";
  activateKeyMoment(moment, { fly: true });
}

function describeTourStop(moment) {
  if (moment.kind === "xai") {
    return `DQN picks an alternate driver for fresh #${moment.orderId} so the closest driver stays free.`;
  }
  if (moment.kind === "defer") {
    return `In rush hour, DQN holds non-fresh #${moment.orderId} for 10m to protect capacity for fresh food.`;
  }
  if (moment.kind === "save") {
    return `AI rescues fresh #${moment.orderId} (★ AI SAVE) while Nearest lets the same order spoil (✕ MISSED).`;
  }
  if (moment.kind === "decline") {
    return `Driver D${appState.selectedData?.decision_events?.find((d) => d.id === moment.decisionId)?.driver_id ?? ""} declines #${moment.orderId} (5m cooldown); AI re-routes.`;
  }
  return `City view: watch DQN pull ahead as green ★ AI SAVE markers accumulate.`;
}

function exitDemoTour() {
  activeTourIndex = -1;
  if (elements.tourBanner) elements.tourBanner.hidden = true;
  if (elements.demoTourLabel) elements.demoTourLabel.textContent = "Tour";
}

function jumpToNextKeyMoment() {
  const moments = appState.keyMoments;
  if (!moments.length) return;
  const next = moments.find((m) => m.time > appState.simTime + 1) ?? moments[0];
  activateKeyMoment(next, { fly: true });
}

function activateKeyMoment(moment, { fly = false } = {}) {
  pauseAt(moment.time);
  if (moment.orderId !== null) {
    appState.selectedEntity = { kind: EntityKind.Order, id: moment.orderId, sideKey: MapSide.Policy };
    appState.selectedDecisionId = moment.decisionId ?? null;
    ensureSidebarVisible();
    switchSidebarTab("xai");
    if (fly) {
      const order = appState.selectedData?.orders?.find((o) => o.id === moment.orderId);
      if (order) flyToPoint({ lat: order.p_lat, lon: order.p_lon, zoom: 2.35 });
    }
  } else {
    clearSelection();
    if (fly) smoothResetCamera();
  }
}

function attachDriverHudAndTicker() {
  elements.driverHud?.addEventListener("click", (evt) => {
    if (evt.target.closest("[data-close-hud]")) {
      clearSelection();
      return;
    }
    const tripBtn = evt.target.closest("button[data-jump-order]");
    if (tripBtn) {
      const orderId = Number(tripBtn.dataset.jumpOrder);
      const startMinute = Number(tripBtn.dataset.jumpTime);
      const ev = (appState.selectedData?.decision_events ?? []).find(
        (d) => d.order_id === orderId && d.action_type !== "defer" && d.action_type !== "rejected",
      );
      if (ev) {
        ensureSidebarVisible();
        switchSidebarTab("xai");
        selectListedDecision({ orderId, decisionId: ev.id });
      } else {
        pauseAt(startMinute);
      }
      const order = appState.selectedData?.orders?.find((o) => o.id === orderId);
      if (order) flyToPoint({ lat: order.p_lat, lon: order.p_lon, zoom: 2.35 });
    }
  });
  elements.liveTicker?.addEventListener("click", () => {
    const id = Number(elements.liveTicker.dataset.decisionId);
    const orderId = Number(elements.liveTicker.dataset.orderId);
    if (Number.isFinite(id) && Number.isFinite(orderId)) {
      ensureSidebarVisible();
      switchSidebarTab("xai");
      selectListedDecision({ orderId, decisionId: id });
    }
  });
}

async function runScenario(linkedMoment = null) {
  const hasNewResult = await runSimulation();
  if (!hasNewResult) return;
  lockPlayback();
  const routeResult = await loadRoadRoutes();
  if (routeResult === RouteLoadResult.Replaced) return;
  unlockPlayback();
  if (linkedMoment === null) restartDay();
  else pauseAt(linkedMoment);
}

function lockPlayback() {
  elements.playButton.disabled = true;
  elements.restartButton.disabled = true;
}

function unlockPlayback() {
  elements.playButton.disabled = false;
  elements.restartButton.disabled = false;
}

function isPlaybackLocked() {
  return elements.playButton.disabled;
}

function pauseAt(minute) {
  seekTo(minute);
  appState.isPlaying = false;
}

function clearSelection() {
  appState.selectedEntity = null;
  appState.selectedDecisionId = null;
  clearWhatIfPreview();
}

function attachCopyLink() {
  elements.copyLinkButton.addEventListener("click", () => void copyMomentLink());
  elements.exportJsonButton?.addEventListener("click", exportScenarioReport);
}

function exportScenarioReport() {
  if (!appState.selectedData || !appState.baselineData) return;
  const payload = {
    scenario: shownScenario,
    policy: {
      name: appState.selectedData.policy,
      metrics: appState.selectedData.metrics,
      action_breakdown: appState.selectedData.action_breakdown,
      driver_workload: appState.selectedData.driver_workload,
    },
    baseline: {
      name: appState.baselineData.policy,
      metrics: appState.baselineData.metrics,
    },
    oracle: appState.oracleData,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `food_rescue_${appState.selectedData.policy}_seed${shownScenario?.seed ?? "run"}.json`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function copyMomentLink() {
  const link = buildMomentLink({ scenario: shownScenario, minute: Math.floor(appState.simTime) });
  try {
    await navigator.clipboard.writeText(link);
    showCopyFeedback(CopyLabel.Copied);
  } catch {
    showCopyFeedback(CopyLabel.Failed);
  }
}

function showCopyFeedback(label) {
  elements.copyLinkButton.textContent = label;
  elements.copyStatus.textContent = label === CopyLabel.Copied ? "Link copied." : "Couldn't copy the link. Copy it from the address bar instead.";
  window.clearTimeout(copyFeedbackTimer);
  copyFeedbackTimer = window.setTimeout(() => { elements.copyLinkButton.textContent = CopyLabel.Idle; }, COPY_FEEDBACK_MS);
}

function attachScenarioForm() {
  syncConditionOptions(elements.form);
  elements.form.addEventListener("input", () => syncConditionOptions(elements.form));
  elements.form.addEventListener("submit", (evt) => {
    evt.preventDefault();
    void runScenario();
  });
  elements.form.addEventListener("input", () => {
    markActivePreset(null);
    elements.runNote.hidden = !appState.selectedData;
  });
  elements.form.addEventListener("change", () => {
    elements.runNote.hidden = !appState.selectedData;
  });
}

async function runSimulation() {
  if (!elements.form.reportValidity()) return false;
  const scenario = readScenario();
  showRunning(scenario);
  try {
    applySimulation(await fetchSimulation(scenario));
    shownScenario = scenario;
    showScenarioInUrl(scenario);
    elements.copyLinkButton.disabled = false;
    if (elements.exportJsonButton) elements.exportJsonButton.disabled = false;
    switchSidebarTab("insights");
    return true;
  } catch (error) {
    hideRunProgress();
    showRunError(error);
    return false;
  } finally {
    showRunFinished();
  }
}

function readScenario() {
  return Object.fromEntries(
    SCENARIO_FIELDS.map((name) => {
      const field = elements.form.elements[name];
      if (field.type === "checkbox") return [name, field.checked ? "1" : "0"];
      return [name, field.value];
    }),
  );
}

function showRunning(scenario) {
  elements.runButton.disabled = true;
  elements.runButton.textContent = RunLabel.Running;
  elements.runError.hidden = true;
  elements.arena.setAttribute("aria-busy", "true");
  showSimulationStep(describeRun(scenario));
}

function describeRun(scenario) {
  const policyName = POLICY_NAMES[scenario.policy]?.short ?? scenario.policy;
  const baselineName = POLICY_NAMES[scenario.baseline]?.short ?? scenario.baseline;
  const cpsatNote = scenario.with_cpsat === "1" ? " + CP-SAT" : "";
  return `${policyName} vs. ${baselineName}${cpsatNote} · ${scenario.mode} · ${scenario.orders} orders · ${scenario.drivers} drivers`;
}

function showRunFinished() {
  elements.runButton.disabled = false;
  elements.runButton.textContent = RunLabel.Idle;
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

function applySimulation({ selected, baseline, oracle = null, live_agent = null }) {
  if (live_agent) syncLiveAgentOption(live_agent);
  const policyName = POLICY_NAMES[selected.policy] ?? { full: selected.policy, short: selected.policy };
  const baselineName = POLICY_NAMES[baseline.policy] ?? { full: baseline.policy, short: baseline.policy };
  appState.selectedData = selected;
  appState.baselineData = baseline;
  appState.oracleData = oracle;
  appState.sharedBounds = measureBounds(selected);
  appState.selectedEntity = null;
  appState.selectedDecisionId = null;
  clearWhatIfPreview();
  appState.savedByPolicyIds = computeDiffWins(selected, baseline);
  appState.keyMoments = detectKeyMoments(selected, baseline);
  elements.policyTitle.textContent = policyName.full;
  elements.baselineTitle.textContent = `${baselineName.full}${baseline.policy === "nearest" ? " (baseline)" : ""}`;
  elements.timelineRushBands.hidden = (selected.regime ?? "mixed") === "quiet";
  elements.runNote.hidden = true;
  renderKeyMoments();
  renderComparison({
    policyName,
    baselineName,
    policyMetrics: selected.metrics,
    baselineMetrics: baseline.metrics,
    oracle,
    selected,
    baseline,
  });
  renderConditionsPanel({ policyName, baselineName, selected, baseline });
  renderDeliveryChart({ policyName, baselineName, selected, baseline, oracle });
  resetDecisionFeed();
  resetCamera();
  holdAtDayStart();
}

function holdAtDayStart() {
  appState.simTime = DAY_START_MINUTES;
  appState.isPlaying = false;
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
  if (isPlaybackLocked()) return;
  if (isDayFinished()) {
    restartDay();
    return;
  }
  appState.isPlaying = !appState.isPlaying;
}

function restartDay() {
  if (isPlaybackLocked()) return;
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
  elements.diffWinsToggle?.addEventListener("change", () => {
    appState.showDiffWins = elements.diffWinsToggle.checked;
  });
  elements.heatmapToggle?.addEventListener("change", () => {
    appState.showHeatmap = elements.heatmapToggle.checked;
  });
  elements.compareToggle.addEventListener("change", syncMapLayout);
  elements.spoiledToggle.addEventListener("change", () => {
    appState.showSpoiled = elements.spoiledToggle.checked;
  });
}

function syncMapLayout() {
  const isComparing = elements.compareToggle.checked;
  elements.baselineCard.hidden = !isComparing;
  elements.arena.classList.toggle("is-single", !isComparing);
}

function attachKeyboardShortcuts() {
  document.addEventListener("keydown", (evt) => {
    if (evt.key === "Escape") {
      if (isLabModalOpen()) closeLabModal();
      else if (!elements.helpModal.hidden) elements.helpModal.hidden = true;
      else if (isChallengeActive()) exitChallenge();
      else if (activeTourIndex >= 0) exitDemoTour();
      else clearSelection();
      return;
    }
    if (isLabModalOpen() || !elements.helpModal.hidden) return;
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
  const key = evt.key.length === 1 ? evt.key.toLowerCase() : evt.key;
  if (isSimpleView() && DETAILED_VIEW_KEYS.includes(key)) return null;
  const shortcuts = {
    " ": togglePlayback,
    ArrowRight: () => stepTime(step),
    ArrowLeft: () => stepTime(-step),
    Home: restartDay,
    "+": () => zoomFirstMap(MapZoomAction.In),
    "=": () => zoomFirstMap(MapZoomAction.In),
    "-": () => zoomFirstMap(MapZoomAction.Out),
    "0": () => zoomFirstMap(MapZoomAction.Fit),
    n: jumpToNextKeyMoment,
    t: () => (activeTourIndex >= 0 ? stepDemoTour(1) : startDemoTour()),
    c: () => {
      if (isChallengeActive()) exitChallenge();
      else {
        exitDemoTour();
        const started = startChallenge();
        if (started && elements.challengeLabel) elements.challengeLabel.textContent = "Stop";
      }
    },
    l: () => openLabModal("arena"),
    f: toggleFocusMode,
    h: () => {
      elements.heatmapToggle.checked = !elements.heatmapToggle.checked;
      appState.showHeatmap = elements.heatmapToggle.checked;
    },
    w: () => {
      elements.diffWinsToggle.checked = !elements.diffWinsToggle.checked;
      appState.showDiffWins = elements.diffWinsToggle.checked;
    },
    d: toggleTheme,
    v: () => changeView(isSimpleView() ? ViewMode.Detailed : ViewMode.Simple),
    "?": () => { elements.helpModal.hidden = !elements.helpModal.hidden; },
  };
  return shortcuts[key] ?? null;
}

function attachPanel(panel) {
  observeCanvasSize(panel);
  attachMapGestures(panel.canvas);
  panel.canvas.addEventListener("pointermove", (evt) => { appState.pointer = readPointer(panel, evt); });
  panel.canvas.addEventListener("pointerleave", () => {
    appState.pointer = null;
    appState.mapHoveredEntity = null;
  });
  panel.canvas.addEventListener("click", (evt) => {
    const hit = findHit(readPointer(panel, evt));
    if (!hit) {
      clearSelection();
      return;
    }
    appState.selectedEntity = { ...hit.entity, sideKey: panel.sideKey };
    appState.selectedDecisionId = null;
    if (hit.entity.kind === EntityKind.Order && !isSimpleView()) {
      ensureSidebarVisible();
      switchSidebarTab("xai");
    }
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

function selectListedDecision({ orderId, decisionId }) {
  appState.selectedEntity = { kind: EntityKind.Order, id: orderId, sideKey: MapSide.Policy };
  appState.selectedDecisionId = decisionId;
  const decision = (appState.selectedData?.decision_events ?? []).find((d) => d.id === decisionId);
  if (decision) pauseAt(decision.time);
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
  stepCameraAnimation();
  syncPlaybackControls();
  const visible = listVisiblePanels();
  const statsBySide = {};
  visible.forEach((panel) => {
    statsBySide[panel.sideKey] = renderPanel(panel);
  });
  syncLiveAdvantage(statsBySide);
  syncMdpHud(statsBySide[MapSide.Policy]);
  syncDriverHud();
  syncLiveTicker();
  syncSimpleView();
  updateDecisionFeed();
  updateDeliveryChart();
  syncZoomControls();
  updateHover();
}

function syncMdpHud(policyStats) {
  const hud = elements.mdpHud;
  if (!hud) return;
  const data = appState.selectedData;
  if (!data || !policyStats) {
    hud.hidden = true;
    return;
  }
  const minuteBucket = Math.floor(appState.simTime);
  const rush = isRushHour(appState.simTime, data.regime);
  const key = `${minuteBucket}:${policyStats.busyDrivers}:${policyStats.waiting}`;
  if (key === lastMdpHudKey) return;
  lastMdpHudKey = key;

  const pastEvents = (data.decision_events ?? []).filter((d) => d.time <= appState.simTime);
  const deferCount = pastEvents.filter((d) => d.action_type === "defer").length;
  const deferPct = pastEvents.length ? Math.round((deferCount / pastEvents.length) * 100) : 0;
  const freeDrivers = Math.max(0, policyStats.totalDrivers - policyStats.busyDrivers);

  hud.hidden = false;
  hud.innerHTML = `
    <span class="mdp-tag${rush ? " is-rush" : ""}">${rush ? "🔥 Rush" : "Off-peak"}</span>
    <span class="mdp-sep">·</span>
    ${buildConditionTags(data.conditions)}
    <span><strong>${freeDrivers}/${policyStats.totalDrivers}</strong> free</span>
    <span class="mdp-sep">·</span>
    <span><strong>${deferPct}%</strong> held</span>
  `;
}

function buildConditionTags(conditions) {
  if (!conditions) return "";
  const zoneCount = listActiveZones(conditions).length;
  const zoneTag = zoneCount > 0 ? `<span>🚧 ${zoneCount}</span><span class="mdp-sep">·</span>` : "";
  return `<span>${describeWeatherAt(conditions, appState.simTime)}</span><span class="mdp-sep">·</span>${zoneTag}`;
}

function syncLiveAdvantage(statsBySide) {
  const badge = elements.liveAdvantageBadge;
  if (!badge) return;
  const left = statsBySide[MapSide.Policy];
  const right = statsBySide[MapSide.Baseline];
  if (!left || !right || (left.freshDelivered === 0 && right.freshDelivered === 0)) {
    badge.hidden = true;
    return;
  }
  const diff = left.freshDelivered - right.freshDelivered;
  badge.hidden = false;
  if (diff > 0) {
    badge.className = "live-delta-badge is-ahead";
    setTextIfChanged(badge, `+${diff} fresh ahead`);
  } else if (diff < 0) {
    badge.className = "live-delta-badge is-behind";
    setTextIfChanged(badge, `${-diff} fresh behind`);
  } else {
    badge.className = "live-delta-badge is-tied";
    setTextIfChanged(badge, "Tied live");
  }
}

function syncDriverHud() {
  const hud = elements.driverHud;
  if (!hud) return;
  const sel = appState.selectedEntity;
  const data = appState.selectedData;
  if (!sel || sel.kind !== EntityKind.Driver || !data) {
    hud.hidden = true;
    lastDriverHudKey = null;
    return;
  }
  const driver = data.drivers.find((d) => d.id === sel.id);
  if (!driver) {
    hud.hidden = true;
    return;
  }
  const minuteBucket = Math.floor(appState.simTime);
  const hudKey = `${driver.id}:${minuteBucket}`;
  if (hudKey === lastDriverHudKey) return;
  lastDriverHudKey = hudKey;

  const shiftLen = Math.max(1, driver.avail_end - driver.avail_start);
  const shiftPct = Math.max(0, Math.min(100, Math.round(((appState.simTime - driver.avail_start) / shiftLen) * 100)));
  const allDriverTrips = data.trips.filter((t) => t.driver_id === driver.id);
  const doneTrips = allDriverTrips.filter((t) => t.end_time <= appState.simTime);
  const activeTrip = allDriverTrips.find((t) => t.start_time <= appState.simTime && t.end_time > appState.simTime);
  const wl = (data.driver_workload ?? []).find((w) => w.driver_id === driver.id);
  const statusText = doneTrips.some(isBrokenDown) ? "Broken down" : activeTrip
    ? (appState.simTime < activeTrip.pickup_time ? "To pickup" : "Delivering")
    : (appState.simTime >= driver.avail_start && appState.simTime <= driver.avail_end ? "Idle" : "Off shift");

  const tripChips = allDriverTrips.length
    ? `<div class="hud-trips">
        ${allDriverTrips
          .slice(0, 8)
          .map((t) => {
            const isActive = activeTrip?.order_id === t.order_id;
            const isPast = t.end_time <= appState.simTime;
            return `<button type="button" class="hud-trip-chip${t.fresh ? " is-fresh" : ""}${isActive ? " is-active" : ""}${isPast ? " is-done" : ""}" data-jump-order="${t.order_id}" data-jump-time="${t.start_time}" title="Jump to Order #${t.order_id} dispatched at ${formatTime(t.start_time)}">${t.fresh ? "🍃" : "📦"} #${t.order_id} · ${formatTime(t.start_time)}</button>`;
          })
          .join("")}
      </div>`
    : "";

  hud.hidden = false;
  hud.innerHTML = `
    <div class="hud-head">
      <div class="hud-title">
        <span>Driver D${driver.id}</span>
        <span class="hud-state">${statusText}</span>
      </div>
      <button type="button" class="xai-close" data-close-hud aria-label="Close driver panel">×</button>
    </div>
    <div class="hud-shift-row">
      <span>Shift ${formatTime(driver.avail_start)}–${formatTime(driver.avail_end)}</span>
      <span>${shiftPct}% elapsed</span>
    </div>
    ${driver.vehicle ? `<div class="hud-shift-row"><span>${describeDriverProfile(driver)}</span></div>` : ""}
    <div class="hud-shift-track"><span class="hud-shift-fill" style="width: ${shiftPct}%"></span></div>
    <div class="hud-stats">
      <div class="hud-stat"><strong>${doneTrips.length}/${wl?.orders ?? doneTrips.length}</strong><span>Trips done</span></div>
      <div class="hud-stat"><strong>${wl?.fresh_orders ?? 0}</strong><span>Fresh trips</span></div>
      <div class="hud-stat"><strong>${driver.cap} units</strong><span>Can carry</span></div>
      <div class="hud-stat"><strong>${wl?.km ?? 0} km</strong><span>Whole day</span></div>
    </div>
    ${tripChips}
  `;
}

function syncLiveTicker() {
  const ticker = elements.liveTicker;
  if (!ticker) return;
  if (!elements.driverHud.hidden || !appState.selectedData) {
    ticker.hidden = true;
    return;
  }
  const events = appState.selectedData.decision_events ?? [];
  // Prefer notable events (alt_driver, fresh dispatch, rejected, defer) within recent 18 minutes
  const recent = events.filter((e) => e.time <= appState.simTime && appState.simTime - e.time <= 18);
  const notable = [...recent].reverse().find((e) => e.action_type === "alt_driver" || e.fresh || e.action_type === "rejected")
    ?? recent[recent.length - 1];
  if (!notable) {
    ticker.hidden = true;
    lastTickerId = null;
    return;
  }
  ticker.hidden = false;
  if (notable.id === lastTickerId) return;
  lastTickerId = notable.id;
  ticker.dataset.decisionId = String(notable.id);
  ticker.dataset.orderId = String(notable.order_id);

  let text = "";
  if (notable.action_type === "alt_driver") {
    text = `Smart alt-slot: #${notable.order_id} → D${notable.driver_id}`;
  } else if (notable.action_type === "defer") {
    text = `Held back #${notable.order_id} (+10m) to save fleet`;
  } else if (notable.action_type === "rejected") {
    text = `D${notable.driver_id} declined #${notable.order_id} (cooldown)`;
  } else {
    text = `${notable.fresh ? "Fresh " : ""}#${notable.order_id} → D${notable.driver_id}`;
  }
  ticker.innerHTML = `
    <span class="ticker-dot ${notable.action_type}" aria-hidden="true"></span>
    <span class="ticker-time">${formatTime(notable.time)}</span>
    <span class="ticker-msg">${text}</span>
  `;
}

function syncPlaybackControls() {
  const clockText = formatTime(appState.simTime);
  setTextIfChanged(elements.clock, clockText);
  const rushActive = isRushHour(appState.simTime, appState.selectedData?.regime ?? "mixed");
  elements.rushBadge.hidden = !rushActive;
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
  const drawMap = isSimpleView() ? drawSimplePanel : drawPanel;
  const stats = drawMap(panel.canvas, { ctx: panel.ctx, data: appState[panel.dataKey], sideKey: panel.sideKey });
  if (stats) {
    renderPanelStats(panel.statsElement, stats);
    if (panel.progressBar && stats.totalFresh > 0) {
      const pct = Math.min(100, (stats.freshDelivered / stats.totalFresh) * 100);
      panel.progressBar.style.width = `${pct.toFixed(1)}%`;
    }
  }
  return stats;
}

function renderPanelStats(statsElement, stats) {
  const texts = {
    freshDelivered: String(stats.freshDelivered),
    freshSpoiled: String(stats.freshSpoiled),
    busyDrivers: `${stats.busyDrivers}/${stats.totalDrivers}`,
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
  if (hoverHit?.tooltip) {
    showTooltip(hoverHit.tooltip, { clientX: pointer.clientX, clientY: pointer.clientY });
    return;
  }
  elements.tooltip.hidden = true;
}

function showTooltip(tt, { clientX, clientY }) {
  const key = `${tt.title}|${tt.tag}|${tt.meta}`;
  if (key !== lastTooltipKey) {
    lastTooltipKey = key;
    elements.tooltip.innerHTML = `
      <div class="tt-head">
        <span class="tt-title">${tt.title}</span>
        <span class="tt-tag${tt.isFresh ? " fresh" : ""}">${tt.tag}</span>
      </div>
      <div class="tt-meta">${tt.meta}</div>
    `;
  }
  elements.tooltip.style.left = `${Math.min(window.innerWidth - 295, clientX + TOOLTIP_OFFSET_PX)}px`;
  elements.tooltip.style.top = `${Math.max(10, clientY + TOOLTIP_OFFSET_PX)}px`;
  elements.tooltip.hidden = false;
}
