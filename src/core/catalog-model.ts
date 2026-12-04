/**
 * Validates raw catalog outfits and resolves them into selectable presets.
 * Depends only on shared data contracts; exports preset creation and lookup helpers.
 * @module core/catalog-model
 */

import type { Catalog, CategoryId, Item, Look, OutfitPreset, ProjectData } from "../types";

const NUMERIC_PRESET_ID_PATTERN = /^[0-9]+$/;
const NUMERIC_ITEM_SUFFIX_PATTERN = /[0-9]+$/;

/** Validate that the scene draw order contains the base and every category exactly once. */
export function validateProjectComposition(
  catalog: Catalog,
  composition: ProjectData["composition"],
): void {
  if (!composition || !Array.isArray(composition.layers)) {
    throw new Error("Project composition layers must be an array.");
  }

  const categoryIds = new Set(catalog.categories.map(({ id }) => id));
  const seenCategories = new Set<string>();
  let baseCount = 0;
  for (const [index, layer] of composition.layers.entries()) {
    if (!layer || typeof layer !== "object") {
      throw new Error(`Invalid project composition entry at position ${index + 1}.`);
    }
    if (layer.type === "base") {
      baseCount += 1;
      if (baseCount > 1) {
        throw new Error("Project composition must include the base exactly once.");
      }
      continue;
    }
    if (layer.type !== "category" || typeof layer.category !== "string") {
      throw new Error(`Invalid project composition entry at position ${index + 1}.`);
    }
    if (!categoryIds.has(layer.category)) {
      throw new Error(`Unknown category "${layer.category}" in project composition.`);
    }
    if (seenCategories.has(layer.category)) {
      throw new Error(`Category "${layer.category}" is duplicated in project composition.`);
    }
    seenCategories.add(layer.category);
  }
  if (baseCount !== 1) {
    throw new Error("Project composition must include the base exactly once.");
  }
  for (const { id } of catalog.categories) {
    if (!seenCategories.has(id)) {
      throw new Error(`Category "${id}" is missing from project composition.`);
    }
  }

  const shadow = composition.shadow;
  if (
    shadow !== undefined &&
    (typeof shadow !== "object" ||
      shadow === null ||
      !Number.isFinite(shadow.x) ||
      !Number.isFinite(shadow.y) ||
      !Number.isFinite(shadow.radiusX) ||
      !Number.isFinite(shadow.radiusY) ||
      shadow.radiusX <= 0 ||
      shadow.radiusY <= 0 ||
      typeof shadow.fillStyle !== "string" ||
      !shadow.fillStyle.trim())
  ) {
    throw new Error("Project composition shadow must have finite geometry and a fill style.");
  }
}

