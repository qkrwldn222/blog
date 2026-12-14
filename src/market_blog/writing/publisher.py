"""생성된 글을 저장한다.

두 가지를 함께 한다.

1. Markdown 파일을 판정에 맞는 폴더에 쓴다 (`ready/` 또는 `rejected/`).
2. **Article 행을 DB 에 남긴다.**

2번이 중요하다. Article 이 저장돼야 다음 실행에서 Narrative Memory 가 동작하고
(§11) 같은 주제를 또 쓰지 않는다. 파일만 쓰면 그 고리가 끊긴다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from market_blog.config import AppConfig, get_config, project_path
from market_blog.domain.article import Article
from market_blog.domain.base import new_id, utcnow
from market_blog.domain.enums import ArticleStatus, Platform
from market_blog.llm.schemas import ArticleDraft, Comment, SeoSuggestion
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.fact_checker import FactCheckReport
from market_blog.writing.markdown import render_article
from market_blog.writing.platform_export import (
    PlatformPack,
    export_platform_pack,
    export_research,
)

STATUS_DIR = {
    ArticleStatus.READY: "ready",
    ArticleStatus.REJECTED: "rejected",
    ArticleStatus.DRAFT: "draft",
    ArticleStatus.REVIEW: "draft",
    ArticleStatus.HUMAN_REVIEW_REQUIRED: "draft",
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


def publish_evergreen(
    session,  # noqa: ANN001
    draft: ArticleDraft,
    topic: str,
    *,
    config: AppConfig | None = None,
    output_root: Path | None = None,
) -> PublishResult:
    """설명글을 backlog(=draft) 로 저장한다.

    Research Pack 이 없으므로 일반 경로를 쓸 수 없다. 팩이 없다는 것은
    검증할 Fact 도 없다는 뜻이라 자동으로 READY 가 되지 않는다 —
    사람이 읽고 확인한 뒤 내보낸다.
    """
    from market_blog.domain.enums import ArticleType, Market
    from market_blog.repository.articles import ArticleRepository
    from market_blog.writing.markdown import render_evergreen

    cfg = config or get_config()
    article_id = new_id("art")
    generated = utcnow()

    markdown = render_evergreen(draft, article_id=article_id, topic=topic, generated_at=generated)

    root = output_root or project_path(str(cfg.get("app.app.output_dir", "output")))
    folder = root / "draft"
    folder.mkdir(parents=True, exist_ok=True)

    article = ArticleRepository(session).add(
        Article(
            id=article_id,
            article_type=ArticleType.EDUCATION,
            market=Market.GLOBAL,
            status=ArticleStatus.DRAFT,
            title=draft.title,
            slug=draft.slug,
            summary=draft.summary,
            # 같은 주제를 또 쓰지 않도록 주제 자체를 키로 남긴다.
            topic_id=f"evergreen:{topic}",
            keywords=draft.keywords,
            generated_at=generated,
        )
    )

    path = folder / f"{generated.strftime('%Y-%m-%d')}_evergreen_{draft.slug}.md"
    path.write_text(markdown, encoding="utf-8")
    article.output_path = str(path)
    session.flush()

    return PublishResult(article=article, path=path, status=ArticleStatus.DRAFT)


@dataclass
class PlatformPublishResult:
    """플랫폼 발행팩 저장 결과 (설계서 §118·§136)."""

    article: Article
    directory: Path
    status: ArticleStatus
    packs: dict[Platform, PlatformPack] = field(default_factory=dict)
    research: Path | None = None

    @property
    def is_ready(self) -> bool:
        return self.status is ArticleStatus.READY

    def post_paths(self) -> list[Path]:
        return [pack.post for pack in self.packs.values()]


def publish_platform_packs(
    session,  # noqa: ANN001
    pack: ResearchPack,
    drafts: dict[Platform, ArticleDraft],
    reports: dict[Platform, FactCheckReport],
    *,
    comments: dict[Platform, list[Comment]] | None = None,
    config: AppConfig | None = None,
    output_root: Path | None = None,
) -> PlatformPublishResult:
    """한 Article 에서 플랫폼별 발행팩을 만든다.

    **요청한 플랫폼이 전부 통과해야 READY 다.** 하나만 통과시켜 내보내면
    나머지를 고치지 않은 채 발행하게 되고, 같은 article_id 아래 검증을 통과한 글과
    통과하지 못한 글이 섞인다. 수동 모드에서는 고쳐서 다시 넣으면 되므로
    엄격한 쪽이 안전하다.

    Article 행은 **하나만** 만든다 — 플랫폼은 같은 사건의 다른 서사일 뿐이다.
    제목·슬러그는 첫 번째 플랫폼(canonical)의 것을 쓴다.
    """
    if not drafts:
        raise ValueError("발행할 초안이 없다")

    cfg = config or get_config()
    comment_map = comments or {}

    status = (
        ArticleStatus.READY
        if all(reports[platform].passed for platform in drafts)
        else ArticleStatus.REJECTED
    )
    confidence = min(reports[platform].confidence for platform in drafts)

    canonical = next(iter(drafts))
    article_id = new_id("art")

    root = output_root or project_path(str(cfg.get("app.app.output_dir", "output")))
    stage = root / STATUS_DIR[status]

    article = _build_article(
        session, drafts[canonical], pack, reports[canonical], article_id, status
    )
    article.confidence = confidence

    result = PlatformPublishResult(
        article=article,
        directory=stage / article_id,
        status=status,
        research=export_research(pack, article_id=article_id, root=stage),
    )

    comment_style = str(cfg.get("writing.writing.comment_render_style", "B"))
    for platform, draft in drafts.items():
        result.packs[platform] = export_platform_pack(
            draft,
            comment_map.get(platform, []),
            pack,
            platform=platform,
            article_id=article_id,
            root=stage,
            status=status,
            confidence=reports[platform].confidence,
            comment_style=comment_style,
        )

    article.output_path = str(result.directory)
    session.flush()
    return result
