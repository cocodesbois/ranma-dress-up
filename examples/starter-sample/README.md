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
records. The checked-in sample starts with the scene and body only; the import
command below creates its wearable items and explicit `sunny-day` preset.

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

For your own art, copy the new PNGs to a fresh staging directory first and name each
`<category-id>__<item-id>.png`. Never point the importer at your only copy
of source artwork: it moves validated staging files into `assets/sprites/`.
The dry run checks names, transparency, dimensions, collisions and explicit
preset rules before writing:

```powershell
python scripts/prepare-sprites.py .\starter-assets --dry-run --outfit "sunny-day:hair=cloud-curls,tops=sun-shirt,bottoms=leaf-skirt,accessories=star-pin"
```

When the plan is correct, repeat without `--dry-run`:

```powershell
python scripts/prepare-sprites.py .\starter-assets --outfit "sunny-day:hair=cloud-curls,tops=sun-shirt,bottoms=leaf-skirt,accessories=star-pin"
```

The importer preserves the source PNGs' pixels, adds catalog entries and the
explicit preset, and generates WebP sprites, thumbnail crops and the manifest.
It refuses collisions rather than replacing an existing item. To replace a
sample layer, first make a backup outside the project, update the catalog
reference, then remove only the explicitly identified obsolete sample files.
`npm run validate:catalog` reports stale or unreferenced sources, thumbnails
and optimized images; remove only those named files after confirming they are
no longer used, then rerun validation. No cleanup command deletes user files.

## Validate and run

Regenerate icons after changing `iconSource`, then run all repository checks:

```powershell
python scripts/generate-icons.py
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
