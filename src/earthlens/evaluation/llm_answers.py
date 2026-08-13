"""Evaluate two grounded LLM prompts on the frozen reviewed question set."""

import argparse
import json
from pathlib import Path

from earthlens.agents.answer_composer import (
    GROUNDING_INSTRUCTIONS,
    GroundedLLMComposerV3,
    GroundedOutputError,
)
from earthlens.config.settings import get_settings
from earthlens.evaluation.answers import evaluate_answers
from earthlens.evaluation.retrieval import _prepare_retriever, load_questions
from earthlens.llm.anthropic_provider import AnthropicMessagesProvider
from earthlens.llm.openai_provider import OpenAIResponsesProvider
from earthlens.llm.provider import LLMProvider, LLMProviderError
from earthlens.retrieval.baselines import BatchRetriever


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["tuning", "test", "all"], default="test")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--ground-truth",
        type=Path,
        default=Path("evaluation/ground_truth/document-retrieval.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluation/reports/generated/llm-prompt-comparison.json"),
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.llm_provider is None or settings.llm_api_key is None:
        raise SystemExit("Set EARTHLENS_LLM_PROVIDER and EARTHLENS_LLM_API_KEY before evaluation.")
    questions = load_questions(args.ground_truth)
    if args.split != "all":
        questions = [question for question in questions if question.split == args.split]
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be positive")
        questions = questions[: args.limit]

    retriever, embedder, reranker = _prepare_retriever(settings, settings.retrieval_mode)
    result_sets = (
        retriever.search_many([item.question for item in questions], top_k=args.top_k)
        if isinstance(retriever, BatchRetriever)
        else [retriever.search(item.question, top_k=args.top_k) for item in questions]
    )
    provider: LLMProvider
    provider_class = (
        OpenAIResponsesProvider if settings.llm_provider == "openai" else AnthropicMessagesProvider
    )
    provider = provider_class(
        api_key=settings.llm_api_key.get_secret_value(),
        model=settings.chat_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
    minimum_score = settings.reranker_minimum_score or 0.0
    configurations: dict[str, object] = {}
    for prompt_version in GROUNDING_INSTRUCTIONS:
        composer = GroundedLLMComposerV3(
            provider=provider,
            prompt_version=prompt_version,
            max_output_tokens=settings.llm_max_output_tokens,
            minimum_relevance_score=minimum_score,
            fallback_to_extractive=False,
        )
        try:
            metrics = evaluate_answers(
                questions,
                retriever,
                composer,
                top_k=args.top_k,
                result_sets=result_sets,
                record_generation_failures=True,
            )
        except LLMProviderError as exc:
            raise SystemExit(
                "LLM evaluation failed before a report was written. Confirm the API key, "
                "API billing/credits, model access, and network connectivity."
            ) from exc
        except GroundedOutputError as exc:
            raise SystemExit(
                f"LLM output failed the grounded contract for {prompt_version}; no report "
                "was written."
            ) from exc
        details = metrics["details"]
        assert isinstance(details, list)
        successful_details = [
            item for item in details if item["output"]["generation_status"] == "succeeded"
        ]
        failed_details = [
            item for item in details if item["output"]["generation_status"] == "failed"
        ]
        pre_generation_abstentions = [
            item for item in details if item["output"]["generation_status"] == "not_invoked"
        ]
        prompt_tokens = sum(int(item["output"]["prompt_tokens"]) for item in successful_details)
        completion_tokens = sum(
            int(item["output"]["completion_tokens"]) for item in successful_details
        )
        generation_latencies = [
            float(item["output"]["generation_latency_ms"])
            for item in details
            if item["output"]["llm_invoked"]
        ]
        models = sorted({str(item["output"]["answer_model"]) for item in successful_details})
        configurations[prompt_version] = {
            "configured_model": settings.chat_model,
            "response_models": models,
            "prompt_version": prompt_version,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "successful_generations": len(successful_details),
            "failed_generations": len(failed_details),
            "pre_generation_abstentions": len(pre_generation_abstentions),
            "mean_generation_latency_ms": (
                sum(generation_latencies) / len(generation_latencies)
                if generation_latencies
                else 0.0
            ),
            "metrics": metrics,
        }

    report = {
        "schema_version": 1,
        "split": args.split,
        "questions": len(questions),
        "ground_truth": str(args.ground_truth),
        "retrieval_mode": settings.retrieval_mode,
        "provider": settings.llm_provider,
        "embedding_model": embedder.model_id if embedder else None,
        "reranker_model": reranker.model_id if reranker else None,
        "judge": "reviewed-expected-terms-and-citation-contract-v1",
        "selection_rule": (
            "Select the highest answer relevance, then groundedness, citation correctness, "
            "and appropriate abstention on the held-out split."
        ),
        "configurations": configurations,
    }
    serialized = json.dumps(report, indent=2, sort_keys=True) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(serialized, encoding="utf-8")
    print(serialized, end="")


if __name__ == "__main__":
    main()
