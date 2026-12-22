import { Icon, drawIcon } from "./icons.js";

const DRIVER_BADGE_RADIUS = 11;
const OFF_SHIFT_DRIVER_RADIUS = 4.5;
const COUNTDOWN_RADIUS = 13.5;
const COUNTDOWN_WIDTH = 2.6;
const HELD_BADGE_OFFSET = 8.5;
const POINTER_REACH = 6.5;
const OUTLINE_WIDTH = 1.7;
const FULL_TURN = Math.PI * 2;
const TWELVE_O_CLOCK = -Math.PI / 2;
const LABEL_FONT = '600 11px "JetBrains Mono", ui-monospace, monospace';
const PILL_FONT = '600 10.5px "JetBrains Mono", ui-monospace, monospace';
const MICRO_PILL_FONT = '700 9px "JetBrains Mono", ui-monospace, monospace';
const LABEL_HALO_WIDTH = 3.2;
const LABEL_GAP = 5;
const LABEL_BASELINE_OFFSET = 3.5;

const AREA_LABEL_HALO = "rgba(9, 17, 14, 0.85)";
const CONSTRUCTION_FILL = "rgba(245, 158, 11, 0.16)";
const CONSTRUCTION_STROKE = "#f59e0b";
const TRAFFIC_FILL = "rgba(239, 68, 68, 0.13)";
const TRAFFIC_STROKE = "#ef4444";

export function snapToPixel(ctx, [x, y]) {
  const { a: pixelRatio } = ctx.getTransform();
  return [Math.round(x * pixelRatio) / pixelRatio, Math.round(y * pixelRatio) / pixelRatio];
}

export function drawHeldBadge(ctx, [x, y]) {
  drawIcon(ctx, { icon: Icon.Held, center: [x + HELD_BADGE_OFFSET, y - HELD_BADGE_OFFSET] });
}

export function drawThermalHeat(ctx, { points, isDark }) {
  if (!points.length) return;
  ctx.save();
  points.forEach(({ x, y, weight, urgent }) => {
    const radius = urgent ? 68 : 48;
    const grad = ctx.createRadialGradient(x, y, 4, x, y, radius);
    const peakAlpha = Math.min(0.45, weight * (isDark ? 0.34 : 0.24));
    if (urgent) {
      grad.addColorStop(0, `rgba(239, 68, 68, ${peakAlpha})`);
      grad.addColorStop(0.5, `rgba(249, 115, 22, ${peakAlpha * 0.52})`);
      grad.addColorStop(1, "rgba(249, 115, 22, 0)");
    } else {
      grad.addColorStop(0, `rgba(245, 158, 11, ${peakAlpha * 0.85})`);
      grad.addColorStop(0.55, `rgba(234, 88, 12, ${peakAlpha * 0.35})`);
      grad.addColorStop(1, "rgba(234, 88, 12, 0)");
    }
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, FULL_TURN);
    ctx.fill();
  });
  ctx.restore();
}

export function drawRouteFlowParticles(ctx, { pts, color, phase }) {
  if (pts.length < 2) return;
  const segLengths = [];
  let totalLen = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    segLengths.push(d);
    totalLen += d;
  }
  if (totalLen < 28) return;

  const spacing = 54;
  const count = Math.min(8, Math.max(1, Math.floor(totalLen / spacing)));
  ctx.save();
  for (let k = 0; k < count; k++) {
    const targetDist = ((k + phase) / count) * totalLen;
    let acc = 0;
    for (let i = 0; i < segLengths.length; i++) {
      const seg = segLengths[i];
      if (acc + seg >= targetDist && seg > 0) {
        const t = (targetDist - acc) / seg;
        const px = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t;
        const py = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t;
        // Soft glowing core dot
        ctx.beginPath();
        ctx.arc(px, py, 4.2, 0, FULL_TURN);
        ctx.fillStyle = color;
        ctx.globalAlpha = 0.28;
        ctx.fill();
        ctx.beginPath();
        ctx.arc(px, py, 2.0, 0, FULL_TURN);
        ctx.fillStyle = "#ffffff";
        ctx.globalAlpha = 0.92;
        ctx.fill();
        break;
      }
      acc += seg;
    }
  }
  ctx.restore();
}

