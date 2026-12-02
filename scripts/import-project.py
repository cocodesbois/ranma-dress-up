"""Plan or transactionally apply a complete project artwork replacement.

Usage: python scripts/import-project.py --dry-run

The project-root .tmp directory must contain body.png, background.png, and
zero or more wearable PNGs named <prefix>_<category><number>.png. Both modes
use the same preflight. Successful apply retains a recoverable file backup.
"""

import argparse
import copy
import hashlib
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from thumbnail_utils import inspect_png_artwork, write_thumbnail
from sprite_optimize import _optimize_one, write_manifest
from project_import_transaction import checked_path, digest, snapshot, verify_snapshot, publish

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
CATEGORY_PATTERN = re.compile(r"^[a-z](?:[a-z-]*[a-z])?$")
PREFIX_PATTERN = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
ITEM_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*[0-9]+$")
MANIFEST_VERSION = 1
STATE_PATH = "src/data/project-import-state.json"
DATA_PATHS = ["src/data/project-config.json", "src/data/sprite-catalog.ts",
              "src/data/sprite-manifest.ts"]

_PREPARE_MODULE = None


def _normalize_number(number):
    """Normalize an ASCII preset number to at least three digits."""
    normalized = number.lstrip("0") or "0"
    return normalized.rjust(3, "0")


def _number_sort_key(number):
    """Sort normalized, arbitrarily long ASCII numbers without integer conversion."""
    return len(number), number


def _label_from_identifier(identifier):
    """Create a stable readable label from a generated category or item ID."""
    readable = re.sub(r"(?<=[a-z])(?=[0-9])", " ", identifier)
    return readable.replace("-", " ").replace("_", " ").title()


