import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  createFileSystemFiles,
  validateCatalog,
  type CatalogFiles,
} from "../scripts/catalog-validation";
import catalog from "../src/data/sprite-catalog";
import projectConfig from "../src/data/project-config.json";
import spriteManifest from "../src/data/sprite-manifest";
import type { Catalog, Item, SpriteManifest } from "../src/types";
import { item, layer } from "./fixtures";

const DOCUMENT = { width: 1000, height: 2000 };
const SPRITE_CROP = { x: 100, y: 200, width: 300, height: 400 };

function sprite(name: string, crop = SPRITE_CROP) {
  return { file: `images/optimized/${name}.webp`, ...crop, sourceHash: "hash" };
}

function sourceItem(id: string, category: Item["category"]): Item {
  return {
    ...item(id, category),
    source: `assets/sprites/${id}.png`,
    thumbnail: { ...SPRITE_CROP },
  };
}

/** A small catalog that satisfies every rule; tests then break one rule at a time. */
function createFixture() {
  const hair = sourceItem("hair001", "hair");
  const top = sourceItem("top001", "tops");
  const testCatalog: Catalog = {
    backgrounds: [
      { id: "background", label: "Background", source: "assets/sprites/background.png" },
    ],
    bases: [{ ...layer("body"), source: "assets/sprites/body.png" }],
    categories: [
      { id: "tops", label: "Tops" },
      { id: "hair", label: "Hair" },
    ],
    requiredCategories: ["hair"],
    requiredCategoryGroups: [["tops"]],
    items: [top, hair],
    outfits: [{ id: "005", label: "Default", items: { hair: hair.id, tops: top.id } }],
  };
  const testManifest: SpriteManifest = {
    version: 1,
    document: DOCUMENT,
    settings: { scale: 0.5, quality: 85, lossless: false },
    sprites: {
      "assets/sprites/background.png": sprite("background", { x: 0, y: 0, ...DOCUMENT }),
      "assets/sprites/body.png": sprite("body"),
      "assets/sprites/hair001.png": sprite("hair001"),
      "assets/sprites/top001.png": sprite("top001"),
    },
  };
  const paths = new Set<string>([
    "assets/sprites/background.png",
    "assets/sprites/body.png",
    "assets/sprites/hair001.png",
    "assets/sprites/top001.png",
    "public/images/optimized/background.webp",
    "public/images/optimized/body.webp",
    "public/images/optimized/hair001.webp",
    "public/images/optimized/top001.webp",
    "public/images/thumbnails/hair001.png",
    "public/images/thumbnails/top001.png",
  ]);
  const files: CatalogFiles = {
    exists: (relativePath) => paths.has(relativePath),
    list: (directory) =>
      [...paths]
        .filter((file) => path.posix.dirname(file) === directory)
        .map((file) => path.posix.basename(file)),
  };
  return { catalog: testCatalog, manifest: testManifest, files, paths, hair, top };
}

function validate(fixture = createFixture()) {
  return validateCatalog(fixture);
}

