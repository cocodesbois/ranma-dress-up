// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import * as catalogModel from "../src/core/catalog-model";
import { createStore } from "../src/core/state-store";
import catalog from "../src/data/sprite-catalog";
import type { CategoryId, Look } from "../src/types";
import { createOutfitController } from "../src/ui/outfit-controller";
import { item } from "./fixtures";

const exclusions: Partial<Record<CategoryId, CategoryId[]>> = {
  bodysuits: ["tops", "pants", "dresses", "slips", "jumpsuits"],
  slips: ["bodysuits"],
  tops: ["bodysuits", "dresses"],
  pants: ["bodysuits", "dresses", "jumpsuits"],
  dresses: ["bodysuits", "pants", "tops", "jumpsuits"],
  jumpsuits: ["pants", "dresses", "bodysuits"],
  gloves: ["bracelets"],
  bracelets: ["gloves"],
};

function setup(
  activeCategory: CategoryId,
  initialCategory: CategoryId = "tops",
  activeCatalog = catalog,
  initialLook: Look = {},
) {
  const defaultOutfit: Look = Object.fromEntries(
    activeCatalog.categories.map(({ id }) => [id, null]),
  );
  defaultOutfit.hair = "existing-hair";
  defaultOutfit.tops = "existing-tops";
  Object.assign(defaultOutfit, initialLook);
  const appState = createStore({ defaultOutfit, initialActiveCategory: activeCategory });
  const canvasRenderer = {
    drawOutfit: vi.fn(),
    exportPreview: vi.fn(async () => null),
    resizePreview: vi.fn(),
    watchDevicePixelRatio: vi.fn(),
  };
  const statusController = { setStatusMessage: vi.fn(), setOutfitControlsDisabled: vi.fn() };
  const controller = createOutfitController({
    catalog: activeCatalog,
    catalogModel,
    outfitPresets: [],
    defaultOutfit,
    initialCategory,
    appState,
    canvasRenderer,
    statusController,
    imageLoader: {
      loadImage: vi.fn(async () => document.createElement("img")),
      getSprite: vi.fn(() => undefined),
      getMissingSourcesForPreset: vi.fn((): string[] => []),
      preloadAdjacentOutfits: vi.fn(),
      preloadAllOutfitsInBackground: vi.fn(),
    },
    onError: vi.fn(),
  });
  return {
    controller,
    appState,
    defaultOutfit,
    canvasRenderer,
    statusController,
  };
}