def _load_prepare_parser():
    """Load the incremental importer's fail-closed TypeScript catalog parser."""
    global _PREPARE_MODULE
    if _PREPARE_MODULE is not None:
        return _PREPARE_MODULE

    script_path = SCRIPTS_DIR / "prepare-sprites.py"
    scripts_path = str(SCRIPTS_DIR)
    added_path = scripts_path not in sys.path
    if added_path:
        sys.path.insert(0, scripts_path)
    try:
        spec = importlib.util.spec_from_file_location("_project_import_catalog_parser", script_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load catalog parser from {script_path}.")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _PREPARE_MODULE = module
        return module
    finally:
        if added_path:
            sys.path.remove(scripts_path)


def _read_optional_string_field(parser, source, record, field, default=None):
    """Read an optional string field from a parsed catalog object."""
    if field not in record[2]:
        return default
    return parser._record_string_field(source, record, field)


def _read_shared_placement(catalog_text):
    """Read the project's shared transform so the plan preserves user-owned geometry."""
    match = re.search(
        r"\bconst\s+sharedSpritePlacement\s*=\s*\{(?P<fields>[^}]*)\}",
        catalog_text,
        re.DOTALL,
    )
    if match is None:
        raise RuntimeError(
            "Could not safely read sharedSpritePlacement from sprite-catalog.ts."
        )
    fields = re.findall(
        r"\b(x|y|scale|regX|regY)\s*:\s*(-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)",
        match.group("fields"),
    )
    placement = {name: float(value) for name, value in fields}
    expected = {"x", "y", "scale", "regX", "regY"}
    if (
        set(placement) != expected
        or not all(math.isfinite(value) for value in placement.values())
        or placement["scale"] <= 0
    ):
        raise RuntimeError(
            "Could not safely read all finite, positive sharedSpritePlacement fields "
            "from sprite-catalog.ts."
        )
    return placement


def _parse_manifest(path):
    """Read and validate the generated manifest without comparing old dimensions."""
    try:
        text = path.read_text(encoding="utf-8")
        start = text.index("{")
        end = text.rindex("}") + 1
        manifest = json.loads(text[start:end])
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{path}: could not read the generated sprite manifest: {error}") from error

    if not isinstance(manifest, dict) or not isinstance(manifest.get("sprites"), dict):
        raise RuntimeError(f"{path}: generated sprite manifest must contain a sprites object.")
    settings = manifest.get("settings")
    if not isinstance(settings, dict):
        raise RuntimeError(f"{path}: sprite optimization settings must be an object.")
    scale = settings.get("scale")
    quality = settings.get("quality")
    lossless = settings.get("lossless")
    if (
        not isinstance(scale, (int, float))
        or isinstance(scale, bool)
        or not math.isfinite(scale)
        or scale <= 0
        or not isinstance(quality, int)
        or isinstance(quality, bool)
        or not 0 <= quality <= 100
        or not isinstance(lossless, bool)
    ):
        raise RuntimeError(f"{path}: sprite optimization settings are invalid.")

    for source, entry in manifest["sprites"].items():
        if not isinstance(source, str) or not isinstance(entry, dict):
            raise RuntimeError(f"{path}: sprite manifest entries must be objects keyed by source paths.")
        if not isinstance(entry.get("file"), str):
            raise RuntimeError(f'{path}: manifest entry "{source}" has no optimized file path.')
        _safe_project_path(entry["file"], "images/optimized")
    return manifest


def _safe_project_path(value, required_prefix=None):
    """Reject absolute, traversal, backslash, and unexpected asset paths."""
    if not isinstance(value, str) or "\\" in value or ":" in value:
        raise RuntimeError(f'Unsafe project path "{value}".')
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise RuntimeError(f'Unsafe project path "{value}".')
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise RuntimeError(f'Unsafe project path "{value}".')
    expected_prefix = PurePosixPath(required_prefix).parts if required_prefix else ()
    if expected_prefix and path.parts[:len(expected_prefix)] != expected_prefix:
        raise RuntimeError(f'Unexpected project path "{value}"; expected it under "{required_prefix}/".')
    return value


def _read_previous_state(project_root):
    """Read current project data needed to describe replacements and removals."""
    config_path = project_root / "src" / "data" / "project-config.json"
    catalog_path = project_root / "src" / "data" / "sprite-catalog.ts"
    manifest_path = project_root / "src" / "data" / "sprite-manifest.ts"
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        catalog_text = catalog_path.read_text(encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read current project data: {error}") from error
    if not isinstance(config, dict):
        raise RuntimeError(f"{config_path}: project configuration must be an object.")
    if not isinstance(config.get("categories"), list):
        raise RuntimeError(f"{config_path}: categories must be an array.")

    parser = _load_prepare_parser()
    catalog_declaration = re.search(r"\bconst\s+catalog\s*:\s*Catalog\s*=", catalog_text)
    if catalog_declaration is None:
        raise RuntimeError("Could not find the catalog object in sprite-catalog.ts.")
    catalog_opening = parser._skip_catalog_trivia(catalog_text, catalog_declaration.end())
    catalog_fields, _ = parser._parse_catalog_object(catalog_text, catalog_opening)
    item_array, outfit_array = parser._catalog_arrays(catalog_text)
    placement = _read_shared_placement(catalog_text)
    old_scene_sources = set()
    for field in ("base", "background"):
        value = catalog_fields.get(field)
        if value is None:
            continue
        value_start, value_end, _ = value
        if catalog_text[value_start] != "{":
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: "{field}" must be an object.'
            )
        nested_fields, nested_end = parser._parse_catalog_object(catalog_text, value_start)
        if catalog_text[nested_end:value_end].strip():
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: "{field}" must be an object.'
            )
        record = (value_start, nested_end, nested_fields)
        source = parser._record_string_field(catalog_text, record, "source")
        old_scene_sources.add(_safe_project_path(source, "assets"))

    old_items = []
    for record in item_array.records:
        item_id = parser._record_string_field(catalog_text, record, "id")
        category = parser._record_string_field(catalog_text, record, "category")
        source = parser._record_string_field(catalog_text, record, "source")
        thumbnail_source = _read_optional_string_field(
            parser,
            catalog_text,
            record,
            "thumbnailSource",
            f"images/thumbnails/{item_id}.png",
        )
        old_items.append(
            {
                "id": item_id,
                "category": category,
                "source": _safe_project_path(source, "assets"),
                "thumbnail": _safe_project_path(thumbnail_source, "images"),
            }
        )

    old_outfits = [
        parser._record_string_field(catalog_text, record, "id")
        for record in outfit_array.records
    ]
    manifest = _parse_manifest(manifest_path)
    old_sources = {
        _safe_project_path(source, "assets")
        for source in manifest["sprites"]
    }
    old_sources.update(old_scene_sources)
    old_sources.update(item["source"] for item in old_items)
    old_optimized = {
        f"public/{_safe_project_path(entry['file'], 'images')}"
        for entry in manifest["sprites"].values()
    }
    old_thumbnails = {f"public/{item['thumbnail']}" for item in old_items}
    old_assets = old_sources | old_optimized | old_thumbnails

    for category in config["categories"]:
        if not isinstance(category, dict) or not isinstance(category.get("id"), str):
            raise RuntimeError(f"{config_path}: each category must have a string ID.")

    return config, old_items, old_outfits, manifest, sorted(old_assets), placement


