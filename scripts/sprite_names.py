"""Parse full-replacement wearable names into canonical category and item IDs."""

import re

PREFIX_PATTERN = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
CATEGORY_PATTERN = re.compile(r"^[a-z](?:[a-z-]*[a-z])?$")


def parse_wearable_name(filename):
    """Return category, canonical item ID and normalized number for an export."""
    if not filename.endswith(".png"):
        raise ValueError(f"{filename}: use the lowercase .png extension.")
    prefix, separator, category_number = filename[:-4].rpartition("_")
    match = re.fullmatch(r"([a-z][a-z-]*[a-z]|[a-z])([0-9]+)", category_number)
    if not separator or not PREFIX_PATTERN.fullmatch(prefix) or match is None:
        raise ValueError(
            f"{filename}: expected <prefix>_<category><number>.png; use a lowercase "
            "category ID, a lowercase alphanumeric prefix with optional internal "
            "hyphens or underscores, and trailing ASCII digits."
        )
    category, number = match.groups()
    if not CATEGORY_PATTERN.fullmatch(category):
        raise ValueError(
            f'{filename}: invalid category ID "{category}"; use lowercase letters and '
            "hyphens beginning with a letter."
        )
    normalized_number = (number.lstrip("0") or "0").rjust(3, "0")
    return category, f"{category}{normalized_number}", normalized_number
