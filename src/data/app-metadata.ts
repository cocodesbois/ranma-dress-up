/**
 * Exposes the typed build-time identity used by the application shell.
 * The same configuration is consumed by Vite and the icon generator.
 * @module data/app-metadata
 */

import projectConfig from "./project-config.json";

/** Branding and deployment metadata for one build of the application. */
export interface AppMetadata {
  id: string;
  name: string;
  shortName: string;
  description: string;
  homeLabel: string;
  previewLabel: string;
  brandKicker: string;
  brandName: string;
  downloadFilename: string;
  basePath: string;
  themeColor: string;
  backgroundColor: string;
  iconSource: string;
}

const appMetadata: AppMetadata = projectConfig.identity;

export default appMetadata;
