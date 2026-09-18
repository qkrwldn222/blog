"""Markdown 렌더링 (설계서 §42).

Front matter + 본문 + 데이터 기준 + 참고자료.
Step 11 에서 파일 저장·발행 포맷을 확장한다.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import yaml

from market_blog.domain.enums import ArticleStatus, Market
from market_blog.llm.schemas import ArticleDraft, Comment, SeoSuggestion
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.writer import merge_comments

SEOUL = ZoneInfo("Asia/Seoul")

MARKET_CATEGORY = {
    Market.KOREA: "국내주식",
    Market.US: "미국주식",
    Market.CRYPTO: "암호화폐",
    Market.GLOBAL: "글로벌",
}


def render_article(
    draft: ArticleDraft,
    comments: list[Comment],
    pack: ResearchPack,
    *,
    article_id: str,
    status: ArticleStatus = ArticleStatus.DRAFT,
    confidence: float | None = None,
    comment_style: str = "B",
    seo: SeoSuggestion | None = None,
) -> str:
    """설계서 §42 의 Markdown 출력.

    `seo` 가 주어지면 제목/키워드/태그를 그것으로 대체한다 — **본문은 건드리지 않는다.**
    """
    front = _front_matter(draft, pack, article_id, status, confidence, seo)
    body = merge_comments(draft, comments, comment_style)

    title = seo.title if seo else draft.title
    parts = [front, f"# {title}", body]

    basis = _data_basis(draft, pack)
    if basis:
        parts.append("## 데이터 기준\n\n" + "\n".join(f"- {line}" for line in basis))

    sources = _sources(pack)
    if sources:
        parts.append("## 참고자료\n\n" + "\n".join(sources))

    parts.append(_disclaimer())
    return "\n\n".join(parts).strip() + "\n"


def _front_matter(
    draft: ArticleDraft,
    pack: ResearchPack,
    article_id: str,
    status: ArticleStatus,
    confidence: float | None,
    seo: SeoSuggestion | None = None,
) -> str:
    data: dict = {
        "id": article_id,
        "title": seo.title if seo else draft.title,
        "slug": draft.slug,
        "market": pack.asset.market.value,
        "category": MARKET_CATEGORY.get(pack.asset.market, pack.asset.market.value),
        "article_type": pack.topic.article_type.value,
        "symbols": [pack.asset.symbol],
        "keywords": (seo.keywords if seo and seo.keywords else draft.keywords),
        "description": seo.description if seo else draft.summary,
        "generated_at": _seoul(pack.data_as_of),
        "data_as_of": _seoul(pack.current_market.as_of or pack.data_as_of),
        "status": status.value,
    }
    if seo and seo.tags:
        data["tags"] = seo.tags
    if confidence is not None:
        data["confidence"] = round(confidence, 2)

    dumped = yaml.safe_dump(data, allow_unicode=True, sort_keys=False).strip()
    return f"---\n{dumped}\n---"


def _data_basis(draft: ArticleDraft, pack: ResearchPack) -> list[str]:
    """Writer 가 적은 기준에 더해 우리가 아는 기준 시각을 확실히 남긴다."""
    lines = list(draft.data_basis)

    if pack.current_market.as_of is not None:
        line = f"가격 기준시각: {_seoul(pack.current_market.as_of)} (KST)"
        if pack.current_market.is_stale:
            line += " — 최신 시세가 아님"
        lines.append(line)

    if pack.financial_changes.period_label_ko:
        lines.append(f"실적 기준기간: {pack.financial_changes.period_label_ko}")

    # 같은 내용이 중복되지 않게 순서를 유지하며 정리한다.
    seen: list[str] = []
    for line in lines:
        if line not in seen:
            seen.append(line)
    return seen


def _sources(pack: ResearchPack) -> list[str]:
    lines: list[str] = []
    for index, source in enumerate(pack.sources, start=1):
        published = f" ({_seoul(source.published_at)})" if source.published_at else ""
        lines.append(f"{index}. [{source.title}]({source.url}) — {source.publisher}{published}")
    return lines


def _disclaimer() -> str:
    return (
        "---\n\n"
        "*이 글은 공개된 데이터를 정리한 정보 제공용 콘텐츠이며 투자 권유가 아닙니다. "
        "투자 판단과 그 결과는 본인에게 있습니다.*"
    )


def _seoul(moment: datetime) -> str:
    return moment.astimezone(SEOUL).strftime("%Y-%m-%d %H:%M")
