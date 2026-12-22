import {
  EntityKind, MapSide, ThemeMode, appState, getHighlightedEntity, getInspectedDecision, isSameEntity,
} from "./state.js";
import { drawMapBackground, projectToScreen } from "./map-view.js";
import { getMapView } from "./map-camera.js";
import { TripLeg, listCompletedPoints, listRemainingPoints, locateOnPath, measureHeading } from "./road-paths.js";
import { getLegPath } from "./road-routes.js";
import { getMapPalette } from "./palette.js";
import { Icon, drawIcon } from "./icons.js";
import {
  drawAiWinBeacon, drawCandidateRayLine, drawCandidateRayPill, drawCountdownRing,
  drawBreakdownBadge, drawConstructionZone, drawTrafficArea, drawDeclinedBadge, drawDriverLabel, drawDropoffPin, drawEventRipple, drawHeldBadge,
  drawIdleDriver, drawMovingDriver, drawOffShiftDriver, drawRouteFlowParticles,
  drawThermalHeat, drawUrgentPulse, drawWhatIfHoldRing, snapToPixel,
} from "./markers.js";
import { formatTime } from "./format.js";
import { TripOutcome, describeDriverProfile, isBrokenDown, isTrafficActive, listActiveZones, locateOrder } from "./conditions.js";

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
  BrokenDown: "broken down",
});

const DELIVERED_VISIBLE_MINUTES = 14;
const SPOILED_VISIBLE_MINUTES = 18;
const RIPPLE_MINUTES = 7;
const DELIVERED_MIN_OPACITY = 0.25;
const SPOILED_OTHER_OPACITY = 0.7;
const URGENT_SHARE_THRESHOLD = 0.30;
const PULSE_PERIOD_MS = 1400;
const FLOW_PERIOD_MS = 1900;
const BEACON_PERIOD_MS = 2200;
const ORDER_HIT_RADIUS = 12;
const DRIVER_HIT_RADIUS = 13;
const HIGHLIGHT_RADIUS = 19;
const FULL_TURN = Math.PI * 2;
const KM_PER_LATITUDE_DEGREE = 111.32;

