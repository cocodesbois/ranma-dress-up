# Dress-up starter migration

## Goal and scope

Make the existing static Vue 3, TypeScript and Vite application a practical
starter for a separate, single-character dress-up app. A new project should
configure its identity, scene, wardrobe and rules and supply its own artwork
without editing shared Vue components, rendering logic or asset tooling.

The existing Ranma app remains functional throughout the migration. Retain its
presets, layer composition, accessibility, loading and retry behavior, reset,
PNG export and offline support unless a step explicitly says otherwise. Do not
add a server, multi-character switching, automatic garment fitting, a package
registry or a new state library as part of this plan.

Baseline: `develop` starts at Vue-based `main` commit
`48c1880fcbacc479f7b82d107254e008acc774ce`. Existing architecture and
constraints describe the current app, not the finished starter.

## Branch and session workflow

- The guide and every implementation step use a separate branch and pull
  request targeting **`develop`**, not `main`. Run one step per session; start
  each session from the latest merged `develop` and confirm its prerequisites
  are merged before editing.
- Merge each step before starting the next. The person executing the step
  updates this guide's status table and links its PR in the same PR; a pending
  PR is not a completed step. After merge, the next session may mark the
  preceding step merged and record the actual PR link.
- If `main` advances, explicitly coordinate how to bring it into `develop`;
  do not silently overwrite either branch or change the default branch. The
  final integration is a separate `develop` to `main` PR, not an automatic merge.
- Each step must leave `develop` buildable and keep Ranma usable. Update
  `docs/architecture.md`, `.github/technical-constraints.md`, relevant tests and
  user documentation when their described behavior changes. Update the
  add-outfit skill when the asset workflow changes.
- Run the repository checks applicable to the change: `npm run lint`,
  `npm run format:check`, `npm run typecheck`, `npm test`,
  `npm run validate:catalog`, `python scripts/optimize-sprites.py --check`,
  and `npm run build`. Report failures and unperformed checks honestly.
  Browser, visual alignment, export, mobile and offline checks remain
  maintainer-owned under the current migration constraints; record evidence or
  mark them pending, never assume they passed.

The Pages workflow builds PRs targeting `main` and `develop`. Pushes to `main`
deploy after a successful build; manual runs build on the selected ref but only
deploy when that ref is `main`. Pushes to `develop` do not trigger this workflow.

### Progress

