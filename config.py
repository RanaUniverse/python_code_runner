from pathlib import Path

from pydantic import Field, SecretStr, BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class LocalBotApiSettings(BaseModel):
    """
    Settings for the self-hosted Telegram Bot API server.
    When enabled=False the bot talks to api.telegram.org as normal.
    """

    enabled: bool = Field(
        default=False,
        description="Use my own local Bot API server instead of api.telegram.org",
    )

    server_url: str = Field(
        default="http://localhost:8081",
        description="Where the local Bot API server is reachable, no trailing slash. "
        "In Docker compose with two containers this becomes http://telegram-bot-api:8081",
    )

    local_mode: bool = Field(
        default=True,
        description="True only if the bot can read the same filesystem as the "
        "Bot API server (same machine, or a shared volume at the same path).",
    )

    @property
    def base_url(self) -> str:
        return f"{self.server_url.rstrip('/')}/bot"

    @property
    def base_file_url(self) -> str:
        return f"{self.server_url.rstrip('/')}/file/bot"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    owner_name: str = "Rana Universe Python Owner"

    bot_token: SecretStr
    bot_local_api: LocalBotApiSettings = Field(
        default_factory=LocalBotApiSettings,
    )

    allowed_user_ids: list[int] = Field(
        min_length=1,
    )

    workspace_dir: Path = Path("workspace")

    run_command: str = "uv run main.py"  # fixed command for now
    run_timeout_seconds: int = Field(600, gt=0)

    max_zip_mb: int = Field(
        19, gt=0, le=20
    )  # cloud Bot API: bots can download max 20 MB
    max_unzipped_mb: int = Field(200, gt=0)
    max_files_in_zip: int = Field(5000, gt=0)
    max_log_mb: int = Field(10, gt=0)  # log file cap (disk protection)
    tail_chars: int = Field(2500, gt=0)  # how much output goes in the chat message
    cleanup_after_run: bool = False  # delete job folder (.venv can be big)
    bot_startup_notify_enabled: bool = True
    bot_admin_chat_id: int = 111222333


settings = Settings()  # type: ignore[call-arg]
