import { describe, expect, it } from "vitest";
import type { AppMetadata } from "../src/data/app-metadata";
import { createWebManifest, transformProjectHtml } from "../scripts/project-metadata";

const metadata: AppMetadata = {
  id: "moonlight-wardrobe",
  name: "Moonlight Wardrobe",
  shortName: "Moonlight",
  description: "Style a moonlit character.",
  homeLabel: "Moonlight Wardrobe home",
  previewLabel: "Preview of the selected moonlight look",
  brandKicker: "MOONLIGHT",
  brandName: "Wardrobe",
  downloadFilename: "moonlight-wardrobe.png",
  basePath: "/moonlight/",
  themeColor: "#123456",
  backgroundColor: "#abcdef",
  iconSource: "assets/branding/moonlight.png",
};

describe("project application metadata", () => {
  it("renders pre-Vue HTML from the configured identity and deployment path", () => {
    const html = transformProjectHtml(
      '<title>__APP_NAME__</title><meta name="description" content="__APP_DESCRIPTION__"><meta name="theme-color" content="__APP_THEME_COLOR__"><link rel="manifest" href="__APP_BASE_PATH__manifest.webmanifest">',
      metadata,
    );
    expect(html).toBe(
      '<title>Moonlight Wardrobe</title><meta name="description" content="Style a moonlit character."><meta name="theme-color" content="#123456"><link rel="manifest" href="/moonlight/manifest.webmanifest">',
    );

    expect(
      transformProjectHtml("<title>__APP_NAME__</title>", {
        ...metadata,
        name: "Moonlight $& <Wardrobe>",
      }),
    ).toBe("<title>Moonlight $&amp; &lt;Wardrobe&gt;</title>");
  });

  it("generates install metadata and icons for the configured path", () => {
    expect(createWebManifest(metadata)).toEqual({
      name: "Moonlight Wardrobe",
      short_name: "Moonlight",
      description: "Style a moonlit character.",
      start_url: "/moonlight/",
      scope: "/moonlight/",
      display: "standalone",
      background_color: "#abcdef",
      theme_color: "#123456",
      icons: [
        {
          src: "/moonlight/icons/icon-192.png",
          sizes: "192x192",
          type: "image/png",
        },
        {
          src: "/moonlight/icons/icon-512.png",
          sizes: "512x512",
          type: "image/png",
        },
      ],
    });
  });
});
