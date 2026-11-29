"""Import project-defined sprite exports, prepare runtime assets, and print catalog snippets.

Usage: python scripts/prepare-sprites.py <source-folder> [--dry-run] [--update-catalog]
       [--outfit ID:CATEGORY=ITEM,...]

Source files use the exact form "<category-id>__<item-id>.png" and are moved to
assets/sprites/<item-id>.png. Project categories and wardrobe rules are read
from src/data/project-config.json. Presets are never inferred; pass each
explicitly with --outfit. A dry run performs all validation and prints the
planned catalog/assets without writing files.
"""
import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from sprite_optimize import optimize_all, png_size
from thumbnail_utils import THUMBNAILS_DIR, inspect_png_artwork, write_thumbnail

SPRITES_DIR = Path(__file__).resolve().parent.parent / "assets" / "sprites"
CATALOG_PATH = Path(__file__).resolve().parent.parent / "src" / "data" / "sprite-catalog.ts"
PROJECT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "src" / "data" / "project-config.json"
ITEM_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
OUTFIT_ID_PATTERN = re.compile(r"^(?:[a-z][a-z0-9_-]*|[0-9]+)$")
IMPORT_NAME_PATTERN = re.compile(
    r"^(?P<category>[a-z][a-z0-9_-]*)__"
    r"(?P<item>[a-z][a-z0-9_-]*)\.png$"
)


@dataclass(frozen=True)
class CatalogItemEntry:
    id: str
    category: str
    label: str
    source: str
    thumbnail_source: str
    thumbnail: tuple[int, int, int, int]


@dataclass(frozen=True)
class ExistingCatalogItem:
    id: str
    category: str
    block: str


@dataclass(frozen=True)
class CatalogArray:
    opening: int
    closing: int
    records: list[tuple[int, int, dict[str, tuple[int, int, str]]]]


def _skip_catalog_trivia(source: str, offset: int) -> int:
    """Skip whitespace and comments while reading catalog source."""
    while offset < len(source):
        if source[offset].isspace():
            offset += 1
        elif source.startswith("//", offset):
            newline = source.find("\n", offset + 2)
            offset = len(source) if newline == -1 else newline + 1
        elif source.startswith("/*", offset):
            closing = source.find("*/", offset + 2)
            if closing == -1:
                raise RuntimeError("Could not safely parse sprite-catalog.ts: unterminated comment.")
            offset = closing + 2
        else:
            break
    return offset


def _read_catalog_string(source: str, offset: int) -> tuple[str, int]:
    """Read one quoted catalog string and return its value and end offset."""
    quote = source[offset]
    if quote not in ('"', "'"):
        raise RuntimeError("Could not safely parse sprite-catalog.ts: expected a quoted string.")
    end = offset + 1
    value = []
    while end < len(source):
        char = source[end]
        if char == "\\":
            if end + 1 >= len(source):
                break
            value.extend((char, source[end + 1]))
            end += 2
        elif char == quote:
            return "".join(value), end + 1
        else:
            value.append(char)
            end += 1
    raise RuntimeError("Could not safely parse sprite-catalog.ts: unterminated string.")


def _scan_catalog_value(source: str, offset: int) -> int:
    """Find a top-level object-property value boundary without rewriting source."""
    pairs = {"{": "}", "[": "]", "(": ")"}
    closers = []
    while offset < len(source):
        if source.startswith("//", offset):
            newline = source.find("\n", offset + 2)
            offset = len(source) if newline == -1 else newline + 1
        elif source.startswith("/*", offset):
            closing = source.find("*/", offset + 2)
            if closing == -1:
                raise RuntimeError("Could not safely parse sprite-catalog.ts: unterminated comment.")
            offset = closing + 2
        elif source[offset] in ('"', "'"):
            _, offset = _read_catalog_string(source, offset)
        elif source[offset] in pairs:
            closers.append(pairs[source[offset]])
            offset += 1
        elif source[offset] in ("}", "]", ")"):
            if closers:
                if source[offset] != closers.pop():
                    raise RuntimeError(
                        "Could not safely parse sprite-catalog.ts: mismatched delimiters."
                    )
                offset += 1
            elif source[offset] == "}":
                return offset
            else:
                raise RuntimeError(
                    "Could not safely parse sprite-catalog.ts: unexpected closing delimiter."
                )
        elif source[offset] == "," and not closers:
            return offset
        else:
            offset += 1
    if closers:
        raise RuntimeError("Could not safely parse sprite-catalog.ts: unclosed value.")
    return offset


