"""Traced reciprocal-rank fusion and reranked retrieval."""

from dataclasses import replace

from earthlens.retrieval.baselines import BatchRetriever, RetrievalResult, Retriever, tokenize
from earthlens.retrieval.reranker import DocumentReranker


class ReciprocalRankFusionRetriever:
    """Fuse lexical and dense rankings while preserving component evidence."""

    method = "hybrid_rrf"

    def __init__(
        self,
        lexical: Retriever,
        dense: Retriever,
        *,
        candidate_k: int,
        rrf_k: int,
    ) -> None:
        if candidate_k <= 0 or rrf_k <= 0:
            raise ValueError("candidate_k and rrf_k must be positive")
        self.lexical = lexical
        self.dense = dense
        self.candidate_k = candidate_k
        self.rrf_k = rrf_k

    @property
    def configuration(self) -> dict[str, str | int | float | None]:
        return {
            "method": self.method,
            "candidate_k": self.candidate_k,
            "rrf_k": self.rrf_k,
        }

    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        lexical_results = self.lexical.search(query, top_k=self.candidate_k)
        dense_results = self.dense.search(query, top_k=self.candidate_k)
        return self._fuse(lexical_results, dense_results, top_k=top_k)

    def search_many(self, queries: list[str], *, top_k: int) -> list[list[RetrievalResult]]:
        lexical_sets = [self.lexical.search(query, top_k=self.candidate_k) for query in queries]
        dense_sets = (
            self.dense.search_many(queries, top_k=self.candidate_k)
            if isinstance(self.dense, BatchRetriever)
            else [self.dense.search(query, top_k=self.candidate_k) for query in queries]
        )
        return [
            self._fuse(lexical, dense, top_k=top_k)
            for lexical, dense in zip(lexical_sets, dense_sets, strict=True)
        ]

    def _fuse(
        self,
        lexical_results: list[RetrievalResult],
        dense_results: list[RetrievalResult],
        *,
        top_k: int,
    ) -> list[RetrievalResult]:
        merged: dict[str, RetrievalResult] = {}
        traces: dict[str, dict[str, float | int]] = {}

        for component, results in (("lexical", lexical_results), ("dense", dense_results)):
            for result in results:
                merged.setdefault(result.chunk.id, result)
                trace = traces.setdefault(result.chunk.id, {})
                contribution = 1.0 / (self.rrf_k + result.rank)
                trace[f"{component}_rank"] = result.rank
                trace[f"{component}_score"] = result.score
                trace[f"{component}_rrf"] = contribution

        fused: list[RetrievalResult] = []
        for chunk_id, result in merged.items():
            trace = traces[chunk_id]
            fused_score = float(trace.get("lexical_rrf", 0.0)) + float(trace.get("dense_rrf", 0.0))
            trace["rrf_score"] = fused_score
            fused.append(
                replace(
                    result,
                    score=fused_score,
                    method=self.method,
                    component_scores=trace,
                )
            )

        fused.sort(
            key=lambda item: (
                -item.score,
                int(item.component_scores.get("lexical_rank", self.candidate_k + 1)),
                int(item.component_scores.get("dense_rank", self.candidate_k + 1)),
                item.chunk.id,
            )
        )
        return [replace(result, rank=rank) for rank, result in enumerate(fused[:top_k], start=1)]


class CrossEncoderRerankedRetriever:
    """Rerank an RRF candidate set using raw cross-encoder relevance logits."""

    method = "hybrid_reranked"

    def __init__(
        self,
        hybrid: ReciprocalRankFusionRetriever,
        reranker: DocumentReranker,
        *,
        candidate_k: int,
        minimum_score: float | None = None,
    ) -> None:
        if candidate_k <= 0:
            raise ValueError("candidate_k must be positive")
        self.hybrid = hybrid
        self.reranker = reranker
        self.candidate_k = candidate_k
        self.minimum_score = minimum_score

    @property
    def configuration(self) -> dict[str, str | int | float | None]:
        return {
            **self.hybrid.configuration,
            "method": self.method,
            "reranker_model": self.reranker.model_id,
            "reranker_revision": self.reranker.revision,
            "rerank_candidate_k": self.candidate_k,
            "reranker_max_length": getattr(self.reranker, "max_length", None),
            "passage_selection": "query_focused_window_v1",
            "reranker_minimum_score": self.minimum_score,
        }

    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        candidates = self.hybrid.search(query, top_k=self.candidate_k)
        if not candidates:
            return []
        passages = [self._passage(query, result) for result in candidates]
        scores = self.reranker.score(query, passages)
        return self._rank(candidates, scores, top_k=top_k)

    def search_many(self, queries: list[str], *, top_k: int) -> list[list[RetrievalResult]]:
        candidate_sets = self.hybrid.search_many(queries, top_k=self.candidate_k)
        pairs = [
            (query, self._passage(query, candidate))
            for query, candidates in zip(queries, candidate_sets, strict=True)
            for candidate in candidates
        ]
        all_scores = self.reranker.score_pairs(pairs)
        ranked_sets: list[list[RetrievalResult]] = []
        offset = 0
        for candidates in candidate_sets:
            end = offset + len(candidates)
            ranked_sets.append(self._rank(candidates, all_scores[offset:end], top_k=top_k))
            offset = end
        if offset != len(all_scores):
            raise ValueError("reranker returned a score count that does not match all candidates")
        return ranked_sets

    def _rank(
        self,
        candidates: list[RetrievalResult],
        scores: list[float],
        *,
        top_k: int,
    ) -> list[RetrievalResult]:
        if len(scores) != len(candidates):
            raise ValueError("reranker returned a score count that does not match the candidates")

        reranked: list[RetrievalResult] = []
        for candidate, cross_encoder_score in zip(candidates, scores, strict=True):
            if self.minimum_score is not None and cross_encoder_score < self.minimum_score:
                continue
            trace = dict(candidate.component_scores)
            trace["pre_rerank_rank"] = candidate.rank
            trace["cross_encoder_score"] = cross_encoder_score
            reranked.append(
                replace(
                    candidate,
                    score=cross_encoder_score,
                    method=self.method,
                    component_scores=trace,
                )
            )

        reranked.sort(
            key=lambda item: (
                -item.score,
                int(item.component_scores["pre_rerank_rank"]),
                item.chunk.id,
            )
        )
        return [replace(result, rank=rank) for rank, result in enumerate(reranked[:top_k], start=1)]

    def _passage(self, query: str, candidate: RetrievalResult) -> str:
        text = candidate.chunk.text
        max_chars = int(getattr(self.reranker, "max_length", 300)) * 3
        if len(text) <= max_chars:
            excerpt = text
        else:
            query_tokens = set(tokenize(query))
            lowered = text.lower()
            starts = {0, max(len(text) - max_chars, 0)}
            stride = max(max_chars // 3, 1)
            starts.update(range(0, max(len(text) - max_chars + 1, 1), stride))
            for token in query_tokens:
                position = lowered.find(token)
                while position >= 0:
                    starts.add(max(position - max_chars // 2, 0))
                    position = lowered.find(token, position + len(token))

            def window_score(start: int) -> tuple[int, int, int]:
                window_tokens = tokenize(text[start : start + max_chars])
                overlap = query_tokens & set(window_tokens)
                frequency = sum(window_tokens.count(token) for token in overlap)
                digits = sum(character.isdigit() for character in text[start : start + max_chars])
                return len(overlap), frequency, digits

            best_start = max(starts, key=lambda start: (window_score(start), -start))
            excerpt = text[best_start : best_start + max_chars]
        return f"{candidate.chunk.section_heading}\n{excerpt}"
