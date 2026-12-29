"""Update selected existing project artwork from project-root .tmp transactionally."""

import argparse
import copy
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from project_import_transaction import checked_path, digest, publish, snapshot, verify_snapshot
from sprite_optimize import _optimize_one, write_manifest
from thumbnail_utils import inspect_png_artwork, write_thumbnail

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("artwork_project_import", ROOT / "scripts" / "import-project.py")
project = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(project)
prepare = project._load_prepare_parser()


def check_recovery(root):
    """Block updates while either importer has unresolved recovery or staging."""
    project._check_pending_recovery(root)
    for path in root.glob(".prepare-sprites-*"):
        raise RuntimeError(f"Incremental import staging or recovery exists at {path}; inspect it before updating.")


def build_plan(root, outfit_id):
    """Preflight input, catalog, ownership and selections without modifying files."""
    root = Path(root)
    check_recovery(root)
    if not prepare.OUTFIT_ID_PATTERN.fullmatch(outfit_id):
        raise RuntimeError("--outfit must be a numeric existing outfit ID.")
    data_paths = project.DATA_PATHS + [project.STATE_PATH]
    original = snapshot(root, data_paths)
    config = prepare.read_project_config(root / "src/data/project-config.json")
    categories = [category["id"] for category in config["categories"]]
    layers = config.get("composition", {}).get("layers")
    expected_layers = [{"type": "base"}] + [
        {"type": "category", "category": category} for category in categories
    ]
    if not isinstance(layers, list) or sorted(map(lambda x: json.dumps(x, sort_keys=True), layers)) != sorted(
        map(lambda x: json.dumps(x, sort_keys=True), expected_layers)
    ):
        raise RuntimeError("Configure composition layers explicitly for every category exactly once.")
    catalog = prepare._read_catalog(root / "src/data/sprite-catalog.ts")
    catalog = prepare.migrate_legacy_hair_positions(catalog)
    items, outfits = prepare._catalog_arrays(catalog)
    outfit_ids = prepare._parse_existing_outfit_ids(catalog, outfits)
    matches = [value for value in outfit_ids if prepare._normalize_outfit_id(value) == prepare._normalize_outfit_id(outfit_id)]
    if not matches:
        raise RuntimeError(f'Outfit "{outfit_id}" does not exist.')
    selected_id = matches[0]
    record = next(record for record in outfits.records if prepare._record_string_field(catalog, record, "id") == selected_id)
    selections = prepare._read_outfit_items(catalog, record)
    outfit_selections = {
        prepare._record_string_field(catalog, item, "id"): prepare._read_outfit_items(catalog, item)
        for item in outfits.records
    }
    existing = {}
    scene = {}
    for item in items.records:
        item_id = prepare._record_string_field(catalog, item, "id")
        key = item_id.casefold()
        if key in existing:
            raise RuntimeError(f'Ambiguous existing item ID "{item_id}".')
        existing[key] = item
    for array in prepare._scene_arrays(catalog).values():
        for item in array.records:
            item_id = prepare._record_string_field(catalog, item, "id")
            key = item_id.casefold()
            if key in scene or key in existing:
                raise RuntimeError(f'Ambiguous existing scene ID "{item_id}".')
            scene[key] = item

    manifest = project._parse_manifest(root / "src/data/sprite-manifest.ts")
    document = manifest.get("document")
    if not isinstance(document, dict) or any(
        not isinstance(document.get(k), int) or isinstance(document.get(k), bool) or document[k] <= 0
        for k in ("width", "height")
    ):
        raise RuntimeError("Invalid manifest document dimensions.")
    state_path = root / project.STATE_PATH
    state = None
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as error:
            raise RuntimeError(f"Invalid ownership state: {error}") from error
        if (not isinstance(state, dict) or state.get("version") != 1
                or not isinstance(state.get("assets"), dict)
                or any(not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
                       for value in state["assets"].values())):
            raise RuntimeError("Invalid ownership state.")

    # Capture all active paths so an initially untracked project can subsequently
    # use full replacement without treating this update as external artwork.
    active = set()
    for source, entry in manifest["sprites"].items():
        active.add(project._safe_project_path(source, "assets/sprites"))
        active.add("public/" + project._safe_project_path(entry["file"], "images/optimized"))
    for item in items.records:
        item_id = prepare._record_string_field(catalog, item, "id")
        source = prepare._record_string_field(catalog, item, "source")
        if source not in manifest["sprites"]:
            raise RuntimeError(f'{item_id}: source missing from manifest.')
        thumbnail = project._read_optional_string_field(prepare, catalog, item, "thumbnailSource", f"images/thumbnails/{item_id}.png")
        active.add("public/" + project._safe_project_path(thumbnail, "images/thumbnails"))
    for array in prepare._scene_arrays(catalog).values():
        for item in array.records:
            source = prepare._record_string_field(catalog, item, "source")
            if source not in manifest["sprites"]:
                raise RuntimeError(f"{source}: scene source missing from manifest.")
    owned = set(state["assets"]) if state else set(active)
    if state and active - owned:
        raise RuntimeError("Active artwork is not recorded in ownership state; reconcile before updating.")
    for path in owned | active:
        project._check_asset_scope(path)
    old_assets = snapshot(root, owned | active)
    for path in active:
        if old_assets[path] is None:
            raise RuntimeError(f"{path}: active artwork is missing.")
    if state:
        for path, old_hash in state["assets"].items():
            if old_assets[path] != old_hash:
                raise RuntimeError(f"{path}: workflow-owned artwork changed externally.")

    input_dir = root / ".tmp"
    if input_dir.is_symlink() or not input_dir.is_dir():
        raise RuntimeError("Project-root .tmp must be an existing directory, not a link.")
    inputs = sorted((p for p in input_dir.iterdir() if p.suffix.casefold() == ".png"), key=lambda p: p.name)
    if not inputs:
        raise RuntimeError("No PNG files in project-root .tmp.")
    input_names = [p.name for p in inputs]
    if len({name.casefold() for name in input_names}) != len(input_names):
        raise RuntimeError("Case-insensitive input filename collision.")
    input_hashes = snapshot(root, [f".tmp/{name}" for name in input_names])
    planned, seen, additions, updates = [], set(), [], {}
    for path in inputs:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"{path.name}: input must be a regular PNG file.")
        is_scene = bool(prepare.SCENE_NAME_PATTERN.fullmatch(path.name))
        if is_scene:
            item_id = path.stem
            previous = scene.get(item_id.casefold())
            category = None
            if previous is None:
                raise RuntimeError(f"{path.name}: scene does not exist; add it explicitly first.")
        else:
            parsed = prepare._parse_import_name(path.name, config)
            if parsed is None:
                raise RuntimeError(f"{path.name}: unrecognized artwork filename.")
            category, item_id, number = parsed
            if category not in categories:
                raise RuntimeError(f'{path.name}: unknown category "{category}"; configure it and its layer first.')
            previous = existing.get(item_id.casefold())
            if item_id.casefold() in scene:
                raise RuntimeError(f'{path.name}: item ID conflicts with scene "{item_id}".')
            if previous:
                old_id = prepare._record_string_field(catalog, previous, "id")
                old_category = prepare._record_string_field(catalog, previous, "category")
                if old_id != item_id or old_category != category:
                    raise RuntimeError(f'{path.name}: ambiguous existing item match "{old_id}" in "{old_category}".')
            elif number is None:
                raise RuntimeError(f'{path.name}: selected new items must end in ASCII digits.')
            if category in updates:
                raise RuntimeError(f'{path.name}: multiple items select category "{category}".')
            if category in selections and selections[category] != item_id:
                raise RuntimeError(f'Outfit "{selected_id}" already selects "{selections[category]}" in "{category}".')
            if category not in selections:
                updates[category] = item_id
        if item_id.casefold() in seen:
            raise RuntimeError(f'{path.name}: multiple inputs match "{item_id}".')
        seen.add(item_id.casefold())
        dimensions, crop = inspect_png_artwork(path)
        if dimensions != (document["width"], document["height"]):
            raise RuntimeError(f"{path.name}: canvas dimensions {dimensions} differ from manifest.")
        if previous:
            old_id = prepare._record_string_field(catalog, previous, "id")
            if old_id != item_id:
                raise RuntimeError(f"{path.name}: case-ambiguous existing ID.")
            source = prepare._record_string_field(catalog, previous, "source")
            source = project._safe_project_path(source, "assets/sprites")
            if source not in manifest["sprites"]:
                raise RuntimeError(f"{source}: existing source is missing from manifest.")
            optimized = "public/" + manifest["sprites"][source]["file"]
            thumbnail = None if is_scene else "public/" + project._read_optional_string_field(
                prepare, catalog, previous, "thumbnailSource", f"images/thumbnails/{item_id}.png")
        else:
            source = f"assets/sprites/{item_id}.png"
            optimized = f"public/images/optimized/{item_id}.webp"
            thumbnail = f"public/images/thumbnails/{item_id}.png"
            additions.append(prepare.CatalogItemEntry(item_id, category, prepare._item_label(item_id),
                                                     source, thumbnail[len("public/"):], crop))
        for target in filter(None, (source, optimized, thumbnail)):
            project._check_asset_scope(target)
            if previous and target not in active:
                raise RuntimeError(f"{target}: existing asset is not active.")
            if not previous and checked_path(root, target).exists():
                raise RuntimeError(f"{target}: unowned destination collision.")
        planned.append({"input": f".tmp/{path.name}", "id": item_id, "category": category,
                        "kind": "replace" if previous else "add", "source": source,
                        "optimized": optimized, "thumbnail": thumbnail, "crop": list(crop),
                        "referencedByOutfits": [name for name, look in outfit_selections.items()
                                                if category and look.get(category) == item_id]})

    targets = [target for item in planned for target in (item["source"], item["optimized"], item["thumbnail"]) if target]
    if len({p.casefold() for p in targets}) != len(targets):
        raise RuntimeError("Multiple inputs have ambiguous output paths.")
    # A shared source, WebP or thumbnail would modify an unrelated item.
    for entry in planned:
        if entry["kind"] == "replace":
            source_users = sum(prepare._record_string_field(catalog, item, "source") == entry["source"]
                               for item in items.records)
            source_users += sum(prepare._record_string_field(catalog, item, "source") == entry["source"]
                                for array in prepare._scene_arrays(catalog).values() for item in array.records)
            webp_users = sum(value["file"] == entry["optimized"][len("public/"):] for value in manifest["sprites"].values())
            thumb_users = sum(("public/" + project._read_optional_string_field(
                prepare, catalog, item, "thumbnailSource",
                f"images/thumbnails/{prepare._record_string_field(catalog, item, 'id')}.png")) == entry["thumbnail"]
                for item in items.records) if entry["thumbnail"] else 1
            if source_users != 1 or webp_users != 1 or thumb_users != 1:
                raise RuntimeError(f'{entry["id"]}: artwork path is shared or ambiguous.')
    prepare._validate_outfit_rules(selected_id, {**selections, **updates}, config)

    # Modify only crop rectangles of existing items; preserve all other fields.
    changes = []
    for entry in planned:
        if entry["kind"] == "replace" and entry["category"] is not None:
            item = existing[entry["id"].casefold()]
            if "thumbnail" not in item[2]:
                raise RuntimeError(f'{entry["id"]}: missing thumbnail crop.')
            start, end, _ = item[2]["thumbnail"]
            x, y, width, height = entry["crop"]
            changes.append((start, end, f"{{ x: {x}, y: {y}, width: {width}, height: {height} }}"))
    for start, end, text in sorted(changes, reverse=True):
        catalog = catalog[:start] + text + catalog[end:]
    current_items, _ = prepare._catalog_arrays(catalog)
    catalog = prepare._insert_catalog_items(catalog, current_items, additions,
                                             {category: index for index, category in enumerate(categories)})
    catalog = prepare._insert_outfit_selections(catalog, {selected_id: updates})
    baseline = snapshot(root, set(data_paths) | owned | active | set(targets) | set(input_hashes))
    if any(baseline[path] != value for path, value in (original | old_assets | input_hashes).items()):
        raise RuntimeError("Project changed while planning; re-plan.")
    return {"outfit": selected_id, "inputs": input_names, "items": planned,
            "selectionsAdded": updates, "catalog": catalog, "manifest": manifest,
            "adoptedAssets": sorted(active) if state is None else [],
            "owned": sorted(owned | set(targets)), "active": sorted(active), "baseline": baseline}


