/**
 * Generates pre-Vue HTML and web manifest metadata from project configuration.
 * Vite uses the same manifest during development and production builds.
 * @module project-metadata
 */

import type { Connect, Plugin, ViteDevServer } from "vite";
import type { AppMetadata } from "../src/data/app-metadata";

function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

/** Build the install metadata that is served by Vite and emitted to production. */
export function createWebManifest(metadata: AppMetadata) {
  return {
    name: metadata.name,
    short_name: metadata.shortName,
    description: metadata.description,
    start_url: metadata.basePath,
    scope: metadata.basePath,
    display: "standalone",
    background_color: metadata.backgroundColor,
    theme_color: metadata.themeColor,
    icons: [
      {
        src: `${metadata.basePath}icons/icon-192.png`,
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: `${metadata.basePath}icons/icon-512.png`,
        sizes: "512x512",
        type: "image/png",
      },
    ],
  };
}

function manifestSource(metadata: AppMetadata) {
  return `${JSON.stringify(createWebManifest(metadata), null, 2)}\n`;
}

/** Replace the identity placeholders in the static HTML shell. */
export function transformProjectHtml(html: string, metadata: AppMetadata) {
  return html
    .replaceAll("__APP_NAME__", () => escapeHtml(metadata.name))
    .replaceAll("__APP_DESCRIPTION__", () => escapeHtml(metadata.description))
    .replaceAll("__APP_THEME_COLOR__", () => escapeHtml(metadata.themeColor))
    .replaceAll("__APP_BASE_PATH__", () => escapeHtml(metadata.basePath));
}

function serveManifest(server: ViteDevServer, metadata: AppMetadata) {
  const middleware: Connect.NextHandleFunction = (request, response, next) => {
    const path = new URL(request.url ?? "/", "http://localhost").pathname;
    if (!path.endsWith("/manifest.webmanifest")) {
      next();
      return;
    }

    response.statusCode = 200;
    response.setHeader("Content-Type", "application/manifest+json; charset=utf-8");
    response.setHeader("Cache-Control", "no-cache");
    response.end(manifestSource(metadata));
  };
  server.middlewares.use(middleware);
}

/** Register metadata transformations and emit the project-specific web manifest. */
export function createProjectMetadataPlugin(metadata: AppMetadata): Plugin {
  return {
    name: "project-metadata",
    transformIndexHtml(html) {
      return transformProjectHtml(html, metadata);
    },
    configureServer(server) {
      serveManifest(server, metadata);
    },
    generateBundle() {
      this.emitFile({
        type: "asset",
        fileName: "manifest.webmanifest",
        source: manifestSource(metadata),
      });
    },
  };
}
