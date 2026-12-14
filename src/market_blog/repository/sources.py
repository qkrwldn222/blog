"""Source / Fact 저장소."""

from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy import select

from market_blog.domain.enums import SourceKind, SourceTier
from market_blog.domain.fact import Fact
from market_blog.domain.source import Source
from market_blog.repository.base import BaseRepository


def content_hash(url: str, title: str) -> str:
    return hashlib.sha256(f"{url}|{title.strip()}".encode()).hexdigest()[:32]


class SourceRepository(BaseRepository[Source]):
    model = Source

    def get_by_hash(self, value: str) -> Source | None:
        return self.session.scalars(select(Source).where(Source.hash == value)).first()

    def add_unique(self, source: Source) -> Source:
        """같은 내용이 이미 있으면 그것을 반환한다 (중복 적재 방지)."""
        existing = self.get_by_hash(source.hash)
        return existing if existing is not None else self.add(source)

    def news_for(
        self, subject_id: str, *, since: datetime | None = None, limit: int = 20
    ) -> list[Source]:
        """이 자산의 최근 뉴스. 최신순."""
        stmt = select(Source).where(
            Source.kind == SourceKind.NEWS, Source.subject_id == subject_id
        )
        if since is not None:
            stmt = stmt.where(Source.published_at >= since)
        return list(
            self.session.scalars(stmt.order_by(Source.published_at.desc()).limit(limit))
        )

    def by_tier(self, minimum: SourceTier) -> list[Source]:
        allowed = [t for t in SourceTier if t.at_least(minimum)]
        return list(self.session.scalars(select(Source).where(Source.source_tier.in_(allowed))))


class FactRepository(BaseRepository[Fact]):
    model = Fact

    def for_subject(
        self,
        subject: str,
        predicate: str | None = None,
        period_label: str | None = None,
    ) -> list[Fact]:
        stmt = select(Fact).where(Fact.subject == subject)
        if predicate is not None:
            stmt = stmt.where(Fact.predicate == predicate)
        if period_label is not None:
            stmt = stmt.where(Fact.period_label == period_label)
        return list(self.session.scalars(stmt.order_by(Fact.effective_at.desc())))

    def latest(self, subject: str, predicate: str) -> Fact | None:
        return next(iter(self.for_subject(subject, predicate)), None)

    def since(self, subject: str, moment: datetime) -> list[Fact]:
        stmt = (
            select(Fact)
            .where(Fact.subject == subject, Fact.effective_at >= moment)
            .order_by(Fact.effective_at)
        )
        return list(self.session.scalars(stmt))

    def find_conflicts(self, fact: Fact) -> list[Fact]:
        """같은 대상·항목·기간인데 값이 다른 Fact 들. 있으면 FACT_CONFLICT 다."""
        stmt = select(Fact).where(
            Fact.subject == fact.subject,
            Fact.predicate == fact.predicate,
            Fact.id != fact.id,
        )
        return [f for f in self.session.scalars(stmt) if fact.conflicts_with(f)]
