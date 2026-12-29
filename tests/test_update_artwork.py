import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from test_import_project import IMPORT_PROJECT, ROOT, THUMBNAILS_MODULE, active_files, create_project, write_png

SPEC = importlib.util.spec_from_file_location("update_artwork", ROOT / "scripts" / "update-artwork.py")
UPDATE = importlib.util.module_from_spec(SPEC)
with patch.dict(sys.modules, {"thumbnail_utils": THUMBNAILS_MODULE}):
    SPEC.loader.exec_module(UPDATE)


def fixture(root):
    """Create an owned project with a shared item and an independently numbered preset."""
    incoming = create_project(root)
    for name in ("x_pants001.png", "x_pants004.png", "x_hair001.png", "x_hat001.png"):
        write_png(incoming / name)
    IMPORT_PROJECT.apply_plan(IMPORT_PROJECT.build_plan(root), root)
    catalog_path = root / "src/data/sprite-catalog.ts"
    text = catalog_path.read_text(encoding="utf-8")
    _, outfits = UPDATE.prepare._catalog_arrays(text)
    text = UPDATE.prepare._append_array_records(
        text, outfits, [UPDATE.prepare._format_catalog_outfit("005", {"pants": "pants004", "hair": "hair001"})]
    )
    catalog_path.write_text(text, encoding="utf-8")
    return incoming


