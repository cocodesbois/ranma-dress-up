import { describe, expect, it } from "vitest";
import {
  createOutfitPresets,
  findPresetById,
  getDefaultOutfitLook,
  getExcludedCategories,
  getMatchingOutfit,
  requireDefaultOutfitLook,
  resolveProjectDefaults,
  validateProjectComposition,
} from "../src/core/catalog-model";
import catalog from "../src/data/sprite-catalog";
import projectData from "../src/data/project";
import type { Catalog, CategoryId, ProjectData } from "../src/types";
import { item, layer, required } from "./fixtures";

const clothingCategories: CategoryId[] = [
  "bodysuits",
  "jumpsuits",
  "bras",
  "slips",
  "tights",
  "tops",
  "dresses",
  "pants",
];

function createCatalog(): Catalog {
  return {
    backgrounds: [{ id: "background", label: "Background", source: "background.png" }],
    bases: [layer("body")],
    categories: (
      ["hair", ...clothingCategories, "hats", "aprons", "gloves", "bracelets"] as CategoryId[]
    ).map((id) => ({
      id,
      label: id,
    })),
    requiredCategories: ["hair"],
    requiredCategoryGroups: [clothingCategories],
    items: [
      item("shared-hair001", "hair"),
      ...clothingCategories.map((category) => item(`${category}-item001`, category)),
      item("hat001", "hats"),
      item("apron001", "aprons"),
      item("gloves-item001", "gloves"),
      item("bracelets-item001", "bracelets"),
    ],
    outfits: [
      { id: "005", label: "Default", items: { hair: "shared-hair001", tops: "tops-item001" } },
      { id: "006", label: "Alternate", items: { hair: "shared-hair001", pants: "pants-item001" } },
    ],
  };
}

describe("published catalog constraints", () => {
  it("defines nonempty, unique category, item and outfit IDs", () => {
    for (const entries of [catalog.categories, catalog.items, catalog.outfits]) {
      expect(entries.length).toBeGreaterThan(0);
      for (const entry of entries) {
        expect(entry.id).toBeTypeOf("string");
        expect(entry.id.trim()).not.toBe("");
      }
      expect(new Set(entries.map(({ id }) => id)).size).toBe(entries.length);
    }
    expect(catalog.categories.map(({ id }) => id)).toContain("hair");
  });

  it("assigns every item to a declared category", () => {
    const categoryIds = catalog.categories.map(({ id }) => id);
    for (const item of catalog.items) {
      expect(categoryIds, item.id).toContain(item.category);
    }
  });

  it.each(catalog.outfits)("validates references, hair and clothing for outfit $id", (outfit) => {
    const categoryIds = catalog.categories.map(({ id }) => id);
    const itemsById = new Map(catalog.items.map((item) => [item.id, item]));
    expect(outfit.items.hair).toBeTruthy();
    expect(clothingCategories.some((category) => Boolean(outfit.items[category]))).toBe(true);
    for (const [category, itemId] of Object.entries(outfit.items)) {
      expect(categoryIds).toContain(category);
      const id = required(itemId);
      expect(itemsById.has(id), id).toBe(true);
      expect(required(itemsById.get(id)).category).toBe(category);
    }
  });

  it("creates every published preset and resolves the default look", () => {
    const presets = createOutfitPresets(catalog);
    expect(presets).toHaveLength(catalog.outfits.length);
    expect(getDefaultOutfitLook(presets)).toBe(required(findPresetById(presets, "001")).look);
    for (const preset of presets) {
      expect(Object.keys(preset.look).sort()).toEqual(
        catalog.categories.map(({ id }) => id).sort(),
      );
      expect(getMatchingOutfit(catalog, presets, preset.look)).toBe(preset);
    }
  });

  it("keeps the existing Ranma startup and Reset defaults", () => {
    const presets = createOutfitPresets(projectData.catalog);
    const resolved = resolveProjectDefaults(projectData, presets);
    expect(projectData.defaults).toEqual({
      preferredPresetId: "001",
      initialCategory: "tops",
    });
    expect(resolved.defaultOutfit).toBe(required(findPresetById(presets, "001")).look);
    expect(resolved.initialCategory).toBe("tops");
  });

  it.each(["006", "016"])("reclassifies outfit %s without changing its wearables", (id) => {
    const preset = required(findPresetById(createOutfitPresets(catalog), id));
    expect(preset.look.jumpsuits).toBe(`jumpsuit${id}`);
    expect(preset.look.dresses).toBeNull();
    const jumpsuit = required(preset.items.find((item) => item.category === "jumpsuits"));
    expect(jumpsuit.source).toBe(`assets/sprites/jumpsuit${id}.png`);
    expect(jumpsuit.label).toBe(`Jumpsuit ${id.slice(1)}`);
    expect(preset.items.map((item) => item.id)).toEqual(
      id === "006"
        ? ["top006", "jumpsuit006", "slip006", "hair001", "shoes006"]
        : ["jumpsuit016", "hair001", "shoes016", "bracelets016"],
    );
  });
});

