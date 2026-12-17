import { ZOOM_STEP, isCameraFitted, panBy, smoothResetCamera, zoomAt } from "./map-camera.js";

const DRAG_THRESHOLD_PX = 4;
const WHEEL_ZOOM_SPEED = 0.002;
const WHEEL_LINE_PX = 16;
export const MapZoomAction = Object.freeze({ In: "in", Out: "out", Fit: "fit" });

const zoomControlGroups = [...document.querySelectorAll(".map-zoom")];
const canvases = [];

export function attachMapGestures(canvas) {
  canvases.push(canvas);
  attachWheelZoom(canvas);
  attachDragPan(canvas);
  canvas.addEventListener("dblclick", (evt) => {
    zoomAt({ size: measureCanvas(canvas), point: readCanvasPoint(canvas, evt), factor: evt.shiftKey ? 1 / ZOOM_STEP : ZOOM_STEP });
  });
}

export function attachZoomControls() {
  zoomControlGroups.forEach((group) => {
    group.addEventListener("click", (evt) => {
      const action = evt.target.closest("[data-zoom]")?.dataset.zoom;
      const canvas = group.closest(".canvas-wrap").querySelector("canvas");
      if (action) applyZoomAction({ canvas, action });
    });
  });
}

export function zoomFirstMap(action) {
  const canvas = canvases.find((candidate) => candidate.clientWidth > 0);
  if (canvas) applyZoomAction({ canvas, action });
}

export function syncZoomControls() {
  const isFitted = isCameraFitted();
  canvases.forEach((canvas) => canvas.classList.toggle("is-zoomed", !isFitted));
  zoomControlGroups.forEach((group) => {
    group.querySelector(`[data-zoom="${MapZoomAction.Out}"]`).disabled = isFitted;
    group.querySelector(`[data-zoom="${MapZoomAction.Fit}"]`).disabled = isFitted;
  });
}

function applyZoomAction({ canvas, action }) {
  if (action === MapZoomAction.Fit) {
    smoothResetCamera();
    return;
  }
  const size = measureCanvas(canvas);
  const factor = action === MapZoomAction.In ? ZOOM_STEP : 1 / ZOOM_STEP;
  zoomAt({ size, point: { x: size.w / 2, y: size.h / 2 }, factor });
}

function attachWheelZoom(canvas) {
  canvas.addEventListener("wheel", (evt) => {
    evt.preventDefault();
    const deltaPx = evt.deltaMode === WheelEvent.DOM_DELTA_LINE ? evt.deltaY * WHEEL_LINE_PX : evt.deltaY;
    zoomAt({ size: measureCanvas(canvas), point: readCanvasPoint(canvas, evt), factor: Math.exp(-deltaPx * WHEEL_ZOOM_SPEED) });
  }, { passive: false });
}

function attachDragPan(canvas) {
  let drag = null;
  let shouldSuppressClick = false;
  canvas.addEventListener("pointerdown", (evt) => {
    if (evt.button !== 0 || evt.pointerType === "touch" || isCameraFitted()) return;
    drag = { pointerId: evt.pointerId, startX: evt.clientX, startY: evt.clientY, lastX: evt.clientX, lastY: evt.clientY, hasMoved: false };
  });
  canvas.addEventListener("pointermove", (evt) => {
    if (drag?.pointerId !== evt.pointerId) return;
    if (!drag.hasMoved && Math.hypot(evt.clientX - drag.startX, evt.clientY - drag.startY) < DRAG_THRESHOLD_PX) return;
    if (!drag.hasMoved) startDragging({ canvas, drag });
    panBy({ size: measureCanvas(canvas), dx: evt.clientX - drag.lastX, dy: evt.clientY - drag.lastY });
    drag.lastX = evt.clientX;
    drag.lastY = evt.clientY;
  });
  const endDrag = (evt) => {
    if (drag?.pointerId !== evt.pointerId) return;
    shouldSuppressClick = drag.hasMoved;
    canvas.classList.remove("is-dragging");
    drag = null;
  };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);
  canvas.addEventListener("click", (evt) => {
    if (!shouldSuppressClick) return;
    shouldSuppressClick = false;
    evt.stopImmediatePropagation();
  }, { capture: true });
}

function startDragging({ canvas, drag }) {
  drag.hasMoved = true;
  canvas.setPointerCapture(drag.pointerId);
  canvas.classList.add("is-dragging");
}

function measureCanvas(canvas) {
  return { w: canvas.clientWidth, h: canvas.clientHeight };
}

function readCanvasPoint(canvas, evt) {
  const rect = canvas.getBoundingClientRect();
  return { x: evt.clientX - rect.left, y: evt.clientY - rect.top };
}
