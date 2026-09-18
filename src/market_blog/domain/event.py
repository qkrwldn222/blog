"""Event — 구조화된 사건 (Event Ledger).

뉴스 원문을 저장하는 것이 아니라 "사건"을 구조화해서 저장한다 (설계서 §4.1).
Event 는 Market DNA 의 시간축이며, WHAT_CHANGED 글의 재료가 된다.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Column, Enum, Float, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from market_blog.domain.base import Base, TZDateTime, utcnow
from market_blog.domain.enums import EventType

if TYPE_CHECKING:
    from market_blog.domain.asset import Asset
    from market_blog.domain.source import Source

event_sources = Table(
    "event_sources",
    Base.metadata,
    Column("event_id", ForeignKey("events.id", ondelete="CASCADE"), primary_key=True),
    Column("source_id", ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True),
)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    type: Mapped[EventType] = mapped_column(Enum(EventType, native_enum=False), index=True)

    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text, default=None)

    # 사건이 실제로 발생한 시각과, 우리가 발견한 시각을 구분한다.
    event_at: Mapped[datetime] = mapped_column(TZDateTime, index=True)
    discovered_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)

    # 표시용 타임존 — 미국장/한국장 시각 혼동 방지 (설계서 §63)
    event_timezone: Mapped[str] = mapped_column(String(40), default="UTC")

    importance_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)

    # 탐지 근거 수치 (return, volume_ratio, z_score 등).
    # Topic Score 와 Price Reaction 이 나중에 이 값을 재계산 없이 쓴다.
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # 동일 사건 중복 적재 방지 키
    dedup_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    asset: Mapped[Asset] = relationship(back_populates="events")
    sources: Mapped[list[Source]] = relationship(secondary=event_sources)

    @staticmethod
    def make_dedup_key(asset_id: str, event_type: EventType, event_at: datetime, title: str) -> str:
        """같은 자산·유형·일자·제목이면 같은 사건으로 본다."""
        raw = f"{asset_id}|{event_type}|{event_at:%Y-%m-%d}|{title.strip().lower()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    @property
    def has_primary_source(self) -> bool:
        return any(s.is_primary for s in self.sources)

    def __repr__(self) -> str:
        return f"<Event {self.id} {self.asset_id} {self.type} {self.event_at:%Y-%m-%d}>"
