/**
 * Curated light color palettes used by the build-time project theme.
 * @module data/color-palettes
 */

export type ColorTokenName =
  | "--ink"
  | "--muted"
  | "--paper"
  | "--sky"
  | "--surface-soft"
  | "--rose"
  | "--rose-dark"
  | "--white"
  | "--blue"
  | "--surface-hover"
  | "--surface-selected"
  | "--surface-notice"
  | "--preview-background"
  | "--error"
  | "--scrollbar"
  | "--spinner-track";

export interface ColorPalette {
  label: string;
  tokens: Record<ColorTokenName, string>;
}

export const colorPalettes = {
  "ranma-classic": {
    label: "Ranma classic",
    tokens: {
      "--ink": "#242d42",
      "--muted": "#52657a",
      "--paper": "#fffdfb",
      "--sky": "#85c8f6",
      "--surface-soft": "#edf4fa",
      "--rose": "#c51e42",
      "--rose-dark": "#a31534",
      "--white": "#ffffff",
      "--blue": "#1759a8",
      "--surface-hover": "#dcebf7",
      "--surface-selected": "#fff1f4",
      "--surface-notice": "#fff7f4",
      "--preview-background": "#eee2d2",
      "--error": "#a33443",
      "--scrollbar": "#9eb8ce",
      "--spinner-track": "#d6e0e8",
    },
  },
  "terracotta-studio": {
    label: "Terracotta studio",
    tokens: {
      "--ink": "#392922",
      "--muted": "#65514a",
      "--paper": "#fffaf4",
      "--sky": "#f1ddca",
      "--surface-soft": "#f7ede3",
      "--rose": "#9e3d2f",
      "--rose-dark": "#7c2c23",
      "--white": "#fff9f2",
      "--blue": "#405d66",
      "--surface-hover": "#ebdaca",
      "--surface-selected": "#f5e5df",
      "--surface-notice": "#fff2e8",
      "--preview-background": "#e7d1bf",
      "--error": "#9c3037",
      "--scrollbar": "#b89a83",
      "--spinner-track": "#e2d3c7",
    },
  },
  "botanical-garden": {
    label: "Botanical garden",
    tokens: {
      "--ink": "#26372d",
      "--muted": "#52655a",
      "--paper": "#fafcf7",
      "--sky": "#dce9d6",
      "--surface-soft": "#edf3e9",
      "--rose": "#365f45",
      "--rose-dark": "#2b4b37",
      "--white": "#fbfff8",
      "--blue": "#2f5c68",
      "--surface-hover": "#dde9dd",
      "--surface-selected": "#e5efe2",
      "--surface-notice": "#f3f7ec",
      "--preview-background": "#dde2d0",
      "--error": "#963d3f",
      "--scrollbar": "#9fb59f",
      "--spinner-track": "#d4e0d3",
    },
  },
  "lavender-bloom": {
    label: "Lavender bloom",
    tokens: {
      "--ink": "#352b43",
      "--muted": "#62566f",
      "--paper": "#fdfbff",
      "--sky": "#e7def4",
      "--surface-soft": "#f1ebf7",
      "--rose": "#754369",
      "--rose-dark": "#5d3453",
      "--white": "#fffbff",
      "--blue": "#48558f",
      "--surface-hover": "#e4dcf0",
      "--surface-selected": "#f2e6f2",
      "--surface-notice": "#f8f1f6",
      "--preview-background": "#e2d9e8",
      "--error": "#9d3648",
      "--scrollbar": "#b1a2c4",
      "--spinner-track": "#ddd5e5",
    },
  },
  "coastal-teal": {
    label: "Coastal teal",
    tokens: {
      "--ink": "#20343c",
      "--muted": "#4e6268",
      "--paper": "#f8fcfb",
      "--sky": "#cde7e3",
      "--surface-soft": "#e7f2f0",
      "--rose": "#a33349",
      "--rose-dark": "#812638",
      "--white": "#f8ffff",
      "--blue": "#14616a",
      "--surface-hover": "#d6e8e5",
      "--surface-selected": "#f5e5e7",
      "--surface-notice": "#f0f7f4",
      "--preview-background": "#d6e3de",
      "--error": "#9b3040",
      "--scrollbar": "#94b6b2",
      "--spinner-track": "#cbddd9",
    },
  },
  "sunset-coral": {
    label: "Sunset coral",
    tokens: {
      "--ink": "#3d2a24",
      "--muted": "#65514a",
      "--paper": "#fffaf4",
      "--sky": "#f5deca",
      "--surface-soft": "#fff0e2",
      "--rose": "#a73c31",
      "--rose-dark": "#873027",
      "--white": "#fffaf4",
      "--blue": "#70422f",
      "--surface-hover": "#f0dfd0",
      "--surface-selected": "#fae6de",
      "--surface-notice": "#fff2e7",
      "--preview-background": "#ead1bc",
      "--error": "#9d3037",
      "--scrollbar": "#c99d82",
      "--spinner-track": "#e2d0c2",
    },
  },
  "citrus-grove": {
    label: "Citrus grove",
    tokens: {
      "--ink": "#323621",
      "--muted": "#5e6049",
      "--paper": "#fcfdf4",
      "--sky": "#ebedc9",
      "--surface-soft": "#f2f2dc",
      "--rose": "#5d6a28",
      "--rose-dark": "#46521d",
      "--white": "#fffff3",
      "--blue": "#3c5935",
      "--surface-hover": "#e1e5c5",
      "--surface-selected": "#f2ebcd",
      "--surface-notice": "#f7f4dd",
      "--preview-background": "#e5dfc2",
      "--error": "#91383a",
      "--scrollbar": "#b0b386",
      "--spinner-track": "#dadbb9",
    },
  },
  "berry-rose": {
    label: "Berry rose",
    tokens: {
      "--ink": "#3c2735",
      "--muted": "#695462",
      "--paper": "#fff9fc",
      "--sky": "#f1dce7",
      "--surface-soft": "#f8ecf2",
      "--rose": "#8c2e55",
      "--rose-dark": "#702043",
      "--white": "#fffafd",
      "--blue": "#54334d",
      "--surface-hover": "#eedae6",
      "--surface-selected": "#f6e2ec",
      "--surface-notice": "#fff0f4",
      "--preview-background": "#e8d8de",
      "--error": "#96303f",
      "--scrollbar": "#c39aad",
      "--spinner-track": "#e3d2dc",
    },
  },
  "glacier-blue": {
    label: "Glacier blue",
    tokens: {
      "--ink": "#243447",
      "--muted": "#50657a",
      "--paper": "#fbfdff",
      "--sky": "#d8e9f7",
      "--surface-soft": "#ecf4fb",
      "--rose": "#235b88",
      "--rose-dark": "#19496f",
      "--white": "#fbfdff",
      "--blue": "#126477",
      "--surface-hover": "#dceaf5",
      "--surface-selected": "#e3eef7",
      "--surface-notice": "#f1f8fc",
      "--preview-background": "#d6e1ea",
      "--error": "#983742",
      "--scrollbar": "#9db9d0",
      "--spinner-track": "#d3dfe8",
    },
  },
  "plum-saffron": {
    label: "Plum & saffron",
    tokens: {
      "--ink": "#36283d",
      "--muted": "#615366",
      "--paper": "#fffbf5",
      "--sky": "#efe2c8",
      "--surface-soft": "#f7eedc",
      "--rose": "#704061",
      "--rose-dark": "#57314b",
      "--white": "#fffcf7",
      "--blue": "#554d68",
      "--surface-hover": "#eae0c9",
      "--surface-selected": "#f1e4e6",
      "--surface-notice": "#f9f1e5",
      "--preview-background": "#e6d8c6",
      "--error": "#963744",
      "--scrollbar": "#bfaf96",
      "--spinner-track": "#e0d7c8",
    },
  },
} satisfies Record<string, ColorPalette>;

export type ColorPaletteId = keyof typeof colorPalettes;
