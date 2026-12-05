"""Generate browser and installed-app icons from configured project artwork.

Run from the repository root with: python scripts/generate-icons.py
Install dependencies with: python -m pip install -r scripts/requirements-icons.txt
"""

import base64
import json
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG = ROOT_DIR / "src" / "data" / "project-config.json"
PUBLIC = ROOT_DIR / "public"


def make_icon(artwork, size, background):
    """Fit the complete artwork inside a square icon without added padding."""
    icon = Image.new("RGBA", (size, size), background)
    fitted = ImageOps.contain(
        artwork, (size, size), Image.Resampling.LANCZOS
    )
    icon.alpha_composite(
        fitted, ((size - fitted.width) // 2, (size - fitted.height) // 2)
    )
    return icon


def main():
    """Write browser icons from configured raster or SVG artwork."""
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    identity = config["identity"]
    source = ROOT_DIR / identity["iconSource"]
    background = config["pwa"]["backgroundColor"]
    if source.suffix.lower() == ".svg":
        import resvg_py

        namespace = "http://www.w3.org/2000/svg"
        ET.register_namespace("", namespace)
        artwork = ET.parse(source).getroot()
        if artwork.tag != f"{{{namespace}}}svg":
            raise ValueError(f"Icon source is not an SVG: {source}")
        artwork.set("x", "0")
        artwork.set("y", "0")
        artwork.set("width", "512")
        artwork.set("height", "512")
        wrapper = ET.Element(
            f"{{{namespace}}}svg", {"viewBox": "0 0 512 512", "width": "512", "height": "512"}
        )
        ET.SubElement(
            wrapper, f"{{{namespace}}}rect",
            {"width": "512", "height": "512", "fill": background},
        )
        wrapper.append(artwork)
        vector = ET.tostring(wrapper, encoding="unicode")

        def render(size):
            png = resvg_py.svg_to_bytes(svg_string=vector, width=size, height=size)
            with Image.open(BytesIO(png)) as image:
                return image.convert("RGBA")
    else:
        with Image.open(source) as image:
            artwork = image.convert("RGBA")

        def render(size):
            return make_icon(artwork, size, background)

        buffer = BytesIO()
        artwork.save(buffer, format="PNG", optimize=True)
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        vector = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\n'
            f'  <rect width="512" height="512" fill="{background}"/>\n'
            '  <image width="512" height="512" '
            f'href="data:image/png;base64,{encoded}" preserveAspectRatio="xMidYMid meet"/>\n'
            "</svg>"
        )

    icons = PUBLIC / "icons"
    icons.mkdir(parents=True, exist_ok=True)
    for size in (180, 192, 512):
        render(size).save(icons / f"icon-{size}.png", optimize=True)
    render(32).save(PUBLIC / "favicon.png", optimize=True)
    render(48).save(
        PUBLIC / "favicon.ico",
        sizes=[(16, 16), (32, 32), (48, 48)],
        append_images=[render(16), render(32)],
    )

    (PUBLIC / "favicon.svg").write_text(vector + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
