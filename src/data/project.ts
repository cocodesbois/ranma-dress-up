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
  composition: projectConfig.composition as ProjectData["composition"],
};

export default projectData;
