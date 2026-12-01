/**
 * Declares the independent sample project catalog and its startup and Reset defaults.
 * The sample uses a portrait document and a draw order unrelated to the Ranma app.
 * @module data/project
 */

import catalog from "./sprite-catalog";
import projectConfig from "./project-config.json";
import type { ProjectData } from "../../../src/types";

const projectData: ProjectData = {
  catalog,
  defaults: projectConfig.defaults,
  composition: projectConfig.composition as ProjectData["composition"],
};

export default projectData;