def _parse_catalog_object(
    source: str, opening: int
) -> tuple[dict[str, tuple[int, int, str]], int]:
    """Read the top-level properties of one object, failing on unknown syntax."""
    if source[opening] != "{":
        raise RuntimeError("Could not safely parse sprite-catalog.ts: expected an object record.")
    fields = {}
    offset = opening + 1
    while True:
        offset = _skip_catalog_trivia(source, offset)
        if offset >= len(source):
            raise RuntimeError("Could not safely parse sprite-catalog.ts: unclosed object.")
        if source[offset] == "}":
            return fields, offset + 1

        if source[offset] in ('"', "'"):
            key, offset = _read_catalog_string(source, offset)
        else:
            key_match = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", source[offset:])
            if not key_match:
                raise RuntimeError(
                    "Could not safely parse sprite-catalog.ts: unrecognized object property."
                )
            key = key_match.group(0)
            offset += len(key)
        if key in fields:
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: duplicate "{key}" property.'
            )
        offset = _skip_catalog_trivia(source, offset)
        if offset >= len(source) or source[offset] != ":":
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: property "{key}" has no value.'
            )
        value_start = _skip_catalog_trivia(source, offset + 1)
        value_end = _scan_catalog_value(source, value_start)
        value = source[value_start:value_end].strip()
        if not value:
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: property "{key}" has no value.'
            )
        fields[key] = (value_start, value_end, value)
        offset = _skip_catalog_trivia(source, value_end)
        if offset < len(source) and source[offset] == ",":
            offset += 1
        elif offset >= len(source) or source[offset] != "}":
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: expected a comma after "{key}".'
            )


def _parse_catalog_array(source: str, value_start: int) -> CatalogArray:
    """Read object records in an array without normalizing their source text."""
    if source[value_start] != "[":
        raise RuntimeError("Could not safely parse sprite-catalog.ts: expected an array.")
    records = []
    offset = value_start + 1
    while True:
        offset = _skip_catalog_trivia(source, offset)
        if offset >= len(source):
            raise RuntimeError("Could not safely parse sprite-catalog.ts: unclosed array.")
        if source[offset] == "]":
            return CatalogArray(value_start, offset, records)
        if source[offset] != "{":
            raise RuntimeError(
                "Could not safely parse sprite-catalog.ts: array entries must be object records."
            )
        fields, record_end = _parse_catalog_object(source, offset)
        records.append((offset, record_end, fields))
        offset = _skip_catalog_trivia(source, record_end)
        if offset < len(source) and source[offset] == ",":
            offset += 1
        elif offset >= len(source) or source[offset] != "]":
            raise RuntimeError(
                "Could not safely parse sprite-catalog.ts: expected a comma between records."
            )


def _catalog_arrays(source: str) -> tuple[CatalogArray, CatalogArray]:
    """Locate and validate the item and outfit arrays in the catalog object."""
    declaration = re.search(r"\bconst\s+catalog\s*:\s*Catalog\s*=", source)
    if not declaration:
        raise RuntimeError("Could not find the catalog object in sprite-catalog.ts.")
    opening = _skip_catalog_trivia(source, declaration.end())
    if opening >= len(source) or source[opening] != "{":
        raise RuntimeError("Could not safely parse sprite-catalog.ts: expected catalog object.")
    fields, _ = _parse_catalog_object(source, opening)
    arrays = {}
    for name in ("items", "outfits"):
        if name not in fields:
            raise RuntimeError(f'Could not find the "{name}" array in sprite-catalog.ts.')
        value_start, _, value = fields[name]
        if not value.startswith("["):
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: "{name}" must be an array.'
            )
        arrays[name] = _parse_catalog_array(source, value_start)
    return arrays["items"], arrays["outfits"]


def _record_string_field(
    source: str, record: tuple[int, int, dict[str, tuple[int, int, str]]], field: str
) -> str:
    """Read a required string field from one parsed record."""
    value = record[2].get(field)
    if value is None:
        raise RuntimeError(
            f'Could not safely parse sprite-catalog.ts: catalog record has no "{field}" field.'
        )
    start = value[0]
    if source[start] not in ('"', "'"):
        raise RuntimeError(
            f'Could not safely parse sprite-catalog.ts: catalog "{field}" must be a string.'
        )
    result, end = _read_catalog_string(source, start)
    if source[end:value[1]].strip():
        raise RuntimeError(
            f'Could not safely parse sprite-catalog.ts: catalog "{field}" must be a string literal.'
        )
    return result


