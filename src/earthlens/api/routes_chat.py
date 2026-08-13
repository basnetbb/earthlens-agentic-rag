"""Documentation RAG endpoint."""

from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends

from earthlens.agents.document_chat import DocumentChatService
from earthlens.api.dependencies import get_document_chat_service
from earthlens.schemas.chat import ChatRequest, ChatResponse

router = APIRouter(prefix="/api/v1", tags=["documentation"])
logger = structlog.get_logger(__name__)


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Ask a question grounded in registered Earth-observation documentation",
)
def chat(
    request: ChatRequest,
    service: Annotated[DocumentChatService, Depends(get_document_chat_service)],
) -> ChatResponse:
    result = service.answer(
        request.question,
        conversation_id=str(request.conversation_id) if request.conversation_id else None,
    )
    logger.info(
        "documentation_answer_completed",
        route="documentation_question",
        retrieval_method=service.retrieval_mode,
        selected_evidence_count=len(result.citations),
        answer_model=result.model,
        prompt_tokens=result.usage.input_tokens,
        completion_tokens=result.usage.output_tokens,
        llm_invoked=result.llm_invoked,
        llm_status=result.generation_status,
        llm_error_category=result.generation_error_category,
        abstained=result.abstained,
    )
    return ChatResponse(
        answer=result.answer,
        citations=result.citations,
        route="documentation_question",
        retrieval_trace_id=UUID(result.log.retrieval_trace_id),
        response_id=UUID(result.log.response_id),
        tool_runs=[],
        limitations=result.limitations,
        conversation_id=UUID(result.log.conversation_id),
        abstained=result.abstained,
        answer_model=result.model,
        llm_invoked=result.llm_invoked,
        generation_status=result.generation_status,
        prompt_tokens=result.usage.input_tokens,
        completion_tokens=result.usage.output_tokens,
    )
