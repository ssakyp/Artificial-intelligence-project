import { appState } from "./state.js";
import { fitMapView, measureWorldBounds } from "./map-view.js";

const MIN_ZOOM = 1;
const MAX_ZOOM = 16;
export const ZOOM_STEP = 1.6;

let camera = { zoom: MIN_ZOOM, centerX: null, centerY: null };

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
  camera = { zoom: MIN_ZOOM, centerX: null, centerY: null };
}

export function isCameraFitted() {
  return camera.zoom === MIN_ZOOM && camera.centerX === null;
}

export function zoomAt({ size, point, factor }) {
  if (!hasMapData()) return;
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
