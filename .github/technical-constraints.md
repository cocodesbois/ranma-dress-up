# Technical constraints for Copilot dev sessions

Use this file as the source of truth for data and behavior constraints when changing the dress-up app.

## Project and catalog data constraints

1. `src/data/project-config.json` is the shared source for category IDs and
   labels, required categories/groups, incompatible pairs, startup defaults and
   ordered scene composition.
   The TypeScript catalog and Python sprite tooling must consume this file;
   do not parse TypeScript formatting to discover project rules.
2. `categories[*].id` values from the shared configuration define valid outfit keys.
   Every key in `outfits[*].items` must match an existing category ID.
3. `items[*].id` values are globally unique and are the only valid references in outfits.
4. For every outfit mapping (`{ category: itemId }`), the referenced item must exist and its `item.category` must equal the mapping key category.
   The selected item ID must also end with ASCII digits.
5. `requiredCategories` lists categories every outfit must select;
   `requiredCategoryGroups` lists groups where each outfit must select at least
   one category. Both may be empty. Every reference must name a declared
   category, groups must be nonempty and contain unique IDs, and the combined
   requirements must be satisfiable with the incompatibility pairs.
6. Preset IDs contain ASCII digits only. Preset IDs and image filenames are
   independent; do not infer item filenames from preset IDs.
7. Keep shared item IDs reused across outfits instead of duplicating catalog items.
8. `incompatibleCategories` is a list of `[categoryA, categoryB]` pairs of category IDs that cannot be worn together. Both IDs must exist, a pair works in both directions, and no outfit may contain items from both categories of a pair (`createOutfitPresets` throws otherwise).

## Application identity and PWA constraints

1. `src/data/project-config.json` is the source of truth for the build identity,
   selected appearance palette and PWA metadata: app/cache ID, visible and
   accessible branding, download filename, deployment base path, and icon
   artwork path.
2. `identity`, `appearance` and `pwa` are separate config sections.
   `appearance.paletteId` selects a curated palette from
   `src/data/color-palettes.ts`; Vite writes its CSS tokens into the static HTML
   during development and production builds. There is no runtime palette
   selector.
3. `src/data/app-metadata.ts` exposes typed identity to the Vue shell;
   `src/data/pwa-metadata.ts` exposes browser/install metadata to Vite. Keep
   PWA-only colors out of runtime UI state. The Vite metadata plugin generates
   pre-Vue HTML and the web manifest from the same configuration; do not
   hardcode a second identity in `index.html` or a static
   `public/manifest.webmanifest`.
4. Keep the default Vite base path relative (`./`) unless the deployment needs
   a configured path. The HTML icon links, manifest start URL/scope/icons and
   service-worker registration must resolve consistently under that path.
5. `pwa.themeColor` sets browser theme metadata; `pwa.backgroundColor` sets the
   manifest background and generated icon backgrounds. After changing
   `pwa.backgroundColor` or `identity.iconSource`, run
   `python scripts/generate-icons.py` and commit the generated files in
   `public/`. A changed `pwa.themeColor` is included in the next Vite build.
   Do not hand-edit generated files in `public/`.
6. The generated service worker precaches the built HTML, manifest and assets.
   Its cache namespace includes the configured app ID and registration scope;
   the content hash distinguishes versions, and activation only removes prior
   versions for that same app and scope.

## Sprite asset constraints

