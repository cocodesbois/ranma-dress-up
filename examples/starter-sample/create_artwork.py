"""Reproduce the original Sunny Paper Doll sample PNG artwork using Pillow."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


WIDTH = 480
HEIGHT = 720
INK = "#433b4f"


def _new_layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def _save(image: Image.Image, path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing artwork: {path}. Use --force after backing it up.")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)


def create_artwork(project_root: Path, overwrite: bool = False) -> None:
    """Draw the sample scene, character, icon and replacement-artwork fixture."""
    sprites = project_root / "assets" / "sprites"
    imports = project_root / "replacement-artwork"
    outputs = (
        sprites / "background.png",
        sprites / "body.png",
        imports / "background.png",
        imports / "body.png",
        imports / "character_bottoms001.png",
        imports / "character_tops001.png",
        imports / "character_hair001.png",
        imports / "character_accessories001.png",
        project_root / "assets" / "branding" / "starter-icon.png",
    )
    existing = [path for path in outputs if path.exists()]
    if existing and not overwrite:
        raise FileExistsError(
            "Refusing to overwrite existing sample artwork: "
            + ", ".join(str(path) for path in existing)
            + ". Use --force only after backing up those files."
        )

    background = Image.new("RGBA", (WIDTH, HEIGHT), "#fff0ce")
    pixels = background.load()
    for y in range(HEIGHT):
        blend = y / (HEIGHT - 1)
        red = round(255 - blend * 24)
        green = round(240 - blend * 18)
        blue = round(206 - blend * 7)
        for x in range(WIDTH):
            pixels[x, y] = (red, green, blue, 255)
    scene = ImageDraw.Draw(background)
    scene.ellipse((-100, 420, 580, 840), fill="#a5c875")
    scene.ellipse((230, 472, 610, 780), fill="#86b978")
    scene.ellipse((48, 75, 142, 169), fill="#f3bd56")
    scene.ellipse((67, 94, 123, 150), fill="#ffe397")
    for x, y in ((62, 295), (391, 342), (112, 535), (365, 565)):
        scene.line((x, y + 22, x, y + 42), fill="#527e57", width=5)
        scene.ellipse((x - 12, y, x + 1, y + 22), fill="#76a86a")
        scene.ellipse((x, y + 8, x + 14, y + 27), fill="#76a86a")
    _save(background, sprites / "background.png", overwrite)
    _save(background, imports / "background.png", overwrite)

    body, draw = _new_layer()
    draw.line((195, 392, 174, 607), fill=INK, width=34)
    draw.line((285, 392, 307, 607), fill=INK, width=34)
    draw.line((195, 392, 174, 607), fill="#f4bd86", width=25)
    draw.line((285, 392, 307, 607), fill="#f4bd86", width=25)
    draw.ellipse((143, 590, 191, 620), fill="#f3a55e", outline=INK, width=5)
    draw.ellipse((290, 590, 338, 620), fill="#f3a55e", outline=INK, width=5)
    draw.line((158, 292, 118, 403), fill=INK, width=32)
    draw.line((322, 292, 361, 403), fill=INK, width=32)
    draw.line((158, 292, 118, 403), fill="#f4bd86", width=23)
    draw.line((322, 292, 361, 403), fill="#f4bd86", width=23)
    draw.ellipse((102, 392, 132, 423), fill="#f4bd86", outline=INK, width=4)
    draw.ellipse((347, 392, 377, 423), fill="#f4bd86", outline=INK, width=4)
    draw.rounded_rectangle((205, 244, 275, 300), radius=20, fill="#f4bd86", outline=INK, width=5)
    draw.rounded_rectangle((150, 275, 330, 420), radius=58, fill="#f4bd86", outline=INK, width=7)
    draw.ellipse((158, 93, 322, 260), fill="#f4bd86", outline=INK, width=7)
    draw.ellipse((144, 164, 176, 208), fill="#f4bd86", outline=INK, width=5)
    draw.ellipse((304, 164, 336, 208), fill="#f4bd86", outline=INK, width=5)
    draw.ellipse((201, 170, 214, 188), fill=INK)
    draw.ellipse((265, 170, 278, 188), fill=INK)
    draw.arc((217, 184, 263, 225), start=15, end=165, fill="#a54c52", width=5)
    draw.ellipse((183, 197, 205, 208), fill="#e88f82")
    draw.ellipse((275, 197, 297, 208), fill="#e88f82")
    _save(body, sprites / "body.png", overwrite)
    _save(body, imports / "body.png", overwrite)

    skirt, draw = _new_layer()
    draw.polygon(
        ((153, 367), (327, 367), (350, 497), (130, 497)),
        fill="#db7652",
        outline=INK,
    )
    draw.line((153, 370, 327, 370), fill="#9d4c43", width=10)
    for x in range(157, 330, 31):
        draw.line((x, 394, x - 9, 478), fill="#f0a36d", width=4)
    _save(skirt, imports / "character_bottoms001.png", overwrite)

    shirt, draw = _new_layer()
    draw.rounded_rectangle((157, 274, 323, 414), radius=43, fill="#73a8a0", outline=INK, width=7)
    draw.polygon(((157, 290), (124, 315), (149, 354), (180, 328)), fill="#73a8a0", outline=INK)
    draw.polygon(((323, 290), (356, 315), (331, 354), (300, 328)), fill="#73a8a0", outline=INK)
    draw.arc((196, 275, 284, 336), start=0, end=180, fill="#d9eee0", width=7)
    draw.ellipse((220, 334, 260, 374), fill="#f3bd56", outline="#9d6d3e", width=4)
    draw.ellipse((231, 345, 249, 363), fill="#ffe397")
    _save(shirt, imports / "character_tops001.png", overwrite)

    hair, draw = _new_layer()
    draw.ellipse((150, 108, 330, 222), fill="#664c5b", outline=INK, width=6)
    for x, y, radius in (
        (168, 138, 29),
        (196, 112, 31),
        (229, 104, 32),
        (264, 111, 32),
        (296, 135, 29),
        (311, 171, 27),
        (171, 177, 24),
    ):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill="#76566a", outline=INK, width=5)
    draw.arc((180, 115, 294, 209), start=190, end=330, fill="#bd8790", width=6)
    _save(hair, imports / "character_hair001.png", overwrite)

    accessory, draw = _new_layer()
    draw.ellipse((278, 304, 326, 352), fill="#fff3d1", outline=INK, width=5)
    draw.polygon(
        ((302, 307), (308, 322), (324, 323), (312, 333), (316, 349), (302, 340), (288, 349), (292, 333), (280, 323), (296, 322)),
        fill="#f3bd56",
        outline="#9d6d3e",
    )
    _save(accessory, imports / "character_accessories001.png", overwrite)

    icon = Image.new("RGBA", (256, 256), "#fff3d1")
    icon_draw = ImageDraw.Draw(icon)
    icon_draw.ellipse((38, 38, 218, 218), fill="#f3bd56")
    icon_draw.ellipse((75, 70, 181, 176), fill="#f4bd86", outline=INK, width=8)
    icon_draw.arc((94, 112, 162, 158), start=15, end=165, fill="#a54c52", width=7)
    icon_draw.ellipse((101, 105, 113, 120), fill=INK)
    icon_draw.ellipse((143, 105, 155, 120), fill=INK)
    _save(icon, project_root / "assets" / "branding" / "starter-icon.png", overwrite)


def main() -> int:
    """Parse an optional project root and regenerate the sample PNGs there."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace existing sample-owned PNGs after backing them up.",
    )
    arguments = parser.parse_args()
    root = arguments.output_root or Path(__file__).resolve().parent
    create_artwork(root.expanduser().resolve(), overwrite=arguments.force)
    print(f"Generated original sample artwork in {root.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
