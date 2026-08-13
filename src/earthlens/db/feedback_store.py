"""Feedback persistence interfaces and PostgreSQL implementation."""

from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from earthlens.db.tables import feedback
from earthlens.schemas.feedback import FeedbackResponse


class FeedbackReferenceError(ValueError):
    """A supplied conversation or response reference does not exist."""


class FeedbackStore(Protocol):
    def save_feedback(
        self,
        *,
        response_id: UUID | None,
        conversation_id: UUID | None,
        rating: int,
        comment: str | None,
    ) -> FeedbackResponse: ...

    def get_feedback(self, feedback_id: UUID) -> FeedbackResponse | None: ...


class PostgresFeedbackStore:
    """Persist and retrieve user feedback through an injected session factory."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def save_feedback(
        self,
        *,
        response_id: UUID | None,
        conversation_id: UUID | None,
        rating: int,
        comment: str | None,
    ) -> FeedbackResponse:
        feedback_id = uuid4()
        created_at = datetime.now(UTC)
        try:
            with self.session_factory.begin() as session:
                session.execute(
                    insert(feedback).values(
                        id=feedback_id,
                        response_id=response_id,
                        conversation_id=conversation_id,
                        rating=rating,
                        comment=comment,
                        created_at=created_at,
                    )
                )
        except IntegrityError as exc:
            raise FeedbackReferenceError(
                "feedback references an unknown response or conversation"
            ) from exc
        stored = self.get_feedback(feedback_id)
        if stored is None:
            raise RuntimeError("feedback was not readable after persistence")
        return stored

    def get_feedback(self, feedback_id: UUID) -> FeedbackResponse | None:
        with self.session_factory() as session:
            row = (
                session.execute(select(feedback).where(feedback.c.id == feedback_id))
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        return FeedbackResponse(
            feedback_id=row["id"],
            response_id=row["response_id"],
            conversation_id=row["conversation_id"],
            rating=row["rating"],
            comment=row["comment"],
            created_at=row["created_at"],
        )


class MemoryFeedbackStore:
    """Test store with the same save/read contract as PostgreSQL."""

    def __init__(self) -> None:
        self.records: dict[UUID, FeedbackResponse] = {}

    def save_feedback(
        self,
        *,
        response_id: UUID | None,
        conversation_id: UUID | None,
        rating: int,
        comment: str | None,
    ) -> FeedbackResponse:
        record = FeedbackResponse(
            feedback_id=uuid4(),
            response_id=response_id,
            conversation_id=conversation_id,
            rating=rating,
            comment=comment,
            created_at=datetime.now(UTC),
        )
        self.records[record.feedback_id] = record
        return record

    def get_feedback(self, feedback_id: UUID) -> FeedbackResponse | None:
        return self.records.get(feedback_id)
