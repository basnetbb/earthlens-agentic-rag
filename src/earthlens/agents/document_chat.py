"""Retrieved, grounded documentation answers with explicit abstention."""

import time
from dataclasses import dataclass
from typing import Literal

from earthlens.agents.answer_composer import (
    AnswerComposer,
    ExtractiveCitationComposerV1,
    FocusedExtractiveComposerV2,
    GroundedLLMComposerV3,
)
from earthlens.db.document_store import ChatLog, DocumentStore, RetrievalLog
from earthlens.llm.provider import LLMProvider, LLMUsage
from earthlens.retrieval.baselines import DenseRetriever, LexicalRetriever, RetrievalResult
from earthlens.retrieval.embedder import DocumentEmbedder
from earthlens.retrieval.hybrid import CrossEncoderRerankedRetriever, ReciprocalRankFusionRetriever
from earthlens.retrieval.reranker import DocumentReranker
from earthlens.schemas.chat import Citation
from earthlens.schemas.documents import DocumentChunk


@dataclass(frozen=True)
class DocumentationAnswer:
    answer: str
    citations: list[Citation]
    limitations: list[str]
    abstained: bool
    log: ChatLog
    model: str
    usage: LLMUsage
    llm_invoked: bool
    generation_status: Literal["not_invoked", "succeeded", "fallback"]
    generation_error_category: str | None


class DocumentChatService:
    """Retrieve authoritative chunks and compose citation-bound excerpts."""

    def __init__(
        self,
        *,
        store: DocumentStore,
        retrieval_mode: str,
        top_k: int,
        embedder: DocumentEmbedder | None = None,
        reranker: DocumentReranker | None = None,
        candidate_k: int = 20,
        reranker_candidate_k: int = 10,
        rrf_k: int = 60,
        reranker_minimum_score: float | None = None,
        answer_configuration: str = "extractive_v1",
        composer: AnswerComposer | None = None,
        llm_provider: LLMProvider | None = None,
        llm_prompt_version: str = "document-answer-grounded-v3",
        llm_max_output_tokens: int = 700,
        llm_fallback_to_extractive: bool = True,
    ) -> None:
        self.store = store
        self.retrieval_mode = retrieval_mode
        self.top_k = top_k
        self.embedder = embedder
        self.reranker = reranker
        self.candidate_k = candidate_k
        self.reranker_candidate_k = reranker_candidate_k
        self.rrf_k = rrf_k
        self.reranker_minimum_score = reranker_minimum_score
        self.composer = composer or self._build_composer(
            answer_configuration,
            reranker_minimum_score,
            llm_provider=llm_provider,
            llm_prompt_version=llm_prompt_version,
            llm_max_output_tokens=llm_max_output_tokens,
            llm_fallback_to_extractive=llm_fallback_to_extractive,
        )

    def answer(self, question: str, *, conversation_id: str | None) -> DocumentationAnswer:
        started = time.perf_counter()
        chunks = self.store.load_active_chunks()
        results = self._retrieve(question, chunks)
        composed = self.composer.compose(question, results)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        retrieval = RetrievalLog(
            method=self.retrieval_mode,
            candidate_ids=[result.chunk.id for result in results],
            ranks=[result.rank for result in results],
            scores=[result.score for result in results],
            configuration=self._retrieval_configuration(),
            component_scores=[result.component_scores for result in results],
        )
        log = self.store.save_chat(
            conversation_id=conversation_id,
            question=question,
            answer=composed.answer,
            route="documentation_question",
            model=composed.model,
            prompt_version=self.composer.prompt_version,
            latency_ms=latency_ms,
            abstained=composed.abstained,
            prompt_tokens=composed.usage.input_tokens,
            completion_tokens=composed.usage.output_tokens,
            retrieval=retrieval,
        )
        return DocumentationAnswer(
            answer=composed.answer,
            citations=composed.citations,
            limitations=composed.limitations,
            abstained=composed.abstained,
            log=log,
            model=composed.model,
            usage=composed.usage,
            llm_invoked=composed.llm_invoked,
            generation_status=composed.generation_status,
            generation_error_category=composed.generation_error_category,
        )

    def _retrieve(self, question: str, chunks: list[DocumentChunk]) -> list[RetrievalResult]:
        if self.retrieval_mode == "lexical":
            return LexicalRetriever(chunks).search(question, top_k=self.top_k)
        if self.retrieval_mode == "dense":
            if self.embedder is None:
                raise RuntimeError("dense chat requires a configured document embedder")
            return DenseRetriever(chunks, self.embedder).search(question, top_k=self.top_k)
        if self.retrieval_mode in {"hybrid", "hybrid_reranked"}:
            if self.embedder is None:
                raise RuntimeError("hybrid chat requires a configured document embedder")
            hybrid = ReciprocalRankFusionRetriever(
                LexicalRetriever(chunks),
                DenseRetriever(chunks, self.embedder),
                candidate_k=self.candidate_k,
                rrf_k=self.rrf_k,
            )
            if self.retrieval_mode == "hybrid":
                return hybrid.search(question, top_k=self.top_k)
            if self.reranker is None:
                raise RuntimeError("reranked chat requires a configured cross-encoder")
            return CrossEncoderRerankedRetriever(
                hybrid,
                self.reranker,
                candidate_k=self.reranker_candidate_k,
                minimum_score=self.reranker_minimum_score,
            ).search(question, top_k=self.top_k)
        raise ValueError(f"unsupported retrieval mode: {self.retrieval_mode}")

    def _retrieval_configuration(self) -> dict[str, str | int | float | bool | None]:
        configuration: dict[str, str | int | float | bool | None] = {
            "method": self.retrieval_mode,
            "top_k": self.top_k,
        }
        if self.retrieval_mode in {"hybrid", "hybrid_reranked"}:
            configuration.update(candidate_k=self.candidate_k, rrf_k=self.rrf_k)
        if self.retrieval_mode == "hybrid_reranked" and self.reranker is not None:
            configuration.update(
                reranker_model=self.reranker.model_id,
                reranker_revision=self.reranker.revision,
                reranker_candidate_k=self.reranker_candidate_k,
                reranker_max_length=getattr(self.reranker, "max_length", None),
                reranker_minimum_score=self.reranker_minimum_score,
            )
        return configuration

    @staticmethod
    def _build_composer(
        answer_configuration: str,
        minimum_relevance_score: float | None,
        *,
        llm_provider: LLMProvider | None,
        llm_prompt_version: str,
        llm_max_output_tokens: int,
        llm_fallback_to_extractive: bool,
    ) -> AnswerComposer:
        if answer_configuration == "extractive_v1":
            return ExtractiveCitationComposerV1()
        if answer_configuration == "focused_extractive_v2":
            return FocusedExtractiveComposerV2(
                minimum_relevance_score=(
                    minimum_relevance_score if minimum_relevance_score is not None else 0.0
                )
            )
        if answer_configuration == "grounded_llm_v3":
            if llm_provider is None:
                raise RuntimeError("grounded_llm_v3 requires a configured LLM provider and API key")
            return GroundedLLMComposerV3(
                provider=llm_provider,
                prompt_version=llm_prompt_version,
                max_output_tokens=llm_max_output_tokens,
                minimum_relevance_score=(
                    minimum_relevance_score if minimum_relevance_score is not None else 0.0
                ),
                fallback_to_extractive=llm_fallback_to_extractive,
            )
        raise ValueError(f"unsupported answer configuration: {answer_configuration}")
