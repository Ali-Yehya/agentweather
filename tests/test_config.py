"""Settings load, and a missing key gives a clear error that never prints a key."""

from zoneinfo import ZoneInfo

import pytest

from agentweather.config import ConfigError, load_city, require_settings


def test_city_file_describes_karachi():
    city = load_city()

    assert (city.name, city.country) == ("Karachi", "Pakistan")
    assert (city.latitude, city.longitude) == (24.8607, 67.0011)
    assert city.tz == ZoneInfo("Asia/Karachi")


def test_city_file_with_a_missing_field_names_that_field(tmp_path):
    path = tmp_path / "city.yaml"
    path.write_text("name: Karachi\ncountry: Pakistan\nlatitude: 24.8\ntimezone: Asia/Karachi\n")

    with pytest.raises(ConfigError, match="longitude"):
        load_city(path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", "124.8"),
        ("latitude", ""),
        ("latitude", '"24.86"'),
        ("longitude", "267.0"),
        ("longitude", ""),
        ("timezone", "Asia/Atlantis"),
        ("timezone", "Asia"),
        ("timezone", ""),
        ("timezone", '""'),
    ],
)
def test_city_file_with_an_impossible_value_is_refused(tmp_path, field, value):
    fields = {
        "name": "Karachi",
        "country": "Pakistan",
        "latitude": 24.8607,
        "longitude": 67.0011,
        "timezone": "Asia/Karachi",
        field: value,
    }
    path = tmp_path / "city.yaml"
    path.write_text("\n".join(f"{key}: {val}" for key, val in fields.items()))

    with pytest.raises(ConfigError, match=field):
        load_city(path)


def test_settings_come_back_without_stray_spaces(monkeypatch):
    monkeypatch.setenv("AQICN_TOKEN", "  planted-aqicn-value \n")

    assert require_settings("AQICN_TOKEN") == {"AQICN_TOKEN": "planted-aqicn-value"}


@pytest.mark.parametrize("blank", [None, "", "   "])
def test_missing_or_blank_settings_are_all_named_in_one_error(monkeypatch, blank):
    for name in ("GROQ_API_KEY", "AQICN_TOKEN"):
        if blank is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, blank)

    with pytest.raises(ConfigError) as error:
        require_settings("GROQ_API_KEY", "AQICN_TOKEN")

    message = str(error.value)
    assert "GROQ_API_KEY" in message
    assert "AQICN_TOKEN" in message
    assert ".env" in message


def test_missing_key_error_never_prints_the_keys_that_are_set(monkeypatch):
    monkeypatch.setenv("OPENWEATHER_API_KEY", "planted-openweather-value")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(ConfigError) as error:
        require_settings("OPENWEATHER_API_KEY", "GROQ_API_KEY")

    assert "planted-openweather-value" not in str(error.value)
    assert "planted-openweather-value" not in repr(error.value)
