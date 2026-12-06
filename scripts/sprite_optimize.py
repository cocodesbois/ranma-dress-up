"""Build the optimized runtime sprites from the Photoshop exports.

The PNG exports in assets/sprites/ are the source of truth and are never modified.
Every PNG is converted to a cropped, downscaled WebP in public/images/optimized/, and the
crop offsets are written to src/data/sprite-manifest.ts so the app can draw each
sprite at its original position on the shared document canvas.

- Sprites are cropped to the bounding box of their non-transparent pixels. This does
  not change the file size much (transparent areas compress well) but it removes
  most of the memory the browser needs to decode the image (4 bytes per pixel).
- Files whose name starts with "background" are never cropped: the whole image is
  kept and the app shows it in full.
- All exports must share the same canvas size (the Photoshop document size).

Only the standard library is needed to check the outputs; Pillow is needed to build.
"""
import hashlib
import json
import os
import re
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT / "public"
SPRITES_DIR = ROOT / "assets" / "sprites"
OPTIMIZED_DIR = PUBLIC_DIR / "images" / "optimized"
MANIFEST_PATH = ROOT / "src" / "data" / "sprite-manifest.ts"
MANIFEST_VARIABLE = "spriteManifest"
MANIFEST_VERSION = 1
FULL_FRAME_PREFIX = "background"

# Output scale relative to the Photoshop export. A canvas showing the whole document
# is pixel-perfect up to (document width x scale) device pixels, e.g. 0.5 -> 3321 px
# for a 6643 px document, which covers phones and laptops at 3x density with margin.
DEFAULT_SCALE = 0.5
DEFAULT_QUALITY = 85
DEFAULT_LOSSLESS = False


def relative_source(path, root=None):
    """Key used by the catalog: forward-slash path relative to the repository root."""
    root = root or ROOT
    return path.relative_to(root).as_posix()


def relative_public(path, public_dir=None):
    """Forward-slash path relative to public/ for runtime-loaded assets."""
    public_dir = public_dir or PUBLIC_DIR
    return path.relative_to(public_dir).as_posix()


def source_files():
    return sorted(SPRITES_DIR.glob("*.png"))


def file_hash(path):
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def png_size(path):
    """Read width and height from the PNG header without decoding the image."""
    with open(path, "rb") as handle:
        header = handle.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path.name}")
    return struct.unpack(">II", header[16:24])


def validate_pending_images(paths):
    """Reject unreadable or fully transparent sources before writing any outputs."""
    from PIL import Image

    problems = []
    for path in paths:
        try:
            with Image.open(path) as image:
                if image.format != "PNG":
                    raise ValueError("file is not encoded as PNG")
                image.verify()
            with Image.open(path) as image:
                if image.convert("RGBA").getchannel("A").getbbox() is None:
                    raise ValueError("artwork is fully transparent")
        except Exception as error:
            problems.append(f"{path.name}: invalid artwork ({error}).")
    return problems


