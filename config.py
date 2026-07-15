"""
config.py

Single source of truth for all application configuration.
Loads values from .env via pydantic-settings AND explicitly calls
load_dotenv() so that legacy os.getenv() callers (groq_client.py, etc.)
also see the values from .env without modification.
"""
import logging
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env into os.environ FIRST — this keeps groq_client.py working
# without any changes to that file.
load_dotenv(override=True)

logger = logging.getLogger("config")


class Settings(BaseSettings):
    bot_token: str = Field(alias="BOT_TOKEN")
    groq_api_key_1: str = Field(alias="GROQ_API_KEY_1")
    groq_api_key_2: str = Field(alias="GROQ_API_KEY_2")
    groq_api_key_3: str = Field(alias="GROQ_API_KEY_3")
    database_url: str = Field(
        default="sqlite+aiosqlite:///dev.db",
        alias="DATABASE_URL",
    )
    chroma_persist_directory: str = Field(
        default="./chroma_db",
        alias="CHROMA_PERSIST_DIRECTORY",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )


settings = Settings()