class UpdateArtworkTests(unittest.TestCase):
    def test_partial_update_preserves_paths_shared_items_and_ownership(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            catalog = root / "src/data/sprite-catalog.ts"
            manifest = root / "src/data/sprite-manifest.ts"
            old_path = "assets/sprites/pants004.png"
            new_path = "assets/sprites/trousers.png"
            (root / old_path).rename(root / new_path)
            for path in (catalog, manifest):
                path.write_text(path.read_text(encoding="utf-8").replace(old_path, new_path), encoding="utf-8")
            state_path = root / "src/data/project-import-state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["assets"][new_path] = state["assets"].pop(old_path)
            old_thumb = "public/images/thumbnails/pants004.png"
            new_thumb = "public/images/thumbnails/custom-pants.png"
            (root / old_thumb).rename(root / new_thumb)
            state["assets"][new_thumb] = state["assets"].pop(old_thumb)
            text = catalog.read_text(encoding="utf-8")
            items, _ = UPDATE.prepare._catalog_arrays(text)
            item = next(record for record in items.records
                        if UPDATE.prepare._record_string_field(text, record, "id") == "pants004")
            changes = [
                (*item[2]["label"][:2], '"Special trousers"'),
                (*item[2]["placement"][:2], "{ x: 2, y: 3, scale: 1, regX: 0, regY: 0 }"),
                (*item[2]["thumbnailSource"][:2], '"images/thumbnails/custom-pants.png"'),
            ]
            for start, end, value in sorted(changes, reverse=True):
                text = text[:start] + value + text[end:]
            catalog.write_text(text, encoding="utf-8")
            state_path.write_text(json.dumps(state), encoding="utf-8")

            image = Image.new("RGBA", (20, 30))
            image.paste((0, 0, 255, 255), (3, 5, 9, 15))
            image.save(incoming / "x_pants004.png")
            write_png(incoming / "x_hat007.png")
            (incoming / "notes.txt").write_text("keep", encoding="utf-8")
            before = active_files(root)
            plan = UPDATE.build_plan(root, "0005")
            self.assertEqual(active_files(root), before)
            self.assertEqual(plan["selectionsAdded"], {"hat": "hat007"})
            self.assertEqual(next(i for i in plan["items"] if i["id"] == "pants004")["source"], new_path)
            self.assertIn("005", next(i for i in plan["items"] if i["id"] == "pants004")["referencedByOutfits"])
            self.assertIn("004", next(i for i in plan["items"] if i["id"] == "pants004")["referencedByOutfits"])
            UPDATE.apply_plan(plan, root)
            self.assertFalse((incoming / "x_pants004.png").exists())
            self.assertTrue((incoming / "notes.txt").exists())
            self.assertFalse((root / old_path).exists())
            self.assertEqual((root / new_path).read_bytes(), before[".tmp/x_pants004.png"])
            text = catalog.read_text(encoding="utf-8")
            self.assertIn("pants004", text)
            self.assertIn("hat007", text)
            self.assertIn("Special trousers", text)
            self.assertIn("custom-pants.png", text)
            self.assertIn("x: 2, y: 3, scale: 1", text)
            self.assertTrue((root / new_thumb).is_file())
            self.assertFalse((root / old_thumb).exists())
            self.assertIn("x: 3, y: 5, width: 6, height: 10", text)
            self.assertEqual(json.loads((root / "src/data/project-config.json").read_text()), json.loads(before["src/data/project-config.json"]))
            generated = UPDATE.project._parse_manifest(manifest)
            self.assertEqual(generated["sprites"][new_path]["x"], 3)
            self.assertEqual(generated["sprites"]["assets/sprites/hair001.png"],
                             plan["manifest"]["sprites"]["assets/sprites/hair001.png"])
            for name in ("body.png", "background.png", "x_pants001.png", "x_pants004.png", "x_hair001.png", "x_hat001.png", "x_hat007.png"):
                write_png(incoming / name)
            replacement = IMPORT_PROJECT.build_plan(root)
            self.assertEqual(replacement["adoptedAssetFiles"], [])
            IMPORT_PROJECT.apply_plan(replacement, root)
            self.assertIn("Special trousers", catalog.read_text(encoding="utf-8"))

    def test_failures_retain_inputs_and_existing_files(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            cases = [
                (("x_unknown007.png",), "unknown category"),
                (("x_hat007.png", "hat__other007.png"), "multiple items"),
                (("x_pants004.png", "pants__pants004.png"), "multiple inputs"),
            ]
            for names, message in cases:
                with self.subTest(message=message):
                    for name in names:
                        write_png(incoming / name)
                    before = active_files(root)
                    with self.assertRaisesRegex(RuntimeError, message):
                        UPDATE.build_plan(root, "005")
                    self.assertEqual(active_files(root), before)
                    for name in names:
                        (incoming / name).unlink()
            write_png(incoming / "x_pants007.png")
            with self.assertRaisesRegex(RuntimeError, "already selects"):
                UPDATE.build_plan(root, "005")
            (incoming / "x_pants007.png").unlink()
            write_png(incoming / "x_pants001.png")
            with self.assertRaisesRegex(RuntimeError, "already selects"):
                UPDATE.build_plan(root, "005")
            (incoming / "x_pants001.png").unlink()
            write_png(incoming / "x_hat007.png", size=(10, 10))
            with self.assertRaisesRegex(RuntimeError, "canvas dimensions"):
                UPDATE.build_plan(root, "005")

    def test_existing_unselected_item_is_added_to_target_outfit(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            write_png(incoming / "x_hat001.png")
            plan = UPDATE.build_plan(root, "005")
            self.assertEqual(plan["selectionsAdded"], {"hat": "hat001"})
            UPDATE.apply_plan(plan, root)
            text = (root / "src/data/sprite-catalog.ts").read_text(encoding="utf-8")
            _, outfits = UPDATE.prepare._catalog_arrays(text)
            record = next(record for record in outfits.records
                          if UPDATE.prepare._record_string_field(text, record, "id") == "005")
            self.assertEqual(UPDATE.prepare._read_outfit_items(text, record)["hat"], "hat001")

    def test_untracked_project_adopts_active_art_and_replaces_scene(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            (root / "src/data/project-import-state.json").unlink()
            write_png(incoming / "body.png")
            write_png(incoming / "x_hat007.png")
            plan = UPDATE.build_plan(root, "005")
            self.assertIn("assets/sprites/hair001.png", plan["owned"])
            UPDATE.apply_plan(plan, root)
            state = json.loads((root / "src/data/project-import-state.json").read_text())
            self.assertIn("assets/sprites/hair001.png", state["assets"])
            for name in ("body.png", "background.png", "x_pants001.png", "x_pants004.png", "x_hair001.png", "x_hat001.png", "x_hat007.png"):
                write_png(incoming / name)
            self.assertEqual(IMPORT_PROJECT.build_plan(root)["adoptedAssetFiles"], [])

    @unittest.skipUnless((ROOT / "scripts/create-starter.py").exists(), "starter generator is not included in generated projects")
    def test_generated_starter_includes_command_and_excludes_recovery(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            target = Path(folder) / "starter"
            target.mkdir()
            spec = importlib.util.spec_from_file_location("starter", ROOT / "scripts/create-starter.py")
            starter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(starter)
            real_run = subprocess.run

            def tracked_with_new_script(*args, **kwargs):
                result = real_run(*args, **kwargs)
                result.stdout += b"scripts/update-artwork.py\0"
                return result

            with patch.object(starter.subprocess, "run", side_effect=tracked_with_new_script):
                starter._copy_shared_files(target)
            starter._copy_sample(target)
            starter._generate_starter_assets(target)
            starter._rename_package(target)
            self.assertTrue((target / "scripts/update-artwork.py").is_file())
            for name in (".tmp/file.png", ".import-project-123/journal.json",
                         ".import-project.lock", ".prepare-sprites-123/RECOVERY.txt"):
                self.assertFalse(starter._include(Path(name)))
            self.assertFalse(any(target.glob(".import-project-*")))
            self.assertFalse((target / ".import-project.lock").exists())
            command = subprocess.run(
                ["npm.cmd" if sys.platform == "win32" else "npm", "run", "update:artwork", "--", "--outfit", "005", "--dry-run"],
                cwd=target, capture_output=True, text=True,
            )
            self.assertNotEqual(command.returncode, 0)
            self.assertIn("Outfit", command.stderr)
            self.assertNotIn("can't open file", command.stderr)

    def test_publication_failure_rolls_back_and_keeps_inputs(self):
        import project_import_transaction as transaction

        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            write_png(incoming / "x_hat007.png")
            plan = UPDATE.build_plan(root, "005")
            before = active_files(root)
            original = transaction._write_target
            calls = 0

            def fail_second(staged, target):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("injected failure")
                original(staged, target)

            with patch.object(transaction, "_write_target", side_effect=fail_second):
                with self.assertRaisesRegex(RuntimeError, "rolled back"):
                    UPDATE.apply_plan(plan, root)
            self.assertEqual(active_files(root), before)
            self.assertTrue((incoming / "x_hat007.png").exists())

    def test_changed_ownership_and_stale_plan_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            write_png(incoming / "x_hat007.png")
            plan = UPDATE.build_plan(root, "005")
            write_png(incoming / "x_hat007.png", size=(21, 30))
            with self.assertRaisesRegex(RuntimeError, "changed since planning"):
                UPDATE.apply_plan(plan, root)
            write_png(root / "assets/sprites/hair001.png", size=(21, 30))
            with self.assertRaisesRegex(RuntimeError, "changed externally"):
                UPDATE.build_plan(root, "005")

    def test_pending_incremental_recovery_blocks_update(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            incoming = fixture(root)
            write_png(incoming / "x_hat007.png")
            (root / ".prepare-sprites-recovery").mkdir()
            with self.assertRaisesRegex(RuntimeError, "recovery"):
                UPDATE.build_plan(root, "005")


if __name__ == "__main__":
    unittest.main()
