"""Source — 모든 사실의 출처.

Source Confidence Engine 의 Tier 와 Freshness 필드를 함께 보관한다.
뉴스 본문 전문은 저장하지 않는다 (설계서 §58). 제목/URL/발행처/시각/짧은 내부 요약만 남긴다.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Enum, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from market_blog.domain.base import Base, TZDateTime, utcnow
from market_blog.domain.enums import SourceKind, SourceTier


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    source_tier: Mapped[SourceTier] = mapped_column(Enum(SourceTier, native_enum=False), index=True)
    kind: Mapped[SourceKind] = mapped_column(
        Enum(SourceKind, native_enum=False), default=SourceKind.OTHER, index=True
    )
    # 이 출처가 다루는 자산. **뉴스를 자산에 붙이기 위한 것**이다 —
    # 공시는 Event, 재무는 Fact 를 통해 연결되지만 뉴스는 그런 고리가 없다.
    subject_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)

    # 뉴스 원문이 아니라 내부용 짧은 요약만 저장한다.
    summary: Mapped[str | None] = mapped_column(Text, default=None)

    published_at: Mapped[datetime | None] = mapped_column(TZDateTime, default=None, index=True)
    retrieved_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)

    # 같은 URL 의 내용 변경 감지 및 중복 저장 방지용
    hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    freshness_score: Mapped[float | None] = mapped_column(Float, default=None)

    @property
    def is_news(self) -> bool:
        """뉴스는 관측이 아니라 **주장**이다. 인용할 때 그렇게 다룬다."""
        return self.kind is SourceKind.NEWS

    @property
    def is_primary(self) -> bool:
        """Tier S — DART/SEC/IR/거래소/중앙은행 등 1차 출처."""
        return self.source_tier is SourceTier.S

    @property
    def usable_for_facts(self) -> bool:
        """Tier D 는 사실 문장 생성에 사용할 수 없다."""
        return self.source_tier is not SourceTier.D

    def __repr__(self) -> str:
        return f"<Source {self.id} [{self.source_tier}] {self.publisher}>"
