// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { createCanvasRenderer } from "../src/render/canvas-renderer";
import type { HairPosition } from "../src/types";
import { item, layer, manifest, placement as basePlacement } from "./fixtures";

const placement = { ...basePlacement, scale: 0.18 };

function createContext() {
  return {
    drawImage: vi.fn<CanvasRenderingContext2D["drawImage"]>(),
    clearRect: vi.fn<CanvasRenderingContext2D["clearRect"]>(),
    beginPath: vi.fn<CanvasRenderingContext2D["beginPath"]>(),
    ellipse: vi.fn<CanvasRenderingContext2D["ellipse"]>(),
    fill: vi.fn<CanvasRenderingContext2D["fill"]>(),
    setTransform: vi.fn<CanvasRenderingContext2D["setTransform"]>(),
  };
}

/**
 * Renderer whose offscreen canvases are recorded in `exports`. The visible preview is
 * deliberately a different size from any export.
 */
function setup({
  document: size = { width: 6643, height: 6507 },
  scale = 0.5,
  blob,
}: {
  document?: { width: number; height: number };
  scale?: number;
  blob?: Blob | null;
} = {}) {
  vi.unstubAllGlobals();
  const previewContext = createContext();
  const preview = document.createElement("canvas");
  preview.width = 390;
  preview.height = 382;
  // Only 2D operations used by the renderer are supplied by this test double.
  vi.spyOn(preview, "getContext").mockReturnValue(
    previewContext as unknown as CanvasRenderingContext2D,
  );
  const exports: Array<{
    width: number;
    height: number;
    context: ReturnType<typeof createContext>;
    getContext: () => ReturnType<typeof createContext>;
    toBlob: ReturnType<typeof vi.fn<(callback: BlobCallback, type?: string) => void>>;
  }> = [];
  const createElement = vi.fn(
    (): {
      width: number;
      height: number;
      context: ReturnType<typeof createContext>;
      getContext: () => ReturnType<typeof createContext> | null;
      toBlob: ReturnType<typeof vi.fn<(callback: BlobCallback, type?: string) => void>>;
    } => {
      const canvas = {
        width: 0,
        height: 0,
        context: createContext(),
        getContext() {
          return this.context;
        },
        toBlob: vi.fn((callback: BlobCallback, type?: string) =>
          callback(blob === undefined ? new Blob(["png"], { type }) : blob),
        ),
      };
      exports.push(canvas);
      return canvas;
    },
  );
  vi.stubGlobal("document", { createElement });

  const items = [
    { ...item("top-item", "tops"), source: "top.png", placement },
    {
      ...item("hair-item", "hair"),
      source: "hair.png",
      placement,
      hairPosition: "front" as HairPosition,
    },
  ];
  const scene = { base: "body", background: "background" };
  const renderer = createCanvasRenderer({
    preview,
    catalog: {
      backgrounds: [
        { id: "background", label: "Background", source: "background.png" },
        { id: "background2", label: "Background 2", source: "background2.png" },
      ],
      bases: [
        { ...layer("body"), source: "body.png", placement },
        { ...layer("body2"), source: "body2.png", placement },
      ],
      categories: [],
      outfits: [],
      items,
    },
    manifest: manifest(size.width, size.height, scale),
    composition: {
      layers: [
        { type: "base" },
        { type: "category", category: "tops" },
        { type: "category", category: "hair" },
      ],
      shadow: {
        x: 20,
        y: 40,
        radiusX: 10,
        radiusY: 4,
        fillStyle: "rgba(0, 0, 0, 0.1)",
      },
    },
    getSprite: (item) => ({
      image: { src: item.source } as HTMLImageElement,
      x: 0,
      y: 0,
      width: size.width,
      height: size.height,
      scale,
    }),
    getOutfit: () => ({ tops: "top-item", hair: "hair-item" }),
    getScene: () => scene,
    isPreviewReady: () => true,
  });
  return {
    renderer,
    preview,
    previewContext,
    exports,
    createElement,
    scene,
    setHairPosition: (position: HairPosition) => {
      items[1].hairPosition = position;
    },
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  for (const property of ["--document-ratio", "--document-aspect-ratio"]) {
    document.documentElement.style.removeProperty(property);
  }
});

