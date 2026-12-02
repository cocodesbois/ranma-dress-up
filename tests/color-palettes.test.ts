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

function hue(hex: string) {
  const [red, green, blue] = [1, 3, 5].map(
    (offset) => Number.parseInt(hex.slice(offset, offset + 2), 16) / 255,
  );
  const maximum = Math.max(red, green, blue);
  const minimum = Math.min(red, green, blue);
  const difference = maximum - minimum;
  if (difference === 0) return 0;
  let sector: number;
  if (maximum === red) sector = (green - blue) / difference;
  else if (maximum === green) sector = (blue - red) / difference + 2;
  else sector = (red - green) / difference + 4;
  return (sector * 60 + 360) % 360;
}

describe("curated color palettes", () => {
  it("provides ten distinct named palettes", () => {
    const palettes = Object.values(colorPalettes);
    expect(palettes).toHaveLength(10);
    expect(new Set(palettes.map((palette) => palette.label)).size).toBe(10);
  });

  it("balances each alternate background with a contrasting accent hue", () => {
    for (const [id, palette] of Object.entries(colorPalettes)) {
      if (id === "ranma-classic") continue;
      const { tokens } = palette;
      const backgroundHue = hue(tokens["--sky"]);
      const distances = [tokens["--rose"], tokens["--blue"]].map((accent) => {
        const difference = Math.abs(hue(accent) - backgroundHue);
        return Math.min(difference, 360 - difference);
      });
      expect(Math.max(...distances), `${id}: accent hue`).toBeGreaterThanOrEqual(45);
    }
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
        contrast(tokens["--muted"], tokens["--surface-selected"]),
        `${id}: selected item label`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--rose-dark"], tokens["--surface-selected"]),
        `${id}: selected none label`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--rose"], tokens["--white"]),
        `${id}: brand accent`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(tokens["--blue"], tokens["--white"]),
        `${id}: brand name`,
      ).toBeGreaterThanOrEqual(4.5);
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
      expect(
        contrast(tokens["--white"], tokens["--rose-dark"]),
        `${id}: primary hover`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(contrast(tokens["--white"], tokens["--blue"]), `${id}: active`).toBeGreaterThanOrEqual(
        4.5,
      );
    }
  });
});