describe("createOutfitPresets", () => {
  it("fills unselected categories with null and reuses shared items independently of outfit IDs", () => {
    const input = createCatalog();
    const original = structuredClone(input);
    const presets = createOutfitPresets(input);
    expect(presets[0]).toEqual({
      id: "005",
      label: "Default",
      items: [input.items[0], input.items.find(({ id }) => id === "tops-item001")],
      look: Object.fromEntries(
        input.categories.map(({ id }) => [
          id,
          id === "hair" ? "shared-hair001" : id === "tops" ? "tops-item001" : null,
        ]),
      ),
    });
    expect(presets[0].items[0]).toBe(presets[1].items[0]);
    expect(presets[0].look).not.toBe(presets[1].look);
    expect(input).toEqual(original);
  });

  it.each([undefined, null, [], "tops-item"])("rejects malformed items: %j", (items) => {
    const input = createCatalog();
    // Deliberately pass invalid external data to exercise runtime validation.
    Object.assign(input.outfits[0], { items });
    expect(() => createOutfitPresets(input)).toThrow('Outfit "005" must define items by category.');
  });

  it("rejects unknown categories", () => {
    const input = createCatalog();
    // Deliberately pass invalid external data to exercise runtime validation.
    Object.assign(input.outfits[0].items, { unknown: "tops-item001" });
    expect(() => createOutfitPresets(input)).toThrow('Unknown category "unknown" in outfit "005".');
  });

  it("accepts a position on a hair item shared by outfits", () => {
    const input = createCatalog();
    input.items[0].hairPosition = "front";

    expect(createOutfitPresets(input).map(({ items }) => items[0].hairPosition)).toEqual([
      "front",
      "front",
    ]);
  });

  it("rejects unsupported hair positions", () => {
    const input = createCatalog();
    Object.assign(input.items[0], { hairPosition: "side" });

    expect(() => createOutfitPresets(input)).toThrow(
      'Item "shared-hair001" has invalid hairPosition "side".',
    );
  });

  it("rejects positions on other items and legacy outfit positions", () => {
    const input = createCatalog();
    input.items[1].hairPosition = "front";
    expect(() => createOutfitPresets(input)).toThrow("is not in the hair category");
    delete input.items[1].hairPosition;
    Object.assign(input.outfits[0], { hairPosition: "front" });
    expect(() => createOutfitPresets(input)).toThrow('Outfit "005" has a legacy hairPosition');
  });

  it("rejects unknown item IDs", () => {
    const input = createCatalog();
    input.outfits[0].items.tops = "missing";
    expect(() => createOutfitPresets(input)).toThrow('Unknown item "missing" in outfit "005".');
  });

  it("rejects items assigned to the wrong category", () => {
    const input = createCatalog();
    input.outfits[0].items.tops = "pants-item001";
    expect(() => createOutfitPresets(input)).toThrow(
      'Item "pants-item001" belongs to "pants", not "tops" in outfit "005".',
    );
  });

  it("rejects selected items without a numeric suffix", () => {
    const input = createCatalog();
    input.items.find(({ id }) => id === "tops-item001")!.id = "tops-item";
    input.outfits[0].items.tops = "tops-item";

    expect(() => createOutfitPresets(input)).toThrow(
      'Item "tops-item" selected in outfit "005" must end with ASCII digits.',
    );
  });

  it.each([
    [
      "missing hair",
      { tops: "tops-item001" },
      'Required category "hair" must have a selected item.',
    ],
    [
      "missing clothing",
      { hair: "shared-hair001" },
      'At least one category in required group ("bodysuits", "jumpsuits", "bras", "slips", "tights", "tops", "dresses", "pants") must have a selected item.',
    ],
    [
      "accessory only",
      { hair: "shared-hair001", hats: "hat001" },
      'At least one category in required group ("bodysuits", "jumpsuits", "bras", "slips", "tights", "tops", "dresses", "pants") must have a selected item.',
    ],
    [
      "apron only",
      { hair: "shared-hair001", aprons: "apron001" },
      'At least one category in required group ("bodysuits", "jumpsuits", "bras", "slips", "tights", "tops", "dresses", "pants") must have a selected item.',
    ],
    [
      "empty look",
      {},
      'Required category "hair" must have a selected item. At least one category in required group ("bodysuits", "jumpsuits", "bras", "slips", "tights", "tops", "dresses", "pants") must have a selected item.',
    ],
  ])("rejects an incomplete outfit: %s", (_name, items, error) => {
    const input = createCatalog();
    input.outfits[0].items = items;
    expect(() => createOutfitPresets(input)).toThrow(
      `Outfit "005" does not satisfy wardrobe requirements: ${error}`,
    );
  });

  it.each(clothingCategories)(
    "accepts hair with %s as the only required alternative",
    (category) => {
      const input = createCatalog();
      input.outfits[0].items = { hair: "shared-hair001", [category]: `${category}-item001` };
      expect(createOutfitPresets(input)[0].look[category]).toBe(`${category}-item001`);
    },
  );

  it("supports a project with different categories and no requirements", () => {
    const input = createCatalog();
    input.categories = [
      { id: "wig", label: "Wig" },
      { id: "cape", label: "Cape" },
    ];
    input.items = [item("wig-item001", "wig"), item("cape-item001", "cape")];
    input.outfits = [{ id: "001", label: "Custom", items: { cape: "cape-item001" } }];
    input.requiredCategories = [];
    input.requiredCategoryGroups = [];

    expect(createOutfitPresets(input)[0].look).toEqual({
      wig: null,
      cape: "cape-item001",
    });
  });

  it("rejects nonnumeric preset IDs", () => {
    const input = createCatalog();
    input.outfits[0].id = "sunny-day";

    expect(() => createOutfitPresets(input)).toThrow(
      "Outfit ID must contain only ASCII digits: sunny-day.",
    );
  });

  it("validates category uniqueness and references at runtime", () => {
    const input = createCatalog();
    input.categories.push({ id: "hair", label: "Duplicate hair" });
    expect(() => createOutfitPresets(input)).toThrow("Category ID is missing or duplicated: hair.");

    const unknownRequirement = createCatalog();
    unknownRequirement.requiredCategories = ["unknown"];
    expect(() => createOutfitPresets(unknownRequirement)).toThrow(
      'Unknown required category "unknown".',
    );

    const unknownGroup = createCatalog();
    unknownGroup.requiredCategoryGroups = [["unknown"]];
    expect(() => createOutfitPresets(unknownGroup)).toThrow(
      'Unknown category "unknown" in required category group 1.',
    );

    const emptyGroup = createCatalog();
    emptyGroup.requiredCategoryGroups = [[]];
    expect(() => createOutfitPresets(emptyGroup)).toThrow(
      "Required category group 1 must not be empty.",
    );

    const malformedRules = createCatalog();
    Object.assign(malformedRules, { requiredCategories: null });
    expect(() => createOutfitPresets(malformedRules)).toThrow(
      "Catalog requiredCategories must be an array.",
    );
  });

  it("rejects duplicated item and outfit IDs", () => {
    const duplicateItem = createCatalog();
    duplicateItem.items.push({ ...duplicateItem.items[0] });
    expect(() => createOutfitPresets(duplicateItem)).toThrow(
      "Item ID is missing or duplicated: shared-hair001.",
    );

    const duplicateOutfit = createCatalog();
    duplicateOutfit.outfits.push({ ...duplicateOutfit.outfits[0] });
    expect(() => createOutfitPresets(duplicateOutfit)).toThrow("Outfit ID is duplicated: 005.");
  });

  it("rejects conflicting and unsatisfiable requirements", () => {
    const conflicting = createCatalog();
    conflicting.requiredCategories = ["tops", "pants"];
    conflicting.incompatibleCategories = [["tops", "pants"]];
    expect(() => createOutfitPresets(conflicting)).toThrow(
      'Required categories "tops" and "pants" are mutually exclusive.',
    );

    const unsatisfiable = createCatalog();
    unsatisfiable.requiredCategories = ["hair"];
    unsatisfiable.requiredCategoryGroups = [["tops", "pants"]];
    unsatisfiable.incompatibleCategories = [
      ["hair", "tops"],
      ["hair", "pants"],
    ];
    expect(() => createOutfitPresets(unsatisfiable)).toThrow(
      "Wardrobe requirements cannot be satisfied with the declared incompatible categories.",
    );
  });

  it("rejects duplicate category and incompatibility declarations", () => {
    const duplicateRequired = createCatalog();
    duplicateRequired.requiredCategories = ["hair", "hair"];
    expect(() => createOutfitPresets(duplicateRequired)).toThrow(
      'Required category "hair" is declared more than once.',
    );

    const duplicatePair = createCatalog();
    duplicatePair.incompatibleCategories = [
      ["tops", "pants"],
      ["pants", "tops"],
    ];
    expect(() => createOutfitPresets(duplicatePair)).toThrow(
      "Duplicate incompatibleCategories entry",
    );
  });

  it.each(["jumpsuits", "dresses", "tops"] as const)(
    "accepts an apron layered over %s",
    (category) => {
      const input = createCatalog();
      input.incompatibleCategories = catalog.incompatibleCategories;
      input.outfits[0].items = {
        hair: "shared-hair001",
        [category]: `${category}-item001`,
        aprons: "apron001",
      };
      expect(createOutfitPresets(input)[0].look).toMatchObject(input.outfits[0].items);
    },
  );
});

