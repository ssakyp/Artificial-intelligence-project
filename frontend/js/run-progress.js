const LOADER_DELAY_MS = 250;

const StepStatus = Object.freeze({ Pending: "pending", Active: "active", Done: "done" });
const LoaderState = Object.freeze({ Working: "working", Failed: "failed" });
export const FailureChoice = Object.freeze({ Retry: "retry", Straight: "straight", Replaced: "replaced" });

const loaderElement = document.getElementById("runLoader");
const simulateStepElement = document.getElementById("simulateStep");
const simulateDetailElement = document.getElementById("simulateDetail");
const routesStepElement = document.getElementById("routesStep");
const routesBarElement = document.getElementById("routesBar");
const routesDetailElement = document.getElementById("routesDetail");
const routesErrorElement = document.getElementById("routesError");
const retryButton = document.getElementById("routeRetryButton");
const straightButton = document.getElementById("routeStraightButton");

let revealTimer = null;
let resolveFailureChoice = null;

retryButton.addEventListener("click", () => answerFailure(FailureChoice.Retry));
straightButton.addEventListener("click", () => answerFailure(FailureChoice.Straight));

export function showSimulationStep(description) {
  answerFailure(FailureChoice.Replaced);
  loaderElement.dataset.state = LoaderState.Working;
  simulateStepElement.dataset.status = StepStatus.Active;
  simulateDetailElement.textContent = description;
  routesStepElement.dataset.status = StepStatus.Pending;
  routesBarElement.style.width = "0%";
  routesDetailElement.textContent = "Waiting for the simulation";
  revealAfterDelay();
}

export function showRouteStep({ loadedTrips, totalTrips }) {
  loaderElement.dataset.state = LoaderState.Working;
  simulateStepElement.dataset.status = StepStatus.Done;
  routesStepElement.dataset.status = StepStatus.Active;
  const share = totalTrips > 0 ? loadedTrips / totalTrips : 1;
  routesBarElement.style.width = `${(share * 100).toFixed(1)}%`;
  routesDetailElement.textContent = `${loadedTrips} of ${totalTrips} trips`;
  revealAfterDelay();
}

export function askAfterRouteFailure({ message, detail }) {
  routesErrorElement.textContent = message;
  routesErrorElement.title = detail;
  loaderElement.dataset.state = LoaderState.Failed;
  revealNow();
  retryButton.focus();
  answerFailure(FailureChoice.Replaced);
  return new Promise((resolve) => { resolveFailureChoice = resolve; });
}

export function hideRunProgress() {
  answerFailure(FailureChoice.Replaced);
  window.clearTimeout(revealTimer);
  revealTimer = null;
  loaderElement.hidden = true;
}

function answerFailure(choice) {
  resolveFailureChoice?.(choice);
  resolveFailureChoice = null;
}

function revealAfterDelay() {
  if (!loaderElement.hidden || revealTimer !== null) return;
  revealTimer = window.setTimeout(revealNow, LOADER_DELAY_MS);
}

function revealNow() {
  window.clearTimeout(revealTimer);
  revealTimer = null;
  loaderElement.hidden = false;
}
