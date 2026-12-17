import { EntityKind, MapSide, appState, isRushHour } from "./state.js";
import { formatTime } from "./format.js";

let questions = [];
let currentIdx = -1;
let matchedCount = 0;
let answeredCount = 0;
let callbacks = {};

const cardEl = document.getElementById("challengeCard");

export function attachChallengeMode(cbs) {
  callbacks = cbs;
  cardEl?.addEventListener("click", (evt) => {
    if (evt.target.closest("[data-quiz-close]")) {
      exitChallenge();
      return;
    }
    const pickBtn = evt.target.closest("button[data-quiz-slot]");
    if (pickBtn) {
      submitAnswer(Number(pickBtn.dataset.quizSlot));
      return;
    }
    if (evt.target.closest("[data-quiz-next]")) {
      stepChallenge(1);
    }
  });
}

export function isChallengeActive() {
  return Boolean(appState.challengeState?.active);
}

export function buildChallengeQuestions(selected, baseline) {
  if (!selected?.decision_events?.length) return [];
  const events = selected.decision_events.filter(
    (d) => d.xai && (d.xai.method === "dqn" || d.xai.method === "q_learning") && d.xai.candidates?.length >= 2,
  );
  if (!events.length) return [];

  const picked = [];
  const usedOrders = new Set();
  const addIfFound = (decision, tag, prompt) => {
    if (!decision || usedOrders.has(decision.order_id)) return;
    usedOrders.add(decision.order_id);
    picked.push({ decision, tag, prompt });
  };

  // Q1: Strategic rush-hour hold on non-fresh order
  const rushDefer = events.find(
    (d) => !d.fresh && d.action_type === "defer" && isRushHour(d.time, selected.regime) && d.xai.wait_allowed,
  ) ?? events.find((d) => !d.fresh && d.action_type === "defer" && d.xai.wait_allowed);
  addIfFound(
    rushDefer,
    "Rush Hour",
    "Non-fresh order in rush hour. Send a driver now or hold 10m?",
  );

  // Q2: Smart alternative-driver choice on a fresh order
  const altFresh = events.find((d) => d.fresh && d.action_type === "alt_driver")
    ?? events.find((d) => d.action_type === "alt_driver");
  addIfFound(
    altFresh,
    "Which Driver?",
    "Multiple drivers can take this order. Pick closest, alt, or hold?",
  );

  // Q3: High-stakes fresh order that AI rescued while baseline spoiled
  const winIds = appState.savedByPolicyIds;
  const rescueFresh = events.find((d) => d.fresh && winIds.has(d.order_id) && d.action_type !== "rejected")
    ?? events.find((d) => d.fresh && d.action_type !== "rejected");
  addIfFound(
    rescueFresh,
    "Fresh Rescue",
    "Perishable food is expiring soon. What would you do?",
  );

  // Fallback if fewer than 3 found
  for (const d of events) {
    if (picked.length >= 3) break;
    addIfFound(d, "Dispatch Call", "Pick a driver or hold this order.");
  }

  return picked;
}

export function startChallenge() {
  questions = buildChallengeQuestions(appState.selectedData, appState.baselineData);
  if (!questions.length) return false;
  matchedCount = 0;
  answeredCount = 0;
  currentIdx = 0;
  showQuestion(0);
  return true;
}

export function exitChallenge() {
  currentIdx = -1;
  appState.challengeState = null;
  if (cardEl) {
    cardEl.hidden = true;
    cardEl.innerHTML = "";
  }
  callbacks.onExit?.();
}

function stepChallenge(delta) {
  const next = currentIdx + delta;
  if (next >= questions.length) {
    exitChallenge();
    callbacks.onFinish?.();
    return;
  }
  currentIdx = Math.max(0, next);
  showQuestion(currentIdx);
}

function showQuestion(idx) {
  const q = questions[idx];
  if (!q || !cardEl) return;
  const { decision } = q;
  appState.challengeState = {
    active: true,
    decisionId: decision.id,
    orderId: decision.order_id,
    revealed: false,
    userSlot: null,
    aiSlot: decision.xai.chosen_slot,
  };
  appState.whatIfPreview = null;

  callbacks.onFocusDecision?.(decision);
  renderChallengeCard(q, null);
}

function submitAnswer(userSlot) {
  const q = questions[currentIdx];
  if (!q || !appState.challengeState || appState.challengeState.revealed) return;
  const cands = q.decision.xai.candidates ?? [];
  const aiSlot = q.decision.xai.chosen_slot;
  const isWaitSlot = (s) => s >= cands.length;
  const matched = (isWaitSlot(userSlot) && isWaitSlot(aiSlot)) || userSlot === aiSlot;
  answeredCount += 1;
  if (matched) matchedCount += 1;
  appState.challengeState = {
    ...appState.challengeState,
    revealed: true,
    userSlot,
    aiSlot,
  };
  renderChallengeCard(q, { userSlot, aiSlot, matched });
  callbacks.onReveal?.(q.decision);
}

