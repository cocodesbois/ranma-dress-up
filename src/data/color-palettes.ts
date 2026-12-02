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
      "--sky": "#f1d2bd",
      "--surface-soft": "#f7ede3",
      "--rose": "#9e3d2f",
      "--rose-dark": "#7c2c23",
      "--white": "#fff9f2",
      "--blue": "#235d70",
      "--surface-hover": "#d9e8e8",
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
      "--ink": "#1d3124",
      "--muted": "#4c6054",
      "--paper": "#f6f4e8",
      "--sky": "#bacec1",
      "--surface-soft": "#e3ece4",
      "--rose": "#a4471a",
      "--rose-dark": "#843513",
      "--white": "#fffdf5",
      "--blue": "#28543b",
      "--surface-hover": "#d0e1d3",
      "--surface-selected": "#f9e3d2",
      "--surface-notice": "#faeadc",
      "--preview-background": "#d8dfce",
      "--error": "#963d3f",
      "--scrollbar": "#e59560",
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
      "--rose": "#80510e",
      "--rose-dark": "#663e09",
      "--white": "#fffbff",
      "--blue": "#554387",
      "--surface-hover": "#e4dcf0",
      "--surface-selected": "#faebc9",
      "--surface-notice": "#faf0d9",
      "--preview-background": "#e2d9e8",
      "--error": "#9d3648",
      "--scrollbar": "#c5a15e",
      "--spinner-track": "#ddd5e5",
    },
  },
  "coastal-teal": {
    label: "Coastal teal",
    tokens: {
      "--ink": "#20343c",
      "--muted": "#4e6268",
      "--paper": "#f8fcfb",
      "--sky": "#b9e0db",
      "--surface-soft": "#e7f2f0",
      "--rose": "#a33349",
      "--rose-dark": "#812638",
      "--white": "#f8ffff",
      "--blue": "#14616a",
      "--surface-hover": "#d6e8e5",
      "--surface-selected": "#fae1dc",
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
      "--sky": "#f3cdbf",
      "--surface-soft": "#fff0e2",
      "--rose": "#a73c31",
      "--rose-dark": "#873027",
      "--white": "#fffaf4",
      "--blue": "#275b7b",
      "--surface-hover": "#deebee",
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
      "--sky": "#ece6a8",
      "--surface-soft": "#f2f2dc",
      "--rose": "#703e79",
      "--rose-dark": "#572e60",
      "--white": "#fffff3",
      "--blue": "#3c5935",
      "--surface-hover": "#e1e5c5",
      "--surface-selected": "#f2e3f1",
      "--surface-notice": "#f7edf5",
      "--preview-background": "#e5dfc2",
      "--error": "#91383a",
      "--scrollbar": "#aa83b1",
      "--spinner-track": "#dadbb9",
    },
  },
  "berry-rose": {
    label: "Berry rose",
    tokens: {
      "--ink": "#3c2735",
      "--muted": "#695462",
      "--paper": "#fff9fc",
      "--sky": "#f2cfdf",
      "--surface-soft": "#e9f2ea",
      "--rose": "#8c2e55",
      "--rose-dark": "#702043",
      "--white": "#fffafd",
      "--blue": "#28614e",
      "--surface-hover": "#d8e9dc",
      "--surface-selected": "#f6e2ec",
      "--surface-notice": "#fff0f4",
      "--preview-background": "#e8d8de",
      "--error": "#96303f",
      "--scrollbar": "#8fae9a",
      "--spinner-track": "#e3d2dc",
    },
  },
  "glacier-blue": {
    label: "Glacier blue",
    tokens: {
      "--ink": "#243447",
      "--muted": "#50657a",
      "--paper": "#fbfdff",
      "--sky": "#c4deef",
      "--surface-soft": "#ecf4fb",
      "--rose": "#994518",
      "--rose-dark": "#78330f",
      "--white": "#fbfdff",
      "--blue": "#205978",
      "--surface-hover": "#dceaf5",
      "--surface-selected": "#fae7d6",
      "--surface-notice": "#fdf1e5",
      "--preview-background": "#d6e1ea",
      "--error": "#983742",
      "--scrollbar": "#c7976f",
      "--spinner-track": "#d3dfe8",
    },
  },
  "plum-saffron": {
    label: "Plum & saffron",
    tokens: {
      "--ink": "#36283d",
      "--muted": "#615366",
      "--paper": "#fffbf5",
      "--sky": "#efdaa2",
      "--surface-soft": "#f7eedc",
      "--rose": "#704061",
      "--rose-dark": "#57314b",
      "--white": "#fffcf7",
      "--blue": "#4c416d",
      "--surface-hover": "#eae0c9",
      "--surface-selected": "#f4e4ee",
      "--surface-notice": "#f9f1e5",
      "--preview-background": "#e6d8c6",
      "--error": "#963744",
      "--scrollbar": "#bfaf96",
      "--spinner-track": "#e0d7c8",
    },
  },
} satisfies Record<string, ColorPalette>;

export type ColorPaletteId = keyof typeof colorPalettes;
