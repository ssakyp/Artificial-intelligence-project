import { appState } from "./state.js";
import { formatTime } from "./format.js";

const BREAKDOWN_REPAIR_MINUTES = 60;
const CHANGING_WEATHER = "auto";

export const ScenarioMode = Object.freeze({ Ideal: "ideal", Realistic: "realistic" });
export const TripOutcome = Object.freeze({ Delivered: "delivered", Late: "late", Breakdown: "breakdown" });

export const CONDITION_FIELDS = Object.freeze([
  "cond_weather", "cond_heat", "cond_traffic", "cond_construction", "cond_experience", "cond_vehicle",
  "cond_breakdown", "cond_police", "cond_pickup_delay", "cond_fuel", "cond_parking",
]);

export const CONDITION_SETTING_NAMES = Object.freeze(["mode", "weather", ...CONDITION_FIELDS]);

export const DEFAULT_CONDITION_SETTINGS = Object.freeze({
  mode: ScenarioMode.Ideal,
  weather: CHANGING_WEATHER,
  ...Object.fromEntries(CONDITION_FIELDS.map((name) => [name, "1"])),
});

const WEATHER_LABELS = Object.freeze({
  clear: "☀ Clear",
  rain: "🌧 Rain",
  snow: "❄ Snow",
  hot: "🌡 Hot",
});

const INCIDENT_METRICS = Object.freeze([
  { key: "breakdowns", label: "Breakdowns" },
  { key: "late_deliveries", label: "Late deliveries" },
  { key: "police_stops", label: "Police stops" },
  { key: "pickup_delays", label: "Pickup delays" },
  { key: "refuel_stops", label: "Refuel stops" },
]);

const INCIDENT_DESCRIPTIONS = Object.freeze({
  refuel: ({ driver_id: driverId, minutes }) => `D${driverId} refuels (+${minutes}m)`,
  pickup_delay: ({ driver_id: driverId, minutes }) => `D${driverId} waits at pickup (+${minutes}m)`,
  police: ({ driver_id: driverId, minutes }) => `Police stop D${driverId} (+${minutes}m)`,
  breakdown: ({ driver_id: driverId, minutes }) => `D${driverId} breaks down (${minutes}m)`,
  late: ({ driver_id: driverId }) => `D${driverId} arrives too late`,
});

const conditionsPanelElement = document.getElementById("conditionsPanel");
const conditionOptionsElement = document.getElementById("conditionOptions");
const changingWeatherElements = conditionOptionsElement.querySelectorAll("[data-changing-weather]");

export function pickConditionSettings(scenario) {
  return Object.fromEntries(CONDITION_SETTING_NAMES.map((name) => [name, scenario[name]]));
}

export function describeIncident(incident) {
  return INCIDENT_DESCRIPTIONS[incident.kind](incident);
}

export function findWeatherBlock(conditions, minute) {
  return conditions.weather.find(({ end }) => minute < end) ?? conditions.weather.at(-1);
}

export function getWeatherLabel(kind) {
  return WEATHER_LABELS[kind];
}

export function describeWeatherAt(conditions, minute) {
  return getWeatherLabel(findWeatherBlock(conditions, minute).kind);
}

export function isTrafficActive(traffic) {
  return traffic.windows.some(({ start, end }) => appState.simTime >= start && appState.simTime <= end);
}

export function describeRepairTime(data, driverId) {
  const trip = data.trips.find((candidate) => candidate.driver_id === driverId && isBrokenDown(candidate));
  return formatTime(trip.end_time + BREAKDOWN_REPAIR_MINUTES);
}

export function listActiveZones(conditions) {
  const { simTime } = appState;
  return (conditions?.zones ?? []).filter((zone) => simTime >= zone.start && simTime < zone.end);
}

export function isBrokenDown(trip) {
  const { simTime } = appState;
  return trip.outcome === TripOutcome.Breakdown
    && simTime >= trip.end_time
    && simTime < trip.end_time + BREAKDOWN_REPAIR_MINUTES;
}

export function locateOrder(data, order) {
  const lastStop = data.trips
    .filter((trip) => trip.order_id === order.id && trip.outcome === TripOutcome.Breakdown)
    .filter((trip) => trip.has_picked_up && trip.end_time <= appState.simTime)
    .at(-1);
  return lastStop ? { lat: lastStop.d_lat, lon: lastStop.d_lon } : { lat: order.p_lat, lon: order.p_lon };
}

export function describeDriverProfile(driver) {
  if (driver.vehicle === undefined) return "";
  return `${driver.experience_years} yrs experience · ${driver.vehicle} vehicle`;
}

export function syncConditionOptions(form) {
  conditionOptionsElement.hidden = form.elements.mode.value !== ScenarioMode.Realistic;
  const isWeatherFixed = form.elements.weather.value !== CHANGING_WEATHER;
  changingWeatherElements.forEach((element) => { element.hidden = isWeatherFixed; });
  if (isWeatherFixed) allowAllWeather(form);
}

function allowAllWeather(form) {
  form.elements.cond_weather.checked = true;
  form.elements.cond_heat.checked = true;
}

export function renderConditionsPanel({ policyName, baselineName, selected, baseline }) {
  conditionsPanelElement.hidden = selected.conditions === null;
  if (selected.conditions === null) {
    conditionsPanelElement.innerHTML = "";
    return;
  }
  const { weather, zones } = selected.conditions;
  conditionsPanelElement.innerHTML = `
    <div class="card-head"><h2>Conditions</h2></div>
    <div class="weather-strip">${weather.map(buildWeatherBlock).join("")}</div>
    <p class="conditions-note">${describeZones(zones)}</p>
    <table class="incident-table">
      <thead><tr><th scope="col">Incidents</th><th scope="col">${policyName.short}</th><th scope="col">${baselineName.short}</th></tr></thead>
      <tbody>${INCIDENT_METRICS.map(({ key, label }) => `
        <tr><th scope="row">${label}</th><td>${selected.metrics[key]}</td><td>${baseline.metrics[key]}</td></tr>`).join("")}
      </tbody>
    </table>
  `;
}

function buildWeatherBlock({ start, kind }) {
  return `<span class="weather-block is-${kind}"><strong>${WEATHER_LABELS[kind]}</strong><small>from ${formatTime(start)}</small></span>`;
}

function describeZones(zones) {
  if (zones.length === 0) return "No construction today.";
  const hours = zones.map(({ start, end }) => `${formatTime(start)}–${formatTime(end)}`).join(", ");
  return `Construction zones: ${hours}`;
}
