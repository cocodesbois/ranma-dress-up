// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import * as catalogModel from "../src/core/catalog-model";
import { createStore } from "../src/core/state-store";
import { createPreviewFactory } from "../src/render/create-preview";
import { createStatusController } from "../src/ui/status-controller";
import type { ProjectData } from "../src/types";
import { item, layer, manifest } from "./fixtures";

describe("preview construction", () => {
  it("follows the selected hair item across presets, manual changes, removal and Reset", async () => {
    const top = item("top001", "tops");
    const hair = item("hair001", "hair");
    const frontHair = { ...item("hair002", "hair"), hairPosition: "front" as const };
    const project: ProjectData = {
      catalog: {
        backgrounds: [{ id: "background", label: "Background", source: "background.png" }],
        bases: [layer("body")],
        categories: [
          { id: "tops", label: "Tops" },
          { id: "hair", label: "Hair" },
        ],
        items: [top, hair, frontHair],
        outfits: [
          { id: "001", label: "Back", items: { tops: top.id, hair: hair.id } },
          {
            id: "002",
            label: "Front",
            items: { tops: top.id, hair: frontHair.id },
          },
        ],
      },
      defaults: { preferredPresetId: "001", initialCategory: "tops" },
      composition: {
        layers: [
          { type: "base" },
          { type: "category", category: "tops" },
          { type: "category", category: "hair" },
        ],
      },
    };
    const presets = catalogModel.createOutfitPresets(project.catalog);
    const { defaultOutfit, initialCategory } = catalogModel.resolveProjectDefaults(
      project,
      presets,
    );
    const appState = createStore({
      defaultOutfit,
      initialActiveCategory: initialCategory,
    });
    const preview = document.createElement("canvas");
    const context = { clearRect: vi.fn(), drawImage: vi.fn() };
    vi.spyOn(preview, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
    const imageLoader = {
      loadImage: vi.fn(async () => document.createElement("img")),
      getSprite: vi.fn(() => undefined),
      getMissingSourcesForPreset: vi.fn((): string[] => []),
      preloadAdjacentOutfits: vi.fn(),
      preloadAllOutfitsInBackground: vi.fn(),
    };
    const createPreview = createPreviewFactory({
      catalog: project.catalog,
      manifest: manifest(),
      composition: project.composition,
      outfitPresets: presets,
      defaultOutfit,
      initialCategory,
      appState,
      statusController: createStatusController(appState),
      imageLoader,
      getSprite: ({ source }) => ({
        image: { src: source } as HTMLImageElement,
        x: 0,
        y: 0,
        width: 100,
        height: 200,
        scale: 1,
      }),
      onError: vi.fn(),
    });
    const { controller } = createPreview(preview);
    const drawnSources = () =>
      context.drawImage.mock.calls.map(([image]) => (image as HTMLImageElement).src);

    await controller.startApp();
    expect(drawnSources()).toEqual([
      project.catalog.backgrounds[0].source,
      project.catalog.bases[0].source,
      hair.source,
      top.source,
    ]);

    context.drawImage.mockClear();
    controller.selectOutfitById("002");
    expect(drawnSources()).toEqual([
      project.catalog.backgrounds[0].source,
      project.catalog.bases[0].source,
      top.source,
      frontHair.source,
    ]);

    context.drawImage.mockClear();
    controller.selectCategory({ id: "hair", label: "Hair" });
    controller.selectItem(hair);
    expect(drawnSources()).toEqual([
      project.catalog.backgrounds[0].source,
      project.catalog.bases[0].source,
      hair.source,
      top.source,
    ]);

    context.drawImage.mockClear();
    controller.selectItem(frontHair);
    expect(drawnSources()).toEqual([
      project.catalog.backgrounds[0].source,
      project.catalog.bases[0].source,
      top.source,
      frontHair.source,
    ]);

    context.drawImage.mockClear();
    controller.removeActiveCategoryItem();
    expect(drawnSources()).toEqual([
      project.catalog.backgrounds[0].source,
      project.catalog.bases[0].source,
      top.source,
    ]);

    context.drawImage.mockClear();
    controller.resetOutfit();
    expect(drawnSources()).toEqual([
      project.catalog.backgrounds[0].source,
      project.catalog.bases[0].source,
      hair.source,
      top.source,
    ]);
  });

  it("connects controller selections to the shared store and canvas renderer", () => {
    const top = item("top", "tops");
    const catalog = {
      backgrounds: [{ id: "background", label: "Background", source: "background.png" }],
      bases: [layer("body")],
      categories: [{ id: "tops" as const, label: "Tops" }],
      items: [top],
      outfits: [],
    };
    const appState = createStore({ defaultOutfit: {}, initialActiveCategory: "tops" });
    const preview = document.createElement("canvas");
    const context = {
      clearRect: vi.fn(),
      drawImage: vi.fn(),
      beginPath: vi.fn(),
      ellipse: vi.fn(),
      fill: vi.fn(),
    };
    vi.spyOn(preview, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
    const imageLoader = {
      loadImage: vi.fn(async () => document.createElement("img")),
      getSprite: vi.fn(() => undefined),
      getMissingSourcesForPreset: vi.fn((): string[] => []),
      preloadAdjacentOutfits: vi.fn(),
      preloadAllOutfitsInBackground: vi.fn(),
    };
    const getSprite = vi.fn((_entry: { source: string }) => ({
      image: document.createElement("img"),
      x: 0,
      y: 0,
      width: 100,
      height: 200,
      scale: 1,
    }));
    const createPreview = createPreviewFactory({
      catalog,
      manifest: manifest(),
      composition: {
        layers: [{ type: "base" }, { type: "category", category: "tops" }],
      },
      outfitPresets: [],
      defaultOutfit: {},
      initialCategory: "tops",
      appState,
      statusController: createStatusController(appState),
      imageLoader,
      getSprite,
      onError: vi.fn(),
    });
    const { controller } = createPreview(preview);

    controller.selectItem(top);

    expect(appState.getOutfit().tops).toBe("top");
    expect(getSprite.mock.calls.map(([entry]) => entry.source)).toEqual([
      "background.png",
      "body.png",
      "top.png",
    ]);
    expect(context.drawImage).toHaveBeenCalledTimes(3);
    expect(appState.state.status.text).toBe("top selected.");
  });
});
