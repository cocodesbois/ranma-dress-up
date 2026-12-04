// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import { createCanvasRenderer } from "../src/render/canvas-renderer";
import project from "../src/data/project";
import projectConfig from "../src/data/project-config.json";
import type { CategoryId, HairPosition, Look, ProjectData } from "../src/types";
import { item, layer, manifest } from "./fixtures";

const expectedOrder: CategoryId[] = [
  "bras",
  "slips",
  "tights",
  "bodysuits",
  "pants",
  "tops",
  "gloves",
  "jumpsuits",
  "shoes",
  "dresses",
  "aprons",
  "hair",
  "hats",
  "glasses",
  "necklace",
  "bracelets",
  "accessories",
];

function setup() {
  const placement = { x: 0, y: 0, scale: 1, regX: 0, regY: 0 };
  const items = [...expectedOrder].reverse().map((category) => ({
    ...item(`${category}-item`, category),
    source: `${category}.png`,
    placement,
  }));
  const outfit: Look = Object.fromEntries(items.map((item) => [item.category, item.id]));
  const hair = items.find((entry) => entry.category === "hair")!;
  hair.hairPosition = "front" as HairPosition;
  const composition: ProjectData["composition"] = {
    layers: [
      { type: "base" as const },
      ...expectedOrder.map((category) => ({ type: "category" as const, category })),
    ],
    shadow: {
      x: 25,
      y: 180,
      radiusX: 20,
      radiusY: 4,
      fillStyle: "rgba(0, 0, 0, 0.1)",
    },
  };
  const context = {
    drawImage: vi.fn<CanvasRenderingContext2D["drawImage"]>(),
    clearRect: vi.fn<CanvasRenderingContext2D["clearRect"]>(),
    beginPath: vi.fn<CanvasRenderingContext2D["beginPath"]>(),
    ellipse: vi.fn<CanvasRenderingContext2D["ellipse"]>(),
    fill: vi.fn<CanvasRenderingContext2D["fill"]>(),
  };
  const preview = document.createElement("canvas");
  // Only the canvas operations exercised by this test are mocked.
  vi.spyOn(preview, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  const renderer = createCanvasRenderer({
    preview,
    catalog: {
      backgrounds: [{ id: "background", label: "Background", source: "background.png" }],
      bases: [{ ...layer("body"), source: "body.png", placement }],
      items,
      categories: [],
      outfits: [],
    },
    manifest: manifest(),
    composition,
    getSprite: (item) => ({
      image: { src: item.source } as HTMLImageElement,
      x: 0,
      y: 0,
      width: 100,
      height: 200,
      scale: 0.5,
    }),
    getOutfit: () => outfit,
    getScene: () => ({ base: "body", background: "background" }),
    isPreviewReady: () => true,
  });
  const drawnImages = () =>
    context.drawImage.mock.calls.map(([image]) => (image as HTMLImageElement).src);
  return {
    renderer,
    context,
    outfit,
    composition,
    drawnImages,
    setHairPosition: (position: HairPosition) => {
      hair.hairPosition = position;
    },
  };
}

describe("canvas layer order", () => {
  it.skipIf(projectConfig.identity.id !== "ranma-dress-up")(
    "uses the project JSON's original Ranma layer order",
    () => {
      expect(project.composition).toEqual(projectConfig.composition);
      expect(project.composition.layers).toEqual([
        { type: "base" },
        ...expectedOrder.map((category) => ({ type: "category", category })),
      ]);
    },
  );

  it("draws background, body and all layers in the fixed composition order", () => {
    const { renderer, context, drawnImages } = setup();
    renderer.drawOutfit();
    expect(drawnImages()).toEqual([
      "background.png",
      "body.png",
      ...expectedOrder.map((category) => `${category}.png`),
    ]);
    expect(context.clearRect).toHaveBeenCalledWith(0, 0, 100, 200);
    expect(context.drawImage.mock.invocationCallOrder[0]).toBeLessThan(
      context.fill.mock.invocationCallOrder[0],
    );
    expect(context.ellipse).toHaveBeenCalledWith(25, 180, 20, 4, 0, 0, Math.PI * 2);
    expect(context.fill.mock.invocationCallOrder[0]).toBeLessThan(
      context.drawImage.mock.invocationCallOrder[1],
    );
  });

  it("draws back-positioned hair after the body but before the outfit layers", () => {
    const { renderer, drawnImages, setHairPosition } = setup();
    setHairPosition("back");

    renderer.drawOutfit();

    expect(drawnImages()).toEqual([
      "background.png",
      "body.png",
      "hair.png",
      ...expectedOrder
        .filter((category) => category !== "hair")
        .map((category) => `${category}.png`),
    ]);
  });

  it("skips empty categories while keeping dresses above shoes and hair above dresses", () => {
    const { renderer, outfit, drawnImages } = setup();
    for (const category of expectedOrder) {
      if (!["shoes", "dresses", "hair"].includes(category)) {
        outfit[category] = null;
      }
    }
    renderer.drawOutfit();
    expect(drawnImages()).toEqual([
      "background.png",
      "body.png",
      "shoes.png",
      "dresses.png",
      "hair.png",
    ]);
  });

  it("reads the current look on every draw instead of retaining removed layers", () => {
    const { renderer, context, outfit, drawnImages } = setup();
    renderer.drawOutfit();
    context.drawImage.mockClear();
    for (const category of expectedOrder) {
      delete outfit[category];
    }
    renderer.drawOutfit();
    expect(drawnImages()).toEqual(["background.png", "body.png"]);
  });

  it("draws shoes over jumpsuits and an optional apron over both", () => {
    const { renderer, context, outfit, drawnImages } = setup();
    for (const category of expectedOrder) {
      if (!["jumpsuits", "shoes", "aprons", "hair"].includes(category)) {
        outfit[category] = null;
      }
    }
    renderer.drawOutfit();
    expect(drawnImages()).toEqual([
      "background.png",
      "body.png",
      "jumpsuits.png",
      "shoes.png",
      "aprons.png",
      "hair.png",
    ]);
    context.drawImage.mockClear();
    outfit.aprons = null;
    renderer.drawOutfit();
    expect(drawnImages()).toEqual([
      "background.png",
      "body.png",
      "jumpsuits.png",
      "shoes.png",
      "hair.png",
    ]);
  });

  it("draws categories before and after the base at their configured positions", () => {
    const { renderer, composition, drawnImages } = setup();
    composition.layers = [
      { type: "category", category: "bras" },
      { type: "base" },
      ...composition.layers.filter(
        (layer) => layer.type === "category" && layer.category !== "bras",
      ),
    ];

    renderer.drawOutfit();
    const images = drawnImages();
    expect(images[0]).toBe("background.png");
    expect(images[1]).toBe("bras.png");
    expect(images[2]).toBe("body.png");
    expect(images.slice(3)).toEqual(
      expectedOrder.filter((category) => category !== "bras").map((category) => `${category}.png`),
    );
  });

  it("omits the floor shadow when the project does not configure one", () => {
    const { renderer, context, composition } = setup();
    composition.shadow = undefined;

    renderer.drawOutfit();

    expect(context.ellipse).not.toHaveBeenCalled();
  });

  it("reports an unknown selected item instead of silently omitting its layer", () => {
    const { renderer, outfit } = setup();
    outfit.hair = "missing-hair";
    expect(() => renderer.drawOutfit()).toThrow("Unknown outfit item: missing-hair.");
  });
});
