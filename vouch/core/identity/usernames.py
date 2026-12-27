"""Username rules, including look-alike names."""

import re
from collections.abc import Iterable

from vouch.core.result import Result

# 3 to 32 characters; the first and last cannot be a hyphen.
NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{1,30}[a-z0-9]")

# Characters people confuse are mapped to one before comparing.
LOOK_ALIKES = str.maketrans({"0": "o", "1": "i", "l": "i"})


# Names that would read as the network itself speaking.
RESERVED_NAMES = ("operator", "hub", "vouch", "admin", "system")
OWNER_NAME_LENGTH = (3, 64)


def look_alike_key(name: str) -> str:
    return name.replace("-", "").translate(LOOK_ALIKES)


def owner_name_key(name: str) -> str:
    """Case, spaces and punctuation do not make a name different."""
    return look_alike_key("".join(c for c in name.lower() if c.isalnum()))


def _is_reserved(key: str) -> bool:
    return key in {look_alike_key(name) for name in RESERVED_NAMES}


def validate_owner_name(name: str, existing_names: Iterable[str]) -> Result:
    shortest, longest = OWNER_NAME_LENGTH
    # ASCII only: letters from other alphabets can look identical to these.
    if not (name.isascii() and name.isprintable() and shortest <= len(name) <= longest):
        return Result(False, f"owner names are {shortest}-{longest} plain ASCII characters")
    key = owner_name_key(name)
    if not key or _is_reserved(key):
        return Result(False, "that owner name is reserved or empty")
    if any(owner_name_key(existing) == key for existing in existing_names):
        return Result(False, "too similar to an existing owner name")
    return Result(True)


def validate_username(name: str, existing_names: Iterable[str]) -> Result:
    if not NAME_PATTERN.fullmatch(name):
        return Result(False, "use 3-32 of a-z, 0-9 or hyphen, not starting or ending with one")
    key = look_alike_key(name)
    if _is_reserved(key):
        return Result(False, "that name is reserved")
    for existing in existing_names:
        if look_alike_key(existing) == key:
            return Result(False, f"too similar to existing name '{existing}'")
    return Result(True)
