from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL
from sqlalchemy.engine import make_url
from pydantic import Field as ConfigField, SecretStr as ConfigSecret


class Settings(BaseSettings):

    app_name: str = "Hollovest"

    app_env: Literal[
        "development",
        "testing",
        "production"
    ] = "development"

    hosted_database_url: ConfigSecret = ConfigField(default=ConfigSecret(""), validation_alias="DATABASE_URL")

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "holloenterprise"
    db_user: str = "postgres"
    db_password: str = ""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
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
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name
        )


@lru_cache
def get_settings() -> Settings:

    return Settings()