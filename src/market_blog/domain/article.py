"""Article — 생성된 글과 그 상태.

글은 Fact / Source 와 연결된 상태로만 READY 가 될 수 있다 (source traceability).
Narrative Memory 를 위해 발행 이후에도 요약과 유사도 비교용 정보를 유지한다.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Column, Enum, Float, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from market_blog.domain.base import Base, TZDateTime, utcnow
from market_blog.domain.enums import ArticleStatus, ArticleType, Market, RejectReason

if TYPE_CHECKING:
    from market_blog.domain.asset import Asset
    from market_blog.domain.fact import Fact
    from market_blog.domain.source import Source

article_assets = Table(
    "article_assets",
    Base.metadata,
    Column("article_id", ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    Column("asset_id", ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True),
)

article_facts = Table(
    "article_facts",
    Base.metadata,
    Column("article_id", ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    Column("fact_id", ForeignKey("facts.id", ondelete="CASCADE"), primary_key=True),
)

article_sources = Table(
    "article_sources",
    Base.metadata,
    Column("article_id", ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    Column("source_id", ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True),
)


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    article_type: Mapped[ArticleType] = mapped_column(
        Enum(ArticleType, native_enum=False), index=True
    )
    market: Mapped[Market] = mapped_column(Enum(Market, native_enum=False), index=True)
    status: Mapped[ArticleStatus] = mapped_column(
        Enum(ArticleStatus, native_enum=False), default=ArticleStatus.DISCOVERED, index=True
    )

    title: Mapped[str] = mapped_column(Text)
    slug: Mapped[str] = mapped_column(String(200), index=True)

    topic_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    topic_score: Mapped[float | None] = mapped_column(Float, default=None)

    # Narrative Memory / 중복 판정용
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    similarity_score: Mapped[float | None] = mapped_column(Float, default=None)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("articles.id"), default=None)

    # Fact Checker 통과 신뢰도. quality.minimum_confidence 미만이면 READY 불가.
    confidence: Mapped[float | None] = mapped_column(Float, default=None)
    reject_reason: Mapped[RejectReason | None] = mapped_column(
        Enum(RejectReason, native_enum=False), default=None
    )

    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    output_path: Mapped[str | None] = mapped_column(Text, default=None)

    # 수치가 있는 문장 → fact_ids 매핑 (Hallucination Guard, 설계서 §36)
    fact_map: Mapped[list[dict]] = mapped_column(JSON, default=list)

    # 글에 쓰인 데이터의 기준 시각
    data_as_of: Mapped[datetime | None] = mapped_column(TZDateTime, default=None)
    generated_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, index=True)
    published_at: Mapped[datetime | None] = mapped_column(TZDateTime, default=None)

    assets: Mapped[list[Asset]] = relationship(secondary=article_assets)
    facts: Mapped[list[Fact]] = relationship(secondary=article_facts)
    sources: Mapped[list[Source]] = relationship(secondary=article_sources)

    def filename(self, symbol: str | None = None) -> str:
        """`YYYY-MM-DD_{market}_{symbol}_{article-type}_{slug}.md` (설계서 §43).

        날짜는 **발행일**(`generated_at`)이다. `data_as_of`(데이터 기준시각)를 쓰면
        주말·휴장일에 며칠 전 날짜로 저장된다 — 미국장 금요일 종가로 월요일에 쓴 글이
        금요일 파일이 된다. 데이터 기준시각은 front matter 에 그대로 남는다.
        """
        date = self.generated_at.strftime("%Y-%m-%d")
        sym = (symbol or (self.assets[0].symbol if self.assets else "market")).lower()
        atype = self.article_type.value.lower().replace("_", "-")
        return f"{date}_{self.market.value.lower()}_{sym}_{atype}_{self.slug}.md"

    def __repr__(self) -> str:
        return f"<Article {self.id} [{self.status}] {self.title!r}>"
