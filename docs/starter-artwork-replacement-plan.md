# Simpler starter artwork replacement

> Historical implementation plan: later import-consistency work supersedes its
> reset, preset and filename assumptions. See [starter setup](starter-setup.md)
> for the current behavior.

## Goal and current limitation

Let a starter owner replace the sample's active artwork and wardrobe in one
operation, without first declaring categories, editing a TypeScript catalog,
configuring filename aliases or writing preset mappings.

`scripts/create-starter.py` produces a sample with an empty wardrobe.
Its setup still requires coordinating project configuration and records in
`sprite-catalog.ts`. The existing
`scripts/prepare-sprites.py` adds items to declared categories, refuses existing
outputs and checks incoming artwork against the current document dimensions.
It is an incremental importer, not a sample-replacement workflow.

The replacement command now supports planning and transactional apply. Making
it the scaffold's primary onboarding workflow remains Step 4.

## Agreed workflow

In the generated project, the owner supplies the complete artwork set:

```text
.tmp\
  body.png
  background.png
  character_top001.png
  character_pants001.png
  character_shoes001.png
  character_top002.png
  character_cape002.png
```

Then:

```powershell
npm run import:project -- --dry-run
npm run import:project
npm run dev
```

The dry run is optional; apply must perform the same preflight automatically.
Layer order is the user's responsibility and must be editable as project data,
without changing TypeScript or reimporting artwork just to reorder layers.

### Input and generated data contract

- Read PNG files directly inside the project-root `.tmp` directory. Require
  exactly one `body.png` and one `background.png`; wearables are optional.
  Leave input files byte-for-byte unchanged.
- Wearable names follow `<prefix>_<category><number>.png`. Parse the category
  and trailing ASCII number after the last underscore, allowing underscores in
  the prefix. Category IDs use lowercase letters and hyphens, beginning with a
  letter; the prefix must be nonempty and the resulting item ID must satisfy
  project identifier and path-safety rules.
- Discover categories from the filenames, not from sample categories or
  historical aliases. Preserve the category token exactly: `top` creates
  `top`, not `tops`. Generate readable category and item labels. Keep item IDs
  deterministic, globally unique and ending with their ASCII numeric suffix.
- Group all wearables by normalized number, without trigger categories.
  Normalize numbers consistently with the existing numeric preset contract:
  `1`, `01` and `001` identify `001`. Reject two items in the same category and
  normalized preset, even if they have different prefixes. Missing categories
  stay empty; do not borrow items from the sample or another preset.
- Derive the new document dimensions from the supplied artwork. Every layer
  must have the same canvas dimensions and contain valid, nontransparent PNG
  artwork. Preserve source PNG bytes; reuse existing image-processing helpers
  to generate thumbnails, WebP and the sprite manifest.
- Choose deterministic startup defaults from the imported presets and
  categories, and print them in the plan. With only body and background,
  produce a valid empty look and no active wardrobe category; do not invent a
  category or require a wearable to make startup and Reset work.
- Replace active scene/body references, categories, items, presets, startup
  defaults and artwork-derived composition. Clear previous wardrobe
  requirements, exclusions, numbered-import aliases/triggers/defaults and
  scene-specific shadow settings rather than retaining sample assumptions.
- Keep project identity, branding, deployment settings and unrelated files
  outside the replacement scope. Replacing icons or renaming the application
  remains a separate identity-setting task. Sample provenance and example
  fixtures may remain as documentation, but must not supply active assets.

### User-owned layer order

Store the ordered body/category composition in `src/data/project-config.json`.
Preserve Ranma's exact existing order when moving its composition there.
Validate that the body and every current category appear exactly once.

On the first replacement, generate a deterministic initial order, explicitly
discarding the sample's order, and report that the owner must review it.
Do not claim the generated order understands garment overlap.
After a successful replacement establishes an imported project, subsequent
imports preserve the owner's relative ordering, remove obsolete categories and
append newly discovered categories with a notice. Track that distinction
explicitly rather than recognizing the sample by category names.

### Replacement and recovery guarantees

This is a full-set replacement command, not an append command. Each run uses
the current `.tmp` set as authoritative, including removals and changed canvas
dimensions.

Validate all names, numeric groups, artwork, geometry and output paths before
publication. Report malformed names, case-insensitive collisions and duplicate
selections with the filename and a remedy; do not silently skip invalid PNGs.
The dry run must not modify project data, staging inputs or generated assets.

Stage the complete new data and generated assets and validate the staged
project before publishing. Retain a recoverable backup of replaced files.
Limit replacement and cleanup to explicitly identified workflow-owned artwork
and data paths; refuse ambiguous ownership rather than deleting unrelated files.
Avoid symlink/path traversal and preserve external edits detected between
planning and publication.

