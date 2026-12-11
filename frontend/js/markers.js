import { Icon, drawIcon } from "./icons.js";
import { MapColor } from "./palette.js";

const DRIVER_BADGE_RADIUS = 11;
const OFF_SHIFT_DRIVER_RADIUS = 4.5;
const COUNTDOWN_RADIUS = 13.5;
const COUNTDOWN_WIDTH = 2.5;
const HELD_BADGE_OFFSET = 8.5;
const POINTER_REACH = 6;
const OUTLINE_WIDTH = 1.6;
const FULL_TURN = Math.PI * 2;
const TWELVE_O_CLOCK = -Math.PI / 2;
const LABEL_FONT = '600 12px "Barlow Condensed", "Barlow", system-ui, sans-serif';
const LABEL_HALO_WIDTH = 3;
const LABEL_GAP = 4;
const LABEL_BASELINE_OFFSET = 4;

export function snapToPixel(ctx, [x, y]) {
  const { a: pixelRatio } = ctx.getTransform();
  return [Math.round(x * pixelRatio) / pixelRatio, Math.round(y * pixelRatio) / pixelRatio];
}

export function drawHeldBadge(ctx, [x, y]) {
  drawIcon(ctx, { icon: Icon.Held, center: [x + HELD_BADGE_OFFSET, y - HELD_BADGE_OFFSET] });
}

export function drawCountdownRing(ctx, { center: [x, y], remainingShare }) {
  ctx.lineWidth = COUNTDOWN_WIDTH;
  ctx.strokeStyle = MapColor.CountdownTrack;
  ctx.beginPath();
  ctx.arc(x, y, COUNTDOWN_RADIUS, 0, FULL_TURN);
  ctx.stroke();
  ctx.strokeStyle = MapColor.FreshOrder;
  ctx.beginPath();
  ctx.arc(x, y, COUNTDOWN_RADIUS, TWELVE_O_CLOCK, TWELVE_O_CLOCK + FULL_TURN * remainingShare);
  ctx.stroke();
}

export function drawIdleDriver(ctx, center) {
  drawIcon(ctx, { icon: Icon.DriverIdle, center });
}

export function drawMovingDriver(ctx, { center, color, heading }) {
  drawHeadingTeardrop(ctx, { center, color, heading });
  drawIcon(ctx, { icon: Icon.Truck, center });
}

function drawHeadingTeardrop(ctx, { center: [x, y], color, heading }) {
  const tipDistance = DRIVER_BADGE_RADIUS + POINTER_REACH;
  const tangentAngle = Math.acos(DRIVER_BADGE_RADIUS / tipDistance);
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(heading);
  ctx.beginPath();
  ctx.moveTo(tipDistance, 0);
  ctx.arc(0, 0, DRIVER_BADGE_RADIUS, tangentAngle, FULL_TURN - tangentAngle);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = MapColor.DriverOutline;
  ctx.lineWidth = OUTLINE_WIDTH;
  ctx.lineJoin = "round";
  ctx.stroke();
  ctx.restore();
}

export function drawOffShiftDriver(ctx, [x, y]) {
  ctx.beginPath();
  ctx.arc(x, y, OFF_SHIFT_DRIVER_RADIUS, 0, FULL_TURN);
  ctx.fillStyle = MapColor.OffShift;
  ctx.fill();
  ctx.strokeStyle = MapColor.DriverOutline;
  ctx.lineWidth = OUTLINE_WIDTH;
  ctx.stroke();
}

export function drawDriverLabel(ctx, { center: [x, y], text }) {
  const [labelX, labelY] = snapToPixel(ctx, [x + DRIVER_BADGE_RADIUS + LABEL_GAP, y + LABEL_BASELINE_OFFSET]);
  ctx.font = LABEL_FONT;
  ctx.lineJoin = "round";
  ctx.lineWidth = LABEL_HALO_WIDTH;
  ctx.strokeStyle = MapColor.LabelHalo;
  ctx.strokeText(text, labelX, labelY);
  ctx.fillStyle = MapColor.DriverLabel;
  ctx.fillText(text, labelX, labelY);
}
