/**
 * Placeholder manifest; the sprite optimizer generates the real sample manifest.
 * @module data/sprite-manifest
 */

import type * as Types from "../../../src/types";

// Keep this initial object parseable by the Python optimizer before generation.
// prettier-ignore
const spriteManifest: Types.SpriteManifest = {
  "version": 1,
  "document": { "width": 1024, "height": 1536 },
  "settings": { "scale": 0.5, "quality": 85, "lossless": false },
  "sprites": {}
};

export default spriteManifest;
