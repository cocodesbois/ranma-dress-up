"""Guarded file publication and recoverable backups for full project imports."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath


def checked_path(root, relative):
    """Resolve an exact regular-file destination, rejecting links and case aliases."""
    parts = PurePosixPath(relative).parts
    if (
        not parts or "\\" in relative or ":" in relative
        or PurePosixPath(relative).is_absolute()
        or any(part in ("", ".", "..") for part in relative.split("/"))
    ):
        raise RuntimeError(f"Unsafe project path: {relative}")
    current = Path(root).resolve()
    for index, part in enumerate(parts):
        if current.exists():
            aliases = [entry.name for entry in current.iterdir()
                       if entry.name.casefold() == part.casefold()]
            if aliases and aliases != [part]:
                raise RuntimeError(
                    f"Case-insensitive path collision: {relative} ({aliases}); "
                    "rename or move the conflicting path before importing."
                )
        current = current / part
        if current.is_symlink() or current.resolve() != current.absolute():
            raise RuntimeError(f"Links are not allowed in import paths: {current}")
        if current.exists():
            if index < len(parts) - 1 and not current.is_dir():
                raise RuntimeError(f"Expected directory: {current}")
            if index == len(parts) - 1 and not current.is_file():
                raise RuntimeError(f"Expected regular file: {current}")
    return current


def digest(path):
    """Hash a regular file, or represent a missing file as null."""
    if not path.exists():
        return None
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            result.update(block)
    return result.hexdigest()


def snapshot(root, paths):
    """Capture guarded paths before staging; null hashes reserve absent destinations."""
    return {relative: digest(checked_path(root, relative)) for relative in sorted(set(paths))}


def verify_snapshot(root, expected):
    """Refuse publication if any planned input or destination changed externally."""
    for relative, expected_digest in expected.items():
        if digest(checked_path(root, relative)) != expected_digest:
            raise RuntimeError(f"{relative} changed since planning; nothing may overwrite it. Re-plan.")


def clear_imported_inputs(root, expected):
    """Remove only unchanged imported .tmp files after successful publication."""
    for relative in expected:
        parts = PurePosixPath(relative).parts
        if len(parts) != 2 or parts[0] != ".tmp":
            raise RuntimeError(f"Refusing to remove non-temporary input: {relative}")
    verify_snapshot(root, expected)
    for relative, expected_digest in expected.items():
        target = checked_path(root, relative)
        if digest(target) != expected_digest:
            raise RuntimeError(f"{relative} changed during cleanup; it was not removed.")
        target.unlink()


def _write_target(staged, target):
    """Atomically replace a single file (also the publication failure injection seam)."""
    os.replace(staged, target)


def _remove_target(target):
    """Remove one explicitly identified obsolete workflow-owned file."""
    target.unlink()


def _restore_target(backup, target):
    """Restore bytes without consuming the recoverable backup."""
    temporary = target.with_name(target.name + ".import-restore")
    # Exclusive creation avoids overwriting unrelated files, even during recovery.
    handle = temporary.open("xb")
    try:
        with handle:
            handle.write(backup.read_bytes())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _save_journal(directory, journal):
    """Keep durable intent and explicit, guarded recovery instructions beside backups."""
    text = json.dumps(journal, indent=2) + "\n"
    temporary = directory / "journal.next"
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, directory / "journal.json")
    instructions = [
        "Project import recovery",
        f"Status: {journal['status']}",
        f"Project: {journal['projectRoot']}",
        "Stop import/dev/build processes before recovery. Keep this directory.",
        "journal.json records SHA-256 before/after hashes for each exact path.",
        "For each entry below, inspect the target first. If it has the BEFORE hash,",
        "it is already restored. If it has the AFTER hash (null means absent),",
        "restore its backup with a file copy, or delete it if no backup exists.",
        "If neither hash matches, preserve the external edit and reconcile manually;",
        "NEVER overwrite it automatically. Backups are relative to this directory.",
        "For a committed import these same instructions undo the import, provided",
        "no newer edits/imports conflict. Do not retry until pending recovery is resolved.",
        "After manual recovery, set journal.json status to rolled-back, then re-plan.",
        "",
    ]
    for entry in journal["files"]:
        instructions.extend([
            f"Target: {Path(journal['projectRoot']) / entry['path']}",
            f"  BEFORE SHA-256: {entry['before']}",
            f"  AFTER SHA-256: {entry['after']}",
            f"  Restore from: {directory / entry['backup']}" if entry["backup"]
            else "  Recovery action: delete only if target matches AFTER hash.",
        ])
    (directory / "RECOVERY.txt").write_text("\n".join(instructions) + "\n", encoding="utf-8")


def publish(root, staged, changes, expected, directory):
    """Publish a staged full set, rolling back only bytes still owned by this attempt.

    Backups and a write-ahead journal survive success, failed rollback and interruption.
    Per-file replacements are atomic; the entire multi-file set is not reader-atomic.
    """
    verify_snapshot(root, expected)
    journal = {"status": "prepared", "projectRoot": str(root.resolve()), "files": []}
    for relative in changes:
        target = checked_path(root, relative)
        before = expected[relative]
        after = digest(staged / relative) if (staged / relative).exists() else None
        backup_relative = f"backups/{relative}" if before is not None else None
        if backup_relative:
            backup = directory / backup_relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(target.read_bytes())
            if digest(backup) != before:
                raise RuntimeError(f"{relative} changed while backing up; re-plan.")
        journal["files"].append({
            "path": relative, "before": before, "after": after, "backup": backup_relative,
        })
    _save_journal(directory, journal)
    attempted = []
    created_directories = []
    try:
        verify_snapshot(root, expected)
        for entry in journal["files"]:
            relative = entry["path"]
            target = checked_path(root, relative)
            if digest(target) != entry["before"]:
                raise RuntimeError(f"{relative} changed during publication.")
            if entry["before"] == entry["after"]:
                continue
            # Persist intent BEFORE mutation, so an interrupted rename is recoverable.
            journal["status"] = f"publishing {relative}"
            _save_journal(directory, journal)
            attempted.append(entry)
            if entry["after"] is None:
                _remove_target(target)
            else:
                missing = []
                parent = target.parent
                while not parent.exists():
                    missing.append(parent)
                    parent = parent.parent
                for parent in reversed(missing):
                    parent.mkdir()
                    created_directories.append(parent)
                _write_target(staged / relative, target)
        journal["status"] = "committed"
        _save_journal(directory, journal)
    except BaseException as error:
        problems = []
        for entry in reversed(attempted):
            try:
                target = checked_path(root, entry["path"])
                current = digest(target)
                if current == entry["before"]:
                    continue
                if current != entry["after"]:
                    raise RuntimeError("external edit preserved; reconcile manually")
                if entry["backup"]:
                    backup = directory / entry["backup"]
                    if digest(backup) != entry["before"]:
                        raise RuntimeError("backup changed; reconcile manually")
                    _restore_target(backup, target)
                else:
                    target.unlink()
            except (OSError, RuntimeError) as rollback_error:
                problems.append(f"{entry['path']}: {rollback_error}")
        for parent in reversed(created_directories):
            try:
                parent.rmdir()
            except OSError:
                if parent.exists() and not any(parent.iterdir()):
                    problems.append(f"Could not remove empty directory {parent}")
        journal["status"] = "recovery-required" if problems else "rolled-back"
        journal["problems"] = problems
        try:
            _save_journal(directory, journal)
        except OSError as journal_error:
            problems.append(f"Could not update recovery journal: {journal_error}")
        outcome = "rollback incomplete" if problems else "all published changes rolled back"
        raise RuntimeError(
            f"Project import failed; {outcome}: {error}\n"
            + "\n".join(problems)
            + f"\nRetain {directory}; follow {directory / 'RECOVERY.txt'} "
            f"using {directory / 'journal.json'}."
        ) from error
