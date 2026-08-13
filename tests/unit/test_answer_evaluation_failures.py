"""Provider evaluation records invalid generations without masking them."""

from typing import NoReturn

from earthlens.agents.answer_composer import GroundedOutputError
from earthlens.evaluation.answers import evaluate_answers
from earthlens.evaluation.retrieval import EvaluationQuestion
from earthlens.retrieval.baselines import RetrievalResult


class UnusedRetriever:
    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        del query, top_k
        raise AssertionError("precomputed result sets should be used")


class InvalidComposer:
    prompt_version = "invalid-test"
    model_id = "test-model"

    def compose(self, question: str, results: list[RetrievalResult]) -> NoReturn:
        del question, results
        raise GroundedOutputError("answer markers must exactly match cited_numbers")


def test_provider_evaluation_records_output_contract_failure_as_zero() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="What is the scale factor?",
        relevant_source_ids=("source",),
        relevant_section_headings=("Scaling",),
        split="test",
        category="factual",
        answerable=True,
        expected_terms=("scale",),
        review_status="reviewed",
    )

    metrics = evaluate_answers(
        [question],
        UnusedRetriever(),
        InvalidComposer(),
        top_k=5,
        result_sets=[[]],
        record_generation_failures=True,
    )

    assert metrics["answer_relevance"] == 0.0
    assert metrics["groundedness"] == 0.0
    details = metrics["details"]
    assert isinstance(details, list)
    assert details[0]["output"]["generation_status"] == "failed"
    assert details[0]["output"]["generation_error_category"] == "output_validation_error"
