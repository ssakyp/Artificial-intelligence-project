import { appState } from "./state.js";
import { buildStraightPath, buildTripPaths } from "./road-paths.js";

const ROUTES_ENDPOINT = "/api/routes";
const TRIPS_PER_BATCH = 30;
const LOADER_DELAY_MS = 250;

export const RouteLoadResult = Object.freeze({ Ready: "ready", Failed: "failed", Replaced: "replaced" });

const RouteStatus = Object.freeze({
  Loading: "Loading road routes…",
  Ready: "Routes follow real roads.",
  Failed: "Road routes are unavailable, so routes are straight lines.",
});

const routeStatusElement = document.getElementById("routeStatus");
const loaderElement = document.getElementById("routeLoader");
const loaderBarElement = document.getElementById("routeLoaderBar");
const loaderProgressElement = document.getElementById("routeLoaderProgress");

let roadPathsBySide = { left: new Map(), right: new Map() };
let routeRequestId = 0;
let loaderTimer = null;

export async function loadRoadRoutes() {
  const requestId = ++routeRequestId;
  const isCurrent = () => requestId === routeRequestId;
  roadPathsBySide = { left: new Map(), right: new Map() };
  const batches = [
    ...splitIntoBatches(appState.selectedData.trips).map((trips) => ({ side: "left", trips })),
    ...splitIntoBatches(appState.baselineData.trips).map((trips) => ({ side: "right", trips })),
  ];
  const totalTrips = batches.reduce((sum, batch) => sum + batch.trips.length, 0);
  startLoader(totalTrips);
  try {
    let loadedTrips = 0;
    for (const batch of batches) {
      const paths = await fetchRoadPaths(batch.trips);
      if (!isCurrent()) return RouteLoadResult.Replaced;
      roadPathsBySide = { ...roadPathsBySide, [batch.side]: new Map([...roadPathsBySide[batch.side], ...paths]) };
      loadedTrips += batch.trips.length;
      showLoaderProgress({ loadedTrips, totalTrips });
    }
    finishLoader(RouteStatus.Ready);
    return RouteLoadResult.Ready;
  } catch (error) {
    if (!isCurrent()) return RouteLoadResult.Replaced;
    finishLoader(RouteStatus.Failed);
    routeStatusElement.title = error instanceof Error ? error.message : String(error);
    return RouteLoadResult.Failed;
  }
}

function splitIntoBatches(trips) {
  return Array.from({ length: Math.ceil(trips.length / TRIPS_PER_BATCH) }, (_, index) =>
    trips.slice(index * TRIPS_PER_BATCH, (index + 1) * TRIPS_PER_BATCH));
}

async function fetchRoadPaths(trips) {
  const response = await fetch(ROUTES_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trips }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error ?? response.statusText);
  return trips
    .filter((trip) => body.routes[trip.order_id])
    .map((trip) => [trip.order_id, buildTripPaths(trip, body.routes[trip.order_id])]);
}

function startLoader(totalTrips) {
  routeStatusElement.textContent = RouteStatus.Loading;
  routeStatusElement.title = "";
  showLoaderProgress({ loadedTrips: 0, totalTrips });
  window.clearTimeout(loaderTimer);
  loaderTimer = window.setTimeout(() => { loaderElement.hidden = false; }, LOADER_DELAY_MS);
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
