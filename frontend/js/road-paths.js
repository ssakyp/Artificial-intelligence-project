const DEGREES_TO_RADIANS = Math.PI / 180;
const MIN_HEADING_DISTANCE_PX = 1;

export const TripLeg = Object.freeze({ ToPickup: "to_pickup", ToDropoff: "to_dropoff" });

export function buildTripPaths(trip, roadRoute) {
  return {
    [TripLeg.ToPickup]: buildRoadPath(trip, { leg: TripLeg.ToPickup, roadPoints: roadRoute.to_pickup }),
    [TripLeg.ToDropoff]: buildRoadPath(trip, { leg: TripLeg.ToDropoff, roadPoints: roadRoute.to_dropoff }),
  };
}

export function buildStraightPath(trip, leg) {
  return buildPath(getLegEndpoints(trip, leg));
}

function getLegEndpoints(trip, leg) {
  return leg === TripLeg.ToPickup
    ? [{ lat: trip.s_lat, lon: trip.s_lon }, { lat: trip.p_lat, lon: trip.p_lon }]
    : [{ lat: trip.p_lat, lon: trip.p_lon }, { lat: trip.d_lat, lon: trip.d_lon }];
}

function buildRoadPath(trip, { leg, roadPoints }) {
  const [origin, destination] = getLegEndpoints(trip, leg);
  return buildPath([origin, ...roadPoints.map(([lat, lon]) => ({ lat, lon })), destination]);
}

function buildPath(points) {
  const segmentLengths = points.slice(1).map((point, index) => measureDistance(points[index], point));
  let runningLength = 0;
  const cumulativeLengths = [0, ...segmentLengths.map((length) => (runningLength += length))];
  return { points, cumulativeLengths, totalLength: runningLength };
}

function measureDistance(from, to) {
  const meanLatitude = (from.lat + to.lat) / 2 * DEGREES_TO_RADIANS;
  return Math.hypot((to.lon - from.lon) * Math.cos(meanLatitude), to.lat - from.lat);
}

export function locateOnPath(path, progress) {
  const targetLength = Math.min(1, Math.max(0, progress)) * path.totalLength;
  const segmentIndex = Math.max(0, path.cumulativeLengths.findIndex((length) => length >= targetLength) - 1);
  const segmentStart = path.points[segmentIndex];
  const segmentEnd = path.points[segmentIndex + 1];
  const segmentLength = path.cumulativeLengths[segmentIndex + 1] - path.cumulativeLengths[segmentIndex];
  const segmentFraction = segmentLength > 0 ? (targetLength - path.cumulativeLengths[segmentIndex]) / segmentLength : 0;
  return {
    segmentIndex,
    point: {
      lat: segmentStart.lat + segmentFraction * (segmentEnd.lat - segmentStart.lat),
      lon: segmentStart.lon + segmentFraction * (segmentEnd.lon - segmentStart.lon),
    },
  };
}

export function listRemainingPoints(path, position) {
  return [position.point, ...path.points.slice(position.segmentIndex + 1)];
}

export function listCompletedPoints(path, position) {
  return [...path.points.slice(0, position.segmentIndex + 1), position.point];
}

export function measureHeading(screenPoints) {
  const [fromX, fromY] = screenPoints[0];
  const [towardX, towardY] =
    screenPoints.find(([x, y]) => Math.hypot(x - fromX, y - fromY) > MIN_HEADING_DISTANCE_PX) ??
    screenPoints[screenPoints.length - 1];
  return Math.atan2(towardY - fromY, towardX - fromX);
}
