from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8-sig", extra="ignore", populate_by_name=True
    )

    # Language model. Any service with an OpenAI-compatible chat API works. Without a key the app
    # answers with the best matching sentences instead.
    llm_api_key: str = Field("", validation_alias=AliasChoices("LLM_API_KEY", "GROQ_API_KEY"))
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = Field("openai/gpt-oss-20b", validation_alias=AliasChoices("LLM_MODEL", "GROQ_MODEL"))
    llm_max_tokens: int = 2000

    # Search by meaning. "local" runs a small model on this machine, "off" searches by words only.
    embeddings: Literal["local", "off"] = "local"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    chunk_size: int = 800
    chunk_overlap: int = 150
    top_k_results: int = 6

    data_dir: Path = Path("./data")
    max_upload_size_mb: int = 50
    max_pages: int = 2000
    # Deletes documents after this many days. 0 keeps them.
    retention_days: int = 0

    questions_per_minute: int = 20
    uploads_per_hour: int = 40

    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.files_dir.mkdir(parents=True, exist_ok=True)
    return settings
