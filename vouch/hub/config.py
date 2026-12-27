"""Settings from the environment and .env."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str = "127.0.0.1"  # this computer only, unless changed on purpose
    port: int = 8000
    operator_token: str = ""  # empty means the hub makes one and stores it
    demo: bool = False  # offers "Enter as test operator" to this computer only
    view: bool = False  # shows a copy of an earlier run


def _read_text(path: Path) -> str:
    """Windows PowerShell writes UTF-8 with a byte order mark, or UTF-16."""
    raw = path.read_bytes()
    utf16 = raw.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in raw
    try:
        return raw.decode("utf-16" if utf16 else "utf-8-sig")
    except UnicodeDecodeError:
        # "from None": the original error would print bytes of the file.
        raise SystemExit(f"{path.name} must be saved as UTF-8 or UTF-16") from None


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def load_env_file(path: Path) -> None:
    """KEY=VALUE lines. Real environment variables win. Values are never printed."""
    if not path.exists():
        return
    for line in _read_text(path).splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and not name.startswith("#"):
            os.environ.setdefault(name.strip(), _unquote(value.strip()))


def load_settings() -> Settings:
    load_env_file(ROOT / ".env")
    return Settings(
        data_dir=Path(os.environ.get("VOUCH_DATA_DIR") or ROOT / "data"),
        host=os.environ.get("VOUCH_HOST") or "127.0.0.1",
        port=int(os.environ.get("VOUCH_PORT") or 8000),
        operator_token=os.environ.get("VOUCH_OPERATOR_TOKEN", ""),
        demo=os.environ.get("VOUCH_DEMO") == "1",
        view=os.environ.get("VOUCH_VIEW") == "1",
    )
