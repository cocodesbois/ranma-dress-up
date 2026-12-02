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
  tokens: Record<ColorTokenName, string> &
    Partial<
      Record<
        | "--accent-ink"
        | "--blue-ink"
        | "--primary-foreground"
        | "--primary-hover"
        | "--panel-background",
        string
      >
    >;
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
    label: "Sage and orange",
    tokens: {
      "--ink": "#1d3124",
      "--muted": "#4a6050",
      "--paper": "#ffffff",
      "--sky": "#bacec1",
      "--surface-soft": "#f6f4e8",
      "--rose": "#e59560",
      "--rose-dark": "#15291c",
      "--white": "#ffffff",
      "--blue": "#e59560",
      "--surface-hover": "#e9e6d7",
      "--surface-selected": "#fcefe5",
      "--surface-notice": "#e7f0e9",
      "--preview-background": "#e2e5d9",
      "--error": "#9c3037",
      "--scrollbar": "#839e8a",
      "--spinner-track": "#d8e0d6",
      "--accent-ink": "#1d3124",
      "--blue-ink": "#1d3124",
      "--primary-hover": "#a4471a",
      "--panel-background": "#f0eee3",
    },
  },
  "botanical-garden": {
    label: "Sage and coral",
    tokens: {
      "--ink": "#14201b",
      "--muted": "#425750",
      "--paper": "#ffffff",
      "--sky": "#748b6f",
      "--surface-soft": "#c3cbd6",
      "--rose": "#d05663",
      "--rose-dark": "#853443",
      "--white": "#ffffff",
      "--blue": "#2a403d",
      "--surface-hover": "#b4bfcc",
      "--surface-selected": "#fae7e9",
      "--surface-notice": "#faecec",
      "--preview-background": "#d6dddb",
      "--error": "#9b3040",
      "--scrollbar": "#748b6f",
      "--spinner-track": "#d9e0dc",
      "--accent-ink": "#963743",
      "--primary-hover": "#bf4a58",
      "--panel-background": "#dbe1e3",
    },
  },
  "lavender-bloom": {
    label: "Mauve and sage",
    tokens: {
      "--ink": "#27332d",
      "--muted": "#4c5c53",
      "--paper": "#ffffff",
      "--sky": "#94a7ae",
      "--surface-soft": "#f4f2f3",
      "--rose": "#c0a9bd",
      "--rose-dark": "#594558",
      "--white": "#ffffff",
      "--blue": "#64766a",
      "--surface-hover": "#e3dce2",
      "--surface-selected": "#f1e7ef",
      "--surface-notice": "#f4ecf2",
      "--preview-background": "#e6e3e5",
      "--error": "#983e4a",
      "--scrollbar": "#94a7ae",
      "--spinner-track": "#e2dce1",
      "--accent-ink": "#594558",
      "--primary-foreground": "#27332d",
      "--primary-hover": "#ad97aa",
    },
  },
  "coastal-teal": {
    label: "Aqua and orange",
    tokens: {
      "--ink": "#31525b",
      "--muted": "#4a6369",
      "--paper": "#ffffff",
      "--sky": "#b3dee5",
      "--surface-soft": "#fae6b1",
      "--rose": "#ffa101",
      "--rose-dark": "#73400c",
      "--white": "#ffffff",
      "--blue": "#ffa101",
      "--surface-hover": "#efd8a0",
      "--surface-selected": "#fff0db",
      "--surface-notice": "#fff0db",
      "--preview-background": "#e4e6d9",
      "--error": "#9b3040",
      "--scrollbar": "#b78838",
      "--spinner-track": "#dfd6c6",
      "--accent-ink": "#73400c",
      "--blue-ink": "#31525b",
      "--primary-hover": "#9d5300",
      "--panel-background": "#fff5df",
    },
  },
  "sunset-coral": {
    label: "Peach and slate",
    tokens: {
      "--ink": "#172426",
      "--muted": "#4a5b5e",
      "--paper": "#ffffff",
      "--sky": "#7d8e95",
      "--surface-soft": "#fbe0c3",
      "--rose": "#ffbb98",
      "--rose-dark": "#734333",
      "--white": "#ffffff",
      "--blue": "#344648",
      "--surface-hover": "#f3d0b1",
      "--surface-selected": "#fff1e9",
      "--surface-notice": "#fff1e9",
      "--preview-background": "#e9d8ca",
      "--error": "#9d3037",
      "--scrollbar": "#7d8e95",
      "--spinner-track": "#e3d4c8",
      "--accent-ink": "#734333",
      "--primary-foreground": "#273a3c",
      "--primary-hover": "#e7a987",
      "--panel-background": "#f4e9dc",
    },
  },
  "citrus-grove": {
    label: "Lemon and rose",
    tokens: {
      "--ink": "#192f01",
      "--muted": "#4c5c37",
      "--paper": "#ffffff",
      "--sky": "#ded369",
      "--surface-soft": "#f8efea",
      "--rose": "#e0475b",
      "--rose-dark": "#92303e",
      "--white": "#ffffff",
      "--blue": "#e0475b",
      "--surface-hover": "#eadeda",
      "--surface-selected": "#fff0ef",
      "--surface-notice": "#fff0ef",
      "--preview-background": "#ebe4d9",
      "--error": "#91383a",
      "--scrollbar": "#a59b42",
      "--spinner-track": "#e3dcd4",
      "--accent-ink": "#92303e",
      "--blue-ink": "#192f01",
      "--primary-hover": "#b83447",
      "--panel-background": "#f2e6df",
    },
  },
  "berry-rose": {
    label: "Blue and berry",
    tokens: {
      "--ink": "#2b262d",
      "--muted": "#5c515b",
      "--paper": "#ffffff",
      "--sky": "#647295",
      "--surface-soft": "#f2ebe5",
      "--rose": "#9f496e",
      "--rose-dark": "#74334d",
      "--white": "#ffffff",
      "--blue": "#9f496e",
      "--surface-hover": "#e3d9d4",
      "--surface-selected": "#f9eaf0",
      "--surface-notice": "#f7ebef",
      "--preview-background": "#e4deda",
      "--error": "#96303f",
      "--scrollbar": "#9f496e",
      "--spinner-track": "#e1d8dd",
      "--blue-ink": "#2b262d",
      "--panel-background": "#e8dfd9",
    },
  },
  "glacier-blue": {
    label: "Rose and sunshine",
    tokens: {
      "--ink": "#31383f",
      "--muted": "#505b65",
      "--paper": "#ffffff",
      "--sky": "#fedd89",
      "--surface-soft": "#f2e9eb",
      "--rose": "#dd8ea4",
      "--rose-dark": "#843a52",
      "--white": "#ffffff",
      "--blue": "#dd8ea4",
      "--surface-hover": "#e3d8db",
      "--surface-selected": "#f9e9ee",
      "--surface-notice": "#faedf0",
      "--preview-background": "#e9e3df",
      "--error": "#983742",
      "--scrollbar": "#b86f84",
      "--spinner-track": "#e4d8dc",
      "--accent-ink": "#843a52",
      "--blue-ink": "#31383f",
      "--primary-hover": "#9d425f",
      "--panel-background": "#eadddf",
    },
  },
  "plum-saffron": {
    label: "Blush and navy",
    tokens: {
      "--ink": "#2f365f",
      "--muted": "#505b64",
      "--paper": "#ffffff",
      "--sky": "#febeb0",
      "--surface-soft": "#f7f1ed",
      "--rose": "#2f365f",
      "--rose-dark": "#202846",
      "--white": "#ffffff",
      "--blue": "#3d5a5b",
      "--surface-hover": "#e9ded8",
      "--surface-selected": "#e9f1f0",
      "--surface-notice": "#f0edf5",
      "--preview-background": "#eadfdc",
      "--error": "#963744",
      "--scrollbar": "#3d5a5b",
      "--spinner-track": "#e0d7d7",
      "--panel-background": "#eee2dc",
    },
  },
  "aqua-depth": {
    label: "Aqua depth",
    tokens: {
      "--ink": "#072a40",
      "--muted": "#41606a",
      "--paper": "#ffffff",
      "--sky": "#18b7be",
      "--surface-soft": "#f9f7f0",
      "--rose": "#072a40",
      "--rose-dark": "#052334",
      "--white": "#ffffff",
      "--blue": "#178ca4",
      "--surface-hover": "#e9eee9",
      "--surface-selected": "#e4f0f3",
      "--surface-notice": "#e4f3f4",
      "--preview-background": "#dfedeb",
      "--error": "#963744",
      "--scrollbar": "#178ca4",
      "--spinner-track": "#d7e5e3",
      "--blue-ink": "#072a40",
      "--panel-background": "#edf0eb",
    },
  },
} satisfies Record<string, ColorPalette>;

export type ColorPaletteId = keyof typeof colorPalettes;