| Step | Scope                                 | Status      | PR / evidence                                                                                                                                                                                                                                                                                                                                                  |
| ---- | ------------------------------------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | CI for develop PRs                    | Merged      | [PR #96](https://github.com/cocodesbois/ranma-dress-up/pull/96) merged into `develop`; develop PR build passed and deployment was skipped.                                                                                                                                                                                                                     |
| 2    | Project configuration and defaults    | Merged      | [PR #97](https://github.com/cocodesbois/ranma-dress-up/pull/97) merged into `develop`; [build](https://github.com/cocodesbois/ranma-dress-up/actions/runs/46196793155) passed and deployment was skipped. Browser checks remain maintainer-owned.                                                                                                              |
| 3    | Configurable wardrobe rules           | Merged      | [PR #99](https://github.com/cocodesbois/ranma-dress-up/pull/99) merged into `develop`; [CI passed and deployment was skipped](https://github.com/cocodesbois/ranma-dress-up/actions/runs/46199357524). Local checks passed; browser checks remain maintainer-owned.                                                                                            |
| 4    | Configurable composition and geometry | Merged      | [PR #100](https://github.com/cocodesbois/ranma-dress-up/pull/100) merged into `develop`; [CI passed and deployment was skipped](https://github.com/cocodesbois/ranma-dress-up/actions/runs/46250086216). Local checks passed. Portrait/landscape layout, sprite alignment and PNG output remain maintainer-owned browser checks.                               |
| 5    | Generalized asset preparation         | Merged      | [PR #101](https://github.com/cocodesbois/ranma-dress-up/pull/101) merged into `develop`; [CI passed and deployment was skipped](https://github.com/cocodesbois/ranma-dress-up/actions/runs/46267296743). Local lint, formatting, typecheck, 232 Vitest tests, 9 Python tests, catalog validation, optimized-sprite check and production build passed.          |
| 6    | Identity, branding and PWA            | Merged      | [PR #102](https://github.com/cocodesbois/ranma-dress-up/pull/102) merged into `develop` on 2026-11-29; lint, formatting, typecheck, 235 Vitest tests, 9 Python tests, catalog validation, optimized-sprite check, production build and Vite development metadata check passed. Browser installation, offline reload and update checks remain maintainer-owned. |
| 7    | Starter setup and independent example | Merged      | [PR #103](https://github.com/cocodesbois/ranma-dress-up/pull/103) merged into `develop` on 2026-11-29. The independent sample and clean-copy workflow are implemented. Browser checks remain maintainer-owned.                                                                                                                                                 |
| 8    | End-to-end handoff and integration    | In progress | [PR #104](https://github.com/cocodesbois/ranma-dress-up/pull/104) records the review; maintainer browser evidence and the separate integration PR remain pending. See Step 8 below.                                                                                                                                                                            |

### Kickoff for each session

> Implement only Step N of `docs/starter-migration-plan.md`. Start from the
> latest merged `develop`, verify prerequisites and follow the branch, validation
> and documentation rules in the guide. Keep Ranma working. Update the guide
> with the step's status and evidence, and open a PR targeting `develop`.

## Step 1 — Protect the integration branch

**Prerequisite:** This guide is merged into `develop`.

Extend `.github/workflows/pages.yml` or split build from deployment so PRs
targeting `develop` receive the same build, validation and test checks as PRs
targeting `main`. Keep deployment restricted to `main`, including manual
workflow dispatches; PRs and pushes to `develop` must never deploy. Avoid adding
an unnecessary second deploy path.

**Acceptance:** Workflow conditions cover PRs to both bases and main-only
deployment. Check the event/ref matrix, including manual dispatch from
`develop`; verify the first subsequent PR targeting `develop` triggers the
build. Record any GitHub-side verification still pending. Pushes to `develop`
are not a workflow trigger, and a manual run on `develop` runs the build but
skips deployment.

## Step 2 — Isolate project configuration

**Prerequisite:** Step 1.

Define a typed project-data boundary for the existing catalog and project
defaults; wire it through `src/main.ts` and the Vue services without moving
images or canvas contexts into reactive state. Make the preferred preset and
initial/reset category project settings instead of `001` and `tops` literals.
Validate references at startup with actionable errors; use a declared default
or an explicitly documented fallback. Keep Ranma's actual defaults unchanged.

**Acceptance:** Startup and Reset use the configured values; invalid or missing
references are tested. Existing loading races, reset behavior and preset
matching remain covered. This is a boundary for one build-time project, not a
runtime character switcher.

## Step 3 — Generalize wardrobe categories and rules

**Prerequisite:** Step 2.

Move category IDs and their rules out of fixed Ranma-specific core and Vue
logic. Define display order independently from draw order. Allow a project to
declare required categories, any required group of alternatives, and
bidirectional incompatibility pairs, with zero such requirements allowed.
Apply required-category behavior consistently to preset validation, the None
control, manual selections, exclusion handling and Reset. Reject contradictory
or unsatisfiable configuration explicitly rather than silently removing a
required item. Preserve at most one selected item per category.

Use typed project definitions where practical, plus runtime validation for
unique IDs, references and invalid data; do not rely on TypeScript alone. Move
Ranma's existing hair, clothing and exclusions into its project data.

**Acceptance:** Tests cover a project with different categories and no hair
requirement, required and optional categories, invalid references, conflicting
rules, manual changes and preset selection. Ranma rules and UI remain intact.

## Step 4 — Generalize composition and geometry

**Prerequisite:** Step 3.

Drive composition from a project-defined ordered list containing the body and
each selectable category exactly once, including categories behind the body.
Preserve Ranma's current order. Keep the existing shared-document coordinate
system and manifest offsets: all source layers within a project share its
canvas dimensions and are authored for the same pose; different projects may
use different dimensions. This step does not support a single selectable item
split across multiple z-positions.

Use manifest dimensions for responsive layout as well as canvas rendering;
remove hardcoded document ratios from CSS and initial canvas sizing. Make the
floor shadow project-configurable or absent. Preserve the shared paint path
for preview and export, pixel-ratio handling and export resolution cap.

**Acceptance:** Tests exercise a non-Ranma aspect ratio, before/after-body
layers, invalid or duplicate draw entries, optional shadow, and matching
preview/export composition. Record maintainer checks for portrait and
landscape layouts, sprite alignment and PNG output.

## Step 5 — Generalize asset preparation

**Prerequisite:** Steps 3 and 4.

Adapt `scripts/prepare-sprites.py`, `scripts/sprite_optimize.py`, thumbnail
generation and catalog validation to project-defined categories and defaults.
Remove hardcoded hair, clothing, filename aliases and implicit preset creation
assumptions from shared tooling. Define a documented import convention and
explicit preset creation inputs; ensure the Python tooling and TypeScript
validator cannot disagree about project rules. Avoid parsing fragile TypeScript
formatting as the project configuration contract.

Keep source PNGs untouched, preserve document-pixel crop offsets and generate
WebP, thumbnails and manifest rather than hand-editing them. Dry runs must
show the planned changes; reject collisions, invalid names, inconsistent
canvas sizes and invalid or transparent artwork with actionable diagnostics
before modifying files. Keep the full background uncropped.

**Acceptance:** Automated tests use a second small fixture with new categories
and dimensions, exercise dry run and failure cases, and verify generated assets,
catalog validation and repeatable check mode. Existing Ranma imports and
generated outputs remain correct.

## Step 6 — Separate identity and deployment metadata

**Prerequisite:** Step 2.

Make application name, accessible labels, download filename, icon and theme
project-specific across `index.html`, Vue shell, web manifest and icon
generation. Review service-worker cache naming, Vite base path and generated
offline assets so independent deployments do not collide and updates do not
serve a mixed version. Keep metadata that must exist before Vue starts
available in the built HTML and manifest.

**Acceptance:** A differently branded configuration produces consistent
visible and accessible text, download name and install metadata without
editing shared components. Tests cover generated metadata and PWA behavior;
record maintainer checks for installation, offline reload and update behavior.

## Step 7 — Create and exercise the starter workflow

**Prerequisite:** Steps 3–6.

Provide a minimal independent sample with original or explicitly reusable
artwork and a different body, dimensions, categories and composition order.
Document the rights and provenance of included artwork and the code license;
do not assume Ranma assets are distributable as generic starter assets. Decide
the template repository and asset-distribution approach before publishing;
do not create a new repository or publish assets as part of this step
without that decision.

Provide a documented, safe way to start a new app from the starter: project
identity, artwork layout, configuration, import and asset generation,
validation, local development and deployment. Prefer a simple template and
existing commands over a custom generator unless a real setup gap requires
one. Ensure replacing sample assets does not delete user files or leave stale
generated files; give explicit steps and diagnostics.

**Implementation and reproducibility evidence:** `docs/starter-setup.md` and
the generated README document the starter workflow. The clean-copy command is
`python scripts/create-starter.py ..\sunny-paper-doll`; from that copy, the
sample was imported with
`python scripts/prepare-sprites.py .\starter-assets --outfit "001:hair=cloud-curls001,tops=sun-shirt001,bottoms=leaf-skirt001,accessories=star-pin001"`
after a successful dry run. The existing icon, sprite optimization,
thumbnail, catalog validation and Vite commands then produced a valid app with
4 categories, 4 items and 1 preset. Its 480 x 720 original artwork, distinct
categories and draw order are in `examples/starter-sample/`.

The generated copy passed lint (0 errors; existing Vue warnings), formatting,
typecheck, 87 Vitest tests, 12 Python tests, optimized-sprite check, catalog
validation and production build. Ranma remained independent: its 235 Vitest
tests, 12 Python tests, lint, formatting, typecheck, catalog validation,
optimized-sprite check and production build passed. Visual/browser checks for
alignment, responsive layout, reset, PNG export and offline behavior remain
maintainer-owned and are pending.

**Acceptance:** Following only the documentation in a fresh copy produces
the second sample app without edits to shared Vue, renderer or tooling code.
Its source and optimized assets, presets, thumbnail crops and build validate;
record the exact reproducible steps and any maintainer-owned visual checks.
Keep Ranma as a separate working project configuration.

## Step 8 — Final review and integration

**Prerequisite:** Steps 1–7 merged into `develop`.

Review the guide, architecture, constraints, starter instructions, licensing,
CI and both configurations for consistency. Run the full repository checks and
production build. Record actual maintainer evidence for Ranma parity and the
second project's alignment, layer order, desktop/mobile layout, reset,
download and offline behavior. Resolve or clearly list remaining blockers.

**Acceptance:** All steps and their PRs are recorded, and both projects have
been exercised using their documented workflows. Visual evidence or explicit
maintainer deferral is recorded below. Open a separate integration PR from
`develop` to `main`; merge only after review and required checks. Template
publication is a separate decision.

### Review and evidence (2026-11-29)

- Started from `develop` at `29b2b3ed382d236f6a7e11490f10dcfb54e12db8`,
  including merged Step 7. At review time `main` was an ancestor of `develop`;
  recheck both branches before integration. The Step 7 PR build passed and its
  deployment was skipped.
- Reviewed the guide, architecture, constraints, starter documentation,
  licensing, Pages workflow and both project configurations. Corrected stale
  documentation about deployment, importer names, licensing and wardrobe rules.
- Ran the full checks in the Ranma checkout: lint (11 warnings, no errors),
  formatting, typecheck, 235 Vitest tests (one skipped), 12 Python tests,
  catalog validation, optimized-sprite check and production build passed.
  Catalog validation warned about the existing unused `background002.png`.
- Reproduced the documented clean-copy workflow, including importer dry run,
  import and icon generation, in a new destination. The sample passed lint
  (8 warnings, no errors), formatting, typecheck, 87 Vitest tests, 12 Python
  tests, catalog validation, optimized-sprite check and production build.
  These checks do not establish browser or visual parity.
- **Maintainer evidence pending:** Ranma visual parity, alignment and layer
  order, desktop/mobile layout, reset, PNG download and offline behavior;
  sample alignment and layer order, desktop/mobile layout, reset, PNG download
  and offline behavior. Installation and update behavior also remain pending
  from Step 6. Record the reviewer, date, environment and results when actually
  checked; no maintainer browser evidence was supplied for this review.
- At this review, integration was blocked pending the evidence above. The
  maintainer subsequently deferred the remaining checks as recorded below.

### Maintainer feedback (2026-11-29)

- The maintainer reported that the Sunny Paper Doll app is okay and its
  positions are correct, but its layer order is wrong. The coordinating
  session reported checks in Chrome on desktop and mobile emulation; the
  precise interactions and viewport sizes were not provided.
- The sample previously drew bottoms before the body, hiding the skirt behind
  it. [PR #105](https://github.com/cocodesbois/ranma-dress-up/pull/105) puts
  bottoms after the body. Existing generated copies
  retain their own `src/data/project.ts`; move the `bottoms` entry after
  `base` there or create a fresh scaffold to pick up the fix. Maintainer
  verification of the corrected order remains pending.
- On the follow-up, Ranma and a newly generated sample both passed lint,
  formatting, typecheck, tests, catalog validation, optimized-sprite check and
  production build. Ranma had 11 lint warnings and the existing unused
  background warnings; the sample had 8 lint warnings. The sample test checks
  its new composition order, but does not replace visual verification.
- The earlier broad assessment does not establish that reset, PNG download or
  offline behavior were individually checked. Ranma parity and browser checks
  without explicit results, installation, offline reload and update behavior
  remain unverified. PR #105 was merged into `develop`.

### Integration decision (2026-11-29)

The maintainer explicitly chose to finalize despite unverified mobile behavior
and deferred remaining fixes to a future session. The outstanding browser,
visual and PWA checks above are deferred, not passed; the sample's corrected
layer order has not been visually reverified. This decision removes those
checks as a blocker to the integration PR. Review and required CI checks still
precede merging; the integration PR is not an authorization to merge.
