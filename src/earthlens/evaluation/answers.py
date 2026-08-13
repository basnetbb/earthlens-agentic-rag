"""Credential-free RAG answer evaluation with a documented deterministic rubric."""

import argparse
import json
import re
import time
from pathlib import Path

from earthlens.agents.answer_composer import (
    AnswerComposer,
    ComposedAnswer,
    ExtractiveCitationComposerV1,
    FocusedExtractiveComposerV2,
    GroundedOutputError,
)
from earthlens.config.settings import get_settings
from earthlens.evaluation.retrieval import EvaluationQuestion, _prepare_retriever, load_questions
from earthlens.retrieval.baselines import BatchRetriever, RetrievalResult, Retriever

CITATION_SUFFIX = re.compile(r"\s+\[(\d+)]$")


def _groundedness(answer: ComposedAnswer, results: list[RetrievalResult]) -> tuple[float, str]:
    if answer.abstained:
        valid = not answer.citations
        return float(
            valid
        ), "abstention contains no citations" if valid else "abstention has citations"
    chunks = {result.chunk.id: result.chunk.text for result in results}
    citation_by_number = {citation.number: citation for citation in answer.citations}
    evidence_lines = [line[2:] for line in answer.answer.splitlines() if line.startswith("- ")]
    if not evidence_lines:
        marker_numbers = {int(value) for value in re.findall(r"\[(\d+)]", answer.answer)}
        valid_numbers = set(citation_by_number)
        mapped = bool(marker_numbers) and marker_numbers == valid_numbers
        return (
            float(mapped),
            "every generated-answer citation marker maps to selected evidence"
            if mapped
            else "generated answer has missing or unmapped citation markers",
        )
    for line in evidence_lines:
        match = CITATION_SUFFIX.search(line)
        if match is None:
            return 0.0, "an evidence line has no numbered citation"
        number = int(match.group(1))
        citation = citation_by_number.get(number)
        if citation is None or str(citation.chunk_id) not in chunks:
            return 0.0, "a citation does not map to a retrieved chunk"
        excerpt = CITATION_SUFFIX.sub("", line).strip().strip("…")
        if excerpt not in chunks[str(citation.chunk_id)]:
            return 0.0, "an evidence excerpt is not verbatim in its cited chunk"
    return 1.0, "every evidence line is verbatim and maps to its cited retrieved chunk"


def _citation_correctness(
    item: EvaluationQuestion, answer: ComposedAnswer, results: list[RetrievalResult]
) -> tuple[float, str]:
    if not item.answerable:
        valid = answer.abstained and not answer.citations
        return float(
            valid
        ), "correct citation-free abstention" if valid else "out-of-scope answer cited evidence"
    retrieved_ids = {result.chunk.id for result in results}
    citation_ids = {str(citation.chunk_id) for citation in answer.citations}
    relevant_sources = set(item.relevant_source_ids)
    relevant_sections = set(item.relevant_section_headings)
    markers_present = all(f"[{citation.number}]" in answer.answer for citation in answer.citations)
    has_relevant_citation = any(
        citation.source_id in relevant_sources and citation.section in relevant_sections
        for citation in answer.citations
    )
    valid = has_relevant_citation and citation_ids <= retrieved_ids and markers_present
    return (
        float(valid),
        "at least one citation is relevant and every citation maps to retrieved evidence"
        if valid
        else "citations are missing or do not include a judged-relevant chunk",
    )


def _answer_relevance(item: EvaluationQuestion, answer: ComposedAnswer) -> tuple[float, str]:
    if not item.answerable:
        valid = answer.abstained
        return (
            float(valid),
            "out-of-scope question correctly abstained"
            if valid
            else "out-of-scope question was answered",
        )
    lowered = answer.answer.lower()
    matched = [term for term in item.expected_terms if term.lower() in lowered]
    score = len(matched) / len(item.expected_terms) if item.expected_terms else 0.0
    return score, f"matched {len(matched)} of {len(item.expected_terms)} reviewed expected terms"


