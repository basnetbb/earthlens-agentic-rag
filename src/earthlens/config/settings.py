"""Environment-backed settings with safe production validation."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from ``EARTHLENS_*`` environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="EARTHLENS_",
        extra="ignore",
    )

    app_name: str = "EarthLens API"
    app_version: str = "0.1.0"
    environment: Literal["local", "test", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False

    database_url: PostgresDsn = PostgresDsn(
        "postgresql+psycopg://earthlens:earthlens_dev_only@localhost:55432/earthlens"
    )
    database_connect_timeout_seconds: int = 2

    data_dir: Path = Path("data")
    document_cache_dir: Path = Path("data/cache/documents")
    source_registry_path: Path = Path("data/sources.yaml")
    download_timeout_seconds: float = 20.0
    download_max_attempts: int = 3
    chunk_target_tokens: int = 600
    chunk_overlap_tokens: int = 80

    document_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    document_embedding_revision: str = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    document_embedding_dimensions: int = 384
    embedding_batch_size: int = 32
    retrieval_mode: Literal["lexical", "dense", "hybrid", "hybrid_reranked"] = "hybrid_reranked"
    retrieval_top_k: int = 5
    retrieval_candidate_k: int = 20
    reciprocal_rank_fusion_k: int = 60
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    reranker_revision: str = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
    reranker_batch_size: int = 16
    reranker_candidate_k: int = 10
    reranker_max_length: int = 256
    reranker_minimum_score: float | None = -4.5
    answer_configuration: Literal["extractive_v1", "focused_extractive_v2", "grounded_llm_v3"] = (
        "grounded_llm_v3"
    )

    stac_api_url: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    stac_timeout_seconds: float = 15.0
    stac_max_attempts: int = 3
    stac_max_results: int = 5
    stac_max_date_range_days: int = 366
    max_aoi_area_km2: float = 25.0
    max_raster_pixels: int = 1_000_000
    artifact_dir: Path = Path("artifacts")

    llm_provider: Literal["openai", "anthropic"] | None = "anthropic"
    llm_api_key: SecretStr | None = None
    chat_model: str = "claude-sonnet-4-6"
    llm_prompt_version: Literal[
        "document-answer-grounded-v3", "document-answer-grounded-concise-v4"
    ] = "document-answer-grounded-concise-v4"
    llm_max_output_tokens: int = 700
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_fallback_to_extractive: bool = True
    embedding_model: str | None = None

    @model_validator(mode="after")
    def reject_development_credentials_in_production(self) -> Self:
        """Prevent an obvious local password from reaching production."""
        if self.environment == "production" and "dev_only" in str(self.database_url):
            raise ValueError("production cannot use the development database password")
        if (
            self.environment == "production"
            and self.answer_configuration == "grounded_llm_v3"
            and (self.llm_provider is None or self.llm_api_key is None)
        ):
            raise ValueError(
                "production grounded LLM configuration requires a provider and API key"
            )
        if self.chunk_overlap_tokens >= self.chunk_target_tokens:
            raise ValueError("chunk overlap must be smaller than the target chunk size")
        if self.retrieval_candidate_k < self.retrieval_top_k:
            raise ValueError("retrieval candidate count must be at least retrieval top-k")
        if not self.retrieval_top_k <= self.reranker_candidate_k <= self.retrieval_candidate_k:
            raise ValueError("reranker candidates must be between top-k and fused candidates")
        if self.reciprocal_rank_fusion_k <= 0:
            raise ValueError("RRF k must be positive")
        if self.stac_max_results < 1 or self.stac_max_results > 5:
            raise ValueError("STAC maximum results must be between 1 and 5")
        if self.stac_timeout_seconds <= 0 or self.stac_max_attempts < 1:
            raise ValueError("STAC timeout and maximum attempts must be positive")
        if self.stac_max_date_range_days < 1:
            raise ValueError("STAC maximum date range must be positive")
        if self.max_aoi_area_km2 <= 0:
            raise ValueError("maximum AOI area must be positive")
        if self.max_raster_pixels < 1:
            raise ValueError("maximum raster pixels must be positive")
        if self.llm_max_output_tokens < 100:
            raise ValueError("LLM maximum output tokens must be at least 100")
        if self.llm_timeout_seconds <= 0 or self.llm_max_retries < 0:
            raise ValueError("LLM timeout must be positive and retries cannot be negative")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
