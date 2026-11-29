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
    def test_numbered_item_update_does_not_infer_a_preset_or_change_dry_run_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            original = source / "capes__cape028.png"
            original.touch()
            config_path = root / "project-config.json"
            write_project_config(config_path)
            catalog_path = root / "sprite-catalog.ts"
            catalog_path.write_text(
                'const catalog: Catalog = { items: [], outfits: [] };',
                encoding="utf-8",
            )
            module, optimizer, thumbnails = load_module()
            catalog_before = catalog_path.read_text(encoding="utf-8")
            output = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", root / "sprites"),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "CATALOG_PATH", catalog_path),
                patch.object(module, "inspect_png_artwork", return_value=((100, 80), (4, 8, 20, 30))),
                patch.object(sys, "argv", [
                    "prepare-sprites.py", str(source), "--dry-run", "--update-catalog"
                ]),
                redirect_stdout(output),
            ):
                result = module.main()

            snippet = output.getvalue()
            self.assertEqual(result, 0)
            self.assertIn("capes__cape028.png -> assets/sprites/cape028.png", snippet)
            self.assertIn('category: "capes"', snippet)
            self.assertIn('id: "cape028"', snippet)
            self.assertNotIn("preset ->", snippet)
            self.assertIn("Dry run: no files changed.", snippet)
            self.assertTrue(original.is_file())
            self.assertFalse((root / "sprites").exists())
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_before)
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

    def test_numeric_and_named_preset_ids_are_supported_without_rewriting_existing_records(self):
        catalog_text = """const catalog: Catalog = {
  // Keep this comment and all custom fields in place.
  items: [
    {
      id: "cape-shared",
      category: "capes",
      customMetadata: { note: "keep, {this}" },
      placement: sharedSpritePlacement
    },
    {
      id: "mask-red",
      category: "masks",
      label: "Custom label",
      placement: sharedSpritePlacement
    }
  ],
  projectExtension: { enabled: true },
  outfits: [
    {
      id: "starter",
      label: "Keep this label",
      customMetadata: ["legacy"],
      items: { capes: "cape-shared", masks: "mask-red" }
    }
  ],
};"""
        with tempfile.TemporaryDirectory() as directory:
            catalog_path = Path(directory) / "sprite-catalog.ts"
            catalog_path.write_text(catalog_text, encoding="utf-8")
            module, _, _ = load_module()
            updated = module.update_catalog_items(
                catalog_path,
                [
                    module.CatalogItemEntry(
                        id="cape-new",
                        category="capes",
                        label="Cape New",
                        source="assets/sprites/cape-new.png",
                        thumbnail_source="images/thumbnails/cape-new.png",
                        thumbnail=(1, 2, 10, 12),
                    )
                ],
                [{"id": "capes"}, {"id": "masks"}],
                {"requiredCategories": ["masks"], "requiredCategoryGroups": [["capes"]]},
                [
                    ("028", {"capes": "cape-new", "masks": "mask-red"}),
                    ("starter-new", {"capes": "cape-shared", "masks": "mask-red"}),
                ],
                write=False,
            )
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_text)

        self.assertIn('customMetadata: { note: "keep, {this}" }', updated)
        self.assertIn('label: "Keep this label"', updated)
        self.assertIn('customMetadata: ["legacy"]', updated)
        self.assertIn("projectExtension: { enabled: true }", updated)
        self.assertIn('id: "028"', updated)
        self.assertIn('label: "Outfit 028"', updated)
        self.assertIn('id: "starter-new"', updated)
        self.assertIn('capes: "cape-shared"', updated)
        self.assertIn('capes: "cape-new"', updated)

    def test_numeric_equivalent_existing_preset_collision_fails_without_writing(self):
        catalog_text = """const catalog: Catalog = {
  items: [
    { id: "cape-blue", category: "capes", placement: sharedSpritePlacement },
    { id: "mask-red", category: "masks", placement: sharedSpritePlacement }
  ],
  outfits: [
    { id: "1", label: "Existing", items: { capes: "cape-blue", masks: "mask-red" } }
  ],
};"""
        with tempfile.TemporaryDirectory() as directory:
            catalog_path = Path(directory) / "sprite-catalog.ts"
            catalog_path.write_text(catalog_text, encoding="utf-8")
            module, _, _ = load_module()

            with self.assertRaisesRegex(RuntimeError, 'conflicts with existing outfit "1"'):
                module.update_catalog_items(
                    catalog_path,
                    [],
                    [{"id": "capes"}, {"id": "masks"}],
                    {"requiredCategories": ["masks"], "requiredCategoryGroups": [["capes"]]},
                    [("001", {"capes": "cape-blue", "masks": "mask-red"})],
                    write=True,
                )

            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_text)

    def test_duplicate_explicit_numeric_ids_are_rejected_after_normalization(self):
        module, _, _ = load_module()
        self.assertEqual(module.parse_outfit_spec("028:capes=cape-blue")[0], "028")
        self.assertEqual(module.parse_outfit_spec("28:capes=cape-blue")[0], "28")
        self.assertEqual(module.parse_outfit_spec("named:capes=cape-blue")[0], "named")
        self.assertEqual(module._normalize_outfit_id("0000"), "000")
        self.assertEqual(module._normalize_outfit_id("9" * 100), "9" * 100)

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "exports"
            source.mkdir()
            config_path = Path(directory) / "project-config.json"
            write_project_config(config_path)
            errors = StringIO()
            with (
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(sys, "argv", [
                    "prepare-sprites.py", str(source),
                    "--outfit", "28:capes=cape-blue",
                    "--outfit", "028:capes=cape-blue",
                ]),
                redirect_stderr(errors),
            ):
                result = module.main()

            self.assertEqual(result, 1)
            self.assertIn("duplicates after numeric ID normalization", errors.getvalue())

    def test_catalog_records_that_cannot_be_parsed_fail_closed(self):
        catalog_text = """const catalog: Catalog = {
  items: [
    { id: "cape-blue", category: "capes", placement: sharedSpritePlacement },
    existingItemFactory()
  ],
  outfits: [],
};"""
        with tempfile.TemporaryDirectory() as directory:
            catalog_path = Path(directory) / "sprite-catalog.ts"
            catalog_path.write_text(catalog_text, encoding="utf-8")
            module, _, _ = load_module()

            with self.assertRaisesRegex(RuntimeError, "array entries must be object records"):
                module.update_catalog_items(
                    catalog_path, [], [{"id": "capes"}], {}, [], write=True
                )

            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_text)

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