def _parse_wearable_name(filename):
    """Parse a wearable filename using its final underscore-delimited category token."""
    if not filename.endswith(".png"):
        raise ValueError(f"{filename}: use the lowercase .png extension.")
    stem = filename[:-4]
    prefix, separator, category_number = stem.rpartition("_")
    match = re.fullmatch(r"([a-z][a-z-]*[a-z]|[a-z])([0-9]+)", category_number)
    if not separator or not PREFIX_PATTERN.fullmatch(prefix) or match is None:
        raise ValueError(
            f"{filename}: expected <prefix>_<category><number>.png; use a lowercase "
            "category ID, a lowercase alphanumeric prefix with optional internal "
            "hyphens or underscores, and trailing ASCII digits."
        )

    category, number = match.groups()
    if not CATEGORY_PATTERN.fullmatch(category):
        raise ValueError(
            f'{filename}: invalid category ID "{category}"; use lowercase letters and '
            "hyphens beginning with a letter."
        )
    normalized_number = _normalize_number(number)
    item_prefix = prefix.replace("_", "-")
    if item_prefix[0].isdigit():
        item_prefix = f"item-{item_prefix}"
    item_id = f"{item_prefix}-{category}{normalized_number}"
    if not ITEM_ID_PATTERN.fullmatch(item_id):
        raise ValueError(
            f'{filename}: generated item ID "{item_id}" is not a safe project identifier.'
        )
    return category, item_id, normalized_number


