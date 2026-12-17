import { appState } from "./state.js";
import { fitMapView, measureWorldBounds, toWorldPixels } from "./map-view.js";

const MIN_ZOOM = 1;
const MAX_ZOOM = 16;
export const ZOOM_STEP = 1.6;
const DEFAULT_FLY_MS = 560;

let camera = { zoom: MIN_ZOOM, centerX: null, centerY: null };
let flight = null;

export function getMapView(size) {
  const fitted = fitMapView(appState.sharedBounds, size);
  return {
    ...fitted,
    scale: fitted.scale * camera.zoom,
    centerX: camera.centerX ?? fitted.centerX,
    centerY: camera.centerY ?? fitted.centerY,
  };
}

export function resetCamera() {
  flight = null;
  camera = { zoom: MIN_ZOOM, centerX: null, centerY: null };
}

export function smoothResetCamera(durationMs = DEFAULT_FLY_MS) {
  if (!hasMapData() || isCameraFitted()) {
    resetCamera();
    return;
  }
  const { westX, eastX, northY, southY } = measureWorldBounds(appState.sharedBounds);
  startFlight({
    toZoom: MIN_ZOOM,
    toCenterX: (westX + eastX) / 2,
    toCenterY: (northY + southY) / 2,
    resetAtEnd: true,
    durationMs,
  });
}

export function flyToPoint({ lat, lon, zoom = 2.5, durationMs = DEFAULT_FLY_MS }) {
  if (!hasMapData()) return;
  const [wx, wy] = toWorldPixels({ lat, lon });
  const target = keepInBounds({ zoom: clampZoom(zoom), centerX: wx, centerY: wy });
  startFlight({
    toZoom: target.zoom,
    toCenterX: target.centerX,
    toCenterY: target.centerY,
    resetAtEnd: false,
    durationMs,
  });
}

export function stepCameraAnimation(nowMs = performance.now()) {
  if (!flight) return;
  const elapsed = nowMs - flight.startMs;
  const rawT = Math.min(1, Math.max(0, elapsed / flight.durationMs));
  // Smooth cubic ease-out
  const t = 1 - (1 - rawT) ** 3;
  camera = {
    zoom: flight.fromZoom + (flight.toZoom - flight.fromZoom) * t,
    centerX: flight.fromCenterX + (flight.toCenterX - flight.fromCenterX) * t,
    centerY: flight.fromCenterY + (flight.toCenterY - flight.fromCenterY) * t,
  };
  if (rawT >= 1) {
    if (flight.resetAtEnd) camera = { zoom: MIN_ZOOM, centerX: null, centerY: null };
    flight = null;
  }
}

function startFlight({ toZoom, toCenterX, toCenterY, resetAtEnd, durationMs }) {
  const { westX, eastX, northY, southY } = measureWorldBounds(appState.sharedBounds);
  const fromCenterX = camera.centerX ?? (westX + eastX) / 2;
  const fromCenterY = camera.centerY ?? (northY + southY) / 2;
  flight = {
    startMs: performance.now(),
    durationMs,
    fromZoom: camera.zoom,
    fromCenterX,
    fromCenterY,
    toZoom,
    toCenterX,
    toCenterY,
    resetAtEnd,
  };
}

export function isCameraFitted() {
  return camera.zoom <= MIN_ZOOM + 0.001 && camera.centerX === null && flight === null;
}

export function zoomAt({ size, point, factor }) {
  if (!hasMapData()) return;
  flight = null;
  const view = getMapView(size);
  const zoom = clampZoom(camera.zoom * factor);
  if (zoom === MIN_ZOOM) {
    resetCamera();
    return;
  }
  const worldX = view.centerX + (point.x - size.w / 2) / view.scale;
  const worldY = view.centerY + (point.y - size.h / 2) / view.scale;
  const scale = view.scale / camera.zoom * zoom;
  camera = keepInBounds({
    zoom,
    centerX: worldX - (point.x - size.w / 2) / scale,
    centerY: worldY - (point.y - size.h / 2) / scale,
  });
}

export function panBy({ size, dx, dy }) {
  if (!hasMapData() || camera.zoom === MIN_ZOOM) return;
  flight = null;
  const view = getMapView(size);
  camera = keepInBounds({
    zoom: camera.zoom,
    centerX: view.centerX - dx / view.scale,
    centerY: view.centerY - dy / view.scale,
  });
}

function hasMapData() {
  return appState.sharedBounds !== null;
}

function clampZoom(zoom) {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
}

function keepInBounds(nextCamera) {
  const { westX, eastX, northY, southY } = measureWorldBounds(appState.sharedBounds);
  return {
    zoom: nextCamera.zoom,
    centerX: Math.min(eastX, Math.max(westX, nextCamera.centerX)),
    centerY: Math.min(southY, Math.max(northY, nextCamera.centerY)),
  };
}
