"""Reproduce the original Sunny Paper Doll sample PNG artwork using Pillow."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


WIDTH = 480
HEIGHT = 720
SCALE = 3
INK = "#43323a"
SKIN = "#f4c49f"
SKIN_SHADE = "#e9a97f"
HAIR = "#b83c2e"
HAIR_DARK = "#762e32"
HAIR_LIGHT = "#f07a50"


def _s(value: float) -> int:
    return round(value * SCALE)


def _points(points: list[tuple[float, float]]) -> list[tuple[int, int]]:
    return [(_s(x), _s(y)) for x, y in points]


def _curve(
    start: tuple[float, float],
    control1: tuple[float, float],
    control2: tuple[float, float],
    end: tuple[float, float],
    samples: int = 24,
) -> list[tuple[float, float]]:
    """Sample a cubic curve for smooth, antialiased Pillow paths."""
    points = []
    for step in range(samples + 1):
        t = step / samples
        inverse = 1 - t
        x = (
            inverse**3 * start[0]
            + 3 * inverse**2 * t * control1[0]
            + 3 * inverse * t**2 * control2[0]
            + t**3 * end[0]
        )
        y = (
            inverse**3 * start[1]
            + 3 * inverse**2 * t * control1[1]
            + 3 * inverse * t**2 * control2[1]
            + t**3 * end[1]
        )
        points.append((x, y))
    return points


def _path(*segments: tuple[tuple[float, float], ...]) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for segment in segments:
        sampled = _curve(*segment)
        points.extend(sampled if not points else sampled[1:])
    return points


def _shape(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    fill: str,
    outline: str = INK,
    width: int = 3,
) -> None:
    draw.polygon(
        _points(points),
        fill=fill,
        outline=outline,
        width=_s(width),
    )


def _line(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    fill: str,
    width: int = 3,
) -> None:
    draw.line(_points(points), fill=fill, width=_s(width), joint="curve")


def _ellipse(
    draw: ImageDraw.ImageDraw,
    bounds: tuple[float, float, float, float],
    fill: str,
    outline: str | None = None,
    width: int = 2,
) -> None:
    draw.ellipse(
        tuple(_s(value) for value in bounds),
        fill=fill,
        outline=outline,
        width=_s(width),
    )


def _new_layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGBA", (WIDTH * SCALE, HEIGHT * SCALE), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def _save(image: Image.Image, path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing artwork: {path}. Use --force after backing it up.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if image.size == (WIDTH * SCALE, HEIGHT * SCALE):
        image = image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    image.save(path, format="PNG", optimize=True)


def _background() -> Image.Image:
    image = Image.new("RGBA", (WIDTH * SCALE, HEIGHT * SCALE))
    pixels = image.load()
    top = (157, 215, 243)
    bottom = (255, 237, 194)
    for y in range(HEIGHT * SCALE):
        blend = y / (HEIGHT * SCALE - 1)
        color = tuple(round(a + (b - a) * blend) for a, b in zip(top, bottom))
        for x in range(WIDTH * SCALE):
            pixels[x, y] = (*color, 255)

    draw = ImageDraw.Draw(image)
    _ellipse(draw, (330, 54, 435, 159), "#ffe49a")
    _ellipse(draw, (346, 70, 419, 143), "#fff0bc")

    for x, y in ((68, 112), (344, 210)):
        _ellipse(draw, (x, y + 13, x + 52, y + 43), "#fffaf0")
        _ellipse(draw, (x + 24, y, x + 78, y + 44), "#fffaf0")
        _ellipse(draw, (x + 52, y + 15, x + 96, y + 43), "#fffaf0")
        _line(draw, [(x + 13, y + 42), (x + 82, y + 42)], "#fffaf0", 3)

    _shape(
        draw,
        _path(
            ((0, 442), (79, 376), (148, 425), (223, 439)),
            ((223, 439), (302, 457), (381, 384), (480, 427)),
            ((480, 427), (480, 535), (480, 585), (480, 585)),
            ((480, 585), (320, 585), (160, 585), (0, 585)),
            ((0, 585), (0, 537), (0, 481), (0, 442)),
        ),
        "#9acb87",
        outline="#9acb87",
        width=1,
    )
    _shape(
        draw,
        _path(
            ((0, 520), (88, 466), (170, 506), (252, 520)),
            ((252, 520), (334, 537), (396, 484), (480, 499)),
            ((480, 499), (480, 580), (480, 660), (480, 660)),
            ((480, 660), (320, 660), (160, 660), (0, 660)),
            ((0, 660), (0, 616), (0, 557), (0, 520)),
        ),
        "#72ad77",
        outline="#72ad77",
        width=1,
    )
    for x, y in ((55, 574), (104, 623), (373, 574), (424, 626), (132, 548), (347, 552)):
        _line(draw, [(x, y + 6), (x - 3, y - 10)], "#477f59", 2)
        _ellipse(draw, (x - 9, y - 16, x - 1, y - 8), "#fff4d6")
        _ellipse(draw, (x + 1, y - 16, x + 9, y - 8), "#fff4d6")
        _ellipse(draw, (x - 5, y - 20, x + 5, y - 10), "#f2b94f")
    return image


def _body() -> Image.Image:
    image, draw = _new_layer()

    left_arm = _path(
        ((198, 250), (182, 249), (173, 260), (166, 279)),
        ((166, 279), (155, 307), (149, 336), (151, 362)),
        ((151, 362), (151, 379), (158, 390), (169, 386)),
        ((169, 386), (180, 382), (176, 369), (174, 357)),
        ((174, 357), (177, 333), (188, 308), (208, 291)),
        ((208, 291), (218, 278), (214, 260), (198, 250)),
    )
    _shape(draw, left_arm, SKIN)
    _path_shadow = _path(
        ((162, 310), (159, 325), (158, 347), (161, 362)),
        ((161, 362), (163, 369), (168, 370), (172, 367)),
    )
    _shape(draw, _path_shadow, SKIN_SHADE, outline=SKIN_SHADE, width=1)

    right_arm = _path(
        ((282, 250), (300, 249), (309, 260), (316, 279)),
        ((316, 279), (328, 306), (333, 334), (329, 357)),
        ((329, 357), (328, 371), (324, 385), (313, 384)),
        ((313, 384), (301, 382), (304, 369), (307, 356)),
        ((307, 356), (304, 333), (292, 306), (272, 291)),
        ((272, 291), (262, 278), (266, 260), (282, 250)),
    )
    _shape(draw, right_arm, SKIN)
    _shape(
        draw,
        _path(
            ((320, 306), (325, 325), (324, 344), (319, 360)),
            ((319, 360), (316, 367), (311, 369), (307, 365)),
        ),
        SKIN_SHADE,
        outline=SKIN_SHADE,
        width=1,
    )

    _shape(
        draw,
        _path(
            ((215, 201), (213, 222), (212, 240), (205, 254)),
            ((205, 254), (191, 261), (188, 276), (196, 289)),
            ((196, 289), (218, 315), (264, 315), (284, 289)),
            ((284, 289), (292, 276), (288, 261), (275, 254)),
            ((275, 254), (268, 239), (267, 222), (265, 201)),
        ),
        SKIN,
    )
    _shape(
        draw,
        _path(
            ((215, 202), (220, 222), (221, 237), (218, 251)),
            ((218, 251), (228, 260), (253, 261), (267, 251)),
            ((267, 251), (263, 232), (263, 214), (265, 202)),
        ),
        SKIN_SHADE,
        outline=SKIN_SHADE,
        width=1,
    )

    left_leg = _path(
        ((208, 405), (198, 450), (202, 491), (204, 531)),
        ((204, 531), (205, 561), (201, 588), (207, 612)),
        ((207, 612), (212, 625), (226, 625), (231, 614)),
        ((231, 614), (235, 586), (232, 555), (234, 527)),
        ((234, 527), (236, 483), (239, 442), (244, 405)),
    )
    _shape(draw, left_leg, SKIN)
    right_leg = _path(
        ((244, 405), (247, 444), (246, 482), (247, 527)),
        ((247, 527), (249, 559), (244, 589), (248, 614)),
        ((248, 614), (253, 626), (267, 625), (272, 614)),
        ((272, 614), (280, 588), (275, 561), (276, 531)),
        ((276, 531), (280, 490), (284, 449), (273, 405)),
    )
    _shape(draw, right_leg, SKIN)
    _line(draw, [(213, 580), (214, 605)], "#f9d5b5", 3)
    _line(draw, [(264, 580), (263, 605)], "#f9d5b5", 3)

    _ellipse(draw, (184, 113, 207, 159), SKIN, INK, 3)
    _ellipse(draw, (273, 113, 296, 159), SKIN, INK, 3)
    face = _path(
        ((240, 78), (213, 76), (196, 91), (195, 120)),
        ((195, 120), (190, 163), (202, 202), (240, 216)),
        ((240, 216), (279, 202), (290, 163), (285, 120)),
        ((285, 120), (284, 91), (267, 76), (240, 78)),
    )
    _shape(draw, face, "#f7cfad")
    _shape(
        draw,
        _path(
            ((270, 104), (280, 118), (278, 141), (274, 157)),
            ((274, 157), (270, 173), (262, 184), (253, 190)),
        ),
        "#f2bd98",
        outline="#f2bd98",
        width=1,
    )
    _ellipse(draw, (199, 144, 226, 166), "#fffdf7", None)
    _ellipse(draw, (254, 144, 281, 166), "#fffdf7", None)
    _ellipse(draw, (210, 145, 224, 165), "#4886b8", None)
    _ellipse(draw, (256, 145, 270, 165), "#4886b8", None)
    _ellipse(draw, (215, 149, 221, 161), "#263943", None)
    _ellipse(draw, (261, 149, 267, 161), "#263943", None)
    _ellipse(draw, (216, 149, 219, 153), "#ffffff", None)
    _ellipse(draw, (262, 149, 265, 153), "#ffffff", None)
    _line(draw, [(199, 139), (209, 133), (222, 134), (228, 139)], HAIR_DARK, 3)
    _line(draw, [(252, 139), (260, 134), (273, 133), (281, 139)], HAIR_DARK, 3)
    _line(draw, [(240, 153), (236, 168), (241, 172)], "#c47f68", 2)
    _path_smile = _path(
        ((230, 184), (235, 190), (245, 190), (251, 183)),
    )
    _line(draw, _path_smile, "#9d4b4d", 3)
    _ellipse(draw, (202, 171, 224, 180), "#e99c91", None)
    _ellipse(draw, (256, 171, 278, 180), "#e99c91", None)
    for x, y in ((225, 175), (230, 178), (236, 176), (247, 177), (253, 174)):
        _ellipse(draw, (x, y, x + 2, y + 2), "#b87b68", None)

    return image


def _hair() -> Image.Image:
    image, draw = _new_layer()
    _shape(
        draw,
        _path(
            ((201, 116), (193, 91), (205, 62), (232, 55)),
            ((232, 55), (260, 47), (286, 67), (287, 94)),
            ((287, 94), (289, 114), (282, 128), (278, 137)),
            ((278, 137), (274, 124), (267, 119), (260, 116)),
            ((260, 116), (253, 130), (247, 135), (239, 136)),
            ((239, 136), (233, 124), (229, 119), (221, 118)),
            ((221, 118), (214, 127), (207, 132), (201, 137)),
            ((201, 137), (199, 129), (199, 122), (201, 116)),
        ),
        HAIR,
    )
    _shape(
        draw,
        _path(
            ((201, 118), (184, 111), (177, 126), (178, 153)),
            ((178, 153), (180, 181), (187, 208), (183, 238)),
            ((183, 238), (181, 275), (168, 311), (175, 347)),
            ((175, 347), (179, 371), (190, 385), (199, 382)),
            ((199, 382), (204, 356), (195, 329), (199, 297)),
            ((199, 297), (203, 265), (201, 232), (205, 204)),
            ((205, 204), (210, 170), (206, 141), (201, 118)),
        ),
        HAIR_DARK,
    )
    _shape(
        draw,
        _path(
            ((280, 111), (299, 108), (305, 125), (302, 153)),
            ((302, 153), (299, 184), (293, 213), (297, 243)),
            ((297, 243), (301, 280), (314, 311), (306, 346)),
            ((306, 346), (302, 371), (292, 386), (282, 380)),
            ((282, 380), (277, 353), (286, 325), (282, 295)),
            ((282, 295), (278, 264), (280, 233), (276, 205)),
            ((276, 205), (272, 170), (276, 138), (280, 111)),
        ),
        HAIR_DARK,
    )
    _shape(
        draw,
        _path(
            ((198, 107), (201, 88), (219, 74), (231, 70)),
            ((231, 70), (219, 92), (216, 107), (216, 121)),
        ),
        HAIR_LIGHT,
        outline=HAIR_LIGHT,
        width=1,
    )
    _shape(
        draw,
        _path(
            ((248, 69), (266, 73), (278, 91), (279, 109)),
            ((279, 109), (269, 100), (261, 96), (253, 94)),
        ),
        "#d95536",
        outline="#d95536",
        width=1,
    )
    _line(draw, [(188, 158), (190, 221), (183, 287), (188, 343), (193, 363)], "#d84e36", 4)
    _line(draw, [(294, 153), (291, 218), (297, 280), (297, 333), (289, 365)], "#d84e36", 4)
    _line(draw, [(212, 92), (202, 106), (202, 119)], "#f18a5d", 3)
    _line(draw, [(269, 91), (278, 105), (279, 119)], "#f18a5d", 3)
    return image


def _top() -> Image.Image:
    image, draw = _new_layer()
    _shape(
        draw,
        _path(
            ((204, 251), (211, 243), (221, 239), (228, 237)),
            ((228, 237), (235, 249), (247, 249), (253, 237)),
            ((253, 237), (264, 239), (276, 244), (284, 251)),
            ((284, 251), (298, 256), (304, 267), (306, 282)),
            ((306, 282), (301, 293), (292, 302), (282, 306)),
            ((282, 306), (287, 336), (290, 369), (286, 403)),
            ((286, 403), (259, 411), (221, 411), (194, 403)),
            ((194, 403), (190, 369), (193, 336), (199, 306)),
            ((199, 306), (187, 301), (178, 293), (174, 282)),
            ((174, 282), (177, 267), (187, 257), (204, 251)),
        ),
        "#fffdf6",
    )
    _shape(
        draw,
        _path(
            ((198, 273), (191, 284), (188, 291), (186, 295)),
            ((186, 295), (191, 298), (196, 299), (201, 298)),
            ((201, 298), (208, 284), (213, 275), (218, 269)),
        ),
        "#e8eef0",
        outline="#e8eef0",
        width=1,
    )
    _shape(
        draw,
        _path(
            ((285, 273), (292, 284), (295, 291), (297, 295)),
            ((297, 295), (292, 298), (287, 299), (282, 298)),
            ((282, 298), (275, 284), (270, 275), (265, 269)),
        ),
        "#e8eef0",
        outline="#e8eef0",
        width=1,
    )
    _shape(
        draw,
        _path(
            ((229, 239), (235, 251), (246, 251), (253, 239)),
            ((253, 239), (252, 255), (246, 263), (241, 266)),
            ((241, 266), (234, 261), (229, 253), (229, 239)),
        ),
        "#f4f1e8",
        outline="#d8d8d1",
        width=2,
    )
    _line(draw, [(210, 324), (212, 373), (211, 392)], "#e2e8e7", 2)
    _line(draw, [(270, 324), (268, 373), (269, 392)], "#e2e8e7", 2)
    for y in (278, 292, 306):
        _ellipse(draw, (239, y, 243, y + 4), "#d69a58", None)
    _line(draw, [(205, 396), (239, 399), (275, 396)], "#e6e3da", 2)
    return image


def _pants() -> Image.Image:
    image, draw = _new_layer()
    _shape(
        draw,
        _path(
            ((197, 397), (220, 402), (260, 402), (283, 397)),
            ((283, 397), (287, 433), (280, 470), (278, 501)),
            ((278, 501), (276, 532), (281, 559), (273, 591)),
            ((273, 591), (263, 597), (252, 597), (244, 591)),
            ((244, 591), (240, 563), (243, 536), (240, 511)),
            ((240, 511), (237, 536), (240, 563), (235, 591)),
            ((235, 591), (225, 597), (214, 597), (204, 591)),
            ((204, 591), (197, 560), (202, 532), (200, 501)),
            ((200, 501), (198, 470), (191, 432), (197, 397)),
        ),
        "#f8f6ef",
    )
    _shape(
        draw,
        _path(
            ((202, 412), (211, 416), (224, 417), (236, 416)),
            ((236, 416), (236, 444), (233, 468), (231, 493)),
            ((231, 493), (222, 481), (212, 462), (208, 443)),
            ((208, 443), (205, 431), (203, 420), (202, 412)),
        ),
        "#ffffff",
        outline="#ffffff",
        width=1,
    )
    _line(draw, [(240, 411), (240, 493), (240, 520)], "#d9d9d1", 2)
    _line(draw, [(207, 584), (219, 587), (232, 584)], "#d1d6d3", 2)
    _line(draw, [(248, 584), (261, 587), (273, 583)], "#d1d6d3", 2)
    _line(draw, [(203, 410), (239, 415), (276, 410)], "#d8d8d1", 2)
    return image


def _shoes() -> Image.Image:
    image, draw = _new_layer()
    _shape(
        draw,
        _path(
            ((204, 608), (210, 613), (225, 614), (233, 608)),
            ((233, 608), (239, 615), (238, 625), (232, 630)),
            ((232, 630), (220, 637), (198, 635), (191, 629)),
            ((191, 629), (188, 625), (193, 615), (204, 608)),
        ),
        "#c63b36",
    )
    _shape(
        draw,
        _path(
            ((247, 608), (255, 613), (268, 613), (274, 608)),
            ((274, 608), (284, 615), (288, 624), (284, 629)),
            ((284, 629), (275, 635), (253, 637), (242, 630)),
            ((242, 630), (237, 625), (239, 615), (247, 608)),
        ),
        "#c63b36",
    )
    _line(draw, [(194, 627), (213, 630), (232, 627)], "#8f3034", 3)
    _line(draw, [(244, 627), (265, 630), (284, 626)], "#8f3034", 3)
    _line(draw, [(204, 617), (213, 620), (222, 617)], "#f58a70", 3)
    _line(draw, [(254, 617), (264, 620), (273, 617)], "#f58a70", 3)
    _ellipse(draw, (212, 615, 217, 620), "#f6d5aa", None)
    _ellipse(draw, (263, 615, 268, 620), "#f6d5aa", None)
    return image


def _accessories() -> Image.Image:
    image, draw = _new_layer()
    strap = [(201, 263), (217, 290), (243, 318), (272, 344), (303, 369)]
    _line(draw, strap, "#613c39", 9)
    _line(draw, strap, "#d79b65", 3)
    _shape(
        draw,
        _path(
            ((302, 349), (311, 342), (329, 345), (337, 355)),
            ((337, 355), (341, 374), (338, 396), (334, 411)),
            ((334, 411), (320, 418), (299, 416), (289, 408)),
            ((289, 408), (287, 387), (291, 365), (302, 349)),
        ),
        "#ad503b",
    )
    _shape(
        draw,
        _path(
            ((299, 363), (309, 359), (324, 359), (333, 363)),
            ((333, 363), (335, 369), (335, 375), (334, 379)),
            ((334, 379), (321, 383), (305, 382), (292, 378)),
            ((292, 378), (293, 372), (295, 367), (299, 363)),
        ),
        "#d47a54",
    )
    _line(draw, [(297, 409), (312, 412), (330, 408)], "#e49a68", 2)
    _ellipse(draw, (312, 381, 319, 389), "#f4d184", "#8d563d", 1)
    return image


def _icon() -> Image.Image:
    icon = Image.new("RGBA", (256, 256), "#fff3d1")
    draw = ImageDraw.Draw(icon)
    icon_ink = "#433b4f"
    draw.ellipse((38, 38, 218, 218), fill="#f3bd56")
    draw.ellipse((75, 70, 181, 176), fill="#f4bd86", outline=icon_ink, width=8)
    draw.arc((94, 112, 162, 158), start=15, end=165, fill="#a54c52", width=7)
    draw.ellipse((101, 105, 113, 120), fill=icon_ink)
    draw.ellipse((143, 105, 155, 120), fill=icon_ink)
    return icon


def create_artwork(project_root: Path, overwrite: bool = False) -> None:
    """Draw the sunny scene and a coordinated, layered sample character."""
    sprites = project_root / "assets" / "sprites"
    imports = project_root / "replacement-artwork"
    starter_assets = project_root / "starter-assets"
    layers = {
        "pants": _pants(),
        "tops": _top(),
        "hair": _hair(),
        "shoes": _shoes(),
        "accessories": _accessories(),
    }
    outputs = (
        sprites / "background.png",
        sprites / "body.png",
        imports / "background.png",
        imports / "body.png",
        *(imports / f"character_{category}001.png" for category in layers),
        *(starter_assets / f"{category}__sample-{category}001.png" for category in layers),
        project_root / "assets" / "branding" / "starter-icon.png",
    )
    existing = [path for path in outputs if path.exists()]
    if existing and not overwrite:
        raise FileExistsError(
            "Refusing to overwrite existing sample artwork: "
            + ", ".join(str(path) for path in existing)
            + ". Use --force only after backing up those files."
        )

    background = _background()
    body = _body()
    _save(background, sprites / "background.png", overwrite)
    _save(background, imports / "background.png", overwrite)
    _save(body, sprites / "body.png", overwrite)
    _save(body, imports / "body.png", overwrite)
    for category, image in layers.items():
        _save(image, imports / f"character_{category}001.png", overwrite)
        _save(
            image,
            starter_assets / f"{category}__sample-{category}001.png",
            overwrite,
        )
    _save(_icon(), project_root / "assets" / "branding" / "starter-icon.png", overwrite)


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
