# Create your own dress-up project

Follow these steps once to make a new app from the starter. You will work in
your own project folder, separate from Ranma Dress-up Studio.

## 1. Install the tools

Install [Git](https://git-scm.com/downloads),
[Node.js](https://nodejs.org/) 22.18 or newer in the 22.x series, or 24.11 or
newer, and [Python](https://www.python.org/downloads/). On Windows, allow the
Python installer to add Python to PATH. Close and reopen your terminal after
installing them.

The commands below are for PowerShell on Windows. Open a terminal in the
folder where you want to keep your projects: in File Explorer, right-click
an empty area and choose **Open in Terminal**. Type each command and press
Enter. Wait for each to finish successfully before running the next one.

## 2. Get the starter and create your project

1. If you have not already cloned this repository, run:

   ```powershell
   git clone https://github.com/cocodesbois/ranma-dress-up.git
   ```

   If you already have a clone, open a terminal in its parent folder instead.
   A downloaded ZIP is not enough: the starter generator needs the Git clone.

2. Enter the repository and install the image tools required to create the
   project:

   ```powershell
   Set-Location .\ranma-dress-up
   python -m pip install -r scripts/requirements-icons.txt
   ```

   If your existing clone has a different folder name, use that name instead.

3. Create your project next to the repository:

   ```powershell
   python scripts/create-starter.py ..\my-dress-up
   ```

   `my-dress-up` is an example name; you can choose another folder name. The
   destination must not already exist. The command creates it without
   changing the original repository.

4. Open the new project and install its tools:

   ```powershell
   Set-Location ..\my-dress-up
   npm ci
   python -m pip install -r scripts/requirements-icons.txt
   ```

   Use your chosen name if you changed it in the previous command.

5. Start the sample app:

   ```powershell
   npm run dev
   ```

   Open the local address printed in the terminal. The starter shows a sample
   body and background and an empty wardrobe. Press **Ctrl+C** in the terminal
   to stop the app.

## 3. Add your artwork

Open `README.md` in your **new project folder** for the step-by-step guide:
prepare images, add outfits, update existing images, and add bodies or
backgrounds. You can also read the
[starter guide in this repository](../examples/starter-sample/README.md).
Keep a separate backup of your original PNGs; successful imports remove their
copies from the project's `.tmp` folder.

<details>
<summary>Advanced reference: starter internals and recovery</summary>

# Starting an independent dress-up app: reference

The starter's primary artwork workflow replaces the sample completely. Copy
`body.png`, `background.png`, optional numbered variants such as `body002.png`
and `background002.png`, and any wearable PNGs into the
project-root `.tmp` folder. Name wearables
`<prefix>_<category><number>.png`, for example `character_top001.png`;
categories are discovered from those names, so unfamiliar categories and
canvas dimensions work without editing the catalog first. Every image must be
a valid, nontransparent PNG with the same canvas size and pose.
Prefixes may start with a lowercase letter or digit and contain lowercase
letters, digits, and internal hyphens or underscores. Prefixes are discarded:
`anything_shoes001.png` becomes `shoes001.png`. Files with the same category
and normalized number collide even if their prefixes differ.
Alternatively, `<category-id>__<item-id>.png` preserves an explicit item ID;
items without a numeric suffix do not generate presets. With no presets, the
app starts with an empty look and keeps the wardrobe usable.

Review the read-only plan, then apply it:

```powershell
npm run import:project -- --dry-run
npm run import:project
```

The current `.tmp` set is authoritative, including removals and changed canvas
dimensions. A successful import removes its input PNGs from `.tmp`; dry runs
and replacements rolled back successfully leave them in place. Keep a separate
original-artwork backup and refill `.tmp` with the complete set for each later
replacement. The importer replaces active scene/body
references, categories, items, presets and generated artwork assets. The first
replacement of an untouched starter creates a deterministic initial layer order; review and edit
`composition.layers` in `src/data/project-config.json` before running the app.
It does not infer garment overlap. Imports preserve configured
categories, item labels and placements, presets, defaults, rules and import
settings. They reject missing references and conflicting preset selections;
edit those deliberately or restore the artwork before retrying. They preserve
retained layer order and append new categories. Body/background-only input
produces an empty look on the first replacement; later remove dependent
settings and presets first.

New body and wearable entries use `sharedSpritePlacement` in
`src/data/sprite-catalog.ts`. Editing it moves all entries that reference it
together. Explicit per-item or body placement objects remain independent and
are preserved on replacement; older generated catalogs may contain such
objects and can be changed to reference `sharedSpritePlacement` manually.

Hair items may set `hairPosition: "front"` in `src/data/sprite-catalog.ts`;
otherwise they default to `"back"`. Front uses the hair entry's position in
`composition.layers`, so place it after the clothes it should cover. Back
draws immediately after the body. The position follows the selected hair item,
including when it is chosen independently of a preset.

Artwork replacement does not change application identity, branding, deployment
settings or icons. Configure those separately in
`src/data/project-config.json`. Choose one of the eleven built-in themes by setting
`appearance.paletteId` to `ranma-classic`, `terracotta-studio`,
`botanical-garden`, `lavender-bloom`, `coastal-teal`, `sunset-coral`,
`citrus-grove`, `berry-rose`, `glacier-blue`, `plum-saffron` or `aqua-depth`. The choice is
compiled into the page; visitors do not switch palettes at runtime.
The original Ranma Classic remains the default; the other ten palettes use
the approved color references. Existing palette IDs remain unchanged even where
their color pairings have changed.

Some reference colors use white text at less than the 4.5:1 contrast recommended
for normal text, including `terracotta-studio`, `botanical-garden`,
`coastal-teal`, `citrus-grove`, `glacier-blue` and `aqua-depth`. Consider this
accessibility limitation when choosing a palette.

Keep the PWA-only `pwa.themeColor` and `pwa.backgroundColor` separate from the
page palette. Vite applies `themeColor` to the browser theme metadata and web
manifest on the next build. `backgroundColor` controls the manifest background
and generated icon backgrounds; after changing it (or `identity.iconSource`),
run `python scripts/generate-icons.py` and commit the generated files in
`public/`. Rebuild and deploy to publish changed metadata or icons. For additions that should not replace
the current complete artwork set, use the advanced incremental
`python scripts/prepare-sprites.py` workflow documented in the scaffold README.

### Replacement ownership and recovery

The initial ownership boundary is the current generated manifest's source/WebP
paths, catalog item source/thumbnail paths, and the base/background sources
referenced by the catalog. Only conventional, flat files in `assets/sprites`,
`public/images/optimized` and `public/images/thumbnails` may be adopted;
ambiguous paths, links (including directory junctions), case aliases and
unowned destination collisions fail before publication. Unreferenced files
are not swept or deleted.

A successful import writes versioned `src/data/project-import-state.json` with
SHA-256 hashes of its owned assets. Commit this state with imported data/assets.
Do not delete it to bypass a conflict: it also distinguishes the first import
from later imports with user-owned layer ordering. Later imports refuse changed
or missing owned assets and untracked active manifest/catalog paths. Incremental
imports update this state in their publication transaction. To reconcile a
project imported with an older tool, keep backups and refill `.tmp` with the
complete desired set. Run `npm run import:project -- --dry-run
--reconcile-ownership` and review `adoptedAssetFiles`, `replacedAssetFiles`
and `removed.assetFiles`. If every adopted file is yours and the plan is
correct, apply using `npm run import:project -- --reconcile-ownership`.
Adopted assets may be replaced or removed. Changed or missing tracked assets
still require restoration from backup. Never claim ownership of unrelated files.

Each apply retains `.import-project-<id>` with `backups`, `journal.json`,
`RECOVERY.txt` and staged evidence. Backups preserve replaced and removed bytes;
they are retained even on success. Inputs, backups and the publication lock are Git-ignored, excluded from
scaffold copies and outside Vite's public build inputs. The incremental
importer's `.prepare-sprites-*` recovery directories are ignored and excluded
as well. Keep a separate original-artwork backup too.

Publication uses atomic **per-file** replacement, not an atomic switch of the
entire project. Stop dev/build processes during apply so readers cannot observe
an intermediate set. A cooperative exclusive `.import-project.lock` prevents
simultaneous imports. The importer checks planned inputs and target hashes
again before publishing and before each target write. Do not edit project
files during apply; these guards are not filesystem-wide locking against
arbitrary concurrent writers.

On publication failure, rollback restores only targets still matching this
attempt's published hashes, preserving detected external edits. If rollback
cannot finish, retain the reported directory and follow its exact per-file
`RECOVERY.txt` instructions using the before/after hashes and backup locations
in `journal.json`. An interrupted process also leaves a write-ahead journal;
new imports refuse pending recovery. Stop other import/dev/build processes,
restore each target whose hash matches the recorded after state, leave targets
already matching the before state alone, and manually reconcile any other hash.
Only after recovery, mark the journal status `rolled-back` and remove a stale
`.import-project.lock` if no importer is running. A directory without a journal
contains pre-publication staging only; inspect and move it outside the project
before retrying. Completed backups may be archived outside the project once
they are no longer needed.

The starter sample lives in `examples/starter-sample/`. It uses five supplied
1024 x 1536 PNGs: body, background, hair, dress and shoes. The sample config
and incremental fixtures use the three wearable categories, ordered as shoes,
dress and hair. `examples/starter-sample/install_sample_artwork.py` copies the
images unchanged into the sample and incremental fixtures. No Ranma artwork
is included in a scaffold.

The project owner selected MIT for original application code and documentation.
The root `LICENSE` explicitly excludes Ranma artwork, characters, names,
trademarks and other third-party materials. The approved sample PNGs were
derived by extracting/reconstructing layers from a generated flattened
illustration; their provenance is distinct from the application code. No
standalone template repository or separate asset bundle is being created;
starter code and sample artwork remain in this repository.

## Create and use a clean sample app

Run from the repository root and choose a destination that does not exist:

```powershell
python scripts/create-starter.py ..\sunny-paper-doll
Set-Location ..\sunny-paper-doll
npm ci
python -m pip install -r scripts/requirements-icons.txt
```

The command refuses an existing destination and builds in a temporary sibling
before placing the finished app. It copies shared source and tooling,
substitutes the sample configuration and excludes Ranma assets, the repository's
`docs` and `examples` folders, `.tmp` inputs, recovery backups, build output,
untracked files and `.env` files. The generated app has an empty wardrobe,
working initial body/background assets and generated PWA icons, so it can start
before the first artwork import.
The generated README contains the starter instructions; it is not duplicated in
a `docs` folder. The command does not modify or delete user files.

The scaffold creates an empty `.tmp` directory in the new project's root.
Copy the complete artwork set into it:
`body.png`, `background.png`, optional numbered variants such as `body002.png`
and `background002.png`, and optional wearables named
`<prefix>_<category><number>.png`. Categories are discovered from filenames,
so no catalog or category edits are needed first. All images must be valid,
nontransparent PNGs with the same canvas size and pose. The optional
`replacement-artwork` fixture in the scaffold is a complete example set.

Review the read-only plan, then apply the replacement:

```powershell
npm run import:project -- --dry-run
npm run import:project
```

The current `.tmp` set is authoritative, so removing a wearable removes its
active item and generated assets, and changed dimensions are supported. Successful
imports remove their PNG inputs; keep a separate complete backup for future
replacements. The initial layer order is deterministic, not overlap
aware: review and edit `composition.layers` in
`src/data/project-config.json` before running `npm run dev`. Later imports
preserve compatible settings and presets, retain the order of existing
categories, and append new ones. Missing references and conflicting preset
selections stop the import until resolved.

Commit `src/data/project-import-state.json` together with the imported catalog
and artwork assets. Later full replacements use it to verify owned assets and
preserve the order of retained layers.

Artwork replacement and application identity are separate. The importer
preserves app name, accessible labels, download filename, deployment settings,
branding and icons. Change those separately in `src/data/project-config.json`;
after changing `iconSource`, run `python scripts/generate-icons.py`.

For additions to an existing catalog that should not replace the complete
artwork set, use the advanced incremental alternative:

```powershell
python scripts/prepare-sprites.py .\.tmp --dry-run
python scripts/prepare-sprites.py .\.tmp
```

Incremental imports require configured categories and use filename aliases,
optional triggers and defaults. Project-root `.tmp` imports update the catalog
automatically and group wearables by numeric suffix: `xxx_top005.png` creates
outfit `005` when `top` is a declared category. Empty or omitted trigger
categories group all numbered wearables; a nonempty list restricts grouping to
matching categories. They leave existing items in place and remove successfully
imported PNGs only when the source is project-root `.tmp`. An explicit
`--outfit` can add selections to an existing preset without replacing existing
selections; automatic grouping alone cannot change it. The scaffold's
generated `README.md` documents both workflows and the recovery instructions.

The scaffold omits tests that assert Ranma-specific catalog IDs, presets and
exclusions; shared rendering, loading, UI, catalog-validation and configuration
tests remain. Add focused tests for the new project's own wardrobe rules.

The scaffold has no new repository or deployment target. A maintainer must
review the sample in a browser for alignment, responsive layout, reset, PNG
export and offline behavior before release.

</details>
