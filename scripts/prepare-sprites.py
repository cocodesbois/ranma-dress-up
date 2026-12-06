"""Import project-defined sprite exports, prepare runtime assets, and plan presets.

Usage: python scripts/prepare-sprites.py <source-folder> [--dry-run] [--update-catalog]
       [--outfit ID:CATEGORY=ITEM,...]

Files use "<prefix>_<category><number>.png", "<category-id>__<item-id>.png",
project-configured historical aliases, or "body[digits].png" and
"background[digits].png" for scene sprites. Imports from project-root .tmp update
the catalog automatically; use --update-catalog for other source folders.
Numbered imports are grouped into presets by suffix. A nonempty triggerCategories
list restricts grouping to groups containing one of those categories. --outfit
supplements numbered groups or creates standalone presets. Project categories, aliases,
triggers, defaults and wardrobe rules are read from project-config.json.
Successful imports consume PNGs from the project-root .tmp folder only; other
source folders remain untouched. Dry-run prints the plan without writing files.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from sprite_optimize import load_manifest, png_size, stage_new_sprites, write_manifest
from sprite_names import parse_wearable_name
from project_import_transaction import checked_path, clear_imported_inputs, digest, snapshot, verify_snapshot
from thumbnail_utils import THUMBNAILS_DIR, inspect_png_artwork, write_thumbnail

ROOT = Path(__file__).resolve().parent.parent
SPRITES_DIR = Path(__file__).resolve().parent.parent / "assets" / "sprites"
CATALOG_PATH = Path(__file__).resolve().parent.parent / "src" / "data" / "sprite-catalog.ts"
PROJECT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "src" / "data" / "project-config.json"
OPTIMIZED_DIR = ROOT / "public" / "images" / "optimized"
MANIFEST_PATH = ROOT / "src" / "data" / "sprite-manifest.ts"
ITEM_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
OUTFIT_ID_PATTERN = re.compile(r"^[0-9]+$")
IMPORT_NAME_PATTERN = re.compile(
    r"^(?P<category>[a-z][a-z0-9_-]*)__"
    r"(?P<item>[a-z][a-z0-9_-]*)\.png$"
)
SCENE_NAME_PATTERN = re.compile(r"^(body|background)[0-9]*\.png$")


@dataclass(frozen=True)
class CatalogItemEntry:
    id: str
    category: str
    label: str
    source: str
    thumbnail_source: str
    thumbnail: tuple[int, int, int, int]


@dataclass(frozen=True)
class PlannedImport:
    source: Path
    target: Path
    category: str
    item_id: str
    crop: tuple[int, int, int, int]
    outfit_number: str | None
    source_digest: str | None = None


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


def _scene_arrays(source: str) -> dict[str, CatalogArray]:
    """Locate scene arrays when present, preserving their source text."""
    declaration = re.search(r"\bconst\s+catalog\s*:\s*Catalog\s*=", source)
    if not declaration:
        raise RuntimeError("Could not find the catalog object in sprite-catalog.ts.")
    opening = _skip_catalog_trivia(source, declaration.end())
    if opening >= len(source) or source[opening] != "{":
        raise RuntimeError("Could not safely parse sprite-catalog.ts: expected catalog object.")
    fields, _ = _parse_catalog_object(source, opening)
    arrays = {}
    for name in ("backgrounds", "bases"):
        if name not in fields:
            continue
        start, end, _ = fields[name]
        array = _parse_catalog_array(source, start)
        if _skip_catalog_trivia(source, array.closing + 1) != end:
            raise RuntimeError(f'Could not safely parse "{name}" array.')
        arrays[name] = array
    return arrays


def _format_scene_item(imported: PlannedImport) -> str:
    """Format a scene record using the shared placement for body sprites."""
    placement = (
        "      placement: sharedSpritePlacement,\n"
        if imported.category == "bases" else ""
    )
    return (
        "    {\n"
        f'      id: "{imported.item_id}",\n'
        f'      label: "{_item_label(imported.item_id)}",\n'
        f'      source: "assets/sprites/{imported.target.name}",\n'
        f"{placement}"
        "    }"
    )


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
    if _skip_catalog_trivia(source, end) != value[1]:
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


def _read_outfit_items(source: str, record) -> dict[str, str]:
    """Read a preset's literal selections without rewriting its record."""
    outfit_id = _record_string_field(source, record, "id")
    if "items" not in record[2]:
        raise RuntimeError(f'Existing outfit "{outfit_id}" has no items object.')
    start, end, _ = record[2]["items"]
    fields, closing = _parse_catalog_object(source, start)
    if source[closing:end].strip():
        raise RuntimeError(f'Cannot safely parse outfit "{outfit_id}" items.')
    return {
        category: _record_string_field(source, (start, closing, fields), category)
        for category in fields
    }


def _catalog_property_spans(source: str, opening: int):
    """Return top-level object property keys and comma offsets for safe edits."""
    properties = []
    offset = opening + 1
    while True:
        offset = _skip_catalog_trivia(source, offset)
        if offset >= len(source):
            raise RuntimeError("Could not safely parse sprite-catalog.ts: unclosed object.")
        if source[offset] == "}":
            return properties
        key_start = offset
        if source[offset] in ('"', "'"):
            key, offset = _read_catalog_string(source, offset)
        else:
            match = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", source[offset:])
            if not match:
                raise RuntimeError(
                    "Could not safely parse sprite-catalog.ts: unrecognized object property."
                )
            key = match.group(0)
            offset += len(key)
        offset = _skip_catalog_trivia(source, offset)
        value_start = _skip_catalog_trivia(source, offset + 1)
        value_end = _scan_catalog_value(source, value_start)
        separator = _skip_catalog_trivia(source, value_end)
        comma = separator if separator < len(source) and source[separator] == "," else None
        properties.append((key, key_start, value_end, comma))
        offset = comma + 1 if comma is not None else value_end


