"""DTO → 도메인 행 변환.

Provider 응답은 이미 DTO 로 정규화돼 있다. 여기서는 저장 형태로만 바꾼다.
모든 Event/Fact 는 Source 를 갖고 저장되므로 traceability 가 끊기지 않는다.
"""

from __future__ import annotations

from market_blog.domain.base import new_id
from market_blog.domain.enums import SourceKind, SourceTier
from market_blog.domain.event import Event
from market_blog.domain.price import PriceSnapshot
from market_blog.domain.source import Source
from market_blog.intelligence.event_detector import DetectedEvent
from market_blog.intelligence.freshness import freshness_score
from market_blog.providers.dto import CandleDTO, ProviderRecord, QuoteDTO
from market_blog.repository.sources import SourceRepository, content_hash


def quote_to_snapshot(quote: QuoteDTO) -> PriceSnapshot:
    return PriceSnapshot(
        asset_id=quote.asset_id,
        timestamp=quote.timestamp,
        interval="quote",
        price=quote.price,
        open=quote.open,
        high=quote.high,
        low=quote.low,
        previous_close=quote.previous_close,
        change_rate=quote.computed_change_rate(),
        volume=quote.volume,
        value=quote.value,
        source=quote.provider,
        retrieved_at=quote.retrieved_at,
    )


def candle_to_snapshot(candle: CandleDTO) -> PriceSnapshot:
    return PriceSnapshot(
        asset_id=candle.asset_id,
        timestamp=candle.timestamp,
        interval=candle.interval,
        price=candle.close,
        open=candle.open,
        high=candle.high,
        low=candle.low,
        volume=candle.volume,
        value=candle.value,
        source=candle.provider,
        retrieved_at=candle.retrieved_at,
    )


def ensure_source(
    session,  # noqa: ANN001
    *,
    url: str,
    publisher: str,
    title: str,
    tier: SourceTier,
    published_at=None,  # noqa: ANN001
    summary: str | None = None,
    freshness_kind: str = "news",
    kind: SourceKind = SourceKind.OTHER,
    subject_id: str | None = None,
) -> Source:
    """같은 내용이면 기존 Source 를 재사용한다."""
    repo = SourceRepository(session)
    digest = content_hash(url, title)
    existing = repo.get_by_hash(digest)
    if existing is not None:
        return existing

    return repo.add(
        Source(
            id=new_id("src"),
            url=url,
            publisher=publisher,
            title=title,
            source_tier=tier,
            kind=kind,
            subject_id=subject_id,
            summary=summary,
            published_at=published_at,
            hash=digest,
            freshness_score=(
                freshness_score(freshness_kind, published_at) if published_at else None
            ),
        )
    )


def source_for_record(
    session,  # noqa: ANN001
    record: ProviderRecord,
    *,
    title: str,
    publisher: str | None = None,
    published_at=None,  # noqa: ANN001
    summary: str | None = None,
    freshness_kind: str = "news",
    kind: SourceKind = SourceKind.OTHER,
    subject_id: str | None = None,
) -> Source:
    """DTO 의 provenance 로 Source 를 만든다."""
    return ensure_source(
        session,
        url=record.source_url or f"internal://{record.provider}",
        publisher=publisher or record.provider,
        title=title,
        tier=record.source_tier,
        published_at=published_at,
        summary=summary,
        freshness_kind=freshness_kind,
        kind=kind,
        subject_id=subject_id,
    )


def detected_to_event(detected: DetectedEvent, source: Source | None = None) -> Event:
    event = Event(
        id=new_id("evt"),
        asset_id=detected.asset_id,
        type=detected.type,
        title=detected.title,
        summary=detected.summary,
        event_at=detected.event_at,
        importance_score=detected.importance,
        confidence_score=detected.confidence,
        metrics=detected.metrics,
        dedup_key=Event.make_dedup_key(
            detected.asset_id, detected.type, detected.event_at, detected.title
        ),
    )
    if source is not None:
        event.sources.append(source)
    return event
