"""Run reproducible document-retrieval configuration evaluation."""

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path

from earthlens.config.settings import Settings, get_settings
from earthlens.ingestion.chunking import SectionChunker
from earthlens.ingestion.document_ingest import DocumentIngestionPipeline
from earthlens.ingestion.downloader import DocumentDownloader
from earthlens.retrieval.baselines import (
    BatchRetriever,
    DenseRetriever,
    LexicalRetriever,
    RetrievalResult,
    Retriever,
)
from earthlens.retrieval.embedder import DocumentEmbedder, SentenceTransformerEmbedder
from earthlens.retrieval.hybrid import CrossEncoderRerankedRetriever, ReciprocalRankFusionRetriever
from earthlens.retrieval.reranker import DocumentReranker, SentenceTransformerCrossEncoder


@dataclass(frozen=True)
class EvaluationQuestion:
    id: str
    question: str
    relevant_source_ids: tuple[str, ...]
    relevant_section_headings: tuple[str, ...]
    split: str
    category: str
    answerable: bool
    expected_terms: tuple[str, ...]
    review_status: str


def load_questions(path: Path) -> list[EvaluationQuestion]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    return [
        EvaluationQuestion(
            id=row["id"],
            question=row["question"],
            relevant_source_ids=tuple(filter(None, row["relevant_source_ids"].split("|"))),
            relevant_section_headings=tuple(
                filter(None, row.get("relevant_section_headings", "").split("|"))
            ),
            split=row["split"],
            category=row["category"],
            answerable=row["answerable"].lower() == "true",
            expected_terms=tuple(filter(None, row.get("expected_terms", "").split("|"))),
            review_status=row.get("review_status", ""),
        )
        for row in rows
    ]


def _relevance(
    results: list[RetrievalResult],
    relevant_sources: tuple[str, ...],
    relevant_sections: tuple[str, ...],
) -> list[bool]:
    relevant = set(relevant_sections or relevant_sources)
    matched: set[str] = set()
    judgments: list[bool] = []
    for result in results:
        identifier = result.chunk.section_heading if relevant_sections else result.chunk.source_id
        is_new_relevant = identifier in relevant and identifier not in matched
        judgments.append(is_new_relevant)
        if is_new_relevant:
            matched.add(identifier)
    return judgments


def evaluate(
    questions: list[EvaluationQuestion],
    retriever: Retriever,
    *,
    top_k: int,
) -> dict[str, object]:
    details: list[dict[str, object]] = []
    reciprocal_ranks: list[float] = []
    ndcgs: list[float] = []
    hits: list[float] = []
    unanswerable_false_positives = 0

    result_sets = (
        retriever.search_many([item.question for item in questions], top_k=top_k)
        if isinstance(retriever, BatchRetriever)
        else [retriever.search(item.question, top_k=top_k) for item in questions]
    )

    for item, results in zip(questions, result_sets, strict=True):
        if not item.answerable:
            unanswerable_false_positives += int(bool(results))
            details.append(
                {
                    "id": item.id,
                    "answerable": False,
                    "retrieved_source_ids": [result.chunk.source_id for result in results],
                    "retrieved": [
                        {
                            "chunk_id": result.chunk.id,
                            "source_id": result.chunk.source_id,
                            "rank": result.rank,
                            "score": result.score,
                            "method": result.method,
                            "component_scores": result.component_scores,
                        }
                        for result in results
                    ],
                }
            )
            continue
        relevance = _relevance(results, item.relevant_source_ids, item.relevant_section_headings)
        first_rank = next((rank for rank, value in enumerate(relevance, start=1) if value), None)
        hits.append(float(first_rank is not None))
        reciprocal_ranks.append(1.0 / first_rank if first_rank else 0.0)
        dcg = sum(
            (1.0 / math.log2(rank + 1)) for rank, value in enumerate(relevance, start=1) if value
        )
        ideal_relevant = min(len(item.relevant_section_headings or item.relevant_source_ids), top_k)
        ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_relevant + 1))
        ndcgs.append(dcg / ideal_dcg if ideal_dcg else 0.0)
        details.append(
            {
                "id": item.id,
                "answerable": True,
                "relevant_source_ids": list(item.relevant_source_ids),
                "relevant_section_headings": list(item.relevant_section_headings),
                "retrieved_source_ids": [result.chunk.source_id for result in results],
                "retrieved": [
                    {
                        "chunk_id": result.chunk.id,
                        "source_id": result.chunk.source_id,
                        "rank": result.rank,
                        "score": result.score,
                        "method": result.method,
                        "component_scores": result.component_scores,
                    }
                    for result in results
                ],
                "first_relevant_rank": first_rank,
            }
        )

    answerable_count = len(hits)
    unanswerable_count = sum(not item.answerable for item in questions)
    return {
        "questions": len(questions),
        "answerable_questions": answerable_count,
        "unanswerable_questions": unanswerable_count,
        f"hit_rate_at_{top_k}": sum(hits) / answerable_count,
        "mrr": sum(reciprocal_ranks) / answerable_count,
        f"ndcg_at_{top_k}": sum(ndcgs) / answerable_count,
        "unanswerable_false_positive_rate": (
            unanswerable_false_positives / unanswerable_count if unanswerable_count else 0.0
        ),
        "details": details,
    }


