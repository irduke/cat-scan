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
    sure_share: float = 0.25
    apart_seconds: float = 30
    port: int = 8765
    notify: list = dataclasses.field(default_factory=list)
    notify_at: int = 10
    notify_timeout: float = 60
    detectors: list = dataclasses.field(default_factory=lambda: list(models.DEFAULT))
    models: str = ""
    device: str = "auto"
    upside_down: bool = True
    overlap: float = 0.5
    min_score: dict = dataclasses.field(default_factory=dict)
    label_minutes: float = 45

    @property
    def models_directory(self):
        folder = self.models or os.environ.get("CAT_SCAN_MODELS")
        return Path(folder).expanduser() if folder else Path(self.data) / "models"


def _check(name, value, default):
    if name == "data":
        ok = isinstance(value, str) and value
    elif isinstance(default, bool):
        ok = isinstance(value, bool)
    elif isinstance(default, str):
        ok = isinstance(value, str)
    elif isinstance(default, list):
        ok = isinstance(value, list) and all(isinstance(v, str) for v in value)
    elif isinstance(default, dict):
        ok = isinstance(value, dict)
    else:
        number = (int,) if name in ("weekly", "port", "notify_at") else (int, float)
        ok = isinstance(value, number) and not isinstance(value, bool) and value >= 0
    if not ok:
        raise Wrong(f"{name} cannot be {value!r}")


def load(path=None):
    """The settings from `path`, or from the usual file, which may be missing."""
    named = path or os.environ.get("CAT_SCAN_CONFIG")
    path = Path(named or _home("XDG_CONFIG_HOME", ".config") / "cat-scan" / "cat-scan.toml")
    try:
        values = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if named:
            raise Wrong(f"{path} is not there") from None
        values = {}
    except (OSError, ValueError) as error:
        raise Wrong(f"{path}: {error}") from None

    defaults = Settings()
    known = {f.name for f in dataclasses.fields(Settings)}
    for name, value in values.items():
        if name not in known:
            raise Wrong(f"there is no setting {name}")
        _check(name, value, getattr(defaults, name))
    settings = Settings(**values)
    settings.data = Path(settings.data).expanduser()

    if settings.keep_days <= 0:
        raise Wrong("keep_days must be above 0")
    for name in ("sure_share", "overlap"):
        if getattr(settings, name) > 1:
            raise Wrong(f"{name} must be from 0 to 1")
    if settings.device not in ("auto", "cpu", "gpu"):
        raise Wrong("device must be auto, cpu or gpu")
    if settings.port > 65535:
        raise Wrong("port is too high")
    if not settings.detectors:
        raise Wrong("detectors is empty")
    for name in [*settings.detectors, *settings.min_score]:
        if name not in models.MODELS:
            raise Wrong(f"there is no detector {name}; there are {', '.join(models.MODELS)}")
    if not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in settings.min_score.values()):
        raise Wrong("min_score takes numbers from 0 to 1")
    return settings