export function drawPanel(canvas, { ctx, data, sideKey }) {
  const size = { w: canvas.clientWidth, h: canvas.clientHeight };
  const palette = getMapPalette(appState.theme);
  if (!data || !appState.sharedBounds) {
    clearPanel(ctx, size, palette);
    return null;
  }
  const view = getMapView(size);
  const nowMs = performance.now();
  const pulsePhase = (nowMs % PULSE_PERIOD_MS) / PULSE_PERIOD_MS;
  const flowPhase = (nowMs % FLOW_PERIOD_MS) / FLOW_PERIOD_MS;
  const beaconPhase = (nowMs % BEACON_PERIOD_MS) / BEACON_PERIOD_MS;
  const highlightedEntity = getHighlightedEntity();

  const orderSnapshots = data.orders
    .filter((order) => order.arrival <= appState.simTime)
    .map((order) => snapshotOrder(data, order));
  const driverSnapshots = data.drivers.map((driver) => snapshotDriver(data, { driver, sideKey }));

  const visibleOrderSnapshots = orderSnapshots.filter((s) => isOrderVisible(s, sideKey));
  const movingDriverSnapshots = driverSnapshots.filter(isDriverMoving);

  drawMapBackground(ctx, view);
  drawConditionAreas(ctx, { view, conditions: data.conditions });

  // Optional Thermal Demand Heatmap layer
  if (appState.showHeatmap) {
    const heatPoints = orderSnapshots
      .filter(isOrderOpen)
      .map((s) => {
        const [x, y] = projectToScreen(view, s.point);
        const urgent = s.order.fresh && measureFreshTimeLeft(s) < 0.45;
        return { x, y, weight: s.order.fresh ? 1.15 : 0.55, urgent };
      });
    drawThermalHeat(ctx, { points: heatPoints, isDark: appState.theme === ThemeMode.Dark });
  }

  // Selected driver's full-day ghost route trails
  if (highlightedEntity?.kind === EntityKind.Driver) {
    drawDriverHistoryTrails(ctx, { view, data, sideKey, driverId: highlightedEntity.id, palette });
  }

  // Order pickup -> dropoff subtle trails
  visibleOrderSnapshots
    .filter(isOrderOpen)
    .forEach((snapshot) => {
      const isFocused = isSameEntity(snapshot.entity, highlightedEntity);
      drawOrderTrail(ctx, { view, snapshot, palette, isFocused, hasFocus: Boolean(highlightedEntity) });
    });

  // Two-layer luminous Mapbox-style road routes + animated directional flow particles
  movingDriverSnapshots.forEach((snapshot) => drawDriverRoute(ctx, { view, snapshot, palette, flowPhase }));

  // XAI candidate ray lines under markers
  const inspected = sideKey === MapSide.Policy ? getInspectedDecision() : null;
  if (inspected?.xai?.candidates?.length) {
    drawInspectedCandidates(ctx, { view, data, decision: inspected, palette, phase: "lines" });
  }

  // Highlighted order dropoff pin & bold route
  const highlightedOrder = orderSnapshots.find((s) => isSameEntity(s.entity, highlightedEntity));
  if (highlightedOrder) {
    drawFocusedDropoff(ctx, { view, snapshot: highlightedOrder, palette });
  }

  // Delivery & spoilage ripples
  orderSnapshots.forEach((snapshot) => drawOrderEventEffect(ctx, { view, snapshot, palette }));

  // Orders (draw AI-win delivered icons last so they never hide under another order at the same store)
  const orderedToDraw = [...visibleOrderSnapshots].sort((a, b) => {
    const aWin = Number(appState.showDiffWins && sideKey === MapSide.Policy && appState.savedByPolicyIds.has(a.order.id) && a.status === OrderStatus.Delivered);
    const bWin = Number(appState.showDiffWins && sideKey === MapSide.Policy && appState.savedByPolicyIds.has(b.order.id) && b.status === OrderStatus.Delivered);
    return aWin - bWin;
  });
  orderedToDraw.forEach((snapshot) => {
    const dim = Boolean(highlightedEntity)
      && highlightedEntity.kind === EntityKind.Order
      && !isSameEntity(snapshot.entity, highlightedEntity)
      && isOrderOpen(snapshot);
    drawOrder(ctx, { view, snapshot, palette, pulsePhase, dim });
  });

  // Shared label collision grid across beacons & driver IDs (zero overlapping text)
  const placedBoxes = [];

  // AI Wins diff beacons (orders Policy delivered while Baseline spoiled)
  if (appState.showDiffWins && appState.savedByPolicyIds.size > 0) {
    drawAiWinHighlights(ctx, { view, orderSnapshots, sideKey, beaconPhase, palette, placedBoxes });
  }

  // Drivers (badges first, then collision-aware labels)
  const activeRejections = collectActiveRejections(data);
  driverSnapshots.forEach((snapshot) => drawDriverBadge(ctx, { view, snapshot, palette }));

  const labelOrder = [...driverSnapshots]
    .filter((s) => s.state !== DriverState.OffShift)
    .sort((a, b) => scoreLabelPriority(b, highlightedEntity) - scoreLabelPriority(a, highlightedEntity));

  labelOrder.forEach((snapshot) => {
    const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
    const forceVisible = isDriverMoving(snapshot) || isSameEntity(snapshot.entity, highlightedEntity);
    drawDriverLabel(ctx, {
      center,
      text: `D${snapshot.driver.id}`,
      palette,
      placedBoxes,
      forceVisible,
    });
  });

  driverSnapshots
    .filter((snapshot) => snapshot.state === DriverState.BrokenDown)
    .forEach((snapshot) => {
      drawBreakdownBadge(ctx, { center: snapToPixel(ctx, projectToScreen(view, snapshot.point)), palette });
    });

  driverSnapshots.forEach((snapshot) => {
    if (activeRejections.has(snapshot.driver.id)) {
      const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
      drawDeclinedBadge(ctx, { center, palette });
    }
  });

  drawHighlight(ctx, { view, snapshots: [...orderSnapshots, ...driverSnapshots], palette });

  // XAI candidate Q-value pills float crisply above everything
  if (inspected?.xai?.candidates?.length) {
    drawInspectedCandidates(ctx, { view, data, decision: inspected, palette, phase: "pills", beaconPhase });
  }

  appState.hoverHitboxes[sideKey] = buildHitboxes(view, {
    orderSnapshots: visibleOrderSnapshots, driverSnapshots, describeOrder, describeDriver,
  });
  return countPanelStats(data, orderSnapshots, driverSnapshots);
}

export function drawConditionAreas(ctx, { view, conditions }) {
  if (!conditions) return;
  const { traffic } = conditions;
  if (traffic && isTrafficActive(traffic)) drawTrafficArea(ctx, projectArea(view, traffic));
  listActiveZones(conditions).forEach((zone) => drawConstructionZone(ctx, projectArea(view, zone)));
}

