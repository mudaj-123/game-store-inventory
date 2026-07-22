from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_timezone: str = "Asia/Shanghai"
    secret_key: str = "development-only-change-me"
    database_url: str = "sqlite:///./inventory.db"
    auto_import_local_catalog: bool = True
    local_catalog_path: Path = Path("./data/catalog/barcode_catalog.csv")
    local_cover_dir: Path = Path("./data/catalog/covers")
    catalog_import_mode: str = "ADD_ONLY"
    default_low_stock_threshold: int = 1
    default_overstock_threshold: int | None = 10
    stale_stock_days: int = 30
    allow_offline_out: bool = False
    undo_window_minutes: int = 10
    enforce_barcode_check_digit: bool = False
    session_https_only: bool = False
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:example@example.com"
    alert_webhook_url: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
