import { EntityKind, appState, getHighlightedEntity, isSameEntity } from "./state.js";
import { MAP_BACKGROUND_COLOR, drawMapBackground, projectToScreen } from "./map-view.js";
import { getMapView } from "./map-camera.js";
import { TripLeg, listRemainingPoints, locateOnPath, measureHeading } from "./road-paths.js";
import { getLegPath } from "./road-routes.js";
import { MapColor } from "./palette.js";
import { Icon, drawIcon } from "./icons.js";
import {
  drawCountdownRing, drawDriverLabel, drawHeldBadge, drawIdleDriver, drawMovingDriver, drawOffShiftDriver, snapToPixel,
} from "./markers.js";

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
const DELIVERED_MIN_OPACITY = 0.25;
const SPOILED_OTHER_OPACITY = 0.7;
const ORDER_HIT_RADIUS = 11;
const DRIVER_HIT_RADIUS = 13;
const HIGHLIGHT_RADIUS = 19;
const FULL_TURN = Math.PI * 2;

export function drawPanel(canvas, { ctx, data, sideKey }) {
  const size = { w: canvas.clientWidth, h: canvas.clientHeight };
  if (!data || !appState.sharedBounds) {
    clearPanel(ctx, size);
    return null;
  }
  const view = getMapView(size);
  const orderSnapshots = data.orders
    .filter((order) => order.arrival <= appState.simTime)
    .map((order) => snapshotOrder(data, order));
  const driverSnapshots = data.drivers.map((driver) => snapshotDriver(data, { driver, sideKey }));

  const visibleOrderSnapshots = orderSnapshots.filter(isOrderVisible);
  const movingDriverSnapshots = driverSnapshots.filter(isDriverMoving);

  drawMapBackground(ctx, view);
  visibleOrderSnapshots.filter(isOrderOpen).forEach((snapshot) => drawOrderTrail(ctx, { view, snapshot }));
  movingDriverSnapshots.forEach((snapshot) => drawDriverRoute(ctx, { view, snapshot }));
  visibleOrderSnapshots.forEach((snapshot) => drawOrder(ctx, { view, snapshot }));
  driverSnapshots.forEach((snapshot) => drawDriver(ctx, { view, snapshot }));
  drawHighlight(ctx, { view, snapshots: [...orderSnapshots, ...driverSnapshots] });

  appState.hoverHitboxes[sideKey] = buildHitboxes(view, { orderSnapshots: visibleOrderSnapshots, driverSnapshots });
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

function drawOrderTrail(ctx, { view, snapshot }) {
  const { order } = snapshot;
  const [fromX, fromY] = projectToScreen(view, snapshot.point);
  const [toX, toY] = projectToScreen(view, { lat: order.d_lat, lon: order.d_lon });
  ctx.strokeStyle = order.fresh ? MapColor.FreshTrail : MapColor.OtherTrail;
  ctx.lineWidth = 1.2;
  ctx.setLineDash([3, 3]);
  ctx.beginPath();
  ctx.moveTo(fromX, fromY);
  ctx.lineTo(toX, toY);
  ctx.stroke();
  ctx.setLineDash([]);
}

function drawOrder(ctx, { view, snapshot }) {
  const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
  if (isOrderOpen(snapshot) && snapshot.order.fresh) {
    drawCountdownRing(ctx, { center, remainingShare: measureFreshTimeLeft(snapshot) });
  }
  drawIcon(ctx, { center, ...pickOrderIcon(snapshot) });
  if (snapshot.status === OrderStatus.Held) drawHeldBadge(ctx, center);
}

function measureFreshTimeLeft(snapshot) {
  const totalMinutes = Math.max(1, snapshot.expireTime - snapshot.order.arrival);
  return Math.max(0, Math.min(1, (snapshot.expireTime - appState.simTime) / totalMinutes));
}

function pickOrderIcon(snapshot) {
  const { status, order } = snapshot;
  if (status === OrderStatus.Delivered) return { icon: Icon.OrderDelivered, opacity: measureDeliveredOpacity(snapshot) };
  if (status === OrderStatus.Spoiled && order.fresh) return { icon: Icon.OrderSpoiled };
  if (status === OrderStatus.Spoiled) return { icon: Icon.OrderSpoiledShelfStable, opacity: SPOILED_OTHER_OPACITY };
  return { icon: order.fresh ? Icon.OrderFresh : Icon.OrderShelfStable };
}

function measureDeliveredOpacity(snapshot) {
  const ageShare = (appState.simTime - snapshot.deliveryTime) / DELIVERED_VISIBLE_MINUTES;
  return Math.max(DELIVERED_MIN_OPACITY, 1 - ageShare);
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

function pickDriverColor(state) {
  if (state === DriverState.ToPickup) return MapColor.ToPickup;
  if (state === DriverState.Delivering) return MapColor.Delivering;
  return MapColor.IdleDriver;
}

function projectRemainingRoute(view, snapshot) {
  return listRemainingPoints(snapshot.path, snapshot.position).map((point) => projectToScreen(view, point));
}

function drawDriverRoute(ctx, { view, snapshot }) {
  ctx.strokeStyle = pickDriverColor(snapshot.state);
  ctx.lineWidth = 2.5;
  ctx.lineJoin = "round";
  ctx.beginPath();
  projectRemainingRoute(view, snapshot)
    .forEach(([x, y], index) => (index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
}

function drawDriver(ctx, { view, snapshot }) {
  const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
  if (snapshot.state === DriverState.OffShift) {
    drawOffShiftDriver(ctx, center);
    return;
  }
  if (isDriverMoving(snapshot)) {
    const heading = measureHeading(projectRemainingRoute(view, snapshot));
    drawMovingDriver(ctx, { center, color: pickDriverColor(snapshot.state), heading });
  } else {
    drawIdleDriver(ctx, center);
  }
  drawDriverLabel(ctx, { center, text: `D${snapshot.driver.id}` });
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
