import { describe, expect, it } from "vitest";
import { colorPalettes } from "../src/data/color-palettes";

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
  it("provides ten distinct named palettes", () => {
    const palettes = Object.values(colorPalettes);
    expect(palettes).toHaveLength(10);
    expect(new Set(palettes.map((palette) => palette.label)).size).toBe(10);
  });

  it("keeps text and filled controls readable in every palette", () => {
    for (const [id, palette] of Object.entries(colorPalettes)) {
      const { tokens } = palette;
      const textSurfaces = [
        tokens["--sky"],
        tokens["--paper"],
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
        contrast(tokens["--rose-dark"], tokens["--surface-notice"]),
        `${id}: notice`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(contrast(tokens["--error"], tokens["--paper"]), `${id}: error`).toBeGreaterThanOrEqual(
        4.5,
      );
      expect(
        contrast(tokens["--white"], tokens["--rose"]),
        `${id}: primary`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(contrast(tokens["--white"], tokens["--blue"]), `${id}: active`).toBeGreaterThanOrEqual(
        4.5,
      );
    }
  });
});
