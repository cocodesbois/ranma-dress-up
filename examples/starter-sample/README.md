# Dress-up starter

This clean starter is made from the shared Vue, TypeScript and Vite application
without copying Ranma artwork or Ranma-specific configuration. Its sample is a
full-body paper doll with shoulder-length brown hair, a white shirt with a
small pin, blue trousers and white shoes included in the body layer.

The starter code and its documentation use the MIT License in the root
`LICENSE`. That license does not apply to third-party art, characters or
trademarks. The six approved sample PNGs were supplied with the project and
derived by extracting/reconstructing layers from a generated flattened
illustration. The artwork installer copies those provided images byte-for-byte;
it does not draw, reconstruct or resize them.

## Create a clean local project

From a checkout of the starter repository, choose a destination that does not
already exist. The scaffold command refuses to overwrite it and excludes
Ranma assets, `.tmp` inputs, recovery backups and generated build output:

```powershell
python scripts/create-starter.py ..\sunny-paper-doll
Set-Location ..\sunny-paper-doll
npm ci
python -m pip install Pillow
```

No separate template repository is created by this workflow.

## Replace the starter artwork

Copy the **complete** artwork set into the project-root `.tmp` directory:

- Exactly one `body.png` and one `background.png`.
- Zero or more wearables named `<prefix>_<category><number>.png`, such as
  `character_top001.png`, `character_pants001.png`, and
  `character_cape001.png`. Category IDs are discovered from the names, so
  unfamiliar categories are fine. Use one item per category in each numbered
  outfit; `1`, `01` and `001` identify the same outfit.
- Every image must be a valid, nontransparent PNG with the same canvas size and
  pose. Keep a separate original-artwork backup outside the project; the
  importer never rewrites `.tmp` inputs.

The included `replacement-artwork` folder is an optional complete example set.
To try it, make a copy rather than editing the fixture:

```powershell
New-Item -ItemType Directory -Force .tmp | Out-Null
Copy-Item .\replacement-artwork\*.png .\.tmp\
npm run import:project -- --dry-run
```

Review the read-only plan. When it is correct, apply the full replacement and
review the generated composition:

```powershell
npm run import:project
```

The first import replaces the sample wardrobe and dimensions. It creates
categories, items, presets, thumbnails, optimized images and the manifest from
the filenames and artwork; do not edit the catalog or declare categories first.
The initial body/category layer order is only a deterministic starting point.
Open `src/data/project-config.json` and edit `composition.layers` to fix garment
overlap before running the app:

```powershell
npm run dev
```

On later imports, the current `.tmp` set is authoritative, including removals
and changed dimensions. The importer keeps your relative order for retained
layers, removes obsolete categories and appends newly discovered ones. Stop
dev/build processes during apply. Keep `.tmp` originals and the retained
`.import-project-*` backups until the replacement is verified; follow any
reported `RECOVERY.txt` instructions and do not delete recovery evidence.

With only `body.png` and `background.png`, the app starts with an empty look and
no wardrobe category. It does not invent a category or require a wearable.

## Identity and advanced incremental imports

Artwork replacement does not rename the app or replace its branding. Set the
app name, accessible labels, download filename, deployment path, theme and
`iconSource` separately in `src/data/project-config.json`. After changing the
icon source, regenerate icons with `python scripts/generate-icons.py`.

For adding artwork to an existing catalog without replacing its complete
artwork set, use the advanced incremental alternative:

```powershell
python scripts/prepare-sprites.py <folder> --dry-run --update-catalog
python scripts/prepare-sprites.py <folder> --update-catalog
```

That workflow requires declared categories and uses the project's configured
filename aliases, triggers and defaults; it does not remove existing items.
See the detailed “Add a new outfit manually (end-to-end)” instructions in the
root README. Its `.prepare-sprites-*` recovery directories must also be kept
until recovery is complete.

## Validate and run

The replacement command generates runtime assets. Check the project and build
it with:

```powershell
npm run validate:catalog
npm run build
npm run dev
```

`npm run preview` serves the production build. Configure Pages separately
before deployment, then review alignment, responsive layout, reset, PNG export
and offline behavior in a browser.