def _insert_item_hair_positions(source: str, positions: dict[str, str]) -> str:
    """Add migrated item-level hair positions without rewriting other catalog text."""
    if not positions:
        return source
    items, _ = _catalog_arrays(source)
    insertions = []
    for record in items.records:
        item_id = _record_string_field(source, record, "id")
        position = positions.get(item_id)
        if position is None or "hairPosition" in record[2]:
            continue
        properties = _catalog_property_spans(source, record[0])
        last = properties[-1]
        _, _, value_end, comma = last
        value = f'hairPosition: "{position}"'
        if comma is not None:
            insertions.append((comma + 1, f"\n      {value},"))
        else:
            same_line = "\n" not in source[last[1]:record[1] - 1]
            insertions.append((value_end, f", {value}" if same_line else f",\n      {value}"))
    for offset, text in sorted(insertions, reverse=True):
        source = source[:offset] + text + source[offset:]
    return source


def _remove_outfit_hair_positions(source: str) -> str:
    """Remove migrated legacy preset fields while preserving surrounding source."""
    _, outfits = _catalog_arrays(source)
    removals = []
    for record in outfits.records:
        if "hairPosition" not in record[2]:
            continue
        properties = _catalog_property_spans(source, record[0])
        target_index = next(
            index for index, prop in enumerate(properties) if prop[0] == "hairPosition"
        )
        _, key_start, value_end, comma = properties[target_index]
        if comma is not None:
            removals.append((key_start, comma + 1))
        elif target_index:
            previous_comma = properties[target_index - 1][3]
            if previous_comma is None:
                raise RuntimeError("Could not safely remove legacy hairPosition from outfit.")
            removals.append((previous_comma, value_end))
        else:
            removals.append((key_start, value_end))
    for start, end in sorted(removals, reverse=True):
        source = source[:start] + source[end:]
    return source


def migrate_legacy_hair_positions(source: str) -> str:
    """Move legacy outfit positions onto hair items, rejecting ambiguous mappings."""
    items, outfits = _catalog_arrays(source)
    item_categories = {}
    item_positions = {}
    for record in items.records:
        item_id = _record_string_field(source, record, "id")
        category = _record_string_field(source, record, "category")
        if item_id in item_categories:
            raise RuntimeError(f'Cannot migrate hair positions: duplicate item ID "{item_id}".')
        item_categories[item_id] = category
        if "hairPosition" in record[2]:
            if category != "hair":
                raise RuntimeError(
                    f'Cannot preserve hairPosition for non-hair item "{item_id}".'
                )
            position = _record_string_field(source, record, "hairPosition")
            if position not in ("front", "back"):
                raise RuntimeError(
                    f'Cannot preserve item "{item_id}": invalid hairPosition.'
                )
            item_positions[item_id] = position

    legacy_present = False
    outfit_data = []
    for record in outfits.records:
        outfit_id = _record_string_field(source, record, "id")
        position = None
        if "hairPosition" in record[2]:
            legacy_present = True
            position = _record_string_field(source, record, "hairPosition")
            if position not in ("front", "back"):
                raise RuntimeError(
                    f'Cannot preserve outfit "{outfit_id}": invalid hairPosition.'
                )
        selections = _read_outfit_items(source, record)
        outfit_data.append((outfit_id, position, selections))

    if not legacy_present:
        return source

    migrated = {}
    for outfit_id, position, selections in outfit_data:
        hair_id = selections.get("hair")
        if hair_id is None:
            if position is not None:
                raise RuntimeError(
                    f'Cannot migrate outfit "{outfit_id}": hairPosition has no selected hair item.'
                )
            continue
        if item_categories.get(hair_id) != "hair":
            raise RuntimeError(
                f'Cannot migrate outfit "{outfit_id}": hair item "{hair_id}" is missing or invalid.'
            )
        effective_position = position or "back"
        previous = migrated.get(hair_id)
        if previous is not None and previous != effective_position:
            raise RuntimeError(
                f'Cannot migrate shared hair item "{hair_id}": outfits select conflicting '
                f'positions "{previous}" and "{effective_position}".'
            )
        migrated[hair_id] = effective_position

    for item_id, position in migrated.items():
        existing_position = item_positions.get(item_id)
        if existing_position is not None and existing_position != position:
            raise RuntimeError(
                f'Cannot migrate shared hair item "{item_id}": item-level position '
                f'"{existing_position}" conflicts with legacy outfit position "{position}".'
            )

    source = _insert_item_hair_positions(
        source,
        {item_id: position for item_id, position in migrated.items()
         if item_id not in item_positions},
    )
    return _remove_outfit_hair_positions(source)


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


def _insert_catalog_items(
    source: str,
    array: CatalogArray,
    new_items: list[CatalogItemEntry],
    category_index: dict[str, int],
) -> str:
    """Insert new items at their sorted category and ID positions."""
    existing_keys = []
    records_by_key = []
    for record in array.records:
        item_id = _record_string_field(source, record, "id")
        category = _record_string_field(source, record, "category")
        key = (category_index[category], item_id)
        existing_keys.append(key)
        records_by_key.append((key, record[0]))
    if existing_keys != sorted(existing_keys):
        raise RuntimeError(
            "Existing catalog items are not in category and ID order; sort them before importing."
        )

    insertions = {}
    appended = []
    for item in sorted(new_items, key=lambda value: (category_index[value.category], value.id)):
        key = (category_index[item.category], item.id)
        target = next(
            (offset for existing_key, offset in records_by_key if existing_key > key),
            None,
        )
        if target is None:
            appended.append(_format_catalog_item(item))
        else:
            insertions.setdefault(target, []).append(_format_catalog_item(item))

    for offset in sorted(insertions, reverse=True):
        line_start = source.rfind("\n", 0, offset) + 1
        indent = source[line_start:offset]
        prefix = ""
        if indent.strip():
            indent = "    "
            prefix = "\n" + indent
        formatted = insertions[offset]
        formatted[0] = formatted[0][4:]
        inserted = prefix + ",\n".join(formatted) + ",\n" + indent
        source = source[:offset] + inserted + source[offset:]

    if appended:
        updated_array, _ = _catalog_arrays(source)
        source = _append_array_records(source, updated_array, appended)
    return source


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
    return _normalize_number(outfit_id)


