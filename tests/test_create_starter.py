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
ARTWORK_SCRIPT = ROOT / "examples" / "starter-sample" / "create_artwork.py"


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
        ):
            with self.subTest(path=relative):
                self.assertFalse(module._include(Path(relative)))
        self.assertTrue(module._include(Path("scripts/project_import_transaction.py")))

    def test_artwork_generator_numbers_the_single_sample_outfit(self):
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
                    "character_accessories001.png",
                    "character_hair001.png",
                    "character_pants001.png",
                    "character_shoes001.png",
                    "character_tops001.png",
                },
            )
            for path in imports.glob("*.png"):
                with Image.open(path) as image:
                    self.assertEqual(image.size, (480, 720))
                    self.assertEqual(image.mode, "RGBA")
            for category in ("accessories", "hair", "pants", "shoes", "tops"):
                self.assertTrue(
                    (imports / f"character_{category}001.png").is_file()
                )
                with Image.open(imports / f"character_{category}001.png") as image:
                    self.assertEqual(image.getchannel("A").getextrema()[0], 0)
                    self.assertIsNotNone(image.getchannel("A").getbbox())
            self.assertEqual(
                {path.name for path in (project / "starter-assets").glob("*.png")},
                {
                    "accessories__sample-accessories001.png",
                    "hair__sample-hair001.png",
                    "pants__sample-pants001.png",
                    "shoes__sample-shoes001.png",
                    "tops__sample-tops001.png",
                },
            )
            with Image.open(project / "assets" / "branding" / "starter-icon.png") as icon:
                self.assertEqual(icon.size, (256, 256))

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
                    "character_accessories001.png",
                    "character_hair001.png",
                    "character_pants001.png",
                    "character_shoes001.png",
                    "character_tops001.png",
                },
            )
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
            self.assertEqual(package["scripts"]["import:project"], "python scripts/import-project.py")
            self.assertTrue((destination / "scripts" / "import-project.py").is_file())
            self.assertEqual(config["numberedImport"]["triggerCategories"], ["pants", "tops"])
            self.assertEqual(config["numberedImport"]["defaults"], {})
            readme = (destination / "README.md").read_text(encoding="utf-8")
            self.assertIn("replacement-artwork", readme)
            self.assertIn("npm run import:project", readme)
            self.assertIn("Artwork replacement does not rename the app", readme)
            self.assertIn("advanced incremental alternative", readme)
            self.assertIn("composition.layers", readme)
            self.assertNotIn("sunny-day", readme)
            self.assertIn("RECOVERY.txt", readme)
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

    def test_artwork_generator_refuses_to_overwrite_existing_files(self):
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
