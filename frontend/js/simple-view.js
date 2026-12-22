import { EntityKind, MapSide, ViewMode, appState } from "./state.js";
import { formatTime } from "./format.js";
import {
  TripOutcome, describeRepairTime, findWeatherBlock, getWeatherLabel, isTrafficActive, listActiveZones,
} from "./conditions.js";
import { DriverState, OrderStatus, snapshotDriver, snapshotOrder } from "./render-panel.js";

const VIEW_STORAGE_KEY = "food-rescue-view";

const DELAY_LABELS = Object.freeze({
  traffic: "Rush traffic downtown",
  construction: "Construction",
  parking: "Parking",
  refuel: "Refuelling",
  pickup_delay: "Food not ready",
  police: "Police stop",
});
const SURPRISE_DELAYS = Object.freeze(["pickup_delay", "police"]);

const stripElement = document.getElementById("conditionStrip");
const cardElements = Object.freeze({
  [MapSide.Policy]: document.getElementById("simpleCardPolicy"),
  [MapSide.Baseline]: document.getElementById("simpleCardBaseline"),
});
const viewButtons = [...document.querySelectorAll("button[data-view-mode]")];
const shownHtml = new WeakMap();

export function isSimpleView() {
  return appState.viewMode === ViewMode.Simple;
}

export function attachSimpleView({ onViewChange, onClearSelection, onTryRealisticDay }) {
  viewButtons.forEach((button) => {
    button.addEventListener("click", () => onViewChange(button.dataset.viewMode));
  });
  stripElement.addEventListener("click", (evt) => {
    if (evt.target.closest("[data-try-realistic]")) onTryRealisticDay();
  });
  Object.values(cardElements).forEach((card) => {
    card.addEventListener("click", (evt) => {
      if (evt.target.closest("[data-close-card]")) onClearSelection();
    });
  });
}

export function readSavedView() {
  return window.localStorage.getItem(VIEW_STORAGE_KEY) === ViewMode.Detailed ? ViewMode.Detailed : ViewMode.Simple;
}

export function showView(viewMode) {
  appState.viewMode = viewMode;
  document.body.dataset.view = viewMode;
  window.localStorage.setItem(VIEW_STORAGE_KEY, viewMode);
  viewButtons.forEach((button) => {
    const isActive = button.dataset.viewMode === viewMode;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-pressed", String(isActive));
  });
}

export function syncSimpleView() {
  if (!isSimpleView() || !appState.selectedData) return;
  replaceHtmlIfChanged(stripElement, buildStrip(appState.selectedData.conditions));
  syncCard(MapSide.Policy, appState.selectedData);
  syncCard(MapSide.Baseline, appState.baselineData);
}

function replaceHtmlIfChanged(element, html) {
  if (shownHtml.get(element) === html) return;
  shownHtml.set(element, html);
  element.innerHTML = html;
}

function syncCard(sideKey, data) {
  const card = cardElements[sideKey];
  const details = describeSelection(sideKey, data);
  card.hidden = details === null;
  if (details !== null) replaceHtmlIfChanged(card, buildCard(details));
}

function describeSelection(sideKey, data) {
  const selection = appState.selectedEntity;
  if (!selection || !data) return null;
  if (selection.kind === EntityKind.Driver) {
    const driver = data.drivers.find(({ id }) => id === selection.id);
    return driver ? describeDriverCard(data, snapshotDriver(data, { driver, sideKey })) : null;
  }
  const order = data.orders.find(({ id }) => id === selection.id);
  return order ? describeOrderCard(data, snapshotOrder(data, order)) : null;
}

function buildStrip(conditions) {
  if (!conditions) {
    return `
      <span class="condition-now">✓ Ideal conditions: nothing slows the drivers down</span>
      <button type="button" class="quiet" data-try-realistic>Try a realistic day</button>
    `;
  }
  return [describeWeatherEffect(conditions), describeTraffic(conditions), describeConstruction(conditions)]
    .filter((effect) => effect !== null)
    .map(({ text, isActive }) => `<span class="condition-now${isActive ? " is-active" : ""}">${text}</span>`)
    .join("");
}

function describeWeatherEffect(conditions) {
  const { kind, slowdown_pct: slowdownPercent } = findWeatherBlock(conditions, appState.simTime);
  const label = getWeatherLabel(kind);
  if (kind === "hot") return { text: `${label}: fresh food spoils sooner`, isActive: true };
  if (slowdownPercent > 0) return { text: `${label}: driving is about ${slowdownPercent}% slower`, isActive: true };
  return { text: `${label}: no effect on driving`, isActive: false };
}