1. `assets/sprites/*.png` are the Photoshop exports and the source of truth. All source layers within one project share its canvas size and pose; separate projects may use different document dimensions. Never resize, crop or rewrite them with tooling.
2. The app loads `images/optimized/*.webp` at runtime (generated under `public/images/optimized/`). Offsets in document pixels are in `src/data/sprite-manifest.ts`, keyed by the PNG path (`items[*].source`). Both the WebP files and the manifest are generated: commit them, never edit them by hand.
3. Every PNG must have an up-to-date manifest entry. `python scripts/optimize-sprites.py --check` verifies this and runs in the Pages workflow. Run `python scripts/optimize-sprites.py` after adding or changing a PNG (`prepare-sprites.py` already does).
4. Files whose name starts with `background` are never cropped; the preview shows the full image.
5. `items[*].source` keeps pointing at the PNG path. `items[*].thumbnail` and `placement` are expressed in document pixels, not in optimized-image pixels. Static thumbnails are generated from the PNG exports.
6. The Pages workflow builds with Vite and publishes only `dist/`, not source directories or `assets/sprites/`. Vite bundles `index.html` and `src/`, and copies `public/` into `dist/`. Keep runtime assets under `public/images/`; URLs start with `images/`, never `public/`. There is no "Assemble site" step.
7. Prepare explicit imports as `<category-id>__<item-id>.png`, with lowercase
   IDs declared in `src/data/project-config.json`. Exact-form item IDs and
   basenames are preserved. Configured historical filename aliases are
   case-insensitive, select the longest alias, and normalize trailing ASCII
   digits to at least three digits without integer conversion. Project-owned
   `numberedImport.filenameAliases`, `triggerCategories` and `defaults` control
   grouping. An empty or omitted trigger list groups every newly imported numbered
   wearable group into a preset; a nonempty list requires a matching category.
   Project-root `.tmp` imports update the catalog automatically; other source
   folders require `--update-catalog` or `--outfit`.
   New selections override defaults; `--outfit` selections may
   replace defaults or add shared existing items, but cannot conflict with a
   new item or existing preset selection in the same category. Explicit
   `--outfit` can add selections to an existing preset; automatic grouping
   alone cannot modify one. Skipped groups stay separate from standalone
   explicit presets. Both paths validate item categories, required categories
   and groups, and incompatible categories. For other source folders,
   the no-catalog-update mode prints item snippets and creates no presets.

   The importer preserves source pixels and removes successfully imported PNGs
   only when the source is project-root `.tmp`; other inputs remain untouched. It
   preflights case-insensitive path collisions, catalog IDs, aliases, artwork,
   geometry and rules, then stages catalog, thumbnails, WebP and manifest
   before publishing. Failed publication rolls back changed files; if rollback
   cannot safely finish, preserve the reported recovery directory and follow
   its exact file-level instructions. Catalog records and unrelated source text
   remain intact; parsing fails closed when records cannot be understood.