def _parse_existing_items(source: str, items: CatalogArray) -> list[ExistingCatalogItem]:
    """Extract item identifiers while retaining every existing record verbatim."""
    parsed = []
    for record in items.records:
        item_id = _record_string_field(source, record, "id")
        category = _record_string_field(source, record, "category")
        if not ITEM_ID_PATTERN.fullmatch(item_id):
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: invalid item ID "{item_id}".'
            )
        if not ITEM_ID_PATTERN.fullmatch(category):
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: invalid item category "{category}".'
            )
        parsed.append(
            ExistingCatalogItem(
                id=item_id,
                category=category,
                block=source[record[0]:record[1]],
            )
        )
    return parsed


def _parse_existing_outfit_ids(source: str, outfits: CatalogArray) -> list[str]:
    """Read existing preset IDs and reject ambiguous numeric-equivalent IDs."""
    ids = [_record_string_field(source, record, "id") for record in outfits.records]
    normalized = {}
    for outfit_id in ids:
        if not OUTFIT_ID_PATTERN.fullmatch(outfit_id):
            raise RuntimeError(
                f'Could not safely parse sprite-catalog.ts: invalid outfit ID "{outfit_id}".'
            )
        key = _normalize_outfit_id(outfit_id)
        if key in normalized:
            raise RuntimeError(
                f'Existing outfits "{normalized[key]}" and "{outfit_id}" have equivalent IDs.'
            )
        normalized[key] = outfit_id
    return ids


def _append_array_records(source: str, array: CatalogArray, additions: list[str]) -> str:
    """Append generated records while leaving all existing array text untouched."""
    if not additions:
        return source
    closing = array.closing
    if array.records:
        next_token = _skip_catalog_trivia(source, array.records[-1][1])
        if next_token >= array.closing or source[next_token] != ",":
            record_end = array.records[-1][1]
            source = source[:record_end] + "," + source[record_end:]
            closing += 1
    appended = "\n" + ",\n".join(additions) + "\n  "
    return source[:closing] + appended + source[closing:]


def _read_catalog(path: Path) -> str:
    """Read catalog text without normalizing its line endings."""
    with path.open("r", encoding="utf-8", newline="") as catalog_file:
        return catalog_file.read()


def _write_catalog(path: Path, source: str) -> None:
    """Write catalog text without normalizing its line endings."""
    with path.open("w", encoding="utf-8", newline="") as catalog_file:
        catalog_file.write(source)


def _normalize_outfit_id(outfit_id: str) -> str:
    """Normalize numeric preset IDs without integer conversion or size limits."""
    if not outfit_id.isascii() or not outfit_id.isdigit():
        return outfit_id
    number = outfit_id.lstrip("0") or "0"
    return number.rjust(3, "0")


def _format_catalog_item(item: CatalogItemEntry) -> str:
    x, y, width, height = item.thumbnail
    return (
        "    {\n"
        f'      id: "{item.id}",\n'
        f'      category: "{item.category}",\n'
        f'      label: "{item.label}",\n'
        f'      source: "{item.source}",\n'
        f'      thumbnailSource: "{item.thumbnail_source}",\n'
        f"      thumbnail: {{ x: {x}, y: {y}, width: {width}, height: {height} }},\n"
        "      placement: sharedSpritePlacement\n"
        "    }"
    )


def _format_catalog_outfit(outfit_id: str, items: dict[str, str]) -> str:
    item_lines = ",\n".join(
        f'        {category}: "{item_id}"' for category, item_id in items.items()
    )
    label = (
        f"Outfit {_normalize_outfit_id(outfit_id)}"
        if outfit_id.isdigit()
        else f"Outfit {outfit_id}"
    )
    return (
        "    {\n"
        f'      id: "{outfit_id}",\n'
        f'      label: "{label}",\n'
        "      items: {\n"
        f"{item_lines}\n"
        "      },\n"
        "    }"
    )


