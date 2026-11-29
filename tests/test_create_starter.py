import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "create-starter.py"
ARTWORK_SCRIPT = ROOT / "examples" / "starter-sample" / "create_artwork.py"


class CreateStarterTests(unittest.TestCase):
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
            self.assertTrue((destination / "starter-assets" / "tops__sun-shirt.png").is_file())
            self.assertTrue(
                (destination / "starter-assets-numbered" / "tops__sun-shirt028.png").is_file()
            )
            self.assertTrue(
                (destination / "starter-assets-numbered" / "bottoms__leaf-skirt028.png").is_file()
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
            self.assertEqual(config["numberedImport"]["filenameAliases"], [])
            self.assertEqual(
                config["numberedImport"]["triggerCategories"], ["bottoms", "tops"]
            )
            self.assertEqual(config["numberedImport"]["defaults"], {})
            readme = (destination / "README.md").read_text(encoding="utf-8")
            self.assertIn("starter-assets-numbered", readme)
            self.assertIn('--outfit "028:hair=cloud-curls,accessories=star-pin"', readme)
            self.assertIn('--outfit "sunny-day:hair=cloud-curls', readme)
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
