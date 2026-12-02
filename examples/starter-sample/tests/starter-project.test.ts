import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import catalog from "../../../src/data/sprite-catalog";
import projectData from "../../../src/data/project";
import projectConfig from "../../../src/data/project-config.json";
import spriteManifest from "../../../src/data/sprite-manifest";
import { createOutfitPresets, resolveProjectDefaults } from "../../../src/core/catalog-model";

const isIndependentSample = projectConfig.identity.id === "sunny-paper-doll";
const hasImportedReplacement = existsSync("src/data/project-import-state.json");

describe("independent starter sample", () => {
  it.skipIf(!isIndependentSample || hasImportedReplacement)(
    "starts with an empty wardrobe before artwork is imported",
    () => {
      expect(projectConfig.categories).toEqual([]);
      expect(projectConfig.defaults).toEqual({
        preferredPresetId: null,
        initialCategory: null,
      });
      expect(projectData.composition.layers).toEqual([{ type: "base" }]);
      expect(catalog.items).toEqual([]);
      expect(catalog.outfits).toEqual([]);
      expect(resolveProjectDefaults(projectData, createOutfitPresets(catalog))).toEqual({
        defaultOutfit: {},
        initialCategory: null,
      });
      expect(spriteManifest.document).toEqual({ width: 1024, height: 1536 });
    },
  );

  it.skipIf(!isIndependentSample || hasImportedReplacement)(
    "builds the portrait sample from project data",
    () => {
      expect(projectConfig.categories.map(({ id }) => id)).toEqual(["dress", "hair", "shoes"]);
      const compositionLayers = projectData.composition.layers;
      expect(compositionLayers[0]).toEqual({ type: "base" });
      expect(
        compositionLayers
          .filter((layer) => layer.type === "category")
          .map((layer) => layer.category)
          .sort(),
      ).toEqual(["dress", "hair", "shoes"]);
      expect(catalog.base.id).toBe("body");
      expect(spriteManifest.document).toEqual({ width: 1024, height: 1536 });
      const itemIds = catalog.items.map(({ id }) => id);
      expect(itemIds).toEqual(
        expect.arrayContaining(["sample-dress001", "sample-hair001", "sample-shoes001"]),
      );
      expect(itemIds.every((id) => /\d+$/.test(id))).toBe(true);
      const outfits = Object.fromEntries(catalog.outfits.map(({ id, items }) => [id, items]));
      expect(Object.keys(outfits)).toEqual(["001"]);
      expect(Object.keys(outfits).every((id) => /^[0-9]+$/.test(id))).toBe(true);
      expect(outfits["001"]).toEqual({
        dress: "sample-dress001",
        hair: "sample-hair001",
        shoes: "sample-shoes001",
      });
    },
  );
});