function projectArea(view, { lat, lon, radius_km: radiusKm }) {
  const center = projectToScreen(view, { lat, lon });
  const [, edgeY] = projectToScreen(view, { lat: lat + radiusKm / KM_PER_LATITUDE_DEGREE, lon });
  return { center, radius: Math.abs(center[1] - edgeY) };
}

export function clearPanel(ctx, size, palette) {
  ctx.fillStyle = palette.MapBackground;
  ctx.fillRect(0, 0, size.w, size.h);
}

function scoreLabelPriority(snapshot, highlightedEntity) {
  let score = 0;
  if (isSameEntity(snapshot.entity, highlightedEntity)) score += 100;
  if (snapshot.state === DriverState.Delivering) score += 20;
  else if (snapshot.state === DriverState.ToPickup) score += 15;
  return score;
}

function collectActiveRejections(data) {
  const simTime = appState.simTime;
  const set = new Set();
  (data.rejection_events ?? []).forEach((ev) => {
    if (simTime >= ev.time && simTime <= ev.until) set.add(ev.driver_id);
  });
  return set;
}

function drawDriverHistoryTrails(ctx, { view, data, sideKey, driverId, palette }) {
  const trips = data.trips.filter((t) => t.driver_id === driverId && t.start_time <= appState.simTime);
  if (!trips.length) return;
  ctx.save();
  ctx.lineWidth = 2.0;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.setLineDash([4, 4]);
  trips.forEach((trip) => {
    const isPast = trip.end_time <= appState.simTime;
    ctx.globalAlpha = isPast ? 0.42 : 0.18;
    ctx.strokeStyle = trip.fresh ? palette.FreshOrder : palette.Delivering;
    [TripLeg.ToPickup, TripLeg.ToDropoff].forEach((leg) => {
      const path = getLegPath(sideKey, { trip, leg });
      const pts = path.points.map((pt) => projectToScreen(view, pt));
      if (pts.length < 2) return;
      ctx.beginPath();
      pts.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
      ctx.stroke();
    });
  });
  ctx.setLineDash([]);
  ctx.restore();
}

function drawAiWinHighlights(ctx, { view, orderSnapshots, sideKey, beaconPhase, palette, placedBoxes }) {
  const isPolicySide = sideKey === MapSide.Policy;
  orderSnapshots.forEach((snapshot) => {
    if (!appState.savedByPolicyIds.has(snapshot.order.id)) return;
    // Show beacon once the divergence is visible (delivered on policy side OR spoiled on baseline side)
    const shouldMark = isPolicySide
      ? snapshot.status === OrderStatus.Delivered
      : snapshot.status === OrderStatus.Spoiled;
    if (!shouldMark) return;
    const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
    drawAiWinBeacon(ctx, { center, isPolicySide, phase: beaconPhase, palette, placedBoxes });
  });
}

