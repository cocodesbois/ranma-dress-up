/**
 * Current Ranma wardrobe draw order, from the lowest layer to the highest.
 * Has no dependencies; exports the draw order.
 * @module data/layer-order
 */

/**
 * Ranma's categories in draw order. This list is independent from catalog category IDs and
 * their display order; project category IDs are validated against the catalog at runtime.
 */
export const layerOrder = [
  "bras",
  "slips",
  "tights",
  "bodysuits",
  "pants",
  "tops",
  "gloves",
  "jumpsuits",
  "shoes",
  "dresses",
  "aprons",
  "hair",
  "hats",
  "glasses",
  "necklace",
  "bracelets",
  "accessories",
] as const;
