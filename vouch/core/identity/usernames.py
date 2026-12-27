"""Username rules, including look-alike names."""

import re
from collections.abc import Iterable

from vouch.core.result import Result

# 3 to 32 characters; the first and last cannot be a hyphen.
NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{1,30}[a-z0-9]")

# Characters people confuse are mapped to one before comparing.
LOOK_ALIKES = str.maketrans({"0": "o", "1": "i", "l": "i"})


def look_alike_key(name: str) -> str:
    return name.translate(LOOK_ALIKES)


def validate_username(name: str, existing_names: Iterable[str]) -> Result:
    if not NAME_PATTERN.fullmatch(name):
        return Result(False, "use 3-32 of a-z, 0-9 or hyphen, not starting or ending with one")
    key = look_alike_key(name)
    for existing in existing_names:
        if look_alike_key(existing) == key:
            return Result(False, f"too similar to existing name '{existing}'")
    return Result(True)
