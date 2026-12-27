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


def load_env_file(path: Path) -> None:
    """KEY=VALUE lines. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip())


def load_settings() -> Settings:
    load_env_file(ROOT / ".env")
    return Settings(
        data_dir=Path(os.environ.get("VOUCH_DATA_DIR") or ROOT / "data"),
        host=os.environ.get("VOUCH_HOST") or "127.0.0.1",
        port=int(os.environ.get("VOUCH_PORT") or 8000),
        operator_token=os.environ.get("VOUCH_OPERATOR_TOKEN", ""),
    )
