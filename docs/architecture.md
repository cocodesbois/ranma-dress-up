# Ranma Dress-up Studio architecture

The application is static, built from TypeScript ES modules, and served and
built by Vite. It has no application server or persistent storage. The catalog
and presets are versioned data; the current look lives only in memory. A project
with a wardrobe but no presets starts with an empty look.

## Structure and responsibilities

| Module                                     | Role and dependencies                                                                                                                                                                                                               |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/main.ts`                              | Entry point loaded by `index.html`: constructs dependencies, mounts Vue, and registers the service worker. No public exports.                                                                                                       |
| `src/types.ts`                             | Shared TypeScript contracts, imported only as types. No runtime business values.                                                                                                                                                    |
| `src/data/project-config.json`             | Shared contract for project-specific identity, deployment, selected palette, PWA metadata, categories, rules, defaults, composition, and numbered import options; read by TypeScript, Vite, and Python tools.                       |
| `src/data/color-palettes.ts`               | Eleven palettes and their semantic CSS tokens; the selected palette is configured in `project-config.json`.                                                                                                                         |
| `src/data/project-theme.ts`                | Resolves the selected palette at build time and fails explicitly if its ID is unknown.                                                                                                                                              |
| `src/data/app-metadata.ts`                 | Typed application identity contract exposed to the Vue shell.                                                                                                                                                                       |
| `src/data/pwa-metadata.ts`                 | Typed color and PWA metadata contract consumed by Vite, separate from runtime identity.                                                                                                                                             |
| `src/data/project.ts`                      | Typed build adapter connecting the catalog to the shared contract's defaults and composition.                                                                                                                                       |
| `src/data/sprite-catalog.ts`               | Default `Catalog` export: background, character, categories, and rules from the shared contract; `Item` and `Outfit` are maintained here.                                                                                           |
| `src/data/sprite-manifest.ts`              | Default generated manifest export: document dimensions, WebP URLs, and crop offsets by PNG key.                                                                                                                                     |
| `src/core/catalog-model.ts`                | Validates and resolves presets, including incompatible category pairs; provides lookups by ID, look, default preset, and exclusions. No DOM.                                                                                        |
| `src/core/state-store.ts`                  | Isolated reactive Vue state: `Look`, loading, status, preset controls, responsive panel, preview availability, and selection tokens. Exposes a read-only view to Vue interfaces and retains its typed actions. No DOM or rendering. |
| `src/render/image-loader.ts`               | Two separate caches (in-flight loads and decoded images), PNG-to-WebP resolution through the manifest, adjacent and background preloading.                                                                                          |
| `src/render/canvas-renderer.ts`            | Project-defined layer composition, scene geometry, pixel-density resizing, and fixed-size PNG export. Reads the store through getters and does not load images.                                                                     |
| `src/render/create-preview.ts`             | Provides the factory that builds the renderer and outfit controller for the mounted canvas from dependencies supplied by `main.ts`.                                                                                                 |
| `src/pwa/register-offline-support.ts`      | Registers the service worker after page load, publishes its status, and cleans up listeners on unmount.                                                                                                                             |
| `scripts/project-metadata.ts`              | Generates initial HTML and the installable manifest from identity; the Vite plugin serves the same manifest in development and production.                                                                                          |
| `scripts/import-project.py`                | Discovers PNGs in `.tmp`, produces the same plan for dry run and apply, generates and validates the staged project, then publishes the complete replacement.                                                                        |
| `scripts/project_import_transaction.py`    | Verifies paths and hashes, retains backups and a journal before writing, publishes file by file, and restores without overwriting detected external changes.                                                                        |
| `src/ui/outfit-controller.ts`              | Orchestrates selections, exclusions, loading, store mutations, and explicit canvas redraws.                                                                                                                                         |
| `src/ui/wardrobe-island.vue`               | Vue region for accessible categories and cards and retry notices; delegates actions to the controller.                                                                                                                              |
| `src/ui/item-thumbnail.vue`                | Presents an item thumbnail and draws the sprite on canvas if its image fails, without making the cache reactive.                                                                                                                    |
| `src/ui/status-controller.ts`              | Publishes status messages to the store.                                                                                                                                                                                             |
| `src/ui/wardrobe-panel.vue`                | Presents presets and the responsive non-modal panel, manages dialog attributes, focus, and Escape, and contains the Vue wardrobe.                                                                                                   |
| `src/ui/status-view.vue`, `reset-view.vue` | Present reactive status and the Reset action delegated to the controller.                                                                                                                                                           |
| `src/ui/app-view.vue`                      | Presents the shell and stable canvas; delegates its actions and the preview lifecycle to the composable.                                                                                                                            |
| `src/ui/use-app-preview.ts`                | Receives the services composed by `main.ts`, initializes the preview after mounting, observes size and density, orchestrates actions and PNG export, then cleans up observers on unmount.                                           |
| `src/styles/main.css`                      | Responsive presentation; the mobile breakpoint used by controllers is 720 px.                                                                                                                                                       |

## Data flow

```text
project-config.json ──→ app-metadata ──→ Vue shell and Vite HTML
         └──→ pwa-metadata ──→ HTML metadata, manifest, and icons
         └──→ project-theme ──→ static CSS palette included in HTML
         │
         ├──→ sprite-catalog.ts ──→ catalog-model ──→ validated presets
         └──→ Python import tools                        │
