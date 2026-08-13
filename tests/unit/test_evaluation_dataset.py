"""Evaluation artifact completeness tests."""

from pathlib import Path

from earthlens.evaluation.retrieval import load_questions


def test_ground_truth_has_reviewed_scope_and_held_out_split() -> None:
    path = Path("evaluation/ground_truth/document-retrieval.csv")
    questions = load_questions(path)

    assert len(questions) >= 100
    assert {question.split for question in questions} == {"tuning", "test"}
    assert {question.category for question in questions} >= {
        "factual",
        "procedural",
        "comparison",
        "ambiguous",
        "unanswerable",
    }
    assert sum(question.answerable for question in questions) >= 80
    assert sum(not question.answerable for question in questions) >= 10
    assert sum(question.split == "test" for question in questions) >= 50
    assert all(question.review_status == "reviewed" for question in questions)
    assert all(question.relevant_section_headings for question in questions if question.answerable)
    assert all(question.expected_terms for question in questions if question.answerable)