export function snapshotOrder(data, order) {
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
    assignedDriverId: outcome?.driver_id ?? null,
    point: locateOrder(data, order),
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

function isOrderVisible(snapshot, sideKey) {
  const simTime = appState.simTime;
  if (appState.showDiffWins && appState.savedByPolicyIds.has(snapshot.order.id)) {
    if (sideKey === MapSide.Policy && snapshot.status === OrderStatus.Delivered) return true;
    if (sideKey === MapSide.Baseline && snapshot.status === OrderStatus.Spoiled) return true;
  }
  if (snapshot.status === OrderStatus.Delivered) return simTime - snapshot.deliveryTime <= DELIVERED_VISIBLE_MINUTES;
  if (snapshot.status === OrderStatus.Spoiled) {
    return appState.showSpoiled || simTime - snapshot.expireTime <= SPOILED_VISIBLE_MINUTES;
  }
  return true;
}

function drawOrderTrail(ctx, { view, snapshot, palette, isFocused, hasFocus }) {
  const { order } = snapshot;
  const [fromX, fromY] = projectToScreen(view, snapshot.point);
  const [toX, toY] = projectToScreen(view, { lat: order.d_lat, lon: order.d_lon });
  ctx.save();
  if (hasFocus && !isFocused) ctx.globalAlpha = 0.22;
  ctx.strokeStyle = isFocused
    ? (order.fresh ? palette.SelectedTrail : palette.SelectedOtherTrail)
    : (order.fresh ? palette.FreshTrail : palette.OtherTrail);
  ctx.lineWidth = isFocused ? 2.4 : 1.15;
  ctx.setLineDash(isFocused ? [5, 3] : [3, 3]);
  ctx.beginPath();
  ctx.moveTo(fromX, fromY);
  ctx.lineTo(toX, toY);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.restore();
}

export function drawFocusedDropoff(ctx, { view, snapshot, palette }) {
  const { order } = snapshot;
  const from = projectToScreen(view, snapshot.point);
  const to = projectToScreen(view, { lat: order.d_lat, lon: order.d_lon });
  const color = order.fresh ? palette.SelectedTrail : palette.DropoffStroke;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.2;
  ctx.setLineDash([5, 4]);
  ctx.beginPath();
  ctx.moveTo(from[0], from[1]);
  ctx.lineTo(to[0], to[1]);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.restore();
  drawDropoffPin(ctx, { center: snapToPixel(ctx, to), color, palette });
}

function drawInspectedCandidates(ctx, { view, data, decision, palette, phase, beaconPhase = 0 }) {
  const order = data.orders.find((o) => o.id === decision.order_id);
  if (!order) return;
  const from = projectToScreen(view, { lat: order.p_lat, lon: order.p_lon });
  const { candidates } = decision.xai;

  const isQuizMasked = Boolean(
    appState.challengeState?.active
    && !appState.challengeState.revealed
    && appState.challengeState.decisionId === decision.id,
  );
  const whatIf = !isQuizMasked && appState.whatIfPreview?.decisionId === decision.id
    ? appState.whatIfPreview
    : null;
  const chosenSlot = isQuizMasked ? -1 : (whatIf ? whatIf.chosenSlot : decision.xai.chosen_slot);

  const sorted = [...candidates].sort((a, b) => Number(a.slot === chosenSlot) - Number(b.slot === chosenSlot));
  sorted.forEach((cand) => {
    const to = projectToScreen(view, { lat: cand.lat, lon: cand.lon });
    const isChosen = chosenSlot === cand.slot;
    if (phase === "lines") {
      drawCandidateRayLine(ctx, { from, to, isChosen, palette });
      return;
    }
    let qText = `D${cand.driver_id} · ${cand.pickup_km}km`;
    if (isQuizMasked) {
      qText = `S${cand.slot} · D${cand.driver_id} (${cand.pickup_km}km)`;
    } else {
      const qVal = whatIf ? whatIf.qValues?.[cand.slot] : cand.q_value;
      if (qVal !== null && qVal !== undefined) {
        const sign = qVal >= 0 ? "+" : "";
        const prefix = whatIf && isChosen ? "⚡ " : (isChosen ? "★ " : "");
        qText = `${prefix}D${cand.driver_id} Q=${sign}${qVal.toFixed(1)}`;
      }
    }
    drawCandidateRayPill(ctx, { from, to, qText, isChosen, palette });
  });

  if (phase === "pills" && whatIf && whatIf.chosenSlot >= candidates.length) {
    drawWhatIfHoldRing(ctx, { center: snapToPixel(ctx, from), phase: beaconPhase, palette });
  }
}

export function drawOrderEventEffect(ctx, { view, snapshot, palette }) {
  const simTime = appState.simTime;
  if (snapshot.status === OrderStatus.Delivered && snapshot.order.fresh) {
    const age = simTime - snapshot.deliveryTime;
    if (age >= 0 && age <= RIPPLE_MINUTES) {
      const dropCenter = snapToPixel(ctx, projectToScreen(view, { lat: snapshot.order.d_lat, lon: snapshot.order.d_lon }));
      drawEventRipple(ctx, {
        center: dropCenter,
        progress: age / RIPPLE_MINUTES,
        color: palette.DeliveredRipple,
        label: `+${snapshot.order.qty} fresh`,
      });
    }
  } else if (snapshot.status === OrderStatus.Spoiled && snapshot.order.fresh) {
    const age = simTime - snapshot.expireTime;
    if (age >= 0 && age <= RIPPLE_MINUTES) {
      const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
      drawEventRipple(ctx, {
        center,
        progress: age / RIPPLE_MINUTES,
        color: palette.SpoiledRipple,
        label: "spoiled",
      });
    }
  }
}

export function drawOrder(ctx, { view, snapshot, palette, pulsePhase, dim }) {
  const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
  ctx.save();
  if (dim) ctx.globalAlpha = 0.42;
  if (isOrderOpen(snapshot) && snapshot.order.fresh) {
    const remainingShare = measureFreshTimeLeft(snapshot);
    if (remainingShare < URGENT_SHARE_THRESHOLD) {
      drawUrgentPulse(ctx, { center, phase: pulsePhase, color: palette.UrgentPulse });
    }
    drawCountdownRing(ctx, { center, remainingShare, palette });
  }
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 5;
  ctx.shadowOffsetY = 1.5;
  drawIcon(ctx, { center, ...pickOrderIcon(snapshot) });
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
  const hideHeldSpoiler = Boolean(
    appState.challengeState?.active
    && !appState.challengeState.revealed
    && appState.challengeState.orderId === snapshot.order.id,
  );
  if (snapshot.status === OrderStatus.Held && !hideHeldSpoiler) drawHeldBadge(ctx, center);
  ctx.restore();
}

function measureFreshTimeLeft(snapshot) {
  const totalMinutes = Math.max(1, snapshot.expireTime - snapshot.order.arrival);
  return Math.max(0, Math.min(1, (snapshot.expireTime - appState.simTime) / totalMinutes));
}

function pickOrderIcon(snapshot) {
  const { status, order } = snapshot;
  if (status === OrderStatus.Delivered) {
    const isAiWin = appState.showDiffWins && appState.savedByPolicyIds.has(order.id);
    return { icon: Icon.OrderDelivered, opacity: isAiWin ? 1.0 : measureDeliveredOpacity(snapshot) };
  }
  if (status === OrderStatus.Spoiled && order.fresh) return { icon: Icon.OrderSpoiled };
  if (status === OrderStatus.Spoiled) return { icon: Icon.OrderSpoiledShelfStable, opacity: SPOILED_OTHER_OPACITY };
  return { icon: order.fresh ? Icon.OrderFresh : Icon.OrderShelfStable };
}

function measureDeliveredOpacity(snapshot) {
  const ageShare = (appState.simTime - snapshot.deliveryTime) / DELIVERED_VISIBLE_MINUTES;
  return Math.max(DELIVERED_MIN_OPACITY, 1 - ageShare);
}

export function snapshotDriver(data, { driver, sideKey }) {
  const simTime = appState.simTime;
  const isOnShift = simTime >= driver.avail_start && simTime <= driver.avail_end;
  const restingState = isOnShift ? DriverState.Idle : DriverState.OffShift;
  const completedCount = data.trips.filter((t) => t.driver_id === driver.id && t.end_time <= simTime && !isFailedTrip(t)).length;
  const latestTrip = data.trips.filter((trip) => trip.driver_id === driver.id && trip.start_time <= simTime).at(-1);
  const base = {
    entity: { kind: EntityKind.Driver, id: driver.id },
    driver,
    trip: null,
    path: null,
    position: null,
    completedCount,
  };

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
  const stoppedState = isBrokenDown(latestTrip) ? DriverState.BrokenDown : restingState;
  return { ...base, state: stoppedState, point: { lat: latestTrip.d_lat, lon: latestTrip.d_lon } };
}

function isFailedTrip(trip) {
  return trip.outcome === TripOutcome.Breakdown;
}

function snapshotMovingDriver(base, { sideKey, trip, leg, legStart, legEnd }) {
  const path = getLegPath(sideKey, { trip, leg });
  const progress = (appState.simTime - legStart) / Math.max(1, legEnd - legStart);
  const position = locateOnPath(path, progress);
  const state = leg === TripLeg.ToPickup ? DriverState.ToPickup : DriverState.Delivering;
  return { ...base, state, trip, path, position, point: position.point };
}

export function isDriverMoving(snapshot) {
  return snapshot.state === DriverState.ToPickup || snapshot.state === DriverState.Delivering;
}

function isDriverUnavailable(snapshot) {
  return isDriverMoving(snapshot) || snapshot.state === DriverState.BrokenDown;
}

export function pickDriverColor(state, palette) {
  if (state === DriverState.ToPickup) return palette.ToPickup;
  if (state === DriverState.Delivering) return palette.Delivering;
  return palette.IdleDriver;
}

function pickDriverGlow(state, palette) {
  if (state === DriverState.ToPickup) return palette.ToPickupGlow;
  return palette.DeliveringGlow;
}

export function projectRemainingRoute(view, snapshot) {
  return listRemainingPoints(snapshot.path, snapshot.position).map((point) => projectToScreen(view, point));
}

export function drawDriverRoute(ctx, { view, snapshot, palette, flowPhase }) {
  const color = pickDriverColor(snapshot.state, palette);

  // Subtle completed "wake trail" behind driver
  const donePts = listCompletedPoints(snapshot.path, snapshot.position).map((p) => projectToScreen(view, p));
  if (donePts.length >= 2) {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.globalAlpha = 0.22;
    ctx.lineWidth = 2.0;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    donePts.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();
  }

  const pts = projectRemainingRoute(view, snapshot);
  if (pts.length < 2) return;
  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";

  ctx.strokeStyle = pickDriverGlow(snapshot.state, palette);
  ctx.lineWidth = 7.5;
  ctx.beginPath();
  pts.forEach(([x, y], index) => (index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();

  ctx.strokeStyle = color;
  ctx.lineWidth = 2.6;
  ctx.beginPath();
  pts.forEach(([x, y], index) => (index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
  ctx.restore();

  drawRouteFlowParticles(ctx, { pts, color, phase: flowPhase });
}

export function drawDriverBadge(ctx, { view, snapshot, palette }) {
  const center = snapToPixel(ctx, projectToScreen(view, snapshot.point));
  if (snapshot.state === DriverState.OffShift) {
    drawOffShiftDriver(ctx, center, palette);
    return;
  }
  if (isDriverMoving(snapshot)) {
    const heading = measureHeading(projectRemainingRoute(view, snapshot));
    drawMovingDriver(ctx, { center, color: pickDriverColor(snapshot.state, palette), heading, palette });
  } else {
    drawIdleDriver(ctx, center, palette);
  }
}

export function drawHighlight(ctx, { view, snapshots, palette }) {
  const highlighted = snapshots.find((snapshot) => isSameEntity(snapshot.entity, getHighlightedEntity()));
  if (!highlighted) return;
  const [x, y] = projectToScreen(view, highlighted.point);
  ctx.beginPath();
  ctx.arc(x, y, HIGHLIGHT_RADIUS, 0, FULL_TURN);
  ctx.strokeStyle = palette.HighlightHalo;
  ctx.lineWidth = 5;
  ctx.stroke();
  ctx.strokeStyle = palette.Highlight;
  ctx.lineWidth = 2;
  ctx.stroke();
}

export function buildHitboxes(view, { orderSnapshots, driverSnapshots, describeOrder, describeDriver }) {
  const toHitbox = (radius, describe) => (snapshot) => {
    const [x, y] = projectToScreen(view, snapshot.point);
    return { x, y, radius, entity: snapshot.entity, tooltip: describe(snapshot) };
  };
  return [
    ...driverSnapshots.map(toHitbox(DRIVER_HIT_RADIUS, describeDriver)),
    ...orderSnapshots.map(toHitbox(ORDER_HIT_RADIUS, describeOrder)),
  ];
}

function describeOrder({ order, status, expireTime }) {
  const minsLeft = Math.max(0, Math.round(expireTime - appState.simTime));
  const detail = isOrderOpen({ status })
    ? `${order.qty} units · ${status} · ${minsLeft}m left · click for Q-values`
    : `${order.qty} units · ${status}`;
  return {
    title: `Order #${order.id}`,
    tag: order.fresh ? "Fresh" : "Shelf-stable",
    isFresh: order.fresh,
    meta: detail,
  };
}

function describeDriver({ driver, state, trip, completedCount }) {
  const job = trip ? `order #${trip.order_id} · ` : "";
  const profile = driver.vehicle ? ` · ${describeDriverProfile(driver)}` : "";
  const shift = `${formatTime(driver.avail_start)}–${formatTime(driver.avail_end)}`;
  return {
    title: `Driver D${driver.id}`,
    tag: state,
    isFresh: false,
    meta: `${job}carries ${driver.cap} units · ${completedCount} done · click for history · ${shift}${profile}`,
  };
}

export function countPanelStats(data, orderSnapshots, driverSnapshots) {
  const totalFresh = data.orders.filter((o) => o.fresh).length;
  const freshOrders = orderSnapshots.filter((snapshot) => snapshot.order.fresh);
  return {
    totalFresh,
    freshDelivered: freshOrders.filter((snapshot) => snapshot.status === OrderStatus.Delivered).length,
    freshSpoiled: freshOrders.filter((snapshot) => snapshot.status === OrderStatus.Spoiled).length,
    waiting: orderSnapshots.filter(isOrderOpen).length,
    busyDrivers: driverSnapshots.filter(isDriverUnavailable).length,
    totalDrivers: driverSnapshots.length,
  };
}
