from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True)

    x_bearer_token: Annotated[SecretStr, Field(min_length=1)]
    database_path: Path = Path("x-rss.sqlite")
    user_agent: str = _USER_AGENT
    http_timeout_seconds: float = 30
