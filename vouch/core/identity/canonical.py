"""One exact byte form of signed data, so signer and checker always agree."""

import json
from typing import Any

# Browsers lose precision above this, which would change the signed bytes.
MAX_SAFE_INTEGER = 2**53 - 1


def canonical_json(data: Any) -> bytes:
    """Sorted keys, no spaces, UTF-8. Raises ValueError for unsignable data."""
    _check_signable(data)
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return text.encode("utf-8")


def _check_signable(value: Any) -> None:
    # Decimals are refused: Python writes 1.0 where JavaScript writes 1.
    if value is None or isinstance(value, (str, bool)):
        return
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INTEGER:
            raise ValueError("integer too large to sign")
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _check_signable(item)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            # ASCII keys sort the same way in Python and JavaScript.
            if not isinstance(key, str) or not key.isascii():
                raise ValueError("keys must be ASCII text")
            _check_signable(item)
        return
    raise ValueError(f"cannot sign a value of type {type(value).__name__}")