function describeTraffic({ traffic }) {
  if (!traffic) return null;
  if (!isTrafficActive(traffic)) return { text: "🚗 No rush traffic now", isActive: false };
  return { text: `🚗 Rush traffic: ${traffic.slowdown_pct}% slower inside the red circle`, isActive: true };
}

function describeConstruction(conditions) {
  if (conditions.zones.length === 0) return null;
  const count = listActiveZones(conditions).length;
  if (count === 0) return { text: "🚧 No construction now", isActive: false };
  return { text: `🚧 Construction: +${conditions.zone_delay_min} min to cross an orange circle`, isActive: true };
}

function describeDriverCard(data, { driver, state, trip }) {
  const shift = `Works ${formatTime(driver.avail_start)}–${formatTime(driver.avail_end)}`;
  const facts = [`${shift} · carries up to ${driver.cap} units`];
  if (driver.vehicle) facts.push(`${driver.experience_years} years of experience · ${driver.vehicle} vehicle`);
  return {
    title: `Driver D${driver.id}`,
    status: describeDriverStatus(data, { driver, state, trip }),
    facts,
    delays: trip && data.conditions ? listTripDelays(data, trip) : null,
  };
}

function describeDriverStatus(data, { driver, state, trip }) {
  if (state === DriverState.ToPickup) return `Driving to pick up ${describeCargo(trip)}`;
  if (state === DriverState.Delivering) return `Delivering ${describeCargo(trip)}`;
  if (state === DriverState.BrokenDown) return `Broken down until ${describeRepairTime(data, driver.id)}`;
  return state === DriverState.Idle ? "Free, waiting for an order" : "Not working right now";
}

function describeCargo(trip) {
  return `${trip.fresh ? "fresh" : "non-fresh"} order #${trip.order_id}`;
}

function listTripDelays(data, trip) {
  const planned = Object.entries(trip.delays).map(([kind, minutes]) => ({
    label: kind === "weather" ? getWeatherLabel(findWeatherBlock(data.conditions, trip.start_time).kind) : DELAY_LABELS[kind],
    minutes,
  }));
  const surprises = data.incident_events
    .filter((incident) => incident.driver_id === trip.driver_id && SURPRISE_DELAYS.includes(incident.kind))
    .filter(({ time }) => time >= trip.start_time && time <= Math.min(appState.simTime, trip.end_time))
    .map(({ kind, minutes }) => ({ label: DELAY_LABELS[kind], minutes }));
  return [...planned, ...surprises].filter(({ minutes }) => minutes > 0);
}

function describeOrderCard(data, { order, status, deliveryTime, assignedDriverId }) {
  return {
    title: `${order.fresh ? "Fresh" : "Non-fresh"} order #${order.id}`,
    status: describeOrderStatus(data, { order, status, deliveryTime, assignedDriverId }),
    facts: [`${order.qty} ${order.qty === 1 ? "unit" : "units"} of food`, `Must arrive by ${formatTime(order.deadline)}`],
    delays: null,
  };
}

function describeOrderStatus(data, { order, status, deliveryTime, assignedDriverId }) {
  if (status === OrderStatus.Delivered) return `Saved: D${assignedDriverId} delivered it at ${formatTime(deliveryTime)}`;
  const activeTrip = data.trips.find((trip) => trip.order_id === order.id
    && trip.start_time <= appState.simTime && trip.end_time > appState.simTime);
  if (activeTrip) return `D${activeTrip.driver_id} is on the way`;
  if (status === OrderStatus.Spoiled) return "Spoiled: it can't arrive in time";
  const lastTrip = data.trips.filter((trip) => trip.order_id === order.id && trip.end_time <= appState.simTime).at(-1);
  return lastTrip?.outcome === TripOutcome.Breakdown ? "Driver broke down. Waiting for another one" : "Waiting for a driver";
}

function buildCard({ title, status, facts, delays }) {
  return `
    <div class="simple-card-head">
      <strong>${title}</strong>
      <button type="button" class="xai-close" data-close-card aria-label="Close">×</button>
    </div>
    <p class="simple-card-status">${status}</p>
    <ul class="simple-card-facts">${facts.map((fact) => `<li>${fact}</li>`).join("")}</ul>
    ${delays === null ? "" : buildDelays(delays)}
  `;
}

function buildDelays(delays) {
  if (delays.length === 0) return `<p class="simple-card-delays">No delays on this trip</p>`;
  const total = delays.reduce((sum, { minutes }) => sum + minutes, 0);
  return `
    <div class="simple-card-delays">
      <p>Trip is <strong>${total} min longer</strong> because of:</p>
      <ul>${delays.map(({ label, minutes }) => `<li><span>${label}</span><strong>+${minutes} min</strong></li>`).join("")}</ul>
    </div>
  `;
}
