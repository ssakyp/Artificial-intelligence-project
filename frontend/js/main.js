import { DAY_END_MINUTES, DAY_START_MINUTES, appState } from "./state.js";
import { formatTime } from "./format.js";
import { TILE_ATTRIBUTION } from "./map-view.js";
import { loadRoadRoutes } from "./road-routes.js";
import { drawPanel } from "./render-panel.js";
import { renderMetrics, updateDecisionFeed } from "./sidebar.js";

const MILLISECONDS_PER_SECOND = 1000;
const MAX_FRAME_SECONDS = 0.25;

const canvasL = document.getElementById("canvasLeft");
const canvasR = document.getElementById("canvasRight");
const ctxL = canvasL.getContext("2d");
const ctxR = canvasR.getContext("2d");
const scrubber = document.getElementById("scrubber");
const clockEl = document.getElementById("clock");
const playBtn = document.getElementById("playBtn");
const tooltip = document.getElementById("tooltip");

let previousFrameTimestamp = null;

document.querySelectorAll(".map-attrib").forEach((element) => { element.innerHTML = TILE_ATTRIBUTION; });

function resizeOne(cv, ctx) {
  const rect = cv.parentElement.getBoundingClientRect();
  cv.width = Math.max(10, rect.width * devicePixelRatio);
  cv.height = Math.max(10, rect.height * devicePixelRatio);
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
}
function resizeAll() {
  resizeOne(canvasL, ctxL);
  resizeOne(canvasR, ctxR);
}
window.addEventListener("resize", resizeAll);

async function loadSimulation() {
  const params = new URLSearchParams({
    policy: document.getElementById("policy").value,
    orders: document.getElementById("orders").value,
    drivers: document.getElementById("drivers").value,
    k: document.getElementById("k").value,
    seed: document.getElementById("seed").value,
    fresh_penalty: document.getElementById("fresh_penalty").value,
    reject_prob: document.getElementById("reject_prob").value,
    regime: document.getElementById("regime").value,
  });
  const res = await fetch(`/api/simulate?${params.toString()}`);
  const json = await res.json();
  appState.selectedData = json.selected;
  appState.baselineData = json.baseline;
  const { selectedData, baselineData } = appState;

  const lats = selectedData.orders.flatMap(o => [o.p_lat, o.d_lat]).concat(selectedData.drivers.map(d => d.s_lat));
  const lons = selectedData.orders.flatMap(o => [o.p_lon, o.d_lon]).concat(selectedData.drivers.map(d => d.s_lon));
  appState.sharedBounds = {
    minLat: Math.min(...lats), maxLat: Math.max(...lats),
    minLon: Math.min(...lons), maxLon: Math.max(...lons),
  };

  const labelMap = { dqn: "Pair-Scoring DQN", q_learning: "Tabular Q-Learning", fcfs: "FCFS", random: "Random" };
  const title = labelMap[selectedData.policy] || selectedData.policy.toUpperCase();
  document.getElementById("leftTitle").textContent = title;
  renderMetrics("selectedMetrics", title, "#e76f51", selectedData.metrics);
  renderMetrics("baselineMetrics", "Nearest Driver", "#1b365d", baselineData.metrics);

  appState.simTime = DAY_START_MINUTES;
  appState.playing = true;
  playBtn.textContent = "Pause";
  resizeAll();
  void loadRoadRoutes();
}

function tick(frameTimestamp) {
  const elapsedSeconds = measureFrameSeconds(frameTimestamp);
  if (appState.playing && appState.selectedData) {
    appState.simTime += parseFloat(document.getElementById("speed").value) * elapsedSeconds;
    if (appState.simTime > DAY_END_MINUTES) appState.simTime = DAY_START_MINUTES;
    scrubber.value = appState.simTime;
  }
  clockEl.textContent = formatTime(appState.simTime);
  drawPanel(canvasL, ctxL, appState.selectedData, "leftPills", "left");
  if (document.getElementById("viewMode").value === "split") {
    drawPanel(canvasR, ctxR, appState.baselineData, "rightPills", "right");
  }
  updateDecisionFeed();
  requestAnimationFrame(tick);
}

function measureFrameSeconds(frameTimestamp) {
  const elapsedSeconds = previousFrameTimestamp === null
    ? 0
    : (frameTimestamp - previousFrameTimestamp) / MILLISECONDS_PER_SECOND;
  previousFrameTimestamp = frameTimestamp;
  return Math.min(elapsedSeconds, MAX_FRAME_SECONDS);
}

function attachHover(cv, sideKey) {
  cv.addEventListener("mousemove", (ev) => {
    const rect = cv.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    const hit = (appState.hoverHitboxes[sideKey] || []).find(h => Math.hypot(h.x - mx, h.y - my) <= h.r);
    if (hit) {
      tooltip.style.display = "block";
      tooltip.style.left = `${ev.clientX + 12}px`;
      tooltip.style.top = `${ev.clientY + 12}px`;
      tooltip.textContent = hit.label;
    } else {
      tooltip.style.display = "none";
    }
  });
  cv.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
}
attachHover(canvasL, "left");
attachHover(canvasR, "right");

playBtn.addEventListener("click", () => {
  appState.playing = !appState.playing;
  playBtn.textContent = appState.playing ? "Pause" : "Play";
});
document.getElementById("resetBtn").addEventListener("click", () => { appState.simTime = DAY_START_MINUTES; });
scrubber.addEventListener("input", () => { appState.simTime = parseFloat(scrubber.value); });
document.getElementById("viewMode").addEventListener("change", (e) => {
  const split = e.target.value === "split";
  document.getElementById("arena").classList.toggle("single", !split);
  document.getElementById("rightCard").style.display = split ? "flex" : "none";
  setTimeout(resizeAll, 20);
});
document.getElementById("runBtn").addEventListener("click", loadSimulation);

loadSimulation();
requestAnimationFrame(tick);
