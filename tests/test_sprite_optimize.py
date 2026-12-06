import importlib
import json
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
sprite_optimize = importlib.import_module("sprite_optimize")


def write_png_header(path, width, height):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", width, height))


class SpriteOptimizeTest(unittest.TestCase):
    def test_manifest_text_emits_typescript_object_literal(self):
        manifest = {
            "version": 1,
            "document": {"width": 100, "height": 80},
            "settings": {"scale": 0.5, "quality": 85, "lossless": False},
            "sprites": {
                "assets/sprites/cape.png": {
                    "file": "images/optimized/cape.webp",
                    "x": 1,
                    "y": 2,
                    "width": 3,
                    "height": 4,
                    "sourceHash": "abc",
                }
            },
        }

        text = sprite_optimize.manifest_text(manifest)

        self.assertIn("const spriteManifest: Types.SpriteManifest = {", text)
        self.assertIn("version: 1,", text)
        self.assertIn("document: {", text)
        self.assertIn('"assets/sprites/cape.png": {', text)
        self.assertIn("file: \"images/optimized/cape.webp\",", text)
        self.assertNotIn('"version": 1', text)

    def test_load_manifest_accepts_typescript_object_literal_format(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / "sprite-manifest.ts"
            manifest_path.write_text(
                """// Generated
const spriteManifest: Types.SpriteManifest = {
  version: 1,
  document: {
    width: 3322,
    height: 3254,
  },
  settings: {
    scale: 0.5,
    quality: 85,
    lossless: false,
  },
  sprites: {
    "assets/sprites/background.png": {
      file: "images/optimized/background.webp",
      x: 0,
      y: 0,
      width: 3322,
      height: 3254,
      sourceHash: "abc123",
    },
  },
};
export default spriteManifest;
""",
                encoding="utf-8",
            )

            manifest = sprite_optimize.load_manifest(manifest_path)

            self.assertEqual(manifest["version"], 1)
            self.assertEqual(manifest["document"]["width"], 3322)
            self.assertIn("assets/sprites/background.png", manifest["sprites"])
            self.assertEqual(
                manifest["sprites"]["assets/sprites/background.png"]["file"],
                "images/optimized/background.webp",
            )

    def test_stages_new_sprite_and_merges_manifest_without_writing_live_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "incoming.png"
            source.write_bytes(b"fixture source")
            output = root / "optimized"
            manifest_path = root / "sprite-manifest.ts"
            original_manifest = {
                "version": 1,
                "document": {"width": 400, "height": 700},
                "settings": {"scale": 0.5, "quality": 85, "lossless": False},
                "sprites": {
                    "assets/sprites/existing.png": {
                        "file": "images/optimized/existing.webp",
                        "sourceHash": "existing-hash",
                    }
                },
            }
            manifest_path.write_text(
                "// generated\n" + json.dumps(original_manifest),
                encoding="utf-8",
            )
            manifest_before = manifest_path.read_text(encoding="utf-8")
            worker_args = []

            def optimize_one(args):
                worker_args.append(args)
                return args[7], {
                    "file": args[9],
                    "sourceHash": "new-hash",
                }, "staged fixture"

            with (
                patch.dict(sys.modules, {"PIL": types.ModuleType("PIL")}),
                patch.object(sprite_optimize, "_optimize_one", side_effect=optimize_one),
            ):
                updated = sprite_optimize.stage_new_sprites(
                    [(source, "cape-new")], output, manifest_path, log=lambda _: None
                )

            self.assertEqual(
                updated["sprites"]["assets/sprites/existing.png"],
                original_manifest["sprites"]["assets/sprites/existing.png"],
            )
            self.assertEqual(
                updated["sprites"]["assets/sprites/cape-new.png"]["file"],
                "images/optimized/cape-new.webp",
            )
            self.assertEqual(worker_args[0][4], output)
            self.assertEqual(worker_args[0][8], "cape-new")
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), manifest_before)

    def test_generates_and_rechecks_project_sprites_repeatably(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "assets" / "sprites" / "cape-blue.png"
            write_png_header(source, 400, 700)
            public = root / "public"
            optimized = public / "images" / "optimized"
            manifest = root / "src" / "data" / "sprite-manifest.ts"
            generated = []

            def optimize_one(args):
                image_path = Path(args[0])
                output = optimized / f"{image_path.stem}.webp"
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"fixture webp")
                entry = {
                    "file": output.relative_to(public).as_posix(),
                    "x": 12,
                    "y": 24,
                    "width": 80,
                    "height": 120,
                    "sourceHash": sprite_optimize.file_hash(image_path),
                }
                generated.append(output)
                return sprite_optimize.relative_source(image_path), entry, "fixture generated"

            pil = types.ModuleType("PIL")
            with (
                patch.dict(sys.modules, {"PIL": pil}),
                patch.object(sprite_optimize, "ROOT", root),
                patch.object(sprite_optimize, "PUBLIC_DIR", public),
                patch.object(sprite_optimize, "SPRITES_DIR", source.parent),
                patch.object(sprite_optimize, "OPTIMIZED_DIR", optimized),
                patch.object(sprite_optimize, "MANIFEST_PATH", manifest),
                patch.object(sprite_optimize, "validate_pending_images", return_value=[]),
                patch.object(sprite_optimize, "_optimize_one", side_effect=optimize_one),
            ):
                self.assertTrue(sprite_optimize.optimize_all(jobs=1, log=lambda _: None))
                self.assertEqual(sprite_optimize.check(), [])
                self.assertTrue(sprite_optimize.optimize_all(jobs=1, log=lambda _: None))
                self.assertEqual(sprite_optimize.check(), [])

            self.assertTrue(generated[0].is_file())
            self.assertIn("assets/sprites/cape-blue.png", manifest.read_text(encoding="utf-8"))
            self.assertEqual(len(generated), 1)

    def test_preflight_reports_transparent_artwork_before_optimization(self):
        class Alpha:
            @staticmethod
            def getbbox():
                return None

        class Image:
            format = "PNG"

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            @staticmethod
            def verify():
                return None

            @staticmethod
            def convert(_mode):
                return Image()

            @staticmethod
            def getchannel(_channel):
                return Alpha()

        pil = types.ModuleType("PIL")
        pil.Image = types.SimpleNamespace(open=Mock(return_value=Image()))
        with patch.dict(sys.modules, {"PIL": pil}):
            problems = sprite_optimize.validate_pending_images([Path("cape.png")])
        self.assertEqual(problems, ["cape.png: invalid artwork (artwork is fully transparent)."])


if __name__ == "__main__":
    unittest.main()
