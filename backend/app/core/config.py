from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Caucasus University Parking System"
    version: str = "0.1.0"
    #: "dev" enables /api/dev/* and `make seed`; set APP_ENV=prod for a real deployment.
    app_env: Literal["dev", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://parking:parking@localhost:5433/parking"
    data_source: str = "mock"
    timezone: str = "Asia/Tbilisi"
    cors_origins: str = "http://localhost:5173"

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