def build_plan(project_root=ROOT):
    """Validate .tmp artwork and return the complete replacement plan without writing."""
    project_root = Path(project_root)
    _check_pending_recovery(project_root)
    for relative in DATA_PATHS + [STATE_PATH]:
        checked_path(project_root, relative)
    original_data = snapshot(project_root, DATA_PATHS + [STATE_PATH])
    state_path = project_root / STATE_PATH
    state = None
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as error:
            raise RuntimeError(f"{STATE_PATH}: invalid import ownership state: {error}") from error
        if (
            not isinstance(state, dict) or state.get("version") != 1
            or not isinstance(state.get("assets"), dict)
            or any(not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
                   for value in state["assets"].values())
        ):
            raise RuntimeError(f"{STATE_PATH}: invalid import ownership state; restore its backup.")
    input_dir = project_root / ".tmp"
    if input_dir.is_symlink():
        raise RuntimeError(f"{input_dir}: input directory must not be a symbolic link.")
    if not input_dir.is_dir():
        raise RuntimeError(f"Input directory does not exist: {input_dir}")

    try:
        input_entries = sorted(
            (path for path in input_dir.iterdir() if path.suffix.casefold() == ".png"),
            key=lambda path: (path.name.casefold(), path.name),
        )
    except OSError as error:
        raise RuntimeError(f"Could not read input directory {input_dir}: {error}") from error
    original_inputs = snapshot(project_root, [f".tmp/{path.name}" for path in input_entries])

    errors = []
    names_by_casefold = {}
    for path in input_entries:
        previous = names_by_casefold.get(path.name.casefold())
        if previous is not None:
            errors.append(
                f'{path.name}: case-insensitive filename collision with "{previous}"; '
                "keep one PNG with a unique filename."
            )
        else:
            names_by_casefold[path.name.casefold()] = path.name
        if path.is_symlink():
            errors.append(f"{path.name}: symbolic links are not allowed in .tmp.")
        elif not path.is_file():
            errors.append(f"{path.name}: expected a regular PNG file directly inside .tmp.")

    by_name = {}
    for path in input_entries:
        if path.is_file() and not path.is_symlink():
            by_name.setdefault(path.name.casefold(), path)
    for required_name in ("body.png", "background.png"):
        matched = by_name.get(required_name)
        if matched is None:
            errors.append(
                f".tmp is missing required {required_name}; add exactly one file with that name."
            )
        elif matched.name != required_name:
            errors.append(
                f'{matched.name}: rename it to exactly "{required_name}" (lowercase).'
            )

    (
        config,
        old_items,
        old_outfits,
        manifest,
        old_asset_files,
        placement,
    ) = _read_previous_state(project_root)
    for relative in old_asset_files:
        _check_asset_scope(relative)
    original_assets = snapshot(project_root, old_asset_files)
    incoming = {}
    dimensions = set()
    for path in input_entries:
        if path.is_symlink() or not path.is_file():
            continue
        if path.name.casefold() in ("body.png", "background.png"):
            continue
        try:
            category, item_id, number = _parse_wearable_name(path.name)
            size, crop = inspect_png_artwork(path)
            dimensions.add(size)
        except (ValueError, OSError) as error:
            errors.append(str(error))
            continue
        incoming[path.name] = {
            "path": path,
            "category": category,
            "id": item_id,
            "number": number,
            "dimensions": size,
            "crop": crop,
        }

    for required_name in ("body.png", "background.png"):
        path = by_name.get(required_name)
        if path is None or path.is_symlink() or not path.is_file():
            continue
        if path.name != required_name:
            continue
        try:
            size, crop = inspect_png_artwork(path)
            dimensions.add(size)
            incoming[required_name] = {
                "path": path,
                "dimensions": size,
                "crop": crop,
            }
        except (ValueError, OSError) as error:
            errors.append(str(error))

    if len(dimensions) > 1:
        errors.append(
            f"Incoming PNGs have inconsistent canvas dimensions: "
            f"{sorted(dimensions)}; export every layer on the same document canvas."
        )
    wearable_entries = [
        (filename, entry) for filename, entry in incoming.items()
        if filename not in ("body.png", "background.png")
    ]
    item_ids = {}
    group_categories = {}
    presets_by_number = {}
    for filename, entry in sorted(incoming.items()):
        if filename in ("body.png", "background.png"):
            continue
        category = entry["category"]
        item_id = entry["id"]
        item_key = item_id.casefold()
        previous_item = item_ids.get(item_key)
        if previous_item is not None:
            errors.append(
                f'{filename}: generated item ID "{item_id}" collides with {previous_item}; '
                "change the prefix or category so item IDs are globally unique."
            )
        else:
            item_ids[item_key] = filename
        group_key = entry["number"]
        selected = group_categories.setdefault(group_key, {})
        if category in selected:
            errors.append(
                f'{filename}: preset {group_key} already contains category "{category}" '
                f'from {selected[category]}; keep one item per category in a normalized '
                "preset or change one numeric suffix."
            )
        else:
            selected[category] = filename
        presets_by_number.setdefault(group_key, {})[category] = item_id

    if errors:
        raise RuntimeError("Project import planning failed:\n- " + "\n- ".join(errors))

    width, height = next(iter(dimensions))
    categories = [
        {"id": category_id, "label": _label_from_identifier(category_id)}
        for category_id in sorted({entry["category"] for _, entry in wearable_entries})
    ]
    category_ids = [category["id"] for category in categories]
    presets = []
    for number in sorted(presets_by_number, key=_number_sort_key):
        selected_items = {
            category: item_id
            for category, item_id in sorted(presets_by_number[number].items())
        }
        presets.append(
            {"id": number, "label": f"Outfit {number}", "items": selected_items}
        )

    planned_items = []
    for filename, entry in sorted(
        wearable_entries,
        key=lambda pair: (
            pair[1]["category"],
            _number_sort_key(pair[1]["number"]),
            pair[1]["id"],
            pair[0],
        ),
    ):
        item_id = entry["id"]
        planned_items.append(
            {
                "id": item_id,
                "category": entry["category"],
                "label": _label_from_identifier(item_id),
                "source": f"assets/sprites/{item_id}.png",
                "thumbnailSource": f"images/thumbnails/{item_id}.png",
                "thumbnail": {
                    "x": entry["crop"][0],
                    "y": entry["crop"][1],
                    "width": entry["crop"][2],
                    "height": entry["crop"][3],
                },
                "input": f".tmp/{filename}",
                "placement": copy.deepcopy(placement),
            }
        )

    source_inputs = [
        ("body.png", "assets/sprites/body.png", "base"),
        ("background.png", "assets/sprites/background.png", "background"),
    ]
    source_inputs.extend(
        (filename, f"assets/sprites/{entry['id']}.png", "wearable")
        for filename, entry in sorted(wearable_entries)
    )
    output_files = []
    sprites = {}
    for filename, destination, kind in source_inputs:
        entry = incoming[filename]
        source_key = destination
        optimized_id = "body" if kind == "base" else (
            "background" if kind == "background" else Path(destination).stem
        )
        if optimized_id.startswith("background"):
            crop = (0, 0, width, height)
        else:
            crop = entry["crop"]
        output_files.append(
            {
                "kind": "source-png",
                "from": f".tmp/{filename}",
                "to": destination,
            }
        )
        output_files.append(
            {
                "kind": "optimized-webp",
                "from": destination,
                "to": f"public/images/optimized/{optimized_id}.webp",
            }
        )
        if kind == "wearable":
            item_id = Path(destination).stem
            output_files.append(
                {
                    "kind": "thumbnail-png",
                    "from": destination,
                    "to": f"public/images/thumbnails/{item_id}.png",
                }
            )
        sprites[source_key] = {
            "file": f"images/optimized/{optimized_id}.webp",
            "x": crop[0],
            "y": crop[1],
            "width": crop[2],
            "height": crop[3],
            "sourceHash": hashlib.sha1(entry["path"].read_bytes()).hexdigest(),
        }

    project_config = copy.deepcopy(config)
    project_config["defaults"] = {
        "preferredPresetId": presets[0]["id"] if presets else None,
        "initialCategory": category_ids[0] if category_ids else None,
    }
    project_config["composition"] = {
        "layers": [{"type": "base"}]
        + [{"type": "category", "category": category_id} for category_id in category_ids]
    }
    if state is not None:
        old_layers = config.get("composition", {}).get("layers")
        previous_ids = {category["id"] for category in config["categories"]}
        expected_layers = [{"type": "base"}] + [
            {"type": "category", "category": category} for category in sorted(previous_ids)
        ]
        if (
            not isinstance(old_layers, list)
            or sorted(json.dumps(layer, sort_keys=True) for layer in old_layers)
            != sorted(json.dumps(layer, sort_keys=True) for layer in expected_layers)
        ):
            raise RuntimeError("Current composition must contain the body and every category exactly once.")
        kept_layers = [copy.deepcopy(layer) for layer in old_layers
                       if layer["type"] == "base" or layer["category"] in category_ids]
        kept_layers.extend({"type": "category", "category": category}
                           for category in category_ids if category not in previous_ids)
        project_config["composition"]["layers"] = kept_layers
    project_config["categories"] = categories
    project_config["requiredCategories"] = []
    project_config["requiredCategoryGroups"] = []
    project_config["incompatibleCategories"] = []
    project_config["numberedImport"] = {
        "filenameAliases": [],
        "triggerCategories": [],
        "defaults": {},
    }

    generated_manifest = {
        "version": MANIFEST_VERSION,
        "document": {"width": width, "height": height},
        "settings": {
            "scale": manifest["settings"]["scale"],
            "quality": manifest["settings"]["quality"],
            "lossless": manifest["settings"]["lossless"],
        },
        "sprites": dict(sorted(sprites.items())),
    }
    catalog = {
        "background": {"source": "assets/sprites/background.png"},
        "base": {
            "id": "body",
            "label": "Body",
            "source": "assets/sprites/body.png",
            "placement": copy.deepcopy(placement),
        },
        "categories": categories,
        "requiredCategories": [],
        "requiredCategoryGroups": [],
        "incompatibleCategories": [],
        "items": planned_items,
        "outfits": presets,
    }

    planned_asset_files = {
        entry["to"] for entry in output_files
    } | {"src/data/sprite-manifest.ts"}
    removed_asset_files = sorted(set(old_asset_files) - planned_asset_files)
    replaced_asset_files = sorted(set(old_asset_files).intersection(planned_asset_files))
    output_files.extend(
        [
            {"kind": "project-config", "to": "src/data/project-config.json"},
            {"kind": "sprite-catalog", "to": "src/data/sprite-catalog.ts"},
            {"kind": "sprite-manifest", "to": "src/data/sprite-manifest.ts"},
        ]
    )
    asset_paths = {entry["to"] for entry in output_files
                   if entry["kind"] in ("source-png", "optimized-webp", "thumbnail-png")}
    owned = set(old_asset_files)
    if state is not None:
        owned = set(state["assets"])
        if set(old_asset_files) != owned:
            raise RuntimeError(
                "Active assets differ from recorded workflow ownership. Reconcile incremental "
                "or manual asset changes with project-import-state.json before replacing; "
                "ownership is ambiguous."
            )
    for relative in owned | asset_paths:
        _check_asset_scope(relative)
        target = checked_path(project_root, relative)
        if state is not None and relative in owned and digest(target) != state["assets"][relative]:
            raise RuntimeError(f"{relative}: workflow-owned artwork changed externally; restore or reconcile before import.")
        if relative in asset_paths and target.exists() and relative not in owned:
            raise RuntimeError(f"{relative}: destination is not workflow-owned; move it before importing.")
    if state is not None:
        removed_asset_files = sorted(owned - asset_paths)
    paths = owned | asset_paths | set(DATA_PATHS) | {STATE_PATH}
    paths.update(f".tmp/{filename}" for filename in incoming)
    baseline = snapshot(project_root, paths)
    verify_snapshot(project_root, original_data | original_inputs | original_assets)
    if any(baseline[path] != value for path, value in
           (original_data | original_inputs | original_assets).items()):
        raise RuntimeError("Project changed while planning; re-plan before importing.")

    composition = config.get("composition", {})
    old_layers = composition.get("layers", []) if isinstance(composition, dict) else []
    return {
        "mode": "read-only dry run",
        "projectRoot": ".",
        "inputDirectory": ".tmp",
        "inputFiles": sorted(path.name for path in input_entries),
        "document": {"width": width, "height": height},
        "placement": copy.deepcopy(placement),
        "identity": {
            "status": "preserved unchanged",
            "settings": copy.deepcopy(config.get("identity", {})),
        },
        "categories": categories,
        "items": planned_items,
        "presets": presets,
        "defaults": project_config["defaults"],
        "composition": {
            "previousLayers": copy.deepcopy(old_layers),
            "plannedLayers": project_config["composition"]["layers"],
            "userReviewRequired": state is None,
            "notice": (
                "The initial order is deterministic (body, then categories by ID) and "
                "does not infer garment overlap. Review it in project-config.json."
            ) if state is None else (
                "Preserved user-owned relative layer order; removed obsolete categories "
                "and appended new categories by ID. Review new layers for garment overlap."
            ),
        },
        "projectConfig": project_config,
        "catalog": catalog,
        "manifest": generated_manifest,
        "generatedFiles": output_files,
        "ownershipStateFile": STATE_PATH,
        "baseline": baseline,
        "replacedAssetFiles": replaced_asset_files,
        "removed": {
            "categories": [category["id"] for category in config["categories"]],
            "items": [item["id"] for item in old_items],
            "presets": old_outfits,
            "assetFiles": removed_asset_files,
        },
        "note": "Planning only: no files or .tmp inputs were changed.",
    }


