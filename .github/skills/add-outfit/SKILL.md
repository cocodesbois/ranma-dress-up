---
name: add-outfit
description: Add new outfit sprites to Ranma Dress Up. Use when the user adds PNGs exported from Photoshop, mentions a new outfit or new clothing items, asks to rename sprites, or replaces an existing sprite image.
---

# Replace a starter's artwork

For a starter project, prefer complete replacement over incremental imports:

1. Copy the full artwork set into the project-root `.tmp` directory. Include
   `body.png` and `background.png`, plus optional variants such as
   `body002.png` and `background002.png`; wearables are optional and
   use `<prefix>_<category><number>.png` or `<category-id>__<item-id>.png`.
   Categories are discovered from names,
   so no catalog or category edits are needed first. Keep a separate backup;
   successful imports remove their PNGs from `.tmp`.
   Prefixes can begin with a lowercase letter or digit and contain lowercase
   letters, digits, and internal hyphens or underscores. Prefixes are discarded:
   `anything_shoes001.png` generates item `shoes001`.
2. Run `npm run import:project -- --dry-run` and review the plan, then run
   `npm run import:project` to apply the complete replacement. The current input
   set is authoritative, including removals and changed canvas dimensions.
3. Review and edit `composition.layers` in
   `src/data/project-config.json` after the first replacement; the generated
   order is only a starting point and does not infer garment overlap. Run
   `npm run dev`. Later imports preserve the relative order of retained layers;
   refill `.tmp` with the complete set before each replacement.
   Later replacements preserve settings and presets, rejecting missing references
   or conflicting selections until the owner resolves them. Hair items default
   to `"back"`; set `hairPosition: "front"` on a hair item in
   `src/data/sprite-catalog.ts` to use hair's configured composition position.
4. With only body and background input, the app starts with an empty look and
   no active wardrobe category.

Artwork replacement does not change application identity, branding or icons.
Customize those separately in `src/data/project-config.json`; after changing
`iconSource`, run `python scripts/generate-icons.py`.

## Update an existing outfit partially

For changed and new wearables in an existing outfit, copy only the PNG exports
to project-root `.tmp` and keep separate backups. Declare any new categories
and their composition layer positions in `src/data/project-config.json` first.
Stop the app, then run `npm run update:artwork -- --outfit 005 --dry-run` and
review the plan before applying it with
`npm run update:artwork -- --outfit 005`. Replace `005` with the existing
outfit ID. The command updates matching sprites, adds new selections and
regenerates affected assets without removing omitted artwork. A shared item
replacement affects every outfit that uses it. Successfully imported `.tmp`
PNGs are removed; keep the reported recovery directory if recovery is needed.
Commit `src/data/project-import-state.json` with the updated assets.

## Advanced: add artwork incrementally

Use the existing incremental importer only when adding to an existing catalog
without replacing the complete artwork set. Ask for the PNG export folder if
missing. Copy exports into project-root `.tmp` and keep a separate backup.
Successfully imported PNGs are removed from `.tmp`; other source folders are
left untouched. Dry runs and successfully rolled-back imports retain the inputs.
Use `<prefix>_<category><number>.png` for the same canonical naming as full
replacement, or `<category-id>__<item-id>.png` to specify an exact item ID.
Wearable categories must exist in
`src/data/project-config.json`. Projects may also declare case-insensitive
historical filename aliases there; the longest alias wins and its trailing
number is normalized. Explicit names and configured aliases take precedence
over generic export names. Explicit-form item IDs and basenames remain exact.
Scene variants can be mixed with wearables using `body002.png` or
`background002.png`: use lowercase `body` or `background` followed by optional
ASCII digits. Scene IDs and filenames remain exact.

Choose catalog behavior:

- Project-root `.tmp` imports automatically update the catalog and create
  outfits from matching numbered wearable suffixes, without additional flags.
  An empty or omitted `triggerCategories` list groups all numbered wearables.
  A nonempty list restricts grouping to groups containing one of its categories;
  other numbered groups are reported as skipped. For other source folders,
  `--update-catalog` enables catalog updates and the same grouping behavior.
  Project `defaults` fill missing categories only when the referenced existing
  item matches that category.
- Repeat `--outfit ID:CATEGORY=ITEM,...` to supplement a triggered group with
  shared/existing items, replace a configured default, or create a standalone
  numeric preset, or add selections to an existing preset. A conflicting
  existing selection or selection for a category already imported into
  that group is an error. Numeric IDs compare after leading-zero normalization
  and padding to three digits. `--outfit` implies `--update-catalog`.
  Every item selected in a preset must end with an ASCII numeric suffix.
  Non-numbered items may be imported without creating a preset, but cannot be
  selected into one.
- Bodies use shared placement in `bases`, backgrounds enter `backgrounds`, and
  neither creates presets or thumbnails. Background WebPs retain the full canvas.
- For source folders other than project-root `.tmp`, omitting both options
  prints snippets but creates no presets and does not update the catalog.

Run a dry run, for example:

```text
python scripts/prepare-sprites.py .tmp --dry-run
```

Review its item, preset, default/shared selection, skipped-group and output
plans. If correct, repeat the same command without `--dry-run`. The importer
creates hair items whose omitted `hairPosition` defaults to `"back"`.
Set `hairPosition: "front"` on a hair item to use hair's configured position.
The importer rejects invalid aliases/names, case-insensitive path collisions, duplicate
items or conflicting presets, invalid/transparent PNGs, canvas-size mismatches, unsafe
catalogs and presets that violate project rules. Catalog, thumbnails, WebP and
manifest are staged before publication; failures are rolled back. If rollback
cannot safely complete, preserve the reported `.prepare-sprites-*` recovery
directory and follow its file-level instructions before retrying.

Run:

```text
python scripts/optimize-sprites.py --check
npm run lint
npm run format:check
npm run typecheck
npm test
```

Follow the detailed instructions in the README section
“Add a new outfit manually (end-to-end)”.

Requires Node.js 22.18+ in the 22.x line (as in CI), or 24.11+, and Python with Pillow (`pip install pillow`).
Follow [technical constraints](../../technical-constraints.md). The app and its
tests use TypeScript and Vite.