describe("catalog validation", () => {
  it("rejects missing and duplicate scene options", () => {
    const fixture = createFixture();
    fixture.catalog.bases = [];
    fixture.catalog.backgrounds.push(fixture.catalog.backgrounds[0]);
    expect(validate(fixture).errors).toEqual(
      expect.arrayContaining([
        "The catalog must contain at least one body.",
        "Background ID is missing or duplicated: background",
      ]),
    );
  });

  it("uses the shared project configuration for category and wardrobe rules", () => {
    expect(catalog.categories).toEqual(projectConfig.categories);
    expect(catalog.requiredCategories).toEqual(projectConfig.requiredCategories);
    expect(catalog.requiredCategoryGroups).toEqual(projectConfig.requiredCategoryGroups);
    expect(catalog.incompatibleCategories).toEqual(projectConfig.incompatibleCategories);
  });

  it("accepts a consistent catalog without warnings", () => {
    expect(validate()).toEqual({ errors: [], warnings: [] });
  });

  it("rejects outfit items without numeric suffixes", () => {
    const fixture = createFixture();
    fixture.catalog.items[0].id = "top";
    fixture.catalog.outfits[0].items.tops = "top";

    expect(validate(fixture).errors).toContain(
      'Item "top" selected in outfit "005" must end with ASCII digits.',
    );
  });

  describe("categories", () => {
    it("allows categories to be defined independently from the renderer draw order", () => {
      const fixture = createFixture();
      Object.assign(fixture.catalog, {
        categories: [...fixture.catalog.categories, { id: "capes", label: "Capes" }],
      });
      expect(validate(fixture).errors).toEqual([]);
    });

    it("validates a different project with new categories and document dimensions", () => {
      const fixture = createFixture();
      const cape = sourceItem("cape-blue001", "capes");
      const mask = sourceItem("mask-red001", "masks");
      fixture.catalog.categories = [
        { id: "capes", label: "Capes" },
        { id: "masks", label: "Masks" },
      ];
      fixture.catalog.requiredCategories = [];
      fixture.catalog.requiredCategoryGroups = [["capes"]];
      fixture.catalog.incompatibleCategories = [];
      fixture.catalog.items = [cape, mask];
      fixture.catalog.outfits = [{ id: "001", label: "Sample", items: { capes: cape.id } }];
      fixture.manifest.document = { width: 400, height: 700 };
      fixture.manifest.sprites = {
        "assets/sprites/background.png": sprite("background", {
          x: 0,
          y: 0,
          width: 400,
          height: 700,
        }),
        "assets/sprites/body.png": sprite("body"),
        "assets/sprites/cape-blue001.png": sprite("cape-blue001"),
        "assets/sprites/mask-red001.png": sprite("mask-red001"),
      };
      fixture.paths.clear();
      for (const name of ["background", "body", "cape-blue001", "mask-red001"]) {
        fixture.paths.add(`assets/sprites/${name}.png`);
        fixture.paths.add(`public/images/optimized/${name}.webp`);
      }
      fixture.paths.add("public/images/thumbnails/cape-blue001.png");
      fixture.paths.add("public/images/thumbnails/mask-red001.png");

      expect(validate(fixture)).toEqual({ errors: [], warnings: [] });
    });
  });

  describe("existing rules", () => {
    it("rejects items that do not follow the category declaration order", () => {
      const fixture = createFixture();
      fixture.catalog.items = [fixture.hair, fixture.top];
      expect(validate(fixture).errors).toContain(
        'Items must follow category declaration order; "top001" (tops) is out of order.',
      );
    });

    it("rejects items that are not sorted by id inside the same category", () => {
      const fixture = createFixture();
      const top010 = sourceItem("top010", "tops");
      fixture.catalog.items = [top010, fixture.top, fixture.hair];
      fixture.manifest.sprites["assets/sprites/top010.png"] = sprite("top010");
      fixture.paths.add("assets/sprites/top010.png");
      fixture.paths.add("public/images/optimized/top010.webp");
      fixture.paths.add("public/images/thumbnails/top010.png");
      expect(validate(fixture).errors).toContain(
        'Items in category "tops" must be sorted by id; "top001" comes after "top010".',
      );
    });

    it("rejects duplicated item IDs", () => {
      const fixture = createFixture();
      fixture.catalog.items.push({ ...fixture.top });
      expect(validate(fixture).errors).toContain("Item ID is missing or duplicated: top001");
    });

    it("reports a preset that breaks a catalog rule", () => {
      const fixture = createFixture();
      fixture.catalog.outfits[0].items = { tops: fixture.top.id };
      expect(validate(fixture).errors).toContain(
        'Outfit "005" does not satisfy wardrobe requirements: Required category "hair" must have a selected item.',
      );
    });

    it("reports missing source, optimized and thumbnail files", () => {
      const fixture = createFixture();
      fixture.paths.delete("assets/sprites/top001.png");
      fixture.paths.delete("public/images/optimized/top001.webp");
      fixture.paths.delete("public/images/thumbnails/top001.png");
      expect(validate(fixture).errors).toEqual([
        'Missing source image for "assets/sprites/top001.png": assets/sprites/top001.png',
        'Missing optimized image for "assets/sprites/top001.png": public/images/optimized/top001.webp',
        'Missing thumbnail for "top001": public/images/thumbnails/top001.png',
      ]);
    });

    it("reports a layer without a manifest entry", () => {
      const fixture = createFixture();
      delete fixture.manifest.sprites["assets/sprites/top001.png"];
      expect(validate(fixture).errors).toContain(
        'No sprite manifest entry for "assets/sprites/top001.png".',
      );
    });
  });

  describe("thumbnail crops", () => {
    function errorsFor(crop: Item["thumbnail"]) {
      const fixture = createFixture();
      fixture.top.thumbnail = crop;
      return validate(fixture).errors;
    }

    it("accepts a crop that is larger than the sprite or only overlaps it", () => {
      expect(errorsFor({ x: 50, y: 150, width: 500, height: 600 })).toEqual([]);
      expect(errorsFor({ x: 350, y: 550, width: 200, height: 200 })).toEqual([]);
    });

    it.each([
      [{ x: 0.5, y: 0, width: 10, height: 10 }],
      [{ x: -1, y: 0, width: 10, height: 10 }],
      [{ x: 100, y: 200, width: 0, height: 10 }],
      [{ x: 100, y: 200, width: 10, height: -5 }],
    ])("rejects an empty or fractional crop: %j", (crop) => {
      expect(errorsFor(crop)).toEqual([
        'Thumbnail crop of "top001" must be a non-empty rectangle of whole pixels.',
      ]);
    });

    it("rejects a crop that leaves the document", () => {
      expect(errorsFor({ x: 900, y: 0, width: 200, height: 10 })).toEqual([
        'Thumbnail crop of "top001" lies outside the 1000x2000 document.',
      ]);
      expect(errorsFor({ x: 0, y: 1900, width: 10, height: 200 })).toEqual([
        'Thumbnail crop of "top001" lies outside the 1000x2000 document.',
      ]);
    });

    it("rejects a crop that misses the sprite, since the thumbnail would be empty", () => {
      expect(errorsFor({ x: 800, y: 1500, width: 100, height: 100 })).toEqual([
        'Thumbnail crop of "top001" does not overlap its sprite.',
      ]);
      // Touching edges is not overlapping.
      expect(errorsFor({ x: 400, y: 200, width: 100, height: 100 })).toEqual([
        'Thumbnail crop of "top001" does not overlap its sprite.',
      ]);
    });
  });

  describe("files nothing refers to", () => {
    it("rejects an unused item image and its manifest entry", () => {
      const fixture = createFixture();
      fixture.paths.add("assets/sprites/top009.png");
      fixture.manifest.sprites["assets/sprites/top009.png"] = sprite("top009");
      expect(validate(fixture).errors).toEqual([
        "Source image is not used by the catalog: assets/sprites/top009.png",
        "Sprite manifest entry is not used by the catalog: assets/sprites/top009.png",
      ]);
    });

    it("only warns about an unused background variant", () => {
      const fixture = createFixture();
      fixture.paths.add("assets/sprites/background002.png");
      fixture.manifest.sprites["assets/sprites/background002.png"] = sprite("background002");
      expect(validate(fixture)).toEqual({
        errors: [],
        warnings: [
          "Source image is not used by the catalog: assets/sprites/background002.png",
          "Sprite manifest entry is not used by the catalog: assets/sprites/background002.png",
        ],
      });
    });

    it("rejects a thumbnail that no item uses", () => {
      const fixture = createFixture();
      fixture.paths.add("public/images/thumbnails/pants002.png");
      expect(validate(fixture).errors).toEqual([
        "Thumbnail is not used by any item: public/images/thumbnails/pants002.png",
      ]);
    });

    it("accepts a thumbnail referenced through thumbnailSource", () => {
      const fixture = createFixture();
      fixture.paths.delete("public/images/thumbnails/top001.png");
      fixture.paths.add("public/images/thumbnails/custom-name.png");
      fixture.top.thumbnailSource = "images/thumbnails/custom-name.png";
      expect(validate(fixture).errors).toEqual([]);
    });

    it("rejects an optimized image missing from the manifest", () => {
      const fixture = createFixture();
      fixture.paths.add("public/images/optimized/stale.webp");
      expect(validate(fixture).errors).toEqual([
        "Optimized image is not in the sprite manifest: public/images/optimized/stale.webp",
      ]);
    });
  });
});

describe("file system access", () => {
  const rootDirectory = path.resolve(fileURLToPath(new URL("..", import.meta.url)));
  const files = createFileSystemFiles(rootDirectory);

  it("reads files inside the repository only", () => {
    expect(files.exists("package.json")).toBe(true);
    expect(files.exists("missing-file.txt")).toBe(false);
    expect(files.exists("..")).toBe(false);
    expect(files.exists("../package.json")).toBe(false);
  });

  it("lists a directory, or nothing when it is missing", () => {
    expect(files.list("src/data").length).toBeGreaterThan(0);
    expect(files.list("does/not/exist")).toEqual([]);
  });

  it("finds nothing wrong with the published catalog", () => {
    const { errors, warnings } = validateCatalog({ catalog, manifest: spriteManifest, files });
    expect(errors).toEqual([]);
    // Unused background variants are tolerated, but nothing else may be reported.
    expect(warnings.every((warning) => warning.includes("assets/sprites/background"))).toBe(true);
  });
});
