const ICON_DIRECTORY = "icons/";

export const Icon = Object.freeze({
  DriverIdle: { file: "driver-idle.svg", size: 24 },
  Truck: { file: "truck.svg", size: 14 },
  OrderFresh: { file: "order-fresh.svg", size: 20 },
  OrderShelfStable: { file: "order-shelf-stable.svg", size: 20 },
  OrderDelivered: { file: "order-delivered.svg", size: 20 },
  OrderSpoiled: { file: "order-spoiled.svg", size: 20 },
  OrderSpoiledShelfStable: { file: "order-spoiled-shelf-stable.svg", size: 20 },
  Held: { file: "held.svg", size: 12 },
});

const iconImages = new Map();
const spriteCache = new Map();

export function buildIconUrl(file) {
  return `${ICON_DIRECTORY}${file}`;
}

export async function preloadIcons() {
  await Promise.all(Object.values(Icon).map(loadIconImage));
}

async function loadIconImage(icon) {
  const image = new Image();
  image.src = buildIconUrl(icon.file);
  try {
    await image.decode();
  } catch (error) {
    throw new Error(`Couldn't load the map icon ${icon.file}.`, { cause: error });
  }
  iconImages.set(icon.file, image);
}

export function drawIcon(ctx, { icon, center: [x, y], opacity = 1 }) {
  const transform = ctx.getTransform();
  const sprite = getSprite(icon, transform.a);
  if (!sprite) return;
  const left = Math.round(x * transform.a + transform.e - sprite.width / 2);
  const top = Math.round(y * transform.d + transform.f - sprite.height / 2);
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.globalAlpha *= opacity;
  ctx.drawImage(sprite, left, top);
  ctx.restore();
}

function getSprite(icon, pixelRatio) {
  const pixelSize = Math.round(icon.size * pixelRatio);
  const cacheKey = `${icon.file}@${pixelSize}`;
  if (!spriteCache.has(cacheKey)) {
    const image = iconImages.get(icon.file);
    if (!image) return null;
    spriteCache.set(cacheKey, renderSprite(image, pixelSize));
  }
  return spriteCache.get(cacheKey);
}

function renderSprite(image, pixelSize) {
  const sprite = document.createElement("canvas");
  sprite.width = pixelSize;
  sprite.height = pixelSize;
  sprite.getContext("2d").drawImage(image, 0, 0, pixelSize, pixelSize);
  return sprite;
}
