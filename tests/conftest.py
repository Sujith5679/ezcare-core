import pytest


@pytest.fixture(autouse=True)
def isolate_settings_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "EZCARE_PORT",
        "EZCARE_LOG_LEVEL",
        "EZCARE_CORS_ORIGINS",
        "EZCARE_SUPABASE_URL",
        "EZCARE_SUPABASE_PUBLISHABLE_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
