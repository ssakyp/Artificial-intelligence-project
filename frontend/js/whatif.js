import { fetchWhatIf } from "./api.js";
import { appState } from "./state.js";

let activeDecisionId = null;
let currentOverrides = null;
let requestSeq = 0;

export function clearWhatIfPreview() {
  appState.whatIfPreview = null;
  activeDecisionId = null;
  currentOverrides = null;
}

export function buildWhatIfMarkup(decision) {
  const xai = decision?.xai;
  if (!xai?.obs_snapshot || (xai.method !== "dqn" && xai.method !== "q_learning")) {
    return "";
  }
  const snap = xai.obs_snapshot;
  const isFresh = snap.order_fresh;
  const isRush = snap.is_rush;
  const otherFresh = snap.other_fresh;
  const freePct = Math.round((snap.free_ratio ?? 0.5) * 100);
  const slackMin = Math.min(120, Math.max(5, Math.round(snap.slack_min ?? 45)));

  return `
    <details class="whatif-box" id="whatIfDetails">
      <summary class="whatif-summary">
        <span>⚡ Test What-If</span>
        <span class="whatif-live-tag">${xai.method === "dqn" ? "Live PyTorch" : "Live Q-Table"}</span>
      </summary>
      <div class="whatif-body" data-whatif-decision="${decision.id}">
        <p class="whatif-hint">Change conditions to see if AI flips:</p>
        <div class="whatif-toggles">
          <button type="button" class="wf-toggle${isFresh ? " is-on" : ""}" data-wf-bool="is_fresh">${isFresh ? "Fresh" : "Non-fresh"}</button>
          <button type="button" class="wf-toggle${isRush ? " is-on" : ""}" data-wf-bool="is_rush">${isRush ? "Rush hour" : "Off-peak"}</button>
          <button type="button" class="wf-toggle${otherFresh ? " is-on" : ""}" data-wf-bool="other_fresh">${otherFresh ? "Other fresh" : "No other fresh"}</button>
        </div>
        <div class="whatif-sliders">
          <label class="wf-slider-row">
            <span>Free drivers</span>
            <input type="range" min="0" max="100" step="5" value="${freePct}" data-wf-range="free_ratio" />
            <strong data-wf-out="free_ratio">${freePct}%</strong>
          </label>
          <label class="wf-slider-row">
            <span>Time left</span>
            <input type="range" min="5" max="120" step="5" value="${slackMin}" data-wf-range="slack_min" />
            <strong data-wf-out="slack_min">${slackMin}m</strong>
          </label>
        </div>
        <div class="whatif-footer">
          <span class="wf-status" data-wf-status>Actual state</span>
          <button type="button" class="wf-reset-btn" data-wf-reset hidden>Reset</button>
        </div>
        <div class="wf-banner" data-wf-banner hidden></div>
      </div>
    </details>
  `;
}

