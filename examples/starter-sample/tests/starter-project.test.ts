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
      expect.arrayContaining(["star-pin001", "leaf-skirt001", "cloud-curls001", "sun-shirt001"]),
    );
    expect(itemIds.every((id) => /\d+$/.test(id))).toBe(true);
    const outfits = Object.fromEntries(catalog.outfits.map(({ id, items }) => [id, items]));
    expect(outfits["sunny-day"]).toEqual({
      hair: "cloud-curls001",
      tops: "sun-shirt001",
      bottoms: "leaf-skirt001",
      accessories: "star-pin001",
    });
    expect(outfits["001"]).toEqual({
      bottoms: "leaf-skirt001",
      tops: "sun-shirt001",
      hair: "cloud-curls001",
      accessories: "star-pin001",
    });
  });
});