function renderChallengeCard(q, result) {
  const { decision, tag, prompt } = q;
  const { xai } = decision;
  const ctx = xai.context;
  const cands = xai.candidates ?? [];
  const waitSlot = xai.obs_snapshot?.k ?? Math.max(cands.length, xai.chosen_slot);
  const sameAction = (a, b) => (a >= cands.length && b >= cands.length) || a === b;

  const optionBtns = [
    ...cands.slice(0, 4).map((c) => ({
      slot: c.slot,
      label: `D${c.driver_id}${c.slot === 0 ? " (Closest)" : ""}`,
      sub: `${c.pickup_km} km · ${c.total_min}m`,
      qVal: c.q_value,
      isWait: false,
    })),
  ];
  if (xai.wait_allowed) {
    optionBtns.push({
      slot: waitSlot,
      label: "Hold back 10m",
      sub: "Defer to save fleet",
      qVal: xai.wait_q,
      isWait: true,
    });
  }

  const contextTags = [
    decision.fresh ? `<span class="xai-pill fresh">Fresh · ${decision.qty}u</span>` : `<span class="xai-pill other">Shelf-stable · ${decision.qty}u</span>`,
    ctx.is_rush ? `<span class="xai-pill rush">Rush Hour</span>` : `<span class="xai-pill muted">Off-peak</span>`,
    `<span class="xai-pill muted">Free ${ctx.free_drivers}/${ctx.total_drivers}</span>`,
    `<span class="xai-pill muted">Slack ${ctx.slack_min}m</span>`,
    ctx.other_fresh_waiting ? `<span class="xai-pill fresh">Other fresh waiting!</span>` : "",
  ].filter(Boolean).join("");

  let verdictHtml = "";
  if (result) {
    const aiOpt = optionBtns.find((o) => sameAction(o.slot, result.aiSlot)) ?? { label: result.aiSlot >= cands.length ? "Hold back 10m" : `Slot ${result.aiSlot}` };
    const userOpt = optionBtns.find((o) => sameAction(o.slot, result.userSlot)) ?? { label: `Slot ${result.userSlot}` };
    const baseOut = appState.baselineData?.outcomes?.[decision.order_id];
    const selOut = appState.selectedData?.outcomes?.[decision.order_id];
    const outcomeNote = selOut?.status === "delivered" && baseOut?.status !== "delivered"
      ? "Result: AI saved it; Nearest let it spoil."
      : (selOut?.status === "delivered" ? "Result: Saved on time." : "Result: Fleet saturated.");

    verdictHtml = `
      <div class="quiz-reveal ${result.matched ? "is-match" : "is-diff"}">
        <div class="quiz-reveal-head">
          <strong>${result.matched ? "✓ Matched AI!" : "⚡ AI chose differently"}</strong>
          <span class="quiz-score-tag">${matchedCount}/${answeredCount}</span>
        </div>
        <p class="quiz-reveal-copy">
          You: <strong>${userOpt.label}</strong> · AI: <strong>${aiOpt.label}</strong> · Nearest: <strong>D${cands[0]?.driver_id ?? "?"}</strong>. ${outcomeNote}
        </p>
        <div class="quiz-reveal-actions">
          <button type="button" class="tour-nav-btn is-primary" data-quiz-next>
            ${currentIdx < questions.length - 1 ? "Next →" : "Done ✓"}
          </button>
        </div>
      </div>
    `;
  }

  cardEl.hidden = false;
  cardEl.innerHTML = `
    <div class="quiz-head">
      <div class="quiz-head-left">
        <span class="tour-step-pill quiz-pill">QUIZ ${currentIdx + 1}/${questions.length}</span>
        <strong>${formatTime(decision.time)} · Order #${decision.order_id} · ${tag}</strong>
      </div>
      <button type="button" class="xai-close" data-quiz-close aria-label="Close Beat the AI quiz">×</button>
    </div>
    <p class="quiz-prompt">${prompt}</p>
    <div class="quiz-pills">${contextTags}</div>
    <div class="quiz-options">
      ${optionBtns
        .map((opt) => {
          const isAi = result && sameAction(opt.slot, result.aiSlot);
          const isUser = result && sameAction(opt.slot, result.userSlot);
          const cls = [
            "quiz-opt",
            opt.isWait ? "is-wait" : "",
            isAi ? "is-ai-pick" : "",
            isUser && !isAi ? "is-user-pick" : "",
          ].filter(Boolean).join(" ");
          const qBadge = result && opt.qVal !== null && opt.qVal !== undefined
            ? `<span class="quiz-opt-q">Q=${opt.qVal >= 0 ? "+" : ""}${opt.qVal.toFixed(1)}</span>`
            : `<span class="quiz-opt-q is-hidden">Q=?</span>`;
          return `
            <button type="button" class="${cls}" data-quiz-slot="${opt.slot}" ${result ? "disabled" : ""}>
              <span class="quiz-opt-top"><strong>${isAi ? "★ " : ""}${opt.label}</strong>${qBadge}</span>
              <span class="quiz-opt-sub">${opt.sub}</span>
            </button>
          `;
        })
        .join("")}
    </div>
    ${verdictHtml}
  `;
}
