"""FastAPI dependencies shared across routes."""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from earthlens.agents.document_chat import DocumentChatService
from earthlens.config.settings import Settings, get_settings
from earthlens.db.document_store import PostgresDocumentStore
from earthlens.db.feedback_store import FeedbackStore, PostgresFeedbackStore
from earthlens.db.health import check_database
from earthlens.db.monitoring_store import MonitoringStore, PostgresMonitoringStore
from earthlens.db.session import create_session_factory
from earthlens.llm.anthropic_provider import AnthropicMessagesProvider
from earthlens.llm.openai_provider import OpenAIResponsesProvider
from earthlens.llm.provider import LLMProvider
from earthlens.retrieval.embedder import SentenceTransformerEmbedder
from earthlens.retrieval.reranker import SentenceTransformerCrossEncoder
from earthlens.schemas.health import DependencyHealth
from earthlens.tools.ndvi import NdviService
from earthlens.tools.raster import LandsatRasterReader, PlanetaryComputerSigner
from earthlens.tools.stac import PlanetaryComputerStacClient, StacClient


@lru_cache
def _document_embedder(
    model_id: str, revision: str, dimensions: int, batch_size: int
) -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder(
        model_id=model_id,
        revision=revision,
        dimensions=dimensions,
        batch_size=batch_size,
    )


@lru_cache
def _document_reranker(
    model_id: str, revision: str, batch_size: int, max_length: int
) -> SentenceTransformerCrossEncoder:
    return SentenceTransformerCrossEncoder(
        model_id=model_id,
        revision=revision,
        batch_size=batch_size,
        max_length=max_length,
    )


@lru_cache
def _openai_provider(
    api_key: str, model: str, timeout_seconds: float, max_retries: int
) -> OpenAIResponsesProvider:
    return OpenAIResponsesProvider(
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )


@lru_cache
def _anthropic_provider(
    api_key: str, model: str, timeout_seconds: float, max_retries: int
) -> AnthropicMessagesProvider:
    return AnthropicMessagesProvider(
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )


def get_database_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DependencyHealth:
    """Return a normalized database health result."""
    return check_database(settings)


def get_llm_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DependencyHealth:
    """Report whether the selected answer path has its required credentials."""
    if settings.answer_configuration != "grounded_llm_v3":
        return DependencyHealth(status="disabled")
    if settings.llm_provider in {"openai", "anthropic"} and settings.llm_api_key is not None:
        return DependencyHealth(status="healthy")
    return DependencyHealth(status="unavailable")


def get_document_chat_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentChatService:
    """Construct the documentation service from configured retrieval adapters."""
    session_factory = create_session_factory(
        str(settings.database_url), settings.database_connect_timeout_seconds
    )
    store = PostgresDocumentStore(session_factory)
    embedder = None
    if settings.retrieval_mode in {"dense", "hybrid", "hybrid_reranked"}:
        embedder = _document_embedder(
            settings.document_embedding_model,
            settings.document_embedding_revision,
            settings.document_embedding_dimensions,
            settings.embedding_batch_size,
        )
    reranker = None
    if settings.retrieval_mode == "hybrid_reranked":
        reranker = _document_reranker(
            settings.reranker_model,
            settings.reranker_revision,
            settings.reranker_batch_size,
            settings.reranker_max_length,
        )
    llm_provider: LLMProvider | None = None
    if settings.answer_configuration == "grounded_llm_v3":
        if settings.llm_provider is None or settings.llm_api_key is None:
            raise RuntimeError(
                "grounded_llm_v3 requires EARTHLENS_LLM_PROVIDER and EARTHLENS_LLM_API_KEY"
            )
        provider_factory = (
            _openai_provider if settings.llm_provider == "openai" else _anthropic_provider
        )
        llm_provider = provider_factory(
            settings.llm_api_key.get_secret_value(),
            settings.chat_model,
            settings.llm_timeout_seconds,
            settings.llm_max_retries,
        )
    return DocumentChatService(
        store=store,
        retrieval_mode=settings.retrieval_mode,
        top_k=settings.retrieval_top_k,
        embedder=embedder,
        reranker=reranker,
        candidate_k=settings.retrieval_candidate_k,
        reranker_candidate_k=settings.reranker_candidate_k,
        rrf_k=settings.reciprocal_rank_fusion_k,
        reranker_minimum_score=settings.reranker_minimum_score,
        answer_configuration=settings.answer_configuration,
        llm_provider=llm_provider,
        llm_prompt_version=settings.llm_prompt_version,
        llm_max_output_tokens=settings.llm_max_output_tokens,
        llm_fallback_to_extractive=settings.llm_fallback_to_extractive,
    )


def get_stac_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[StacClient]:
    """Construct the replaceable STAC adapter."""
    client = PlanetaryComputerStacClient(
        settings.stac_api_url,
        timeout_seconds=settings.stac_timeout_seconds,
        max_attempts=settings.stac_max_attempts,
    )
    try:
        yield client
    finally:
        client.close()


def get_ndvi_service(
    settings: Annotated[Settings, Depends(get_settings)],
    stac_client: Annotated[StacClient, Depends(get_stac_client)],
) -> NdviService:
    """Construct the deterministic analysis service and its I/O adapters."""
    reader = LandsatRasterReader(PlanetaryComputerSigner(), max_pixels=settings.max_raster_pixels)
    return NdviService(
        stac_client=stac_client,
        raster_reader=reader,
        artifact_dir=settings.artifact_dir,
        stac_api=settings.stac_api_url,
    )


def get_feedback_store(
    settings: Annotated[Settings, Depends(get_settings)],
) -> FeedbackStore:
    """Construct the PostgreSQL feedback repository."""
    session_factory = create_session_factory(
        str(settings.database_url), settings.database_connect_timeout_seconds
    )
    return PostgresFeedbackStore(session_factory)


def get_monitoring_store(
    settings: Annotated[Settings, Depends(get_settings)],
) -> MonitoringStore:
    """Construct the read-only operational metrics repository."""
    session_factory = create_session_factory(
        str(settings.database_url), settings.database_connect_timeout_seconds
    )
    return PostgresMonitoringStore(session_factory)
