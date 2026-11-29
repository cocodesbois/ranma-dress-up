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

## Project identity and configuration

Edit `src/data/project-config.json` to set the app/cache ID, app name and
accessible labels, download filename, base path, theme colors, icon source,
defaults, categories and wardrobe rules. IDs are lowercase and stable. The
preferred preset and initial category must exist in the catalog.

Edit `src/data/project.ts` to list the body and every selectable category
exactly once in draw order. Move categories before the body when the body
should cover them. The optional `shadow` property can be omitted. No shared
Vue component, renderer or asset tool needs project-specific edits.

`src/data/sprite-catalog.ts` defines the scene, base character and catalog
records. The checked-in sample starts with the scene and body only. Its
independent staging fixtures include both named items and numbered variants.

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
numbered group or create a separate named preset.

The `starter-assets-numbered` fixture includes `tops__sun-shirt028.png` and
`bottoms__leaf-skirt028.png`, alongside unnumbered items. From the project root,
preflight the automatic `028` group and a separate named `sunny-day` preset in
one import. The numbered preset selects the new numbered top and bottom while
sharing the imported `cloud-curls` hair and `star-pin` accessory; the named
preset selects the corresponding unnumbered items:

```powershell
python scripts/prepare-sprites.py .\starter-assets-numbered --dry-run --update-catalog --outfit "028:hair=cloud-curls,accessories=star-pin" --outfit "sunny-day:hair=cloud-curls,tops=sun-shirt,bottoms=leaf-skirt,accessories=star-pin"
```

Confirm the plan lists preset `028` with `tops=sun-shirt028`,
`bottoms=leaf-skirt028`, `hair=cloud-curls` and `accessories=star-pin`, plus
the explicit named preset `sunny-day`. If a filename, item ID, output path or
preset ID collides, rename the incoming item or choose an unused preset ID;
never overwrite or reuse an existing record. Numeric IDs that normalize to the
same number also collide.

When the plan is correct, repeat the same command without `--dry-run`:

```powershell
python scripts/prepare-sprites.py .\starter-assets-numbered --update-catalog --outfit "028:hair=cloud-curls,accessories=star-pin" --outfit "sunny-day:hair=cloud-curls,tops=sun-shirt,bottoms=leaf-skirt,accessories=star-pin"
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

The existing named-preset path also works by itself. To try it without numbered
grouping, use the unnumbered `starter-assets` fixture in a fresh scaffold:

```powershell
python scripts/prepare-sprites.py .\starter-assets --dry-run --outfit "sunny-day:hair=cloud-curls,tops=sun-shirt,bottoms=leaf-skirt,accessories=star-pin"
python scripts/prepare-sprites.py .\starter-assets --outfit "sunny-day:hair=cloud-curls,tops=sun-shirt,bottoms=leaf-skirt,accessories=star-pin"
```

The explicit named preset path remains supported independently of numbered
grouping. Each import command requires at least one PNG in its staging folder.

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