def read_project_config(path: Path | None = None) -> dict:
    path = path or PROJECT_CONFIG_PATH
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise RuntimeError(f"{path}: project configuration must be an object.")
    categories = config.get("categories")
    if not isinstance(categories, list) or not categories:
        raise RuntimeError(f"{path}: categories must be a non-empty array.")
    if any(
        not isinstance(category, dict)
        or not isinstance(category.get("label"), str)
        or not category.get("label")
        for category in categories
    ):
        raise RuntimeError(f"{path}: each category must have an ID and label.")
    category_ids = [category.get("id") for category in categories]
    if any(not isinstance(category_id, str) or not ITEM_ID_PATTERN.fullmatch(category_id)
           for category_id in category_ids):
        raise RuntimeError(f"{path}: category IDs must be lowercase identifier names.")
    if len(set(category_ids)) != len(category_ids):
        raise RuntimeError(f"{path}: category IDs must be unique.")
    known = set(category_ids)
    required = config.get("requiredCategories", [])
    groups = config.get("requiredCategoryGroups", [])
    incompatible = config.get("incompatibleCategories", [])
    if not isinstance(required, list) or any(
        not isinstance(category, str) or category not in known for category in required
    ):
        raise RuntimeError(f"{path}: requiredCategories contains an unknown category.")
    if not isinstance(groups, list) or any(
        not isinstance(group, list)
        or not group
        or any(not isinstance(category, str) for category in group)
        or len(set(group)) != len(group)
        or any(category not in known for category in group)
        for group in groups
    ):
        raise RuntimeError(f"{path}: requiredCategoryGroups must contain unique known categories.")
    if not isinstance(incompatible, list) or any(
        not isinstance(pair, list)
        or len(pair) != 2
        or any(not isinstance(category, str) for category in pair)
        or pair[0] not in known
        or pair[1] not in known
        or pair[0] == pair[1]
        for pair in incompatible
    ):
        raise RuntimeError(f"{path}: incompatibleCategories must contain pairs of distinct known categories.")
    return config


def parse_outfit_spec(spec: str) -> tuple[str, dict[str, str]]:
    """Parse one explicit named or numeric preset mapping from the CLI."""
    try:
        outfit_id, selections = spec.split(":", 1)
    except ValueError as error:
        raise RuntimeError(f'Invalid --outfit "{spec}": expected ID:CATEGORY=ITEM,...') from error
    if not OUTFIT_ID_PATTERN.fullmatch(outfit_id):
        raise RuntimeError(f'Invalid --outfit ID "{outfit_id}".')
    items = {}
    for selection in selections.split(","):
        if "=" not in selection:
            raise RuntimeError(f'Invalid --outfit selection "{selection}": expected CATEGORY=ITEM.')
        category, item_id = selection.split("=", 1)
        if category in items:
            raise RuntimeError(f'Outfit "{outfit_id}" selects category "{category}" more than once.')
        if not ITEM_ID_PATTERN.fullmatch(item_id):
            raise RuntimeError(f'Invalid item ID "{item_id}" in outfit "{outfit_id}".')
        items[category] = item_id
    if not items:
        raise RuntimeError(f'Outfit "{outfit_id}" must select at least one item.')
    return outfit_id, items


def _validate_outfit_rules(outfit_id: str, items: dict[str, str], config: dict) -> None:
    selected = set(items)
    for category in config.get("requiredCategories", []):
        if category not in selected:
            raise RuntimeError(
                f'Outfit "{outfit_id}" must select required category "{category}".'
            )
    for group in config.get("requiredCategoryGroups", []):
        if not selected.intersection(group):
            raise RuntimeError(
                f'Outfit "{outfit_id}" must select at least one of: {", ".join(group)}.'
            )
    for first, second in config.get("incompatibleCategories", []):
        if first in selected and second in selected:
            raise RuntimeError(
                f'Outfit "{outfit_id}" cannot combine incompatible categories "{first}" and "{second}".'
            )


