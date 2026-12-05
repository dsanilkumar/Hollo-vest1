from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import SecretStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL
from sqlalchemy.engine import make_url
from pydantic import Field as ConfigField, SecretStr as ConfigSecret


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    app_name: str = "Hollovest"

    app_version: str = "0.1.0"

    app_env: str = "development"

    hosted_database_url: ConfigSecret = ConfigField(default=ConfigSecret(""), validation_alias="DATABASE_URL")

    db_host: str = "localhost"

    db_port: int = 5432

    db_name: str = "holloenterprise"

    db_user: str = "postgres"

    db_password: SecretStr = SecretStr("")

    organization_id: UUID = UUID(
        "8e931d8d-a71c-4d0a-9a24-31ac3c703001"
    )

    session_expiry_hours: int = Field(
        default=24,
        ge=1,
        le=168
    )

    cookie_secure: bool = False

    ai_provider: Literal[
        "local",
        "groq"
    ] = "local"

    groq_api_key: SecretStr = SecretStr("")

    groq_model: str = "openai/gpt-oss-20b"

    ai_timeout_seconds: int = Field(
        default=20,
        ge=5,
        le=60
    )

    whatsapp_provider: Literal[
        "simulation",
        "disabled",
        "meta"
    ] = "simulation"

    whatsapp_auto_prepare: bool = True

    whatsapp_access_token: SecretStr = SecretStr("")

    whatsapp_phone_number_id: str = ""

    whatsapp_api_version: str = ""

    whatsapp_template_name: str = ""

    whatsapp_template_language: str = "en_US"

    whatsapp_timeout_seconds: int = Field(
        default=20,
        ge=5,
        le=60
    )

    whatsapp_webhook_enabled: bool = False

    whatsapp_webhook_verify_token: SecretStr = SecretStr("")

    whatsapp_app_secret: SecretStr = SecretStr("")

    voice_provider: Literal["simulation", "disabled"] = "simulation"

    voice_ai_provider: Literal["local", "groq"] = "local"

    follow_up_enabled: bool = True

    # Staff must approve every outgoing communication in the current product.
    staff_approval_required: bool = True

    integration_enabled: bool = True

    auto_retry_assignments: bool = True

    inventory_mode: Literal["company", "demo"] = "company"

    integration_branch_id: UUID | None = None

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def database_url(self) -> URL:

        hosted = self.hosted_database_url.get_secret_value()
        if hosted:
            url = make_url(hosted)
            if url.get_backend_name() not in {"postgres", "postgresql"}:
                raise ValueError("DATABASE_URL must be PostgreSQL")
            return url.set(drivername="postgresql+psycopg")
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name
        )


@lru_cache
def get_settings() -> Settings:

    return Settings()


settings = get_settings()