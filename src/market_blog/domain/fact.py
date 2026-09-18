"""Fact — 글에 쓰이는 모든 수치/사실의 최소 단위.

`subject / predicate / value` 트리플로 저장한다.
예: `NASDAQ:NVDA / revenue / 30000000000 / USD / 2026-Q2`

모든 Fact 는 정확히 하나의 Source 를 가진다 (source traceability).
같은 수치가 여러 출처에서 오면 Fact 를 각각 만들고, 충돌 시 FACT_CONFLICT 로 처리한다.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from market_blog.domain.base import Base, TZDateTime, utcnow
from market_blog.domain.source import Source


class Fact(Base):
    __tablename__ = "facts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)

    subject: Mapped[str] = mapped_column(String(64), index=True)  # 보통 asset_id
    predicate: Mapped[str] = mapped_column(String(64), index=True)  # revenue, price, eps ...

    # 원문 표기를 보존하기 위해 문자열로 둔다. 수치 해석은 value_num 사용.
    value: Mapped[str] = mapped_column(Text)
    value_num: Mapped[float | None] = mapped_column(Float, default=None)
    unit: Mapped[str | None] = mapped_column(String(32), default=None)  # USD, KRW, %, pp ...

    # 기간/시점. 실적은 "2026-Q2" 같은 라벨이 함께 필요하다.
    effective_at: Mapped[datetime] = mapped_column(TZDateTime, index=True)
    period_label: Mapped[str | None] = mapped_column(String(32), default=None)

    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"), index=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    freshness_score: Mapped[float | None] = mapped_column(Float, default=None)

    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)

    source: Mapped[Source] = relationship()

    def conflicts_with(self, other: Fact) -> bool:
        """같은 대상·항목·기간인데 값이 다르면 충돌이다."""
        return (
            self.subject == other.subject
            and self.predicate == other.predicate
            and self.period_label == other.period_label
            and self.unit == other.unit
            and self.value != other.value
        )

    def __repr__(self) -> str:
        return f"<Fact {self.subject}/{self.predicate}={self.value}{self.unit or ''}>"