def _new_catalog_outfits(
    catalog_text: str,
    outfits: CatalogArray,
    outfit_specs: list[tuple[str, dict[str, str]]],
    categories: list[dict],
    config: dict,
    known_items: dict[str, str],
) -> list[tuple[str, str]]:
    existing_ids = _parse_existing_outfit_ids(catalog_text, outfits)
    existing_by_normalized_id = {
        _normalize_outfit_id(outfit_id): outfit_id for outfit_id in existing_ids
    }
    new_outfits = []
    category_ids = {category["id"] for category in categories}
    new_by_normalized_id = {}
    for outfit_id, outfit_items in outfit_specs:
        normalized_id = _normalize_outfit_id(outfit_id)
        if normalized_id in existing_by_normalized_id:
            existing_id = existing_by_normalized_id[normalized_id]
            raise RuntimeError(
                f'Outfit "{outfit_id}" conflicts with existing outfit "{existing_id}" '
                "after numeric ID normalization."
            )
        if normalized_id in new_by_normalized_id:
            previous_id = new_by_normalized_id[normalized_id]
            raise RuntimeError(
                f'Outfit IDs "{previous_id}" and "{outfit_id}" are duplicates '
                "after numeric ID normalization."
            )
        for category, item_id in outfit_items.items():
            if category not in category_ids:
                raise RuntimeError(f'Outfit "{outfit_id}" uses unknown category "{category}".')
            if known_items.get(item_id) != category:
                raise RuntimeError(
                    f'Outfit "{outfit_id}" references "{item_id}" in "{category}", '
                    "but that item is missing or belongs to another category."
                )
        _validate_outfit_rules(outfit_id, outfit_items, config)
        ordered_items = {category["id"]: outfit_items[category["id"]]
                         for category in categories if category["id"] in outfit_items}
        new_outfits.append((outfit_id, _format_catalog_outfit(outfit_id, ordered_items)))
        new_by_normalized_id[normalized_id] = outfit_id
    return new_outfits


def update_catalog_items(
    catalog_path: Path,
    new_items: list[CatalogItemEntry],
    categories: list[dict],
    config: dict,
    outfit_specs: list[tuple[str, dict[str, str]]],
    write: bool = True,
) -> str:
    """Validate and optionally apply catalog additions while preserving existing source."""
    catalog_text = _read_catalog(catalog_path)
    items_array, outfits_array = _catalog_arrays(catalog_text)

    category_order = [category["id"] for category in categories]
    category_index = {category_id: index for index, category_id in enumerate(category_order)}

    existing_items = _parse_existing_items(catalog_text, items_array)
    known_items = {item.id: item.category for item in existing_items}
    if len(known_items) != len(existing_items):
        raise RuntimeError("sprite-catalog.ts contains duplicate global item IDs.")
    if any(item.category not in category_index for item in existing_items):
        unknown = next(item for item in existing_items if item.category not in category_index)
        raise RuntimeError(
            f'Catalog item "{unknown.id}" uses unknown category "{unknown.category}".'
        )
    for item in new_items:
        if item.id in known_items:
            raise RuntimeError(f'Catalog item "{item.id}" already exists in sprite-catalog.ts.')
        if item.category not in category_index:
            raise RuntimeError(f'Unknown catalog category "{item.category}" for item "{item.id}".')
        known_items[item.id] = item.category

    new_outfits = _new_catalog_outfits(
        catalog_text, outfits_array, outfit_specs, categories, config, known_items
    )
    ordered_new_items = sorted(
        new_items, key=lambda item: (category_index[item.category], item.id)
    )
    updated_text = _append_array_records(
        catalog_text, items_array, [_format_catalog_item(item) for item in ordered_new_items]
    )
    if new_outfits:
        _, updated_outfits_array = _catalog_arrays(updated_text)
        updated_text = _append_array_records(
            updated_text,
            updated_outfits_array,
            [outfit for _, outfit in new_outfits],
        )
    if write:
        _write_catalog(catalog_path, updated_text)
    return updated_text