def apply_plan(plan, root):
    """Stage outputs and publish with the full importer's recoverable transaction."""
    root = Path(root)
    lock = checked_path(root, ".import-project.lock")
    try:
        handle = lock.open("xb")
    except FileExistsError as error:
        raise RuntimeError(f"{lock} exists; inspect any pending import.") from error
    directory = None
    try:
        with handle:
            check_recovery(root)
            verify_snapshot(root, plan["baseline"])
            project._verify_input_set(root, {"inputFiles": plan["inputs"]})
            directory = Path(tempfile.mkdtemp(prefix=".import-project-", dir=root))
            staged = directory / "project"
            changed_assets = {entry[key] for entry in plan["items"]
                              for key in ("source", "optimized", "thumbnail") if entry[key]}
            # Stage unchanged active files for the existing complete-project validator.
            for relative in plan["active"]:
                if relative in changed_assets:
                    continue
                dest = staged / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                source = checked_path(root, relative)
                try:
                    os.link(source, dest)
                except OSError:
                    shutil.copy2(source, dest)
                if digest(dest) != plan["baseline"][relative]:
                    raise RuntimeError(f"{relative} changed during staging.")
            manifest = copy.deepcopy(plan["manifest"])
            settings = manifest["settings"]
            for entry in plan["items"]:
                source = staged / entry["source"]
                source.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(checked_path(root, entry["input"]), source)
                if digest(source) != plan["baseline"][entry["input"]]:
                    raise RuntimeError(f'{entry["input"]} changed during staging.')
                optimized = staged / entry["optimized"]
                key, generated, message = _optimize_one((
                    str(source), settings["scale"], settings["quality"], settings["lossless"],
                    str(optimized.parent), str(staged), str(staged / "public"),
                    entry["source"], optimized.stem, entry["optimized"][len("public/"):],
                ))
                if generated is None:
                    raise RuntimeError(message)
                manifest["sprites"][key] = generated
                if entry["thumbnail"]:
                    target = staged / entry["thumbnail"]
                    temporary = write_thumbnail(source, entry["id"], tuple(entry["crop"]), directory / "thumbnails")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    temporary.replace(target)
            data = staged / "src/data"
            data.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / "src/data/project-config.json", data / "project-config.json")
            (data / "sprite-catalog.ts").write_text(plan["catalog"], encoding="utf-8")
            manifest["sprites"] = dict(sorted(manifest["sprites"].items()))
            write_manifest(manifest, data / "sprite-manifest.ts", staged / "public/images/optimized")
            state = {"version": 1, "assets": {
                path: digest(staged / path) if path in changed_assets else plan["baseline"][path]
                for path in plan["owned"]
            }}
            (staged / project.STATE_PATH).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            project._validate_staged(staged)
            for relative in set(plan["active"]) - changed_assets:
                (staged / relative).unlink()
            project._verify_input_set(root, {"inputFiles": plan["inputs"]})
            changes = sorted({entry[key] for entry in plan["items"] for key in ("source", "optimized", "thumbnail") if entry[key]}
                             | {"src/data/sprite-catalog.ts", "src/data/sprite-manifest.ts", project.STATE_PATH})
            changes.extend(f".tmp/{name}" for name in plan["inputs"])
            publish(root, staged, changes, plan["baseline"], directory)
    finally:
        lock.unlink()
        if directory is not None and not (directory / "journal.json").exists():
            shutil.rmtree(directory)
    return directory


def main():
    """Run one read-only preflight, then optionally apply the resulting plan."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outfit", required=True, help="existing numeric outfit ID")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        plan = build_plan(ROOT, args.outfit)
        if args.dry_run:
            print(json.dumps({key: plan[key] for key in ("outfit", "inputs", "items", "selectionsAdded", "adoptedAssets")}, indent=2))
            print("No artwork or selections will be deleted; replacement affects every listed reference.")
        else:
            backup = apply_plan(plan, ROOT)
            print(f"Artwork updated. Recoverable backup: {backup}")
    except (OSError, RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
