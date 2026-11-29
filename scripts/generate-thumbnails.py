"""Generate static thumbnail PNG files for all catalog items.

Usage:
  python scripts/generate-thumbnails.py
  python scripts/generate-thumbnails.py --only top001 dress007
  python scripts/generate-thumbnails.py --dry-run
"""

import argparse
import re
import sys
from pathlib import Path

from thumbnail_utils import THUMBNAILS_DIR, inspect_png_artwork, write_thumbnail

ROOT_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT_DIR / "src" / "data" / "sprite-catalog.ts"

ITEMS_SECTION_PATTERN = re.compile(
    r"items:\s*\[(?P<body>[\s\S]*?)\],\s*outfits:",
    re.MULTILINE,
)
ITEM_BLOCK_PATTERN = re.compile(
    r"\{[\s\S]*?placement:\s*sharedSpritePlacement\s*,?\s*\},?", re.MULTILINE
)
ID_PATTERN = re.compile(r'id:\s*"([^"]+)"')
SOURCE_PATTERN = re.compile(r'source:\s*"(assets/sprites/[^"]+)"')
THUMBNAIL_SOURCE_PATTERN = re.compile(r'thumbnailSource:\s*"([^"]+)"')
THUMBNAIL_PATTERN = re.compile(
    r"thumbnail:\s*\{\s*x:\s*(\d+),\s*y:\s*(\d+),\s*width:\s*(\d+),\s*height:\s*(\d+)\s*\}"
)


def parse_catalog_items(catalog_text):
    items_section_match = ITEMS_SECTION_PATTERN.search(catalog_text)
    if not items_section_match:
        return []
    items_section = items_section_match.group("body")

    items = []
    for block_match in ITEM_BLOCK_PATTERN.finditer(items_section):
        block = block_match.group(0)
        id_match = ID_PATTERN.search(block)
        source_match = SOURCE_PATTERN.search(block)
        thumbnail_source_match = THUMBNAIL_SOURCE_PATTERN.search(block)
        thumbnail_match = THUMBNAIL_PATTERN.search(block)
        if not id_match or not source_match or not thumbnail_match:
            continue
        items.append(
            {
                "id": id_match.group(1),
                "source": source_match.group(1),
                "thumbnail_source": (
                    thumbnail_source_match.group(1) if thumbnail_source_match else None
                ),
                "thumbnail": (
                    int(thumbnail_match.group(1)),
                    int(thumbnail_match.group(2)),
                    int(thumbnail_match.group(3)),
                    int(thumbnail_match.group(4)),
                ),
            }
        )
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="*", default=[], help="Generate only specific item IDs")
    parser.add_argument("--dry-run", action="store_true", help="List planned thumbnails without writing files")
    args = parser.parse_args()

    catalog_text = CATALOG_PATH.read_text(encoding="utf-8")
    items = parse_catalog_items(catalog_text)
    if not items:
        print("No catalog items with thumbnail metadata found.", file=sys.stderr)
        sys.exit(1)

    selected_ids = set(args.only)
    selected_items = [item for item in items if not selected_ids or item["id"] in selected_ids]
    generated_ids = {item["id"] for item in selected_items}
    missing_ids = sorted(selected_ids - generated_ids)
    if missing_ids:
        print(f"Unknown item IDs in --only: {', '.join(missing_ids)}", file=sys.stderr)
        sys.exit(1)

    plan = []
    for item in selected_items:
        source_path = ROOT_DIR / item["source"]
        if not source_path.exists():
            print(f"Missing source image: {item['source']}", file=sys.stderr)
            sys.exit(1)
        try:
            (canvas_width, canvas_height), opaque = inspect_png_artwork(source_path)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            sys.exit(1)
        x, y, width, height = item["thumbnail"]
        if x < 0 or y < 0 or width <= 0 or height <= 0 \
                or x + width > canvas_width or y + height > canvas_height:
            print(f'Invalid thumbnail crop for "{item["id"]}": {item["thumbnail"]}', file=sys.stderr)
            sys.exit(1)
        opaque_x, opaque_y, opaque_width, opaque_height = opaque
        if min(x + width, opaque_x + opaque_width) <= max(x, opaque_x) \
                or min(y + height, opaque_y + opaque_height) <= max(y, opaque_y):
            print(f'Thumbnail crop for "{item["id"]}" does not overlap its artwork.', file=sys.stderr)
            sys.exit(1)
        thumbnail_name = (
            Path(item["thumbnail_source"]).stem
            if item["thumbnail_source"]
            else item["id"]
        )
        plan.append((item, source_path, thumbnail_name))

    for item, source_path, thumbnail_name in plan:
        thumbnail_path = THUMBNAILS_DIR / f"{thumbnail_name}.png"
        print(f"{item['id']}: {thumbnail_path.relative_to(ROOT_DIR)}")
        if not args.dry_run:
            write_thumbnail(source_path, thumbnail_name, item["thumbnail"], THUMBNAILS_DIR)

    if args.dry_run:
        print(f"Dry run: {len(plan)} thumbnail(s) planned; no files changed.")
    else:
        print(f"Generated {len(plan)} thumbnail(s).")


if __name__ == "__main__":
    main()
