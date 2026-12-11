import { appState } from "./state.js";
import { MAP_BACKGROUND_COLOR, drawMapBackground, fitMapView, projectToScreen } from "./map-view.js";
import { TripLeg, listRemainingPoints, locateOnPath, measureHeading } from "./road-paths.js";
import { getLegPath } from "./road-routes.js";

export function drawPanel(cv, ctx, data, pillsId, sideKey) {
  const simTime = appState.simTime;
  const w = cv.clientWidth;
  const h = cv.clientHeight;
  if (!data || !appState.sharedBounds) {
    ctx.fillStyle = MAP_BACKGROUND_COLOR;
    ctx.fillRect(0, 0, w, h);
    return;
  }

  const view = fitMapView(appState.sharedBounds, { w, h });
  drawMapBackground(ctx, view);

  const keepSpoiled = document.getElementById("showSpoiled").checked;
  const hits = [];
  let freshRescued = 0, freshSpoiled = 0, waitingCount = 0, activeRobots = 0;

  for (const o of data.orders) {
    if (o.arrival > simTime) continue;
    const out = data.outcomes[o.id];
    const delivered = out && out.status === "delivered" && out.delivery_time && simTime >= out.delivery_time;
    const expTime = out ? out.expire_time : o.deadline;
    const spoiled = !delivered && simTime >= expTime && (out ? out.status !== "delivered" : true);

    if (delivered && o.fresh) freshRescued++;
    if (spoiled && o.fresh) freshSpoiled++;
    if (!delivered && !spoiled) waitingCount++;

    if (delivered && simTime - out.delivery_time > 14) continue;
    if (spoiled && !keepSpoiled && simTime - expTime > 18) continue;

    const [px, py] = projectToScreen(view, { lat: o.p_lat, lon: o.p_lon });
    const [dx, dy] = projectToScreen(view, { lat: o.d_lat, lon: o.d_lon });

    if (!delivered && !spoiled) {
      ctx.strokeStyle = o.fresh ? "rgba(231,111,81,0.22)" : "rgba(100,116,139,0.14)";
      ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(dx, dy); ctx.stroke();
      ctx.setLineDash([]);

      const deferred = (data.wait_intervals || []).some(wi => wi.order_id === o.id && simTime >= wi.start && simTime <= wi.end);
      if (deferred) {
        ctx.beginPath();
        ctx.arc(px, py, 9, 0, Math.PI * 2);
        ctx.strokeStyle = "#d97706";
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      if (o.fresh) {
        const frac = Math.max(0, Math.min(1, (expTime - simTime) / Math.max(1, expTime - o.arrival)));
        ctx.beginPath();
        ctx.arc(px, py, 8, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac);
        ctx.strokeStyle = "#e76f51";
        ctx.lineWidth = 1.8;
        ctx.stroke();
      }
    }

    if (spoiled && o.fresh) {
      ctx.strokeStyle = "#dc2626";
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(px - 4.5, py - 4.5); ctx.lineTo(px + 4.5, py + 4.5);
      ctx.moveTo(px + 4.5, py - 4.5); ctx.lineTo(px - 4.5, py + 4.5);
      ctx.stroke();
    } else {
      ctx.fillStyle = delivered ? "#2a9d8f" : (spoiled ? "#94a3b8" : (o.fresh ? "#e76f51" : "#64748b"));
      ctx.fillRect(px - 4, py - 4, 8, 8);
    }

    hits.push({
      x: px, y: py, r: 9,
      label: `Order #${o.id} (${o.fresh ? "FRESH" : "Non-fresh"}, Qty ${o.qty}) · ${delivered ? "Delivered" : (spoiled ? "Spoiled/Expired" : "Pending")}`
    });
  }

  for (const d of data.drivers) {
    const onShift = simTime >= d.avail_start && simTime <= d.avail_end;
    let lat = d.s_lat, lon = d.s_lon, state = onShift ? "idle" : "off", angle = 0;

    const dTrips = data.trips.filter(t => t.driver_id === d.id && t.start_time <= simTime);
    let activeTrip = null;
    let activePath = null;
    let legProgress = 0;
    if (dTrips.length > 0) {
      const last = dTrips[dTrips.length - 1];
      if (simTime < last.pickup_time) {
        state = "pickup";
        activeTrip = last;
        activePath = getLegPath(sideKey, { trip: last, leg: TripLeg.ToPickup });
        legProgress = (simTime - last.start_time) / Math.max(1, last.pickup_time - last.start_time);
      } else if (simTime < last.end_time) {
        state = "delivering";
        activeTrip = last;
        activePath = getLegPath(sideKey, { trip: last, leg: TripLeg.ToDropoff });
        legProgress = (simTime - last.pickup_time) / Math.max(1, last.end_time - last.pickup_time);
      } else {
        lat = last.d_lat;
        lon = last.d_lon;
      }
    }
    if (state === "pickup" || state === "delivering") activeRobots++;

    const pathPosition = activePath ? locateOnPath(activePath, legProgress) : null;
    if (pathPosition) ({ lat, lon } = pathPosition.point);

    const [x, y] = projectToScreen(view, { lat, lon });
    if (pathPosition) {
      const remainingScreenPoints = listRemainingPoints(activePath, pathPosition)
        .map((point) => projectToScreen(view, point));
      angle = measureHeading(remainingScreenPoints);
      ctx.strokeStyle = state === "pickup" ? "#d97706" : "#14281d";
      ctx.lineWidth = 2;
      strokePolyline(ctx, remainingScreenPoints);
    }

    ctx.save();
    ctx.translate(x, y);
    if (state === "pickup" || state === "delivering") {
      ctx.rotate(angle);
      ctx.beginPath();
      ctx.moveTo(9, 0);
      ctx.lineTo(-6, -6);
      ctx.lineTo(-3, 0);
      ctx.lineTo(-6, 6);
      ctx.closePath();
      ctx.fillStyle = state === "pickup" ? "#d97706" : "#14281d";
      ctx.fill();
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 1.2;
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.arc(0, 0, state === "off" ? 4.5 : 7, 0, Math.PI * 2);
      ctx.fillStyle = state === "idle" ? "#2a9d8f" : "#cbd5e1";
      ctx.fill();
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 1.4;
      ctx.stroke();
    }
    ctx.restore();

    if (state !== "off") {
      ctx.fillStyle = "#1e293b";
      ctx.font = "bold 9.5px sans-serif";
      ctx.fillText(`D${d.id}`, x + 9, y + 3);
    }

    hits.push({
      x, y, r: 10,
      label: `Driver D${d.id} (Cap ${d.cap}) · ${state.toUpperCase()}${activeTrip ? ` (Order #${activeTrip.order_id})` : ""}`
    });
  }

  appState.hoverHitboxes[sideKey] = hits;
  document.getElementById(pillsId).innerHTML = `
    <span class="pill good">Fresh OK: ${freshRescued}</span>
    <span class="pill bad">Spoiled: ${freshSpoiled}</span>
    <span class="pill">Busy: ${activeRobots}/${data.drivers.length}</span>
    <span class="pill">Queue: ${waitingCount}</span>
  `;
}

function strokePolyline(ctx, screenPoints) {
  ctx.beginPath();
  screenPoints.forEach(([x, y], index) => (index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
}
