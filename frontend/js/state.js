export const DAY_START_MINUTES = 480;
export const DAY_END_MINUTES = 1080;

export const RUSH_WINDOWS = Object.freeze([
  Object.freeze({ start: 645, end: 735, label: "Lunch rush" }),
  Object.freeze({ start: 840, end: 930, label: "Afternoon rush" }),
]);

export const EntityKind = Object.freeze({ Order: "order", Driver: "driver" });
export const MapSide = Object.freeze({ Policy: "left", Baseline: "right" });
export const ViewMode = Object.freeze({ Simple: "simple", Detailed: "detailed" });
export const ThemeMode = Object.freeze({ Light: "light", Dark: "dark" });

export const appState = {
  selectedData: null,
  baselineData: null,
  oracleData: null,
  sharedBounds: null,
  simTime: DAY_START_MINUTES,
  isPlaying: true,
  showSpoiled: true,
  showHeatmap: false,
  showDiffWins: true,
  theme: ThemeMode.Dark,
  viewMode: ViewMode.Simple,
  hoverHitboxes: { [MapSide.Policy]: [], [MapSide.Baseline]: [] },
  pointer: null,
  mapHoveredEntity: null,
  listHoveredEntity: null,
  selectedEntity: null,
  selectedDecisionId: null,
  decisionFilter: "all",
  savedByPolicyIds: new Set(),
  keyMoments: [],
  whatIfPreview: null,
  challengeState: null,
  liveAgentMeta: null,
};

export function isSameEntity(first, second) {
  return Boolean(first && second) && first.kind === second.kind && first.id === second.id;
}

export function getHighlightedEntity() {
  return appState.mapHoveredEntity ?? appState.listHoveredEntity ?? appState.selectedEntity;
}

export function isRushHour(minute, regime = "mixed") {
  if (regime === "quiet") return false;
  return RUSH_WINDOWS.some((win) => minute >= win.start && minute <= win.end);
}

export function getInspectedDecision() {
  const events = appState.selectedData?.decision_events;
  if (!events?.length) return null;
  if (appState.selectedDecisionId !== null) {
    const exact = events.find((d) => d.id === appState.selectedDecisionId);
    if (exact) return exact;
  }
  const sel = appState.selectedEntity;
  if (sel?.kind === EntityKind.Order) {
    const forOrder = events.filter((d) => d.order_id === sel.id && d.time <= appState.simTime);
    if (forOrder.length) return forOrder[forOrder.length - 1];
    const first = events.find((d) => d.order_id === sel.id);
    if (first) return first;
  }
  return null;
}

export function computeDiffWins(selected, baseline) {
  const wins = new Set();
  if (!selected?.orders || !baseline?.outcomes) return wins;
  selected.orders.forEach((order) => {
    if (!order.fresh) return;
    const selOut = selected.outcomes[order.id];
    const baseOut = baseline.outcomes[order.id];
    if (selOut?.status === "delivered" && baseOut?.status !== "delivered") {
      wins.add(order.id);
    }
  });
  return wins;
}

export function detectKeyMoments(selected, baseline) {
  if (!selected || !baseline) return [];
  const moments = [];
  const events = selected.decision_events ?? [];

  // 1. Smart alternative-driver choice on a fresh order
  const altFresh = events.find((d) => d.fresh && d.action_type === "alt_driver");
  if (altFresh) {
    moments.push({
      id: "alt_fresh",
      time: altFresh.time,
      kind: "xai",
      label: `Smart alt-driver on fresh #${altFresh.order_id}`,
      shortLabel: "Alt-driver XAI",
      orderId: altFresh.order_id,
      decisionId: altFresh.id,
    });
  }

  // 2. Strategic rush-hour deferral
  const rushDefer = events.find((d) => !d.fresh && d.action_type === "defer" && isRushHour(d.time, selected.regime));
  if (rushDefer) {
    moments.push({
      id: "rush_defer",
      time: rushDefer.time,
      kind: "defer",
      label: `Strategic deferral of #${rushDefer.order_id} in rush hour`,
      shortLabel: "Rush deferral",
      orderId: rushDefer.order_id,
      decisionId: rushDefer.id,
    });
  }

  // 3. First fresh order spoiled by baseline that AI saved
  const savedWins = computeDiffWins(selected, baseline);
  let firstWinSpoil = null;
  selected.orders.forEach((order) => {
    if (!savedWins.has(order.id)) return;
    const baseExp = baseline.outcomes[order.id]?.expire_time ?? order.deadline;
    if (!firstWinSpoil || baseExp < firstWinSpoil.time) {
      firstWinSpoil = { orderId: order.id, time: Math.min(DAY_END_MINUTES - 2, baseExp) };
    }
  });
  if (firstWinSpoil) {
    moments.push({
      id: "first_ai_save",
      time: firstWinSpoil.time,
      kind: "save",
      label: `AI rescues fresh #${firstWinSpoil.orderId} (baseline spoils)`,
      shortLabel: "AI Rescue Win",
      orderId: firstWinSpoil.orderId,
      decisionId: null,
    });
  }

  // 4. First volunteer decline handled
  const declineEv = events.find((d) => d.action_type === "rejected");
  if (declineEv) {
    moments.push({
      id: "decline",
      time: declineEv.time,
      kind: "decline",
      label: `Driver D${declineEv.driver_id} declines #${declineEv.order_id}`,
      shortLabel: "Driver decline",
      orderId: declineEv.order_id,
      decisionId: declineEv.id,
    });
  }

  // 5. Peak divergence moment (where policy fresh lead is largest before day end)
  const freshIds = selected.orders.filter((o) => o.fresh).map((o) => o.id);
  let bestLead = 0;
  let bestMinute = null;
  for (let m = DAY_START_MINUTES + 30; m <= DAY_END_MINUTES - 15; m += 15) {
    let selCount = 0;
    let baseCount = 0;
    freshIds.forEach((id) => {
      const so = selected.outcomes[id];
      const bo = baseline.outcomes[id];
      if (so?.status === "delivered" && so.delivery_time <= m) selCount += 1;
      if (bo?.status === "delivered" && bo.delivery_time <= m) baseCount += 1;
    });
    if (selCount - baseCount > bestLead) {
      bestLead = selCount - baseCount;
      bestMinute = m;
    }
  }
  if (bestMinute !== null && bestLead >= 2) {
    moments.push({
      id: "peak_lead",
      time: bestMinute,
      kind: "lead",
      label: `Policy pulls +${bestLead} fresh orders ahead`,
      shortLabel: `+${bestLead} Lead`,
      orderId: null,
      decisionId: null,
    });
  }

  // Sort chronologically and avoid near-duplicate timestamps
  moments.sort((a, b) => a.time - b.time);
  const deduped = [];
  moments.forEach((m) => {
    if (!deduped.some((prev) => Math.abs(prev.time - m.time) < 12 && prev.kind === m.kind)) {
      deduped.push(m);
    }
  });
  return deduped;
}