def _prepare_retriever(
    settings: Settings, mode: str
) -> tuple[Retriever, DocumentEmbedder | None, DocumentReranker | None]:
    embedder: DocumentEmbedder | None = None
    if mode != "lexical":
        embedder = SentenceTransformerEmbedder(
            model_id=settings.document_embedding_model,
            revision=settings.document_embedding_revision,
            dimensions=settings.document_embedding_dimensions,
            batch_size=settings.embedding_batch_size,
        )
    downloader = DocumentDownloader(
        settings.document_cache_dir,
        timeout_seconds=settings.download_timeout_seconds,
        max_attempts=settings.download_max_attempts,
    )
    pipeline = DocumentIngestionPipeline(
        settings=settings,
        downloader=downloader,
        chunker=SectionChunker(
            target_tokens=settings.chunk_target_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        ),
        store=None,
        embedder=embedder,
    )
    try:
        documents = pipeline.prepare()
    finally:
        downloader.close()
    chunks = [chunk for document in documents for chunk in document.chunks]
    if mode == "lexical":
        return LexicalRetriever(chunks), embedder, None
    if embedder is None:
        raise AssertionError("dense mode must initialize an embedder")
    dense = DenseRetriever(chunks, embedder)
    if mode == "dense":
        return dense, embedder, None
    hybrid = ReciprocalRankFusionRetriever(
        LexicalRetriever(chunks),
        dense,
        candidate_k=settings.retrieval_candidate_k,
        rrf_k=settings.reciprocal_rank_fusion_k,
    )
    if mode == "hybrid":
        return hybrid, embedder, None
    if mode != "hybrid_reranked":
        raise ValueError(f"unsupported retrieval mode: {mode}")
    reranker = SentenceTransformerCrossEncoder(
        model_id=settings.reranker_model,
        revision=settings.reranker_revision,
        batch_size=settings.reranker_batch_size,
        max_length=settings.reranker_max_length,
    )
    return (
        CrossEncoderRerankedRetriever(
            hybrid,
            reranker,
            candidate_k=settings.reranker_candidate_k,
            minimum_score=settings.reranker_minimum_score,
        ),
        embedder,
        reranker,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=["lexical", "dense", "hybrid", "hybrid_reranked"], required=True
    )
    parser.add_argument("--split", choices=["tuning", "test", "all"], default="test")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--ground-truth",
        type=Path,
        default=Path("evaluation/ground_truth/document-retrieval.csv"),
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    settings = get_settings()
    questions = load_questions(args.ground_truth)
    if args.split != "all":
        questions = [question for question in questions if question.split == args.split]
    retriever, embedder, reranker = _prepare_retriever(settings, args.mode)
    result = evaluate(questions, retriever, top_k=args.top_k)
    report = {
        "schema_version": 2,
        "retrieval_mode": args.mode,
        "split": args.split,
        "top_k": args.top_k,
        "ground_truth": str(args.ground_truth),
        "embedding_model": embedder.model_id if embedder else None,
        "embedding_revision": embedder.revision if embedder else None,
        "reranker_model": reranker.model_id if reranker else None,
        "reranker_revision": reranker.revision if reranker else None,
        "reranker_max_length": settings.reranker_max_length if reranker else None,
        "retrieval_configuration": getattr(
            retriever,
            "configuration",
            {"method": args.mode, "top_k": args.top_k},
        ),
        "chunk_target_tokens": settings.chunk_target_tokens,
        "chunk_overlap_tokens": settings.chunk_overlap_tokens,
        "metrics": result,
    }
    serialized = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    print(serialized, end="")


if __name__ == "__main__":
    main()