describe("manual selection exclusivity", () => {
  it.each(catalog.categories)("applies exactly the exclusions for $id", ({ id: category }) => {
    const { controller, appState, defaultOutfit, canvasRenderer, statusController } =
      setup(category);
    const selected = item(`selected-${category}`, category, "Selected item");
    controller.selectItem(selected);

    const expected: Look = { ...defaultOutfit, [category]: selected.id };
    for (const excluded of exclusions[category] ?? []) {
      expected[excluded] = null;
    }
    expect(appState.getOutfit()).toEqual(expected);
    expect(appState.getActiveCategory()).toBe(category);
    expect(appState.state.outfitSelectionRequest).toBe(1);
    expect(canvasRenderer.drawOutfit).toHaveBeenCalledOnce();
    expect(statusController.setStatusMessage).toHaveBeenCalledWith("Selected item selected.");
  });

  it("removes tops when selecting a dress, then replaces it with a bodysuit", () => {
    const { controller, appState } = setup("dresses");
    controller.selectItem(item("dress", "dresses", "Dress"));
    expect(appState.getOutfit()).toMatchObject({
      dresses: "dress",
      tops: null,
      pants: null,
      bodysuits: null,
    });
    appState.setCategoryLoadResult("bodysuits", 0, []);
    controller.selectItem(item("bodysuit", "bodysuits", "Bodysuit"));
    expect(appState.getOutfit()).toMatchObject({
      dresses: null,
      tops: null,
      pants: null,
      bodysuits: "bodysuit",
      hair: "existing-hair",
    });
  });

  it("removes only the active item without applying selection exclusions", () => {
    const { controller, appState, defaultOutfit, statusController } = setup("bodysuits");
    controller.removeActiveCategoryItem();
    expect(appState.getOutfit()).toEqual({ ...defaultOutfit, bodysuits: null });
    expect(appState.state.outfitSelectionRequest).toBe(1);
    expect(statusController.setStatusMessage).toHaveBeenCalledWith("Item removed.");
  });

  it("rejects manual changes that would violate a required category group", () => {
    const restrictedCatalog = {
      ...catalog,
      requiredCategoryGroups: [["tops"]],
    };
    const { controller, appState, defaultOutfit, statusController, canvasRenderer } = setup(
      "dresses",
      "tops",
      restrictedCatalog,
    );
    controller.selectItem(item("dress", "dresses", "Dress"));

    expect(appState.getOutfit()).toEqual(defaultOutfit);
    expect(canvasRenderer.drawOutfit).not.toHaveBeenCalled();
    expect(statusController.setStatusMessage).toHaveBeenCalledWith(
      'Cannot select Dress: At least one category in required group ("tops") must have a selected item.',
      { isError: true },
    );
  });

  it("allows an exclusion when another alternative still satisfies the required group", () => {
    const { controller, appState } = setup("dresses", "tops", catalog, {
      bras: "existing-bras",
    });
    controller.selectItem(item("dress", "dresses", "Dress"));
    expect(appState.getOutfit()).toMatchObject({
      dresses: "dress",
      tops: null,
      bras: "existing-bras",
    });
  });

  it("rejects removing a required category even if called outside the UI", () => {
    const { controller, appState, defaultOutfit, statusController } = setup("hair");
    controller.removeActiveCategoryItem();
    expect(appState.getOutfit()).toEqual(defaultOutfit);
    expect(statusController.setStatusMessage).toHaveBeenCalledWith(
      'Required category "hair" must have a selected item.',
      { isError: true },
    );
  });

  it("preserves a jumpsuit and its underlayers when adding or removing an apron", () => {
    const { controller, appState } = setup("jumpsuits", "tops", catalog, {
      bras: "existing-bras",
      slips: "existing-slips",
      tights: "existing-tights",
      aprons: "existing-aprons",
    });
    controller.selectItem(item("jumpsuit", "jumpsuits"));
    expect(appState.getOutfit()).toMatchObject({
      jumpsuits: "jumpsuit",
      tops: "existing-tops",
      slips: "existing-slips",
      tights: "existing-tights",
      bras: "existing-bras",
      aprons: "existing-aprons",
      pants: null,
      dresses: null,
      bodysuits: null,
    });
    appState.setCategoryLoadResult("aprons", 0, []);
    controller.selectItem(item("apron", "aprons"));
    const withApron = { ...appState.getOutfit() };
    expect(withApron.jumpsuits).toBe("jumpsuit");
    expect(withApron.aprons).toBe("apron");
    controller.removeActiveCategoryItem();
    expect(appState.getOutfit()).toEqual({ ...withApron, aprons: null });
  });

  it("restores the default look without applying manual selection exclusions", () => {
    const { controller, appState, defaultOutfit } = setup("bodysuits");
    controller.selectItem(item("bodysuit", "bodysuits", "Bodysuit"));
    controller.resetOutfit();
    expect(appState.getOutfit()).toEqual(defaultOutfit);
    expect(appState.getOutfit()).not.toBe(defaultOutfit);
    expect(appState.getActiveCategory()).toBe("tops");
    expect(appState.state.outfitSelectionRequest).toBe(2);
    expect(appState.state.categoryLoad).toMatchObject({
      categoryId: "tops",
      status: "ready",
    });
  });

  it("restores the configured initial category on Reset", () => {
    const { controller, appState } = setup("bodysuits", "hair");
    controller.resetOutfit();
    expect(appState.getActiveCategory()).toBe("hair");
    expect(appState.state.categoryLoad.categoryId).toBe("hair");
  });
});
