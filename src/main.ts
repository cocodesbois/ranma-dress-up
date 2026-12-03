/**
 * Browser composition root: creates shared state and collaborators, then wires
 * the Vue-owned application shell to controllers and mounted canvas lifecycle.
 * @module main
 */

import projectData from "./data/project";
import appMetadata from "./data/app-metadata";
import spriteManifest from "./data/sprite-manifest";
import { createApp } from "vue";
import * as catalogModel from "./core/catalog-model";
import { createStore } from "./core/state-store";
import { createImageLoader, createSpriteLookup } from "./render/image-loader";
import { createPreviewFactory } from "./render/create-preview";
import { createErrorReporter, createStatusController } from "./ui/status-controller";
import { registerOfflineSupport } from "./pwa/register-offline-support";
import AppView from "./ui/app-view.vue";

const appRoot = document.querySelector("#app");
if (!(appRoot instanceof HTMLElement)) {
  throw new Error("Missing or invalid element: #app");
}

if (!spriteManifest) {
  throw new Error("Sprite manifest is missing. Run: python scripts/optimize-sprites.py");
}

const { catalog } = projectData;
const outfitPresets = catalogModel.createOutfitPresets(catalog);
const { defaultOutfit, defaultHairPosition, initialCategory } = catalogModel.resolveProjectDefaults(
  projectData,
  outfitPresets,
);

const appState = createStore({
  defaultOutfit,
  defaultHairPosition,
  initialActiveCategory: initialCategory,
});
const mobileWardrobe = window.matchMedia("(max-width: 720px)");
const statusController = createStatusController(appState);
const imageLoader = createImageLoader({
  outfitPresets,
  manifest: spriteManifest,
});
const getSprite = createSpriteLookup(imageLoader);
const showError = createErrorReporter(statusController);

const app = createApp(AppView, {
  services: {
    project: projectData,
    appMetadata,
    store: appState,
    presets: outfitPresets,
    mobileWardrobe,
    getSprite,
    createPreview: createPreviewFactory({
      catalog,
      manifest: spriteManifest,
      composition: projectData.composition,
      outfitPresets,
      defaultOutfit,
      defaultHairPosition,
      initialCategory,
      appState,
      statusController,
      imageLoader,
      getSprite,
      onError: showError,
    }),
    statusController,
    onError: showError,
  },
});
app.mount(appRoot);
app.onUnmount(registerOfflineSupport(appState));