def _normalize_number(number: str) -> str:
    """Normalize an ASCII number to at least three digits without integer conversion."""
    normalized = number.lstrip("0") or "0"
    return normalized.rjust(3, "0")


def _outfit_number(item_id: str) -> str | None:
    """Return a normalized trailing ASCII number from an item ID, if present."""
    match = re.search(r"([0-9]+)$", item_id)
    return _normalize_number(match.group(1)) if match else None


def _parse_import_name(name: str, config: dict) -> tuple[str, str, str | None] | None:
    """Resolve explicit names and configured aliases before generic starter exports."""
    explicit = IMPORT_NAME_PATTERN.fullmatch(name)
    if explicit:
        category, item_id = explicit.group("category"), explicit.group("item")
        return category, item_id, _outfit_number(item_id)
    if "__" in name and name.split("__", 1)[0].casefold() in {
        category["id"].casefold() for category in config.get("categories", [])
    }:
        return None

    stem, suffix = Path(name).stem, Path(name).suffix
    if suffix.casefold() != ".png":
        return None
    digits = re.search(r"([0-9]+)$", stem)
    if not digits:
        return None
    prefix_and_alias = stem[:digits.start()]
    number = _normalize_number(digits.group(1))
    aliases = sorted(
        config.get("numberedImport", {}).get("filenameAliases", []),
        key=lambda alias: (-len(alias["alias"]), alias["alias"]),
    )
    matches = []
    for alias in aliases:
        alias_name = alias["alias"]
        if not prefix_and_alias.casefold().endswith(alias_name.casefold()):
            continue
        prefix = prefix_and_alias[:-len(alias_name)]
        if prefix and prefix[-1].isalpha():
            continue
        matches.append(alias)
    if not matches:
        try:
            return parse_wearable_name(name)
        except ValueError:
            return None
    longest = len(matches[0]["alias"])
    matches = [alias for alias in matches if len(alias["alias"]) == longest]
    definitions = {
        (alias["category"], alias["itemPrefix"]) for alias in matches
    }
    if len(definitions) > 1:
        raise RuntimeError(
            f"Ambiguous filename aliases match {name}; use an explicit "
            "<category-id>__<item-id>.png name or make the aliases distinct."
        )
    alias = matches[0]
    item_id = f"{alias['itemPrefix']}{number}"
    if not ITEM_ID_PATTERN.fullmatch(item_id):
        raise RuntimeError(
            f'Filename alias "{alias["alias"]}" creates invalid item ID "{item_id}" '
            f"for {name}; correct its itemPrefix in project-config.json."
        )
    return alias["category"], item_id, number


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
        "      placement: sharedSpritePlacement,\n"
        + ('      hairPosition: "back",\n' if item.category == "hair" else "")
        + "    }"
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
    if not isinstance(categories, list):
        raise RuntimeError(f"{path}: categories must be an array.")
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
    numbered = config.get("numberedImport", {})
    if not isinstance(numbered, dict):
        raise RuntimeError(f"{path}: numberedImport must be an object.")
    aliases = numbered.get("filenameAliases", [])
    if not isinstance(aliases, list):
        raise RuntimeError(f"{path}: numberedImport.filenameAliases must be an array.")
    seen_aliases = set()
    for alias in aliases:
        if (
            not isinstance(alias, dict)
            or not isinstance(alias.get("alias"), str)
            or not ITEM_ID_PATTERN.fullmatch(alias["alias"])
            or not isinstance(alias.get("category"), str)
            or alias["category"] not in known
            or not isinstance(alias.get("itemPrefix"), str)
            or not ITEM_ID_PATTERN.fullmatch(alias["itemPrefix"])
        ):
            raise RuntimeError(
                f"{path}: each filename alias needs a lowercase alias, known category "
                "and valid itemPrefix."
            )
        key = alias["alias"].casefold()
        if key in seen_aliases:
            raise RuntimeError(
                f'{path}: duplicate filename alias "{alias["alias"]}" '
                "after case-insensitive comparison; keep one definition or choose a unique alias."
            )
        seen_aliases.add(key)
    triggers = numbered.get("triggerCategories", [])
    if (
        not isinstance(triggers, list)
        or any(not isinstance(category, str) or category not in known for category in triggers)
        or len(set(triggers)) != len(triggers)
    ):
        raise RuntimeError(
            f"{path}: numberedImport.triggerCategories must contain unique known categories."
        )
    defaults = numbered.get("defaults", {})
    if not isinstance(defaults, dict) or any(
        not isinstance(category, str)
        or category not in known
        or not isinstance(item_id, str)
        or not ITEM_ID_PATTERN.fullmatch(item_id)
        for category, item_id in defaults.items()
    ):
        raise RuntimeError(
            f"{path}: numberedImport.defaults must map known categories to valid item IDs."
        )
    return config


def parse_outfit_spec(spec: str) -> tuple[str, dict[str, str]]:
    """Parse one explicit numeric preset mapping from the CLI."""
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
        if _outfit_number(item_id) is None:
            raise RuntimeError(
                f'Item ID "{item_id}" in outfit "{outfit_id}" must end with ASCII digits.'
            )
        items[category] = item_id
    if not items:
        raise RuntimeError(f'Outfit "{outfit_id}" must select at least one item.')
    return outfit_id, items


def _validate_outfit_rules(outfit_id: str, items: dict[str, str], config: dict) -> None:
    for category, item_id in items.items():
        if _outfit_number(item_id) is None:
            raise RuntimeError(
                f'Outfit "{outfit_id}" selects item "{item_id}" in "{category}" without '
                "a trailing ASCII number; outfit items must have numbered suffixes."
            )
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