def evaluate_answers(
    questions: list[EvaluationQuestion],
    retriever: Retriever,
    composer: AnswerComposer,
    *,
    top_k: int,
    result_sets: list[list[RetrievalResult]] | None = None,
    record_generation_failures: bool = False,
) -> dict[str, object]:
    details: list[dict[str, object]] = []
    relevance_scores: list[float] = []
    groundedness_scores: list[float] = []
    citation_scores: list[float] = []
    abstention_scores: list[float] = []

    if result_sets is None:
        result_sets = (
            retriever.search_many([item.question for item in questions], top_k=top_k)
            if isinstance(retriever, BatchRetriever)
            else [retriever.search(item.question, top_k=top_k) for item in questions]
        )
    for item, results in zip(questions, result_sets, strict=True):
        generation_started = time.perf_counter()
        try:
            answer = composer.compose(item.question, results)
        except GroundedOutputError as exc:
            if not record_generation_failures:
                raise
            generation_latency_ms = round((time.perf_counter() - generation_started) * 1000, 2)
            relevance_scores.append(0.0)
            groundedness_scores.append(0.0)
            citation_scores.append(0.0)
            abstention_scores.append(0.0)
            details.append(
                {
                    "id": item.id,
                    "question": item.question,
                    "category": item.category,
                    "answerable": item.answerable,
                    "expected_terms": list(item.expected_terms),
                    "relevant_section_headings": list(item.relevant_section_headings),
                    "retrieval": [
                        {
                            "chunk_id": result.chunk.id,
                            "source_id": result.chunk.source_id,
                            "rank": result.rank,
                            "score": result.score,
                            "component_scores": result.component_scores,
                        }
                        for result in results
                    ],
                    "output": {
                        "answer": None,
                        "abstained": None,
                        "citations": [],
                        "limitations": [],
                        "answer_model": composer.model_id,
                        "llm_invoked": True,
                        "generation_status": "failed",
                        "generation_error_category": "output_validation_error",
                        "generation_error": str(exc),
                        "generation_latency_ms": generation_latency_ms,
                        "prompt_tokens": None,
                        "completion_tokens": None,
                    },
                    "rubric": {
                        "answer_relevance": 0.0,
                        "answer_relevance_rationale": "generation failed output validation",
                        "groundedness": 0.0,
                        "groundedness_rationale": "generation failed output validation",
                        "citation_correctness": 0.0,
                        "citation_correctness_rationale": "generation failed output validation",
                        "appropriate_abstention": 0.0,
                        "appropriate_abstention_rationale": (
                            "generation failed before answer/abstention behavior could be scored"
                        ),
                    },
                }
            )
            continue
        generation_latency_ms = round((time.perf_counter() - generation_started) * 1000, 2)
        relevance, relevance_reason = _answer_relevance(item, answer)
        groundedness, groundedness_reason = _groundedness(answer, results)
        citation_correctness, citation_reason = _citation_correctness(item, answer, results)
        abstention = float(answer.abstained == (not item.answerable))
        relevance_scores.append(relevance)
        groundedness_scores.append(groundedness)
        citation_scores.append(citation_correctness)
        abstention_scores.append(abstention)
        details.append(
            {
                "id": item.id,
                "question": item.question,
                "category": item.category,
                "answerable": item.answerable,
                "expected_terms": list(item.expected_terms),
                "relevant_section_headings": list(item.relevant_section_headings),
                "retrieval": [
                    {
                        "chunk_id": result.chunk.id,
                        "source_id": result.chunk.source_id,
                        "rank": result.rank,
                        "score": result.score,
                        "component_scores": result.component_scores,
                    }
                    for result in results
                ],
                "output": {
                    "answer": answer.answer,
                    "abstained": answer.abstained,
                    "citations": [
                        citation.model_dump(mode="json") for citation in answer.citations
                    ],
                    "limitations": answer.limitations,
                    "answer_model": answer.model,
                    "llm_invoked": answer.llm_invoked,
                    "generation_status": answer.generation_status,
                    "generation_latency_ms": generation_latency_ms,
                    "prompt_tokens": answer.usage.input_tokens,
                    "completion_tokens": answer.usage.output_tokens,
                },
                "rubric": {
                    "answer_relevance": relevance,
                    "answer_relevance_rationale": relevance_reason,
                    "groundedness": groundedness,
                    "groundedness_rationale": groundedness_reason,
                    "citation_correctness": citation_correctness,
                    "citation_correctness_rationale": citation_reason,
                    "appropriate_abstention": abstention,
                    "appropriate_abstention_rationale": (
                        "answer/abstention behavior matches the reviewed scope label"
                        if abstention
                        else "answer/abstention behavior conflicts with the reviewed scope label"
                    ),
                },
            }
        )

    count = len(questions)
    return {
        "questions": count,
        "answer_relevance": sum(relevance_scores) / count,
        "groundedness": sum(groundedness_scores) / count,
        "citation_correctness": sum(citation_scores) / count,
        "appropriate_abstention": sum(abstention_scores) / count,
        "details": details,
    }


def _composer(configuration: str, *, minimum_relevance_score: float) -> AnswerComposer:
    if configuration == "extractive_v1":
        return ExtractiveCitationComposerV1()
    if configuration == "focused_extractive_v2":
        return FocusedExtractiveComposerV2(minimum_relevance_score=minimum_relevance_score)
    raise ValueError(f"unsupported answer configuration: {configuration}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--configuration",
        choices=["extractive_v1", "focused_extractive_v2", "all"],
        required=True,
    )
    parser.add_argument(
        "--retrieval-mode",
        choices=["lexical", "dense", "hybrid", "hybrid_reranked"],
        default="hybrid_reranked",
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
    retriever, embedder, reranker = _prepare_retriever(settings, args.retrieval_mode)
    result_sets = (
        retriever.search_many([item.question for item in questions], top_k=args.top_k)
        if isinstance(retriever, BatchRetriever)
        else [retriever.search(item.question, top_k=args.top_k) for item in questions]
    )
    minimum_score = (
        settings.reranker_minimum_score if settings.reranker_minimum_score is not None else 0.0
    )
    configuration_names = (
        ["extractive_v1", "focused_extractive_v2"]
        if args.configuration == "all"
        else [args.configuration]
    )
    answer_configurations: dict[str, object] = {}
    for configuration_name in configuration_names:
        composer = _composer(
            configuration_name,
            minimum_relevance_score=minimum_score,
        )
        answer_configurations[configuration_name] = {
            "prompt_version": composer.prompt_version,
            "answer_model": composer.model_id,
            "metrics": evaluate_answers(
                questions,
                retriever,
                composer,
                top_k=args.top_k,
                result_sets=result_sets,
            ),
        }
    report = {
        "schema_version": 1,
        "split": args.split,
        "ground_truth": str(args.ground_truth),
        "retrieval_mode": args.retrieval_mode,
        "retrieval_configuration": getattr(
            retriever, "configuration", {"method": args.retrieval_mode}
        ),
        "embedding_model": embedder.model_id if embedder else None,
        "embedding_revision": embedder.revision if embedder else None,
        "reranker_model": reranker.model_id if reranker else None,
        "reranker_revision": reranker.revision if reranker else None,
        "judge": "deterministic-reviewed-rubric-v1",
        "answer_configurations": answer_configurations,
    }
    serialized = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    print(serialized, end="")


if __name__ == "__main__":
    main()
