"""Event 저장소 — Event Ledger 조회."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from market_blog.domain.enums import EventType
from market_blog.domain.event import Event
from market_blog.repository.base import BaseRepository


class EventRepository(BaseRepository[Event]):
    model = Event

    def get_by_dedup_key(self, key: str) -> Event | None:
        return self.session.scalars(select(Event).where(Event.dedup_key == key)).first()

    def add_unique(self, event: Event) -> Event:
        """같은 사건이 이미 있으면 그것을 반환한다."""
        existing = self.get_by_dedup_key(event.dedup_key)
        return existing if existing is not None else self.add(event)

    def ledger(self, asset_id: str, limit: int = 50) -> list[Event]:
        """종목의 사건을 최신순으로. Market DNA 의 timeline."""
        stmt = (
            select(Event)
            .where(Event.asset_id == asset_id)
            .order_by(Event.event_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def between(
        self,
        since: datetime,
        until: datetime | None = None,
        event_type: EventType | None = None,
        min_importance: float = 0.0,
    ) -> list[Event]:
        stmt = select(Event).where(
            Event.event_at >= since, Event.importance_score >= min_importance
        )
        if until is not None:
            stmt = stmt.where(Event.event_at <= until)
        if event_type is not None:
            stmt = stmt.where(Event.type == event_type)
        return list(self.session.scalars(stmt.order_by(Event.importance_score.desc())))

    def last_of_type(self, asset_id: str, event_type: EventType) -> Event | None:
        """Change Detector 의 "지난번" 기준점."""
        stmt = (
            select(Event)
            .where(Event.asset_id == asset_id, Event.type == event_type)
            .order_by(Event.event_at.desc())
            .limit(1)
        )
        return self.session.scalars(stmt).first()

    def previous_of_type(self, asset_id: str, event_type: EventType) -> Event | None:
        """직전 사건 — "이번 vs 지난번" 비교용."""
        stmt = (
            select(Event)
            .where(Event.asset_id == asset_id, Event.type == event_type)
            .order_by(Event.event_at.desc())
            .offset(1)
            .limit(1)
        )
        return self.session.scalars(stmt).first()