describe("preset lookup", () => {
  const input = createCatalog();
  const presets = createOutfitPresets(input);

  it("resolves preferred IDs and falls back to the first preset or undefined", () => {
    expect(getDefaultOutfitLook(presets, "006")).toBe(presets[1].look);
    expect(getDefaultOutfitLook(presets, "missing")).toBe(presets[0].look);
    expect(getDefaultOutfitLook([])).toBeUndefined();
    const numericPreset = { ...presets[0], id: 5 };
    expect(Reflect.apply(getDefaultOutfitLook, undefined, [[numericPreset], "5"])).toBe(
      presets[0].look,
    );
  });

  it("requires a default look while preserving preferred and fallback selection", () => {
    expect(requireDefaultOutfitLook(presets, "006")).toBe(presets[1].look);
    expect(requireDefaultOutfitLook(presets, "missing")).toBe(presets[0].look);
    expect(() => requireDefaultOutfitLook([])).toThrow("No complete outfits are available.");
  });

  it("resolves declared project defaults and rejects missing references", () => {
    const project: ProjectData = {
      catalog: input,
      defaults: { preferredPresetId: "006", initialCategory: "pants" },
      composition: {
        layers: [
          { type: "base" },
          ...input.categories.map(({ id }) => ({ type: "category" as const, category: id })),
        ],
      },
    };
    expect(resolveProjectDefaults(project, presets)).toEqual({
      defaultOutfit: presets[1].look,
      initialCategory: "pants",
    });

    project.defaults.preferredPresetId = "missing";
    expect(() => resolveProjectDefaults(project, presets)).toThrow(
      'Project preferred preset "missing" is not present in the catalog.',
    );

    project.defaults.preferredPresetId = "005";
    Object.assign(project.defaults, { initialCategory: "unknown" });
    expect(() => resolveProjectDefaults(project, presets)).toThrow(
      'Project initial category "unknown" is not present in the catalog.',
    );
  });

  it("requires the base and every category exactly once in the project composition", () => {
    const validLayers: ProjectData["composition"]["layers"] = [
      { type: "category", category: "tops" },
      { type: "base" },
      ...input.categories
        .filter(({ id }) => id !== "tops")
        .map(({ id }) => ({ type: "category" as const, category: id })),
    ];
    expect(() => validateProjectComposition(input, { layers: validLayers })).not.toThrow();
    expect(() => validateProjectComposition(input, { layers: [] })).toThrow(
      "Project composition must include the base exactly once.",
    );
    expect(() =>
      validateProjectComposition(input, { layers: [...validLayers, { type: "base" }] }),
    ).toThrow("Project composition must include the base exactly once.");
    expect(() =>
      validateProjectComposition(input, {
        layers: [...validLayers, { type: "category", category: "tops" }],
      }),
    ).toThrow('Category "tops" is duplicated in project composition.');
    expect(() =>
      validateProjectComposition(input, {
        layers: [
          { type: "base" },
          ...input.categories
            .filter(({ id }) => id !== "hair")
            .map(({ id }) => ({ type: "category" as const, category: id })),
        ],
      }),
    ).toThrow('Category "hair" is missing from project composition.');
    expect(() =>
      validateProjectComposition(input, {
        layers: [
          { type: "base" },
          { type: "category", category: "tops" },
          { type: "category", category: "unknown" },
        ],
      }),
    ).toThrow('Unknown category "unknown" in project composition.');
  });

  it("validates optional project shadow geometry", () => {
    const layers: ProjectData["composition"]["layers"] = [
      { type: "base" },
      ...input.categories.map(({ id }) => ({ type: "category" as const, category: id })),
    ];
    expect(() => validateProjectComposition(input, { layers })).not.toThrow();
    expect(() =>
      validateProjectComposition(input, {
        layers,
        shadow: { x: 0, y: 0, radiusX: 0, radiusY: 1, fillStyle: "black" },
      }),
    ).toThrow("Project composition shadow must have finite geometry and a fill style.");
  });

  it("normalizes numeric IDs without assuming filenames or dropping leading zeroes", () => {
    const numericPreset = { ...presets[0], id: 5 };
    expect(Reflect.apply(findPresetById, undefined, [[numericPreset], "5"])).toEqual(numericPreset);
    expect(findPresetById(presets, "005")).toBe(presets[0]);
    expect(findPresetById(presets, 5)).toBeUndefined();
    expect(findPresetById(presets, "missing")).toBeUndefined();
  });

  it("matches the whole look, including unselected categories", () => {
    expect(getMatchingOutfit(input, presets, { ...presets[0].look })).toBe(presets[0]);
    const omittedCategory = { ...presets[0].look };
    delete omittedCategory.hats;
    expect(getMatchingOutfit(input, presets, omittedCategory)).toBe(presets[0]);
    expect(
      getMatchingOutfit(input, presets, { ...presets[0].look, hats: "hat001" }),
    ).toBeUndefined();
    expect(getMatchingOutfit(input, presets, { ...presets[0].look, hair: null })).toBeUndefined();
    expect(getMatchingOutfit(input, [], presets[0].look)).toBeUndefined();
  });
});