function validateWardrobeRules(catalog: Catalog): [CategoryId, CategoryId][] {
  if (!Array.isArray(catalog.categories)) {
    throw new Error("Catalog categories must be an array.");
  }
  const categoryIds = new Set<string>();
  for (const category of catalog.categories) {
    const id = category?.id;
    if (typeof id !== "string" || !id.trim() || categoryIds.has(id)) {
      throw new Error(`Category ID is missing or duplicated: ${id || "(empty)"}.`);
    }
    categoryIds.add(id);
  }

  if (catalog.requiredCategories !== undefined && !Array.isArray(catalog.requiredCategories)) {
    throw new Error("Catalog requiredCategories must be an array.");
  }
  const requiredCategories = catalog.requiredCategories ?? [];
  const seenRequired = new Set<string>();
  for (const category of requiredCategories) {
    if (!categoryIds.has(category)) {
      throw new Error(`Unknown required category "${category}".`);
    }
    if (seenRequired.has(category)) {
      throw new Error(`Required category "${category}" is declared more than once.`);
    }
    seenRequired.add(category);
  }

  if (
    catalog.requiredCategoryGroups !== undefined &&
    !Array.isArray(catalog.requiredCategoryGroups)
  ) {
    throw new Error("Catalog requiredCategoryGroups must be an array.");
  }
  const requiredCategoryGroups = catalog.requiredCategoryGroups ?? [];
  for (const [index, group] of requiredCategoryGroups.entries()) {
    if (!Array.isArray(group) || group.length === 0) {
      throw new Error(`Required category group ${index + 1} must not be empty.`);
    }
    const seenGroup = new Set<string>();
    for (const category of group) {
      if (!categoryIds.has(category)) {
        throw new Error(`Unknown category "${category}" in required category group ${index + 1}.`);
      }
      if (seenGroup.has(category)) {
        throw new Error(
          `Category "${category}" is duplicated in required category group ${index + 1}.`,
        );
      }
      seenGroup.add(category);
    }
  }

  if (
    catalog.incompatibleCategories !== undefined &&
    !Array.isArray(catalog.incompatibleCategories)
  ) {
    throw new Error("Catalog incompatibleCategories must be an array.");
  }
  const incompatibleCategories = catalog.incompatibleCategories ?? [];
  const incompatibleKeys = new Set<string>();
  const exclusions = new Map<string, Set<string>>();
  for (const pair of incompatibleCategories) {
    if (!Array.isArray(pair) || pair.length !== 2) {
      throw new Error(`Invalid incompatibleCategories entry: ${JSON.stringify(pair)}.`);
    }
    const [first, second] = pair;
    if (
      typeof first !== "string" ||
      typeof second !== "string" ||
      !categoryIds.has(first) ||
      !categoryIds.has(second) ||
      first === second
    ) {
      throw new Error(`Invalid incompatibleCategories entry: ${JSON.stringify(pair)}.`);
    }
    const key = [first, second].sort().join("\u0000");
    if (incompatibleKeys.has(key)) {
      throw new Error(`Duplicate incompatibleCategories entry: ${JSON.stringify(pair)}.`);
    }
    incompatibleKeys.add(key);
    exclusions.set(first, new Set([...(exclusions.get(first) ?? []), second]));
    exclusions.set(second, new Set([...(exclusions.get(second) ?? []), first]));
  }

  for (const category of requiredCategories) {
    for (const excluded of exclusions.get(category) ?? []) {
      if (seenRequired.has(excluded)) {
        throw new Error(
          `Required categories "${category}" and "${excluded}" are mutually exclusive.`,
        );
      }
    }
  }

  const canSatisfyGroups = (index: number, selected: Set<string>): boolean => {
    if (index === requiredCategoryGroups.length) return true;
    const group = requiredCategoryGroups[index];
    if (group.some((category) => selected.has(category))) {
      return canSatisfyGroups(index + 1, selected);
    }

    return group.some((category) => {
      if ([...(exclusions.get(category) ?? [])].some((excluded) => selected.has(excluded))) {
        return false;
      }
      const nextSelected = new Set(selected);
      nextSelected.add(category);
      return canSatisfyGroups(index + 1, nextSelected);
    });
  };
  if (!canSatisfyGroups(0, new Set(requiredCategories))) {
    throw new Error(
      "Wardrobe requirements cannot be satisfied with the declared incompatible categories.",
    );
  }

  return incompatibleCategories;
}

/** Return the unmet required categories and alternatives for a proposed look. */
export function getLookRequirementErrors(catalog: Catalog, look: Readonly<Look>): string[] {
  const errors = (catalog.requiredCategories ?? [])
    .filter((category) => !look[category])
    .map((category) => `Required category "${category}" must have a selected item.`);
  for (const group of catalog.requiredCategoryGroups ?? []) {
    if (!group.some((category) => look[category])) {
      errors.push(
        `At least one category in required group (${group.map((category) => `"${category}"`).join(", ")}) must have a selected item.`,
      );
    }
  }
  return errors;
}

/** Whether removing a category's item would keep all configured requirements satisfied. */
export function canRemoveCategory(
  catalog: Catalog,
  look: Readonly<Look>,
  category: CategoryId,
): boolean {
  return getLookRequirementErrors(catalog, { ...look, [category]: null }).length === 0;
}