def _check_asset_scope(relative):
    """Only flat, conventional sprite outputs can be adopted or removed."""
    allowed = (("assets/sprites/", ".png"), ("public/images/optimized/", ".webp"),
               ("public/images/thumbnails/", ".png"))
    for prefix, extension in allowed:
        if relative.startswith(prefix):
            name = relative[len(prefix):]
            if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*" + re.escape(extension), name):
                return
    raise RuntimeError(f"{relative}: ambiguous workflow ownership; only flat sprite output paths are supported.")


def _check_pending_recovery(root):
    """Do not compound an interrupted or incomplete earlier publication."""
    for directory in root.glob(".import-project-*"):
        if not directory.is_dir() or directory.is_symlink():
            raise RuntimeError(f"Unexpected recovery path: {directory}; inspect it before importing.")
        journal_path = checked_path(root, f"{directory.name}/journal.json")
        if not journal_path.exists():
            raise RuntimeError(f"Incomplete import staging at {directory}; inspect and move it outside the project before retrying.")
        try:
            status = json.loads(journal_path.read_text(encoding="utf-8"))["status"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RuntimeError(f"Unreadable recovery journal {journal_path}; inspect before retrying.") from error
        if status not in ("committed", "rolled-back"):
            raise RuntimeError(f"Pending recovery at {directory}; follow {directory / 'RECOVERY.txt'} before retrying.")


def _catalog_text(plan):
    """Generate the complete typed catalog while keeping shared project rules in JSON."""
    catalog = copy.deepcopy(plan["catalog"])
    for item in catalog["items"]:
        item.pop("input")
    text = json.dumps(catalog, indent=2)
    placement = ", ".join(f"{key}: {value}" for key, value in plan["placement"].items())
    # Keep the incremental importer's established shared transform boundary.
    return (
        "/**\n * Project artwork catalog generated by scripts/import-project.py.\n"
        " * Depends on project configuration and shared types; exports catalog.\n"
        " * @module data/sprite-catalog\n */\n"
        'import type { Catalog } from "../types";\n'
        'import projectConfig from "./project-config.json";\n'
        f"const sharedSpritePlacement = {{ {placement} }};\n"
        f"const catalog: Catalog = {text};\n"
        "catalog.base.placement = sharedSpritePlacement;\n"
        "catalog.categories = projectConfig.categories;\n"
        "catalog.requiredCategories = projectConfig.requiredCategories;\n"
        "catalog.requiredCategoryGroups = projectConfig.requiredCategoryGroups;\n"
        "function copyIncompatiblePair(pair: readonly string[]): [string, string] {\n"
        "  return [pair[0], pair[1]];\n"
        "}\n"
        "catalog.incompatibleCategories = "
        "projectConfig.incompatibleCategories.map(copyIncompatiblePair);\n"
        "export default catalog;\n"
    )


def _validate_staged(staged):
    """Format generated data and run the existing validator against the staged project."""
    formatting = subprocess.run(
        ["node", str(SCRIPTS_DIR.parent / "node_modules" / "prettier" / "bin" / "prettier.cjs"),
         "--write", "--config", str(SCRIPTS_DIR.parent / ".prettierrc.json"),
         *(str(staged / relative) for relative in DATA_PATHS + [STATE_PATH])],
        capture_output=True, text=True, encoding="utf-8",
    )
    if formatting.returncode:
        raise RuntimeError(f"Staged data formatting failed:\n{formatting.stdout}{formatting.stderr}")
    for relative in ("scripts/validate-catalog.ts", "scripts/catalog-validation.ts",
                     "src/data/project.ts", "src/core/catalog-model.ts", "src/types.ts"):
        destination = staged / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SCRIPTS_DIR.parent / relative, destination)
    (staged / "package.json").write_text('{"type":"module"}\n', encoding="utf-8")
    loader = SCRIPTS_DIR.parent / "node_modules" / "tsx" / "dist" / "cli.mjs"
    result = subprocess.run(
        ["node", str(loader), str(staged / "scripts" / "validate-catalog.ts")],
        capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode:
        raise RuntimeError(f"Staged project validation failed:\n{result.stdout}{result.stderr}")


def apply_plan(plan, project_root=ROOT):
    """Stage, validate and publish the plan, retaining recoverable backups."""
    root = Path(project_root)
    # An exclusive lock serializes cooperating importers without touching user files.
    lock = checked_path(root, ".import-project.lock")
    try:
        handle = lock.open("xb")
    except FileExistsError as error:
        raise RuntimeError(f"{lock} exists. Stop other imports; inspect pending recovery before removing this lock.") from error
    directory = None
    try:
        with handle:
            verify_snapshot(root, plan["baseline"])
            _verify_input_set(root, plan)
            directory = Path(tempfile.mkdtemp(prefix=".import-project-", dir=root))
            staged = directory / "project"
            items = {item["source"]: item for item in plan["items"]}
            manifest = copy.deepcopy(plan["manifest"])
            settings = manifest["settings"]
            for entry in plan["generatedFiles"]:
                if entry["kind"] != "source-png":
                    continue
                relative = entry["to"]
                destination = staged / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(checked_path(root, entry["from"]), destination)
                if digest(destination) != plan["baseline"][entry["from"]]:
                    raise RuntimeError(f"{entry['from']} changed during staging; re-plan.")
                key, generated, _ = _optimize_one((
                    str(destination), settings["scale"], settings["quality"], settings["lossless"],
                    str(staged / "public" / "images" / "optimized"), str(staged),
                    str(staged / "public"), relative, destination.stem,
                    manifest["sprites"][relative]["file"],
                ))
                if generated != manifest["sprites"][key]:
                    raise RuntimeError(f"{relative}: generated geometry or hash differs from preflight.")
                if relative in items:
                    item = items[relative]
                    write_thumbnail(destination, item["id"],
                                    tuple(item["thumbnail"][key] for key in ("x", "y", "width", "height")),
                                    staged / "public" / "images" / "thumbnails")
            data = staged / "src" / "data"
            data.mkdir(parents=True, exist_ok=True)
            (data / "project-config.json").write_text(
                json.dumps(plan["projectConfig"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            (data / "sprite-catalog.ts").write_text(_catalog_text(plan), encoding="utf-8")
            write_manifest(manifest, data / "sprite-manifest.ts",
                           staged / "public" / "images" / "optimized")
            asset_paths = [entry["to"] for entry in plan["generatedFiles"]
                           if entry["kind"] in ("source-png", "optimized-webp", "thumbnail-png")]
            state = {"version": 1, "assets": snapshot(staged, asset_paths)}
            (staged / STATE_PATH).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            _validate_staged(staged)
            _verify_input_set(root, plan)
            changes = sorted(set(asset_paths) | set(plan["removed"]["assetFiles"])
                             | set(DATA_PATHS) | {STATE_PATH})
            changes.extend(f".tmp/{filename}" for filename in plan["inputFiles"])
            publish(root, staged, changes, plan["baseline"], directory)
    except BaseException as error:
        if (
            directory is not None and (directory / "journal.json").exists()
            and str(directory) not in str(error)
        ):
            raise RuntimeError(
                f"Import stopped: {error}. Retain {directory}; follow "
                f"{directory / 'RECOVERY.txt'} using {directory / 'journal.json'}."
            ) from error
        raise
    finally:
        lock.unlink()
        # Never discard evidence once the write-ahead publication journal exists.
        if directory is not None and not (directory / "journal.json").exists():
            shutil.rmtree(directory)
    return directory


def _verify_input_set(root, plan):
    """Detect additions/removals as well as byte edits to planned PNG inputs."""
    names = sorted(path.name for path in (root / ".tmp").iterdir()
                   if path.suffix.casefold() == ".png")
    if names != plan["inputFiles"]:
        raise RuntimeError(".tmp PNG set changed since planning; re-plan before importing.")


def main():
    """Use one preflight for read-only planning and transactional full replacement."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate .tmp and print the complete replacement plan without writing files",
    )
    args = parser.parse_args()
    try:
        plan = build_plan(ROOT)
        if not args.dry_run:
            backup = apply_plan(plan, ROOT)
            print(f"Project artwork replaced. Recoverable backup: {backup}")
            print(plan["composition"]["notice"])
            return 0
    except (OSError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Read-only project replacement plan:")
    print(json.dumps(plan, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
