"""Install the approved sample PNGs without modifying their pixels."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


ARTWORK_FILES = {
    "background.png": "background.png",
    "body.png": "body.png",
    "sample_accessories001.png": "accessories__sample-accessories001.png",
    "sample_hair001.png": "hair__sample-hair001.png",
    "sample_pants001.png": "pants__sample-pants001.png",
    "sample_top001.png": "top__sample-top001.png",
}


def install_sample_artwork(project_root: Path, overwrite: bool = False) -> None:
    """Copy the approved replacement fixture to active and incremental inputs."""
    project_root = project_root.expanduser().resolve()
    source_directory = Path(__file__).resolve().parent / "replacement-artwork"
    targets = []

    for source_name, incremental_name in ARTWORK_FILES.items():
        source = source_directory / source_name
        if not source.is_file():
            raise FileNotFoundError(f"Approved sample artwork is missing: {source}")

        fixture = project_root / "replacement-artwork" / source_name
        if fixture.resolve() != source.resolve():
            targets.append((source, fixture))

        if source_name in ("background.png", "body.png"):
            targets.append((source, project_root / "assets" / "sprites" / source_name))
        else:
            targets.append((source, project_root / "starter-assets" / incremental_name))

    existing = [target for _, target in targets if target.exists()]
    if existing and not overwrite:
        raise FileExistsError(
            "Refusing to overwrite existing sample artwork: "
            + ", ".join(str(path) for path in existing)
            + ". Use --force only after backing up those files."
        )

    for source, target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def main() -> int:
    """Parse an optional output root and install the approved sample PNGs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace existing sample-owned outputs after backing them up.",
    )
    arguments = parser.parse_args()
    root = arguments.output_root or Path(__file__).resolve().parent
    install_sample_artwork(root, overwrite=arguments.force)
    print(f"Installed the approved sample PNGs in {root.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
