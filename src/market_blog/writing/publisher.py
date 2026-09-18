"""생성된 글을 저장한다.

두 가지를 함께 한다.

1. Markdown 파일을 판정에 맞는 폴더에 쓴다 (`ready/` 또는 `rejected/`).
2. **Article 행을 DB 에 남긴다.**

2번이 중요하다. Article 이 저장돼야 다음 실행에서 Narrative Memory 가 동작하고
(§11) 같은 주제를 또 쓰지 않는다. 파일만 쓰면 그 고리가 끊긴다.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from market_blog.config import AppConfig, get_config, project_path
from market_blog.domain.article import Article
from market_blog.domain.base import new_id, utcnow
from market_blog.domain.enums import ArticleStatus
from market_blog.llm.schemas import ArticleDraft, Comment, SeoSuggestion
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.fact_checker import FactCheckReport
from market_blog.writing.markdown import render_article

STATUS_DIR = {
    ArticleStatus.READY: "ready",
    ArticleStatus.REJECTED: "rejected",
    ArticleStatus.DRAFT: "draft",
    ArticleStatus.REVIEW: "draft",
}


@dataclass
class PublishResult:
    article: Article
    path: Path
    status: ArticleStatus

    @property
    def is_ready(self) -> bool:
        return self.status is ArticleStatus.READY


def publish(
    session,  # noqa: ANN001
    draft: ArticleDraft,
    comments: list[Comment],
    pack: ResearchPack,
    report: FactCheckReport,
    *,
    config: AppConfig | None = None,
    output_root: Path | None = None,
    seo: SeoSuggestion | None = None,
) -> PublishResult:
    """판정 결과에 따라 파일을 쓰고 Article 을 저장한다."""
    cfg = config or get_config()
    status = report.status
    article_id = new_id("art")

    markdown = render_article(
        draft,
        comments,
        pack,
        article_id=article_id,
        status=status,
        confidence=report.confidence,
        comment_style=str(cfg.get("writing.writing.comment_render_style", "B")),
        seo=seo,
    )

    root = output_root or project_path(str(cfg.get("app.app.output_dir", "output")))
    folder = root / STATUS_DIR[status]
    folder.mkdir(parents=True, exist_ok=True)

    article = _build_article(session, draft, pack, report, article_id, status, seo)
    # 심볼은 팩에서 직접 가져온다. Asset 조회가 실패해도 파일명이 망가지지 않는다.
    path = folder / article.filename(symbol=pack.asset.symbol)
    path.write_text(markdown, encoding="utf-8")

    article.output_path = str(path)
    session.flush()

    return PublishResult(article=article, path=path, status=status)


def _build_article(
    session,  # noqa: ANN001
    draft: ArticleDraft,
    pack: ResearchPack,
    report: FactCheckReport,
    article_id: str,
    status: ArticleStatus,
    seo: SeoSuggestion | None = None,
) -> Article:
    from market_blog.repository.articles import ArticleRepository
    from market_blog.repository.assets import AssetRepository
    from market_blog.repository.sources import FactRepository, SourceRepository

    article = Article(
        id=article_id,
        article_type=pack.topic.article_type,
        market=pack.asset.market,
        status=status,
        title=seo.title if seo else draft.title,
        slug=draft.slug,
        summary=draft.summary,
        # 같은 사건을 또 다루지 않도록 event_key 를 남긴다 (중복 판정 1단계).
        topic_id=pack.topic.event_key,
        topic_score=pack.topic.score,
        confidence=report.confidence,
        reject_reason=report.reject_reason,
        keywords=(seo.keywords if seo and seo.keywords else draft.keywords),
        fact_map=report.fact_map(),
        data_as_of=pack.current_market.as_of or pack.data_as_of,
        generated_at=utcnow(),
    )

    asset = AssetRepository(session).get(pack.asset.id)
    if asset is not None:
        article.assets.append(asset)

    facts = FactRepository(session)
    for fact_ref in pack.facts:
        fact = facts.get(fact_ref.id)
        if fact is not None:
            article.facts.append(fact)

    sources = SourceRepository(session)
    for source_ref in pack.sources:
        source = sources.get(source_ref.id)
        if source is not None:
            article.sources.append(source)

    return ArticleRepository(session).add(article)
