/**
 * Resolves the build-time color palette selected in project configuration.
 * @module data/project-theme
 */

import projectConfig from "./project-config.json";
import { colorPalettes } from "./color-palettes";

const paletteId = projectConfig.appearance.paletteId;
const selectedPalette = Object.entries(colorPalettes).find(
  ([id]) => id === paletteId,
);

if (!selectedPalette) {
  const available = Object.keys(colorPalettes).join(", ");
  throw new Error(
    `Unknown color palette "${paletteId}". Choose one of: ${available}.`,
  );
}

export default selectedPalette[1];
