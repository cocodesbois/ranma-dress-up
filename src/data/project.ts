/**
 * Declares the build-time project catalog and its startup and Reset defaults.
 * The project data stays separate from reactive state and browser rendering.
 * @module data/project
 */

import catalog from "./sprite-catalog";
import projectConfig from "./project-config.json";
import type { ProjectData } from "../types";

const projectData: ProjectData = {
  catalog,
  defaults: projectConfig.defaults,
  composition: {
    layers: [
      { type: "base" },
      { type: "category", category: "bras" },
      { type: "category", category: "slips" },
      { type: "category", category: "tights" },
      { type: "category", category: "bodysuits" },
      { type: "category", category: "pants" },
      { type: "category", category: "tops" },
      { type: "category", category: "gloves" },
      { type: "category", category: "jumpsuits" },
      { type: "category", category: "shoes" },
      { type: "category", category: "dresses" },
      { type: "category", category: "aprons" },
      { type: "category", category: "hair" },
      { type: "category", category: "hats" },
      { type: "category", category: "glasses" },
      { type: "category", category: "necklace" },
      { type: "category", category: "bracelets" },
      { type: "category", category: "accessories" },
    ],
    shadow: {
      x: 3700,
      y: 5587,
      radiusX: 806,
      radiusY: 104,
      fillStyle: "rgba(65, 47, 39, 0.14)",
    },
  },
};

export default projectData;
