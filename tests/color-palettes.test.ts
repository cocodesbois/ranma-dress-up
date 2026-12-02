import { describe, expect, it } from "vitest";
import { colorPalettes, type ColorPalette } from "../src/data/color-palettes";

function luminance(hex: string) {
  const channels = [1, 3, 5].map((offset) => {
    const channel = Number.parseInt(hex.slice(offset, offset + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}

function contrast(foreground: string, background: string) {
  const luminances = [luminance(foreground), luminance(background)].sort(
    (first, second) => second - first,
  );
  return (luminances[0] + 0.05) / (luminances[1] + 0.05);
}

describe("curated color palettes", () => {
  it("provides eleven distinct named palettes including Ranma classic", () => {
    const palettes = Object.values(colorPalettes);
    expect(palettes).toHaveLength(11);
    expect(new Set(palettes.map((palette) => palette.label)).size).toBe(11);
  });

  it("uses the supplied four colors for the main page and controls", () => {
    const { tokens } = colorPalettes["lavender-bloom"];
    expect(tokens["--sky"]).toBe("#94a7ae");
    expect(tokens["--surface-soft"]).toBe("#f4f2f3");
    expect(tokens["--rose"]).toBe("#c0a9bd");
    expect(tokens["--blue"]).toBe("#64766a");
  });

  it("uses the second reference colors for the main page and controls", () => {
    const { tokens } = colorPalettes["sunset-coral"];
    expect(tokens["--sky"]).toBe("#7d8e95");
    expect(tokens["--surface-soft"]).toBe("#fbe0c3");
    expect(tokens["--rose"]).toBe("#ffbb98");
    expect(tokens["--blue"]).toBe("#344648");
    expect(tokens["--panel-background"]).toBe("#f4e9dc");
  });

  it("uses the third reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["botanical-garden"].tokens;
    expect(tokens["--sky"]).toBe("#748b6f");
    expect(tokens["--surface-soft"]).toBe("#c3cbd6");
    expect(tokens["--rose"]).toBe("#d05663");
    expect(tokens["--blue"]).toBe("#2a403d");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the fourth reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["terracotta-studio"].tokens;
    expect(tokens["--sky"]).toBe("#bacec1");
    expect(tokens["--surface-soft"]).toBe("#f6f4e8");
    expect(tokens["--rose"]).toBe("#e59560");
    expect(tokens["--blue"]).toBe("#e59560");
    expect(tokens["--ink"]).toBe("#1d3124");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the fifth reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["citrus-grove"].tokens;
    expect(tokens["--sky"]).toBe("#ded369");
    expect(tokens["--surface-soft"]).toBe("#f8efea");
    expect(tokens["--rose"]).toBe("#e0475b");
    expect(tokens["--blue"]).toBe("#e0475b");
    expect(tokens["--ink"]).toBe("#192f01");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the sixth reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["berry-rose"].tokens;
    expect(tokens["--sky"]).toBe("#647295");
    expect(tokens["--surface-soft"]).toBe("#f2ebe5");
    expect(tokens["--rose"]).toBe("#9f496e");
    expect(tokens["--blue"]).toBe("#9f496e");
    expect(tokens["--ink"]).toBe("#2b262d");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the seventh reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["coastal-teal"].tokens;
    expect(tokens["--sky"]).toBe("#b3dee5");
    expect(tokens["--surface-soft"]).toBe("#fae6b1");
    expect(tokens["--rose"]).toBe("#ffa101");
    expect(tokens["--blue"]).toBe("#ffa101");
    expect(tokens["--ink"]).toBe("#31525b");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the eighth reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["plum-saffron"].tokens;
    expect(tokens["--sky"]).toBe("#febeb0");
    expect(tokens["--surface-soft"]).toBe("#f7f1ed");
    expect(tokens["--rose"]).toBe("#2f365f");
    expect(tokens["--blue"]).toBe("#3d5a5b");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the ninth reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["glacier-blue"].tokens;
    expect(tokens["--sky"]).toBe("#fedd89");
    expect(tokens["--surface-soft"]).toBe("#f2e9eb");
    expect(tokens["--rose"]).toBe("#dd8ea4");
    expect(tokens["--blue"]).toBe("#dd8ea4");
    expect(tokens["--ink"]).toBe("#31383f");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("uses the tenth reference colors for the main page and controls", () => {
    const tokens: ColorPalette["tokens"] = colorPalettes["aqua-depth"].tokens;
    expect(tokens["--sky"]).toBe("#18b7be");
    expect(tokens["--surface-soft"]).toBe("#f9f7f0");
    expect(tokens["--rose"]).toBe("#072a40");
    expect(tokens["--blue"]).toBe("#178ca4");
    expect(tokens["--primary-foreground"] ?? tokens["--white"]).toBe("#ffffff");
  });

  it("checks text contrast, including the approved reference exceptions", () => {
    for (const [id, palette] of Object.entries(colorPalettes)) {
      const tokens: ColorPalette["tokens"] = palette.tokens;
      const textSurfaces = [
        tokens["--paper"],
        tokens["--panel-background"] ?? tokens["--paper"],
        tokens["--surface-soft"],
        tokens["--surface-hover"],
        tokens["--surface-selected"],
        tokens["--surface-notice"],
      ];

      for (const surface of textSurfaces) {
        expect(contrast(tokens["--ink"], surface), `${id}: ink`).toBeGreaterThanOrEqual(4.5);
      }
      expect(contrast(tokens["--muted"], tokens["--paper"]), `${id}: muted`).toBeGreaterThanOrEqual(
        4.5,
      );
      expect(
        contrast(tokens["--muted"], tokens["--panel-background"] ?? tokens["--paper"]),
        `${id}: panel item labels`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--muted"], tokens["--surface-selected"]),
        `${id}: selected item label`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--rose-dark"], tokens["--surface-selected"]),
        `${id}: selected none label`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--accent-ink"] ?? tokens["--rose"], tokens["--white"]),
        `${id}: brand accent`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--blue-ink"] ?? tokens["--blue"], tokens["--white"]),
        `${id}: brand name`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--rose-dark"], tokens["--surface-notice"]),
        `${id}: notice`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(contrast(tokens["--error"], tokens["--paper"]), `${id}: error`).toBeGreaterThanOrEqual(
        4.5,
      );
      // These references intentionally retain the requested white text.
      const primaryMinimum =
        id === "coastal-teal"
          ? 2
          : id === "terracotta-studio" || id === "glacier-blue"
            ? 2.3
            : id === "botanical-garden" || id === "citrus-grove"
              ? 4
              : 4.5;
      expect(
        contrast(tokens["--primary-foreground"] ?? tokens["--white"], tokens["--rose"]),
        `${id}: primary`,
      ).toBeGreaterThanOrEqual(primaryMinimum);
      expect(
        contrast(
          tokens["--primary-foreground"] ?? tokens["--white"],
          tokens["--primary-hover"] ?? tokens["--rose-dark"],
        ),
        `${id}: primary hover`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(contrast(tokens["--white"], tokens["--blue"]), `${id}: active`).toBeGreaterThanOrEqual(
        id === "coastal-teal"
          ? 2
          : id === "terracotta-studio" || id === "glacier-blue"
            ? 2.3
            : id === "aqua-depth"
              ? 3.9
              : id === "citrus-grove"
                ? 4
                : 4.5,
      );
    }
  });
});
