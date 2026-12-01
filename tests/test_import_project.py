import contextlib
import importlib.util
import json
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

SPEC = importlib.util.spec_from_file_location(
    "import_project", SCRIPTS / "import-project.py"
)
IMPORT_PROJECT = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = IMPORT_PROJECT
THUMBNAILS_SPEC = importlib.util.spec_from_file_location(
    "_import_project_thumbnail_utils", SCRIPTS / "thumbnail_utils.py"
)
THUMBNAILS_MODULE = importlib.util.module_from_spec(THUMBNAILS_SPEC)
THUMBNAILS_SPEC.loader.exec_module(THUMBNAILS_MODULE)
previous_thumbnail_utils = sys.modules.get("thumbnail_utils")
sys.modules["thumbnail_utils"] = THUMBNAILS_MODULE
try:
    SPEC.loader.exec_module(IMPORT_PROJECT)
finally:
    if previous_thumbnail_utils is None:
        sys.modules.pop("thumbnail_utils", None)
    else:
        sys.modules["thumbnail_utils"] = previous_thumbnail_utils


def write_png(path, size=(20, 30), transparent=False):
    """Write a small valid RGBA PNG for planner tests."""
    path.parent.mkdir(parents=True, exist_ok=True)
    color = (0, 0, 0, 0) if transparent else (255, 0, 0, 255)
    Image.new("RGBA", size, color).save(path)


def create_project(root):
    """Create the minimum valid project data needed for a replacement plan."""
    data = root / "src" / "data"
    data.mkdir(parents=True)
    (data / "project-config.json").write_text(
        json.dumps(
            {
                "identity": {
                    "id": "sample-project",
                    "name": "Sample Project",
                    "basePath": "./",
                },
                "defaults": {
                    "preferredPresetId": "001",
                    "initialCategory": "sample",
                },
                "composition": {
                    "layers": [
                        {"type": "base"},
                        {"type": "category", "category": "sample"},
                    ],
                    "shadow": {"x": 1, "y": 2, "radiusX": 3, "radiusY": 4, "fillStyle": "black"},
                },
                "categories": [{"id": "sample", "label": "Sample"}],
                "requiredCategories": ["sample"],
                "requiredCategoryGroups": [],
                "incompatibleCategories": [],
                "numberedImport": {
                    "filenameAliases": [{"alias": "sample", "category": "sample", "itemPrefix": "sample"}],
                    "triggerCategories": ["sample"],
                    "defaults": {"sample": "sample001"},
                },
            }
        ),
        encoding="utf-8",
    )
    (data / "sprite-catalog.ts").write_text(
        """const sharedSpritePlacement = { x: 0, y: 0, scale: 1, regX: 0, regY: 0 };
const catalog: Catalog = {
  items: [
    {
      id: "sample001",
      category: "sample",
      label: "Sample 001",
      source: "assets/sprites/sample001.png",
      thumbnailSource: "images/thumbnails/sample001.png",
      thumbnail: { x: 0, y: 0, width: 10, height: 10 },
      placement: sharedSpritePlacement
    }
  ],
  outfits: [{ id: "001", label: "Old sample", items: { sample: "sample001" } }]
};""",
        encoding="utf-8",
    )
    (data / "sprite-manifest.ts").write_text(
        """const spriteManifest = {
  "version": 1,
  "document": {"width": 100, "height": 100},
  "settings": {"scale": 0.5, "quality": 85, "lossless": false},
  "sprites": {
    "assets/sprites/body.png": {"file": "images/optimized/body.webp", "sourceHash": "old"},
    "assets/sprites/background.png": {"file": "images/optimized/background.webp", "sourceHash": "old"},
    "assets/sprites/sample001.png": {"file": "images/optimized/sample001.webp", "sourceHash": "old"}
  }
};
export default spriteManifest;
""",
        encoding="utf-8",
    )
    incoming = root / ".tmp"
    incoming.mkdir()
    write_png(incoming / "body.png")
    write_png(incoming / "background.png")
    return incoming