def _numbered_outfit_specs(
    imports: list[PlannedImport],
    explicit_specs: list[tuple[str, dict[str, str]]],
    config: dict,
    known_items: dict[str, str],
    existing_presets: dict[str, dict[str, str]] | None = None,
) -> tuple[list[tuple[str, dict[str, str]]], list[str], list[str]]:
    """Group numbered imports, applying optional triggers, explicit selections and defaults."""
    groups: dict[str, list[PlannedImport]] = {}
    for imported in imports:
        if imported.outfit_number is not None:
            groups.setdefault(imported.outfit_number, []).append(imported)

    numbered_config = config.get("numberedImport", {})
    trigger_categories = set(numbered_config.get("triggerCategories", []))
    defaults = numbered_config.get("defaults", {})
    created = []
    skipped = []
    triggered_numbers = set()
    generated_specs = []

    for number in sorted(groups, key=lambda value: (len(value), value)):
        grouped_items: dict[str, str] = {}
        for imported in groups[number]:
            if imported.category in grouped_items:
                raise RuntimeError(
                    f'Cannot create numbered outfit "{number}": multiple new items use '
                    f'category "{imported.category}" (including "{imported.item_id}"); '
                    "keep one item per category in this numbered group or change its suffix."
                )
            grouped_items[imported.category] = imported.item_id
        if trigger_categories and not trigger_categories.intersection(grouped_items):
            skipped.append(number)
            continue

        outfit_items = dict(grouped_items)
        explicit = next(
            (
                spec
                for spec in explicit_specs
                if _normalize_outfit_id(spec[0]) == number
            ),
            None,
        )
        if explicit:
            explicit_id, explicit_items = explicit
            for category, item_id in explicit_items.items():
                imported_id = grouped_items.get(category)
                if imported_id is not None and imported_id != item_id:
                    raise RuntimeError(
                        f'Explicit --outfit "{explicit_id}" selects "{item_id}" in '
                        f'"{category}", conflicting with newly imported item "{imported_id}".'
                        " Use the imported item or change the explicit mapping."
                    )
                outfit_items[category] = item_id

        if explicit and existing_presets and number in existing_presets:
            for category, item_id in existing_presets[number].items():
                if category in outfit_items and outfit_items[category] != item_id:
                    raise RuntimeError(
                        f'Outfit "{explicit[0]}" already selects "{item_id}" in "{category}"; '
                        f'cannot replace it with "{outfit_items[category]}".'
                    )
                outfit_items[category] = item_id

        for category, item_id in defaults.items():
            if category in outfit_items:
                continue
            if known_items.get(item_id) != category:
                raise RuntimeError(
                    f'Numbered outfit "{number}" default for category "{category}" '
                    f'references missing or wrong-category item "{item_id}"; configure an '
                    "existing item of that category or import that category into the group."
                )
            outfit_items[category] = item_id

        generated_specs.append((number, outfit_items))
        triggered_numbers.add(number)
        created.append(number)

    standalone_specs = [
        spec for spec in explicit_specs
        if _normalize_outfit_id(spec[0]) not in triggered_numbers
    ]
    return generated_specs + standalone_specs, created, skipped