project.ts ─────────────────────────────────────────────────────────┴──→ resolved defaults
    │                                          │
    └──→ Vue services                           ▼
                                           state-store
                                               ▲
DOM ──→ Vue application ──→ outfit-controller ──→ state-store
                                        │                    │
                                        │                    ├──→ Vue island
                                        │                    └──→ other Vue regions
                                        ├──→ image-loader ───────→ sprites
                                        └──→ canvas-renderer ──→ canvas
                                               ▲
                                               └── manifest
```

Wiring happens in `main.ts`, without `window.RanmaDressUp*` application globals.
Vue owns the persistent interface DOM; controllers orchestrate actions and
publish state through the store without writing directly to presentation nodes.
Factories receive their collaborators, and tests inject doubles for browser APIs,
images, or the canvas context without launching a browser; presentation tests
run in jsdom.

Hair items in `src/data/sprite-catalog.ts` may set `hairPosition` to
`"front"` or `"back"`; omitted values default to `"back"`. `"back"` draws the
single hair sprite directly above the body and below subsequent wardrobe layers;
`"front"` uses hair's position in the configured composition.
The renderer derives the position from the currently selected hair item, whether
selected manually, by a preset, or by Reset. Each hair item has one fixed position.
Legacy outfit-level positions must be moved to their hair items; if outfits sharing
one hair item disagree, resolve the conflict explicitly. The importers migrate
unambiguous legacy values during catalog updates, treating an omitted outfit
position as `"back"` and rejecting conflicts.

Project identity is injected into the Vue shell and the HTML delivered before
Vue runs. PWA metadata remains separate and supplies browser tags, the manifest,
and icons. The palette selected in `appearance.paletteId` is resolved at build
time and its CSS tokens are included in the static HTML; the application does
not offer runtime palette selection. Vite generates the manifest from PWA
metadata, serves it in development, and includes its contents in the production
offline cache. The service worker uses the project ID and its registration scope
to isolate caches, then replaces the previous version of that deployment on
activation.

The `app-view.vue` shell synchronizes the `body` layout classes with the panel
state in the store and removes them on unmount. The panel manages its
interactions and focus without owning the lifecycle of those classes.

### Store scope

The step 6 analysis retains one store per application, using Vue's native
reactivity rather than splitting it or introducing Pinia. Before cleanup, the
store exposed 22 methods: three were used only by tests and were removed. The
panel consumes the look, presets, and layout; the wardrobe consumes the look,
category, and its loading state; the shell and status controller consume
presentation states. The outfit controller coordinates these domains without
duplicating their state, and the PWA and preview services publish offline and
download states respectively.

The invariant is one current look and one preset selection token per store
instance, constructed once in `main.ts`. The category loading token is
separate: it protects item availability, not look selection. A manual selection
or Reset invalidates the preset selection; a preset or Reset also publishes the
active category result and invalidates its previous loads. These transitions
remain explicit in the controller and are covered by loading and exclusion
tests. Store actions remain the only way to modify state; images and the canvas
remain outside reactivity. Splitting the store or using Pinia would add wiring
without removing duplicated behavior or meeting a need for shared state between
instances.

On large screens (above 720 px), the preview determines the shared height of
both panels: their top and bottom edges align without distorting the image. The
wardrobe uses `contain: size` so its content does not enlarge the row; only its
item list scrolls. The mobile panel retains its independent layout.

On large screens, the header and workspace share the same bounds
(`--workspace-max-width` and `--workspace-gutter`) to align the logo on the left
and actions on the right.

The presentation uses a solid blue background, flat surfaces without panel
borders or shadows, and a shared `--radius` for components. Outlines remain
reserved for item selection and keyboard focus.

Category buttons display a check mark in a circle to the left of the label when
an item is worn in that category, independently of the category being viewed.
Their accessible name also indicates "item equipped"; `aria-pressed` remains
reserved for the viewed category. Indicators follow presets, manual selections,
exclusions, item removal, and Reset.

The `wardrobe-island.vue` region reads the category, look, and loading result
from the reactive store. The controller does not modify this region's nodes; it
signals the start and result of a load to the store, then the component displays
cards from the available IDs published with that result, the partial-load
notice, or the retry button. Images and their caches remain in `image-loader`,
outside Vue reactivity.

Interface colors, typography, reusable spacing, control sizes, focus,
transition durations, and stacking levels are defined as custom properties in
`:root` in `main.css`. Responsive variants redefine these variables where
necessary. Media-query breakpoints and component-specific geometry adjustments
remain literal; document proportions come from the manifest. Custom properties
cannot replace breakpoints in media-query conditions.

### Startup

1. `project.ts` gathers the catalog and this build's defaults. The model
   transforms each `Outfit` into a preset with its resolved `Item` objects and
   complete `Look` (category → ID or `null`). It checks IDs and references,
   then the project's declared requirements and exclusions.
2. `main.ts` verifies that the project's preferred preset and initial category
   exist in the catalog, then copies the preset look into a new store. Without
   categories or presets, two `null` values produce an empty look. A missing
   reference causes an explicit startup error; the project does not silently
   inherit the first preset.
3. After the canvas mounts, the composable initializes the renderer and
   controller, connects the size and density observers, then calls `startApp()`.
4. The controller loads the required background, character, and selected
   pieces, then the optional remainder of the configured initial category. It
   publishes the loading result to the store, marks the preview ready, then
   draws and preloads neighboring presets and other pieces. Vue displays options
   and cards from the reactive state.
   The first entries of `catalog.backgrounds` and `catalog.bases` are the
   startup and Reset defaults; both collections must be nonempty.

### Selections and concurrency

- Body and background are independently selected scene layers, not clothing
  categories. A scene selection loads its image before changing state. Separate
  request tokens prevent stale loads from replacing a newer choice or Reset;
  failures leave the current image selected. Presets preserve both selections.
- Selecting a category publishes its loading state, then loads its images before
  displaying cards. A failure does not empty the grid: cards whose sprites are
  decoded are displayed, a notice with a "Try again" button replaces the
  others, and the status reports how many images failed. A token prevents a
  stale response from replacing the active category state or reporting an error.
- A manual selection applies the catalog's declared exclusions
  (`incompatibleCategories`) and checks that requirements remain satisfied
  before modifying the store, synchronizing the recognized preset, and
  redrawing.
- A preset selection obtains a monotonic token from the store. After loading,
  only the current token can apply the look or report an error. Manual
  selections and Reset invalidate pending requests and immediately release the
  controls; Vue displays the requested preset or the one matching the current
  look.
- Two separate caches retain in-flight loads and decoded images. `loadImage()`
  always returns a promise. `getSprite()` returns a sprite only when the image
  is decoded. `getMissingSourcesForPreset()` also counts images still loading
  as missing: a preset selection then waits for them instead of drawing too
  early. A failure is removed from the cache to allow a retry.
- At startup, the background, character, and current look are required: their
  failure is reported and the application does not start. Other pieces in the
  initial category are optional, and the wardrobe retry notice applies.
- Selection and startup errors are reported to status and the console;
  preloading errors are logged without blocking selection.

## Contracts and invariants

The `Catalog`, `Item`, `Outfit`, and `Look` types are defined in `src/types.ts`,
alongside the supporting `Placement`, `Crop`, `Layer`, `Category`,
`CompositionLayer`, `SceneShadow`, `OutfitPreset`, `SpriteManifest`, and
`Sprite` contracts. Categories are project data; the model checks their IDs and
references at runtime. The `catalog.categories` array determines display order,
independently of the composition defined in `project-config.json`. The latter
places the base character and each category exactly once; it can place
categories behind the character.

- `Outfit` is a preset definition: omitted keys are empty categories.
- `Look` is the current selection: empty categories are represented by `null`.
  Category IDs remain strings so the catalog is the source of truth; the model
  and tests check references at runtime.
- `project-config.json` is the shared source for categories, wardrobe rules,
  and defaults. `sprite-catalog.ts` uses it directly; Python tools read the same
  JSON rather than parsing TypeScript formatting to discover categories or rules.
- `ProjectData` groups the catalog, build values `preferredPresetId` and
  `initialCategory`, and scene composition. The preferred preset and initial
  category must exist in the catalog, except for a project with no categories
  or presets, where both are `null`. The initial category is also the one Reset
  restores. The composition places the base character and each category once;
  its order is the project owner's responsibility and the floor shadow is
  optional.
- The store copies the initial and replacement looks. `getOutfit()` exposes a
  read-only reactive view of the current look; only store actions can modify it.
  After replacement, call `getOutfit()` again to get the new view. Look values
  are strings or `null`.
- None buttons are offered only if activating them preserves all required
  categories and groups. The controller also checks manual selections before
  removing incompatible categories.
- `Catalog.requiredCategories` lists always-required categories;
  `requiredCategoryGroups` lists groups where at least one category must be
  selected. Both can be empty. The model validates these rules and rejects
  contradictory or impossible configurations.
- `Catalog.incompatibleCategories` lists pairs of categories that cannot be worn
  together. A pair applies in both directions, the model rejects a preset that
  combines both categories, and the controller applies exclusions to manual
  selections without silently removing a required category. These rules and
  Ranma's drawing order are detailed in the
  [technical constraints](../.github/technical-constraints.md).
  Dresses and jumpsuits remain above shoes. Aprons and pinafores (`aprons`) are
  optional layers above clothing and below hair; on their own with hair, they do
  not satisfy preset requirements. Jumpsuits exclude pants, dresses, and
  bodysuits, but remain compatible with tops and underwear. Dresses and tops
  exclude each other. These examples describe Ranma's rules; each project
  declares its own requirements and exclusions. Gloves and bracelets cannot be
  worn together.

## Assets and geometry

Photoshop exports of the same size remain intact in `assets/sprites/`. Their
`assets/sprites/<name>.png` path is a stable catalog and manifest key, not the
URL loaded by the browser.

`scripts/optimize-sprites.py` produces WebP files under
`public/images/optimized/` and the manifest under `src/data/`. The script also
writes the manifest's JSDoc header: do not edit this generated file manually.
Thumbnails are produced in `public/images/thumbnails/` by the preparation or
generation scripts. Vite copies `public/` into `dist/` and uses the relative
base `./`; manifest URLs therefore start with `images/`, without a `public/`
prefix.

`scripts/prepare-sprites.py` imports explicit
`<category-id>__<item-id>.png` exports and historical aliases declared by the
project in `project-config.json`. Explicit names retain the exact ID; aliases
are compared case-insensitively and normalize their numeric suffix. With
catalog updates enabled, numbered items form a preset by matching numeric suffixes.
Imports from project-root `.tmp` enable catalog updates automatically; other
source folders require `--update-catalog` or `--outfit`. An empty or omitted
trigger-category list groups all numbered wearables; a nonempty list requires
a configured trigger category to be present. Project defaults fill missing categories
if their items exist in those categories; explicit selections can supplement or
replace those defaults, but cannot contradict a newly imported item. Incomplete
or incompatible groups fail the same rule checks as the TypeScript catalog. With
a nonempty trigger list, a group without a matching category is skipped; a corresponding explicit specification
remains a standalone preset. Without a catalog update, no preset is created.

Preset IDs contain ASCII digits only; the runtime model and importer reject
non-numeric IDs. IDs are compared after leading-zero normalization, without
rewriting existing IDs. Each item selected in a preset must also end with ASCII
digits. The update preserves catalog records, comments, and custom fields, and
stops if a record cannot be safely interpreted. `--dry-run` checks names,
case-insensitive collisions, artwork, dimensions, groups, and rules without
writing. Apply copies PNGs to `assets/sprites/`, leaving source exports intact,
stages the catalog, thumbnails, WebP files, and manifest, then publishes changes
with rollback; if rollback fails, a recovery folder contains backups and exact
instructions. `scripts/generate-thumbnails.py --dry-run` also checks its sources
and crops before generating images.

The partial artwork update command targets an existing outfit and stages
replacement and new wearable assets from `.tmp` without removing omitted
artwork. It updates affected thumbnail crops and generated assets together
with catalog selections. Shared item replacements affect every referencing
outfit; category configuration and draw order remain owner-controlled.

The canvas represents the entire Photoshop document. Placements, thumbnail
crops, and manifest offsets are in document pixels; WebP scale does not change
alignment. The background is never cropped. The renderer composes the
background, optional shadow, character, and clothing in the project-defined
order. It checks that the character and each category appear exactly once. The
ratio supplied by the manifest also feeds the CSS layout, then the renderer
adapts canvas resolution to its CSS dimensions and `devicePixelRatio`.

The download does not save the visible canvas, whose size depends on the window
and screen density. `exportPreview()` redraws the look with the same composition
on an offscreen canvas of fixed width (2400 px, capped at WebP resolution): the
resulting PNG is identical regardless of device.

## Type checking and validation

`vue-tsc` checks application TypeScript modules and `.vue` templates in strict
no-emit mode; `tsconfig.node.json` checks the catalog validator with Node types.
`tsconfig.test.json` checks tests and their doubles in strict mode. Vite and its
Vue plugin produce the site's JavaScript. ESLint and Prettier also cover `.vue`
components. Tooling configurations remain JavaScript.

```powershell
npm run typecheck
npm run lint
npm run format:check
npm test
```

Do not hide errors with `@ts-ignore`, `any`, or an unjustified cast. Types do
not replace runtime data validation. ESLint uses the Babel parser for
TypeScript syntax; undefined names and unused local variables in TypeScript
files are checked by the compiler.

CI runs lint, formatting, type checks, catalog validation, tests, sprite
verification, and the Vite build. PRs to `main` or `develop` build `dist/`
without deployment; only pushes to `main` and manual runs on `main` can trigger
Pages deployment. Browser checks (visual parity, mobile panel, PNG download,
preview, and Pages) remain the maintainer's responsibility, in accordance with
the [migration plan](migration-vite.md).
