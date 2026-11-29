import { describe, expect, it } from "vitest";
import catalog from "../../../src/data/sprite-catalog";
import projectData from "../../../src/data/project";
import projectConfig from "../../../src/data/project-config.json";
import spriteManifest from "../../../src/data/sprite-manifest";

const isIndependentSample = projectConfig.identity.id === "sunny-paper-doll";

describe("independent starter sample", () => {
  it.skipIf(!isIndependentSample)("builds the portrait sample from project data", () => {
    expect(projectConfig.categories.map(({ id }) => id)).toEqual([
      "accessories",
      "bottoms",
      "hair",
      "tops",
    ]);
    expect(projectData.composition.layers).toEqual([
      { type: "base" },
      { type: "category", category: "bottoms" },
      { type: "category", category: "tops" },
      { type: "category", category: "accessories" },
      { type: "category", category: "hair" },
    ]);
    expect(catalog.base.id).toBe("body");
    expect(spriteManifest.document).toEqual({ width: 480, height: 720 });
    const itemIds = catalog.items.map(({ id }) => id);
    expect(itemIds).toEqual(
      expect.arrayContaining(["star-pin", "leaf-skirt", "cloud-curls", "sun-shirt"]),
    );
    const outfits = Object.fromEntries(catalog.outfits.map(({ id, items }) => [id, items]));
    expect(outfits["sunny-day"]).toEqual({
      hair: "cloud-curls",
      tops: "sun-shirt",
      bottoms: "leaf-skirt",
      accessories: "star-pin",
    });

    if (itemIds.includes("sun-shirt028") || itemIds.includes("leaf-skirt028")) {
      expect(itemIds).toEqual(expect.arrayContaining(["sun-shirt028", "leaf-skirt028"]));
      expect(outfits["028"]).toEqual({
        bottoms: "leaf-skirt028",
        tops: "sun-shirt028",
        hair: "cloud-curls",
        accessories: "star-pin",
      });
    }
  });
});