8. For starter projects, `npm run import:project -- --dry-run` is the primary
   artwork workflow and plans a complete replacement:
   it reads `.tmp/body.png`, `.tmp/background.png`, optional numbered scene
   variants such as `.tmp/body002.png` and `.tmp/background002.png`, and optional
   `<prefix>_<category><number>.png` or `<category-id>__<item-id>.png`
   wearable files, discovers categories and
   groups from filenames, and prints a read-only replacement plan.
   Successful publication removes imported PNGs from `.tmp` transactionally;
   dry runs and successfully rolled-back replacements retain them. Keep a
   separate backup and refill the complete set before every later replacement.
   Prefixes can begin with a lowercase ASCII letter or digit and use internal
   hyphens or underscores. Prefixes are discarded: item IDs and generated
   filenames use the category and normalized number, such as `shoes001`;
   explicit item IDs are preserved and non-numbered ones are not grouped. A
   project with categories but no presets starts with an empty look.
   `npm run import:project` applies that same plan after staging and running
   the existing catalog/composition/defaults validator against the staged set.
   The separate incremental `prepare-sprites.py` command also accepts these
   filenames for existing categories, alongside explicit IDs and aliases.
   Replacement tracks owned asset paths/hashes in
   `src/data/project-import-state.json`; retain and commit this state to preserve
   user-owned relative layer order and compatible settings and presets on later
   imports. Incremental imports update ownership transactionally. Explicit
   reconciliation adopts active untracked artwork only after plan review;
   changed owned files still fail closed. Unowned collisions,
   changed owned artwork, links, case aliases and ambiguous paths fail closed.
   Only explicitly owned files are removed. Successful and failed publications
   retain `.import-project-*` backups and journals; incomplete recovery blocks
   further imports. Follow their `RECOVERY.txt` instructions, preserving external
   edits. Stop dev/build processes during apply: publication is atomic per file,
   not a reader-atomic project-wide switch. See the recovery contract in
   [starter setup](../docs/starter-setup.md#replacement-ownership-and-recovery).

## Preview geometry (`src/render/canvas-renderer.ts`)

1. The canvas shows the whole Photoshop document. Its drawing units are `catalog.bases[0].placement.scale` times document pixels, with the document's top-left corner at (0, 0); the aspect ratio comes from `manifest.document`.
2. An item is drawn at `placement.x - placement.regX * scale + sprite.x * scale - origin`, where `sprite.x` is the crop offset from the manifest and `origin` derives from the base placement. Items are expected to use the shared placement; a different placement shifts only that item.
3. Project composition in `src/data/project-config.json` may define a floor shadow in
   document pixels or omit it. The scene configuration validates finite
   coordinates, positive radii and a nonempty fill style.
4. `imageSmoothingQuality` is set to `"high"` in `paintOutfit` because the context state is reset whenever the canvas is resized.
5. The download button saves `exportPreview()`, not the visible canvas: the look is painted again on an offscreen canvas of fixed width (2400 px, capped at the decoded sprites' resolution, `manifest.document` aspect ratio). The saved PNG therefore does not depend on the window size or the device pixel ratio. Painting goes through `paintOutfit` for both, so the composition cannot differ.

## Runtime/UI constraints (`src/ui/outfit-controller.ts`, `src/ui/wardrobe-island.vue`)

1. Required category behavior comes from the project's `requiredCategories` and
   `requiredCategoryGroups`: preset validation and the None control use the same
   requirements, and manual selections are rejected if exclusions would break
   them. Reset restores a validated preset look.
2. Mutual exclusivity rules when selecting an item manually come from `catalog.incompatibleCategories` through `getExcludedCategories` (not from controller code). Ranma's current pairs give:
   - `bodysuits` clears `tops`, `pants`, `dresses`, `slips`, `jumpsuits`
   - `slips` clears `bodysuits`
   - `tops` clears `bodysuits`, `dresses`
   - `pants` clears `bodysuits`, `dresses`, `jumpsuits`
   - `dresses` clears `bodysuits`, `pants`, `tops`, `jumpsuits`
   - `jumpsuits` clears `pants`, `dresses`, `bodysuits`, but preserves tops, bras, slips and tights
   - `gloves` and `bracelets` clear each other
   - `aprons` has no exclusions and can be selected or removed independently
3. A category whose images only partly load still shows the loaded items, plus an alert with a "Try again" button for the others. Items whose sprite is not loaded are never offered, because they could not be drawn. Only the scene, the base character and the current look are required at startup.
   The first body and background are the defaults. Selecting another waits for
   its image to load; a failure leaves the current selection intact. Presets
   preserve these selections and Reset restores the defaults.
4. `catalog.categories` defines wardrobe display order. The ordered composition
   in `src/data/project-config.json` defines the Ranma draw order:
   `bras → slips → tights → bodysuits → pants → tops → gloves → jumpsuits → shoes → dresses → aprons → hair → hats → glasses → necklace → bracelets → accessories`.
   The body entry can appear before or after categories. Dresses and jumpsuits
   render over shoes so their hems can hide them where appropriate. Aprons and
   pinafores render over clothing. Each hair item may set
   `hairPosition` to `"front"` (using hair's configured position)
   or `"back"` (the default, drawing hair immediately after the body, beneath all subsequent
   category layers). Selecting a different hair item, including via a preset or
   Reset, uses that item's position. Each category and the body must
   appear exactly once; runtime validation rejects missing, duplicate or unknown
   entries. Add a category both to `categories` and to this composition at its
   draw position.

5. The renderer sets `--document-ratio` and `--document-aspect-ratio` from the
   generated manifest. Responsive preview layout and canvas rendering therefore
   use the same document geometry.

## Garment classification and imports

- `bodysuits` contains leotard-style garments; `jumpsuits` contains one-piece garments with trouser legs; `dresses` contains actual dresses; `aprons` contains optional aprons and pinafores.
- `jumpsuit006` and `jumpsuit016` belong to `jumpsuits`; presets 006 and 016 use the `jumpsuits` key.
- Import these categories using the configured IDs, for example
  `jumpsuits__jumpsuit006.png` and `aprons__apron006.png`. Export a jumpsuit
  and its apron separately on the shared canvas when they must be independently selectable.

## Modules, documentation and type checking

- `src/main.ts` wires dependencies and mounts Vue; `src/ui/app-view.vue` presents the shell and `src/ui/use-app-preview.ts` owns the canvas lifecycle, startup and download action. Core modules stay independent of the DOM. `src/core/state-store.ts` owns the Vue-reactive state; Vue regions receive its readonly state view while actions remain the mutation API. See [architecture](../docs/architecture.md) for the full flow.
- Document each runtime module's role, dependencies and exports in its JSDoc header, and keep public function contracts current. Do not repeat TypeScript types in JSDoc tags (`@param {string} id`): the signature is the contract, and `tests/source-conventions.test.ts` rejects typed tags. Keep descriptions, as in `@param id - What it identifies`.
- Shared types live in `src/types.ts`: `Catalog`, `ProjectData`, `Item`, `Outfit`, `Look` and supporting geometry/preset/manifest types. Category IDs are project data and are checked at runtime against the catalog. `src/data/project.ts` binds the catalog to the shared configuration. For projects with categories, the preferred preset and initial category must exist at startup; Reset restores both. A project with no categories or presets sets both defaults to `null` and uses an empty look. Use type-only imports where appropriate.
- `vue-tsc` checks application TypeScript and `.vue` templates in strict, no-emit mode; `tsconfig.node.json` checks the Node catalog validator and `tsconfig.test.json` checks the tests.
- Run `npm run typecheck` when changing data or contracts. Structural types do not replace runtime validation of IDs, required categories/groups, incompatibilities or catalog tests.
- Run `npm run validate:catalog` to check catalog IDs, project wardrobe rules, source and optimized sprite files, thumbnails and their crops (whole pixels, inside the document, overlapping the sprite), and files that nothing refers to (unused source images, thumbnails or optimized images fail; an unused `background*` image only warns). The rules live in `scripts/catalog-validation.ts` and are tested in `tests/catalog-validation.test.ts`. The Pages workflow runs this check on every pull request and deployment.
- Preserve generated documentation by editing the template in `scripts/sprite_optimize.py`, not just the manifest output. Do not put braces before the manifest object: Python readers locate the first JSON brace.

## Starter sample

- `scripts/create-starter.py` creates a new, non-existing destination from tracked shared app code and the independent fixture in `examples/starter-sample/`. It must exclude untracked local files (including `.env`), Ranma-specific source artwork and project data, and must never overwrite or delete destination files.
- The starter's primary artwork workflow copies a complete set into project-root `.tmp` and runs `npm run import:project`; categories are discovered from wearable filenames. Review `composition.layers` after the first import. `python scripts/prepare-sprites.py` remains the advanced incremental alternative.
- A generated starter starts before importing artwork: it has a base/background-only catalog, generated sprite manifest and optimized images, null startup defaults and PWA icons. The first complete import replaces this sample project data.
- Commit `src/data/project-import-state.json` with imported catalog and artwork files; later complete replacements use it to validate ownership and preserve retained layer order.
- `.tmp/`, `.import-project-*`, `.import-project.lock` and `.prepare-sprites-*` are local inputs or recovery artifacts: ignore them in Git, exclude them from scaffold copies, and keep them outside build inputs. Vite builds from `src/` and `public/`; it does not copy project-root temporary data.
- The starter's MIT license covers original application code and documentation only; the Ranma artwork and other third-party materials are explicitly excluded. Supplied sample artwork and its byte-preserving installer are documented alongside the sample.
- Validate the scaffold from a fresh temporary destination by following `docs/starter-setup.md`. The generated app uses the existing importer, optimizer, thumbnail, catalog validation and Vite commands.

## Change checklist

- When editing outfits or wardrobe rules, validate every preset against the project's required categories and groups.
- When adding categories/items, update both data and any logic that depends on category IDs.
- When adding or changing a sprite PNG, run `python scripts/optimize-sprites.py` and commit `public/images/optimized/` and `src/data/sprite-manifest.ts`; regenerate thumbnails if the item changed.
- When changing exclusivity (`incompatibleCategories`) or draw order, update this document and the tests, and verify behavior in the browser.
- When changing catalog data or assets, run `npm run validate:catalog`.
- When changing project defaults, keep the preferred preset and initial/reset category in `src/data/project-config.json`; startup must reject missing references with actionable errors.
- Run `npm run lint`, `npm run format:check`, `npm run typecheck` and `npm test` before submitting changes. CI also checks optimized sprites and builds with Vite; visual/browser validation remains the maintainer's responsibility during this migration.
- Vue owns the persistent application UI; controllers orchestrate actions and update the shared Vue-reactive store instead of writing to presentation nodes. Keep canvas contexts, decoded images and image caches outside Vue reactivity; canvas redraws remain explicit.
