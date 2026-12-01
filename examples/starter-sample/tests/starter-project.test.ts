import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import catalog from "../../../src/data/sprite-catalog";
import projectData from "../../../src/data/project";
import projectConfig from "../../../src/data/project-config.json";
import spriteManifest from "../../../src/data/sprite-manifest";

const isIndependentSample = projectConfig.identity.id === "sunny-paper-doll";
const hasImportedReplacement = existsSync("src/data/project-import-state.json");

describe("independent starter sample", () => {
  it.skipIf(!isIndependentSample || hasImportedReplacement)(
    "builds the portrait sample from project data",
    () => {
      expect(projectConfig.categories.map(({ id }) => id)).toEqual([
        "accessories",
        "hair",
        "pants",
        "shoes",
        "tops",
      ]);
      const compositionLayers = projectData.composition.layers;
      expect(compositionLayers[0]).toEqual({ type: "base" });
      expect(
        compositionLayers
          .filter((layer) => layer.type === "category")
          .map((layer) => layer.category)
          .sort(),
      ).toEqual(["accessories", "hair", "pants", "shoes", "tops"]);
      expect(catalog.base.id).toBe("body");
      expect(spriteManifest.document).toEqual({ width: 480, height: 720 });
      const itemIds = catalog.items.map(({ id }) => id);
      expect(itemIds).toEqual(
        expect.arrayContaining([
          "character-accessories001",
          "character-hair001",
          "character-pants001",
          "character-shoes001",
          "character-tops001",
        ]),
      );
      expect(itemIds.every((id) => /\d+$/.test(id))).toBe(true);
      const outfits = Object.fromEntries(catalog.outfits.map(({ id, items }) => [id, items]));
      expect(Object.keys(outfits)).toEqual(["001"]);
      expect(Object.keys(outfits).every((id) => /^[0-9]+$/.test(id))).toBe(true);
      expect(outfits["001"]).toEqual({
        pants: "character-pants001",
        tops: "character-tops001",
        hair: "character-hair001",
        shoes: "character-shoes001",
        accessories: "character-accessories001",
      });
    },
  );
});
