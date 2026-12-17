import { ThemeMode, appState } from "./state.js";
import { getMapPalette } from "./palette.js";

const TILE_SIZE = 256;
const MAX_TILE_ZOOM = 18;
const MAP_PADDING = 28;
const TILE_SEAM_OVERLAP_PX = 0.5;
export const MAP_BACKGROUND_COLOR = "#eef1ef";
export const TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors';

const tileCache = new Map();

export function measureWorldBounds(bounds) {
  const [westX, northY] = toWorldPixels({
    lat: bounds.maxLat,
    lon: bounds.minLon,
  });
  const [eastX, southY] = toWorldPixels({
    lat: bounds.minLat,
    lon: bounds.maxLon,
  });
  return { westX, eastX, northY, southY };
}

export function fitMapView(bounds, size) {
  const { westX, eastX, northY, southY } = measureWorldBounds(bounds);
  const scale = Math.min(
    (size.w - 2 * MAP_PADDING) / Math.max(eastX - westX, Number.EPSILON),
    (size.h - 2 * MAP_PADDING) / Math.max(southY - northY, Number.EPSILON),
  );
  return {
    scale,
    centerX: (westX + eastX) / 2,
    centerY: (northY + southY) / 2,
    w: size.w,
    h: size.h,
  };
}

export function toWorldPixels(point) {
  const sinLat = Math.sin((point.lat * Math.PI) / 180);
  return [
    ((point.lon + 180) / 360) * TILE_SIZE,
    (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI)) * TILE_SIZE,
  ];
}

export function projectToScreen(view, point) {
  const [worldX, worldY] = toWorldPixels(point);
  return [
    view.w / 2 + (worldX - view.centerX) * view.scale,
    view.h / 2 + (worldY - view.centerY) * view.scale,
  ];
}

export function drawMapBackground(ctx, view) {
  const theme = appState.theme;
  const palette = getMapPalette(theme);
  ctx.fillStyle = palette.MapBackground;
  ctx.fillRect(0, 0, view.w, view.h);
  drawBasemap(ctx, view, theme);
  ctx.fillStyle = palette.MapWash;
  ctx.fillRect(0, 0, view.w, view.h);
}

function drawBasemap(ctx, view, theme) {
  const zoom = Math.max(
    0,
    Math.min(MAX_TILE_ZOOM, Math.round(Math.log2(view.scale))),
  );
  const tileCount = 2 ** zoom;
  const tileScreenSize = (TILE_SIZE * view.scale) / tileCount;
  const worldOriginX = view.w / 2 - view.centerX * view.scale;
  const worldOriginY = view.h / 2 - view.centerY * view.scale;

  const firstColumn = Math.floor(-worldOriginX / tileScreenSize);
  const lastColumn = Math.floor((view.w - worldOriginX) / tileScreenSize);
  const firstRow = Math.max(0, Math.floor(-worldOriginY / tileScreenSize));
  const lastRow = Math.min(
    tileCount - 1,
    Math.floor((view.h - worldOriginY) / tileScreenSize),
  );

  for (let row = firstRow; row <= lastRow; row++) {
    for (let column = firstColumn; column <= lastColumn; column++) {
      const wrappedColumn = ((column % tileCount) + tileCount) % tileCount;
      const tile = loadTile({ zoom, x: wrappedColumn, y: row });
      const tonedImage = getTonedTile(tile, theme);
      if (tonedImage) {
        const size = tileScreenSize + TILE_SEAM_OVERLAP_PX;
        ctx.drawImage(
          tonedImage,
          worldOriginX + column * tileScreenSize,
          worldOriginY + row * tileScreenSize,
          size,
          size,
        );
      }
    }
  }
}

function loadTile(coordinate) {
  const url = buildTileUrl(coordinate);
  if (!tileCache.has(url)) tileCache.set(url, requestTile(url));
  return tileCache.get(url);
}

function requestTile(url) {
  const tile = { rawImage: null, toned: { [ThemeMode.Light]: null, [ThemeMode.Dark]: null } };
  const image = new Image();
  image.addEventListener(
    "load",
    () => {
      tile.rawImage = image;
    },
    { once: true },
  );
  image.src = url;
  return tile;
}

function getTonedTile(tile, theme) {
  if (!tile.rawImage) return null;
  if (!tile.toned[theme]) {
    tile.toned[theme] = toneTile(tile.rawImage, getMapPalette(theme).TileFilter);
  }
  return tile.toned[theme];
}

function toneTile(image, filter) {
  const canvas = document.createElement("canvas");
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const toneContext = canvas.getContext("2d");
  toneContext.filter = filter;
  toneContext.drawImage(image, 0, 0);
  return canvas;
}

function buildTileUrl({ zoom, x, y }) {
  return `/tiles/${zoom}/${x}/${y}.png`;
}
