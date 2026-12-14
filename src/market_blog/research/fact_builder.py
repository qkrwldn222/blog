"""DTO → Fact 저장.

재무/거시 수치를 Fact 로 정규화한다. 모든 Fact 는 Source 를 갖는다.
Fact 가 있어야 Earnings Delta 를 계산할 수 있고, 그래야 WHAT_CHANGED 글을 쓸 수 있다.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from market_blog.collectors.persistence import source_for_record
from market_blog.domain.base import new_id
from market_blog.domain.fact import Fact
from market_blog.intelligence.freshness import freshness_score
from market_blog.providers.base import Capability, FinancialsProvider, MacroProvider
from market_blog.providers.dto import FinancialFactDTO, MacroPointDTO
from market_blog.providers.errors import ProviderError
from market_blog.providers.registry import ProviderRegistry
from market_blog.repository.sources import FactRepository

# 거시지표는 종목이 아니므로 별도 subject 네임스페이스를 쓴다.
MACRO_SUBJECT_PREFIX = "MACRO:"


def store_financial_facts(
    session,  # noqa: ANN001
    dtos: list[FinancialFactDTO],
) -> list[Fact]:
    """재무 DTO 를 Fact 로 저장한다. 같은 (대상/항목/기간/출처)은 한 번만."""
    repo = FactRepository(session)
    stored: list[Fact] = []

    for dto in dtos:
        source = source_for_record(
            session,
            dto,
            title=f"{dto.subject} {dto.predicate} {dto.period_label or ''}".strip(),
            published_at=dto.effective_at,
            freshness_kind="earnings",
        )
        if _already_stored(repo, dto, source.id):
            continue

        stored.append(
            repo.add(
                Fact(
                    id=new_id("fact"),
                    subject=dto.subject,
                    predicate=dto.predicate,
                    value=dto.value,
                    value_num=dto.value_num,
                    unit=dto.unit,
                    effective_at=dto.effective_at,
                    period_label=dto.period_label,
                    source_id=source.id,
                    freshness_score=freshness_score("earnings", dto.effective_at),
                )
            )
        )

    return stored


def store_macro_facts(
    session,  # noqa: ANN001
    points: list[MacroPointDTO],
) -> list[Fact]:
    """거시 관측치를 Fact 로 저장한다. subject 는 `MACRO:DGS10` 형태."""
    repo = FactRepository(session)
    stored: list[Fact] = []

    for point in points:
        subject = f"{MACRO_SUBJECT_PREFIX}{point.series_id}"
        source = source_for_record(
            session,
            point,
            title=point.title or point.series_id,
            published_at=point.observed_at,
            freshness_kind="disclosure",
        )
        existing = [
            f for f in repo.for_subject(subject, "value") if f.effective_at == point.observed_at
        ]
        if existing:
            continue

        stored.append(
            repo.add(
                Fact(
                    id=new_id("fact"),
                    subject=subject,
                    predicate="value",
                    value=str(point.value),
                    value_num=float(point.value),
                    unit=point.unit,
                    effective_at=point.observed_at,
                    period_label=point.title,
                    source_id=source.id,
                    freshness_score=freshness_score("disclosure", point.observed_at),
                )
            )
        )

    return stored


def _already_stored(repo: FactRepository, dto: FinancialFactDTO, source_id: str) -> bool:
    return any(
        fact.period_label == dto.period_label and fact.source_id == source_id
        for fact in repo.for_subject(dto.subject, dto.predicate)
    )


def collect_financials(
    session,  # noqa: ANN001
    registry: ProviderRegistry,
    asset_id: str,
    *,
    periods: int = 8,
) -> tuple[list[Fact], list[str]]:
    """재무 Provider 에서 Fact 를 모은다. 실패는 사유만 남기고 넘어간다."""
    stored: list[Fact] = []
    skipped: list[str] = []

    for provider in registry.for_capability(Capability.FINANCIALS):
        if not isinstance(provider, FinancialsProvider):
            continue
        try:
            dtos = provider.financials(asset_id, periods=periods)
        except ProviderError as exc:
            skipped.append(f"{asset_id} / financials/{provider.name}: {exc.message}")
            continue
        stored.extend(store_financial_facts(session, dtos))

    return stored, skipped


def collect_macro(
    session,  # noqa: ANN001
    registry: ProviderRegistry,
    series_ids: list[str],
    *,
    lookback_days: int = 60,
    now: datetime | None = None,
) -> tuple[list[Fact], list[str]]:
    """거시 시계열을 Fact 로 모은다."""
    from market_blog.domain.base import utcnow

    since = (now or utcnow()) - timedelta(days=lookback_days)
    stored: list[Fact] = []
    skipped: list[str] = []

    for provider in registry.for_capability(Capability.MACRO):
        if not isinstance(provider, MacroProvider):
            continue
        for series_id in series_ids:
            try:
                points = provider.series(series_id, since=since)
            except ProviderError as exc:
                skipped.append(f"{series_id} / macro/{provider.name}: {exc.message}")
                continue
            stored.extend(store_macro_facts(session, points))

    return stored, skipped


def collect_news(
    session,  # noqa: ANN001
    registry: ProviderRegistry,
    asset_id: str,
    *,
    since: datetime | None = None,
    limit: int = 20,
) -> tuple[list, list[str]]:
    """종목 뉴스를 Source 로 모은다.

    **본문 전문은 저장하지 않는다** (설계서 §58) — 제목·URL·발행처·시각·짧은 요약만.
    뉴스는 관측이 아니라 **주장**이므로 `SourceKind.NEWS` 로 구분해 보관한다.
    매체별 Tier 는 Adapter 가 이미 매겨 온다 — Provider 기본 등급을 덮어쓰지 않는다.
    """
    from market_blog.domain.enums import SourceKind
    from market_blog.providers.base import NewsProvider

    stored: list = []
    skipped: list[str] = []

    for provider in registry.for_capability(Capability.NEWS):
        if not isinstance(provider, NewsProvider):
            continue
        try:
            items = provider.news(asset_id, since=since, limit=limit)
        except ProviderError as exc:
            skipped.append(f"{asset_id} / news/{provider.name}: {exc.message}")
            continue

        for item in items:
            stored.append(
                source_for_record(
                    session,
                    item,
                    title=item.title,
                    publisher=item.publisher,
                    published_at=item.published_at,
                    summary=item.summary,
                    freshness_kind="news",
                    kind=SourceKind.NEWS,
                    subject_id=asset_id,
                )
            )

    return stored, skipped