export function drawAiWinBeacon(ctx, { center: [x, y], isPolicySide, phase, palette, placedBoxes }) {
  const color = isPolicySide ? palette.DeliveredRipple : palette.SpoiledRipple;
  const ringR = 16 + Math.sin(phase * FULL_TURN) * 2.2;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.globalAlpha = 0.82;
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.arc(x, y, ringR, 0, FULL_TURN);
  ctx.stroke();
  ctx.setLineDash([]);

  const tag = isPolicySide ? "★ AI SAVE" : "✕ MISSED";
  ctx.font = MICRO_PILL_FONT;
  const w = Math.ceil(ctx.measureText(tag).width) + 10;
  const h = 15;
  const candidatePositions = [
    [x, y + 19],
    [x, y - 19],
    [x + w / 2 + 16, y],
    [x - w / 2 - 16, y],
  ];

  let placed = null;
  for (const [cx, cy] of candidatePositions) {
    const box = { left: cx - w / 2 - 2, right: cx + w / 2 + 2, top: cy - h / 2 - 2, bottom: cy + h / 2 + 2 };
    const overlaps = placedBoxes?.some((other) => boxesOverlap(box, other)) ?? false;
    if (!overlaps) {
      placed = { cx, cy, box };
      break;
    }
  }

  if (placed) {
    placedBoxes?.push(placed.box);
    ctx.globalAlpha = 0.95;
    ctx.shadowColor = "rgba(0, 0, 0, 0.28)";
    ctx.shadowBlur = 5;
    drawRoundedRect(ctx, placed.cx - w / 2, placed.cy - h / 2, w, h, 7.5);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.fillStyle = "#ffffff";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(tag, placed.cx, placed.cy + 0.5);
  }
  ctx.restore();
}

export function drawWhatIfHoldRing(ctx, { center: [x, y], phase, palette }) {
  const ringR = 20 + Math.sin(phase * FULL_TURN) * 2.5;
  ctx.save();
  ctx.strokeStyle = "#a78bfa";
  ctx.lineWidth = 2.4;
  ctx.setLineDash([5, 3]);
  ctx.beginPath();
  ctx.arc(x, y, ringR, 0, FULL_TURN);
  ctx.stroke();
  ctx.setLineDash([]);

  const tag = "WHAT-IF: HOLD 10m";
  ctx.font = MICRO_PILL_FONT;
  const w = Math.ceil(ctx.measureText(tag).width) + 12;
  const h = 17;
  const py = y - 24;
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 8;
  drawRoundedRect(ctx, x - w / 2, py - h / 2, w, h, 8.5);
  ctx.fillStyle = "#7c3aed";
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.fillStyle = "#ffffff";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(tag, x, py + 0.5);
  ctx.restore();
}

export function drawUrgentPulse(ctx, { center: [x, y], phase, color }) {
  const radius = COUNTDOWN_RADIUS + 2 + phase * 13;
  const alpha = Math.max(0, (1 - phase) * 0.76);
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, FULL_TURN);
  ctx.stroke();
  ctx.restore();
}

export function drawEventRipple(ctx, { center: [x, y], progress, color, label }) {
  const radius = 10 + progress * 25;
  const alpha = Math.max(0, 1 - progress);
  ctx.save();
  ctx.globalAlpha = alpha * 0.85;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.4 * (1 - progress * 0.5);
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, FULL_TURN);
  ctx.stroke();

  if (label) {
    const floatY = y - 16 - progress * 15;
    ctx.globalAlpha = Math.min(1, alpha * 1.45);
    ctx.font = PILL_FONT;
    const width = ctx.measureText(label).width + 12;
    const height = 18;
    ctx.shadowColor = "rgba(0, 0, 0, 0.28)";
    ctx.shadowBlur = 6;
    drawRoundedRect(ctx, x - width / 2, floatY - height / 2, width, height, 9);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.fillStyle = "#ffffff";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, x, floatY + 0.5);
  }
  ctx.restore();
}

export function drawConstructionZone(ctx, { center, radius }) {
  drawConditionArea(ctx, {
    center, radius, fill: CONSTRUCTION_FILL, stroke: CONSTRUCTION_STROKE, label: "🚧 Construction",
  });
}

export function drawTrafficArea(ctx, { center, radius }) {
  drawConditionArea(ctx, { center, radius, fill: TRAFFIC_FILL, stroke: TRAFFIC_STROKE, label: "🚗 Rush traffic" });
}

