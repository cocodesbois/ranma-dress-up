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
ITEMS_SECTION_PATTERN = re.compile(
    r"items:\s*\[(?P<body>[\s\S]*?)\],\s*outfits:",
    re.MULTILINE,
)
OUTFITS_SECTION_PATTERN = re.compile(
    r"outfits:\s*\[(?P<body>[\s\S]*?)\],",
    re.MULTILINE,
)
ITEM_BLOCK_PATTERN = re.compile(
    r"\{[\s\S]*?placement:\s*sharedSpritePlacement\s*,?\s*\},?", re.MULTILINE
)
ID_PATTERN = re.compile(r'id:\s*"([^"]+)"')
CATEGORY_PATTERN = re.compile(r'category:\s*"([^"]+)"')
ITEM_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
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


def _normalize_block(block: str) -> str:
    lines = [line.rstrip() for line in block.strip().splitlines()]
    if lines and lines[-1].endswith(","):
        lines[-1] = lines[-1][:-1]
    return "\n".join(f"    {line.lstrip()}" for line in lines)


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


def _parse_existing_items(items_body: str) -> list[ExistingCatalogItem]:
    parsed: list[ExistingCatalogItem] = []
    for block_match in ITEM_BLOCK_PATTERN.finditer(items_body):
        block = block_match.group(0)
        id_match = ID_PATTERN.search(block)
        category_match = CATEGORY_PATTERN.search(block)
        if not id_match or not category_match:
            continue
        parsed.append(
            ExistingCatalogItem(
                id=id_match.group(1),
                category=category_match.group(1),
                block=_normalize_block(block),
            )
        )
    return parsed


def _format_catalog_outfit(outfit_id: str, items: dict[str, str]) -> str:
    item_lines = ",\n".join(
        f'        {category}: "{item_id}"' for category, item_id in items.items()
    )
    label = f"Outfit {int(outfit_id):02d}" if outfit_id.isdigit() else f"Outfit {outfit_id}"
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
    try:
        outfit_id, selections = spec.split(":", 1)
    except ValueError as error:
        raise RuntimeError(f'Invalid --outfit "{spec}": expected ID:CATEGORY=ITEM,...') from error
    if not ITEM_ID_PATTERN.fullmatch(outfit_id):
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
    outfit_specs: list[tuple[str, dict[str, str]]],
    categories: list[dict],
    config: dict,
    known_items: dict[str, str],
) -> list[tuple[str, str]]:
    outfits_match = OUTFITS_SECTION_PATTERN.search(catalog_text)
    if not outfits_match:
        raise RuntimeError("Could not find the outfits section in sprite-catalog.ts.")
    existing_ids = set(ID_PATTERN.findall(outfits_match.group("body")))
    new_outfits = []
    category_ids = {category["id"] for category in categories}
    for outfit_id, outfit_items in outfit_specs:
        if outfit_id in existing_ids:
            raise RuntimeError(f'Outfit "{outfit_id}" already exists in sprite-catalog.ts.')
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
        existing_ids.add(outfit_id)
    return new_outfits


def update_catalog_items(
    catalog_path: Path,
    new_items: list[CatalogItemEntry],
    categories: list[dict],
    config: dict,
    outfit_specs: list[tuple[str, dict[str, str]]],
    write: bool = True,
) -> str:
    catalog_text = catalog_path.read_text(encoding="utf-8")
    items_section_match = ITEMS_SECTION_PATTERN.search(catalog_text)
    if not items_section_match:
        raise RuntimeError("Could not find the items section in sprite-catalog.ts.")

    category_order = [category["id"] for category in categories]
    category_index = {category_id: index for index, category_id in enumerate(category_order)}

    existing_items = _parse_existing_items(items_section_match.group("body"))
    known_items = {item.id: item.category for item in existing_items}
    for item in new_items:
        if item.id in known_items:
            raise RuntimeError(f'Catalog item "{item.id}" already exists in sprite-catalog.ts.')
        if item.category not in category_index:
            raise RuntimeError(f'Unknown catalog category "{item.category}" for item "{item.id}".')
        known_items[item.id] = item.category

    new_outfits = _new_catalog_outfits(
        catalog_text, outfit_specs, categories, config, known_items
    )
    merged = existing_items + [
        ExistingCatalogItem(
            id=item.id,
            category=item.category,
            block=_format_catalog_item(item),
        )
        for item in new_items
    ]
    merged.sort(key=lambda item: (category_index.get(item.category, len(category_index)), item.id))

    items_body = "\n" + ",\n".join(item.block for item in merged) + "\n  "
    updated_text = (
        catalog_text[: items_section_match.start("body")]
        + items_body
        + catalog_text[items_section_match.end("body") :]
    )
    if new_outfits:
        outfits_section_match = OUTFITS_SECTION_PATTERN.search(updated_text)
        if not outfits_section_match:
            raise RuntimeError("Could not find the outfits section in sprite-catalog.ts.")
        existing_outfits = outfits_section_match.group("body").rstrip()
        appended_outfits = ",\n".join(outfit for _, outfit in new_outfits)
        outfits_body = (
            existing_outfits
            + (",\n" if existing_outfits else "\n")
            + appended_outfits
            + "\n  "
        )
        updated_text = (
            updated_text[: outfits_section_match.start("body")]
            + outfits_body
            + updated_text[outfits_section_match.end("body") :]
        )
    if write:
        catalog_path.write_text(updated_text, encoding="utf-8")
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
        if len({outfit_id for outfit_id, _ in outfit_specs}) != len(outfit_specs):
            raise RuntimeError("Each --outfit ID must be unique.")

        if not args.source.is_dir():
            raise RuntimeError(f"Source folder does not exist: {args.source}")
        source_files = sorted(args.source.glob("*.png"))
        if not source_files:
            raise RuntimeError(f"No PNG files found in {args.source}")

        update_catalog = args.update_catalog or bool(outfit_specs)
        catalog_text = CATALOG_PATH.read_text(encoding="utf-8")
        items_section_match = ITEMS_SECTION_PATTERN.search(catalog_text)
        if not items_section_match:
            raise RuntimeError("Could not find the items section in sprite-catalog.ts.")
        existing_items = _parse_existing_items(items_section_match.group("body"))
        known_items = {item.id: item.category for item in existing_items}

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
            CATALOG_PATH.write_text(updated_catalog, encoding="utf-8")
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
