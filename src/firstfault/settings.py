"""Settings read from .env. The key is a SecretStr, so printing the settings never reveals it."""

from pathlib import Path

from pydantic import PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY = Path(__file__).parents[2]


class ModelSettings(BaseSettings):
    # The second file is for people who installed FirstFault. It lies in the folder they are in.
    model_config = SettingsConfigDict(
        env_file=(REPOSITORY / ".env", ".env"), env_prefix="MODEL_", extra="ignore"
    )

    base_url: str
    api_key: SecretStr
    name: str
    # In tokens. Older messages are summarised before they fill it.
    context_window: PositiveInt = 262_144
