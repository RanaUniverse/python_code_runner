from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: SecretStr
    allowed_user_ids: list[int] = Field(
        min_length=1,
    )

    workspace_dir: Path = Path("workspace")
    run_command: str = "uv run main.py"  # fixed command for now
    run_timeout_seconds: int = Field(600, gt=0)

    max_zip_mb: int = Field(
        20, gt=0, le=20
    )  # cloud Bot API: bots can download max 20 MB
    max_unzipped_mb: int = Field(200, gt=0)
    max_files_in_zip: int = Field(5000, gt=0)
    max_log_mb: int = Field(10, gt=0)  # log file cap (disk protection)
    tail_chars: int = Field(2500, gt=0)  # how much output goes in the chat message
    cleanup_after_run: bool = True  # delete job folder (.venv can be big)


settings = Settings()  # type: ignore[call-arg]
