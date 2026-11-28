/**
 * Declares the build-time project catalog and its startup and Reset defaults.
 * The project data stays separate from reactive state and browser rendering.
 * @module data/project
 */

import catalog from "./sprite-catalog";
import type { ProjectData } from "../types";

const projectData: ProjectData = {
  catalog,
  defaults: {
    preferredPresetId: "001",
    initialCategory: "tops",
  },
};

export default projectData;
