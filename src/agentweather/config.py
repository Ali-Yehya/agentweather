"""Settings: the city comes from config/city.yaml, secrets come from the environment."""

import os
from dataclasses import dataclass, fields
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
SECRET_NAMES = ("OPENWEATHER_API_KEY", "AQICN_TOKEN", "GROQ_API_KEY", "HOPSWORKS_API_KEY")


class ConfigError(RuntimeError):
    """A setting is missing or impossible. The message never contains a secret value."""


@dataclass(frozen=True)
class City:
    name: str
    country: str
    latitude: float
    longitude: float
    timezone: str

    def __post_init__(self) -> None:
        for name in ("latitude", "longitude"):
            value = getattr(self, name)
            if not isinstance(value, int | float):
                raise ConfigError(f"{name} must be a number, got {value!r}")
        if not -90 <= self.latitude <= 90:
            raise ConfigError(f"latitude must be between -90 and 90, got {self.latitude}")
        if not -180 <= self.longitude <= 180:
            raise ConfigError(f"longitude must be between -180 and 180, got {self.longitude}")
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
            raise ConfigError(f"timezone is not a known name: {self.timezone!r}") from None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def load_city(path: Path = ROOT / "config" / "city.yaml") -> City:
    values = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    names = [field.name for field in fields(City)]
    missing = [name for name in names if name not in values]
    if missing:
        raise ConfigError(f"{path.name} is missing: {', '.join(missing)}")
    return City(**{name: values[name] for name in names})


def load_env_file() -> None:
    """Read .env for local runs. Values already in the environment win, as on GitHub."""
    load_dotenv(ROOT / ".env", override=False)


def require_settings(*names: str) -> dict[str, str]:
    """Return the named environment settings, or raise one error that lists every missing one."""
    values = {name: os.environ.get(name, "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ConfigError(
            f"Missing settings: {', '.join(missing)}. "
            "Add them to .env (see .env.example) or to the GitHub Actions secrets."
        )
    return values
