import { DAY_END_MINUTES, DAY_START_MINUTES } from "./state.js";
import { formatTime } from "./format.js";

const MOMENT_PARAMETER = "at";
const MOMENT_PATTERN = /^(\d{1,2}):(\d{2})$/;
const MINUTES_PER_HOUR = 60;

export function applyScenarioFromUrl({ form, fieldNames }) {
  const parameters = new URLSearchParams(window.location.search);
  const appliedNames = fieldNames.filter((name) => parameters.has(name) && trySetField(form.elements[name], parameters.get(name)));
  const advancedPanel = form.querySelector(".advanced");
  const hasAdvancedSetting = appliedNames.some((name) => advancedPanel?.contains(form.elements[name]));
  if (hasAdvancedSetting) advancedPanel.open = true;
}

function trySetField(field, value) {
  if (!field) return false;
  if (field.type === "checkbox") {
    field.checked = value === "1" || value === "true" || value === "on";
    return true;
  }
  if (!isValueOfFieldType(field, value)) return false;
  const previousValue = field.value;
  field.value = value;
  const isAccepted = field.value === value && field.checkValidity();
  if (!isAccepted) field.value = previousValue;
  return isAccepted;
}

function isValueOfFieldType(field, value) {
  const isNumberField = field.type === "number";
  return !isNumberField || (value.trim() !== "" && Number.isFinite(Number(value)));
}

export function readLinkedMoment() {
  const match = MOMENT_PATTERN.exec(new URLSearchParams(window.location.search).get(MOMENT_PARAMETER) ?? "");
  if (!match) return null;
  const minute = Number(match[1]) * MINUTES_PER_HOUR + Number(match[2]);
  const isWithinDay = minute >= DAY_START_MINUTES && minute <= DAY_END_MINUTES;
  return isWithinDay ? minute : null;
}

export function showScenarioInUrl(scenario) {
  window.history.replaceState(null, "", buildScenarioUrl(scenario));
}

export function buildMomentLink({ scenario, minute }) {
  const url = buildScenarioUrl(scenario);
  url.search += `&${MOMENT_PARAMETER}=${formatTime(minute)}`;
  return url.href;
}

function buildScenarioUrl(scenario) {
  const url = new URL(window.location.href);
  url.search = new URLSearchParams(scenario).toString();
  return url;
}