/**
 * List the categories that cannot be worn together with the given one, from the catalog's
 * `incompatibleCategories` pairs. Each pair applies in both directions.
 */
export function getExcludedCategories(catalog: Catalog, categoryId: CategoryId): CategoryId[] {
  const excluded: CategoryId[] = [];
  for (const [first, second] of catalog.incompatibleCategories ?? []) {
    if (first === categoryId) {
      excluded.push(second);
    } else if (second === categoryId) {
      excluded.push(first);
    }
  }
  return excluded;
}

/**
 * Validate wardrobe rules, resolve item references and fill empty categories.
 * Presets must satisfy required categories/groups and incompatible category pairs.
 * @throws If the catalog's rules are invalid or unsatisfiable, or an outfit has
 *   invalid references, conflicts or unmet requirements.
 */
export function createOutfitPresets(catalog: Catalog): OutfitPreset[] {
  const incompatibleCategories = validateWardrobeRules(catalog);
  if (!Array.isArray(catalog.items)) {
    throw new Error("Catalog items must be an array.");
  }
  const outfitCategories = new Set<string>(catalog.categories.map((category) => category.id));
  const itemIds = new Set<string>();
  for (const item of catalog.items) {
    if (!item || typeof item !== "object") {
      throw new Error("Catalog items must contain item objects.");
    }
    if (!item.id || itemIds.has(item.id)) {
      throw new Error(`Item ID is missing or duplicated: ${item.id || "(empty)"}.`);
    }
    itemIds.add(item.id);
    if (!outfitCategories.has(item.category)) {
      throw new Error(`Item "${item.id}" uses unknown category "${item.category}".`);
    }
    if (item.hairPosition !== undefined) {
      if (item.category !== "hair") {
        throw new Error(`Item "${item.id}" has hairPosition but is not in the hair category.`);
      }
      if (item.hairPosition !== "front" && item.hairPosition !== "back") {
        throw new Error(`Item "${item.id}" has invalid hairPosition "${item.hairPosition}".`);
      }
    }
  }
  if (!Array.isArray(catalog.outfits)) {
    throw new Error("Catalog outfits must be an array.");
  }
  const outfitIds = new Set<string>();
  for (const outfit of catalog.outfits) {
    if (!outfit || typeof outfit !== "object") {
      throw new Error("Catalog outfits must contain outfit objects.");
    }
    if ("hairPosition" in outfit) {
      throw new Error(`Outfit "${outfit.id}" has a legacy hairPosition; move it to its hair item.`);
    }
    if (typeof outfit.id !== "string" || !NUMERIC_PRESET_ID_PATTERN.test(outfit.id)) {
      throw new Error(
        `Outfit ID must contain only ASCII digits: ${String(outfit.id) || "(empty)"}.`,
      );
    }
    if (outfitIds.has(outfit.id)) {
      throw new Error(`Outfit ID is duplicated: ${outfit.id}.`);
    }
    outfitIds.add(outfit.id);
  }
  const itemsById = new Map(catalog.items.map((item) => [item.id, item]));

  return catalog.outfits.map((outfit) => {
    if (!outfit.items || typeof outfit.items !== "object" || Array.isArray(outfit.items)) {
      throw new Error(`Outfit "${outfit.id}" must define items by category.`);
    }
    const look: Look = Object.fromEntries(
      [...outfitCategories].map((category) => [category, null]),
    );
    const items: Item[] = [];

    for (const [category, itemId] of Object.entries(outfit.items)) {
      if (!outfitCategories.has(category)) {
        throw new Error(`Unknown category "${category}" in outfit "${outfit.id}".`);
      }

      if (typeof itemId !== "string") {
        throw new Error(`Unknown item "${itemId}" in outfit "${outfit.id}".`);
      }
      const item = itemsById.get(itemId);
      if (!item) {
        throw new Error(`Unknown item "${itemId}" in outfit "${outfit.id}".`);
      }

      if (item.category !== category) {
        throw new Error(
          `Item "${item.id}" belongs to "${item.category}", not "${category}" in outfit "${outfit.id}".`,
        );
      }
      if (!NUMERIC_ITEM_SUFFIX_PATTERN.test(item.id)) {
        throw new Error(
          `Item "${item.id}" selected in outfit "${outfit.id}" must end with ASCII digits.`,
        );
      }

      look[category] = item.id;
      items.push(item);
    }

    for (const [first, second] of incompatibleCategories) {
      if (look[first] && look[second]) {
        throw new Error(
          `Outfit "${outfit.id}" combines ${first} and ${second}, which are mutually exclusive.`,
        );
      }
    }

    const requirementErrors = getLookRequirementErrors(catalog, look);
    if (requirementErrors.length) {
      throw new Error(
        `Outfit "${outfit.id}" does not satisfy wardrobe requirements: ${requirementErrors.join(" ")}`,
      );
    }

    return { id: outfit.id, label: outfit.label, items, look };
  });
}

