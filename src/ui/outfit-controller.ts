/**
 * Coordinates look changes, exclusivity, async asset loads and UI redraws.
 * Depends on the catalog model, store, image loader, renderer, status UI and
 * reactive presentation state; exports createOutfitController.
 * @module ui/outfit-controller
 */
import type { Catalog, Category, CategoryId, Item, Look, OutfitPreset } from "../types";
import type { Store } from "../core/state-store";
import type * as CatalogModel from "../core/catalog-model";
import type { createStatusController } from "./status-controller";
import type { createImageLoader } from "../render/image-loader";
import type { createCanvasRenderer } from "../render/canvas-renderer";

/** Connect state and presentation without binding browser events. */
export function createOutfitController({
  catalog,
  catalogModel,
  outfitPresets,
  defaultOutfit,
  initialCategory,
  appState,
  statusController,
  imageLoader,
  canvasRenderer,
  onError,
}: {
  catalog: Catalog;
  catalogModel: typeof CatalogModel;
  outfitPresets: OutfitPreset[];
  defaultOutfit: Look;
  initialCategory: CategoryId | null;
  appState: Store;
  statusController: ReturnType<typeof createStatusController>;
  imageLoader: ReturnType<typeof createImageLoader>;
  canvasRenderer: ReturnType<typeof createCanvasRenderer>;
  onError: (error: unknown) => void;
}) {
  const defaultBase = catalog.bases[0];
  const defaultBackground = catalog.backgrounds[0];
  if (!defaultBase || !defaultBackground) {
    throw new Error("The catalog must contain at least one body and one background.");
  }
  for (const [kind, entries] of [
    ["body", catalog.bases],
    ["background", catalog.backgrounds],
  ] as const) {
    const ids = new Set<string>();
    for (const entry of entries) {
      if (!entry.id || ids.has(entry.id)) {
        throw new Error(`Missing or duplicate ${kind} ID: ${entry.id}.`);
      }
      ids.add(entry.id);
    }
  }
  const sceneRequests = { base: 0, background: 0 };
  appState.setSceneItem("base", defaultBase.id);
  appState.setSceneItem("background", defaultBackground.id);

  /** Load a scene variant before selecting it; ignore superseded requests. */
  async function selectSceneItem(kind: "base" | "background", id: string) {
    const entries = kind === "base" ? catalog.bases : catalog.backgrounds;
    const entry = entries.find((candidate) => candidate.id === id);
    if (!entry) {
      onError(new Error(`Unknown ${kind === "base" ? "body" : "background"}: ${id}.`));
      return;
    }
    const request = ++sceneRequests[kind];
    if (appState.state.scene[kind] === id) {
      statusController.setStatusMessage(`${entry.label} selected.`);
      return;
    }
    statusController.setStatusMessage(`Loading ${entry.label}...`, { loading: true });
    try {
      await imageLoader.loadImage(entry.source);
      if (request !== sceneRequests[kind]) return;
      appState.setSceneItem(kind, id);
      canvasRenderer.drawOutfit();
      statusController.setStatusMessage(`${entry.label} selected.`);
    } catch (error) {
      if (request === sceneRequests[kind]) onError(error);
    }
  }

  /** Select a loaded item while preserving required categories and clearing exclusions. */
  function selectItem(item: Item) {
    const category = appState.getActiveCategory();
    if (category === null || item.category !== category) {
      throw new Error("Cannot select an item without its active category.");
    }
    const nextOutfit = { ...appState.getOutfit() };
    for (const excluded of catalogModel.getExcludedCategories(catalog, category)) {
      nextOutfit[excluded] = null;
    }
    nextOutfit[category] = item.id;
    const requirementErrors = catalogModel.getLookRequirementErrors(catalog, nextOutfit);
    if (requirementErrors.length) {
      statusController.setStatusMessage(`Cannot select ${item.label}: ${requirementErrors[0]}`, {
        isError: true,
      });
      return;
    }

    appState.nextOutfitSelectionRequest();
    appState.setPendingPreset(null);
    appState.setOutfit(nextOutfit);
    canvasRenderer.drawOutfit();
    statusController.setStatusMessage(`${item.label} selected.`);
  }

  /** Clear the active category only when configured requirements remain satisfied. */
  function removeActiveCategoryItem() {
    const category = appState.getActiveCategory();
    if (category === null) {
      throw new Error("Cannot remove an item without an active category.");
    }
    const nextOutfit = { ...appState.getOutfit(), [category]: null };
    const requirementErrors = catalogModel.getLookRequirementErrors(catalog, nextOutfit);
    if (requirementErrors.length) {
      statusController.setStatusMessage(requirementErrors[0], { isError: true });
      return;
    }

    appState.nextOutfitSelectionRequest();
    appState.setPendingPreset(null);
    appState.setOutfit(nextOutfit);
    canvasRenderer.drawOutfit();
    statusController.setStatusMessage("Item removed.");
  }

  /**
   * Log every rejected result of Promise.allSettled.
   * @returns How many loads failed.
   */
  function logRejections(results: PromiseSettledResult<unknown>[]) {
    const failures = results.filter((result) => result.status === "rejected");
    for (const failure of failures) {
      console.error(failure.reason);
    }
    return failures.length;
  }

  /** Snapshot decoded item IDs without placing sprites or images in reactive state. */
  function getAvailableItemIds(category: Category["id"] | null) {
    return catalog.items
      .filter((item) => item.category === category && imageLoader.getSprite(item.source))
      .map((item) => item.id);
  }

  /**
   * Load category images, then publish the result only if that request is still current.
   * The reactive wardrobe shows loaded items and offers a retry for failed images.
   * @returns Load errors are forwarded to onError.
   */
  async function selectCategory(category: Category) {
    const request = appState.startCategoryLoad(category.id);
    statusController.setStatusMessage(`Loading ${category.label.toLowerCase()}...`, {
      loading: true,
    });

    try {
      const items = catalog.items.filter((entry) => entry.category === category.id);
      const results = await Promise.allSettled(
        items.map((item) => imageLoader.loadImage(item.source)),
      );
      const failedCount = results.filter((result) => result.status === "rejected").length;
      if (!appState.finishCategoryLoad(request, failedCount, getAvailableItemIds(category.id))) {
        return;
      }

      logRejections(results);
      if (failedCount) {
        onError(
          new Error(
            `${failedCount} of ${items.length} ${category.label.toLowerCase()} could not be loaded.`,
          ),
        );
        return;
      }
      statusController.setStatusMessage(`${category.label} selected.`);
    } catch (error) {
      onError(error);
    }
  }

  async function selectOutfit(preset: OutfitPreset) {
    const request = appState.nextOutfitSelectionRequest();
    const missingSources = imageLoader.getMissingSourcesForPreset(preset);
    appState.setPendingPreset(String(preset.id), missingSources.length > 0);

    try {
      if (missingSources.length) {
        statusController.setStatusMessage(`Loading ${preset.label.toLowerCase()}...`, {
          loading: true,
        });
        await Promise.all(missingSources.map((source) => imageLoader.loadImage(source)));
      }

      if (!appState.isCurrentOutfitSelectionRequest(request)) {
        return;
      }

      appState.setOutfit(preset.look);
      const activeCategory = appState.getActiveCategory();
      const availableItemIds = getAvailableItemIds(activeCategory);
      appState.setCategoryLoadResult(
        activeCategory,
        catalog.items.filter((item) => item.category === activeCategory).length -
          availableItemIds.length,
        availableItemIds,
      );
      canvasRenderer.drawOutfit();
      statusController.setStatusMessage(`${preset.label} selected.`);
      imageLoader.preloadAdjacentOutfits(preset);
    } catch (error) {
      if (appState.isCurrentOutfitSelectionRequest(request)) {
        onError(error);
      }
    } finally {
      if (appState.isCurrentOutfitSelectionRequest(request)) {
        appState.setPendingPreset(null);
      }
    }
  }

  function getPresetIndexByCurrentSelection() {
    if (appState.state.pendingPresetId) {
      const selectedIndex = outfitPresets.findIndex(
        (preset) => String(preset.id) === appState.state.pendingPresetId,
      );
      if (selectedIndex >= 0) {
        return selectedIndex;
      }
    }

    const matchingPreset = catalogModel.getMatchingOutfit(
      catalog,
      outfitPresets,
      appState.getOutfit(),
    );
    if (matchingPreset) {
      return outfitPresets.findIndex((preset) => String(preset.id) === String(matchingPreset.id));
    }

    return -1;
  }

  /**
   * Start a neighboring preset load, wrapping at either end of the list.
   * @param step - Navigation offset, normally -1 or 1.
   */
  function selectAdjacentOutfit(step: number) {
    if (!outfitPresets.length) {
      return;
    }

    const currentIndex = getPresetIndexByCurrentSelection();
    const nextIndex =
      currentIndex < 0
        ? step > 0
          ? 0
          : outfitPresets.length - 1
        : (currentIndex + step + outfitPresets.length) % outfitPresets.length;
    const preset = outfitPresets[nextIndex];
    if (preset) {
      selectOutfit(preset);
    }
  }

  /** Restore the project defaults, invalidating pending selections. */
  function resetOutfit() {
    sceneRequests.base++;
    sceneRequests.background++;
    appState.setSceneItem("base", defaultBase.id);
    appState.setSceneItem("background", defaultBackground.id);
    appState.nextOutfitSelectionRequest();
    appState.setPendingPreset(null);
    appState.setOutfit(defaultOutfit);
    const availableItemIds = getAvailableItemIds(initialCategory);
    appState.setCategoryLoadResult(
      initialCategory,
      catalog.items.filter((item) => item.category === initialCategory).length -
        availableItemIds.length,
      availableItemIds,
    );
    canvasRenderer.drawOutfit();
    statusController.setStatusMessage("The original look has been restored.");
  }

  /**
   * Load the initial scene and look, build the UI and warm remaining presets. Items of the
   * initial category that fail to load are not fatal: the wardrobe offers a retry for them.
   * @throws Failures to load the scene or the initial look reject for the caller to report.
   */
  async function startApp() {
    statusController.setStatusMessage("Loading the wardrobe...", { loading: true });
    const initialCategory = appState.getActiveCategory();
    const categoryRequest =
      initialCategory === null ? null : appState.startCategoryLoad(initialCategory);
    const requiredSources = new Set([
      defaultBackground.source,
      defaultBase.source,
      ...catalog.items
        .filter((item) => appState.getOutfit()[item.category] === item.id)
        .map((item) => item.source),
    ]);
    const optionalSources = catalog.items
      .filter((item) => item.category === initialCategory)
      .map((item) => item.source)
      .filter((source) => !requiredSources.has(source));

    await Promise.all([...requiredSources].map((source) => imageLoader.loadImage(source)));
    const optionalResults = await Promise.allSettled(
      optionalSources.map((source) => imageLoader.loadImage(source)),
    );
    const failedOptionalCount = optionalResults.filter(
      (result) => result.status === "rejected",
    ).length;
    if (categoryRequest !== null) {
      appState.finishCategoryLoad(
        categoryRequest,
        failedOptionalCount,
        getAvailableItemIds(initialCategory),
      );
    }
    logRejections(optionalResults);
    appState.setPreviewReady(true);
    canvasRenderer.drawOutfit();
    statusController.setStatusMessage(
      initialCategory === null ? "The preview is ready." : "Choose an item to style the character.",
    );
    const selectedPreset = catalogModel.getMatchingOutfit(
      catalog,
      outfitPresets,
      appState.getOutfit(),
    );
    if (selectedPreset) {
      imageLoader.preloadAdjacentOutfits(selectedPreset);
    }
    imageLoader.preloadAllOutfitsInBackground();
  }

  /** Start selecting a known preset; ignore an ID not found in the preset list. */
  function selectOutfitById(outfitId: string | number) {
    const preset = catalogModel.findPresetById(outfitPresets, outfitId);
    if (preset) {
      selectOutfit(preset);
    }
  }

  return {
    selectItem,
    removeActiveCategoryItem,
    selectCategory,
    selectAdjacentOutfit,
    selectOutfitById,
    resetOutfit,
    startApp,
    selectSceneItem,
  };
}
