import { EntityKind, appState, getHighlightedEntity, isSameEntity } from "./state.js";
import { MAP_BACKGROUND_COLOR, drawMapBackground, fitMapView, projectToScreen } from "./map-view.js";
import { TripLeg, listRemainingPoints, locateOnPath, measureHeading } from "./road-paths.js";
import { getLegPath } from "./road-routes.js";
import { MapColor } from "./palette.js";

export const OrderStatus = Object.freeze({
  Waiting: "waiting",
  Held: "held back",
  Delivered: "delivered",
  Spoiled: "spoiled",
});

export const DriverState = Object.freeze({
  OffShift: "off shift",
  Idle: "idle",
  ToPickup: "driving to pickup",
  Delivering: "delivering",
});

const DELIVERED_VISIBLE_MINUTES = 14;
const SPOILED_VISIBLE_MINUTES = 18;
const ORDER_HALF_SIZE = 4;
const SPOILED_CROSS_HALF_SIZE = 4.5;
const COUNTDOWN_RADIUS = 8;
const HELD_RING_RADIUS = 11;
const ORDER_HIT_RADIUS = 10;
const DRIVER_HIT_RADIUS = 11;
const IDLE_DRIVER_RADIUS = 7;
const OFF_SHIFT_DRIVER_RADIUS = 4.5;
const HIGHLIGHT_RADIUS = 15;
const FULL_TURN = Math.PI * 2;
const TWELVE_O_CLOCK = -Math.PI / 2;
const DRIVER_LABEL_FONT = "600 10px system-ui, sans-serif";

export function drawPanel(canvas, { ctx, data, sideKey }) {
  const size = { w: canvas.clientWidth, h: canvas.clientHeight };
  if (!data || !appState.sharedBounds) {
    clearPanel(ctx, size);
    return null;
  }
  const view = fitMapView(appState.sharedBounds, size);
  const orderSnapshots = data.orders
    .filter((order) => order.arrival <= appState.simTime)
    .map((order) => snapshotOrder(data, order));
  const driverSnapshots = data.drivers.map((driver) => snapshotDriver(data, { driver, sideKey }));

  drawMapBackground(ctx, view);
  orderSnapshots.filter(isOrderVisible).forEach((snapshot) => drawOrder(ctx, { view, snapshot }));
  driverSnapshots.forEach((snapshot) => drawDriver(ctx, { view, snapshot }));
  drawHighlight(ctx, { view, snapshots: [...orderSnapshots, ...driverSnapshots] });

  appState.hoverHitboxes[sideKey] = buildHitboxes(view, {
    orderSnapshots: orderSnapshots.filter(isOrderVisible),
    driverSnapshots,
  });
  return countPanelStats(orderSnapshots, driverSnapshots);
}

function clearPanel(ctx, size) {
  ctx.fillStyle = MAP_BACKGROUND_COLOR;
  ctx.fillRect(0, 0, size.w, size.h);
}

function snapshotOrder(data, order) {
  const simTime = appState.simTime;
  const outcome = data.outcomes[order.id];
  const expireTime = outcome?.expire_time ?? order.deadline;
  const isDelivered =
    outcome?.status === "delivered" && Number.isFinite(outcome.delivery_time) && simTime >= outcome.delivery_time;
  const isSpoiled = !isDelivered && simTime >= expireTime && outcome?.status !== "delivered";
  const isHeld = (data.wait_intervals ?? [])
    .some((interval) => interval.order_id === order.id && simTime >= interval.start && simTime <= interval.end);
  return {
    entity: { kind: EntityKind.Order, id: order.id },
    order,
    expireTime,
    deliveryTime: outcome?.delivery_time,
    point: { lat: order.p_lat, lon: order.p_lon },
    status: resolveOrderStatus({ isDelivered, isSpoiled, isHeld }),
  };
}

function resolveOrderStatus({ isDelivered, isSpoiled, isHeld }) {
  if (isDelivered) return OrderStatus.Delivered;
  if (isSpoiled) return OrderStatus.Spoiled;
  if (isHeld) return OrderStatus.Held;
  return OrderStatus.Waiting;
}

function isOrderOpen(snapshot) {
  return snapshot.status === OrderStatus.Waiting || snapshot.status === OrderStatus.Held;
}

function isOrderVisible(snapshot) {
  const simTime = appState.simTime;
  if (snapshot.status === OrderStatus.Delivered) return simTime - snapshot.deliveryTime <= DELIVERED_VISIBLE_MINUTES;
  if (snapshot.status === OrderStatus.Spoiled) {
    return appState.showSpoiled || simTime - snapshot.expireTime <= SPOILED_VISIBLE_MINUTES;
  }
  return true;
}

