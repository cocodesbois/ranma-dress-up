import importlib.util
import json
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"


def load_module():
    optimizer = types.ModuleType("sprite_optimize")
    optimizer.optimize_all = Mock()
    optimizer.png_size = Mock(return_value=(100, 80))
    thumbnails = types.ModuleType("thumbnail_utils")
    thumbnails.THUMBNAILS_DIR = Path("thumbnails")
    thumbnails.inspect_png_artwork = Mock(return_value=((100, 80), (4, 8, 20, 30)))
    thumbnails.write_thumbnail = Mock()
    spec = importlib.util.spec_from_file_location(
        "prepare_sprites", SCRIPTS_DIR / "prepare-sprites.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"sprite_optimize": optimizer, "thumbnail_utils": thumbnails}):
        spec.loader.exec_module(module)
    return module, optimizer, thumbnails


def write_project_config(path):
    config = {
        "defaults": {"preferredPresetId": "starter", "initialCategory": "capes"},
        "categories": [
            {"id": "capes", "label": "Capes"},
            {"id": "masks", "label": "Masks"},
        ],
        "requiredCategories": ["masks"],
        "requiredCategoryGroups": [["capes"]],
        "incompatibleCategories": [],
    }
    path.write_text(json.dumps(config), encoding="utf-8")
    return config


class PrepareSpritesTest(unittest.TestCase):
    def test_import_uses_project_category_and_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            original = source / "capes__cape-blue.png"
            original.touch()
            config_path = root / "project-config.json"
            write_project_config(config_path)
            module, optimizer, thumbnails = load_module()
            output = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", root / "sprites"),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "inspect_png_artwork", return_value=((100, 80), (4, 8, 20, 30))),
                patch.object(sys, "argv", ["prepare-sprites.py", str(source), "--dry-run"]),
                redirect_stdout(output),
            ):
                result = module.main()

            snippet = output.getvalue()
            self.assertEqual(result, 0)
            self.assertIn("capes__cape-blue.png -> assets/sprites/cape-blue.png", snippet)
            self.assertIn('category: "capes"', snippet)
            self.assertIn('id: "cape-blue"', snippet)
            self.assertIn("Dry run: no files changed.", snippet)
            self.assertTrue(original.is_file())
            self.assertFalse((root / "sprites").exists())
            optimizer.optimize_all.assert_not_called()
            thumbnails.write_thumbnail.assert_not_called()

    def test_explicit_preset_is_added_without_hair_or_category_assumptions(self):
        catalog_text = """const catalog: Catalog = {
  items: [
    {
      id: "cape-blue",
      category: "capes",
      placement: sharedSpritePlacement
    },
    {
      id: "mask-red",
      category: "masks",
      placement: sharedSpritePlacement
    }
  ],
  outfits: [],
};"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog_path = root / "sprite-catalog.ts"
            catalog_path.write_text(catalog_text, encoding="utf-8")
            config = {
                "categories": [
                    {"id": "capes", "label": "Capes"},
                    {"id": "masks", "label": "Masks"},
                ],
                "requiredCategories": ["masks"],
                "requiredCategoryGroups": [["capes"]],
                "incompatibleCategories": [],
            }
            module, _, _ = load_module()

            updated = module.update_catalog_items(
                catalog_path,
                [],
                config["categories"],
                config,
                [("starter", {"capes": "cape-blue", "masks": "mask-red"})],
                write=False,
            )
            self.assertIn('id: "starter"', updated)
            self.assertIn('capes: "cape-blue"', updated)
            self.assertIn('masks: "mask-red"', updated)
            self.assertNotIn("hair:", updated)
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_text)

            with self.assertRaisesRegex(RuntimeError, 'required category "masks"'):
                module.update_catalog_items(
                    catalog_path,
                    [],
                    config["categories"],
                    config,
                    [("incomplete", {"capes": "cape-blue"})],
                    write=False,
                )

    def test_invalid_filename_and_transparent_artwork_fail_before_modifying(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            invalid = source / "cape-blue.png"
            invalid.touch()
            unknown_category = source / "unknown__other.png"
            unknown_category.touch()
            transparent = source / "capes__cape-blue.png"
            transparent.touch()
            config_path = root / "project-config.json"
            write_project_config(config_path)
            module, optimizer, thumbnails = load_module()
            output = StringIO()
            errors = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", root / "sprites"),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "inspect_png_artwork", side_effect=ValueError(
                    "Invalid artwork capes__cape-blue.png: artwork is fully transparent"
                )),
                patch.object(sys, "argv", ["prepare-sprites.py", str(source)]),
                redirect_stdout(output),
                redirect_stderr(errors),
            ):
                result = module.main()
            self.assertEqual(result, 1)
            self.assertIn("Invalid import name cape-blue.png", errors.getvalue())
            self.assertIn('Unknown project category "unknown"', errors.getvalue())
            self.assertIn("Invalid artwork capes__cape-blue.png", errors.getvalue())
            self.assertTrue(invalid.exists())
            self.assertTrue(unknown_category.exists())
            self.assertTrue(transparent.exists())
            self.assertFalse((root / "sprites").exists())
            optimizer.optimize_all.assert_not_called()
            thumbnails.write_thumbnail.assert_not_called()

    def test_existing_sprite_collision_is_rejected_without_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            imported = source / "capes__cape-blue.png"
            imported.touch()
            sprites = root / "sprites"
            sprites.mkdir()
            existing = sprites / "cape-blue.png"
            existing.write_text("keep", encoding="utf-8")
            config_path = root / "project-config.json"
            write_project_config(config_path)
            module, optimizer, thumbnails = load_module()
            errors = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", sprites),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "inspect_png_artwork", return_value=((100, 80), (1, 1, 10, 10))),
                patch.object(sys, "argv", ["prepare-sprites.py", str(source)]),
                redirect_stderr(errors),
            ):
                result = module.main()
            self.assertEqual(result, 1)
            self.assertIn("Target already exists: cape-blue.png", errors.getvalue())
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep")
            self.assertTrue(imported.exists())
            optimizer.optimize_all.assert_not_called()
            thumbnails.write_thumbnail.assert_not_called()

    def test_inconsistent_canvas_dimensions_are_rejected_before_updates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            (source / "capes__cape-blue.png").touch()
            (source / "masks__mask-red.png").touch()
            config_path = root / "project-config.json"
            write_project_config(config_path)
            module, optimizer, thumbnails = load_module()
            with (
                patch.object(module, "SPRITES_DIR", root / "sprites"),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "inspect_png_artwork", side_effect=[
                    ((100, 80), (1, 1, 10, 10)),
                    ((120, 80), (1, 1, 10, 10)),
                ]),
                patch.object(sys, "argv", ["prepare-sprites.py", str(source)]),
                redirect_stderr(StringIO()),
            ):
                result = module.main()
            self.assertEqual(result, 1)
            self.assertFalse((root / "sprites").exists())
            optimizer.optimize_all.assert_not_called()
            thumbnails.write_thumbnail.assert_not_called()


if __name__ == "__main__":
    unittest.main()
