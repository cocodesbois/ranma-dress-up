/**
 * Shared data contracts for the catalog, store, controllers and renderer.
 * Paths identify source assets relative to the repository or public root.
 */

/** Project-defined wardrobe category identifier. */
export type CategoryId = string;

/** Category IDs mapped to the selected item; null or omitted when nothing is selected. */
export type Look = Partial<Record<CategoryId, string | null>>;

/** Transform in Photoshop document pixels. */
export interface Placement {
  x: number;
  y: number;
  scale: number;
  regX: number;
  regY: number;
}

/** Rectangle in Photoshop document pixels, not optimized-image pixels. */
export interface Crop {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Base character or wearable layer, resolved through the sprite manifest. */
export interface Layer {
  id: string;
  label: string;
  source: string;
  placement: Placement;
}

/** Wearable catalog entry. Legacy entries may use the default thumbnail URL. */
export interface Item extends Layer {
  category: CategoryId;
  thumbnail: Crop;
  thumbnailSource?: string;
  hairPosition?: HairPosition;
}

export interface Category {
  id: CategoryId;
  label: string;
}

/** Raw preset mapping; omitted categories are empty. */
export interface Outfit {
  id: string;
  label: string;
  items: Partial<Record<CategoryId, string>>;
}

/** Whether the selected hair sprite renders over or under the outfit layers. */
export type HairPosition = "front" | "back";

export interface Catalog {
  backgrounds: { id: string; label: string; source: string }[];
  bases: Layer[];
  categories: Category[];
  requiredCategories?: CategoryId[];
  requiredCategoryGroups?: CategoryId[][];
  incompatibleCategories?: [CategoryId, CategoryId][];
  items: Item[];
  outfits: Outfit[];
}

/** Build-time project catalog and the defaults used by startup and Reset. */
export interface ProjectData {
  catalog: Catalog;
  defaults: {
    preferredPresetId: string | null;
    initialCategory: CategoryId | null;
  };
  composition: {
    layers: CompositionLayer[];
    shadow?: SceneShadow;
  };
}

/** An entry in the project-defined scene draw order. */
export type CompositionLayer = { type: "base" } | { type: "category"; category: CategoryId };

/** Optional floor shadow geometry and paint style, in document pixels. */
export interface SceneShadow {
  x: number;
  y: number;
  radiusX: number;
  radiusY: number;
  fillStyle: string;
}

/** Validated preset with resolved wearables and a complete selection map. */
export interface OutfitPreset {
  id: string;
  label: string;
  items: Item[];
  look: Look;
}

/** Generated manifest; file URLs are relative to the Vite public root. */
export interface SpriteManifest {
  version: number;
  document: { width: number; height: number };
  settings: { scale: number; quality: number; lossless: boolean };
  sprites: Record<string, Crop & { file: string; sourceHash: string }>;
}

/** Decoded image and its crop in document pixels; scale maps to decoded pixels. */
export interface Sprite extends Crop {
  image: HTMLImageElement;
  scale: number;
}