function drawConditionArea(ctx, { center: [x, y], radius, fill, stroke, label }) {
  ctx.save();
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, FULL_TURN);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.6;
  ctx.setLineDash([7, 5]);
  ctx.stroke();
  ctx.font = PILL_FONT;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.setLineDash([]);
  ctx.lineWidth = LABEL_HALO_WIDTH;
  ctx.strokeStyle = AREA_LABEL_HALO;
  ctx.strokeText(label, x, y - radius - 9);
  ctx.fillStyle = stroke;
  ctx.fillText(label, x, y - radius - 9);
  ctx.restore();
}

export function drawDeclinedBadge(ctx, { center, palette }) {
  drawWarningBadge(ctx, { center, palette, text: "✕ declined" });
}

export function drawBreakdownBadge(ctx, { center, palette }) {
  drawWarningBadge(ctx, { center, palette, text: "⚠ breakdown" });
}

function drawWarningBadge(ctx, { center: [x, y], palette, text }) {
  ctx.save();
  ctx.font = PILL_FONT;
  const width = ctx.measureText(text).width + 12;
  const height = 18;
  const pillX = x - width / 2;
  const pillY = y - DRIVER_BADGE_RADIUS - height - 6;
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 6;
  drawRoundedRect(ctx, pillX, pillY, width, height, 9);
  ctx.fillStyle = palette.DeclinedBg;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = palette.DriverOutline;
  ctx.lineWidth = 1.4;
  ctx.stroke();
  ctx.fillStyle = palette.DeclinedText;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x, pillY + height / 2 + 0.5);
  ctx.restore();
}

export function drawDropoffPin(ctx, { center: [x, y], color, palette }) {
  ctx.save();
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 8;
  ctx.beginPath();
  ctx.arc(x, y, 8, 0, FULL_TURN);
  ctx.fillStyle = palette.DropoffFill;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.8;
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(x, y, 3, 0, FULL_TURN);
  ctx.fillStyle = color;
  ctx.fill();

  const label = "DROP-OFF";
  ctx.font = PILL_FONT;
  const width = ctx.measureText(label).width + 12;
  const height = 18;
  const pillX = x - width / 2;
  const pillY = y + 12;
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 6;
  drawRoundedRect(ctx, pillX, pillY, width, height, 9);
  ctx.fillStyle = palette.CandidatePillBg;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.2;
  ctx.stroke();
  ctx.fillStyle = palette.CandidatePillText;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(label, x, pillY + height / 2 + 0.5);
  ctx.restore();
}

export function drawCandidateRayLine(ctx, { from: [x1, y1], to: [x2, y2], isChosen, palette }) {
  ctx.save();
  ctx.strokeStyle = isChosen ? palette.CandidateRayChosen : palette.CandidateRay;
  ctx.lineWidth = isChosen ? 2.6 : 1.5;
  ctx.setLineDash(isChosen ? [6, 3] : [4, 4]);
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
  ctx.setLineDash([]);

  ctx.beginPath();
  ctx.arc(x2, y2, 15.5, 0, FULL_TURN);
  ctx.strokeStyle = isChosen ? palette.CandidateRayChosen : palette.CandidateRay;
  ctx.lineWidth = isChosen ? 2.4 : 1.4;
  ctx.stroke();
  ctx.restore();
}

export function drawCandidateRayPill(ctx, { from: [x1, y1], to: [x2, y2], qText, isChosen, palette }) {
  if (!qText) return;
  const midX = x1 + (x2 - x1) * 0.56;
  const midY = y1 + (y2 - y1) * 0.56;
  ctx.save();
  ctx.font = PILL_FONT;
  const width = ctx.measureText(qText).width + 12;
  const height = 19;
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 8;
  drawRoundedRect(ctx, midX - width / 2, midY - height / 2, width, height, 9.5);
  ctx.fillStyle = isChosen ? palette.CandidatePillChosenBg : palette.CandidatePillBg;
  ctx.fill();
  ctx.shadowBlur = 0;
  if (!isChosen) {
    ctx.strokeStyle = palette.CandidatePillBorder;
    ctx.lineWidth = 1;
    ctx.stroke();
  }
  ctx.fillStyle = isChosen ? palette.CandidatePillChosenText : palette.CandidatePillText;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(qText, midX, midY + 0.5);
  ctx.restore();
}

export function drawCountdownRing(ctx, { center: [x, y], remainingShare, palette }) {
  ctx.lineWidth = COUNTDOWN_WIDTH;
  ctx.lineCap = "round";
  ctx.strokeStyle = palette.CountdownTrack;
  ctx.beginPath();
  ctx.arc(x, y, COUNTDOWN_RADIUS, 0, FULL_TURN);
  ctx.stroke();
  ctx.strokeStyle = remainingShare < 0.28 ? palette.SpoiledRipple : palette.FreshOrder;
  ctx.beginPath();
  ctx.arc(x, y, COUNTDOWN_RADIUS, TWELVE_O_CLOCK, TWELVE_O_CLOCK + FULL_TURN * remainingShare);
  ctx.stroke();
}

