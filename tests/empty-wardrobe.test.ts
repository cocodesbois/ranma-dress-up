// @vitest-environment jsdom
import { createApp } from "vue";
import { describe, expect, it, vi } from "vitest";
import * as catalogModel from "../src/core/catalog-model";
import { createStore } from "../src/core/state-store";
import { createPreview } from "../src/render/create-preview";
import WardrobePanel from "../src/ui/wardrobe-panel.vue";
import type { ProjectData } from "../src/types";
import { layer, manifest } from "./fixtures";

function emptyProject(): ProjectData {
  return {
    catalog: {
      background: { source: "background.png" },
      base: { ...layer("body"), source: "body.png" },
      categories: [],
      items: [],
      outfits: [],
    },
    defaults: { initialCategory: null, preferredPresetId: null },
    composition: { layers: [{ type: "base" }] },
  };
}

describe("body-only project", () => {
  it("requires explicit empty defaults and retains strict nonempty defaults", () => {
    const project = emptyProject();
    const presets = catalogModel.createOutfitPresets(project.catalog);
    expect(catalogModel.resolveProjectDefaults(project, presets)).toEqual({
      defaultOutfit: {},
      defaultHairPosition: "front",
      initialCategory: null,
    });
    project.defaults.initialCategory = "missing";
    expect(() => catalogModel.resolveProjectDefaults(project, presets)).toThrow(
      'Project initial category "missing" is not present',
    );
    project.catalog.categories = [{ id: "tops", label: "Tops" }];
    project.composition.layers.push({ type: "category", category: "tops" });
    project.defaults.initialCategory = null;
    expect(() => catalogModel.resolveProjectDefaults(project, presets)).toThrow(
      'Project initial category "null" is not present',
    );
    project.defaults.initialCategory = "tops";
    expect(catalogModel.resolveProjectDefaults(project, presets)).toEqual({
      defaultOutfit: {},
      defaultHairPosition: "front",
      initialCategory: "tops",
    });
    expect(
      catalogModel.resolveProjectDefaults(project, [
        { id: "001", label: "One", items: [], look: {}, hairPosition: "front" },
      ]),
    ).toEqual({
      defaultOutfit: {},
      defaultHairPosition: "front",
      initialCategory: "tops",
    });
  });

  it("loads and draws the scene, presents no selection controls, and resets", async () => {
    const project = emptyProject();
    const presets = catalogModel.createOutfitPresets(project.catalog);
    const { defaultOutfit, defaultHairPosition, initialCategory } =
      catalogModel.resolveProjectDefaults(project, presets);
    const store = createStore({
      defaultOutfit,
      defaultHairPosition,
      initialActiveCategory: initialCategory,
    });
    const canvas = document.createElement("canvas");
    const context = { drawImage: vi.fn(), clearRect: vi.fn() };
    vi.spyOn(canvas, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
    const loaded = new Set<string>();
    const imageLoader = {
      loadImage: vi.fn(async (source: string) => {
        loaded.add(source);
        return document.createElement("img");
      }),
      getSprite: vi.fn(),
      getMissingSourcesForPreset: vi.fn((): string[] => []),
      preloadAdjacentOutfits: vi.fn(),
      preloadAllOutfitsInBackground: vi.fn(),
    };
    const statusController = {
      setStatusMessage: vi.fn(),
      setOutfitControlsDisabled: vi.fn(),
    };
    const onError = vi.fn();
    const { controller } = createPreview({
      preview: canvas,
      catalog: project.catalog,
      manifest: manifest(),
      composition: project.composition,
      outfitPresets: presets,
      defaultOutfit,
      defaultHairPosition,
      initialCategory,
      appState: store,
      statusController,
      imageLoader,
      getSprite: ({ source }) =>
        loaded.has(source)
          ? { image: document.createElement("img"), x: 0, y: 0, width: 100, height: 200, scale: 1 }
          : undefined,
      onError,
    });
    await controller.startApp();
    expect([...loaded]).toEqual(["background.png", "body.png"]);
    expect(context.drawImage).toHaveBeenCalledTimes(2);
    expect(store.state.previewReady).toBe(true);
    expect(store.state.activeCategory).toBeNull();

    const container = document.createElement("div");
    document.body.append(container);
    const mobileWardrobe = Object.assign(new EventTarget(), { matches: false }) as MediaQueryList;
    const app = createApp(WardrobePanel, {
      catalog: project.catalog,
      presets,
      store,
      mobileWardrobe,
      getSprite: () => undefined,
    });
    app.mount(container);
    expect(container.querySelector(".category-tab, .item-card")).toBeNull();
    expect(container.textContent).toContain("No wardrobe categories are available.");
    for (const selector of ["#outfit-previous", "#outfit-select", "#outfit-next"]) {
      expect(container.querySelector<HTMLButtonElement>(selector)?.disabled).toBe(true);
    }

    controller.selectAdjacentOutfit(1);
    controller.resetOutfit();
    expect(store.state.outfit).toEqual({});
    expect(store.state.activeCategory).toBeNull();
    expect(context.drawImage).toHaveBeenCalledTimes(4);
    expect(onError).not.toHaveBeenCalled();
    app.unmount();
    container.remove();
  });
});