def _item_label(item_id: str) -> str:
    words = re.sub(r"(?<=[a-z])(?=\d)", " ", item_id)
    return words.replace("-", " ").replace("_", " ").title()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--update-catalog",
        action="store_true",
        help="Insert prepared items into src/data/sprite-catalog.ts; presets are never inferred.",
    )
    parser.add_argument(
        "--outfit",
        action="append",
        default=[],
        metavar="ID:CATEGORY=ITEM,...",
        help="Explicitly add a preset using item IDs (repeatable); implies --update-catalog.",
    )
    args = parser.parse_args()

    try:
        config = read_project_config()
        categories = config["categories"]
        category_ids = {category["id"] for category in categories}
        outfit_specs = [parse_outfit_spec(spec) for spec in args.outfit]
        explicit_ids = {}
        for outfit_id, _ in outfit_specs:
            normalized_id = _normalize_outfit_id(outfit_id)
            if normalized_id in explicit_ids:
                raise RuntimeError(
                    f'Outfit IDs "{explicit_ids[normalized_id]}" and "{outfit_id}" '
                    "are duplicates after numeric ID normalization."
                )
            explicit_ids[normalized_id] = outfit_id

        if not args.source.is_dir():
            raise RuntimeError(f"Source folder does not exist: {args.source}")
        source_files = sorted(args.source.glob("*.png"))
        if not source_files:
            raise RuntimeError(f"No PNG files found in {args.source}")

        update_catalog = args.update_catalog or bool(outfit_specs)
        catalog_text = _read_catalog(CATALOG_PATH)
        items_array, outfits_array = _catalog_arrays(catalog_text)
        existing_items = _parse_existing_items(catalog_text, items_array)
        known_items = {item.id: item.category for item in existing_items}
        if len(known_items) != len(existing_items):
            raise RuntimeError("sprite-catalog.ts contains duplicate global item IDs.")
        _parse_existing_outfit_ids(catalog_text, outfits_array)

        plan = []
        names = set()
        dimensions = set()
        document_sizes = {png_size(path) for path in SPRITES_DIR.glob("*.png")}
        errors = []
        for source_path in source_files:
            match = IMPORT_NAME_PATTERN.fullmatch(source_path.name)
            if not match:
                errors.append(
                    f"Invalid import name {source_path.name}; use <category-id>__<item-id>.png."
                )
                continue
            category, item_id = match.group("category"), match.group("item")
            if category not in category_ids:
                errors.append(
                    f'Unknown project category "{category}" in {source_path.name}; '
                    "declare it in project-config.json."
                )
                continue
            target = SPRITES_DIR / f"{item_id}.png"
            if item_id in names:
                errors.append(f"Several imports use item ID {item_id}.")
                continue
            names.add(item_id)
            if target.exists():
                errors.append(f"Target already exists: {target.name} (from {source_path.name}).")
                continue
            optimized_target = (
                Path(__file__).resolve().parent.parent
                / "public" / "images" / "optimized" / f"{item_id}.webp"
            )
            if optimized_target.exists():
                errors.append(f"Optimized image already exists: {optimized_target.name}.")
                continue
            if item_id in known_items:
                errors.append(f'Catalog item "{item_id}" already exists.')
                continue
            if (THUMBNAILS_DIR / f"{item_id}.png").exists():
                errors.append(f"Thumbnail already exists: {item_id}.png.")
                continue
            try:
                size, crop = inspect_png_artwork(source_path)
                dimensions.add(size)
            except (RuntimeError, ValueError) as error:
                errors.append(str(error))
                continue
            plan.append((source_path, target, category, item_id, crop))

        if len(dimensions) > 1:
            errors.append(f"Imported PNGs have inconsistent canvas sizes: {sorted(dimensions)}.")
        if document_sizes and dimensions and dimensions != document_sizes:
            errors.append(
                f"Imported canvas size {sorted(dimensions)} does not match project assets "
                f"{sorted(document_sizes)}."
            )
        if errors:
            raise RuntimeError("\n".join(errors))

        new_catalog_items = []
        for _, target, category, item_id, crop in plan:
            entry = CatalogItemEntry(
                id=item_id,
                category=category,
                label=_item_label(item_id),
                source=f"assets/sprites/{target.name}",
                thumbnail_source=f"images/thumbnails/{item_id}.png",
                thumbnail=crop,
            )
            new_catalog_items.append(entry)

        updated_catalog = None
        if update_catalog:
            updated_catalog = update_catalog_items(
                CATALOG_PATH, new_catalog_items, categories, config, outfit_specs, write=False
            )
        elif outfit_specs:
            raise RuntimeError("--outfit requires catalog updates.")

        for (source_path, target, _, _, _), entry in zip(plan, new_catalog_items):
            print(f"{source_path.name} -> assets/sprites/{target.name}")
            print(_format_catalog_item(entry) + ",")
            print(f"  thumbnail -> public/images/thumbnails/{entry.id}.png")
            print(f"  optimized -> public/images/optimized/{entry.id}.webp")
        for outfit_id, outfit_items in outfit_specs:
            print(f"  preset -> {outfit_id}: {outfit_items}")

        if args.dry_run:
            print("Dry run: no files changed.")
            return 0

        if plan:
            SPRITES_DIR.mkdir(parents=True, exist_ok=True)
        for source_path, target, _, _, _ in plan:
            shutil.move(str(source_path), str(target))
        for entry in new_catalog_items:
            write_thumbnail(SPRITES_DIR / f"{entry.id}.png", entry.id, entry.thumbnail, THUMBNAILS_DIR)
        if updated_catalog is not None:
            _write_catalog(CATALOG_PATH, updated_catalog)
            print("\nCatalog updated: src/data/sprite-catalog.ts")
        if plan:
            print("\nOptimizing sprites for the app...")
            if not optimize_all():
                return 1
        return 0
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