/**
 * Return the preferred look, or the first preset's look if it is unavailable.
 * Callers without a project-specific preference explicitly get the first preset.
 * @returns No look when the preset list is empty.
 */
export function getDefaultOutfitLook(
  outfitPresets: OutfitPreset[],
  preferredId?: string,
): Look | undefined {
  return (
    (preferredId === undefined
      ? undefined
      : outfitPresets.find((preset) => String(preset.id) === String(preferredId))?.look) ??
    outfitPresets[0]?.look
  );
}

/**
 * Return the preferred or first look, requiring at least one valid preset.
 * @throws If no complete outfit is available.
 */
export function requireDefaultOutfitLook(
  outfitPresets: OutfitPreset[],
  preferredId?: string,
): Look {
  const look = getDefaultOutfitLook(outfitPresets, preferredId);
  if (!look) {
    throw new Error("No complete outfits are available.");
  }
  return look;
}

/**
 * Resolve the build-time defaults and reject references missing from the project catalog.
 * A null preferred preset starts with an empty look.
 * @throws If the configured initial category or preferred preset does not exist.
 */
export function resolveProjectDefaults(project: ProjectData, outfitPresets: OutfitPreset[]) {
  const { catalog, defaults } = project;
  validateProjectComposition(catalog, project.composition);
  if (
    catalog.categories.length === 0
      ? defaults.initialCategory !== null
      : !catalog.categories.some(({ id }) => id === defaults.initialCategory)
  ) {
    throw new Error(
      `Project initial category "${defaults.initialCategory}" is not present in the catalog.`,
    );
  }

  if (defaults.preferredPresetId === null) {
    return {
      defaultOutfit: {},
      initialCategory: defaults.initialCategory,
    };
  }

  const preset = findPresetById(outfitPresets, defaults.preferredPresetId);
  if (!preset) {
    throw new Error(
      `Project preferred preset "${defaults.preferredPresetId}" is not present in the catalog.`,
    );
  }

  return {
    defaultOutfit: preset.look,
    initialCategory: defaults.initialCategory,
  };
}

/** Find a preset after normalizing its ID to a string. */
export function findPresetById(
  outfitPresets: OutfitPreset[],
  id: string | number,
): OutfitPreset | undefined {
  const normalizedId = String(id);
  return outfitPresets.find((preset) => String(preset.id) === normalizedId);
}

/** Match every catalog category, including empty selections, against a live look. */
export function getMatchingOutfit(
  catalog: Catalog,
  outfitPresets: OutfitPreset[],
  outfit: Readonly<Look>,
): OutfitPreset | undefined {
  return outfitPresets.find((preset) =>
    catalog.categories.every(
      (category) => (outfit[category.id] ?? null) === (preset.look[category.id] ?? null),
    ),
  );
}