function drawOrder(ctx, { view, snapshot }) {
  const { order } = snapshot;
  const [x, y] = projectToScreen(view, snapshot.point);
  if (isOrderOpen(snapshot)) {
    drawOrderTrail(ctx, { view, order, from: [x, y] });
    if (snapshot.status === OrderStatus.Held) drawHeldRing(ctx, [x, y]);
    if (order.fresh) drawCountdownArc(ctx, { center: [x, y], snapshot });
  }
  drawOrderMarker(ctx, { center: [x, y], snapshot });
}

function drawOrderTrail(ctx, { view, order, from }) {
  const [toX, toY] = projectToScreen(view, { lat: order.d_lat, lon: order.d_lon });
  ctx.strokeStyle = order.fresh ? MapColor.FreshTrail : MapColor.OtherTrail;
  ctx.lineWidth = 1;
  ctx.setLineDash([3, 3]);
  ctx.beginPath();
  ctx.moveTo(...from);
  ctx.lineTo(toX, toY);
  ctx.stroke();
  ctx.setLineDash([]);
}

function drawHeldRing(ctx, [x, y]) {
  ctx.strokeStyle = MapColor.HeldRing;
  ctx.lineWidth = 2;
  ctx.setLineDash([3, 2]);
  ctx.beginPath();
  ctx.arc(x, y, HELD_RING_RADIUS, 0, FULL_TURN);
  ctx.stroke();
  ctx.setLineDash([]);
}

function drawCountdownArc(ctx, { center: [x, y], snapshot }) {
  const totalMinutes = Math.max(1, snapshot.expireTime - snapshot.order.arrival);
  const remainingShare = Math.max(0, Math.min(1, (snapshot.expireTime - appState.simTime) / totalMinutes));
  ctx.strokeStyle = MapColor.FreshOrder;
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  ctx.arc(x, y, COUNTDOWN_RADIUS, TWELVE_O_CLOCK, TWELVE_O_CLOCK + FULL_TURN * remainingShare);
  ctx.stroke();
}

function drawOrderMarker(ctx, { center, snapshot }) {
  const { status, order } = snapshot;
  if (status === OrderStatus.Spoiled && order.fresh) {
    drawCross(ctx, center);
    return;
  }
  if (status === OrderStatus.Spoiled) {
    drawHollowSquare(ctx, { center, color: MapColor.SpoiledOther });
    return;
  }
  drawFilledSquare(ctx, { center, color: pickOrderColor(snapshot) });
}

function pickOrderColor({ status, order }) {
  if (status === OrderStatus.Delivered) return MapColor.DeliveredOrder;
  return order.fresh ? MapColor.FreshOrder : MapColor.OtherOrder;
}

function drawCross(ctx, [x, y]) {
  const half = SPOILED_CROSS_HALF_SIZE;
  ctx.strokeStyle = MapColor.SpoiledFresh;
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.moveTo(x - half, y - half);
  ctx.lineTo(x + half, y + half);
  ctx.moveTo(x + half, y - half);
  ctx.lineTo(x - half, y + half);
  ctx.stroke();
}

function drawHollowSquare(ctx, { center: [x, y], color }) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.strokeRect(x - ORDER_HALF_SIZE, y - ORDER_HALF_SIZE, ORDER_HALF_SIZE * 2, ORDER_HALF_SIZE * 2);
}

function drawFilledSquare(ctx, { center: [x, y], color }) {
  ctx.fillStyle = color;
  ctx.fillRect(x - ORDER_HALF_SIZE, y - ORDER_HALF_SIZE, ORDER_HALF_SIZE * 2, ORDER_HALF_SIZE * 2);
}

function snapshotDriver(data, { driver, sideKey }) {
  const simTime = appState.simTime;
  const isOnShift = simTime >= driver.avail_start && simTime <= driver.avail_end;
  const restingState = isOnShift ? DriverState.Idle : DriverState.OffShift;
  const latestTrip = data.trips.filter((trip) => trip.driver_id === driver.id && trip.start_time <= simTime).at(-1);
  const base = { entity: { kind: EntityKind.Driver, id: driver.id }, driver, trip: null, path: null, position: null };

  if (!latestTrip) return { ...base, state: restingState, point: { lat: driver.s_lat, lon: driver.s_lon } };
  if (simTime < latestTrip.pickup_time) {
    return snapshotMovingDriver(base, {
      sideKey, trip: latestTrip, leg: TripLeg.ToPickup, legStart: latestTrip.start_time, legEnd: latestTrip.pickup_time,
    });
  }
  if (simTime < latestTrip.end_time) {
    return snapshotMovingDriver(base, {
      sideKey, trip: latestTrip, leg: TripLeg.ToDropoff, legStart: latestTrip.pickup_time, legEnd: latestTrip.end_time,
    });
  }
  return { ...base, state: restingState, point: { lat: latestTrip.d_lat, lon: latestTrip.d_lon } };
}

