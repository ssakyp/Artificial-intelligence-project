import { EntityKind, appState, getHighlightedEntity, isSameEntity } from "./state.js";
import { drawMapBackground, projectToScreen } from "./map-view.js";
import { getMapView } from "./map-camera.js";
import { getMapPalette } from "./palette.js";
import { Icon, drawIcon } from "./icons.js";
import { drawBreakdownBadge, drawDriverLabel, drawDropoffPin, snapToPixel } from "./markers.js";
import {
  DriverState, OrderStatus, buildHitboxes, clearPanel, countPanelStats, drawConditionAreas, drawDriverBadge,
  drawDriverRoute, drawFocusedDropoff, drawHighlight, drawOrder, drawOrderEventEffect, isDriverMoving, pickDriverColor,
  projectRemainingRoute, snapshotDriver, snapshotOrder,
} from "./render-panel.js";

const FLOW_PERIOD_MS = 1900;
const PULSE_PERIOD_MS = 1400;
const THIN_ROUTE_WIDTH = 2;
const THIN_ROUTE_OPACITY = 0.7;

export function drawSimplePanel(canvas, { ctx, data, sideKey }) {
  const size = { w: canvas.clientWidth, h: canvas.clientHeight };
  const palette = getMapPalette(appState.theme);
  if (!data || !appState.sharedBounds) {
    clearPanel(ctx, size, palette);
    return null;
  }
  const view = getMapView(size);
  const orderSnapshots = data.orders
    .filter((order) => order.arrival <= appState.simTime)
    .map((order) => snapshotOrder(data, order));
  const driverSnapshots = data.drivers.map((driver) => snapshotDriver(data, { driver, sideKey }));
  const shownOrders = orderSnapshots.filter(({ order, entity }) => order.fresh || isHighlighted(entity));
  const shownDrivers = driverSnapshots.filter(({ state, entity }) => state !== DriverState.OffShift || isHighlighted(entity));

  drawMapBackground(ctx, view);
  drawConditionAreas(ctx, { view, conditions: data.conditions });
  driverSnapshots.filter(isDriverMoving).forEach((snapshot) => drawThinRoute(ctx, { view, snapshot, palette }));
  drawFocus(ctx, { view, palette, orderSnapshots, driverSnapshots });
  shownOrders.forEach((snapshot) => drawOrderEventEffect(ctx, { view, snapshot, palette }));
  shownOrders.forEach((snapshot) => drawSimpleOrder(ctx, { view, snapshot, palette }));
  shownDrivers.forEach((snapshot) => drawSimpleDriver(ctx, { view, snapshot, palette }));
  drawHighlight(ctx, { view, snapshots: [...shownOrders, ...shownDrivers], palette });

  appState.hoverHitboxes[sideKey] = buildHitboxes(view, {
    orderSnapshots: shownOrders,
    driverSnapshots: shownDrivers,
    describeOrder: describeOrderBriefly,
    describeDriver: describeDriverBriefly,
  });
  return countPanelStats(data, orderSnapshots, driverSnapshots);
}

function isHighlighted(entity) {
  return isSameEntity(entity, getHighlightedEntity());
}

function drawThinRoute(ctx, { view, snapshot, palette }) {
  ctx.save();
  ctx.globalAlpha = THIN_ROUTE_OPACITY;
  ctx.strokeStyle = pickDriverColor(snapshot.state, palette);
  ctx.lineWidth = THIN_ROUTE_WIDTH;
  ctx.lineJoin = "round";
  ctx.beginPath();
  projectRemainingRoute(view, snapshot).forEach(([x, y]) => ctx.lineTo(x, y));
  ctx.stroke();
  ctx.restore();
}

function drawFocus(ctx, { view, palette, orderSnapshots, driverSnapshots }) {
  const highlighted = getHighlightedEntity();
  if (!highlighted) return;
  const driver = driverSnapshots.find((snapshot) => (highlighted.kind === EntityKind.Driver
    ? isHighlighted(snapshot.entity)
    : snapshot.trip?.order_id === highlighted.id));
  const orderId = highlighted.kind === EntityKind.Order ? highlighted.id : driver?.trip?.order_id;
  const order = orderSnapshots.find((snapshot) => snapshot.order.id === orderId);
  if (order && driver?.state === DriverState.Delivering) drawDestination(ctx, { view, order: order.order, palette });
  else if (order && order.status !== OrderStatus.Delivered) drawFocusedDropoff(ctx, { view, snapshot: order, palette });
  if (driver && isDriverMoving(driver)) {
    drawDriverRoute(ctx, { view, snapshot: driver, palette, flowPhase: measurePhase(FLOW_PERIOD_MS) });
  }
}

function drawDestination(ctx, { view, order, palette }) {
  const center = snapToPixel(ctx, projectToScreen(view, { lat: order.d_lat, lon: order.d_lon }));
  drawDropoffPin(ctx, { center, color: order.fresh ? palette.SelectedTrail : palette.DropoffStroke, palette });
}

function measurePhase(periodMs) {
  return (performance.now() % periodMs) / periodMs;
}

function drawSimpleOrder(ctx, { view, snapshot, palette }) {
  if (snapshot.status === OrderStatus.Delivered) {
    const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
    drawIcon(ctx, { icon: Icon.OrderDelivered, center });
    return;
  }
  const isHeld = snapshot.status === OrderStatus.Held;
  const shown = isHeld ? { ...snapshot, status: OrderStatus.Waiting } : snapshot;
  drawOrder(ctx, { view, snapshot: shown, palette, pulsePhase: measurePhase(PULSE_PERIOD_MS), dim: false });
}

function drawSimpleDriver(ctx, { view, snapshot, palette }) {
  drawDriverBadge(ctx, { view, snapshot, palette });
  const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
  if (snapshot.state === DriverState.BrokenDown) drawBreakdownBadge(ctx, { center, palette });
  if (isHighlighted(snapshot.entity)) {
    drawDriverLabel(ctx, { center, text: `D${snapshot.driver.id}`, palette, forceVisible: true });
  }
}

function describeOrderBriefly({ order, status }) {
  return {
    title: `${order.fresh ? "Fresh" : "Non-fresh"} order #${order.id}`,
    tag: status === OrderStatus.Held ? OrderStatus.Waiting : status,
    isFresh: order.fresh,
    meta: "Click for details",
  };
}

function describeDriverBriefly({ driver, state }) {
  return { title: `Driver D${driver.id}`, tag: state, isFresh: false, meta: "Click to see the trip" };
}