export function bindWhatIfControls(container, decision, { onQRowsUpdate }) {
  const body = container.querySelector("[data-whatif-decision]");
  if (!body || !decision?.xai?.obs_snapshot) {
    clearWhatIfPreview();
    return;
  }

  const snap = decision.xai.obs_snapshot;
  activeDecisionId = decision.id;
  currentOverrides = {
    is_fresh: Boolean(snap.order_fresh),
    is_rush: Boolean(snap.is_rush),
    other_fresh: Boolean(snap.other_fresh),
    free_ratio: Number(snap.free_ratio ?? 0.5),
    slack_min: Math.min(120, Math.max(5, Math.round(snap.slack_min ?? 45))),
  };
  appState.whatIfPreview = null;

  const statusEl = body.querySelector("[data-wf-status]");
  const resetBtn = body.querySelector("[data-wf-reset]");
  const bannerEl = body.querySelector("[data-wf-banner]");

  const isModified = () => (
    currentOverrides.is_fresh !== Boolean(snap.order_fresh)
    || currentOverrides.is_rush !== Boolean(snap.is_rush)
    || currentOverrides.other_fresh !== Boolean(snap.other_fresh)
    || Math.abs(currentOverrides.free_ratio - Number(snap.free_ratio ?? 0.5)) > 0.03
    || Math.abs(currentOverrides.slack_min - Math.min(120, Math.max(5, Math.round(snap.slack_min ?? 45)))) >= 4
  );

  const syncControlLabels = () => {
    const freshBtn = body.querySelector('[data-wf-bool="is_fresh"]');
    const rushBtn = body.querySelector('[data-wf-bool="is_rush"]');
    const otherBtn = body.querySelector('[data-wf-bool="other_fresh"]');
    if (freshBtn) {
      freshBtn.classList.toggle("is-on", currentOverrides.is_fresh);
      freshBtn.textContent = currentOverrides.is_fresh ? "Fresh" : "Non-fresh";
    }
    if (rushBtn) {
      rushBtn.classList.toggle("is-on", currentOverrides.is_rush);
      rushBtn.textContent = currentOverrides.is_rush ? "Rush hour" : "Off-peak";
    }
    if (otherBtn) {
      otherBtn.classList.toggle("is-on", currentOverrides.other_fresh);
      otherBtn.textContent = currentOverrides.other_fresh ? "Other fresh" : "No other fresh";
    }
    const freeInput = body.querySelector('[data-wf-range="free_ratio"]');
    const freeOut = body.querySelector('[data-wf-out="free_ratio"]');
    if (freeInput && freeOut) {
      const pct = Math.round(currentOverrides.free_ratio * 100);
      freeInput.value = String(pct);
      freeOut.textContent = `${pct}%`;
    }
    const slackInput = body.querySelector('[data-wf-range="slack_min"]');
    const slackOut = body.querySelector('[data-wf-out="slack_min"]');
    if (slackInput && slackOut) {
      slackInput.value = String(Math.round(currentOverrides.slack_min));
      slackOut.textContent = `${Math.round(currentOverrides.slack_min)}m`;
    }
    if (resetBtn) resetBtn.hidden = !isModified();
  };

  const describeSlot = (slot) => {
    const cands = decision.xai.candidates ?? [];
    if (slot >= cands.length) return "Hold 10m";
    const c = cands[slot];
    return c ? `D${c.driver_id}` : `Slot ${slot}`;
  };

  const runLiveInference = async () => {
    if (!isModified()) {
      appState.whatIfPreview = null;
      if (statusEl) statusEl.textContent = "Actual state";
      if (bannerEl) bannerEl.hidden = true;
      onQRowsUpdate(null);
      return;
    }

    const seq = ++requestSeq;
    if (statusEl) statusEl.textContent = "Updating…";
    try {
      const result = await fetchWhatIf({
        policy: decision.xai.policy ?? appState.selectedData?.policy ?? "dqn",
        orders: appState.selectedData?.orders?.length ?? 100,
        obs_snapshot: snap,
        overrides: currentOverrides,
      });
      if (seq !== requestSeq || activeDecisionId !== decision.id) return;

      appState.whatIfPreview = {
        decisionId: decision.id,
        orderId: decision.order_id,
        chosenSlot: result.chosen_slot,
        origChosenSlot: result.orig_chosen_slot,
        flipped: result.flipped,
        qValues: result.q_values,
        waitQ: result.wait_q,
      };
      onQRowsUpdate(result);

      if (statusEl) statusEl.textContent = `Margin ΔQ = ${result.q_margin.toFixed(2)}`;
      if (bannerEl) {
        bannerEl.hidden = false;
        const origLabel = describeSlot(result.orig_chosen_slot);
        const newLabel = describeSlot(result.chosen_slot);
        if (result.flipped) {
          bannerEl.className = "wf-banner is-flipped";
          bannerEl.innerHTML = `<strong>⚡ AI flipped:</strong> ${origLabel} → <strong>${newLabel}</strong>`;
        } else {
          bannerEl.className = "wf-banner is-same";
          bannerEl.innerHTML = `Still chooses <strong>${newLabel}</strong>`;
        }
        if (result.discrete_state && result.orig_discrete_state) {
          const fmt = (ds) => `(${ds.has_driver},${ds.dist_bin},${ds.is_fresh},${ds.other_fresh},${ds.is_rush},${ds.free_bin},${ds.slack_bin})`;
          const a = fmt(result.orig_discrete_state);
          const b = fmt(result.discrete_state);
          if (a !== b) bannerEl.innerHTML += `<div class="wf-bin-diff">State: <code>${a}</code> → <code>${b}</code></div>`;
        }
        if (result.include_freshness_feature === false && currentOverrides.is_fresh !== Boolean(snap.order_fresh)) {
          bannerEl.innerHTML += `<div class="wf-bin-diff">Ablated model ignores freshness!</div>`;
        }
      }
    } catch (error) {
      if (seq !== requestSeq) return;
      if (statusEl) statusEl.textContent = error.message;
    }
  };

  body.querySelectorAll("[data-wf-bool]").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentOverrides[btn.dataset.wfBool] = !currentOverrides[btn.dataset.wfBool];
      syncControlLabels();
      void runLiveInference();
    });
  });

  body.querySelectorAll("[data-wf-range]").forEach((input) => {
    input.addEventListener("input", () => {
      const key = input.dataset.wfRange;
      currentOverrides[key] = key === "free_ratio" ? Number(input.value) / 100 : Number(input.value);
      syncControlLabels();
      void runLiveInference();
    });
  });

  resetBtn?.addEventListener("click", () => {
    currentOverrides = {
      is_fresh: Boolean(snap.order_fresh),
      is_rush: Boolean(snap.is_rush),
      other_fresh: Boolean(snap.other_fresh),
      free_ratio: Number(snap.free_ratio ?? 0.5),
      slack_min: Math.min(120, Math.max(5, Math.round(snap.slack_min ?? 45))),
    };
    syncControlLabels();
    void runLiveInference();
  });
}
