"""Application email settings. Test and historical environments ignore these."""

import re
from pathlib import Path

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SMTP_ENV = Path(__file__).resolve().parents[2] / ".env.smtp.local"
EMAIL = re.compile(r"[a-z0-9][a-z0-9._+%-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}")


def is_application_email(value: str) -> bool:
    return (
        len(value) <= 254
        and EMAIL.fullmatch(value) is not None
        and value.rsplit(".", 1)[-1] not in {"test", "example", "invalid", "localhost"}
    )


class ProductEmail(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="EZCARE_SMTP_", env_file=SMTP_ENV, env_file_encoding="utf-8", extra="ignore"
    )

    enabled: bool = False
    host: str = "smtp-relay.brevo.com"
    port: int = Field(default=465, ge=465, le=465)
    username: str = ""
    password: SecretStr = SecretStr("")
    from_email: str = ""
    from_name: str = "EzCare"

    @model_validator(mode="after")
    def validate_sender(self):
        if self.enabled:
            password = self.password.get_secret_value()
            if (
                not re.fullmatch(r"[a-z0-9.-]+", self.host)
                or "." not in self.host
                or not is_application_email(self.from_email)
                or any(
                    not value or len(value) > 256 or not value.isascii() or not value.isprintable()
                    for value in (self.username, password, self.from_name)
                )
            ):
                raise ValueError("Invalid application SMTP settings")
        return self


def product_email() -> ProductEmail:
    try:
        return ProductEmail()
    except ValidationError:
        raise RuntimeError("Check the private application SMTP configuration.") from None
