"""Verify raster and SVG icon generation without changing project artwork."""

import importlib.util
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import resvg_py
from PIL import Image

SPEC = importlib.util.spec_from_file_location(
    "generate_icons", Path(__file__).resolve().parents[1] / "scripts" / "generate-icons.py"
)
generate_icons = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generate_icons)


class GenerateIconsTest(unittest.TestCase):
    def generate(self, root, source):
        config = root / "config.json"
        config.write_text(
            json.dumps(
                {
                    "identity": {"iconSource": source.name},
                    "pwa": {"backgroundColor": "#fbf4e3"},
                }
            ),
            encoding="utf-8",
        )
        public = root / "public"
        with (
            patch.object(generate_icons, "ROOT_DIR", root),
            patch.object(generate_icons, "CONFIG", config),
            patch.object(generate_icons, "PUBLIC", public),
        ):
            generate_icons.main()
        return public

    def check_outputs(self, public, expected):
        outputs = {
            public / "favicon.png": 32,
            **{public / "icons" / f"icon-{size}.png": size for size in (180, 192, 512)},
        }
        for path, size in outputs.items():
            with self.subTest(path=path), Image.open(path) as image:
                self.assertEqual(image.size, (size, size))
                self.assertEqual(image.convert("RGBA").tobytes(), expected(size).tobytes())
        with Image.open(public / "favicon.ico") as ico:
            self.assertEqual(ico.ico.sizes(), {(16, 16), (32, 32), (48, 48)})
            for size in (16, 32, 48):
                with self.subTest(ico_size=size):
                    self.assertEqual(
                        ico.ico.getimage((size, size)).convert("RGBA").tobytes(),
                        expected(size).tobytes(),
                    )

    def test_raster_fills_canvas_and_ico_frames_are_rendered_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "art.png"
            artwork = Image.new("RGBA", (128, 128), "#298dd6")
            for x in range(128):
                artwork.putpixel((x, x), (255, 0, 0, 255))
            artwork.save(source)
            original = source.read_bytes()
            public = self.generate(root, source)
            self.assertEqual(source.read_bytes(), original)
            expected = lambda size: generate_icons.make_icon(artwork, size, "#fbf4e3")
            self.check_outputs(public, expected)
            self.assertEqual(expected(32).getpixel((31, 0)), (41, 141, 214, 255))
            svg = ET.fromstring((public / "favicon.svg").read_text(encoding="utf-8"))
            image = svg.find("{http://www.w3.org/2000/svg}image")
            self.assertEqual((image.get("width"), image.get("height")), ("512", "512"))

    def test_svg_outputs_keep_dimensions_and_direct_rendering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "branding.svg"
            source.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
                '<rect width="256" height="512" fill="#298dd6"/>'
                '<circle cx="256" cy="256" r="91" fill="#111111"/></svg>',
                encoding="utf-8",
            )
            config = root / "config.json"
            config.write_text(
                json.dumps(
                    {
                        "identity": {"iconSource": "branding.svg"},
                        "pwa": {"backgroundColor": "#fbf4e3"},
                    }
                ),
                encoding="utf-8",
            )
            public = root / "public"
            with (
                patch.object(generate_icons, "ROOT_DIR", root),
                patch.object(generate_icons, "CONFIG", config),
                patch.object(generate_icons, "PUBLIC", public),
            ):
                generate_icons.main()

            vector = (public / "favicon.svg").read_text(encoding="utf-8")
            svg = ET.fromstring(vector)
            self.assertEqual(svg.get("viewBox"), "0 0 512 512")
            self.assertIsNone(svg.find("{http://www.w3.org/2000/svg}image"))

            def expected(size):
                png = resvg_py.svg_to_bytes(svg_string=vector, width=size, height=size)
                with Image.open(BytesIO(png)) as image:
                    return image.convert("RGBA")

            outputs = {
                source.with_suffix(".png"): 256,
                public / "favicon.png": 32,
                **{
                    public / "icons" / f"icon-{size}.png": size
                    for size in (180, 192, 512)
                },
            }
            for path, size in outputs.items():
                with self.subTest(path=path), Image.open(path) as image:
                    self.assertEqual(image.size, (size, size))
                    self.assertEqual(
                        image.convert("RGBA").tobytes(), expected(size).tobytes()
                    )
                    self.assertEqual(image.getpixel((0, 0)), (41, 141, 214, 255))
                    self.assertEqual(
                        image.getpixel((size - 1, 0)), (251, 244, 227, 255)
                    )

            with Image.open(public / "favicon.ico") as ico:
                self.assertEqual(ico.ico.sizes(), {(16, 16), (32, 32), (48, 48)})
                for size in (16, 32, 48):
                    with self.subTest(ico_size=size):
                        self.assertEqual(
                            ico.ico.getimage((size, size)).convert("RGBA").tobytes(),
                            expected(size).tobytes(),
                        )


if __name__ == "__main__":
    unittest.main()
