import { appState } from "./state.js";
import { formatTime } from "./format.js";

export function renderMetrics(elId, title, dotColor, m) {
  document.getElementById(elId).innerHTML = `
    <h3>${title} <span style="color:${dotColor}">●</span></h3>
    <div class="metric-row"><span>Fresh On-Time</span><strong>${m.fresh_on_time_pct}%</strong></div>
    <div class="metric-row"><span>Food Wasted</span><strong>${m.food_wasted_units} units</strong></div>
    <div class="metric-row"><span>Avg Delivery</span><strong>${m.avg_delivery_time_min} min</strong></div>
    <div class="metric-row"><span>Km / Unit</span><strong>${m.km_per_unit} km</strong></div>
  `;
}

export function updateDecisionFeed() {
  const { selectedData, simTime } = appState;
  if (!selectedData || !selectedData.decision_events) return;
  const recent = selectedData.decision_events.filter(e => e.time <= simTime).slice(-12).reverse();
  document.getElementById("decisionFeed").innerHTML = recent.map(e => {
    const cls = e.action_type === "defer" ? "defer" : (e.action_type === "nearest" ? "nearest" : (e.action_type === "alt_driver" ? "alt" : "rej"));
    const txt = e.action_type === "defer" ? "DEFER +10m" : (e.action_type === "nearest" ? `D${e.driver_id} (Slot 0)` : (e.action_type === "alt_driver" ? `D${e.driver_id} (Alt)` : `D${e.driver_id} REJ`));
    return `<div class="feed-item">
      <span><strong>${formatTime(e.time)}</strong> #${e.order_id} ${e.fresh ? "🍓" : "📦"}</span>
      <span class="badge ${cls}">${txt}</span>
    </div>`;
  }).join("");
}