function snapshotMovingDriver(base, { sideKey, trip, leg, legStart, legEnd }) {
  const path = getLegPath(sideKey, { trip, leg });
  const progress = (appState.simTime - legStart) / Math.max(1, legEnd - legStart);
  const position = locateOnPath(path, progress);
  const state = leg === TripLeg.ToPickup ? DriverState.ToPickup : DriverState.Delivering;
  return { ...base, state, trip, path, position, point: position.point };
}

function isDriverMoving(snapshot) {
  return snapshot.state === DriverState.ToPickup || snapshot.state === DriverState.Delivering;
}

function drawDriver(ctx, { view, snapshot }) {
  const [x, y] = projectToScreen(view, snapshot.point);
  if (isDriverMoving(snapshot)) {
    const remainingScreenPoints = listRemainingPoints(snapshot.path, snapshot.position)
      .map((point) => projectToScreen(view, point));
    const color = snapshot.state === DriverState.ToPickup ? MapColor.ToPickup : MapColor.Delivering;
    strokePolyline(ctx, { screenPoints: remainingScreenPoints, color });
    drawMovingDriver(ctx, { center: [x, y], heading: measureHeading(remainingScreenPoints), color });
  } else {
    drawRestingDriver(ctx, { center: [x, y], state: snapshot.state });
  }
  if (snapshot.state !== DriverState.OffShift) drawDriverLabel(ctx, { center: [x, y], driver: snapshot.driver });
}

function strokePolyline(ctx, { screenPoints, color }) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  screenPoints.forEach(([x, y], index) => (index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
}

function drawMovingDriver(ctx, { center: [x, y], heading, color }) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(heading);
  ctx.beginPath();
  ctx.moveTo(9, 0);
  ctx.lineTo(-6, -6);
  ctx.lineTo(-3, 0);
  ctx.lineTo(-6, 6);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = MapColor.DriverOutline;
  ctx.lineWidth = 1.2;
  ctx.stroke();
  ctx.restore();
}

function drawRestingDriver(ctx, { center: [x, y], state }) {
  const isOffShift = state === DriverState.OffShift;
  ctx.beginPath();
  ctx.arc(x, y, isOffShift ? OFF_SHIFT_DRIVER_RADIUS : IDLE_DRIVER_RADIUS, 0, FULL_TURN);
  ctx.fillStyle = isOffShift ? MapColor.OffShift : MapColor.IdleDriver;
  ctx.fill();
  ctx.strokeStyle = MapColor.DriverOutline;
  ctx.lineWidth = 1.4;
  ctx.stroke();
}

function drawDriverLabel(ctx, { center: [x, y], driver }) {
  ctx.fillStyle = MapColor.DriverLabel;
  ctx.font = DRIVER_LABEL_FONT;
  ctx.fillText(`D${driver.id}`, x + 9, y + 3);
}

function drawHighlight(ctx, { view, snapshots }) {
  const highlighted = snapshots.find((snapshot) => isSameEntity(snapshot.entity, getHighlightedEntity()));
  if (!highlighted) return;
  const [x, y] = projectToScreen(view, highlighted.point);
  ctx.beginPath();
  ctx.arc(x, y, HIGHLIGHT_RADIUS, 0, FULL_TURN);
  ctx.strokeStyle = MapColor.HighlightHalo;
  ctx.lineWidth = 5;
  ctx.stroke();
  ctx.strokeStyle = MapColor.Highlight;
  ctx.lineWidth = 2;
  ctx.stroke();
}

function buildHitboxes(view, { orderSnapshots, driverSnapshots }) {
  const toHitbox = (radius, describe) => (snapshot) => {
    const [x, y] = projectToScreen(view, snapshot.point);
    return { x, y, radius, entity: snapshot.entity, description: describe(snapshot) };
  };
  return [
    ...driverSnapshots.map(toHitbox(DRIVER_HIT_RADIUS, describeDriver)),
    ...orderSnapshots.map(toHitbox(ORDER_HIT_RADIUS, describeOrder)),
  ];
}

function describeOrder({ order, status }) {
  const kind = order.fresh ? "Fresh food" : "Shelf-stable food";
  return `Order #${order.id}: ${kind}, ${order.qty} units, ${status}`;
}

function describeDriver({ driver, state, trip }) {
  const job = trip ? ` order #${trip.order_id}` : "";
  return `Driver D${driver.id}: ${state}${job}, carries up to ${driver.cap}`;
}

function countPanelStats(orderSnapshots, driverSnapshots) {
  const freshOrders = orderSnapshots.filter((snapshot) => snapshot.order.fresh);
  return {
    freshDelivered: freshOrders.filter((snapshot) => snapshot.status === OrderStatus.Delivered).length,
    freshSpoiled: freshOrders.filter((snapshot) => snapshot.status === OrderStatus.Spoiled).length,
    waiting: orderSnapshots.filter(isOrderOpen).length,
    busyDrivers: driverSnapshots.filter(isDriverMoving).length,
    totalDrivers: driverSnapshots.length,
  };
}