export function drawIdleDriver(ctx, center, palette) {
  ctx.save();
  ctx.shadowColor = palette?.DriverShadow ?? "rgba(0,0,0,0.28)";
  ctx.shadowBlur = 7;
  ctx.shadowOffsetY = 2;
  drawIcon(ctx, { icon: Icon.DriverIdle, center });
  ctx.restore();
}

export function drawMovingDriver(ctx, { center, color, heading, palette }) {
  drawHeadingTeardrop(ctx, { center, color, heading, palette });
  drawIcon(ctx, { icon: Icon.Truck, center });
}

function drawHeadingTeardrop(ctx, { center: [x, y], color, heading, palette }) {
  const tipDistance = DRIVER_BADGE_RADIUS + POINTER_REACH;
  const tangentAngle = Math.acos(DRIVER_BADGE_RADIUS / tipDistance);
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(heading);
  ctx.shadowColor = palette.DriverShadow;
  ctx.shadowBlur = 9;
  ctx.shadowOffsetY = 2;
  ctx.beginPath();
  ctx.moveTo(tipDistance, 0);
  ctx.arc(0, 0, DRIVER_BADGE_RADIUS, tangentAngle, FULL_TURN - tangentAngle);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
  ctx.strokeStyle = palette.DriverOutline;
  ctx.lineWidth = OUTLINE_WIDTH;
  ctx.lineJoin = "round";
  ctx.stroke();
  ctx.restore();
}

export function drawOffShiftDriver(ctx, [x, y], palette) {
  ctx.beginPath();
  ctx.arc(x, y, OFF_SHIFT_DRIVER_RADIUS, 0, FULL_TURN);
  ctx.fillStyle = palette.OffShift;
  ctx.fill();
  ctx.strokeStyle = palette.DriverOutline;
  ctx.lineWidth = OUTLINE_WIDTH;
  ctx.stroke();
}

export function drawDriverLabel(ctx, { center: [x, y], text, palette, placedBoxes, forceVisible = false }) {
  ctx.font = LABEL_FONT;
  const width = Math.ceil(ctx.measureText(text).width) + 4;
  const height = 13;
  const offsets = [
    [DRIVER_BADGE_RADIUS + LABEL_GAP, LABEL_BASELINE_OFFSET],
    [-DRIVER_BADGE_RADIUS - LABEL_GAP - width + 4, LABEL_BASELINE_OFFSET],
    [-width / 2 + 2, -DRIVER_BADGE_RADIUS - 5],
    [-width / 2 + 2, DRIVER_BADGE_RADIUS + 14],
  ];

  let chosen = null;
  for (const [dx, dy] of offsets) {
    const [lx, ly] = snapToPixel(ctx, [x + dx, y + dy]);
    const box = { left: lx - 2, right: lx + width, top: ly - height + 2, bottom: ly + 3 };
    const collides = placedBoxes?.some((other) => boxesOverlap(box, other)) ?? false;
    if (!collides) {
      chosen = { lx, ly, box };
      break;
    }
  }

  if (!chosen) {
    if (!forceVisible) return;
    const [lx, ly] = snapToPixel(ctx, [x + offsets[0][0], y + offsets[0][1]]);
    chosen = { lx, ly, box: { left: lx - 2, right: lx + width, top: ly - height + 2, bottom: ly + 3 } };
  }

  placedBoxes?.push(chosen.box);
  ctx.lineJoin = "round";
  ctx.lineWidth = LABEL_HALO_WIDTH;
  ctx.strokeStyle = palette.LabelHalo;
  ctx.strokeText(text, chosen.lx, chosen.ly);
  ctx.fillStyle = palette.DriverLabel;
  ctx.fillText(text, chosen.lx, chosen.ly);
}

function boxesOverlap(a, b) {
  return !(a.right < b.left || a.left > b.right || a.bottom < b.top || a.top > b.bottom);
}

function drawRoundedRect(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + width, y, x + width, y + height, r);
  ctx.arcTo(x + width, y + height, x, y + height, r);
  ctx.arcTo(x, y + height, x, y, r);
  ctx.arcTo(x, y, x + width, y, r);
  ctx.closePath();
}
