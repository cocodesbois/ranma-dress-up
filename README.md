# Ranma Dress-up Studio

A responsive, static dress-up app built from the existing Ranma artwork. Select a numbered outfit preset or choose individual pieces by category, reset to the original look, or download the look as a PNG of fixed size (2400 px wide), whatever the screen. Hairstyles are always selected.

On mobile, open the wardrobe to keep the entire preview visible above it. Swipe the
category and item rows horizontally, or use **Expand** to browse a larger grid and
**Compact** to return to the smaller, icon-only wardrobe. The status, reset and save
controls remain available above it. Closing and reopening starts in compact mode.
Above 720 px, including tablet widths, the wardrobe remains beside the preview.

## Run locally

Install Node.js dependencies once from the repository root (Node.js 22.18+ in
the 22.x line, or 24.11+):

```powershell
npm install
```

Start the local dev server:

```powershell
npm run dev
```

Open the URL displayed by Vite (usually `http://localhost:5173`). The optimized sprites the app loads are committed in `public/images/optimized/` (see below), so nothing needs to be generated before running it.

### Build and preview

```powershell
npm run build
npm run preview
```

### Install and use offline

The production build includes a web app manifest and a service worker. On a
supported browser, open the deployed app over HTTPS (or the local preview on
localhost) and use the browser's install option. After the first online visit,
the service worker downloads the application and its optimized images and
thumbnails; leave the page open until that download completes before going
offline. The header shows when offline access is ready, or if setup failed.
The wardrobe and PNG export then work without a connection.

The offline cache is updated on a subsequent visit after a deployment. An
already-open app keeps its previous version until its tabs are closed, so a
new version does not mix with assets from the old one. Service workers are not
registered by the Vite development server.

### Technical checks

```powershell
npm run lint
npm run format:check
npm run typecheck
npm test
```

`npm run typecheck` checks the TypeScript application, catalog validator and
Vitest tests in strict mode, using the shared contracts in `src/types.ts`; it
emits no files. Run the tests with `npm test`.
See [Architecture](docs/architecture.md) for module responsibilities, data flow
and the checked scope.

The planned reusable starter migration is tracked in
[Dress-up starter migration](docs/starter-migration-plan.md).
The independent, rights-cleared sample and its local setup workflow are
documented in [Starter setup](docs/starter-setup.md).
The proposed one-command replacement workflow is planned in
[Simpler starter artwork replacement](docs/starter-artwork-replacement-plan.md).

### App icons

The identity section in `src/data/project-config.json` names the icon artwork
and background color. Browser icons, the header logo, the 180px Apple touch
icon, and the 192px/512px install icons use that artwork, centered without
cropping, stretching or added padding. Non-square artwork is contained against
the configured background. The source can be a raster image or a self-contained
SVG with a viewBox; raster artwork is embedded in the SVG, not vector traced.
Each ICO frame is rendered at its own size. The same section configures the
app's HTML title, accessible branding, download filename, web manifest and
deployment base path.

After replacing the source or changing the background, regenerate the committed
icons:

```powershell
python -m pip install -r scripts/requirements-icons.txt
python scripts/generate-icons.py
```

## Sprite assets and catalog

