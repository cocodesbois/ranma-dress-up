import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def load_module():
    optimizer = types.ModuleType("sprite_optimize")
    optimizer.optimize_all = Mock()
    optimizer.png_size = Mock(return_value=(100, 80))
    optimizer.load_manifest = Mock(
        return_value={"document": {"width": 100, "height": 80}, "sprites": {}}
    )

    def stage_new_sprites(source_items, output_directory, manifest_path):
        output_directory.mkdir(parents=True, exist_ok=True)
        sprites = {}
        for _, item_id in source_items:
            output = output_directory / f"{item_id}.webp"
            output.write_bytes(b"optimized")
            sprites[f"assets/sprites/{item_id}.png"] = {
                "file": f"images/optimized/{item_id}.webp",
                "sourceHash": "test",
            }
        return {
            "version": 1,
            "document": {"width": 100, "height": 80},
            "settings": {"scale": 0.5, "quality": 85, "lossless": False},
            "sprites": sprites,
        }

    optimizer.stage_new_sprites = Mock(side_effect=stage_new_sprites)
    optimizer.write_manifest = Mock(
        side_effect=lambda manifest, path, optimized_dir: path.write_text(
            json.dumps(manifest), encoding="utf-8"
        )
    )
    thumbnails = types.ModuleType("thumbnail_utils")
    thumbnails.THUMBNAILS_DIR = Path("thumbnails")
    thumbnails.inspect_png_artwork = Mock(return_value=((100, 80), (4, 8, 20, 30)))

    def write_thumbnail(source_path, item_id, crop_box, output_dir):
        output_dir.mkdir(parents=True, exist_ok=True)
        thumbnail_path = output_dir / f"{item_id}.png"
        thumbnail_path.write_bytes(b"thumbnail")
        return thumbnail_path

    thumbnails.write_thumbnail = Mock(side_effect=write_thumbnail)
    spec = importlib.util.spec_from_file_location(
        "prepare_sprites", SCRIPTS_DIR / "prepare-sprites.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"sprite_optimize": optimizer, "thumbnail_utils": thumbnails}):
        spec.loader.exec_module(module)
    return module, optimizer, thumbnails


def write_project_config(path, numbered_import=None):
    config = {
        "defaults": {"preferredPresetId": "starter", "initialCategory": "capes"},
        "categories": [
            {"id": "capes", "label": "Capes"},
            {"id": "masks", "label": "Masks"},
        ],
        "requiredCategories": ["masks"],
        "requiredCategoryGroups": [["capes"]],
        "incompatibleCategories": [],
        "numberedImport": numbered_import or {
            "filenameAliases": [],
            "triggerCategories": ["masks"],
            "defaults": {},
        },
    }
    path.write_text(json.dumps(config), encoding="utf-8")
    return config


class PrepareSpritesTest(unittest.TestCase):
    def test_legacy_hair_position_migrates_to_item_and_removes_preset_field(self):
        module, _, _ = load_module()
        source = """const catalog: Catalog = {
  items: [{ id: "hair001", category: "hair" }],
  outfits: [{ id: "1", label: "Front", items: { hair: "hair001" }, hairPosition: "front" }]
};"""
        updated = module.migrate_legacy_hair_positions(source)
        items, outfits = module._catalog_arrays(updated)
        self.assertEqual(
            module._record_string_field(updated, items.records[0], "hairPosition"),
            "front",
        )
        self.assertNotIn("hairPosition", outfits.records[0][2])

    def test_legacy_hair_position_rejects_shared_item_implicit_back_conflict(self):
        module, _, _ = load_module()
        source = """const catalog: Catalog = {
  items: [{ id: "hair001", category: "hair" }],
  outfits: [
    { id: "1", label: "Front", items: { hair: "hair001" }, hairPosition: "front" },
    { id: "2", label: "Default back", items: { hair: "hair001" } }
  ]
};"""
        with self.assertRaisesRegex(RuntimeError, 'shared hair item "hair001".*conflicting'):
            module.migrate_legacy_hair_positions(source)

    def test_legacy_hair_position_rejects_invalid_value(self):
        module, _, _ = load_module()
        source = """const catalog: Catalog = {
  items: [{ id: "hair001", category: "hair" }],
  outfits: [{ id: "1", label: "Bad", items: { hair: "hair001" }, hairPosition: "middle" }]
};"""
        with self.assertRaisesRegex(RuntimeError, 'outfit "1": invalid hairPosition'):
            module.migrate_legacy_hair_positions(source)

    def test_incremental_hair_item_defaults_to_back(self):
        module, _, _ = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sprite-catalog.ts"
            path.write_text(
                "const catalog: Catalog = { items: [], outfits: [] };",
                encoding="utf-8",
            )
            category = {"id": "hair", "label": "Hair"}
            module.update_catalog_items(
                path,
                [
                    module.CatalogItemEntry(
                        id="hair001",
                        category="hair",
                        label="Hair 001",
                        source="assets/sprites/hair001.png",
                        thumbnail_source="images/thumbnails/hair001.png",
                        thumbnail=(4, 8, 20, 30),
                    )
                ],
                [category],
                {"categories": [category]},
                [],
            )
            updated = path.read_text(encoding="utf-8")
            items, _ = module._catalog_arrays(updated)
            self.assertEqual(
                module._record_string_field(updated, items.records[0], "hairPosition"),
                "back",
            )

    def test_incremental_import_preserves_migrated_hair_position(self):
        module, _, _ = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sprite-catalog.ts"
            path.write_text(
                """const catalog: Catalog = {
  items: [{ id: "hair001", category: "hair" }],
  outfits: [{ id: "1", label: "Front", items: { hair: "hair001" }, hairPosition: "front" }]
};""",
                encoding="utf-8",
            )
            category = {"id": "hair", "label": "Hair"}
            updated = module.update_catalog_items(
                path,
                [
                    module.CatalogItemEntry(
                        id="hair002",
                        category="hair",
                        label="Hair 002",
                        source="assets/sprites/hair002.png",
                        thumbnail_source="images/thumbnails/hair002.png",
                        thumbnail=(4, 8, 20, 30),
                    )
                ],
                [category],
                {"categories": [category]},
                [],
                write=False,
            )
            items, outfits = module._catalog_arrays(updated)
            positions = {
                module._record_string_field(updated, record, "id"):
                module._record_string_field(updated, record, "hairPosition")
                for record in items.records
                if "hairPosition" in record[2]
            }
            self.assertEqual(positions, {"hair001": "front", "hair002": "back"})
            self.assertNotIn("hairPosition", outfits.records[0][2])

    def test_explicit_addition_to_existing_preset_preserves_text_and_rejects_replacement(self):
        module, _, _ = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sprite-catalog.ts"
            original = """const catalog: Catalog = {
  items: [{ id: "cape001", category: "capes" }, { id: "mask001", category: "masks" }],
  outfits: [{ id: "1", label: "Custom", items: { capes: "cape001" /* keep */ } }]
};"""
            path.write_text(original, encoding="utf-8")
            categories = [{"id": "capes"}, {"id": "masks"}]
            config = {"categories": categories}
            updated = module.update_catalog_items(
                path, [], categories, config, [("001", {"masks": "mask001"})],
                write=False, explicit_outfit_ids={"001"},
            )
            self.assertIn('label: "Custom"', updated)
            self.assertIn('capes: "cape001"', updated)
            self.assertIn('"masks": "mask001"', updated)
            self.assertIn("/* keep */", updated)
            _, outfits = module._catalog_arrays(updated)
            start = outfits.records[0][2]["items"][0]
            fields, _ = module._parse_catalog_object(updated, start)
            self.assertEqual(set(fields), {"capes", "masks"})
            with self.assertRaisesRegex(RuntimeError, "already selects"):
                module.update_catalog_items(
                    path, [], categories, config, [("001", {"capes": "cape002"})],
                    write=False, explicit_outfit_ids={"001"},
                )
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_incremental_items_keep_category_and_id_order(self):
        module, _, _ = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            catalog_path = Path(temporary) / "sprite-catalog.ts"
            catalog_path.write_text(
                """const catalog: Catalog = {
  items: [
    { id: "cape003", category: "capes" },
    { id: "mask001", category: "masks" }
  ],
  outfits: []
};""",
                encoding="utf-8",
            )
            config = {
                "categories": [
                    {"id": "capes", "label": "Capes"},
                    {"id": "masks", "label": "Masks"},
                ]
            }
            module.update_catalog_items(
                catalog_path,
                [
                    module.CatalogItemEntry(
                        id="mask002",
                        category="masks",
                        label="Mask 002",
                        source="assets/sprites/mask002.png",
                        thumbnail_source="images/thumbnails/mask002.png",
                        thumbnail=(4, 8, 20, 30),
                    ),
                    module.CatalogItemEntry(
                        id="cape002",
                        category="capes",
                        label="Cape 002",
                        source="assets/sprites/cape002.png",
                        thumbnail_source="images/thumbnails/cape002.png",
                        thumbnail=(4, 8, 20, 30),
                    ),
                ],
                config["categories"],
                config,
                [],
            )
            updated = catalog_path.read_text(encoding="utf-8")
            items, _ = module._catalog_arrays(updated)
            parsed = module._parse_existing_items(updated, items)

            self.assertEqual(
                [(item.category, item.id) for item in parsed],
                [
                    ("capes", "cape002"),
                    ("capes", "cape003"),
                    ("masks", "mask001"),
                    ("masks", "mask002"),
                ],
            )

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
            manifest_path = root / "sprite-manifest.ts"
            manifest_path.write_text("before manifest", encoding="utf-8")
            thumbnails_dir = root / "thumbnails"
            optimized_dir = root / "optimized"
            module, optimizer, thumbnails = load_module()
            catalog_before = catalog_path.read_text(encoding="utf-8")
            manifest_before = manifest_path.read_text(encoding="utf-8")
            output = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", root / "sprites"),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "CATALOG_PATH", catalog_path),
                patch.object(module, "MANIFEST_PATH", manifest_path),
                patch.object(module, "THUMBNAILS_DIR", thumbnails_dir),
                patch.object(module, "OPTIMIZED_DIR", optimized_dir),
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
            self.assertIn("skipped numbered group 028", snippet)
            self.assertIn("Dry run: no files changed.", snippet)
            self.assertTrue(original.is_file())
            self.assertFalse((root / "sprites").exists())
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_before)
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), manifest_before)
            self.assertFalse(thumbnails_dir.exists())
            self.assertFalse(optimized_dir.exists())
            optimizer.optimize_all.assert_not_called()
            optimizer.stage_new_sprites.assert_not_called()
            thumbnails.write_thumbnail.assert_not_called()
            optimizer.load_manifest.assert_not_called()

    def test_explicit_preset_is_added_without_hair_or_category_assumptions(self):
        catalog_text = """const catalog: Catalog = {
  items: [
    {
      id: "cape-blue001",
      category: "capes",
      placement: sharedSpritePlacement
    },
    {
      id: "mask-red001",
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
                [("001", {"capes": "cape-blue001", "masks": "mask-red001"})],
                write=False,
            )
            self.assertIn('id: "001"', updated)
            self.assertIn('capes: "cape-blue001"', updated)
            self.assertIn('masks: "mask-red001"', updated)
            self.assertNotIn("hair:", updated)
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_text)

            with self.assertRaisesRegex(RuntimeError, 'required category "masks"'):
                module.update_catalog_items(
                    catalog_path,
                    [],
                    config["categories"],
                    config,
                    [("002", {"capes": "cape-blue001"})],
                    write=False,
                )

    def test_numeric_preset_ids_are_supported_without_rewriting_existing_records(self):
        catalog_text = """const catalog: Catalog = {
  // Keep this comment and all custom fields in place.
  items: [
    {
      id: "cape-shared001",
      category: "capes",
      customMetadata: { note: "keep, {this}" },
      placement: sharedSpritePlacement
    },
    {
      id: "mask-red001",
      category: "masks",
      label: "Custom label",
      placement: sharedSpritePlacement
    }
  ],
  projectExtension: { enabled: true },
  outfits: [
    {
      id: "001",
      label: "Keep this label",
      customMetadata: ["legacy"],
      items: { capes: "cape-shared001", masks: "mask-red001" }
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
                        id="cape-new001",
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
                    ("028", {"capes": "cape-new001", "masks": "mask-red001"}),
                    ("002", {"capes": "cape-shared001", "masks": "mask-red001"}),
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
        self.assertIn('id: "002"', updated)
        self.assertIn('capes: "cape-shared001"', updated)
        self.assertIn('capes: "cape-new001"', updated)

    def test_numeric_equivalent_existing_preset_collision_fails_without_writing(self):
        catalog_text = """const catalog: Catalog = {
  items: [
    { id: "cape-blue001", category: "capes", placement: sharedSpritePlacement },
    { id: "mask-red001", category: "masks", placement: sharedSpritePlacement }
  ],
  outfits: [
    { id: "1", label: "Existing", items: { capes: "cape-blue001", masks: "mask-red001" } }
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
                    [("001", {"capes": "cape-blue001", "masks": "mask-red001"})],
                    write=True,
                )

            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_text)

    def test_duplicate_explicit_numeric_ids_are_rejected_after_normalization(self):
        module, _, _ = load_module()
        self.assertEqual(module.parse_outfit_spec("028:capes=cape-blue001")[0], "028")
        self.assertEqual(module.parse_outfit_spec("28:capes=cape-blue001")[0], "28")
        self.assertEqual(module._normalize_outfit_id("0000"), "000")
        self.assertEqual(module._normalize_outfit_id("9" * 100), "9" * 100)
        with self.assertRaisesRegex(RuntimeError, 'Invalid --outfit ID "sunny-day"'):
            module.parse_outfit_spec("sunny-day:capes=cape-blue001")
        with self.assertRaisesRegex(RuntimeError, "must end with ASCII digits"):
            module.parse_outfit_spec("001:capes=cape-blue")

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
                    "--outfit", "28:capes=cape-blue001",
                    "--outfit", "028:capes=cape-blue001",
                ]),
                redirect_stderr(errors),
            ):
                result = module.main()

            self.assertEqual(result, 1)
            self.assertIn("duplicates after numeric ID normalization", errors.getvalue())

    def test_non_numeric_existing_preset_ids_are_rejected(self):
        module, _, _ = load_module()
        catalog_text = """const catalog: Catalog = {
  items: [],
  outfits: [{ id: "sunny-day", label: "Sunny day", items: {} }],
};"""
        _, outfits_array = module._catalog_arrays(catalog_text)

        with self.assertRaisesRegex(
            RuntimeError, 'invalid outfit ID "sunny-day"'
        ):
            module._parse_existing_outfit_ids(catalog_text, outfits_array)

    def test_historical_aliases_are_case_insensitive_and_keep_explicit_item_ids(self):
        module, _, _ = load_module()
        config = {
            "categories": [{"id": "tops"}, {"id": "pants"}],
            "numberedImport": {
                "filenameAliases": [
                    {"alias": "pant", "category": "pants", "itemPrefix": "pants"},
                    {"alias": "pants", "category": "pants", "itemPrefix": "pants"},
                    {"alias": "top", "category": "tops", "itemPrefix": "top"},
                    {"alias": "tops", "category": "tops", "itemPrefix": "top"},
                ]
            }
        }

        self.assertEqual(
            module._parse_import_name("export-TOPS0000.PNG", config),
            ("tops", "top000", "000"),
        )
        self.assertEqual(
            module._parse_import_name("PANTS12345678901234567890.png", config),
            ("pants", "pants12345678901234567890", "12345678901234567890"),
        )
        self.assertEqual(
            module._parse_import_name("tops__custom0004.png", config),
            ("tops", "custom0004", "004"),
        )
        self.assertIsNone(module._parse_import_name("tops__Top028.png", config))
        self.assertIsNone(module._parse_import_name("TOPS__top028.png", config))
        self.assertIsNone(module._parse_import_name("prefixTOP002.png", config))

    def test_configured_aliases_must_be_unique(self):
        module, _, _ = load_module()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "project-config.json"
            config = write_project_config(path, {
                "filenameAliases": [
                    {"alias": "cape", "category": "capes", "itemPrefix": "cape"},
                    {"alias": "cape", "category": "masks", "itemPrefix": "mask"},
                ],
                "triggerCategories": [],
                "defaults": {},
            })

            with self.assertRaisesRegex(RuntimeError, "duplicate filename alias"):
                module.read_project_config(path)

    def test_starter_exports_use_canonical_names(self):
        module, _, _ = load_module()
        project = json.loads(
            (SCRIPTS_DIR.parent / "src" / "data" / "project-config.json").read_text(
                encoding="utf-8"
            )
        )
        if project["identity"]["id"] == "ranma-dress-up":
            self.assertEqual(
                module._parse_import_name("anything_shoes001.png", project),
                ("shoes", "shoes001", "001"),
            )
            self.assertEqual(
                module._parse_import_name("anything_tops001.png", project),
                ("tops", "top001", "001"),
            )
        starter = {"categories": [{"id": "shoes"}], "numberedImport": {"filenameAliases": []}}
        self.assertEqual(
            module._parse_import_name("anything_shoes001.png", starter),
            ("shoes", "shoes001", "001"),
        )
        self.assertEqual(
            module._parse_import_name("shoes__custom001.png", starter),
            ("shoes", "custom001", "001"),
        )

    def test_numbered_groups_merge_explicit_items_defaults_and_skip_non_triggers(self):
        module, _, _ = load_module()
        imported = module.PlannedImport(
            Path("capes__cape028.png"),
            Path("cape028.png"),
            "capes",
            "cape028",
            (1, 2, 10, 12),
            "028",
        )
        skipped = module.PlannedImport(
            Path("masks__mask029.png"),
            Path("mask029.png"),
            "masks",
            "mask029",
            (1, 2, 10, 12),
            "029",
        )
        config = {
            "numberedImport": {
                "triggerCategories": ["capes"],
                "defaults": {"masks": "mask-default001"},
            }
        }

        specs, created, skipped_groups = module._numbered_outfit_specs(
            [imported, skipped],
            [
                ("28", {"masks": "mask-explicit001"}),
                ("029", {"capes": "cape-existing"}),
            ],
            config,
            {
                "mask-default001": "masks",
                "mask-explicit001": "masks",
                "cape-existing": "capes",
            },
        )

        self.assertEqual(
            specs,
            [
                ("028", {"capes": "cape028", "masks": "mask-explicit001"}),
                ("029", {"capes": "cape-existing"}),
            ],
        )
        self.assertEqual(created, ["028"])
        self.assertEqual(skipped_groups, ["029"])

    def test_numbered_groups_reject_category_duplicates_conflicts_and_invalid_defaults(self):
        module, _, _ = load_module()
        first = module.PlannedImport(
            Path("capes__cape028.png"), Path("cape028.png"), "capes",
            "cape028", (1, 2, 10, 12), "028",
        )
        duplicate = module.PlannedImport(
            Path("another__cape028.png"), Path("other.png"), "capes",
            "other", (1, 2, 10, 12), "028",
        )
        config = {
            "numberedImport": {
                "triggerCategories": ["capes"],
                "defaults": {"masks": "not-a-mask"},
            }
        }
        with self.assertRaisesRegex(RuntimeError, "multiple new items"):
            module._numbered_outfit_specs([first, duplicate], [], config, {})
        with self.assertRaisesRegex(RuntimeError, "conflicting with newly imported item"):
            module._numbered_outfit_specs(
                [first], [("028", {"capes": "cape-other"})],
                {"numberedImport": {"triggerCategories": ["capes"], "defaults": {}}},
                {},
            )
        with self.assertRaisesRegex(RuntimeError, "missing or wrong-category"):
            module._numbered_outfit_specs(
                [first], [], config, {"not-a-mask": "capes"}
            )
        with self.assertRaisesRegex(RuntimeError, 'item "not-a-mask"'):
            module._numbered_outfit_specs([first], [], config, {})

    def test_inferred_presets_are_checked_against_project_wardrobe_rules(self):
        module, _, _ = load_module()
        imported = module.PlannedImport(
            Path("capes__cape028.png"), Path("cape028.png"), "capes",
            "cape028", (1, 2, 10, 12), "028",
        )
        catalog_text = """const catalog: Catalog = {
  items: [{ id: "mask-default001", category: "masks", placement: sharedSpritePlacement }],
  outfits: [],
};"""
        config = {
            "requiredCategories": ["masks"],
            "requiredCategoryGroups": [["capes"]],
            "incompatibleCategories": [["capes", "masks"]],
            "numberedImport": {
                "triggerCategories": ["capes"],
                "defaults": {"masks": "mask-default001"},
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            catalog_path = Path(directory) / "sprite-catalog.ts"
            catalog_path.write_text(catalog_text, encoding="utf-8")
            specs, _, _ = module._numbered_outfit_specs(
                [imported], [], config, {"mask-default001": "masks", "cape028": "capes"}
            )
            with self.assertRaisesRegex(RuntimeError, "incompatible categories"):
                module.update_catalog_items(
                    catalog_path,
                    [module.CatalogItemEntry(
                        id="cape028",
                        category="capes",
                        label="Cape 028",
                        source="assets/sprites/cape028.png",
                        thumbnail_source="images/thumbnails/cape028.png",
                        thumbnail=(1, 2, 10, 12),
                    )],
                    [{"id": "capes"}, {"id": "masks"}],
                    config,
                    specs,
                    write=False,
                )

    def test_apply_preserves_sources_and_publishes_the_merged_numbered_preset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            original = source / "capes__cape028.png"
            original.write_bytes(b"original sprite pixels")
            config_path = root / "project-config.json"
            write_project_config(config_path, {
                "filenameAliases": [],
                "triggerCategories": ["capes"],
                "defaults": {"masks": "mask-default001"},
            })
            catalog_path = root / "sprite-catalog.ts"
            catalog_before = """const catalog: Catalog = {
  items: [
    { id: "mask-default001", category: "masks", placement: sharedSpritePlacement },
    { id: "mask-explicit001", category: "masks", placement: sharedSpritePlacement }
  ],
  outfits: [],
};"""
            catalog_path.write_text(catalog_before, encoding="utf-8")
            manifest_path = root / "sprite-manifest.ts"
            manifest_path.write_text("before manifest", encoding="utf-8")
            sprites = root / "sprites"
            sprites.mkdir()
            thumbnails_dir = root / "thumbnails"
            optimized_dir = root / "optimized"
            module, optimizer, thumbnails = load_module()
            optimizer.load_manifest.return_value = {
                "document": {"width": 100, "height": 80}, "sprites": {}
            }
            dry_output = StringIO()
            output = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", sprites),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "CATALOG_PATH", catalog_path),
                patch.object(module, "MANIFEST_PATH", manifest_path),
                patch.object(module, "THUMBNAILS_DIR", thumbnails_dir),
                patch.object(module, "OPTIMIZED_DIR", optimized_dir),
                patch.object(module, "ROOT", root),
                patch.object(module, "inspect_png_artwork", return_value=((100, 80), (4, 8, 20, 30))),
                patch.object(sys, "argv", [
                    "prepare-sprites.py", str(source), "--dry-run", "--update-catalog",
                    "--outfit", "28:masks=mask-explicit001",
                ]) as argv,
            ):
                with redirect_stdout(dry_output):
                    dry_result = module.main()
                self.assertEqual(dry_result, 0)
                self.assertTrue(original.is_file())
                self.assertFalse((sprites / "cape028.png").exists())
                self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_before)
                self.assertEqual(manifest_path.read_text(encoding="utf-8"), "before manifest")
                argv[:] = [
                    "prepare-sprites.py", str(source), "--update-catalog",
                    "--outfit", "28:masks=mask-explicit001",
                ]
                with redirect_stdout(output):
                    result = module.main()

            self.assertEqual(result, 0)
            dry_plan = [
                line for line in dry_output.getvalue().splitlines()
                if line.startswith(("capes__cape028.png ->", "  preset ->", "  numbered group ->"))
            ]
            applied_plan = [
                line for line in output.getvalue().splitlines()
                if line.startswith(("capes__cape028.png ->", "  preset ->", "  numbered group ->"))
            ]
            self.assertEqual(dry_plan, applied_plan)
            self.assertEqual(original.read_bytes(), b"original sprite pixels")
            self.assertEqual((sprites / "cape028.png").read_bytes(), original.read_bytes())
            self.assertTrue((thumbnails_dir / "cape028.png").is_file())
            self.assertEqual((optimized_dir / "cape028.webp").read_bytes(), b"optimized")
            updated = catalog_path.read_text(encoding="utf-8")
            self.assertIn('id: "028"', updated)
            self.assertIn('masks: "mask-explicit001"', updated)
            self.assertNotIn('masks: "mask-default001"', updated.split("outfits:", 1)[1])
            self.assertIn("Source PNGs remain unchanged", output.getvalue())
            optimizer.optimize_all.assert_not_called()
            thumbnails.write_thumbnail.assert_called_once()

    def test_optimization_failure_during_staging_leaves_all_project_files_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            original = source / "capes__cape028.png"
            original.write_bytes(b"original sprite pixels")
            config_path = root / "project-config.json"
            write_project_config(config_path, {
                "filenameAliases": [],
                "triggerCategories": ["capes"],
                "defaults": {"masks": "mask-default001"},
            })
            catalog_path = root / "sprite-catalog.ts"
            catalog_before = """const catalog: Catalog = {
  items: [{ id: "mask-default001", category: "masks", placement: sharedSpritePlacement }],
  outfits: [],
};"""
            catalog_path.write_text(catalog_before, encoding="utf-8")
            manifest_path = root / "sprite-manifest.ts"
            manifest_before = "before manifest"
            manifest_path.write_text(manifest_before, encoding="utf-8")
            sprites = root / "sprites"
            sprites.mkdir()
            thumbnails_dir = root / "thumbnails"
            optimized_dir = root / "optimized"
            module, optimizer, _ = load_module()
            optimizer.load_manifest.return_value = {
                "document": {"width": 100, "height": 80}, "sprites": {}
            }
            errors = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", sprites),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "CATALOG_PATH", catalog_path),
                patch.object(module, "MANIFEST_PATH", manifest_path),
                patch.object(module, "THUMBNAILS_DIR", thumbnails_dir),
                patch.object(module, "OPTIMIZED_DIR", optimized_dir),
                patch.object(module, "ROOT", root),
                patch.object(module, "inspect_png_artwork", return_value=((100, 80), (4, 8, 20, 30))),
                patch.object(module, "stage_new_sprites", side_effect=RuntimeError("injected optimization failure")),
                patch.object(sys, "argv", ["prepare-sprites.py", str(source), "--update-catalog"]),
                redirect_stderr(errors),
            ):
                result = module.main()

            self.assertEqual(result, 1)
            self.assertIn("injected optimization failure", errors.getvalue())
            self.assertEqual(original.read_bytes(), b"original sprite pixels")
            self.assertFalse((sprites / "cape028.png").exists())
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_before)
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), manifest_before)
            self.assertEqual(list(thumbnails_dir.iterdir()) if thumbnails_dir.exists() else [], [])
            self.assertEqual(list(optimized_dir.iterdir()) if optimized_dir.exists() else [], [])

    def test_project_tmp_consumes_only_imported_pngs_after_success(self):
        for scenario in ("success", "failure", "changed"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / ".tmp"
                source.mkdir()
                original = source / "capes__cape028.png"
                original.write_bytes(b"original sprite pixels")
                (source / "notes.txt").write_text("keep", encoding="utf-8")
                config = root / "project-config.json"
                project_config = write_project_config(config, {
                    "filenameAliases": [], "triggerCategories": ["capes"], "defaults": {},
                })
                project_config["requiredCategories"] = []
                config.write_text(json.dumps(project_config), encoding="utf-8")
                catalog = root / "sprite-catalog.ts"
                catalog.write_text(
                    "const catalog: Catalog = { items: [], outfits: [] };", encoding="utf-8"
                )
                manifest = root / "sprite-manifest.ts"
                manifest.write_text("before manifest", encoding="utf-8")
                sprites = root / "sprites"
                sprites.mkdir()
                module, optimizer, _ = load_module()
                optimizer.load_manifest.return_value = {
                    "document": {"width": 100, "height": 80}, "sprites": {}
                }
                publish = module._publish_transaction

                def publish_then_edit(*args):
                    publish(*args)
                    original.write_bytes(b"external edit")

                with (
                    patch.multiple(
                        module, ROOT=root, SPRITES_DIR=sprites, PROJECT_CONFIG_PATH=config,
                        CATALOG_PATH=catalog, MANIFEST_PATH=manifest,
                        THUMBNAILS_DIR=root / "thumbnails", OPTIMIZED_DIR=root / "optimized",
                    ),
                    patch.object(module, "inspect_png_artwork", return_value=((100, 80), (4, 8, 20, 30))),
                    patch.object(sys, "argv", ["prepare-sprites.py", str(source), "--dry-run"]),
                    redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors,
                ):
                    self.assertEqual(module.main(), 0)
                    self.assertEqual(original.read_bytes(), b"original sprite pixels")
                    sys.argv.remove("--dry-run")
                    if scenario == "failure":
                        with patch.object(module, "stage_new_sprites", side_effect=RuntimeError("failed")):
                            self.assertEqual(module.main(), 1)
                        self.assertEqual(original.read_bytes(), b"original sprite pixels")
                    elif scenario == "changed":
                        with patch.object(module, "_publish_transaction", side_effect=publish_then_edit):
                            self.assertEqual(module.main(), 1)
                        self.assertEqual(original.read_bytes(), b"external edit")
                        self.assertIn("Import completed, but .tmp cleanup failed", errors.getvalue())
                        self.assertTrue((sprites / "cape028.png").exists())
                    else:
                        self.assertEqual(module.main(), 0)
                        self.assertFalse(original.exists())
                        self.assertEqual((sprites / "cape028.png").read_bytes(), b"original sprite pixels")
                    self.assertEqual((source / "notes.txt").read_text(encoding="utf-8"), "keep")

    def test_partial_publication_failure_rolls_back_catalog_assets_and_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "exports"
            source.mkdir()
            original = source / "capes__cape028.png"
            original.write_bytes(b"original sprite pixels")
            config_path = root / "project-config.json"
            write_project_config(config_path, {
                "filenameAliases": [],
                "triggerCategories": ["capes"],
                "defaults": {"masks": "mask-default001"},
            })
            catalog_path = root / "sprite-catalog.ts"
            catalog_before = """const catalog: Catalog = {
  items: [{ id: "mask-default001", category: "masks", placement: sharedSpritePlacement }],
  outfits: [],
};"""
            catalog_path.write_text(catalog_before, encoding="utf-8")
            manifest_path = root / "sprite-manifest.ts"
            manifest_before = "before manifest"
            manifest_path.write_text(manifest_before, encoding="utf-8")
            sprites = root / "sprites"
            sprites.mkdir()
            thumbnails_dir = root / "thumbnails"
            optimized_dir = root / "optimized"
            module, optimizer, _ = load_module()
            optimizer.load_manifest.return_value = {
                "document": {"width": 100, "height": 80}, "sprites": {}
            }
            actual_replace = os.replace

            def fail_manifest_replace(staged, destination):
                if Path(destination) == manifest_path:
                    raise OSError("injected manifest publication failure")
                actual_replace(staged, destination)

            errors = StringIO()
            with (
                patch.object(module, "SPRITES_DIR", sprites),
                patch.object(module, "PROJECT_CONFIG_PATH", config_path),
                patch.object(module, "CATALOG_PATH", catalog_path),
                patch.object(module, "MANIFEST_PATH", manifest_path),
                patch.object(module, "THUMBNAILS_DIR", thumbnails_dir),
                patch.object(module, "OPTIMIZED_DIR", optimized_dir),
                patch.object(module, "ROOT", root),
                patch.object(module, "inspect_png_artwork", return_value=((100, 80), (4, 8, 20, 30))),
                patch.object(module.os, "replace", side_effect=fail_manifest_replace),
                patch.object(sys, "argv", ["prepare-sprites.py", str(source), "--update-catalog"]),
                redirect_stderr(errors),
            ):
                result = module.main()

            self.assertEqual(result, 1)
            self.assertIn("all published changes were rolled back", errors.getvalue())
            self.assertIn("injected manifest publication failure", errors.getvalue())
            self.assertEqual(original.read_bytes(), b"original sprite pixels")
            self.assertFalse((sprites / "cape028.png").exists())
            self.assertEqual(catalog_path.read_text(encoding="utf-8"), catalog_before)
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), manifest_before)
            self.assertEqual(list(thumbnails_dir.iterdir()) if thumbnails_dir.exists() else [], [])
            self.assertEqual(list(optimized_dir.iterdir()) if optimized_dir.exists() else [], [])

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
            existing = sprites / "CAPE-BLUE.png"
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
            self.assertIn('Source path collision for capes__cape-blue.png: "CAPE-BLUE.png"', errors.getvalue())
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
