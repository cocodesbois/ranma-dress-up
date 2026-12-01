# Dress-up starter

This clean starter is made from the shared Vue, TypeScript and Vite application
without copying Ranma artwork or Ranma-specific configuration. Its sample is a
small portrait paper doll with original, reproducible artwork.

The starter code and its documentation use the MIT License in the root
`LICENSE`.
That license does not apply to third-party art, characters or trademarks.
The sample illustrations are generated from
`examples/starter-sample/create_artwork.py` using Pillow; they were created
for this sample and do not use reference artwork. The source artwork, generator
script and its provenance are included to make the origin inspectable.

## Create a clean local project

From a checkout of the starter repository, choose a new destination that does
not already exist. The scaffold command refuses to overwrite an existing
directory, excludes Ranma source and generated assets, and stages the complete
copy before creating the destination:

```powershell
python scripts/create-starter.py ..\sunny-paper-doll
Set-Location ..\sunny-paper-doll
npm ci
```

No separate template repository is created by this workflow. The sample and
starter remain in the existing repository; publishing a separate template or
asset bundle requires a separate project decision.

## Start working in the new project

Open the new project folder in VS Code, then select **Terminal > New Terminal**
to start a terminal at the project root. Create and activate a Python virtual
environment there (activate it again whenever you open a new terminal):

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## Project identity and configuration

Edit `src/data/project-config.json` to set the app/cache ID, app name and
accessible labels, download filename, base path, theme colors, icon source,
defaults, categories and wardrobe rules. IDs are lowercase and stable. The
preferred preset and initial category must exist in the catalog. For a project
with no categories or presets, set both defaults to `null` for an empty look.

Edit `composition.layers` in `src/data/project-config.json` to list the body and every selectable category
exactly once in draw order. Move categories before the body when the body
should cover them. Review overlap yourself; the optional `composition.shadow`
property can be omitted. No shared
Vue component, renderer or asset tool needs project-specific edits.

`src/data/sprite-catalog.ts` defines the scene, base character and catalog
records. The checked-in sample starts with the scene and body only. Its
staging folder has one complete outfit, with every wearable item numbered
`001`.

## Artwork and imports

All layers in one project must have identical canvas dimensions and be drawn
for the same pose. Keep each exported PNG intact. The sample uses a 480 x 720
canvas. Its reproducible artwork script is
`examples/starter-sample/create_artwork.py`; the generated source PNGs are
already included. Pillow is required by the import and asset tools:

```powershell
python -m pip install Pillow
```

To regenerate the sample PNGs, first back up the sample paths, then run this
from the project root. It refuses to overwrite existing files unless
`--force` is explicit:

```powershell
python examples\starter-sample\create_artwork.py --force
```

For your own art, copy PNGs to a fresh staging directory first and name each
`<category-id>__<item-id>.png`. A trailing number groups new items into a
numbered preset only when at least one item is in a configured trigger category.
This sample uses `bottoms` and `tops` as triggers; numbered hair-only or
accessory-only imports remain items and do not create presets. `numberedImport`
in `src/data/project-config.json` owns filename aliases, trigger categories and
defaults. This sample has no aliases and no defaults. Defaults can fill missing
categories only when they reference an existing item in that category; new
imports take precedence. `--outfit` can add a shared existing item to a
numbered group or create a standalone numeric preset. The app rejects
nonnumeric preset IDs. Every item selected by an outfit must also have a
trailing number in its item ID.

The `starter-assets` fixture contains the four pieces of one outfit, all
numbered `001`. From the project root, preflight the automatic `001` group and
an explicit numeric mapping for that same preset:

```powershell
python scripts/prepare-sprites.py .\starter-assets --dry-run --update-catalog --outfit "001:hair=cloud-curls001,tops=sun-shirt001,bottoms=leaf-skirt001,accessories=star-pin001"
```

Confirm the plan lists only preset `001` with all four numbered items. The
explicit mapping agrees with the inferred group and does not create another
preset. If a filename, item ID, output path or preset ID collides, rename the
incoming item or choose an unused numeric preset ID; never overwrite or reuse
an existing record. Numeric IDs that normalize to the same number also collide.

When the plan is correct, repeat the same command without `--dry-run`:

```powershell
python scripts/prepare-sprites.py .\starter-assets --update-catalog --outfit "001:hair=cloud-curls001,tops=sun-shirt001,bottoms=leaf-skirt001,accessories=star-pin001"
```

The importer leaves staging PNGs unchanged, adds catalog entries and presets,
and generates optimized WebP sprites, thumbnail crops and the sprite manifest.
It validates names, geometry, rules, catalog references and case-insensitive
path collisions before writing. A failed publication is rolled back; if
rollback cannot safely finish, keep the reported recovery directory and follow
its file-by-file `RECOVERY.txt` instructions. Do not delete user files to clear
a collision. Keep original artwork backed up outside the staging folder.
`npm run validate:catalog` reports stale or unreferenced sources, thumbnails
and optimized images; remove only files it identifies after confirming they are
no longer used, then rerun validation.

The explicit numeric-preset path also works by itself. In a fresh scaffold,
use the same numbered fixture and omit `--update-catalog`; `--outfit` implies
the catalog update and supplements the inferred `001` preset:

```powershell
python scripts/prepare-sprites.py .\starter-assets --dry-run --outfit "001:hair=cloud-curls001,tops=sun-shirt001,bottoms=leaf-skirt001,accessories=star-pin001"
python scripts/prepare-sprites.py .\starter-assets --outfit "001:hair=cloud-curls001,tops=sun-shirt001,bottoms=leaf-skirt001,accessories=star-pin001"
```

Preset IDs in this starter must be numeric, and each import command requires
at least one PNG in its staging folder.

## Validate and run

Regenerate icons after changing `iconSource`, build runtime WebP files for all
source sprites, then run all repository checks:

```powershell
python scripts/generate-icons.py
python scripts/optimize-sprites.py
python scripts/optimize-sprites.py --check
npm run lint
npm run format:check
npm run typecheck
npm test
npm run validate:catalog
npm run build
npm run dev
```

Open the Vite URL to try the sample. `npm run preview` serves the production
build. The Pages workflow builds PRs targeting `main` or `develop`; configure
the new project's Pages settings before deployment. Review responsive layout,
alignment, reset, PNG export and offline behavior in a browser before release.