The Photoshop exports live in `assets/sprites/` as PNGs, all with the same canvas size (the Photoshop document, currently 6643 x 6507 px). They are the source of truth and are never modified by the tooling. The app does not load them directly: it loads the optimized WebP equivalents from `images/optimized/` at runtime (generated under `public/images/optimized/`, see [Optimized sprites](#optimized-sprites-webp)), loading each wardrobe category only when it is opened. The preview shows the whole `background.png` scene, uncropped, with every sprite at its original position on it. Item cards use pre-generated thumbnail images from `images/thumbnails/` at runtime (generated under `public/images/thumbnails/`) and fall back to runtime crop rendering only when a thumbnail file is missing.

The catalog's `bases` and `backgrounds` arrays may contain multiple scene
variants; the first of each is the default. Add source PNGs on the same document
canvas, add their IDs, labels and sources to those arrays (and placement for
bodies), then regenerate optimized sprites and the manifest. Background
filenames start with `background` so they remain full-frame. The wardrobe
offers selectors when multiple variants exist; presets preserve the selection
and Reset returns to the defaults. For complete starter imports, name numbered
variants `body002.png`, `background002.png`, etc.

Project identity, deployment metadata, categories, wardrobe rules and startup
defaults live in `src/data/project-config.json`, which is shared by the app,
Vite and sprite tooling.
Wearable items and outfit mappings live in `src/data/sprite-catalog.ts`:

- Add every wearable as one entry in `items`, with a unique stable `id`, a category ID declared in `project-config.json`, a display `label`, its image `source` (the PNG export in `assets/sprites/`; the app maps it to the optimized WebP through the manifest), thumbnail image `thumbnailSource`, thumbnail crop (in pixels of the Photoshop document), and canvas `placement`.
- Add looks separately in `outfits`. Each outfit has its own `id`, `label`, and an `items` object mapping category IDs to catalog item IDs, for example `{ tops: "top001", pants: "pants001", hair: "hair001" }`. Outfit IDs do not identify or determine image names.
- Each category can have at most one item in an outfit because it is a key in the mapping. Omit a category key when the outfit has no item in that category; outfits may share the same catalog item ID. Keep only one catalog entry for a shared item; it appears once in its category regardless of how many outfits use it.

### Add items to an existing outfit

From the project root, use the incremental importer, not `npm run import:project`
(which replaces the complete artwork set):

1. Stop the app and back up the new nontransparent PNG exports. They must use
   the existing document canvas and pose. Empty `.tmp` of leftover PNGs, then
   copy **only the new files** into it.
2. Check `src/data/sprite-catalog.ts` for the numeric outfit ID, its existing
   category selections and unused item IDs. For example, to add a hat and gloves
   to outfit `028`, if those categories are unselected and the IDs are unused,
   name the exports `hats__hat028.png` and `gloves__gloves028.png`. Categories
   must already be declared in `src/data/project-config.json`.
3. Preview the import, explicitly mapping each new item to the existing outfit:

```powershell
python scripts/prepare-sprites.py .\.tmp --outfit "028:hats=hat028,gloves=gloves028" --dry-run
```

4. Review the item, preset and output plans. If correct, repeat the same
   command without `--dry-run`:

```powershell
python scripts/prepare-sprites.py .\.tmp --outfit "028:hats=hat028,gloves=gloves028"
```

The importer adds the PNGs to `assets/sprites/`, creates optimized WebP images,
thumbnails and the manifest, and updates the item entries and outfit mapping in
`src/data/sprite-catalog.ts`. It removes the imported copies from `.tmp`; keep
your backups. Review the generated labels and mapping, then run
`python scripts/optimize-sprites.py --check` and `npm run dev` to check the look.

Use your actual outfit ID, categories and unique item IDs in the example.
Numeric suffixes on the new items matching the outfit number avoid accidentally
creating another numbered outfit. Automatic grouping alone cannot update an
existing outfit: `--outfit` is required. Existing selections are preserved;
the importer rejects attempts to replace one, duplicate IDs and invalid
category combinations. An outfit can contain only one item per category, and
every selected item ID must end in ASCII digits. See the detailed import and
recovery notes below.

### Add a new outfit manually (end-to-end)

When you receive new Photoshop exports, follow this sequence from the repository root.

1. Copy the new PNG exports to project-root `.tmp` and keep a separate backup.
   Successfully imported PNGs are removed only when the folder is the
   project-root `.tmp`; other source folders are left untouched. Name files
   `<category-id>__<item-id>.png`, using a declared category and a unique
   lowercase item ID. For example, `tops__top028.png` and
   `pants__pants28.png` become `top028.png` and `pants28.png`. These explicit
   names keep their item IDs exactly as supplied. Projects may also configure
   historical filename aliases; Ranma accepts recognized garment aliases with
   an optional non-letter-delimited prefix, case-insensitively. Export every
   sprite on the project's shared document canvas. To add scene variants,
   use `body002.png` or `background002.png` (lowercase `body` or
   `background` followed by optional ASCII digits); names and IDs are kept
   exactly. These may be imported alongside wearables.
2. Run a dry run first:

```powershell
python scripts/prepare-sprites.py .\.tmp --dry-run
```

      - Imports from project-root `.tmp` update the catalog automatically.
        For another source folder, add `--update-catalog` to enable this behavior.
        Trailing ASCII digits group new items by outfit number
        (`top028` and `pants28` both map to `028`).
        Numbers are zero-normalized and padded to at least three digits; large
        values have no integer-size limit. With no configured trigger categories,
        every numbered wearable group creates a preset: `xxx_top005.png` and
        `xxx_shoes005.png` create outfit `005` in a project declaring `top`
        and `shoes` categories. A nonempty `numberedImport.triggerCategories`
        list restricts grouping to groups containing one of those categories.
        Ranma creates groups only when a new
        clothing item is present and fills missing hair with the configured
        existing `hair001` item. A new item takes precedence over that default.
      - Projects own their filename aliases, trigger categories and defaults in
        `src/data/project-config.json`. The starter has its own independent
        configuration and does not inherit Ranma aliases or defaults.
      - `--outfit` remains repeatable for numeric IDs only. Every item selected
        by a preset must also have a trailing ASCII number. It supplements a
        matching triggered group, can add shared existing items such as
        `shoes001`, and may override a configured default. A different explicit
        item for a category already imported into that group is an error. If a
        numbered group has no trigger category, an explicit mapping for that
        number creates a separate preset and does not absorb the skipped items.
        An explicit mapping with no matching triggered group remains standalone.
        `--outfit` implies `--update-catalog`.
      - `--update-catalog` without `--outfit` adds items, scene variants and
        eligible numbered presets. Bodies enter `bases` with shared placement;
        backgrounds enter `backgrounds`. Scene variants do not create presets
        or thumbnails. Background WebPs retain the full document canvas.
        For source folders other than project-root `.tmp`, omitting both options
        prints snippets without updating the catalog or creating presets.
      - The dry run lists item, preset, default/shared selection, skipped-group
        and generated-output plans without writing files. It rejects invalid
        names and aliases, case-insensitive path collisions, invalid or
        transparent PNGs, inconsistent canvas sizes, duplicate IDs, unsafe
        catalogs and presets that violate project rules.

3. If the dry run looks correct, run the same command without `--dry-run`:

```powershell
python scripts/prepare-sprites.py .\.tmp
```

      The importer stages catalog, thumbnail, optimized sprite and manifest
      outputs before publishing them. Publication failure rolls back the files
      it changed. If rollback itself cannot safely complete, it preserves a
      `.prepare-sprites-*` recovery directory with the original catalog/manifest
      backups and exact recovery instructions; review that directory before
      retrying. It never overwrites colliding sprite/output files; catalog and
      manifest replacements are staged and recoverable. A `.tmp` cleanup
      failure after publication is reported separately; do not repeat the
      import, and remove remaining files manually after inspection.

4. Review the generated labels and preset mappings. The importer validates
every inferred and explicit preset against existing item categories and the
project's `requiredCategories`, `requiredCategoryGroups` and
`incompatibleCategories`. Preset IDs are compared after numeric normalization;
existing catalog IDs and mappings are never rewritten. Hair items default to
`hairPosition: "back"`; set `hairPosition: "front"` on a hair item in
`src/data/sprite-catalog.ts` to use hair's configured composition position.
Place hair after the clothing it should cover in `composition.layers`.

- Keep `source` as `assets/sprites/<name>.png`.
- Keep `thumbnailSource` as `images/thumbnails/<item-id>.png` (no `public/` prefix).

5. If you edited or replaced any existing PNG (not just adding new files), run:

```powershell
python scripts/optimize-sprites.py
python scripts/generate-thumbnails.py
```

6. Verify optimized assets are up to date:

```powershell
python scripts/optimize-sprites.py --check
```

7. Run project checks (install dependencies first if needed):

```powershell
npm ci
npm run lint
npm run format:check
npm run typecheck
npm test
```

8. Browser validation during the Vite migration is maintainer-owned.
   - Use `npm run dev` to review new wardrobe entries and alignment.
   - Use `npm run build` then `npm run preview` for a production-like check.
9. If the README preset list changes, update it in the same PR.
   Commit generated files together with source PNGs:
   - `public/images/optimized/`
   - `public/images/thumbnails/`
   - `src/data/sprite-manifest.ts`
     Keep manifest output generated; do not hand-edit manifest geometry or URLs.

### Naming new image files

Use lowercase, descriptive, stable names based on the item's category and identity or appearance, not the outfit number. Separate words with hyphens and use the same stem for the catalog item ID and image filename when choosing a new filename. For example, `assets/sprites/pants-straight-black.png` can use the catalog ID `pants-straight-black`. If retaining extraction-generated or otherwise provided filenames, use a descriptive catalog item ID even when it differs from the filename. Add the image asset and its item entry to `src/data/sprite-catalog.ts`; then reference its ID in any outfit definitions that use it. Run the optimization script after adding or changing any sprite (`scripts/prepare-sprites.py` does it for new files).

Keep existing item entries, IDs, and image filenames unchanged unless there is a specific migration need. When an existing duplicate pair is explicitly identified for cleanup, keep the lower-numbered image as the canonical asset and remove the redundant higher-numbered file. Use one canonical catalog item and reference its ID from every outfit that uses it. For example, the catalog uses `pants001` in Outfits 01 and 03, and `pants004` in Outfits 04 and 05.

Pants, slips, and tights have their own categories; the Slips and Tights categories contain individual options (the tights category also includes socks). Outfits 01-27 are available as presets, including Outfit 06 with its top, jumpsuit (overalls), slip, and shoes, Outfit 07 with its dress and shoes, Outfit 08 with its top, slip, tights, and bracelets, Outfit 09 with its bodysuit, tights, shoes, hat, and accessories, Outfit 10 with its top, pants, and shoes, Outfit 11 with its bodysuit, shoes, and accessories, Outfit 12 with its bodysuit, shoes, and accessories, Outfit 13 with its dress and shoes, Outfit 14 with its top and pants, Outfit 15 with its top, pants, and shoes, Outfit 16 with its jumpsuit, shoes, and bracelets, Outfit 17 with its top, pants, hat, and shoes, Outfit 18 with its top, pants, and shoes, Outfit 19 with its bodysuit and shoes, Outfit 25 with its jumpsuit, top, gloves, shoes, and accessories, and Outfit 27 with its top, slip, tights, shoes, and hat. Individual category selections remain available.

**Jumpsuits** contains one-piece garments with trouser legs, including
`jumpsuit006` and `jumpsuit016`.
**Bodysuits** contains leotard-style garments; **Dresses** contains actual dresses.
Tops can be layered with jumpsuits, but not dresses. Jumpsuits exclude pants, dresses,
and bodysuits, but preserve bras, slips, and tights. Bodysuits exclude tops,
pants, dresses, slips, and jumpsuits; pants also exclude dresses.

**Aprons & pinafores** (`aprons`) is an optional overlay category, initially empty
and ready for future exports. It draws above clothing and below hair, has a None
option, and introduces no exclusions. An apron can accompany a jumpsuit, dress,
or top/pants combination, but does not satisfy a preset's clothing requirement
alone. Both jumpsuits and dresses draw above shoes so their hems can cover them.

The GitHub Pages workflow checks lint, formatting, TypeScript types, catalog IDs/outfit rules, asset files and unused files, tests, and optimized sprites, then builds with Vite and publishes `dist/`. Pull requests run the same checks and build without deploying. Full-size exports in `assets/sprites/` are not published. Run `npm run validate:catalog` locally to check catalog data, source images, optimized images, and thumbnails.
`npm run validate:catalog` also enforces that `items` in `src/data/sprite-catalog.ts` stay ordered by catalog category and item ID.

### Optimized sprites (WebP)

The full-size PNGs are far heavier for the browser than for the network: a 6643 x 6507 image takes about 173 MB of memory once decoded, even when it is mostly transparent. `scripts/optimize-sprites.py` therefore builds the files the app actually loads:

```powershell
python scripts/optimize-sprites.py
```

For every PNG in `assets/sprites/` it writes `public/images/optimized/<name>.webp`, cropped to the bounding box of its non-transparent pixels and downscaled to 50% (WebP quality 85), and records the crop offsets in `src/data/sprite-manifest.ts`. The renderer uses these offsets to draw each sprite at exactly the same place as the full-size export. Files whose name starts with `background` are not cropped. The whole sprite set drops from about 78 MB to about 2.5 MB.

- **Resolution:** the preview shows the whole document, so a 50% sprite is pixel-perfect up to a canvas 3321 px wide (about 1100 CSS px at 3x density). Change `DEFAULT_SCALE` or `DEFAULT_QUALITY` in `scripts/sprite_optimize.py` to change this; the full-size exports are never touched, so you can rebuild at any time with `--force`.
- **Photoshop workflow:** unchanged. Export at the same canvas size as before, add the PNGs to `assets/sprites/` (or use `scripts/prepare-sprites.py`), then run the script. Only new or changed files are converted (it compares file hashes), so re-runs are fast.
- **Generated files:** commit `public/images/optimized/` and `src/data/sprite-manifest.ts` together with the PNGs. Do not edit them by hand. All PNGs must have the same canvas size; the script stops otherwise.
- **Checking:** `python scripts/optimize-sprites.py --check` fails when a PNG is new, changed or removed without re-running the script. It needs no Pillow and runs in the Pages workflow before deployment.
- Other options: `--force` rebuilds everything, `--lossless` writes lossless WebP (much larger), `--scale` and `--quality` are for experiments (the next run without them rebuilds with the defaults).

Python with Pillow is required to build (`pip install pillow`).
The local virtual environment folder (`.venv/`) is intentionally ignored by Git.

### Regenerate thumbnails

When thumbnail crops or source sprites change, regenerate static thumbnails from the catalog:

```powershell
python scripts/generate-thumbnails.py
```

For specific items only:

```powershell
python scripts/generate-thumbnails.py --only top001 dress007
```

## Developer constraints

Technical data and runtime constraints for future Copilot/dev sessions are documented in `.github/technical-constraints.md`.
Module responsibilities and the catalog → store → controllers → renderer flow
are documented in [Architecture](docs/architecture.md). The
[add-outfit skill](.github/skills/add-outfit/SKILL.md) describes the asset/catalog
workflow; [the migration plan](docs/migration-vite.md) records the Vite steps.
