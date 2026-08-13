"""Provider-neutral structured output contract for grounded answers."""

GROUNDING_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "answer": {
            "type": "string",
            "description": "Answer text with literal [n] markers after every supported claim.",
        },
        "cited_numbers": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "Sorted unique evidence numbers that appear as [n] in answer.",
        },
        "limitations": {"type": "array", "items": {"type": "string"}},
        "abstained": {"type": "boolean"},
    },
    "required": ["answer", "cited_numbers", "limitations", "abstained"],
    "additionalProperties": False,
}