def _parse_manifest_object_literal(text, path):
    """Parse the TypeScript manifest object literal into Python data."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"{path}: missing TypeScript object literal.")
    body = text[start:end + 1]
    normalized = re.sub(r",(\s*[}\]])", r"\1", body)
    normalized = re.sub(r"([{\[,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', normalized)
    try:
        return json.loads(normalized)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"{path}: invalid TypeScript manifest object literal ({error.msg} at line {error.lineno}, "
            f"column {error.colno})."
        ) from error


def load_manifest(path=None):
    """Read the generated TypeScript sprite manifest, or return None when it is absent."""
    path = path or MANIFEST_PATH
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    return _parse_manifest_object_literal(text, path)


def _ts_property_name(name):
    """Render object keys as identifiers when valid, otherwise as quoted strings."""
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return name
    return json.dumps(name)


def _ts_literal(value, indent=0):
    """Render Python JSON-compatible data as a TypeScript object literal."""
    spacing = " " * indent
    child_spacing = " " * (indent + 2)

    if isinstance(value, dict):
        if not value:
            return "{}"
        lines = ["{"]
        for key, item in value.items():
            lines.append(
                f"{child_spacing}{_ts_property_name(key)}: {_ts_literal(item, indent + 2)},"
            )
        lines.append(f"{spacing}}}")
        return "\n".join(lines)
    if isinstance(value, list):
        if not value:
            return "[]"
        lines = ["["]
        for item in value:
            lines.append(f"{child_spacing}{_ts_literal(item, indent + 2)},")
        lines.append(f"{spacing}]")
        return "\n".join(lines)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    return json.dumps(value)


def manifest_text(manifest):
    """Render the generated TypeScript manifest from its JSON-compatible data."""
    body = _ts_literal(manifest, indent=0)
    return (
        "// Generated by scripts/optimize-sprites.py. Do not edit by hand.\n"
        "/**\n"
        " * Generated WebP URLs and crop geometry, keyed by catalog PNG source paths.\n"
        " * Has no runtime dependencies; exports spriteManifest as the default value.\n"
        " * This is a TypeScript module (not JSON); scripts parse its object literal.\n"
        " * Regenerate through scripts/optimize-sprites.py; see src/types.ts for its contract.\n"
        " * @module data/sprite-manifest\n"
        " */\n"
        'import type * as Types from "../types";\n\n'
        f"const {MANIFEST_VARIABLE}: Types.SpriteManifest = {body};\n\n"
        f"export default {MANIFEST_VARIABLE};\n"
    )


def write_manifest(manifest, path=None, optimized_dir=None):
    """Write a generated sprite manifest to the requested path."""
    path = path or MANIFEST_PATH
    optimized_dir = optimized_dir or OPTIMIZED_DIR
    optimized_dir.mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(manifest_text(manifest), encoding="utf-8")


def _optimize_one(args):
    """Worker: convert one PNG. Returns (source key, manifest entry or None, message)."""
    (
        path_text,
        scale,
        quality,
        lossless,
        optimized_dir,
        root,
        public_dir,
        source_key,
        output_name,
        output_key,
    ) = args
    from PIL import Image

    path = Path(path_text)
    output = Path(optimized_dir) / f"{output_name or path.stem}.webp"
    with Image.open(path) as opened:
        image = opened.convert("RGBA")
    alpha = image.getchannel("A")

    if path.stem.startswith(FULL_FRAME_PREFIX):
        box = (0, 0, image.width, image.height)
        if alpha.getextrema() == (255, 255):
            image = image.convert("RGB")
    else:
        box = alpha.getbbox()
        if box is None:
            return (
                source_key or relative_source(path, Path(root)),
                None,
                f"WARNING: {path.name} is fully transparent, skipped",
            )

    cropped = image.crop(box)
    target = (max(1, round(cropped.width * scale)), max(1, round(cropped.height * scale)))
    if target != cropped.size:
        cropped = cropped.resize(target, Image.LANCZOS)

    output.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(output, "WEBP", quality=quality, lossless=lossless, method=4)

    entry = {
        "file": output_key or relative_public(output, Path(public_dir)),
        "x": box[0],
        "y": box[1],
        "width": box[2] - box[0],
        "height": box[3] - box[1],
        "sourceHash": file_hash(path),
    }
    message = f"{path.name} -> {output.name} ({path.stat().st_size // 1024} KB -> {output.stat().st_size // 1024} KB)"
    return source_key or relative_source(path, Path(root)), entry, message


def stage_new_sprites(source_items, output_directory, manifest_path=None, log=print):
    """Build new WebPs and a merged manifest in a separate staging directory."""
    manifest_path = manifest_path or MANIFEST_PATH
    try:
        import PIL  # noqa: F401
    except ImportError as error:
        raise RuntimeError("Pillow is required: pip install pillow") from error

    previous = load_manifest(manifest_path)
    if not isinstance(previous, dict):
        raise RuntimeError(f"{manifest_path}: generated sprite manifest is missing or invalid.")
    settings = previous.get("settings", {
        "scale": DEFAULT_SCALE,
        "quality": DEFAULT_QUALITY,
        "lossless": DEFAULT_LOSSLESS,
    })
    if not isinstance(settings, dict):
        raise RuntimeError(f"{manifest_path}: sprite settings must be an object.")
    scale = settings.get("scale", DEFAULT_SCALE)
    quality = settings.get("quality", DEFAULT_QUALITY)
    lossless = settings.get("lossless", DEFAULT_LOSSLESS)
    if (
        not isinstance(scale, (int, float))
        or isinstance(scale, bool)
        or scale <= 0
        or not isinstance(quality, int)
        or isinstance(quality, bool)
        or not 0 <= quality <= 100
        or not isinstance(lossless, bool)
    ):
        raise RuntimeError(f"{manifest_path}: sprite optimization settings are invalid.")
    settings = {"scale": scale, "quality": quality, "lossless": lossless}
    sprites = previous.get("sprites")
    if not isinstance(sprites, dict):
        raise RuntimeError(f"{manifest_path}: sprite entries must be an object.")
    document = previous.get("document")
    if not isinstance(document, dict):
        raise RuntimeError(f"{manifest_path}: document dimensions must be an object.")
    if any(
        not isinstance(document.get(dimension), int)
        or isinstance(document.get(dimension), bool)
        or document[dimension] < 1
        for dimension in ("width", "height")
    ):
        raise RuntimeError(f"{manifest_path}: document dimensions are invalid.")

    updated_sprites = dict(sprites)
    for source_path, item_id in source_items:
        source_key = f"assets/sprites/{item_id}.png"
        if source_key in updated_sprites:
            raise RuntimeError(f"{source_key} already exists in the sprite manifest.")
        optimized_path = f"images/optimized/{item_id}.webp"
        work = (
            str(source_path),
            settings.get("scale", DEFAULT_SCALE),
            settings.get("quality", DEFAULT_QUALITY),
            settings.get("lossless", DEFAULT_LOSSLESS),
            output_directory,
            ROOT,
            PUBLIC_DIR,
            source_key,
            item_id,
            optimized_path,
        )
        key, entry, message = _optimize_one(work)
        if entry is None:
            raise RuntimeError(f"Cannot optimize {source_path.name}: {message}.")
        log(f"  {message}")
        updated_sprites[key] = entry

    manifest = dict(previous)
    manifest["version"] = MANIFEST_VERSION
    manifest["settings"] = settings
    manifest["sprites"] = dict(sorted(updated_sprites.items()))
    return manifest


def optimize_all(scale=DEFAULT_SCALE, quality=DEFAULT_QUALITY, lossless=DEFAULT_LOSSLESS,
                 force=False, jobs=None, log=print):
    """Convert every sprite that is new or changed. Returns True when all went well."""
    try:
        import PIL  # noqa: F401
    except ImportError:
        sys.exit("Pillow is required: pip install pillow")

    sources = source_files()
    if not sources:
        sys.exit(f"No PNG files found in {SPRITES_DIR}")

    sizes = {path: png_size(path) for path in sources}
    counts = {}
    for size in sizes.values():
        counts[size] = counts.get(size, 0) + 1
    document_width, document_height = max(counts, key=counts.get)
    outliers = [f"  {path.name}: {w}x{h}" for path, (w, h) in sizes.items()
                if (w, h) != (document_width, document_height)]
    if outliers:
        sys.exit(
            f"All sprites must share the same canvas size (most files are {document_width}x{document_height}):\n"
            + "\n".join(outliers)
        )

    settings = {"scale": scale, "quality": quality, "lossless": lossless}
    previous = load_manifest() or {}
    reusable = {} if force or previous.get("settings") != settings else previous.get("sprites", {})
    if previous and previous.get("settings") != settings:
        log("Settings changed since the last run: rebuilding every sprite.")

    sprites = {}
    pending = []
    for path in sources:
        key = relative_source(path)
        entry = reusable.get(key)
        if entry and entry["sourceHash"] == file_hash(path) and (PUBLIC_DIR / entry["file"]).exists():
            sprites[key] = entry
        else:
            pending.append(path)

    artwork_problems = validate_pending_images(pending)
    if artwork_problems:
        sys.exit("Cannot optimize sprites:\n" + "\n".join(artwork_problems))

    ok = True
    if pending:
        jobs = jobs or min(4, os.cpu_count() or 1)
        work = [
            (str(path), scale, quality, lossless, OPTIMIZED_DIR, ROOT, PUBLIC_DIR, None, None, None)
            for path in pending
        ]
        log(f"Optimizing {len(pending)} sprite(s), {len(sprites)} already up to date...")
        if jobs > 1 and len(work) > 1:
            with ProcessPoolExecutor(max_workers=jobs) as pool:
                results = pool.map(_optimize_one, work)
                for key, entry, message in results:
                    log(f"  {message}")
                    if entry:
                        sprites[key] = entry
                    else:
                        ok = False
        else:
            for item in work:
                key, entry, message = _optimize_one(item)
                log(f"  {message}")
                if entry:
                    sprites[key] = entry
                else:
                    ok = False
    else:
        log(f"All {len(sprites)} sprites are already up to date.")

    manifest = {
        "version": MANIFEST_VERSION,
        "document": {"width": document_width, "height": document_height},
        "settings": settings,
        "sprites": dict(sorted(sprites.items())),
    }
    write_manifest(manifest)

    # Remove outputs whose PNG source no longer exists.
    expected = {PUBLIC_DIR / entry["file"] for entry in sprites.values()}
    for stale in OPTIMIZED_DIR.glob("*.webp"):
        if stale not in expected:
            stale.unlink()
            log(f"  removed orphan {stale.name}")

    total = sum((PUBLIC_DIR / entry["file"]).stat().st_size for entry in sprites.values())
    log(f"Done: {len(sprites)} sprites, {total / 1e6:.1f} MB in public/images/optimized/.")
    return ok


def check():
    """Return a list of problems (empty when optimized outputs match sprite sources)."""
    manifest = load_manifest()
    if manifest is None:
        return ["src/data/sprite-manifest.ts is missing."]

    problems = []
    sources = source_files()
    known = set()
    document = manifest.get("document", {})
    for path in sources:
        key = relative_source(path)
        known.add(key)
        entry = manifest.get("sprites", {}).get(key)
        if entry is None:
            problems.append(f"{path.name}: not optimized yet.")
        elif entry["sourceHash"] != file_hash(path):
            problems.append(f"{path.name}: changed since it was optimized.")
        elif not (PUBLIC_DIR / entry["file"]).exists():
            problems.append(f"{path.name}: optimized file {entry['file']} is missing.")
        if png_size(path) != (document.get("width"), document.get("height")):
            problems.append(f"{path.name}: canvas size differs from the document size in the manifest.")
    for key in manifest.get("sprites", {}):
        if key not in known:
            problems.append(f"{key}: no longer exists but is still in the manifest.")
    return problems
