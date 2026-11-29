---
name: add-outfit
description: Add new outfit sprites to Ranma Dress Up. Use when the user adds PNGs exported from Photoshop, mentions a new outfit or new clothing items, asks to rename sprites, or replaces an existing sprite image.
---

# Add sprite artwork and presets

1. Ask for the PNG export folder if missing. Files must be named
   `<category-id>__<item-id>.png` using categories from
   `src/data/project-config.json`.
2. Run a dry run with an explicit outfit mapping, for example:
   `python scripts/prepare-sprites.py <folder> --dry-run --outfit "028:hair=hair028,tops=top028"`.
   Use a lowercase named ID or an ASCII numeric ID in `ID:CATEGORY=ITEM,...`
   for each `--outfit`; this flag implies catalog insertion. Numeric IDs are
   compared after zero normalization, and no preset is inferred from filenames.
   Without `--outfit`, no preset is created.
3. If the plan is correct, run the same command without `--dry-run`. The tool
   rejects invalid or transparent PNGs, unknown categories, canvas-size
   mismatches, collisions, catalogs it cannot safely parse and invalid preset
   rules before writing. Existing catalog records and comments are preserved.
4. Run:
   - `python scripts/optimize-sprites.py --check`
   - `npm run lint`
   - `npm run format:check`
   - `npm run typecheck`
   - `npm test`
5. Follow the detailed instructions in the README section
   “Add a new outfit manually (end-to-end)”.

Requires Node.js 22.18+ in the 22.x line (as in CI), or 24.11+, and Python with Pillow (`pip install pillow`).
Follow [technical constraints](../../technical-constraints.md) and
[architecture](../../../docs/architecture.md). The app and its tests use TypeScript and Vite.
