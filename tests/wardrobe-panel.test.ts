// @vitest-environment jsdom
import { createApp, nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import catalog from "../src/data/sprite-catalog";
import * as catalogModel from "../src/core/catalog-model";
import { createStore } from "../src/core/state-store";
import WardrobePanel from "../src/ui/wardrobe-panel.vue";
import StatusView from "../src/ui/status-view.vue";
import ResetView from "../src/ui/reset-view.vue";
import { createErrorReporter, createStatusController } from "../src/ui/status-controller";
import { required } from "./fixtures";
import type { Catalog } from "../src/types";

const presets = catalogModel.createOutfitPresets(catalog);
const defaultOutfit = required(catalogModel.getDefaultOutfitLook(presets, "001"));

function setup(mobile = true, sceneCatalog: Catalog = catalog) {
  document.body.innerHTML = '<div id="view"></div><div id="status"></div><div id="reset"></div>';
  const store = createStore({ defaultOutfit, initialActiveCategory: "tops" });
  const media = new EventTarget();
  const mobileWardrobe = Object.assign(media, { matches: mobile }) as MediaQueryList;
  const onPresetSelect = vi.fn();
  const onAdjacentSelect = vi.fn();
  const onReset = vi.fn();
  const onSceneSelect = vi.fn();
  const app = createApp(WardrobePanel, {
    catalog: sceneCatalog,
    presets,
    store,
    mobileWardrobe,
    getSprite: () => undefined,
    onCategorySelect: vi.fn(),
    onItemSelect: vi.fn(),
    onNoneSelect: vi.fn(),
    onPresetSelect,
    onAdjacentSelect,
    onSceneSelect,
  });
  app.mount("#view");
  const statusApp = createApp(StatusView, { store });
  statusApp.mount("#status");
  const resetApp = createApp(ResetView, { onReset });
  resetApp.mount("#reset");
  const element = <T extends HTMLElement>(selector: string) =>
    required(document.querySelector<T>(selector));
  return {
    store,
    mobileWardrobe,
    onPresetSelect,
    onAdjacentSelect,
    onReset,
    onSceneSelect,
    element,
    unmount: () => {
      app.unmount();
      statusApp.unmount();
      resetApp.unmount();
    },
  };
}

afterEach(() => {
  document.body.innerHTML = "";
  document.body.className = "";
});

describe("Vue wardrobe controls", () => {
  it("shows accessible scene selectors only for multiple options and retains the current value while loading", async () => {
    const sceneCatalog: Catalog = {
      ...catalog,
      bases: [...catalog.bases, { ...catalog.bases[0], id: "body2", label: "Body 2" }],
      backgrounds: [
        ...catalog.backgrounds,
        { ...catalog.backgrounds[0], id: "background2", label: "Background 2" },
      ],
    };
    const view = setup(false, sceneCatalog);
    expect(view.element("#wardrobe-panel").classList.contains("has-scene-selectors")).toBe(true);
    view.store.setSceneItem("base", catalog.bases[0].id);
    view.store.setSceneItem("background", catalog.backgrounds[0].id);
    view.store.setPreviewReady(true);
    await nextTick();
    const select = view.element<HTMLSelectElement>(".scene-selectors select");
    select.value = "body2";
    select.dispatchEvent(new Event("change"));
    expect(view.onSceneSelect).toHaveBeenCalledWith("base", "body2");
    expect(select.value).toBe(catalog.bases[0].id);
    view.store.setSceneItem("base", "body2");
    await nextTick();
    expect(select.value).toBe("body2");
    view.unmount();
  });

  it("uses the compact layout when only one body and background exist", () => {
    const view = setup(false, {
      ...catalog,
      bases: [catalog.bases[0]],
      backgrounds: [catalog.backgrounds[0]],
    });
    expect(view.element("#wardrobe-panel").classList.contains("has-scene-selectors")).toBe(false);
    expect(document.querySelector(".scene-selectors")).toBeNull();
    view.unmount();
  });

  it("preserves mobile dialog semantics, focus, expansion and Escape", async () => {
    const view = setup();
    await nextTick();
    const panel = view.element("#wardrobe-panel");
    const toggle = view.element<HTMLButtonElement>("#wardrobe-toggle");
    const size = view.element<HTMLButtonElement>("#wardrobe-size");
    expect(panel.getAttribute("aria-hidden")).toBe("true");
    expect(panel.hasAttribute("inert")).toBe(true);
    toggle.click();
    await nextTick();
    expect(panel.getAttribute("role")).toBe("dialog");
    expect(panel.getAttribute("aria-modal")).toBe("false");
    expect(panel.hasAttribute("inert")).toBe(false);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement).toBe(view.element("#wardrobe-close"));
    size.click();
    await nextTick();
    expect(size.getAttribute("aria-expanded")).toBe("true");
    expect(view.store.state.wardrobeExpanded).toBe(true);
    expect(document.body.classList.contains("wardrobe-expanded")).toBe(false);
    const tab = new KeyboardEvent("keydown", { key: "Tab", cancelable: true });
    document.dispatchEvent(tab);
    expect(tab.defaultPrevented).toBe(false);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await nextTick();
    expect(document.activeElement).toBe(toggle);
    expect(panel.getAttribute("aria-hidden")).toBe("true");
    expect(size.getAttribute("aria-expanded")).toBe("false");
    view.unmount();
  });

  it("clears mobile state at the desktop breakpoint and supports desktop expansion", async () => {
    const view = setup();
    view.element<HTMLButtonElement>("#wardrobe-toggle").click();
    await nextTick();
    view.element<HTMLButtonElement>("#wardrobe-size").click();
    Object.defineProperty(view.mobileWardrobe, "matches", { value: false });
    view.mobileWardrobe.dispatchEvent(new Event("change"));
    await nextTick();
    expect(view.store.state.wardrobeOpen).toBe(false);
    expect(view.store.state.wardrobeExpanded).toBe(false);
    expect(view.element("#wardrobe-panel").hasAttribute("role")).toBe(false);
    expect(view.element("#wardrobe-panel").hasAttribute("aria-hidden")).toBe(false);
    view.element<HTMLButtonElement>("#wardrobe-size").click();
    await nextTick();
    expect(view.store.state.wardrobeExpanded).toBe(true);
    Object.defineProperty(view.mobileWardrobe, "matches", { value: true });
    view.mobileWardrobe.dispatchEvent(new Event("change"));
    await nextTick();
    expect(view.store.state.mobileWardrobe).toBe(true);
    expect(view.element("#wardrobe-panel").getAttribute("aria-hidden")).toBe("true");
    view.unmount();
  });

  it("closes via the backdrop and removes global handlers when unmounted", async () => {
    const view = setup();
    await nextTick();
    view.element<HTMLButtonElement>("#wardrobe-toggle").click();
    await nextTick();
    expect(view.element("#wardrobe-backdrop").hasAttribute("inert")).toBe(false);
    view.element<HTMLButtonElement>("#wardrobe-backdrop").click();
    await nextTick();
    expect(document.activeElement).toBe(view.element("#wardrobe-toggle"));
    view.unmount();
    view.store.setWardrobeOpen(true);
    Object.defineProperty(view.mobileWardrobe, "matches", { value: false });
    view.mobileWardrobe.dispatchEvent(new Event("change"));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(view.store.state.wardrobeOpen).toBe(true);
    expect(view.store.state.mobileWardrobe).toBe(true);
    expect(document.body.classList.contains("wardrobe-open")).toBe(false);
  });

  it("does not mutate layout classes owned by its parent", () => {
    document.body.classList.add("wardrobe-open", "wardrobe-expanded");
    const view = setup(false);
    expect(document.body.classList.contains("wardrobe-open")).toBe(true);
    expect(document.body.classList.contains("wardrobe-expanded")).toBe(true);
    view.unmount();
    expect(document.body.classList.contains("wardrobe-open")).toBe(true);
    expect(document.body.classList.contains("wardrobe-expanded")).toBe(true);
  });

  it("renders matching, pending and custom presets and delegates controls", async () => {
    const view = setup(false);
    const select = view.element<HTMLSelectElement>("#outfit-select");
    view.store.setPreviewReady(true);
    await nextTick();
    expect(select.value).toBe("001");
    view.store.setPendingPreset(presets[1].id, true);
    await nextTick();
    expect(select.value).toBe(presets[1].id);
    expect(select.disabled).toBe(true);
    expect(view.element<HTMLButtonElement>("#outfit-next").disabled).toBe(true);
    view.store.setPendingPreset(null);
    view.store.setOutfitItem("tops", "custom");
    await nextTick();
    expect(select.value).toBe("");
    select.value = presets[1].id;
    select.dispatchEvent(new Event("change"));
    expect(view.onPresetSelect).toHaveBeenCalledWith(presets[1].id);
    view.element<HTMLButtonElement>("#outfit-previous").click();
    view.element<HTMLButtonElement>("#outfit-next").click();
    view.element<HTMLButtonElement>("#reset-look").click();
    expect(view.onAdjacentSelect.mock.calls).toEqual([[-1], [1]]);
    expect(view.onReset).toHaveBeenCalledOnce();
    view.unmount();
  });

  it("renders status loading and error transitions", async () => {
    const view = setup();
    const status = createStatusController(view.store);
    status.setStatusMessage("Loading...", { loading: true });
    await nextTick();
    expect(view.element("#status-message").classList.contains("is-loading")).toBe(true);
    status.setStatusMessage("Failed", { isError: true });
    await nextTick();
    expect(view.element("#status-message").textContent).toBe("Failed");
    expect(view.element("#status-message").classList.contains("is-error")).toBe(true);
    expect(view.element("#status-message").getAttribute("aria-live")).toBe("polite");
    view.unmount();
  });

  it("reports errors to the console and status", async () => {
    const view = setup();
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const reportError = createErrorReporter(createStatusController(view.store));
    const failure = new Error("Preview failed");
    reportError(failure);
    await nextTick();
    expect(consoleError).toHaveBeenCalledExactlyOnceWith(failure);
    expect(view.element("#status-message").textContent).toBe("Preview failed");
    expect(view.element("#status-message").classList.contains("is-error")).toBe(true);
    reportError("Other failure");
    expect(view.store.state.status.text).toBe("Other failure");
    consoleError.mockRestore();
    view.unmount();
  });
});
