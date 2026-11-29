---
name: add-outfit
description: Add new outfit sprites to Ranma Dress Up. Use when the user adds PNGs exported from Photoshop, mentions a new outfit or new clothing items, asks to rename sprites, or replaces an existing sprite image.
---

# Add sprite artwork and presets

1. Ask for the PNG export folder if missing. Copy exports into a staging folder,
   keep a separate backup outside it, and note the importer leaves source files
   untouched. Explicit filenames use
   `<category-id>__<item-id>.png` and categories from
   `src/data/project-config.json`. Projects may also declare case-insensitive
   historical filename aliases there; the longest alias wins and its trailing
   number is normalized. Explicit-form item IDs and basenames remain exact.
2. Choose catalog behavior:
   - `--update-catalog` adds items and automatically groups numbered imports
     only when a configured `triggerCategories` entry is present. Project
     `defaults` fill missing categories only when the referenced existing item
     matches that category. Other numbered groups are reported as skipped.
   - Repeat `--outfit ID:CATEGORY=ITEM,...` to supplement a triggered group
     with shared/existing items, replace a configured default, or create a
     standalone numeric preset. A conflicting selection for a category
     already imported into that group is an error. Numeric IDs compare after
     leading-zero normalization and padding to three digits. `--outfit`
     implies `--update-catalog`.
     Every item selected in a preset must end with an ASCII numeric suffix.
     Non-numbered items may be imported without creating a preset, but cannot be
     selected into one.
   - Without either option, the importer prints item snippets but creates no
     presets and does not update the catalog.
3. Run a dry run, for example:
   `python scripts/prepare-sprites.py <folder> --dry-run --update-catalog`.
   Review its item, preset, default/shared selection, skipped-group and output
   plans. A dry run changes no files.
4. If the plan is correct, repeat the same command without `--dry-run`. The
   importer rejects invalid aliases/names, case-insensitive path collisions,
   duplicate items or presets, invalid/transparent PNGs, canvas-size
   mismatches, unsafe catalogs and presets that violate project rules.
   Catalog, thumbnails, WebP and manifest are staged before publication;
   publication failures are rolled back. If rollback cannot safely complete,
   preserve the reported `.prepare-sprites-*` recovery directory and follow
   its file-level instructions before retrying.
5. Run:
   - `python scripts/optimize-sprites.py --check`
   - `npm run lint`
   - `npm run format:check`
   - `npm run typecheck`
   - `npm test`
6. Follow the detailed instructions in the README section
   “Add a new outfit manually (end-to-end)”.

Requires Node.js 22.18+ in the 22.x line (as in CI), or 24.11+, and Python with Pillow (`pip install pillow`).
Follow [technical constraints](../../technical-constraints.md) and
[architecture](../../../docs/architecture.md). The app and its tests use TypeScript and Vite.