Roll back failed publication. If rollback cannot finish safely, retain recovery
artifacts and report exact remaining changes and recovery instructions. A
successful run leaves no stale active sources, thumbnails, optimized images or
manifest entries. Repeating an unchanged import must not accumulate records or
assets. Neither `.tmp` nor backups belong in Git, scaffold copies or the build.

## Session and PR workflow

Implement four steps, sequentially, with one session and one PR per step against
`main`. Begin each session from the latest merged `main` and verify the preceding
step is merged. Do not start implementation in the Step 0 PR.

Every step includes focused tests and directly related documentation. Keep
Ranma functional, retain the incremental `prepare-sprites.py` interface and do
not rewrite its existing artwork or generated assets as a side effect. Reuse
safe processing and transaction helpers where practical, without broad
unrelated importer refactoring.

| Step | Scope                                                    | Status    | PR / evidence                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| ---- | -------------------------------------------------------- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | Document the agreed contract and implementation sequence | Merged    | [PR #112](https://github.com/cocodesbois/ranma-dress-up/pull/112); merged 2026-12-01                                                                                                                                                                                                                                                                                                                                                                                                         |
| 1    | User-owned composition and empty-wardrobe support        | Merged    | [PR #113](https://github.com/cocodesbois/ranma-dress-up/pull/113); merged 2026-12-01. Composition moved to shared JSON; automated startup/Reset checks and a fresh scaffold's incremental import passed. Browser checks remain maintainer-owned.                                                                                                                                                                                                                                             |
| 2    | Filename discovery and read-only replacement planning    | Merged    | [PR #114](https://github.com/cocodesbois/ranma-dress-up/pull/114); merged 2026-12-01 at 09:25:46Z. Deterministic read-only preflight and full replacement plan.                                                                                                                                                                                                                                                                                                                              |
| 3    | Transactional full-set replacement                       | Merged    | [PR #115](https://github.com/cocodesbois/ranma-dress-up/pull/115); merged 2026-12-01 at 10:28:16Z. Shared preflight; staged generation and existing project validator; explicit hashed ownership; retained backups/write-ahead journal; guarded rollback and recovery blocking. Focused tests cover repeat imports, dimensions/removals/empty wardrobe, layer order, input/identity/unrelated-file preservation, collisions, links, generation/publication failures and incomplete rollback. |
| 4    | Starter onboarding and fresh-scaffold verification       | In review | [PR #116](https://github.com/cocodesbois/ranma-dress-up/pull/116); scaffold workflow verified through fixture import, unfamiliar categories, changed dimensions, removals, preserved layer order and body/background-only input; repository checks passed. Browser checks remain maintainer-owned.                                                                                                                                                                                           |

### Step 1: Simplify project configuration

**Prerequisite:** Step 0 is merged.

Move user-owned composition into the shared project configuration, keeping the
typed `project.ts` boundary as the runtime adapter. Update configuration
consumers, the sample, constraints and architecture documentation consistently.
Support an absent active category for an empty wardrobe across startup,
selection controls, loading and Reset; keep nonempty-project validation strict.

**Acceptance:** Ranma retains its current composition and behavior. Layer order
can be edited in JSON. A body/background-only project starts, renders and resets
without fake categories or wearable requirements. Missing, duplicate or unknown
composition entries still fail with actionable errors.

### Step 2: Discover filenames and produce a replacement plan

**Prerequisite:** Step 1 is merged.

Add the dedicated command and its read-only `--dry-run` path. Discover and
validate `.tmp` inputs and construct a deterministic replacement plan covering
categories, items, presets, defaults, composition, dimensions and file changes.
Plan against the incoming set, not the sample's dimensions or declarations.
Keep planning separate from publication so Step 3 consumes the same result.
Until apply is implemented, invocation without `--dry-run` must explicitly
report that apply is unavailable and change nothing.

**Acceptance:** Unknown categories, underscored prefixes, normalized numeric
groups, new dimensions and body/background-only input are supported. Invalid
names, missing required images, invalid artwork, inconsistent dimensions and
duplicate selections fail without writes. The plan identifies removed sample
data, preserved identity, generated defaults and layer-order changes.

### Step 3: Publish the complete replacement safely

**Prerequisite:** Step 2 is merged.

Enable apply, generating and validating the new project in staging before
publication. Replace all in-scope data and assets, retain a recoverable backup
and remove obsolete workflow-owned outputs. Implement safe rollback and
explicit recovery diagnostics. Record enough ownership and import-state data
for safe repeat imports and preservation of user-owned layer ordering.

**Acceptance:** One command replaces the sample completely. A second import
handles added/removed categories and changed dimensions without stale outputs.
Unchanged reimports are valid. Input originals, unrelated files and identity
settings survive. Injected generation/publication failures demonstrate
unchanged active data or complete rollback; recovery failures retain evidence.

**Implementation evidence (2026-12-01):** Apply consumes `build_plan`, formats
generated data and runs the existing catalog/composition/defaults validator on
the staged project. Hashed asset ownership and import state distinguish first
replacement from later imports. Successful and failed publications retain
backups and a write-ahead journal; incomplete recovery blocks retry. Publication
is atomic per file, not reader-atomic across the full set: stop dev/build
processes during apply. The [recovery contract](starter-setup.md#replacement-ownership-and-recovery)
describes bootstrap ownership, concurrent-edit guards and deliberate ownership
reconciliation after manual/incremental artwork edits.

Automated checks passed: 18 focused importer tests, scaffold exclusion checks,
the complete suite (241 JavaScript/TypeScript tests passed, one skipped;
46 Python tests passed), lint (existing warnings only), formatting, type
checking, catalog validation, optimized-sprite check and Vite build.
The incremental importer was also exercised against an applied replacement
catalog. Ranma source artwork and generated assets remain unchanged. Browser
rendering, layer overlap, Reset, PNG export and offline checks remain
maintainer-owned; Step 4 onboarding/fresh-scaffold end-to-end work is not included.

### Step 4: Make replacement the starter's primary workflow

**Prerequisite:** Step 3 is merged.

Update scaffold generation, sample filenames, generated README, starter setup
documentation and the add-outfit skill so the primary path is copy artwork,
import, review/edit layer order and run. Keep incremental imports documented as
an advanced alternative. Update sample-specific tests so they do not impose
sample categories on imported projects.

Exclude `.tmp`, backups and recovery artifacts from version control, scaffold
copying and builds. Use a disposable fresh scaffold to verify the documented
path, rather than relying only on tests against the source repository.

**Acceptance:** A fresh scaffold accepts unfamiliar categories and a different
canvas size without manual catalog/category/preset edits. Verify a second
replacement and body/background-only input. The README clearly distinguishes
artwork replacement from identity/icon customization and incremental imports.

**Implementation evidence (2026-12-01):** Scaffold README/setup and the
add-outfit skill now lead with complete `.tmp` replacement and explain layer
order, identity customization and the advanced incremental alternative. The
sample fixture includes body, background and wearable layers in the replacement
filename format. `.tmp`, full-set and incremental recovery directories are
Git-ignored, excluded from scaffold copies and absent from the Vite build.
The first scaffold import also exposed an empty-manifest bootstrap collision:
the replacement importer now recognizes catalog-referenced base/background
sources as owned without changing `prepare-sprites.py`. Shared tests now use
project-independent fixtures; the sample-only test skips after replacement.

Fresh scaffold verification applied the example fixture, then replaced it with
unfamiliar `cape` and `glow` categories at 320 x 480, removing old categories
while preserving a user-edited retained layer order; a final body/background-
only replacement at 160 x 240 cleared the wardrobe and startup defaults.
Catalog validation, tests, type checking and build passed in the scaffold, and
the app served HTTP 200. Its build contained no inputs or recovery artifacts.
Repository checks passed: 241 TypeScript tests (one skipped), 46 Python tests,
type checking, formatting, optimized-sprite check, catalog validation and Vite
build. Lint passed with 13 existing warnings. Browser checks for alignment,
overlap, Reset, PNG export and offline behavior remain maintainer-owned.

The sample art was updated to five supplied 1024 x 1536 PNGs: background, body,
hair, dress and shoes. Fixtures retain the supplied pixels;
`install_sample_artwork.py` copies them unchanged into the active sample and
incremental inputs rather than drawing or resizing them. Sample categories,
composition and tests match those assets. A fresh scaffold imported the exact
set twice; the second import preserved a manually changed layer order and the
original project identity. Scaffold tests, type checking, catalog validation,
formatting and build passed, and the rendered app preview showed the replacement
outfit.

## Validation and handoff

Run the smallest focused tests during each implementation step, then the
repository checks applicable before its PR: lint, formatting, type checking and
tests; for changed project data/assets also catalog validation, optimized-sprite
checks and the Vite build. Do not add a separate testing-only implementation
step. Step 0 requires documentation formatting and link review only.

Browser alignment, custom layer overlap, responsive layout, Reset, PNG export
and offline checks remain maintainer-owned. Record pending visual checks
honestly rather than claiming rendering correctness from automated checks.

Each implementation PR updates this plan's status table and evidence. An open
PR is not a merged step. Later sessions may record the preceding merged PR
before beginning their own step.

Suggested kickoff for each implementation session:

> Implement only Step N of `docs/starter-artwork-replacement-plan.md`. Start
> from the latest merged `main`, verify prerequisites and follow the agreed
> replacement contract. Keep Ranma and incremental imports working. Update the
> plan and related documentation, validate the change and open that step's PR
> against `main`.