describe("fixed-size export", () => {
  it("uses the selected scene in both preview and exported image", async () => {
    const { renderer, previewContext, exports, scene } = setup();
    scene.base = "body2";
    scene.background = "background2";
    renderer.drawOutfit();
    await renderer.exportPreview();
    for (const context of [previewContext, exports[0].context]) {
      expect(
        context.drawImage.mock.calls.slice(0, 2).map(([image]) => (image as HTMLImageElement).src),
      ).toEqual(["background2.png", "body2.png"]);
    }
  });

  it("does not redraw when a resize notification leaves the backing size unchanged", () => {
    const { renderer, preview, previewContext } = setup();
    vi.spyOn(preview, "getBoundingClientRect").mockReturnValue({
      width: 390,
      height: 382,
    } as DOMRect);

    renderer.resizePreview();
    renderer.resizePreview();

    expect(previewContext.clearRect).toHaveBeenCalledOnce();
    expect(previewContext.setTransform).toHaveBeenCalledOnce();
  });

  it("re-arms the density listener and removes the active listener on disposal", () => {
    const { renderer } = setup();
    const queries: Array<{
      addEventListener: ReturnType<typeof vi.fn>;
      removeEventListener: ReturnType<typeof vi.fn>;
      dispatch: () => void;
    }> = [];
    const previous = Object.getOwnPropertyDescriptor(window, "matchMedia");
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      value: vi.fn(() => {
        let listener: (() => void) | undefined;
        const query = {
          addEventListener: vi.fn((_type: string, callback: () => void) => {
            listener = callback;
          }),
          removeEventListener: vi.fn(() => {
            listener = undefined;
          }),
          dispatch: () => listener?.(),
        };
        queries.push(query);
        return query as unknown as MediaQueryList;
      }),
    });

    try {
      const dispose = renderer.watchDevicePixelRatio();
      expect(queries).toHaveLength(1);
      queries[0].dispatch();
      expect(queries).toHaveLength(2);
      dispose();
      expect(queries[1].removeEventListener).toHaveBeenCalledOnce();
      queries[1].dispatch();
      expect(queries).toHaveLength(2);
    } finally {
      if (previous) {
        Object.defineProperty(window, "matchMedia", previous);
      } else {
        Reflect.deleteProperty(window, "matchMedia");
      }
    }
  });

  it("uses a fixed width and the document aspect ratio, whatever the preview size", async () => {
    const { renderer, exports } = setup();
    await renderer.exportPreview();
    expect(exports).toHaveLength(1);
    expect(exports[0].width).toBe(2400);
    expect(exports[0].height).toBe(Math.round((2400 * 6507) / 6643));
  });

  it("honors a requested width", async () => {
    const { renderer, exports } = setup();
    await renderer.exportPreview(1000);
    expect(exports[0].width).toBe(1000);
  });

  it("never exceeds the decoded sprites' own resolution", async () => {
    const { renderer, exports, preview } = setup({
      document: { width: 1000, height: 500 },
      scale: 0.5,
    });
    await renderer.exportPreview();
    expect(exports[0].width).toBe(500);
    expect(exports[0].height).toBe(250);
    expect(preview.ownerDocument.documentElement.style.getPropertyValue("--document-ratio")).toBe(
      "2",
    );
    expect(
      preview.ownerDocument.documentElement.style.getPropertyValue("--document-aspect-ratio"),
    ).toBe("1000 / 500");
  });

  it("maps stage units onto the export canvas", async () => {
    const { renderer, exports } = setup();
    await renderer.exportPreview(2000);
    const { width, height, context } = exports[0];
    expect(context.setTransform).toHaveBeenCalledWith(
      width / (6643 * 0.18),
      0,
      0,
      height / (6507 * 0.18),
      0,
      0,
    );
  });

  it("paints the whole scene on the offscreen canvas and leaves the preview untouched", async () => {
    const { renderer, previewContext, exports } = setup();
    await renderer.exportPreview();
    const drawn = exports[0].context.drawImage.mock.calls.map(
      ([image]) => (image as HTMLImageElement).src,
    );
    expect(drawn).toEqual(["background.png", "body.png", "top.png", "hair.png"]);
    expect(exports[0].context.ellipse).toHaveBeenCalledOnce();
    expect(previewContext.drawImage).not.toHaveBeenCalled();
    expect(previewContext.setTransform).not.toHaveBeenCalled();
  });

  it("exports back-positioned hair between the body and outfit layers", async () => {
    const { renderer, exports, setHairPosition } = setup();
    setHairPosition("back");

    await renderer.exportPreview();

    const drawn = exports[0].context.drawImage.mock.calls.map(
      ([image]) => (image as HTMLImageElement).src,
    );
    expect(drawn).toEqual(["background.png", "body.png", "hair.png", "top.png"]);
  });

  it("uses the same scene composition for the preview and exported PNG", async () => {
    const { renderer, previewContext, exports } = setup();
    renderer.drawOutfit();
    const previewLayers = previewContext.drawImage.mock.calls.map(
      ([image]) => (image as HTMLImageElement).src,
    );

    await renderer.exportPreview();

    const exportLayers = exports[0].context.drawImage.mock.calls.map(
      ([image]) => (image as HTMLImageElement).src,
    );
    expect(exportLayers).toEqual(previewLayers);
    expect(exports[0].context.ellipse).toHaveBeenCalledOnce();
    expect(previewContext.ellipse).toHaveBeenCalledOnce();
  });

  it("resolves with the PNG blob, or null when the browser cannot encode it", async () => {
    const png = setup();
    const blob = await png.renderer.exportPreview();
    expect(blob).toBeInstanceOf(Blob);
    expect(blob?.type).toBe("image/png");
    expect(png.exports[0].toBlob).toHaveBeenCalledWith(expect.any(Function), "image/png");

    const failed = setup({ blob: null });
    await expect(failed.renderer.exportPreview()).resolves.toBeNull();
  });

  it("throws when a 2D context is unavailable", () => {
    const { renderer, exports, createElement } = setup();
    createElement.mockImplementationOnce(() => ({
      width: 0,
      height: 0,
      context: createContext(),
      getContext: () => null,
      toBlob: vi.fn(),
    }));
    expect(() => renderer.exportPreview()).toThrow("This browser cannot export the preview.");
    expect(exports).toHaveLength(0);
  });
});
