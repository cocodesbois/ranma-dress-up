"""Create a clean, self-contained dress-up starter without copying Ranma assets.

Usage: python scripts/create-starter.py <new-project-directory>

The destination must not exist. The script stages a curated copy beside it and
renames the completed scaffold into place, so it never overwrites user files.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "examples" / "starter-sample"
OMIT_DIRECTORY_NAMES = {".git", ".venv", "__pycache__", "dist", "node_modules"}
OMIT_ROOTS = {
    "assets",
    "docs",
    "examples",
    "public",
    "replacement-artwork",
}
OMIT_DATA_FILES = {
    "src/data/project-config.json",
    "src/data/project.ts",
    "src/data/sprite-catalog.ts",
    "src/data/sprite-manifest.ts",
    "src/data/project-import-state.json",
}
OMIT_RANMA_TEST_FILES = {
    "tests/catalog-model.test.ts",
    "tests/outfit-controller-loading.test.ts",
    "tests/outfit-exclusivity.test.ts",
    "tests/wardrobe-island.test.ts",
    "tests/wardrobe-panel.test.ts",
}
OMIT_STARTER_FILES = {
    "scripts/create-starter.py",
    "tests/test_create_starter.py",
}


def _include(relative_path: Path) -> bool:
    """Return whether a repository path is shared starter code."""
    parts = relative_path.parts
    filename = parts[-1].casefold()
    if any(part in OMIT_DIRECTORY_NAMES for part in parts):
        return False
    if filename == ".env" or filename.startswith(".env."):
        return False
    if parts[0] == ".tmp" or parts[0].startswith(
        (".import-project", ".prepare-sprites-")
    ):
        return False
    if (
        parts[0] in OMIT_ROOTS
        or relative_path.as_posix() in OMIT_DATA_FILES
        or relative_path.as_posix() in OMIT_RANMA_TEST_FILES
        or relative_path.as_posix() in OMIT_STARTER_FILES
    ):
        return False
    if relative_path == Path("README.md"):
        return False
    if parts[0] == ".github":
        return relative_path.as_posix() in {
            ".github/skills/add-outfit/SKILL.md",
            ".github/workflows/pages.yml",
        }
    return True


def _copy_shared_files(destination: Path) -> None:
    """Copy tracked shared files while omitting local and Ranma-specific data."""
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
    )
    for entry in result.stdout.decode("utf-8").split("\0"):
        if not entry:
            continue
        relative_path = Path(entry)
        if not _include(relative_path):
            continue
        path = ROOT / relative_path
        if path.is_symlink() or not path.is_file():
            continue
        output_path = destination / relative_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, output_path)


def _generate_starter_assets(destination: Path) -> None:
    """Generate the initial manifest, optimized sprites and PWA icons."""
    for script in ("scripts/optimize-sprites.py", "scripts/generate-icons.py"):
        result = subprocess.run(
            [sys.executable, script],
            cwd=destination,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"Could not generate initial starter assets with {script}:\n{detail}")


def _copy_sample(destination: Path) -> None:
    """Install the independent sample project, its source art and its setup docs."""
    (destination / "assets" / "branding").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        SAMPLE / "assets" / "branding" / "starter-icon.png",
        destination / "assets" / "branding" / "starter-icon.png",
    )
    shutil.copytree(
        SAMPLE / "assets" / "sprites",
        destination / "assets" / "sprites",
    )
    shutil.copytree(
        SAMPLE / "replacement-artwork",
        destination / "replacement-artwork",
    )
    for filename in ("project-config.json", "project.ts", "sprite-catalog.ts", "sprite-manifest.ts"):
        source = SAMPLE / "src" / "data" / filename
        target = destination / "src" / "data" / filename
        contents = source.read_text(encoding="utf-8").replace(
            '"../../../src/types"', '"../types"'
        )
        target.write_text(contents, encoding="utf-8")
    shutil.copy2(SAMPLE / "README.md", destination / "README.md")
    (destination / ".github").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        SAMPLE / "technical-constraints.md",
        destination / ".github" / "technical-constraints.md",
    )


def _rename_package(destination: Path) -> None:
    """Give the generated app a package name unrelated to Ranma."""
    package_path = destination / "package.json"
    package = json.loads(package_path.read_text(encoding="utf-8"))
    package["name"] = "dress-up-starter"
    for script in ("format", "format:check"):
        package["scripts"][script] = " ".join(
            part for part in package["scripts"][script].split()
            if not part.startswith(("docs/", "examples/"))
        )
    package_path.write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")

    lock_path = destination / "package-lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    lock["name"] = package["name"]
    lock["packages"][""]["name"] = package["name"]
    lock_path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")


def create_starter(destination: Path) -> Path:
    """Build the starter in a new directory without replacing existing files."""
    destination = destination.expanduser().resolve()
    if destination == ROOT or destination in ROOT.parents or ROOT in destination.parents:
        raise ValueError("Choose a destination outside the repository and its parent folders.")
    if destination.exists():
        raise FileExistsError(f"Destination already exists; no files were changed: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}-starter-", dir=destination.parent))
    try:
        _copy_shared_files(staging)
        _copy_sample(staging)
        (staging / ".tmp").mkdir()
        _generate_starter_assets(staging)
        _rename_package(staging)
        staging.rename(destination)
    except Exception:
        shutil.rmtree(staging)
        raise
    return destination


def main() -> int:
    """Parse command-line arguments and create the starter."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    try:
        created = create_starter(arguments.destination)
    except (
        FileExistsError,
        OSError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as error:
        parser.error(str(error))
    print(f"Created starter project at {created}")
    print("Follow README.md to replace the sample artwork and run the app.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
