from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Steam
    steam_web_api_key: str
    steam_id: str

    # IsThereAnyDeal
    itad_api_key: str

    # Telegram
    telegram_bot_token: str
    telegram_chat_id: str

    # Scheduler
    check_interval_hours: int = 6

    # Database
    db_path: str = "/data/tracker.db"

    @field_validator("steam_id")
    @classmethod
    def validate_steam_id(cls, v: str) -> str:
        if not v.isdigit() or len(v) != 17:
            raise ValueError("STEAM_ID must be a 17-digit SteamID64")
        return v


def get_settings() -> Settings:
    return Settings()