describe("incompatible categories", () => {
  // Malformed pairs are deliberately accepted here to exercise runtime validation.
  const withPairs = (pairs: string[][]): Catalog =>
    Object.assign(createCatalog(), { incompatibleCategories: pairs });

  it("derives symmetric exclusions from the declared pairs", () => {
    const input = withPairs([
      ["tops", "pants"],
      ["tops", "dresses"],
    ]);
    expect(getExcludedCategories(input, "tops")).toEqual(["pants", "dresses"]);
    expect(getExcludedCategories(input, "pants")).toEqual(["tops"]);
    expect(getExcludedCategories(input, "dresses")).toEqual(["tops"]);
    expect(getExcludedCategories(input, "hair")).toEqual([]);
  });

  it("applies no exclusion when the catalog declares no pairs", () => {
    expect(getExcludedCategories(createCatalog(), "tops")).toEqual([]);
  });

  it("keeps the exclusions of the published catalog", () => {
    const expected: Record<string, string[]> = {
      bodysuits: ["tops", "pants", "dresses", "slips", "jumpsuits"],
      slips: ["bodysuits"],
      tops: ["bodysuits", "dresses"],
      pants: ["bodysuits", "dresses", "jumpsuits"],
      dresses: ["bodysuits", "pants", "tops", "jumpsuits"],
      jumpsuits: ["pants", "dresses", "bodysuits"],
      gloves: ["bracelets"],
      bracelets: ["gloves"],
    };
    for (const { id } of catalog.categories) {
      expect(getExcludedCategories(catalog, id).sort(), id).toEqual(
        [...(expected[id] ?? [])].sort(),
      );
    }
  });

  it("rejects an outfit that combines incompatible categories", () => {
    const input = withPairs([["tops", "pants"]]);
    input.outfits[0].items = {
      hair: "shared-hair001",
      tops: "tops-item001",
      pants: "pants-item001",
    };
    expect(() => createOutfitPresets(input)).toThrow(
      'Outfit "005" combines tops and pants, which are mutually exclusive.',
    );
  });

  it("rejects an outfit that combines gloves and bracelets", () => {
    const input = structuredClone(catalog);
    const outfit = required(input.outfits.find(({ id }) => id === "025"));
    outfit.items.bracelets = "bracelets001";
    expect(() => createOutfitPresets(input)).toThrow("which are mutually exclusive");
  });

  it("rejects an outfit that combines tops and dresses", () => {
    const input = createCatalog();
    input.incompatibleCategories = catalog.incompatibleCategories;
    input.outfits[0].items = {
      hair: "shared-hair001",
      tops: "tops-item001",
      dresses: "dresses-item001",
    };
    expect(() => createOutfitPresets(input)).toThrow(
      'Outfit "005" combines tops and dresses, which are mutually exclusive.',
    );
  });

  it.each(["pants", "dresses", "bodysuits"] as const)(
    "rejects a jumpsuit preset combined with %s",
    (category) => {
      const input = createCatalog();
      input.incompatibleCategories = catalog.incompatibleCategories;
      input.outfits[0].items = {
        hair: "shared-hair001",
        jumpsuits: "jumpsuits-item001",
        [category]: `${category}-item001`,
      };
      expect(() => createOutfitPresets(input)).toThrow("which are mutually exclusive");
    },
  );

  it("accepts outfits that use only one category of a pair", () => {
    const presets = createOutfitPresets(withPairs([["tops", "pants"]]));
    expect(presets).toHaveLength(2);
  });

  it.each([[[["tops"]]], [[["tops", "pants", "hats"]]], [[["tops", "unknown"]]], [[[]]]])(
    "rejects a malformed pair declaration: %j",
    (pairs) => {
      expect(() => createOutfitPresets(withPairs(pairs))).toThrow(
        "Invalid incompatibleCategories entry",
      );
    },
  );
});
