import { appState } from "./state.js";
import { buildStraightPath, buildTripPaths } from "./road-paths.js";

const ROUTES_ENDPOINT = "/api/routes";
const RouteStatus = Object.freeze({
  Loading: "Loading road routes…",
  Ready: "Routes follow real roads.",
  Failed: "Road routes are unavailable, so routes are straight lines.",
});

const routeStatusElement = document.getElementById("routeStatus");
let roadPathsBySide = { left: new Map(), right: new Map() };
let routeRequestId = 0;

export async function loadRoadRoutes() {
  const requestId = ++routeRequestId;
  roadPathsBySide = { left: new Map(), right: new Map() };
  showRouteStatus(RouteStatus.Loading);
  try {
    const [selectedPaths, baselinePaths] = await Promise.all([
      fetchRoadPaths(appState.selectedData.trips),
      fetchRoadPaths(appState.baselineData.trips),
    ]);
    if (requestId !== routeRequestId) return;
    roadPathsBySide = { left: selectedPaths, right: baselinePaths };
    showRouteStatus(RouteStatus.Ready);
  } catch (error) {
    if (requestId === routeRequestId) showRouteFailure(error);
  }
}

async function fetchRoadPaths(trips) {
  const response = await fetch(ROUTES_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trips }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error ?? response.statusText);
  return new Map(
    trips
      .filter((trip) => body.routes[trip.order_id])
      .map((trip) => [trip.order_id, buildTripPaths(trip, body.routes[trip.order_id])]),
  );
}

function showRouteStatus(status) {
  routeStatusElement.textContent = status;
  routeStatusElement.title = "";
}

function showRouteFailure(error) {
  routeStatusElement.textContent = RouteStatus.Failed;
  routeStatusElement.title = error instanceof Error ? error.message : String(error);
}

export function getLegPath(sideKey, { trip, leg }) {
  return roadPathsBySide[sideKey].get(trip.order_id)?.[leg] ?? buildStraightPath(trip, leg);
}
