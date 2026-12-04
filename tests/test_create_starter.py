import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "create-starter.py"
ARTWORK_SCRIPT = ROOT / "examples" / "starter-sample" / "install_sample_artwork.py"


class CreateStarterTests(unittest.TestCase):
    def test_import_inputs_backups_lock_and_ownership_are_not_scaffolded(self):
        spec = importlib.util.spec_from_file_location("create_starter", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for relative in (
            ".tmp/body.png",
            ".import-project-example/backups/assets/sprites/body.png",
            ".import-project.lock",
            ".prepare-sprites-example/backups/assets/sprites/body.png",
            "src/data/project-import-state.json",
            "scripts/create-starter.py",
            "tests/test_create_starter.py",
            "examples/starter-sample/README.md",
        ):
            with self.subTest(path=relative):
                self.assertFalse(module._include(Path(relative)))
        self.assertTrue(module._include(Path("scripts/project_import_transaction.py")))
        self.assertFalse(module._include(Path(".env")))
        self.assertFalse(module._include(Path("nested/.env.local")))

    def test_scaffold_copy_uses_tracked_files_and_excludes_environment_files(self):
        spec = importlib.util.spec_from_file_location("create_starter", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "tracked.txt").write_text("tracked", encoding="utf-8")
            (source / ".env").write_text("secret", encoding="utf-8")
            (source / ".env.local").write_text("secret", encoding="utf-8")
            (source / "untracked.txt").write_text("local", encoding="utf-8")
            with (
                patch.object(module, "ROOT", source),
                patch.object(
                    module.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(
                        ["git", "ls-files", "-z"], 0, stdout=b"tracked.txt\0.env\0.env.local\0"
                    ),
                ),
            ):
                module._copy_shared_files(destination)

            self.assertEqual((destination / "tracked.txt").read_text(encoding="utf-8"), "tracked")
            self.assertFalse((destination / ".env").exists())
            self.assertFalse((destination / ".env.local").exists())
            self.assertFalse((destination / "untracked.txt").exists())

    def test_artwork_installer_copies_approved_layers_without_changing_pngs(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            subprocess.run(
                [
                    sys.executable,
                    str(ARTWORK_SCRIPT),
                    "--output-root",
                    str(project),
                ],
                check=True,
                text=True,
            )
            imports = project / "replacement-artwork"
            self.assertEqual(
                {path.name for path in imports.iterdir()},
                {
                    "background.png",
                    "body.png",
                    "sample_dress001.png",
                    "sample_hair001.png",
                    "sample_shoes001.png",
                },
            )
            sources = ROOT / "examples" / "starter-sample" / "replacement-artwork"
            for path in imports.glob("*.png"):
                with Image.open(path) as image:
                    self.assertEqual(image.size, (1024, 1536))
                    self.assertEqual(image.mode, "RGB" if path.name == "background.png" else "RGBA")
                self.assertEqual(path.read_bytes(), (sources / path.name).read_bytes())
            for category in ("dress", "hair", "shoes"):
                name = f"sample_{category}001.png"
                with Image.open(imports / name) as image:
                    self.assertEqual(image.getchannel("A").getextrema()[0], 0)
                    self.assertIsNotNone(image.getchannel("A").getbbox())
            self.assertEqual(
                {path.name for path in (project / "starter-assets").glob("*.png")},
                {
                    "dress__sample-dress001.png",
                    "hair__sample-hair001.png",
                    "shoes__sample-shoes001.png",
                },
            )
            for filename in ("body.png", "background.png"):
                self.assertEqual(
                    (project / "assets" / "sprites" / filename).read_bytes(),
                    (sources / filename).read_bytes(),
                )
            for category in ("dress", "hair", "shoes"):
                source_name = f"sample_{category}001.png"
                incremental_name = f"{category}__sample-{category}001.png"
                self.assertEqual(
                    (project / "starter-assets" / incremental_name).read_bytes(),
                    (sources / source_name).read_bytes(),
                )

    def test_creates_clean_sample_without_ranma_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "new-app"
            subprocess.run(
                [sys.executable, str(SCRIPT), str(destination)],
                check=True,
                capture_output=True,
                text=True,
            )

            artwork_input = destination / ".tmp"
            self.assertTrue(artwork_input.is_dir())
            self.assertEqual(list(artwork_input.iterdir()), [])
            self.assertTrue((destination / "assets" / "sprites" / "body.png").is_file())
            self.assertTrue((destination / "assets" / "sprites" / "background.png").is_file())
            fixture = destination / "replacement-artwork"
            self.assertEqual(
                {path.name for path in fixture.iterdir()},
                {
                    "background.png",
                    "body.png",
                    "sample_dress001.png",
                    "sample_hair001.png",
                    "sample_shoes001.png",
                },
            )
            for path in fixture.glob("*.png"):
                with Image.open(path) as image:
                    self.assertEqual(image.size, (1024, 1536))
                    self.assertEqual(image.mode, "RGB" if path.name == "background.png" else "RGBA")
            for filename in ("body.png", "background.png"):
                self.assertEqual(
                    (destination / "assets" / "sprites" / filename).read_bytes(),
                    (fixture / filename).read_bytes(),
                )
            self.assertFalse((destination / "examples").exists())
            self.assertFalse((destination / "docs").exists())
            self.assertFalse((destination / "scripts" / "create-starter.py").exists())
            self.assertFalse((destination / "tests" / "test_create_starter.py").exists())
            self.assertFalse((destination / "assets" / "sprites" / "hair001.png").exists())
            self.assertFalse((destination / "public" / "images" / "optimized" / "hair001.webp").exists())
            self.assertEqual(
                json.loads((destination / "package.json").read_text(encoding="utf-8"))["name"],
                "dress-up-starter",
            )
            config = json.loads(
                (destination / "src" / "data" / "project-config.json").read_text(encoding="utf-8")
            )
            self.assertEqual(config["identity"]["id"], "sunny-paper-doll")
            self.assertIsNone(config["defaults"]["preferredPresetId"])
            self.assertIsNone(config["defaults"]["initialCategory"])
            self.assertEqual(config["categories"], [])
            self.assertEqual(config["composition"]["layers"], [{"type": "base"}])
            self.assertEqual(config["numberedImport"]["filenameAliases"], [])
            package = json.loads((destination / "package.json").read_text(encoding="utf-8"))
            for name in ("format", "format:check"):
                self.assertNotIn("examples/", package["scripts"][name])
                self.assertNotIn("docs/", package["scripts"][name])
            self.assertEqual(package["scripts"]["import:project"], "python scripts/import-project.py")
            self.assertTrue((destination / "scripts" / "import-project.py").is_file())
            self.assertTrue((destination / "scripts" / "sprite_names.py").is_file())
            self.assertEqual(config["numberedImport"]["triggerCategories"], [])
            self.assertEqual(config["numberedImport"]["defaults"], {})
            catalog = (destination / "src" / "data" / "sprite-catalog.ts").read_text(
                encoding="utf-8"
            )
            self.assertIn("items: []", catalog)
            self.assertIn("outfits: []", catalog)
            manifest = (destination / "src" / "data" / "sprite-manifest.ts").read_text(
                encoding="utf-8"
            )
            self.assertIn('"assets/sprites/body.png"', manifest)
            self.assertIn('"assets/sprites/background.png"', manifest)
            self.assertTrue(
                (destination / "public" / "images" / "optimized" / "body.webp").is_file()
            )
            self.assertTrue(
                (destination / "public" / "images" / "optimized" / "background.webp").is_file()
            )
            for icon in (
                "favicon.svg",
                "favicon.png",
                "favicon.ico",
                "icons/icon-180.png",
                "icons/icon-192.png",
                "icons/icon-512.png",
            ):
                self.assertTrue((destination / "public" / icon).is_file(), icon)
            readme = (destination / "README.md").read_text(encoding="utf-8")
            self.assertIn("## Install and run", readme)
            self.assertIn("npm ci", readme)
            self.assertIn("npm run dev", readme)
            self.assertNotIn("create-starter.py", readme)
            self.assertNotIn("create another app", readme.lower())
            self.assertIn("replacement-artwork", readme)
            self.assertIn("npm run import:project", readme)
            self.assertIn("starts before", readme)
            self.assertIn("Commit `src/data/project-import-state.json`", readme)
            self.assertIn("Artwork replacement does not rename the app", readme)
            self.assertIn("### Add a new outfit manually (end-to-end)", readme)
            self.assertIn("dress__dress002.png", readme)
            self.assertIn("python scripts/prepare-sprites.py .\\.tmp --dry-run", readme)
            self.assertIn("refill `.tmp`", readme)
            self.assertIn("starter has no trigger categories", readme)
            self.assertIn("--reconcile-ownership", readme)
            self.assertIn("composition.layers", readme)
            self.assertNotIn("sunny-day", readme)
            self.assertIn("RECOVERY.txt", readme)
            self.assertIn("byte-for-byte", readme)
            skill = (
                destination / ".github" / "skills" / "add-outfit" / "SKILL.md"
            ).read_text(encoding="utf-8")
            self.assertIn("../../technical-constraints.md", skill)
            self.assertNotIn("docs/architecture.md", skill)
            self.assertFalse((destination / "docs" / "architecture.md").exists())
            constraints = (
                destination / ".github" / "technical-constraints.md"
            ).read_text(encoding="utf-8")
            self.assertIn("trigger categories", constraints)
            self.assertIn("Never copy Ranma artwork", constraints)

            for name in ("body", "background"):
                shutil.copy2(
                    destination / "assets" / "sprites" / f"{name}.png",
                    artwork_input / f"{name}002.png",
                )
            incremental = [sys.executable, "scripts/prepare-sprites.py", ".tmp", "--update-catalog"]
            scene_dry_run = subprocess.run(
                incremental + ["--dry-run"], cwd=destination, check=True,
                capture_output=True, text=True,
            )
            self.assertIn("catalog collection -> bases", scene_dry_run.stdout)
            self.assertIn("catalog collection -> backgrounds", scene_dry_run.stdout)
            self.assertEqual(
                (destination / "src" / "data" / "sprite-catalog.ts").read_text(encoding="utf-8"),
                catalog,
            )
            self.assertTrue((artwork_input / "body002.png").exists())
            subprocess.run(incremental, cwd=destination, check=True, capture_output=True, text=True)
            updated_catalog = (destination / "src" / "data" / "sprite-catalog.ts").read_text(encoding="utf-8")
            for name in ("body", "background"):
                self.assertIn(f'id: "{name}002"', updated_catalog)
                self.assertTrue((destination / "public" / "images" / "optimized" / f"{name}002.webp").is_file())
                self.assertFalse((destination / "public" / "images" / "thumbnails" / f"{name}002.png").exists())
                self.assertFalse((artwork_input / f"{name}002.png").exists())
            self.assertIn("items: []", updated_catalog)
            self.assertIn("outfits: []", updated_catalog)
            shutil.copytree(fixture, artwork_input, dirs_exist_ok=True)
            dry_run = subprocess.run(
                [sys.executable, "scripts/import-project.py", "--dry-run"],
                cwd=destination,
                check=True,
                capture_output=True,
                text=True,
            )
            import_plan = json.loads(dry_run.stdout[dry_run.stdout.index("{") :])
            self.assertEqual(
                [category["id"] for category in import_plan["categories"]],
                ["dress", "hair", "shoes"],
            )
            self.assertEqual(import_plan["defaults"]["preferredPresetId"], "001")
            self.assertFalse((destination / "src" / "data" / "project-import-state.json").exists())

    def test_refuses_existing_destination_without_changing_user_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "existing"
            destination.mkdir()
            sentinel = destination / "keep.txt"
            sentinel.write_text("keep", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(destination)],
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
            self.assertEqual(list(destination.iterdir()), [sentinel])

    def test_artwork_installer_refuses_to_overwrite_existing_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            existing = project / "assets" / "sprites" / "background.png"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"keep")
            result = subprocess.run(
                [sys.executable, str(ARTWORK_SCRIPT), "--output-root", str(project)],
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(existing.read_bytes(), b"keep")
            self.assertFalse((project / "assets" / "sprites" / "body.png").exists())


if __name__ == "__main__":
    unittest.main()
