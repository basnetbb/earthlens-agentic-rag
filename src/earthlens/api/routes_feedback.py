"""Lightweight user feedback endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from earthlens.api.dependencies import get_feedback_store
from earthlens.db.feedback_store import FeedbackReferenceError, FeedbackStore
from earthlens.schemas.feedback import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/api/v1", tags=["feedback"])


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit feedback for a response or conversation",
)
def submit_feedback(
    request: FeedbackRequest,
    store: Annotated[FeedbackStore, Depends(get_feedback_store)],
) -> FeedbackResponse:
    try:
        return store.save_feedback(
            response_id=request.response_id,
            conversation_id=request.conversation_id,
            rating=request.rating,
            comment=request.comment,
        )
    except FeedbackReferenceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
