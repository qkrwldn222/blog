"""Article 저장소 — Narrative Memory 조회 포함."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from market_blog.domain.article import Article
from market_blog.domain.asset import Asset
from market_blog.domain.base import utcnow
from market_blog.domain.enums import ArticleStatus, ArticleType, Market
from market_blog.repository.base import BaseRepository

# 이 상태의 글은 "이미 다룬 주제"로 본다.
PUBLISHED_LIKE = (ArticleStatus.READY, ArticleStatus.PUBLISHED)


class ArticleRepository(BaseRepository[Article]):
    model = Article

    def by_status(self, status: ArticleStatus, limit: int | None = None) -> list[Article]:
        stmt = select(Article).where(Article.status == status).order_by(Article.generated_at.desc())
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt))

    def recently_published(self, limit: int = 10) -> list[Article]:
        """최근 확정된 글. **초안은 세지 않는다** — 아직 나간 글이 아니다."""
        stmt = (
            select(Article)
            .where(Article.status.in_((ArticleStatus.READY, ArticleStatus.PUBLISHED)))
            .order_by(Article.generated_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def by_slug(self, slug: str) -> Article | None:
        return self.session.scalars(select(Article).where(Article.slug == slug)).first()

    def recent_for_asset(self, asset_id: str, days: int = 45) -> list[Article]:
        """Narrative Memory — 이 종목으로 최근에 쓴 글들."""
        since = utcnow() - timedelta(days=days)
        stmt = (
            select(Article)
            .join(Article.assets)
            .where(
                Asset.id == asset_id,
                Article.generated_at >= since,
                Article.status.in_(PUBLISHED_LIKE),
            )
            .order_by(Article.generated_at.desc())
        )
        return list(self.session.scalars(stmt))

    def published_count_today(self, market: Market | None = None) -> int:
        """하루 생성량 제한(max_articles_per_day) 확인용."""
        since = utcnow() - timedelta(days=1)
        stmt = select(Article).where(
            Article.generated_at >= since, Article.status.in_(PUBLISHED_LIKE)
        )
        if market is not None:
            stmt = stmt.where(Article.market == market)
        return len(list(self.session.scalars(stmt)))

    def mark_rejected(self, article: Article, reason) -> Article:
        article.status = ArticleStatus.REJECTED
        article.reject_reason = reason
        self.session.flush()
        return article

    def candidates_for_duplicate_check(
        self, article_type: ArticleType, asset_id: str, days: int = 45
    ) -> list[Article]:
        since = utcnow() - timedelta(days=days)
        stmt = (
            select(Article)
            .join(Article.assets)
            .where(
                Asset.id == asset_id,
                Article.article_type == article_type,
                Article.generated_at >= since,
            )
            .order_by(Article.generated_at.desc())
        )
        return list(self.session.scalars(stmt))