class ImportProjectTests(unittest.TestCase):
    def test_discovers_categories_prefixes_and_normalized_presets_read_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top1.png")
            write_png(incoming / "outer_v2_cape001.png")
            before = {
                path.relative_to(root): path.read_bytes()
                for path in root.rglob("*")
                if path.is_file()
            }

            plan = IMPORT_PROJECT.build_plan(root)

            self.assertEqual(
                plan["categories"],
                [{"id": "cape", "label": "Cape"}, {"id": "top", "label": "Top"}],
            )
            self.assertEqual(
                plan["presets"],
                [
                    {
                        "id": "001",
                        "label": "Outfit 001",
                        "items": {
                            "cape": "outer-v2-cape001",
                            "top": "character-top001",
                        },
                    }
                ],
            )
            self.assertEqual(plan["defaults"], {
                "preferredPresetId": "001",
                "initialCategory": "cape",
            })
            self.assertEqual(
                plan["document"],
                {"width": 20, "height": 30},
            )
            self.assertEqual(plan["identity"]["settings"]["id"], "sample-project")
            self.assertTrue(plan["composition"]["userReviewRequired"])
            self.assertIn("assets/sprites/sample001.png", plan["removed"]["assetFiles"])
            self.assertIn(
                "public/images/optimized/sample001.webp",
                plan["removed"]["assetFiles"],
            )
            self.assertIn("public/images/thumbnails/sample001.png", plan["removed"]["assetFiles"])
            self.assertEqual(
                {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()},
                before,
            )

    def test_body_and_background_only_produce_empty_wardrobe(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)

            plan = IMPORT_PROJECT.build_plan(root)

            self.assertEqual(plan["categories"], [])
            self.assertEqual(plan["items"], [])
            self.assertEqual(plan["presets"], [])
            self.assertEqual(
                plan["defaults"],
                {"preferredPresetId": None, "initialCategory": None},
            )
            self.assertEqual(plan["projectConfig"]["requiredCategories"], [])
            self.assertEqual(plan["projectConfig"]["requiredCategoryGroups"], [])
            self.assertEqual(plan["projectConfig"]["numberedImport"]["filenameAliases"], [])
            self.assertNotIn("shadow", plan["projectConfig"]["composition"])

    def test_duplicate_category_in_normalized_preset_has_actionable_diagnostic(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top1.png")
            write_png(incoming / "other_top001.png")

            with self.assertRaisesRegex(
                RuntimeError,
                r"other_top001\.png: preset 001 already contains category \"top\"",
            ):
                IMPORT_PROJECT.build_plan(root)

    def test_invalid_names_missing_layers_transparency_and_dimensions_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "invalid-name.png")

            with self.assertRaisesRegex(RuntimeError, r"invalid-name\.png: expected"):
                IMPORT_PROJECT.build_plan(root)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            (incoming / "body.png").unlink()
            with self.assertRaisesRegex(RuntimeError, "missing required body.png"):
                IMPORT_PROJECT.build_plan(root)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "background.png", transparent=True)
            with self.assertRaisesRegex(RuntimeError, "fully transparent"):
                IMPORT_PROJECT.build_plan(root)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            (incoming / "body.png").write_bytes(b"not a PNG")
            with self.assertRaisesRegex(RuntimeError, "Invalid artwork body.png"):
                IMPORT_PROJECT.build_plan(root)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png", size=(21, 30))
            with self.assertRaisesRegex(RuntimeError, "inconsistent canvas dimensions"):
                IMPORT_PROJECT.build_plan(root)

    def test_invocation_without_dry_run_does_not_change_anything(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            before = {
                path.relative_to(root): path.read_bytes()
                for path in root.rglob("*")
                if path.is_file()
            }
            output = StringIO()
            errors = StringIO()
            with (
                patch.object(IMPORT_PROJECT, "ROOT", root),
                patch.object(sys, "argv", ["import-project.py"]),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(errors),
            ):
                result = IMPORT_PROJECT.main()

            self.assertNotEqual(result, 0)
            self.assertIn("Apply is not implemented", errors.getvalue())
            self.assertIn("Nothing was changed", errors.getvalue())
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(
                {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()},
                before,
            )

    def test_dry_run_cli_prints_plan_without_creating_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            output = StringIO()
            with (
                patch.object(IMPORT_PROJECT, "ROOT", root),
                patch.object(sys, "argv", ["import-project.py", "--dry-run"]),
                contextlib.redirect_stdout(output),
            ):
                result = IMPORT_PROJECT.main()

            self.assertEqual(result, 0)
            heading, plan_json = output.getvalue().split("\n", 1)
            self.assertEqual(heading, "Read-only project replacement plan:")
            plan = json.loads(plan_json)
            self.assertEqual(plan["mode"], "read-only dry run")
            self.assertEqual(
                plan["generatedFiles"][-1]["to"],
                "src/data/sprite-manifest.ts",
            )
            self.assertFalse((root / "assets" / "sprites" / "body.png").exists())


if __name__ == "__main__":
    unittest.main()