def _new_catalog_outfits(
    catalog_text: str,
    outfits: CatalogArray,
    outfit_specs: list[tuple[str, dict[str, str]]],
    categories: list[dict],
    config: dict,
    known_items: dict[str, str],
    explicit_ids: set[str],
) -> tuple[list[tuple[str, str]], dict[str, dict[str, str]]]:
    existing_ids = _parse_existing_outfit_ids(catalog_text, outfits)
    existing_by_normalized_id = {
        _normalize_outfit_id(outfit_id): outfit_id for outfit_id in existing_ids
    }
    new_outfits = []
    updates = {}
    existing_records = {
        _normalize_outfit_id(_record_string_field(catalog_text, record, "id")): record
        for record in outfits.records
    }
    category_ids = {category["id"] for category in categories}
    new_by_normalized_id = {}
    for outfit_id, outfit_items in outfit_specs:
        normalized_id = _normalize_outfit_id(outfit_id)
        if normalized_id in existing_by_normalized_id:
            existing_id = existing_by_normalized_id[normalized_id]
            if normalized_id not in explicit_ids:
                raise RuntimeError(
                    f'Outfit "{outfit_id}" conflicts with existing outfit "{existing_id}"; '
                    "use --outfit to explicitly add selections."
                )
            existing_items = _read_outfit_items(catalog_text, existing_records[normalized_id])
            additions = {}
            for category, item_id in outfit_items.items():
                if category in existing_items and existing_items[category] != item_id:
                    raise RuntimeError(
                        f'Outfit "{existing_id}" already selects "{existing_items[category]}" '
                        f'in "{category}"; cannot replace it with "{item_id}".'
                    )
                if category not in existing_items:
                    additions[category] = item_id
            outfit_items = {**existing_items, **additions}
            updates[existing_id] = additions
        if normalized_id in new_by_normalized_id:
            previous_id = new_by_normalized_id[normalized_id]
            raise RuntimeError(
                f'Outfit IDs "{previous_id}" and "{outfit_id}" are duplicates '
                "after numeric ID normalization; keep one mapping or choose a different ID."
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
        if normalized_id not in existing_by_normalized_id:
            new_outfits.append((outfit_id, _format_catalog_outfit(outfit_id, ordered_items)))
        new_by_normalized_id[normalized_id] = outfit_id
    return new_outfits, updates


def _insert_outfit_selections(source: str, updates: dict[str, dict[str, str]]) -> str:
    """Append selections while preserving existing preset text and comments."""
    _, outfits = _catalog_arrays(source)
    insertions = []
    for record in outfits.records:
        outfit_id = _record_string_field(source, record, "id")
        additions = updates.get(outfit_id, {})
        if not additions:
            continue
        start, _, _ = record[2]["items"]
        fields, closing = _parse_catalog_object(source, start)
        separator = ""
        if fields:
            last_end = list(fields.values())[-1][1]
            if source[last_end] != ",":
                if last_end == closing - 1:
                    separator = ","
                else:
                    insertions.append((last_end, ","))
        prefix = separator + "\n" + "\n".join(
            f"        {json.dumps(category)}: {json.dumps(item_id)},"
            for category, item_id in additions.items()
        ) + "\n      "
        insertions.append((closing - 1, prefix))
    for offset, text in sorted(insertions, reverse=True):
        source = source[:offset] + text + source[offset:]
    return source


def update_catalog_items(
    catalog_path: Path,
    new_items: list[CatalogItemEntry],
    categories: list[dict],
    config: dict,
    outfit_specs: list[tuple[str, dict[str, str]]],
    write: bool = True,
    explicit_outfit_ids: set[str] | None = None,
) -> str:
    """Validate and optionally apply catalog additions while preserving existing source."""
    catalog_text = migrate_legacy_hair_positions(_read_catalog(catalog_path))
    items_array, outfits_array = _catalog_arrays(catalog_text)

    category_order = [category["id"] for category in categories]
    category_index = {category_id: index for index, category_id in enumerate(category_order)}

    existing_items = _parse_existing_items(catalog_text, items_array)
    known_items = {item.id: item.category for item in existing_items}
    if len(known_items) != len(existing_items):
        raise RuntimeError(
            "sprite-catalog.ts contains duplicate global item IDs; choose unique item IDs "
            "before importing."
        )
    if any(item.category not in category_index for item in existing_items):
        unknown = next(item for item in existing_items if item.category not in category_index)
        raise RuntimeError(
            f'Catalog item "{unknown.id}" uses unknown category "{unknown.category}".'
        )
    for item in new_items:
        if item.id in known_items:
            raise RuntimeError(
                f'Catalog item "{item.id}" already exists in sprite-catalog.ts; choose a '
                "different item ID rather than reusing or overwriting it."
            )
        if item.category not in category_index:
            raise RuntimeError(f'Unknown catalog category "{item.category}" for item "{item.id}".')
        known_items[item.id] = item.category

    new_outfits, updates = _new_catalog_outfits(
        catalog_text, outfits_array, outfit_specs, categories, config, known_items,
        explicit_outfit_ids or set(),
    )
    updated_text = _insert_catalog_items(
        catalog_text, items_array, new_items, category_index
    )
    updated_text = _insert_outfit_selections(updated_text, updates)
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


class ImportPublicationError(RuntimeError):
    """Report a failed publication and preserve recovery files if rollback was incomplete."""

    def __init__(self, message: str, recovery_path: Path | None = None):
        super().__init__(message)
        self.recovery_path = recovery_path


def _file_digest(path: Path) -> str:
    """Return a streaming SHA-256 digest for comparing transaction files."""
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for block in iter(lambda: file_handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _casefold_path(directory: Path, name: str) -> Path | None:
    """Find a same-name path without relying on the host filesystem's case rules."""
    if not directory.is_dir():
        return None
    expected = name.casefold()
    return next(
        (path for path in directory.iterdir() if path.name.casefold() == expected),
        None,
    )


def _publish_new_file(staged: Path, target: Path) -> None:
    """Publish a staged file atomically without replacing an existing path."""
    os.link(staged, target)


def _make_parent_directories(path: Path, created: list[Path]) -> None:
    """Create missing parent directories and record them for transaction rollback."""
    missing = []
    parent = path.parent
    while not parent.exists():
        missing.append(parent)
        parent = parent.parent
    for directory in reversed(missing):
        directory.mkdir()
        created.append(directory)


def _publish_transaction(
    staged_files: list[tuple[Path, Path]],
    replacements: list[tuple[Path, Path, str]],
    staging_root: Path,
) -> None:
    """Publish staged outputs and restore them if any publication step fails."""
    created_files: list[tuple[Path, str]] = []
    replaced_files: list[tuple[Path, Path, str]] = []
    created_directories: list[Path] = []
    backup_directory = staging_root / "backups"
    try:
        for staged, target in staged_files:
            _make_parent_directories(target, created_directories)
            digest = _file_digest(staged)
            _publish_new_file(staged, target)
            created_files.append((target, digest))

        backup_directory.mkdir(exist_ok=True)
        for index, (staged, target, original_digest) in enumerate(replacements):
            current_digest = _file_digest(target)
            if current_digest != original_digest:
                raise RuntimeError(
                    f"{target} changed after preflight; no replacement was made."
                )
            backup = backup_directory / f"{index}-{target.name}"
            shutil.copy2(target, backup)
            staged_digest = _file_digest(staged)
            os.replace(staged, target)
            replaced_files.append((target, backup, staged_digest))
    except Exception as error:
        rollback_problems = []
        for target, backup, published_digest in reversed(replaced_files):
            try:
                if _file_digest(target) != published_digest:
                    rollback_problems.append(
                        f"{target} changed after publication; original kept at {backup}"
                    )
                else:
                    os.replace(backup, target)
            except OSError as rollback_error:
                rollback_problems.append(f"{target}: {rollback_error}; original at {backup}")
        for target, published_digest in reversed(created_files):
            try:
                if _file_digest(target) != published_digest:
                    rollback_problems.append(
                        f"{target} changed after publication; left untouched"
                    )
                else:
                    target.unlink()
            except OSError as rollback_error:
                rollback_problems.append(f"{target}: {rollback_error}")
        for directory in reversed(created_directories):
            try:
                directory.rmdir()
            except OSError:
                pass
        if rollback_problems:
            recovery_file = staging_root / "RECOVERY.txt"
            try:
                recovery_file.write_text(
                    "The import publication failed and rollback was incomplete.\n"
                    "Do not delete this directory until the listed files are reviewed.\n"
                    + "\n".join(f"- {problem}" for problem in rollback_problems)
                    + "\n",
                    encoding="utf-8",
                )
            except OSError as recovery_error:
                rollback_problems.append(f"Could not write recovery instructions: {recovery_error}")
            raise ImportPublicationError(
                f"Import publication failed: {error}\n"
                "Rollback was incomplete; preserve the recovery directory and follow its "
                f"instructions: {staging_root}\n"
                + "\n".join(f"- {problem}" for problem in rollback_problems),
                recovery_path=staging_root,
            ) from error
        raise ImportPublicationError(
            f"Import publication failed and all published changes were rolled back: {error}"
        ) from error


def _item_label(item_id: str) -> str:
    words = re.sub(r"(?<=[a-z])(?=\d)", " ", item_id)
    return words.replace("-", " ").replace("_", " ").title()


def _read_ownership_state():
    """Verify replacement ownership before extending it with incremental assets."""
    state_path = checked_path(ROOT, "src/data/project-import-state.json")
    if not state_path.exists():
        return None, None
    state_digest = _file_digest(state_path)
    spec = importlib.util.spec_from_file_location(
        "_incremental_project_import", Path(__file__).with_name("import-project.py")
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the project ownership verifier.")
    project_import = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(project_import)
    project_import._check_pending_recovery(ROOT)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or state.get("version") != 1
            or not isinstance(state.get("assets"), dict)):
        raise RuntimeError(f"{state_path}: invalid ownership state; restore its backup.")
    owned = state["assets"]
    for relative, expected in owned.items():
        if not isinstance(relative, str):
            raise RuntimeError(f"{state_path}: invalid ownership path.")
        project_import._check_asset_scope(relative)
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise RuntimeError(f"{state_path}: invalid ownership hash for {relative}.")
        if digest(checked_path(ROOT, relative)) != expected:
            raise RuntimeError(f"{relative}: workflow-owned artwork changed externally; restore it before importing.")
    _, _, _, _, active_assets, _, _, _ = project_import._read_previous_state(ROOT)
    if not set(active_assets).issubset(owned):
        raise RuntimeError(
            "Active assets differ from recorded workflow ownership; restore the pre-incremental "
            "project backup and reimport the saved artwork before continuing."
        )
    baseline = snapshot(ROOT, list(owned) + [
        "src/data/project-import-state.json",
        "src/data/project-config.json",
        "src/data/sprite-catalog.ts",
        "src/data/sprite-manifest.ts",
    ])
    if baseline["src/data/project-import-state.json"] != state_digest or any(
        baseline[path] != expected for path, expected in owned.items()
    ):
        raise RuntimeError("Ownership state or artwork changed during preflight; retry the import.")
    return state, baseline


def _is_within_root(path: Path) -> bool:
    """Return whether a path belongs to the configured project root."""
    try:
        path.resolve().relative_to(ROOT.resolve())
        return True
    except ValueError:
        return False


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--update-catalog",
        action="store_true",
        help="Update the catalog and infer numbered presets (automatic for project-root .tmp).",
    )
    parser.add_argument(
        "--outfit",
        action="append",
        default=[],
        metavar="ID:CATEGORY=ITEM,...",
        help="Add explicit selections to a numbered preset or create a standalone preset; implies --update-catalog.",
    )
    args = parser.parse_args()

    staging_root = None
    keep_staging = False
    try:
        original_config_digest = _file_digest(PROJECT_CONFIG_PATH)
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
                    "are duplicates after numeric ID normalization; keep one mapping or choose "
                    "a different ID."
                )
            explicit_ids[normalized_id] = outfit_id

        if not args.source.is_dir():
            raise RuntimeError(f"Source folder does not exist: {args.source}")
        temporary_source = args.source.absolute() == (ROOT / ".tmp").absolute()
        if temporary_source and args.source.is_symlink():
            raise RuntimeError(f"{args.source}: .tmp must not be a symbolic link.")
        source_files = sorted(
            (
                path for path in args.source.iterdir()
                if path.is_file() and path.suffix.casefold() == ".png"
            ),
            key=lambda path: (path.name.casefold(), path.name),
        )
        if not source_files:
            raise RuntimeError(f"No PNG files found in {args.source}")
        if temporary_source:
            for source_path in source_files:
                checked_path(ROOT, f".tmp/{source_path.name}")

        update_catalog = temporary_source or args.update_catalog or bool(outfit_specs)
        catalog_text = _read_catalog(CATALOG_PATH)
        items_array, outfits_array = _catalog_arrays(catalog_text)
        existing_items = _parse_existing_items(catalog_text, items_array)
        known_items = {item.id: item.category for item in existing_items}
        if len(known_items) != len(existing_items):
            raise RuntimeError("sprite-catalog.ts contains duplicate global item IDs.")
        _parse_existing_outfit_ids(catalog_text, outfits_array)
        scene_arrays = _scene_arrays(catalog_text)
        scene_ids = {
            _record_string_field(catalog_text, record, "id").casefold()
            for array in scene_arrays.values() for record in array.records
        }
        original_catalog_digest = _file_digest(CATALOG_PATH)
        original_manifest_digest = _file_digest(MANIFEST_PATH) if not args.dry_run else None
        ownership, ownership_baseline = None, None
        if (
            not args.dry_run
            and all(
                _is_within_root(path)
                for path in (
                    PROJECT_CONFIG_PATH,
                    CATALOG_PATH,
                    MANIFEST_PATH,
                    SPRITES_DIR,
                    THUMBNAILS_DIR,
                    OPTIMIZED_DIR,
                )
            )
        ):
            ownership, ownership_baseline = _read_ownership_state()

        plan: list[PlannedImport] = []
        names: dict[str, str] = {}
        dimensions = set()
        document_sizes = {png_size(path) for path in SPRITES_DIR.glob("*.png")}
        errors = []
        for source_path in source_files:
            if temporary_source and source_path.is_symlink():
                errors.append(f"{source_path.name}: symbolic links are not allowed in .tmp.")
                continue
            scene_match = SCENE_NAME_PATTERN.fullmatch(source_path.name)
            try:
                parsed_name = (
                    ("bases" if scene_match.group(1) == "body" else "backgrounds",
                     source_path.stem, None)
                    if scene_match else _parse_import_name(source_path.name, config)
                )
            except RuntimeError as error:
                errors.append(str(error))
                continue
            if not parsed_name:
                errors.append(
                    f"Invalid import name {source_path.name}; use "
                    "<prefix>_<category><number>.png, <category-id>__<item-id>.png, "
                    "a configured historical alias ending in digits, or "
                    "body[digits].png / background[digits].png."
                )
                continue
            category, item_id, outfit_number = parsed_name
            if not scene_match and category not in category_ids:
                errors.append(
                    f'Unknown project category "{category}" in {source_path.name}; '
                    "declare it in project-config.json."
                )
                continue
            if scene_match and category not in scene_arrays:
                errors.append(f'Catalog must contain a "{category}" array for scene imports.')
                continue
            target = SPRITES_DIR / f"{item_id}.png"
            item_key = item_id.casefold()
            if item_key in names:
                errors.append(
                    f'Several imports map to item ID "{item_id}" '
                    f'(including {names[item_key]} and {source_path.name}).'
                )
                continue
            names[item_key] = source_path.name
            existing_source = _casefold_path(SPRITES_DIR, target.name)
            if existing_source:
                errors.append(
                    f'Source path collision for {source_path.name}: "{existing_source.name}" '
                    "already exists (case-insensitive). Choose a different item ID."
                )
                continue
            optimized_name = f"{item_id}.webp"
            optimized_target = OPTIMIZED_DIR / optimized_name
            existing_optimized = _casefold_path(OPTIMIZED_DIR, optimized_name)
            if existing_optimized:
                errors.append(
                    f'Optimized output collision for {source_path.name}: '
                    f'"{existing_optimized.name}" already exists (case-insensitive).'
                )
                continue
            if item_key in {existing_id.casefold() for existing_id in known_items} | scene_ids:
                errors.append(
                    f'Catalog item "{item_id}" already exists; choose a different item ID.'
                )
                continue
            thumbnail_name = f"{item_id}.png"
            existing_thumbnail = (
                _casefold_path(THUMBNAILS_DIR, thumbnail_name) if not scene_match else None
            )
            if existing_thumbnail:
                errors.append(
                    f'Thumbnail output collision for {source_path.name}: '
                    f'"{existing_thumbnail.name}" already exists (case-insensitive); choose a '
                    "different item ID."
                )
                continue
            try:
                size, crop = inspect_png_artwork(source_path)
                dimensions.add(size)
            except (RuntimeError, ValueError) as error:
                errors.append(str(error))
                continue
            plan.append(
                PlannedImport(
                    source=source_path,
                    target=target,
                    category=category,
                    item_id=item_id,
                    crop=crop,
                    outfit_number=outfit_number,
                    source_digest=_file_digest(source_path),
                )
            )

        if len(dimensions) > 1:
            errors.append(f"Imported PNGs have inconsistent canvas sizes: {sorted(dimensions)}.")
        if document_sizes and dimensions and dimensions != document_sizes:
            errors.append(
                f"Imported canvas size {sorted(dimensions)} does not match project assets "
                f"{sorted(document_sizes)}."
            )
        if errors:
            raise RuntimeError("\n".join(errors))

        manifest = None
        manifest_size = None
        if not args.dry_run:
            manifest = load_manifest(MANIFEST_PATH)
            if not isinstance(manifest, dict) or not isinstance(manifest.get("sprites"), dict):
                raise RuntimeError(
                    f"{MANIFEST_PATH}: generated sprite manifest is missing or cannot be read safely."
                )
            manifest_document = manifest.get("document")
            if not isinstance(manifest_document, dict) or any(
                not isinstance(manifest_document.get(dimension), int)
                or isinstance(manifest_document.get(dimension), bool)
                or manifest_document[dimension] < 1
                for dimension in ("width", "height")
            ):
                raise RuntimeError(f"{MANIFEST_PATH}: document dimensions are invalid.")
            if any(
                not isinstance(entry, dict)
                or not isinstance(entry.get("file"), str)
                or not isinstance(entry.get("sourceHash"), str)
                for entry in manifest["sprites"].values()
            ):
                raise RuntimeError(f"{MANIFEST_PATH}: sprite entries are invalid.")
            manifest_size = (manifest_document["width"], manifest_document["height"])
            if dimensions and dimensions != {manifest_size}:
                errors.append(
                    f"Imported canvas size {sorted(dimensions)} does not match manifest document "
                    f"{manifest_size}."
                )
            for imported in plan:
                source_key = f"assets/sprites/{imported.item_id}.png"
                manifest_source_collision = next(
                    (
                        key
                        for key in manifest["sprites"]
                        if key.casefold() == source_key.casefold()
                    ),
                    None,
                )
                if manifest_source_collision:
                    errors.append(
                        f'Source path for {imported.source.name} is already referenced by manifest '
                        f'entry "{manifest_source_collision}"; choose a different item ID.'
                    )
                    continue
                optimized_name = f"{imported.item_id}.webp"
                manifest_collision = next(
                    (
                        key
                        for key, entry in manifest["sprites"].items()
                        if isinstance(entry, dict)
                        and isinstance(entry.get("file"), str)
                        and entry["file"].casefold() == f"images/optimized/{optimized_name}".casefold()
                    ),
                    None,
                )
                if manifest_collision:
                    errors.append(
                        f'Optimized output for {imported.source.name} is already referenced by '
                        f'manifest entry "{manifest_collision}"; choose a different item ID.'
                    )
            if errors:
                raise RuntimeError("\n".join(errors))

        new_catalog_items = []
        wearable_plan = [imported for imported in plan
                         if not SCENE_NAME_PATTERN.fullmatch(imported.source.name)]
        scene_plan = [imported for imported in plan if SCENE_NAME_PATTERN.fullmatch(imported.source.name)]
        for imported in wearable_plan:
            entry = CatalogItemEntry(
                id=imported.item_id,
                category=imported.category,
                label=_item_label(imported.item_id),
                source=f"assets/sprites/{imported.target.name}",
                thumbnail_source=f"images/thumbnails/{imported.item_id}.png",
                thumbnail=imported.crop,
            )
            new_catalog_items.append(entry)

        planned_outfits = []
        created_groups = []
        skipped_groups = []
        updated_catalog = None
        if update_catalog:
            all_known_items = dict(known_items)
            for entry in new_catalog_items:
                if entry.id in all_known_items:
                    raise RuntimeError(f'Catalog item "{entry.id}" already exists.')
                all_known_items[entry.id] = entry.category
            planned_outfits, created_groups, skipped_groups = _numbered_outfit_specs(
                wearable_plan, outfit_specs, config, all_known_items,
                {
                    _normalize_outfit_id(_record_string_field(catalog_text, record, "id")):
                    _read_outfit_items(catalog_text, record)
                    for record in outfits_array.records
                    if _normalize_outfit_id(_record_string_field(catalog_text, record, "id")) in explicit_ids
                },
            )
            updated_catalog = update_catalog_items(
                CATALOG_PATH,
                new_catalog_items,
                categories,
                config,
                planned_outfits,
                write=False,
                explicit_outfit_ids=set(explicit_ids),
            )
            for collection in ("backgrounds", "bases"):
                additions = [_format_scene_item(item) for item in scene_plan
                             if item.category == collection]
                if additions:
                    updated_catalog = _append_array_records(
                        updated_catalog, _scene_arrays(updated_catalog)[collection], additions
                    )

        for imported, entry in zip(wearable_plan, new_catalog_items):
            print(f"{imported.source.name} -> assets/sprites/{imported.target.name}")
            print(_format_catalog_item(entry) + ",")
            print(f"  thumbnail -> public/images/thumbnails/{entry.id}.png")
            print(f"  optimized -> public/images/optimized/{entry.id}.webp")
        for imported in scene_plan:
            print(f"{imported.source.name} -> assets/sprites/{imported.target.name}")
            print(f"  catalog collection -> {imported.category}")
            print(_format_scene_item(imported) + ",")
            print(f"  optimized -> public/images/optimized/{imported.item_id}.webp")
        for outfit_id, outfit_items in planned_outfits:
            print(f"  preset -> {outfit_id}: {outfit_items}")
        for number in created_groups:
            print(f"  numbered group -> preset {number}")
        for number in skipped_groups:
            print(f'  skipped numbered group {number}: no newly imported trigger category')

        if args.dry_run:
            print("Dry run: no files changed.")
            return 0

        staging_root = Path(tempfile.mkdtemp(prefix=".prepare-sprites-", dir=ROOT))
        staged_sprites = staging_root / "sprites"
        staged_thumbnails = staging_root / "thumbnails"
        staged_optimized = staging_root / "optimized"
        staged_sprites.mkdir()
        staged_thumbnails.mkdir()
        staged_optimized.mkdir()
        staged_sources = []
        staged_files = []
        for imported in plan:
            staged_source = staged_sprites / imported.target.name
            shutil.copy2(imported.source, staged_source)
            staged_size, staged_crop = inspect_png_artwork(staged_source)
            if staged_size != manifest_size or staged_crop != imported.crop:
                raise RuntimeError(
                    f"{imported.source.name} changed after preflight; run the dry run again."
                )
            if imported.source_digest and _file_digest(staged_source) != imported.source_digest:
                raise RuntimeError(
                    f"{imported.source.name} changed after preflight; run the dry run again."
                )
            staged_sources.append((staged_source, imported.item_id))
            staged_files.append((staged_source, imported.target))
            if not SCENE_NAME_PATTERN.fullmatch(imported.source.name):
                staged_thumbnail = write_thumbnail(
                    staged_source, imported.item_id, imported.crop, staged_thumbnails
                )
                staged_files.append((staged_thumbnail, THUMBNAILS_DIR / staged_thumbnail.name))

        updated_manifest = stage_new_sprites(
            staged_sources, staged_optimized, MANIFEST_PATH
        )
        staged_manifest = staging_root / "sprite-manifest.ts"
        write_manifest(updated_manifest, staged_manifest, staged_optimized)
        staged_files.extend(
            (staged_optimized / f"{imported.item_id}.webp", OPTIMIZED_DIR / f"{imported.item_id}.webp")
            for imported in plan
        )
        replacements = []
        if updated_catalog is not None:
            staged_catalog = staging_root / "sprite-catalog.ts"
            _write_catalog(staged_catalog, updated_catalog)
            replacements.append(
                (staged_catalog, CATALOG_PATH, original_catalog_digest)
            )
        replacements.append((staged_manifest, MANIFEST_PATH, original_manifest_digest))
        if ownership is not None:
            verify_snapshot(ROOT, ownership_baseline)
            if _file_digest(PROJECT_CONFIG_PATH) != original_config_digest:
                raise RuntimeError("Project configuration changed during import; retry the import.")
            for staged, target in staged_files:
                relative = target.relative_to(ROOT).as_posix()
                ownership["assets"][relative] = _file_digest(staged)
            staged_state = staging_root / "project-import-state.json"
            staged_state.write_text(json.dumps(ownership, indent=2) + "\n", encoding="utf-8")
            state_path = ROOT / "src" / "data" / "project-import-state.json"
            replacements.append((
                staged_state, state_path,
                ownership_baseline["src/data/project-import-state.json"],
            ))

        try:
            _publish_transaction(staged_files, replacements, staging_root)
        except ImportPublicationError as error:
            keep_staging = error.recovery_path is not None
            raise
        if temporary_source:
            try:
                clear_imported_inputs(ROOT, {
                    f".tmp/{imported.source.name}": imported.source_digest
                    for imported in plan
                })
            except (OSError, RuntimeError) as error:
                raise RuntimeError(
                    f"Import completed, but .tmp cleanup failed: {error}. "
                    "Do not repeat the import; inspect and remove remaining files manually."
                ) from error
            print("\nImport completed. Imported PNGs removed from .tmp.")
        else:
            print("\nImport completed. Source PNGs remain unchanged in the staging folder.")
        if updated_catalog is not None:
            print("Catalog updated: src/data/sprite-catalog.ts")
        return 0
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        if staging_root is not None and not keep_staging:
            try:
                shutil.rmtree(staging_root)
            except OSError as error:
                print(
                    f"Could not remove temporary import staging directory "
                    f"{staging_root}: {error}",
                    file=sys.stderr,
                )


def main():
    """Serialize incremental publication with full replacement."""
    if "--dry-run" in sys.argv[1:]:
        return _main()
    lock = checked_path(ROOT, ".import-project.lock")
    try:
        handle = lock.open("xb")
    except FileExistsError:
        print(f"{lock} exists. Stop other imports and inspect pending recovery.", file=sys.stderr)
        return 1
    try:
        with handle:
            return _main()
    finally:
        lock.unlink()


if __name__ == "__main__":
    sys.exit(main())
