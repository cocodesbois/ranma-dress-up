/**
 * Composes document-aligned layers, resizes the preview for device density and exports a
 * fixed-size PNG.
 * Depends on injected catalog, manifest, decoded sprites and state getters,
 * plus browser canvas/media APIs; exports createCanvasRenderer.
 * @module render/canvas-renderer
 */
import type {
  Catalog,
  CategoryId,
  Layer,
  Look,
  ProjectData,
  Sprite,
  SpriteManifest,
} from "../types";

/**
 * Configure the canvas geometry and fixed layer order without loading images.
 * @throws If a 2D context is unavailable.
 */
export function createCanvasRenderer({
  preview,
  catalog,
  manifest,
  composition,
  getSprite,
  getOutfit,
  getScene,
  isPreviewReady,
}: {
  preview: HTMLCanvasElement;
  catalog: Catalog;
  manifest: SpriteManifest;
  composition: ProjectData["composition"];
  getSprite: (item: { source: string }) => Sprite | undefined;
  getOutfit: () => Readonly<Look>;
  getScene: () => Readonly<{ base: string; background: string }>;
  isPreviewReady: () => boolean;
}) {
  // Width in pixels of the image saved by the download button, whatever the screen.
  const exportWidth = 2400;
  const context = preview.getContext("2d");
  if (!context) {
    throw new Error("This browser does not support the canvas preview.");
  }
  const previewContext: CanvasRenderingContext2D = context;

  // The preview shows the whole Photoshop document: the background is drawn in full and
  // every sprite keeps its position on it. Drawing units are `placement.scale` times the
  // document pixels, with the document's top-left corner at (0, 0).
  const documentWidth = manifest.document.width;
  const documentHeight = manifest.document.height;
  // The responsive layout uses the same manifest geometry as the canvas.
  const rootStyle = preview.ownerDocument.documentElement.style;
  rootStyle.setProperty("--document-ratio", String(documentWidth / documentHeight));
  rootStyle.setProperty("--document-aspect-ratio", `${documentWidth} / ${documentHeight}`);
  const defaultBase = catalog.bases[0];
  if (!defaultBase) throw new Error("The catalog must contain at least one body.");
  const stageScale = defaultBase.placement.scale;
  const previewWidth = documentWidth * stageScale;
  const previewHeight = documentHeight * stageScale;
  const originX = defaultBase.placement.x - defaultBase.placement.regX * stageScale;
  const originY = defaultBase.placement.y - defaultBase.placement.regY * stageScale;
  const itemsById = new Map(catalog.items.map((item) => [item.id, item]));
  let lastPreviewSize: { width: number; height: number; pixelRatio: number } | undefined;
  let watchingDevicePixelRatio = false;
  let watchedMediaQuery: MediaQueryList | undefined;
  let devicePixelRatioListener: (() => void) | undefined;

  function requireSprite(item: { source: string }): Sprite {
    const sprite = getSprite(item);
    if (!sprite) {
      throw new Error(`Image is not loaded: ${item.source}`);
    }
    return sprite;
  }

  function drawItem(context: CanvasRenderingContext2D, item: Layer) {
    const sprite = requireSprite(item);
    const { x, y, scale, regX, regY } = item.placement;
    const left = x - regX * scale + sprite.x * scale - originX;
    const top = y - regY * scale + sprite.y * scale - originY;

    context.drawImage(sprite.image, left, top, sprite.width * scale, sprite.height * scale);
  }

  function drawBackground(context: CanvasRenderingContext2D) {
    const id = getScene().background;
    const background = catalog.backgrounds.find((entry) => entry.id === id);
    if (!background) throw new Error(`Unknown background: ${id}.`);
    context.drawImage(requireSprite(background).image, 0, 0, previewWidth, previewHeight);
  }

  function drawCategory(
    context: CanvasRenderingContext2D,
    outfit: Readonly<Look>,
    category: CategoryId,
  ) {
    const selectedId = outfit[category];
    if (!selectedId) {
      return;
    }

    const item = itemsById.get(selectedId);
    if (!item) {
      throw new Error(`Unknown outfit item: ${selectedId}.`);
    }

    drawItem(context, item);
  }

  /**
   * Paint background, optional floor shadow and project-ordered layers in stage
   * units: the caller sets the context transform.
   * @throws If a selected item is unknown or its image is not loaded.
   */
  function paintOutfit(context: CanvasRenderingContext2D) {
    // High quality filtering avoids aliasing when the sprites are scaled down to the screen.
    context.imageSmoothingQuality = "high";
    context.clearRect(0, 0, previewWidth, previewHeight);
    drawBackground(context);

    const shadow = composition.shadow;
    if (shadow) {
      context.fillStyle = shadow.fillStyle;
      context.beginPath();
      context.ellipse(
        shadow.x * stageScale,
        shadow.y * stageScale,
        shadow.radiusX * stageScale,
        shadow.radiusY * stageScale,
        0,
        0,
        Math.PI * 2,
      );
      context.fill();
    }
    const outfit = getOutfit();
    const hairId = outfit.hair;
    const hair = hairId ? itemsById.get(hairId) : undefined;
    if (hairId && !hair) {
      throw new Error(`Unknown outfit item: ${hairId}.`);
    }
    const hairPosition = hair?.hairPosition ?? "back";
    for (const layer of composition.layers) {
      if (layer.type === "base") {
        const id = getScene().base;
        const base = catalog.bases.find((entry) => entry.id === id);
        if (!base) throw new Error(`Unknown body: ${id}.`);
        drawItem(context, base);
        if (hairPosition === "back") {
          drawCategory(context, outfit, "hair");
        }
        continue;
      }
      if (layer.category === "hair" && hairPosition === "back") {
        continue;
      }
      drawCategory(context, outfit, layer.category);
    }
  }

  /**
   * Draw the current look on the visible preview.
   * @throws If a selected item is unknown or its image is not loaded.
   */
  function drawOutfit() {
    paintOutfit(previewContext);
  }

  /**
   * Render the current look on an offscreen canvas of fixed size, independent of the window
   * and pixel ratio. The width never exceeds the decoded sprites' own resolution.
   * @param width - Output width in pixels; defaults to 2400.
   * @returns PNG data, or null if the browser could not encode it.
   * @throws If a 2D context is unavailable or an image is not loaded.
   */
  function exportPreview(width = exportWidth) {
    const canvas = document.createElement("canvas");
    canvas.width = Math.min(width, Math.round(documentWidth * manifest.settings.scale));
    canvas.height = Math.round((canvas.width * documentHeight) / documentWidth);

    const context = canvas.getContext("2d");
    if (!context) {
      throw new Error("This browser cannot export the preview.");
    }

    context.setTransform(canvas.width / previewWidth, 0, 0, canvas.height / previewHeight, 0, 0);
    paintOutfit(context);
    return new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  }

  /** Fit the backing canvas to its CSS bounds and redraw only after startup. */
  function resizePreview() {
    const bounds = preview.getBoundingClientRect();
    if (!bounds.width || !bounds.height) {
      return;
    }

    const pixelRatio = window.devicePixelRatio || 1;
    const width = Math.max(1, Math.round(bounds.width * pixelRatio));
    const height = Math.max(1, Math.round(bounds.height * pixelRatio));
    if (
      lastPreviewSize?.width === width &&
      lastPreviewSize.height === height &&
      lastPreviewSize.pixelRatio === pixelRatio
    ) {
      return;
    }

    lastPreviewSize = { width, height, pixelRatio };
    if (preview.width !== width || preview.height !== height) {
      preview.width = width;
      preview.height = height;
    }

    previewContext.setTransform(width / previewWidth, 0, 0, height / previewHeight, 0, 0);
    if (isPreviewReady()) {
      drawOutfit();
    }
  }

  /** Re-arm a one-shot resolution listener and return a disposer for the active chain. */
  function watchDevicePixelRatio() {
    if (watchingDevicePixelRatio) {
      return stopWatchingDevicePixelRatio;
    }

    watchingDevicePixelRatio = true;
    armDevicePixelRatioListener();
    return stopWatchingDevicePixelRatio;
  }

  function armDevicePixelRatioListener() {
    if (!watchingDevicePixelRatio) return;
    watchedMediaQuery = window.matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`);
    const listener = () => {
      watchedMediaQuery?.removeEventListener("change", listener);
      watchedMediaQuery = undefined;
      devicePixelRatioListener = undefined;
      if (!watchingDevicePixelRatio) return;
      resizePreview();
      armDevicePixelRatioListener();
    };
    devicePixelRatioListener = listener;
    watchedMediaQuery.addEventListener("change", listener, { once: true });
  }

  function stopWatchingDevicePixelRatio() {
    watchingDevicePixelRatio = false;
    if (watchedMediaQuery && devicePixelRatioListener) {
      watchedMediaQuery.removeEventListener("change", devicePixelRatioListener);
    }
    watchedMediaQuery = undefined;
    devicePixelRatioListener = undefined;
  }

  return {
    drawOutfit,
    exportPreview,
    resizePreview,
    watchDevicePixelRatio,
  };
}
