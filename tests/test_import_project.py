import contextlib
import importlib.util
import json
import re
import subprocess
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
    IMPORT_PROJECT._load_prepare_parser()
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
                    "preferredPresetId": None,
                    "initialCategory": None,
                },
                "composition": {
                    "layers": [
                        {"type": "base"},
                    ],
                },
                "categories": [],
                "requiredCategories": [],
                "requiredCategoryGroups": [],
                "incompatibleCategories": [],
                "numberedImport": {
                    "filenameAliases": [],
                    "triggerCategories": [],
                    "defaults": {},
                },
            }
        ),
        encoding="utf-8",
    )
    (data / "sprite-catalog.ts").write_text(
        """const sharedSpritePlacement = { x: 0, y: 0, scale: 1, regX: 0, regY: 0 };
const catalog: Catalog = {
  backgrounds: [{ id: "background", label: "Background", source: "assets/sprites/background.png" }],
  bases: [{
    id: "body",
    label: "Sample",
    source: "assets/sprites/body.png",
    placement: sharedSpritePlacement
  }],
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


def active_files(root):
    """Snapshot active/user files, excluding retained importer recovery evidence."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
        and not path.relative_to(root).parts[0].startswith(".import-project-")
    }


class ImportProjectTests(unittest.TestCase):
    def test_incremental_tmp_import_creates_outfits_from_export_suffixes_without_flags(self):
        for triggers in ([], None):
            with self.subTest(triggers=triggers), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                incoming = create_project(root)
                for name in ("character_top001.png", "character_shoes001.png"):
                    write_png(incoming / name)
                IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
                config_path = root / "src" / "data" / "project-config.json"
                config = json.loads(config_path.read_text(encoding="utf-8"))
                if triggers is None:
                    config.pop("numberedImport")
                config_path.write_text(json.dumps(config), encoding="utf-8")
                names = (
                    "xxx_top005.png", "xxx_shoes0005.png", "xxx_top006.png",
                    "top__unnumbered.png", "body007.png",
                )
                for name in names:
                    write_png(incoming / name)
                (incoming / "notes.txt").write_text("keep", encoding="utf-8")
                before = active_files(root)
                prepare = IMPORT_PROJECT._load_prepare_parser()
                with (
                    patch.multiple(
                        prepare, ROOT=root, SPRITES_DIR=root / "assets" / "sprites",
                        CATALOG_PATH=root / "src" / "data" / "sprite-catalog.ts",
                        PROJECT_CONFIG_PATH=config_path,
                        OPTIMIZED_DIR=root / "public" / "images" / "optimized",
                        MANIFEST_PATH=root / "src" / "data" / "sprite-manifest.ts",
                        THUMBNAILS_DIR=root / "public" / "images" / "thumbnails",
                    ),
                    patch.object(sys, "argv", ["prepare-sprites.py", str(incoming), "--dry-run"]),
                    contextlib.redirect_stdout(StringIO()) as output,
                    contextlib.redirect_stderr(StringIO()) as errors,
                ):
                    self.assertEqual(prepare.main(), 0, errors.getvalue())
                    self.assertEqual(active_files(root), before)
                    self.assertIn("numbered group -> preset 005", output.getvalue())
                    self.assertIn("numbered group -> preset 006", output.getvalue())
                    sys.argv.remove("--dry-run")
                    self.assertEqual(prepare.main(), 0, errors.getvalue())

                catalog = (root / "src" / "data" / "sprite-catalog.ts").read_text(encoding="utf-8")
                items, outfits = prepare._catalog_arrays(catalog)
                self.assertEqual(prepare._parse_existing_outfit_ids(catalog, outfits),
                                 ["001", "005", "006"])
                self.assertEqual(prepare._read_outfit_items(catalog, outfits.records[1]),
                                 {"shoes": "shoes005", "top": "top005"})
                self.assertEqual(prepare._read_outfit_items(catalog, outfits.records[2]),
                                 {"top": "top006"})
                self.assertIn("unnumbered", [item.id for item in prepare._parse_existing_items(catalog, items)])
                for name in names:
                    self.assertFalse((incoming / name).exists())
                for name in ("top005", "shoes005", "top006", "unnumbered"):
                    self.assertTrue((root / "public" / "images" / "thumbnails" / f"{name}.png").is_file())
                    self.assertTrue((root / "public" / "images" / "optimized" / f"{name}.webp").is_file())
                self.assertEqual((incoming / "notes.txt").read_text(encoding="utf-8"), "keep")
                self.assertEqual(json.loads(config_path.read_text(encoding="utf-8")), config)

    def test_incremental_scene_and_wearable_import_preserves_ownership(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            for name in ("body002.png", "background002.png", "top__extra002.png"):
                write_png(incoming / name)
            # Backgrounds retain the full canvas even with transparent margins.
            image = Image.new("RGBA", (20, 30))
            image.putpixel((5, 6), (255, 0, 0, 255))
            image.save(incoming / "background002.png")
            before = active_files(root)
            prepare = IMPORT_PROJECT._load_prepare_parser()
            with (
                patch.multiple(
                    prepare, ROOT=root, SPRITES_DIR=root / "assets" / "sprites",
                    CATALOG_PATH=root / "src" / "data" / "sprite-catalog.ts",
                    PROJECT_CONFIG_PATH=root / "src" / "data" / "project-config.json",
                    OPTIMIZED_DIR=root / "public" / "images" / "optimized",
                    MANIFEST_PATH=root / "src" / "data" / "sprite-manifest.ts",
                    THUMBNAILS_DIR=root / "public" / "images" / "thumbnails",
                ),
                patch.object(sys, "argv", ["prepare-sprites.py", str(incoming),
                                          "--update-catalog", "--dry-run"]),
                contextlib.redirect_stdout(StringIO()) as output,
                contextlib.redirect_stderr(StringIO()) as errors,
            ):
                self.assertEqual(prepare.main(), 0, errors.getvalue())
                self.assertEqual(active_files(root), before)
                self.assertIn('id: "body002"', output.getvalue())
                sys.argv.remove("--dry-run")
                self.assertEqual(prepare.main(), 0, errors.getvalue())

            catalog = (root / "src" / "data" / "sprite-catalog.ts").read_text(encoding="utf-8")
            arrays = prepare._scene_arrays(catalog)
            for collection, item in (("bases", "body002"), ("backgrounds", "background002")):
                record = arrays[collection].records[-1]
                self.assertEqual(prepare._record_string_field(catalog, record, "id"), item)
                if collection == "bases":
                    self.assertEqual(record[2]["placement"][2], "sharedSpritePlacement")
                self.assertFalse((incoming / f"{item}.png").exists())
                self.assertTrue((root / "public" / "images" / "optimized" / f"{item}.webp").exists())
                self.assertFalse((root / "public" / "images" / "thumbnails" / f"{item}.png").exists())
            self.assertTrue((root / "public" / "images" / "thumbnails" / "extra002.png").exists())
            manifest = prepare.load_manifest(root / "src" / "data" / "sprite-manifest.ts")
            background = manifest["sprites"]["assets/sprites/background002.png"]
            self.assertEqual((background["x"], background["y"], background["width"], background["height"]),
                             (0, 0, 20, 30))
            state = json.loads((root / "src" / "data" / "project-import-state.json").read_text(encoding="utf-8"))
            for name in ("body002", "background002"):
                self.assertIn(f"assets/sprites/{name}.png", state["assets"])
                self.assertIn(f"public/images/optimized/{name}.webp", state["assets"])
            for name in ("body.png", "background.png", "character_top001.png"):
                write_png(incoming / name)
            for name in ("body002.png", "background002.png"):
                (incoming / name).write_bytes((root / "assets" / "sprites" / name).read_bytes())
            (incoming / "top__extra002.png").write_bytes(
                (root / "assets" / "sprites" / "extra002.png").read_bytes()
            )
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual([entry["id"] for entry in plan["catalog"]["bases"]], ["body", "body002"])
            self.assertEqual([entry["id"] for entry in plan["catalog"]["backgrounds"]],
                             ["background", "background002"])

    def test_incremental_scene_failure_preserves_inputs_and_project(self):
        for scenario in ("collision", "size", "publication"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                incoming = create_project(root)
                IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
                name = "body.png" if scenario == "collision" else "body002.png"
                write_png(incoming / name, size=(21, 30) if scenario == "size" else (20, 30))
                before = active_files(root)
                prepare = IMPORT_PROJECT._load_prepare_parser()
                state_path = root / "src" / "data" / "project-import-state.json"
                original_replace = prepare.os.replace

                def fail_state(staged, target):
                    if scenario == "publication" and Path(target) == state_path:
                        raise OSError("injected state failure")
                    original_replace(staged, target)

                with (
                    patch.multiple(
                        prepare, ROOT=root, SPRITES_DIR=root / "assets" / "sprites",
                        CATALOG_PATH=root / "src" / "data" / "sprite-catalog.ts",
                        PROJECT_CONFIG_PATH=root / "src" / "data" / "project-config.json",
                        OPTIMIZED_DIR=root / "public" / "images" / "optimized",
                        MANIFEST_PATH=root / "src" / "data" / "sprite-manifest.ts",
                        THUMBNAILS_DIR=root / "public" / "images" / "thumbnails",
                    ),
                    patch.object(prepare.os, "replace", side_effect=fail_state),
                    patch.object(sys, "argv", ["prepare-sprites.py", str(incoming), "--update-catalog"]),
                    contextlib.redirect_stdout(StringIO()),
                    contextlib.redirect_stderr(StringIO()) as errors,
                ):
                    self.assertEqual(prepare.main(), 1)
                self.assertEqual(active_files(root), before)
                self.assertIn({"collision": "collision", "size": "canvas size",
                               "publication": "rolled back"}[scenario], errors.getvalue())

    def test_multiple_scene_variants_are_published_and_preserved_on_replacement(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            for name in ("body002.png", "background002.png"):
                write_png(incoming / name)
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual([entry["id"] for entry in plan["catalog"]["bases"]], ["body", "body002"])
            self.assertEqual([entry["id"] for entry in plan["catalog"]["backgrounds"]],
                             ["background", "background002"])
            IMPORT_PROJECT.apply_plan(plan, root)
            self.assertTrue((root / "public" / "images" / "optimized" / "body002.webp").exists())
            self.assertTrue((root / "public" / "images" / "optimized" / "background002.webp").exists())
            for name in ("body.png", "background.png", "body002.png", "background002.png"):
                write_png(incoming / name)
            replacement = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(len(replacement["catalog"]["bases"]), 2)
            self.assertEqual(len(replacement["catalog"]["backgrounds"]), 2)

    def test_replacement_preserves_shared_placement_and_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            for name in ("character_top001.png", "character_shoes001.png"):
                write_png(incoming / name)
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)

            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            source = catalog_path.read_text(encoding="utf-8")
            parser = IMPORT_PROJECT._load_prepare_parser()
            items, _ = parser._catalog_arrays(source)
            self.assertTrue(all(
                record[2]["placement"][2] == "sharedSpritePlacement"
                for record in items.records
            ))
            declaration = source.index("const catalog: Catalog =") + len("const catalog: Catalog =")
            fields, _ = parser._parse_catalog_object(
                source, parser._skip_catalog_trivia(source, declaration)
            )
            base_fields = parser._parse_catalog_array(source, fields["bases"][0]).records[0][2]
            self.assertEqual(base_fields["placement"][2], "sharedSpritePlacement")

            record = next(
                record for record in items.records
                if parser._record_string_field(source, record, "id") == "top001"
            )
            start, end, _ = record[2]["placement"]
            source = source[:start] + "{ x: 7, y: 0, scale: 1, regX: 0, regY: 0 }" + source[end:]
            source, replacements = re.subn(
                r"(const sharedSpritePlacement\s*=\s*\{\s*x:\s*)0(?:\.0+)?",
                r"\g<1>4", source, count=1,
            )
            self.assertEqual(replacements, 1)
            catalog_path.write_text(source, encoding="utf-8")
            for name in ("body.png", "background.png", "character_top001.png",
                         "character_shoes001.png", "character_hat002.png"):
                write_png(incoming / name)
            plan = IMPORT_PROJECT.build_plan(root)
            by_id = {item["id"]: item for item in plan["catalog"]["items"]}
            self.assertEqual(by_id["top001"]["placement"]["x"], 7)
            self.assertEqual(by_id["shoes001"]["placement"]["x"], 4)
            IMPORT_PROJECT.apply_plan(plan, root)
            source = catalog_path.read_text(encoding="utf-8")
            items, _ = parser._catalog_arrays(source)
            placements = {
                parser._record_string_field(source, record, "id"): record[2]["placement"][2]
                for record in items.records
            }
            self.assertEqual(placements["shoes001"], "sharedSpritePlacement")
            self.assertEqual(placements["hat002"], "sharedSpritePlacement")
            self.assertNotEqual(placements["top001"], "sharedSpritePlacement")
            self.assertEqual(
                IMPORT_PROJECT._read_shared_placement(source)["x"], 4
            )

    def test_imported_catalog_typechecks_with_empty_incompatible_categories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_hair001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            (root / "src" / "types.ts").write_text(
                (ROOT / "src" / "types.ts").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    "node", str(ROOT / "node_modules" / "typescript" / "lib" / "tsc.js"),
                    "--strict", "--noEmit", "--resolveJsonModule", "--esModuleInterop",
                    "--moduleResolution", "bundler", "--module", "esnext", "--skipLibCheck",
                    "--target", "es2022", str(root / "src" / "data" / "sprite-catalog.ts"),
                ],
                check=True, capture_output=True, text=True,
            )

    def test_explicit_only_placements_typecheck_without_unused_locals(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            plan = IMPORT_PROJECT.build_plan(root)
            plan["sharedPlacement"]["bases"] = []
            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            catalog_path.write_text(IMPORT_PROJECT._catalog_text(plan), encoding="utf-8")
            (root / "src" / "types.ts").write_text(
                (ROOT / "src" / "types.ts").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    "node", str(ROOT / "node_modules" / "typescript" / "lib" / "tsc.js"),
                    "--strict", "--noEmit", "--noUnusedLocals", "--resolveJsonModule",
                    "--esModuleInterop", "--moduleResolution", "bundler", "--module", "esnext",
                    "--skipLibCheck", "--target", "es2022", str(catalog_path),
                ],
                check=True, capture_output=True, text=True,
            )

    def test_imported_catalog_uses_project_config_as_the_only_rule_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            for name in ("character_top001.png", "character_shoes001.png"):
                write_png(incoming / name)
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)

            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            source = catalog_path.read_text(encoding="utf-8")
            parser = IMPORT_PROJECT._load_prepare_parser()
            declaration = source.index("const catalog: Catalog =") + len("const catalog: Catalog =")
            fields, _ = parser._parse_catalog_object(
                source, parser._skip_catalog_trivia(source, declaration)
            )
            for field in ("categories", "requiredCategories", "requiredCategoryGroups"):
                self.assertEqual(fields[field][2], f"projectConfig.{field}")
            self.assertTrue(
                fields["incompatibleCategories"][2].startswith(
                    "projectConfig.incompatibleCategories.map("
                )
            )
            for field in ("categories", "requiredCategories", "requiredCategoryGroups",
                          "incompatibleCategories"):
                self.assertNotIn(f"catalog.{field} =", source)

            config_path = root / "src" / "data" / "project-config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["categories"][0]["label"] = "Updated after import"
            config["requiredCategories"] = ["top"]
            config["requiredCategoryGroups"] = [["top", "shoes"]]
            config["incompatibleCategories"] = [["top", "shoes"]]
            config_path.write_text(json.dumps(config), encoding="utf-8")
            check = root / "check-catalog.ts"
            check.write_text(
                'import assert from "node:assert/strict";\n'
                'import catalog from "./src/data/sprite-catalog";\n'
                'import config from "./src/data/project-config.json";\n'
                'assert.deepEqual(catalog.categories, config.categories);\n'
                'assert.deepEqual(catalog.requiredCategories, config.requiredCategories);\n'
                'assert.deepEqual(catalog.requiredCategoryGroups, config.requiredCategoryGroups);\n'
                'assert.deepEqual(catalog.incompatibleCategories, config.incompatibleCategories);\n',
                encoding="utf-8",
            )
            subprocess.run(
                ["node", str(ROOT / "node_modules" / "tsx" / "dist" / "cli.mjs"), str(check)],
                check=True, capture_output=True, text=True,
            )

    def test_first_replacement_preserves_preconfigured_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            config_path = root / "src" / "data" / "project-config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["categories"] = [{"id": "top", "label": "My tops"}]
            config["composition"]["layers"].append({"type": "category", "category": "top"})
            config["numberedImport"]["triggerCategories"] = ["top"]
            config["defaults"]["initialCategory"] = "top"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            catalog_text = catalog_path.read_text(encoding="utf-8")
            parser = IMPORT_PROJECT._load_prepare_parser()
            items, outfits = parser._catalog_arrays(catalog_text)
            catalog_text = catalog_text[:outfits.opening + 1] + catalog_text[outfits.closing:]
            catalog_text = catalog_text[:items.opening + 1] + catalog_text[items.closing:]
            catalog_path.write_text(catalog_text, encoding="utf-8")
            write_png(incoming / "character_top001.png")
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(plan["projectConfig"]["numberedImport"]["triggerCategories"], ["top"])
            self.assertEqual(plan["projectConfig"]["defaults"]["initialCategory"], "top")
            self.assertEqual(plan["categories"][0]["label"], "My tops")
            IMPORT_PROJECT.apply_plan(plan, root)

    def test_explicit_reconciliation_adopts_only_active_assets_without_ignoring_changed_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            state_path = root / "src" / "data" / "project-import-state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            adopted = "assets/sprites/top001.png"
            del state["assets"][adopted]
            state_path.write_text(json.dumps(state), encoding="utf-8")
            for name in ("body.png", "background.png", "character_top001.png"):
                write_png(incoming / name)
            with self.assertRaisesRegex(RuntimeError, "--reconcile-ownership"):
                IMPORT_PROJECT.build_plan(root)
            plan = IMPORT_PROJECT.build_plan(root, reconcile_ownership=True)
            self.assertEqual(plan["adoptedAssetFiles"], [adopted])
            (root / "assets" / "sprites" / "body.png").write_bytes(b"external edit")
            with self.assertRaisesRegex(RuntimeError, "changed externally"):
                IMPORT_PROJECT.build_plan(root, reconcile_ownership=True)

    def test_later_replacement_preserves_settings_and_preset_or_rejects_missing_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            config_path = root / "src" / "data" / "project-config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["categories"][0]["label"] = "Custom tops"
            config["requiredCategories"] = ["top"]
            config["numberedImport"] = {
                "filenameAliases": [{"alias": "top", "category": "top", "itemPrefix": "top"}],
                "triggerCategories": ["top"],
                "defaults": {"top": "top001"},
            }
            config_path.write_text(json.dumps(config), encoding="utf-8")
            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            catalog_path.write_text(
                catalog_path.read_text(encoding="utf-8").replace(
                    "Outfit 001", "My favorite"
                ),
                encoding="utf-8",
            )
            source = catalog_path.read_text(encoding="utf-8")
            parser = IMPORT_PROJECT._load_prepare_parser()
            _, outfits = parser._catalog_arrays(source)
            self.assertNotIn(
                "hairPosition",
                IMPORT_PROJECT._read_presets(source, parser, outfits)[0],
            )
            for name in ("body.png", "background.png", "character_top001.png"):
                write_png(incoming / name)
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(plan["projectConfig"]["numberedImport"], config["numberedImport"])
            self.assertEqual(plan["projectConfig"]["requiredCategories"], ["top"])
            self.assertEqual(plan["categories"][0]["label"], "Custom tops")
            self.assertEqual(plan["presets"][0]["label"], "My favorite")
            self.assertNotIn("hairPosition", plan["presets"][0])
            (incoming / "character_top001.png").unlink()
            before = active_files(root)
            with self.assertRaisesRegex(RuntimeError, 'Cannot preserve preset "001"'):
                IMPORT_PROJECT.build_plan(root)
            self.assertEqual(active_files(root), before)

    def test_complete_replacement_migrates_legacy_hair_position_to_hair_item(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_hair001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)

            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            source = catalog_path.read_text(encoding="utf-8")
            source = source.replace('hairPosition: "back",', "")
            source = source.replace('"hairPosition": "back",', "")
            source = source.replace('"hairPosition": "back"', "")
            self.assertNotIn("hairPosition", source)
            parser = IMPORT_PROJECT._load_prepare_parser()
            _, outfits = parser._catalog_arrays(source)
            source = source[:outfits.opening] + "[]" + source[outfits.closing + 1:]
            _, outfits = parser._catalog_arrays(source)
            source = parser._append_array_records(
                source,
                outfits,
                [
                    '{ id: "001", label: "Front hairstyle", '
                    'items: { hair: "hair001" }, hairPosition: "front" }'
                ],
            )
            _, outfits = parser._catalog_arrays(source)
            self.assertEqual(len(outfits.records), 1)
            catalog_path.write_text(source, encoding="utf-8")
            for name in ("body.png", "background.png", "character_hair001.png"):
                write_png(incoming / name)

            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(
                next(item for item in plan["items"] if item["id"] == "hair001")[
                    "hairPosition"
                ],
                "front",
            )
            self.assertNotIn("hairPosition", plan["presets"][0])
            updated = IMPORT_PROJECT._catalog_text(plan)
            items, outfits = parser._catalog_arrays(updated)
            hair = next(
                record for record in items.records
                if parser._record_string_field(updated, record, "id") == "hair001"
            )
            self.assertEqual(
                parser._record_string_field(updated, hair, "hairPosition"), "front"
            )
            self.assertNotIn("hairPosition", outfits.records[0][2])

    def test_complete_replacement_preserves_existing_item_hair_position(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_hair001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)

            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            source = catalog_path.read_text(encoding="utf-8")
            self.assertIn('"hairPosition": "back"', source)
            source = source.replace('"hairPosition": "back"', '"hairPosition": "front"')
            catalog_path.write_text(source, encoding="utf-8")
            for name in ("body.png", "background.png", "character_hair001.png"):
                write_png(incoming / name)
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(
                next(item for item in plan["items"] if item["id"] == "hair001")[
                    "hairPosition"
                ],
                "front",
            )

    def test_explicit_ids_and_lexical_item_order_in_replacement(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            for name in ("character_shoes999.png", "character_shoes1000.png",
                         "shoes__custom.png", "shoes__special002.png"):
                write_png(incoming / name)

            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(
                [item["id"] for item in plan["items"]],
                ["custom", "shoes1000", "shoes999", "special002"],
            )
            self.assertEqual(
                [(preset["id"], preset["items"]) for preset in plan["presets"]],
                [("002", {"shoes": "special002"}), ("999", {"shoes": "shoes999"}),
                 ("1000", {"shoes": "shoes1000"})],
            )
            IMPORT_PROJECT.apply_plan(plan, root)
            self.assertTrue((root / "assets" / "sprites" / "custom.png").exists())

    def test_explicit_item_id_cannot_overwrite_scene_artwork(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "top__body.png")
            with self.assertRaisesRegex(RuntimeError, 'item ID "body" is reserved'):
                IMPORT_PROJECT.build_plan(root)

    def test_only_unnumbered_items_start_with_no_preset(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "top__custom.png")
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(plan["presets"], [])
            self.assertEqual(plan["defaults"], {
                "preferredPresetId": None, "initialCategory": "top",
            })
            IMPORT_PROJECT.apply_plan(plan, root)

    def test_apply_repeat_imports_dimensions_removals_order_and_user_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            for name in ("body", "background", "sample001"):
                write_png(root / "assets" / "sprites" / f"{name}.png", (100, 100))
                if name == "sample001":
                    output = root / "public" / "images" / "optimized" / f"{name}.webp"
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(b"old optimized")
            write_png(root / "public" / "images" / "thumbnails" / "sample001.png")
            write_png(incoming / "character_top001.png")
            write_png(incoming / "character_cape002.png")
            (incoming / "notes.txt").write_text("keep")
            (root / "notes.txt").write_text("user notes", encoding="utf-8")
            (root / "public" / "images" / "optimized" / "user.txt").write_text("keep")
            inputs = {path.name: path.read_bytes() for path in incoming.glob("*.png")}
            identity = IMPORT_PROJECT.build_plan(root)["identity"]

            backup = IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)

            self.assertTrue((backup / "backups" / "assets" / "sprites" / "sample001.png").exists())
            self.assertEqual(json.loads((backup / "journal.json").read_text())["status"], "committed")
            self.assertFalse((root / "assets" / "sprites" / "sample001.png").exists())
            self.assertFalse((root / "public" / "images" / "thumbnails" / "sample001.png").exists())
            self.assertFalse((root / "public" / "images" / "optimized" / "sample001.webp").exists())
            self.assertEqual([path.name for path in incoming.iterdir()], ["notes.txt"])
            config_path = root / "src" / "data" / "project-config.json"
            config = json.loads(config_path.read_text())
            config["composition"]["layers"] = [
                {"type": "category", "category": "top"},
                {"type": "base"},
                {"type": "category", "category": "cape"},
            ]
            config_path.write_text(json.dumps(config), encoding="utf-8")
            before_repeat = None
            for _ in range(2):
                for name, content in inputs.items():
                    (incoming / name).write_bytes(content)
                plan = IMPORT_PROJECT.build_plan(root)
                self.assertFalse(plan["composition"]["userReviewRequired"])
                self.assertEqual(plan["projectConfig"]["composition"], config["composition"])
                IMPORT_PROJECT.apply_plan(plan, root)
                if before_repeat is not None:
                    self.assertEqual(active_files(root), before_repeat)
                before_repeat = active_files(root)

            for name, content in inputs.items():
                if name != "character_cape002.png":
                    (incoming / name).write_bytes(content)
            catalog_path = root / "src" / "data" / "sprite-catalog.ts"
            catalog_text = catalog_path.read_text(encoding="utf-8")
            parser = IMPORT_PROJECT._load_prepare_parser()
            _, outfits = parser._catalog_arrays(catalog_text)
            cape_preset = outfits.records[1]
            catalog_path.write_text(
                catalog_text[:cape_preset[0]] + catalog_text[cape_preset[1] + 1:],
                encoding="utf-8",
            )
            config["defaults"]["initialCategory"] = "top"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            write_png(incoming / "character_boots003.png", (40, 50))
            for path in incoming.glob("*.png"):
                write_png(path, (40, 50))
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(plan["composition"]["plannedLayers"], [
                {"type": "category", "category": "top"}, {"type": "base"},
                {"type": "category", "category": "boots"},
            ])
            self.assertEqual(plan["identity"], identity)
            IMPORT_PROJECT.apply_plan(plan, root)
            self.assertFalse((root / "assets" / "sprites" / "cape002.png").exists())
            self.assertEqual(plan["document"], {"width": 40, "height": 50})
            self.assertEqual((root / "notes.txt").read_text(), "user notes")
            self.assertEqual((root / "public" / "images" / "optimized" / "user.txt").read_text(), "keep")
            write_png(incoming / "body.png", (40, 50))
            write_png(incoming / "background.png", (40, 50))
            catalog_text = catalog_path.read_text(encoding="utf-8")
            _, outfits = parser._catalog_arrays(catalog_text)
            catalog_path.write_text(
                catalog_text[:outfits.opening + 1] + catalog_text[outfits.closing:],
                encoding="utf-8",
            )
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["defaults"] = {"preferredPresetId": None, "initialCategory": None}
            config_path.write_text(json.dumps(config), encoding="utf-8")
            empty_plan = IMPORT_PROJECT.build_plan(root)
            IMPORT_PROJECT.apply_plan(empty_plan, root)
            self.assertEqual(empty_plan["presets"], [])

    def test_generation_and_validation_failure_leave_everything_unchanged(self):
        for seam in ("_optimize_one", "write_thumbnail", "_validate_staged"):
            with self.subTest(seam=seam), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                incoming = create_project(root)
                write_png(incoming / "character_top001.png")
                before = active_files(root)
                plan = IMPORT_PROJECT.build_plan(root)
                with patch.object(IMPORT_PROJECT, seam, side_effect=RuntimeError("injected generation")):
                    with self.assertRaisesRegex(RuntimeError, "injected generation"):
                        IMPORT_PROJECT.apply_plan(plan, root)
                self.assertEqual(active_files(root), before)
                self.assertEqual(list(root.glob(".import-project-*")), [])

    def test_input_cleanup_failure_rolls_back_replacement(self):
        import project_import_transaction as transaction

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            before = active_files(root)
            original_remove = transaction._remove_target

            def fail_cleanup(path):
                if path.parent.name == ".tmp" and path.name == "body.png":
                    raise OSError("injected cleanup failure")
                original_remove(path)

            with patch.object(transaction, "_remove_target", side_effect=fail_cleanup):
                with self.assertRaisesRegex(RuntimeError, "injected cleanup failure"):
                    IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            self.assertEqual(active_files(root), before)

    def test_actual_staged_validator_rejects_bad_defaults_without_publication(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            plan = IMPORT_PROJECT.build_plan(root)
            plan["projectConfig"]["defaults"]["preferredPresetId"] = "999"
            before = active_files(root)
            with self.assertRaisesRegex(RuntimeError, "Staged project validation failed"):
                IMPORT_PROJECT.apply_plan(plan, root)
            self.assertEqual(active_files(root), before)

    def test_existing_full_frame_optimizer_convention_and_cropped_thumbnails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            image = Image.new("RGBA", (20, 30))
            image.paste((255, 0, 0, 255), (5, 6, 15, 20))
            image.save(incoming / "background_top001.png")
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(plan["items"][0]["thumbnail"],
                             {"x": 5, "y": 6, "width": 10, "height": 14})
            self.assertEqual(plan["manifest"]["sprites"]["assets/sprites/top001.png"]["width"], 10)
            IMPORT_PROJECT.apply_plan(plan, root)
            self.assertTrue((root / "assets" / "sprites" / "top001.png").exists())

    def test_new_inputs_and_external_edits_during_staging_abort_without_publication(self):
        for changed in ("new-input", "input-bytes", "project-config"):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                incoming = create_project(root)
                plan = IMPORT_PROJECT.build_plan(root)
                external_state = None

                def edit_during_validation(_):
                    nonlocal external_state
                    if changed == "new-input":
                        write_png(incoming / "character_top001.png")
                    elif changed == "input-bytes":
                        write_png(incoming / "body.png", (21, 31))
                    else:
                        (root / "src" / "data" / "project-config.json").write_text("{}")
                    external_state = active_files(root)

                with patch.object(IMPORT_PROJECT, "_validate_staged", side_effect=edit_during_validation):
                    with self.assertRaisesRegex(RuntimeError, "changed since planning"):
                        IMPORT_PROJECT.apply_plan(plan, root)
                # The owned lock is transient, not part of the preserved user data.
                external_state.pop(".import-project.lock")
                self.assertEqual(active_files(root), external_state)

    def test_incremental_import_still_accepts_a_generated_replacement_catalog(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            exports = root / "exports"
            write_png(exports / "top__extra002.png")
            prepare = IMPORT_PROJECT._load_prepare_parser()
            with (
                patch.multiple(
                    prepare, ROOT=root, SPRITES_DIR=root / "assets" / "sprites",
                    CATALOG_PATH=root / "src" / "data" / "sprite-catalog.ts",
                    PROJECT_CONFIG_PATH=root / "src" / "data" / "project-config.json",
                    OPTIMIZED_DIR=root / "public" / "images" / "optimized",
                    MANIFEST_PATH=root / "src" / "data" / "sprite-manifest.ts",
                    THUMBNAILS_DIR=root / "public" / "images" / "thumbnails",
                ),
                patch.object(sys, "argv", ["prepare-sprites.py", str(exports),
                                          "--outfit", "002:top=extra002"]),
                contextlib.redirect_stdout(StringIO()),
            ):
                prepare.main()
            self.assertTrue((root / "assets" / "sprites" / "extra002.png").exists())
            write_png(incoming / "body.png")
            write_png(incoming / "background.png")
            write_png(incoming / "character_top001.png")
            (incoming / "top__extra002.png").write_bytes(
                (exports / "top__extra002.png").read_bytes()
            )
            text = (root / "src" / "data" / "sprite-catalog.ts").read_text()
            self.assertIn('id: "extra002"', text)
            self.assertIn('"top001"', text)
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertEqual([item["id"] for item in plan["items"]], ["extra002", "top001"])
            IMPORT_PROJECT.apply_plan(plan, root)

    def test_incremental_ownership_publication_failure_rolls_back_assets_and_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            exports = root / "exports"
            write_png(exports / "top__extra002.png")
            before = active_files(root)
            prepare = IMPORT_PROJECT._load_prepare_parser()
            state_path = root / "src" / "data" / "project-import-state.json"
            original_replace = prepare.os.replace

            def fail_state(staged, target):
                if Path(target) == state_path:
                    raise OSError("injected state failure")
                original_replace(staged, target)

            with (
                patch.multiple(
                    prepare, ROOT=root, SPRITES_DIR=root / "assets" / "sprites",
                    CATALOG_PATH=root / "src" / "data" / "sprite-catalog.ts",
                    PROJECT_CONFIG_PATH=root / "src" / "data" / "project-config.json",
                    OPTIMIZED_DIR=root / "public" / "images" / "optimized",
                    MANIFEST_PATH=root / "src" / "data" / "sprite-manifest.ts",
                    THUMBNAILS_DIR=root / "public" / "images" / "thumbnails",
                ),
                patch.object(prepare.os, "replace", side_effect=fail_state),
                patch.object(sys, "argv", ["prepare-sprites.py", str(exports),
                                          "--outfit", "002:top=extra002"]),
                contextlib.redirect_stdout(StringIO()),
                contextlib.redirect_stderr(StringIO()),
            ):
                self.assertEqual(prepare.main(), 1)
            self.assertEqual(active_files(root), before)

    def test_publication_failure_rolls_back_replacements_creations_and_deletions(self):
        transaction = sys.modules["project_import_transaction"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            write_png(root / "assets" / "sprites" / "sample001.png")
            before = active_files(root)
            original_write = transaction._write_target
            count = 0

            def failing_write(staged, target):
                nonlocal count
                original_write(staged, target)
                count += 1
                if count == 4:
                    raise OSError("injected publication after rename")

            with patch.object(transaction, "_write_target", side_effect=failing_write):
                with self.assertRaisesRegex(RuntimeError, "all published changes rolled back"):
                    IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            self.assertEqual(active_files(root), before)
            recovery = next(root.glob(".import-project-*"))
            self.assertEqual(json.loads((recovery / "journal.json").read_text())["status"], "rolled-back")
            IMPORT_PROJECT.build_plan(root)

    def test_incomplete_rollback_keeps_evidence_and_blocks_retry(self):
        transaction = sys.modules["project_import_transaction"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            write_png(root / "assets" / "sprites" / "background.png", (100, 100))
            before = (root / "assets" / "sprites" / "background.png").read_bytes()
            original = transaction._write_target

            def fail_after_write(staged, target):
                original(staged, target)
                raise OSError("injected publication")

            with (
                patch.object(transaction, "_write_target", side_effect=fail_after_write),
                patch.object(transaction, "_restore_target", side_effect=OSError("injected restore")),
            ):
                with self.assertRaisesRegex(RuntimeError, "rollback incomplete"):
                    IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            recovery = next(root.glob(".import-project-*"))
            self.assertEqual((recovery / "backups" / "assets" / "sprites" / "background.png").read_bytes(), before)
            self.assertIn("BEFORE SHA-256", (recovery / "RECOVERY.txt").read_text())
            with self.assertRaisesRegex(RuntimeError, "Pending recovery"):
                IMPORT_PROJECT.build_plan(root)

    def test_external_edits_during_publication_survive_rollback(self):
        transaction = sys.modules["project_import_transaction"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            target = root / "assets" / "sprites" / "background.png"
            write_png(target, (100, 100))
            original = transaction._write_target

            def edit_after_write(staged, destination):
                original(staged, destination)
                destination.write_bytes(b"external edit")
                raise OSError("injected failure")

            with patch.object(transaction, "_write_target", side_effect=edit_after_write):
                with self.assertRaisesRegex(RuntimeError, "external edit preserved"):
                    IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            self.assertEqual(target.read_bytes(), b"external edit")

    def test_unowned_collisions_changed_assets_and_stale_plans_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "character_top001.png")
            collision = root / "assets" / "sprites" / "top001.png"
            write_png(collision)
            with self.assertRaisesRegex(RuntimeError, "not workflow-owned"):
                IMPORT_PROJECT.build_plan(root)
            collision.unlink()
            plan = IMPORT_PROJECT.build_plan(root)
            (root / "src" / "data" / "project-config.json").write_text("{}")
            before = active_files(root)
            with self.assertRaisesRegex(RuntimeError, "changed since planning"):
                IMPORT_PROJECT.apply_plan(plan, root)
            self.assertEqual(active_files(root), before)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            write_png(incoming / "body.png")
            write_png(incoming / "background.png")
            (root / "assets" / "sprites" / "body.png").write_bytes(b"edited")
            with self.assertRaisesRegex(RuntimeError, "changed externally"):
                IMPORT_PROJECT.build_plan(root)

    def test_ambiguous_manifest_ownership_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            manifest = root / "src" / "data" / "sprite-manifest.ts"
            catalog = root / "src" / "data" / "sprite-catalog.ts"
            catalog.write_text(
                catalog.read_text().replace(
                    "assets/sprites/body.png", "assets/user/body.png"
                )
            )
            with self.assertRaisesRegex(RuntimeError, "ambiguous workflow ownership"):
                IMPORT_PROJECT.build_plan(root)

    def test_case_alias_and_linked_output_directories_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            (root / "Assets").mkdir()
            with self.assertRaisesRegex(RuntimeError, "Case-insensitive path collision"):
                IMPORT_PROJECT.build_plan(root)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_project(root)
            (root / "outside").mkdir()
            try:
                (root / "assets").symlink_to(root / "outside", target_is_directory=True)
            except OSError:
                # Windows without developer mode still permits a directory junction.
                import subprocess
                result = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(root / "assets"), str(root / "outside")],
                    capture_output=True,
                )
                if result.returncode:
                    self.skipTest("Links/junctions unavailable on this host")
            try:
                with self.assertRaisesRegex(RuntimeError, "Links are not allowed"):
                    IMPORT_PROJECT.build_plan(root)
            finally:
                if (root / "assets").is_symlink():
                    (root / "assets").unlink()
                else:
                    (root / "assets").rmdir()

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
                            "cape": "cape001",
                            "top": "top001",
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

    def test_numeric_leading_export_prefix_creates_valid_item_and_preset(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            filename = "1139_flat_0001s_0000_hair002.png"
            write_png(incoming / filename)
            original = (incoming / filename).read_bytes()

            plan = IMPORT_PROJECT.build_plan(root)

            self.assertEqual(plan["items"][0]["id"], "hair002")
            self.assertEqual(plan["items"][0]["category"], "hair")
            self.assertEqual(
                plan["presets"][0]["items"], {"hair": "hair002"}
            )
            IMPORT_PROJECT.apply_plan(plan, root)
            self.assertEqual(
                (root / "assets" / "sprites" / "hair002.png").read_bytes(),
                original,
            )
            self.assertFalse((incoming / filename).exists())

    def test_different_prefixes_with_same_category_and_number_collide(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "1139_hair002.png")
            write_png(incoming / "item-1139_hair002.png")

            with self.assertRaisesRegex(RuntimeError, r'generated item ID .* collides'):
                IMPORT_PROJECT.build_plan(root)

    def test_existing_prefixed_project_is_replaced_with_canonical_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "anything_shoes001.png")
            inputs = {path.name: path.read_bytes() for path in incoming.iterdir()}
            parser = IMPORT_PROJECT.parse_wearable_name

            def legacy_name(filename):
                category, item_id, number = parser(filename)
                return category, f"anything-{item_id}", number

            with patch.object(IMPORT_PROJECT, "parse_wearable_name", side_effect=legacy_name):
                IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            self.assertTrue((root / "assets" / "sprites" / "anything-shoes001.png").exists())
            for name, content in inputs.items():
                (incoming / name).write_bytes(content)
            catalog = root / "src" / "data" / "sprite-catalog.ts"
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace(
                    '"shoes": "anything-shoes001"', '"shoes": "shoes001"'
                ),
                encoding="utf-8",
            )
            plan = IMPORT_PROJECT.build_plan(root)
            self.assertIn("assets/sprites/anything-shoes001.png", plan["removed"]["assetFiles"])
            self.assertEqual(plan["items"][0]["id"], "shoes001")
            IMPORT_PROJECT.apply_plan(plan, root)
            self.assertFalse((root / "assets" / "sprites" / "anything-shoes001.png").exists())
            self.assertTrue((root / "assets" / "sprites" / "shoes001.png").exists())
            self.assertTrue((root / "public" / "images" / "optimized" / "shoes001.webp").exists())
            self.assertTrue((root / "public" / "images" / "thumbnails" / "shoes001.png").exists())

    def test_replacement_and_incremental_import_use_canonical_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            incoming = create_project(root)
            write_png(incoming / "first_shoes1.png")
            IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
            write_png(incoming / "another_shoes002.png")
            prepare = IMPORT_PROJECT._load_prepare_parser()
            with (
                patch.multiple(
                    prepare,
                    ROOT=root,
                    SPRITES_DIR=root / "assets" / "sprites",
                    PROJECT_CONFIG_PATH=root / "src" / "data" / "project-config.json",
                    CATALOG_PATH=root / "src" / "data" / "sprite-catalog.ts",
                    MANIFEST_PATH=root / "src" / "data" / "sprite-manifest.ts",
                    THUMBNAILS_DIR=root / "public" / "images" / "thumbnails",
                    OPTIMIZED_DIR=root / "public" / "images" / "optimized",
                ),
                patch.object(sys, "argv", [
                    "prepare-sprites.py", str(incoming), "--outfit", "002:shoes=shoes002"
                ]),
                contextlib.redirect_stdout(StringIO()),
                contextlib.redirect_stderr(StringIO()) as errors,
            ):
                result = prepare.main()
            self.assertEqual(result, 0, errors.getvalue())
            for item in ("shoes001", "shoes002"):
                self.assertTrue((root / "assets" / "sprites" / f"{item}.png").is_file())
                self.assertTrue((root / "public" / "images" / "optimized" / f"{item}.webp").is_file())
                self.assertTrue((root / "public" / "images" / "thumbnails" / f"{item}.png").is_file())
            self.assertFalse((incoming / "another_shoes002.png").exists())
            catalog = (root / "src" / "data" / "sprite-catalog.ts").read_text(encoding="utf-8")
            self.assertIn('"shoes": "shoes001"', catalog)
            self.assertIn('shoes: "shoes002"', catalog)
            manifest = (root / "src" / "data" / "sprite-manifest.ts").read_text(encoding="utf-8")
            for item in ("shoes001", "shoes002"):
                self.assertIn(f"assets/sprites/{item}.png", manifest)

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

    def test_invocation_without_dry_run_applies_replacement(self):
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

            self.assertEqual(result, 0, errors.getvalue())
            self.assertIn("Project artwork replaced", output.getvalue())
            self.assertFalse((root / ".tmp" / "body.png").exists())
            self.assertTrue((root / IMPORT_PROJECT.STATE_PATH).exists())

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
