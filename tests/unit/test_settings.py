from pathlib import Path

import pytest
from pydantic import ValidationError

from ezcare_core.config import DEFAULT_CORS_ORIGINS, Settings


def test_local_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.port == 8000
    assert settings.log_level == "INFO"
    assert settings.cors_origins == DEFAULT_CORS_ORIGINS


def test_environment_overrides_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'EZCARE_PORT=8100\nEZCARE_CORS_ORIGINS=["http://localhost:4200"]\n', encoding="utf-8"
    )
    monkeypatch.setenv("EZCARE_PORT", "8200")
    monkeypatch.setenv("EZCARE_LOG_LEVEL", "WARNING")

    settings = Settings(_env_file=env_file)

    assert settings.port == 8200
    assert settings.log_level == "WARNING"
    assert settings.cors_origins == ("http://localhost:4200",)


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://example.test",
        "http://localhost:5173/",
        "http://localhost:5173?token=value",
        "http://user@localhost",
        "http://localhost:99999",
        "http://localhost:80",
        "http://LOCALHOST:5173",
    ],
)
def test_rejects_unsafe_origins(origin: str) -> None:
    with pytest.raises(ValidationError, match="cors_origins"):
        Settings(cors_origins=(origin,), _env_file=None)


@pytest.mark.parametrize(
    ("name", "value", "field"),
    [("EZCARE_PORT", "0", "port"), ("EZCARE_LOG_LEVEL", "trace", "log_level")],
)
def test_rejects_invalid_environment(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, field: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError, match=field):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("url", "key"),
    [
        (None, "sb_publishable_abcdefghijklmnop"),
        ("http://127.0.0.1:54321", None),
        ("http://127.0.0.1:54321", "sb_secret_abcdefghijklmnop"),
        ("http://localhost:54321", "sb_publishable_abcdefghijklmnop"),
        ("https://example.test", "sb_publishable_abcdefghijklmnop"),
        ("http://127.0.0.1:54321/path", "sb_publishable_abcdefghijklmnop"),
        ("http://127.0.0.1:0", "sb_publishable_abcdefghijklmnop"),
        ("http://127.0.0.1:99999", "sb_publishable_abcdefghijklmnop"),
    ],
)
def test_auth_settings_allow_only_local_project_origin_and_publishable_key(url, key):
    with pytest.raises(ValidationError, match="Supabase") as failure:
        Settings(supabase_url=url, supabase_publishable_key=key, _env_file=None)
    assert "sb_secret_" not in str(failure.value)
