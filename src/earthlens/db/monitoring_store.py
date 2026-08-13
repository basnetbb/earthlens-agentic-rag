"""Aggregated, privacy-safe application monitoring queries."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import Session, sessionmaker

from earthlens.db.tables import feedback, responses, retrieval_events
from earthlens.schemas.monitoring import CategoryMetric, DailyMetric, MonitoringSummary


class MonitoringStore(Protocol):
    def summarize(self, *, window_days: int) -> MonitoringSummary: ...


class PostgresMonitoringStore:
    """Read aggregate operational metrics without returning user content."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    @staticmethod
    def _categories(rows: Sequence[object]) -> list[CategoryMetric]:
        return [CategoryMetric(label=str(row[0]), value=int(row[1])) for row in rows]  # type: ignore[index]

    def summarize(self, *, window_days: int) -> MonitoringSummary:
        now = datetime.now(UTC)
        start = now - timedelta(days=window_days - 1)
        response_filter = responses.c.created_at >= start.replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        feedback_filter = feedback.c.created_at >= start.replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        response_day = cast(responses.c.created_at, Date).label("day")
        outcome = case(
            (responses.c.abstained.is_(True), "abstained"),
            (responses.c.model.is_(None), "extractive fallback"),
            else_="LLM answer",
        ).label("outcome")
        model = func.coalesce(responses.c.model, "extractive fallback").label("model")

        with self.session_factory() as session:
            totals = session.execute(
                select(
                    func.count(responses.c.id),
                    func.coalesce(func.avg(responses.c.latency_ms), 0),
                    func.coalesce(
                        func.sum(responses.c.prompt_tokens + responses.c.completion_tokens), 0
                    ),
                ).where(response_filter)
            ).one()
            daily_rows = session.execute(
                select(
                    response_day,
                    func.count(responses.c.id),
                    func.coalesce(func.avg(responses.c.latency_ms), 0),
                    func.coalesce(
                        func.sum(responses.c.prompt_tokens + responses.c.completion_tokens), 0
                    ),
                )
                .where(response_filter)
                .group_by(response_day)
                .order_by(response_day)
            ).all()
            outcome_rows = session.execute(
                select(outcome, func.count(responses.c.id))
                .where(response_filter)
                .group_by(outcome)
                .order_by(func.count(responses.c.id).desc())
            ).all()
            model_rows = session.execute(
                select(model, func.count(responses.c.id))
                .where(response_filter)
                .group_by(model)
                .order_by(func.count(responses.c.id).desc())
            ).all()
            retrieval_rows = session.execute(
                select(retrieval_events.c.method, func.count(retrieval_events.c.id))
                .where(retrieval_events.c.created_at >= start)
                .group_by(retrieval_events.c.method)
                .order_by(func.count(retrieval_events.c.id).desc())
            ).all()
            feedback_rows = session.execute(
                select(feedback.c.rating, func.count(feedback.c.id))
                .where(feedback_filter)
                .group_by(feedback.c.rating)
                .order_by(feedback.c.rating.desc())
            ).all()

        by_day = {
            row[0]: DailyMetric(
                day=row[0],
                responses=int(row[1]),
                average_latency_ms=round(float(row[2]), 1),
                tokens=int(row[3]),
            )
            for row in daily_rows
        }
        daily = []
        for offset in range(window_days):
            current_day = (start + timedelta(days=offset)).date()
            daily.append(
                by_day.get(
                    current_day,
                    DailyMetric(day=current_day, responses=0, average_latency_ms=0, tokens=0),
                )
            )

        feedback_metrics = [
            CategoryMetric(label="positive" if int(row[0]) == 1 else "negative", value=int(row[1]))
            for row in feedback_rows
        ]
        feedback_count = sum(item.value for item in feedback_metrics)
        positive = next((item.value for item in feedback_metrics if item.label == "positive"), 0)
        return MonitoringSummary(
            generated_at=now,
            window_days=window_days,
            total_responses=int(totals[0]),
            average_latency_ms=round(float(totals[1]), 1),
            total_tokens=int(totals[2]),
            feedback_count=feedback_count,
            positive_feedback_rate=positive / feedback_count if feedback_count else None,
            daily=daily,
            outcomes=self._categories(outcome_rows),
            models=self._categories(model_rows),
            retrieval_methods=self._categories(retrieval_rows),
            feedback=feedback_metrics,
        )


class MemoryMonitoringStore:
    """Injectable monitoring store for endpoint tests."""

    def __init__(self, summary: MonitoringSummary) -> None:
        self.summary = summary

    def summarize(self, *, window_days: int) -> MonitoringSummary:
        return self.summary.model_copy(update={"window_days": window_days})
