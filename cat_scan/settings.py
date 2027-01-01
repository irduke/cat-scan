"""The one settings file. Every setting has a default."""

import dataclasses
import os
import tomllib
from pathlib import Path

from . import models


class Wrong(Exception):
    """A mistake in the settings."""


def _home(variable, fallback):
    return Path(os.environ.get(variable) or Path.home() / fallback)


def _data():
    return _home("XDG_DATA_HOME", ".local/share") / "cat-scan"


@dataclasses.dataclass
class Settings:
    source: str = ""
    data: Path = dataclasses.field(default_factory=_data)
    keep_days: float = 30
    weekly: int = 40
    port: int = 8765
    notify: list = dataclasses.field(default_factory=list)
    notify_at: int = 10
    detectors: list = dataclasses.field(default_factory=lambda: list(models.DEFAULT))
    label_gap_seconds: float = 2


def _fits(name, value):
    if name in ("source", "data"):
        return isinstance(value, str) and (name == "source" or value != "")
    if name in ("notify", "detectors"):
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    number = int if name in ("weekly", "port", "notify_at") else (int, float)
    return isinstance(value, number) and not isinstance(value, bool) and value >= 0


def load(path=None):
    """The settings from `path`, or from the usual file, which may be missing."""
    usual = _home("XDG_CONFIG_HOME", ".config") / "cat-scan" / "cat-scan.toml"
    try:
        values = tomllib.loads(Path(path or usual).read_text(encoding="utf-8"))
    except FileNotFoundError:
        if path:
            raise Wrong(f"{path} is not there") from None
        values = {}
    except (OSError, ValueError) as error:
        raise Wrong(f"{path or usual}: {error}") from None

    known = {f.name for f in dataclasses.fields(Settings)}
    for name, value in values.items():
        if name not in known:
            raise Wrong(f"there is no setting {name}")
        if not _fits(name, value):
            # Without the value: the notify command may hold a password.
            raise Wrong(f"{name} has a value that it cannot take")
    settings = Settings(**values)
    settings.data = Path(settings.data).expanduser()

    if settings.keep_days <= 0:
        raise Wrong("keep_days must be above 0")
    if settings.port > 65535:
        raise Wrong("port is too high")
    if not settings.detectors or not set(settings.detectors) <= set(models.MODELS):
        raise Wrong(f"detectors must be some of {', '.join(models.MODELS)}")
    return settings
