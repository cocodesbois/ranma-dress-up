import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
            self.assertEqual(config["defaults"]["preferredPresetId"], "001")
            self.assertEqual(config["numberedImport"]["filenameAliases"], [])
            package = json.loads((destination / "package.json").read_text(encoding="utf-8"))
            for name in ("format", "format:check"):
                self.assertNotIn("examples/", package["scripts"][name])
            self.assertEqual(package["scripts"]["import:project"], "python scripts/import-project.py")
            self.assertTrue((destination / "scripts" / "import-project.py").is_file())
            self.assertEqual(config["numberedImport"]["triggerCategories"], ["dress", "shoes"])
            self.assertEqual(
                [category["id"] for category in config["categories"]],
                ["dress", "hair", "shoes"],
            )
            self.assertEqual(config["numberedImport"]["defaults"], {})
            readme = (destination / "README.md").read_text(encoding="utf-8")
            self.assertIn("replacement-artwork", readme)
            self.assertIn("npm run import:project", readme)
            self.assertIn("Artwork replacement does not rename the app", readme)
            self.assertIn("### Add a new outfit manually (end-to-end)", readme)
            self.assertIn("dress__dress002.png", readme)
            self.assertIn("python scripts/prepare-sprites.py .\\new-outfit --dry-run --update-catalog", readme)
            self.assertIn("Complete replacement clears the trigger categories.", readme)
            self.assertIn("recorded asset ownership", readme)
            self.assertEqual(
                (destination / "docs" / "starter-setup.md").read_text(encoding="utf-8"),
                readme,
            )
            self.assertIn("composition.layers", readme)
            self.assertNotIn("sunny-day", readme)
            self.assertIn("RECOVERY.txt", readme)
            self.assertIn("byte-for-byte", readme)
            constraints = (
                destination / ".github" / "technical-constraints.md"
            ).read_text(encoding="utf-8")
            self.assertIn("trigger categories", constraints)
            self.assertIn("Never copy Ranma artwork", constraints)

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
