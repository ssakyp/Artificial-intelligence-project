import { appState } from "./state.js";
import { buildStraightPath, buildTripPaths } from "./road-paths.js";

const ROUTES_ENDPOINT = "/api/routes";
const TRIPS_PER_BATCH = 30;
const LOADER_DELAY_MS = 250;

export const RouteLoadResult = Object.freeze({ Ready: "ready", Straight: "straight", Replaced: "replaced" });

const FailureChoice = Object.freeze({ Retry: "retry", Straight: "straight", Replaced: "replaced" });
const LoaderState = Object.freeze({ Loading: "loading", Failed: "failed" });

const RouteStatus = Object.freeze({
  Loading: "Loading road routes…",
  Failed: "Road routes didn't load.",
  Ready: "Routes follow real roads.",
  Straight: "Road routes didn't load, so routes are straight lines.",
});

const FailureMessage = Object.freeze({
  ServerUnreachable: "The page lost its connection to server.py. Check that the server is still running, then try again.",
  RoutingUnavailable: "The server couldn't reach the road routing service. Check the internet connection, then try again.",
});

class ServerUnreachableError extends Error {}

const routeStatusElement = document.getElementById("routeStatus");
const loaderElement = document.getElementById("routeLoader");
const loaderBarElement = document.getElementById("routeLoaderBar");
const loaderProgressElement = document.getElementById("routeLoaderProgress");
const loaderErrorElement = document.getElementById("routeLoaderError");
const retryButton = document.getElementById("routeRetryButton");
const straightButton = document.getElementById("routeStraightButton");

let roadPathsBySide = { left: new Map(), right: new Map() };
let routeRequestId = 0;
let loaderTimer = null;
let resolveFailureChoice = null;

retryButton.addEventListener("click", () => answerFailure(FailureChoice.Retry));
straightButton.addEventListener("click", () => answerFailure(FailureChoice.Straight));

export async function loadRoadRoutes() {
  const requestId = ++routeRequestId;
  const isCurrent = () => requestId === routeRequestId;
  answerFailure(FailureChoice.Replaced);
  roadPathsBySide = { left: new Map(), right: new Map() };
  const batches = [
    ...splitIntoBatches(appState.selectedData.trips).map((trips) => ({ side: "left", trips })),
    ...splitIntoBatches(appState.baselineData.trips).map((trips) => ({ side: "right", trips })),
  ];
  const progress = { nextBatch: 0, loadedTrips: 0, totalTrips: countTrips(batches) };
  startLoader(progress);
  for (;;) {
    try {
      await downloadRemainingBatches({ batches, progress, isCurrent });
      if (!isCurrent()) return RouteLoadResult.Replaced;
      finishLoader(RouteStatus.Ready);
      return RouteLoadResult.Ready;
    } catch (error) {
      if (!isCurrent()) return RouteLoadResult.Replaced;
      const choice = await askAfterFailure(error);
      if (choice === FailureChoice.Replaced || !isCurrent()) return RouteLoadResult.Replaced;
      if (choice === FailureChoice.Straight) {
        finishLoader(RouteStatus.Straight);
        return RouteLoadResult.Straight;
      }
      showLoaderState(LoaderState.Loading);
      routeStatusElement.textContent = RouteStatus.Loading;
    }
  }
}

function splitIntoBatches(trips) {
  return Array.from({ length: Math.ceil(trips.length / TRIPS_PER_BATCH) }, (_, index) =>
    trips.slice(index * TRIPS_PER_BATCH, (index + 1) * TRIPS_PER_BATCH));
}

function countTrips(batches) {
  return batches.reduce((sum, batch) => sum + batch.trips.length, 0);
}

async function downloadRemainingBatches({ batches, progress, isCurrent }) {
  while (progress.nextBatch < batches.length && isCurrent()) {
    const batch = batches[progress.nextBatch];
    const paths = await fetchRoadPaths(batch.trips);
    if (!isCurrent()) return;
    roadPathsBySide = { ...roadPathsBySide, [batch.side]: new Map([...roadPathsBySide[batch.side], ...paths]) };
    progress.nextBatch += 1;
    progress.loadedTrips += batch.trips.length;
    showLoaderProgress(progress);
  }
}

async function fetchRoadPaths(trips) {
  const response = await requestRoutes(trips);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error ?? response.statusText);
  return trips
    .filter((trip) => body.routes[trip.order_id])
    .map((trip) => [trip.order_id, buildTripPaths(trip, body.routes[trip.order_id])]);
}

async function requestRoutes(trips) {
  try {
    return await fetch(ROUTES_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ trips }),
    });
  } catch (error) {
    throw new ServerUnreachableError("The route request didn't reach the server.", { cause: error });
  }
}

function askAfterFailure(error) {
  const isServerGone = error instanceof ServerUnreachableError;
  loaderErrorElement.textContent = isServerGone ? FailureMessage.ServerUnreachable : FailureMessage.RoutingUnavailable;
  loaderErrorElement.title = error instanceof Error ? error.message : String(error);
  showLoaderState(LoaderState.Failed);
  routeStatusElement.textContent = RouteStatus.Failed;
  window.clearTimeout(loaderTimer);
  loaderElement.hidden = false;
  retryButton.focus();
  return new Promise((resolve) => { resolveFailureChoice = resolve; });
}

function answerFailure(choice) {
  resolveFailureChoice?.(choice);
  resolveFailureChoice = null;
}

function startLoader(progress) {
  routeStatusElement.textContent = RouteStatus.Loading;
  showLoaderState(LoaderState.Loading);
  showLoaderProgress(progress);
  window.clearTimeout(loaderTimer);
  loaderTimer = window.setTimeout(() => { loaderElement.hidden = false; }, LOADER_DELAY_MS);
}

function showLoaderState(state) {
  loaderElement.dataset.state = state;
}

function showLoaderProgress({ loadedTrips, totalTrips }) {
  const share = totalTrips > 0 ? loadedTrips / totalTrips : 1;
  loaderBarElement.style.width = `${(share * 100).toFixed(1)}%`;
  loaderProgressElement.textContent = `${loadedTrips} of ${totalTrips} trips`;
}

function finishLoader(status) {
  window.clearTimeout(loaderTimer);
  loaderElement.hidden = true;
  routeStatusElement.textContent = status;
}

export function getLegPath(sideKey, { trip, leg }) {
  return roadPathsBySide[sideKey].get(trip.order_id)?.[leg] ?? buildStraightPath(trip, leg);
}
