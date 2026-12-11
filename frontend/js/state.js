export const DAY_START_MINUTES = 480;
export const DAY_END_MINUTES = 1080;

export const EntityKind = Object.freeze({ Order: "order", Driver: "driver" });
export const MapSide = Object.freeze({ Policy: "left", Baseline: "right" });

export const appState = {
  selectedData: null,
  baselineData: null,
  sharedBounds: null,
  simTime: DAY_START_MINUTES,
  isPlaying: true,
  showSpoiled: true,
  hoverHitboxes: { [MapSide.Policy]: [], [MapSide.Baseline]: [] },
  pointer: null,
  mapHoveredEntity: null,
  listHoveredEntity: null,
  selectedEntity: null,
};

export function isSameEntity(first, second) {
  return Boolean(first && second) && first.kind === second.kind && first.id === second.id;
}

export function getHighlightedEntity() {
  return appState.mapHoveredEntity ?? appState.listHoveredEntity ?? appState.selectedEntity;
}
