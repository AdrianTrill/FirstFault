"""Settings read from .env. The key is a SecretStr, so printing the settings never reveals it."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY = Path(__file__).parents[2]


class ModelSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPOSITORY / ".env", env_prefix="MODEL_", extra="ignore"
    )

    base_url: str
    api_key: SecretStr
    name: str
