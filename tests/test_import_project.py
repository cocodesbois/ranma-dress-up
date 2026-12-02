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
  background: { source: "assets/sprites/background.png" },
  base: {
    id: "body",
    label: "Sample",
    source: "assets/sprites/body.png",
    placement: sharedSpritePlacement
  },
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
            text = (root / "src" / "data" / "sprite-catalog.ts").read_text()
            self.assertIn('id: "extra002"', text)
            self.assertIn('"top001"', text)
            with self.assertRaisesRegex(RuntimeError, "ownership is ambiguous"):
                IMPORT_PROJECT.build_plan(root)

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
