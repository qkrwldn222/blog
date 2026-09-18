"""Repository CRUD + 조회 — Step 2 완료 조건."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from market_blog.domain import (
    ArticleStatus,
    Asset,
    AssetType,
    EventType,
    Market,
    RejectReason,
    Source,
    SourceTier,
    new_id,
    utcnow,
)
from market_blog.repository import (
    ArticleRepository,
    AssetRepository,
    EventRepository,
    FactRepository,
    PriceRepository,
    SourceRepository,
    content_hash,
)
from tests.conftest import make_article, make_event, make_fact, make_price

# --- Asset ---


def test_asset_crud_and_lookup(session: Session, nvda: Asset):
    repo = AssetRepository(session)
    assert repo.get("NASDAQ:NVDA") is nvda
    assert repo.get_by_symbol("nvda") is nvda
    assert repo.by_market(Market.US) == [nvda]
    assert repo.watchlist(Market.US) == [nvda]
    assert repo.count() == 1

    repo.delete(nvda)
    assert repo.count() == 0


def test_asset_upsert_updates_instead_of_duplicating(session: Session, nvda: Asset):
    repo = AssetRepository(session)
    updated = Asset(
        id="NASDAQ:NVDA",
        symbol="NVDA",
        name="NVIDIA Corporation",
        market=Market.US,
        asset_type=AssetType.STOCK,
        currency="USD",
        provider_codes={"sec_cik": "0001045810"},
        is_watchlist=True,
    )
    repo.upsert(updated)
    assert repo.count() == 1
    assert repo.get("NASDAQ:NVDA").name == "NVIDIA Corporation"


# --- Price ---


def test_price_latest_and_history(session: Session, nvda: Asset):
    repo = PriceRepository(session)
    base = datetime(2026, 9, 10, tzinfo=UTC)
    for i, price in enumerate(["100", "105", "99"]):
        repo.add(make_price(nvda.id, base + timedelta(days=i), price, change_rate=0.01 * i))

    assert str(repo.latest(nvda.id).price) == "99"
    assert len(repo.history(nvda.id, since=base + timedelta(days=1))) == 2


def test_price_movers_sorted_by_absolute_change(session: Session, nvda: Asset):
    repo = PriceRepository(session)
    other = AssetRepository(session).add(
        Asset(
            id="NASDAQ:AMD",
            symbol="AMD",
            name="AMD",
            market=Market.US,
            asset_type=AssetType.STOCK,
            currency="USD",
        )
    )
    now = utcnow()
    repo.add(make_price(nvda.id, now, "100", change_rate=0.01))
    repo.add(make_price(other.id, now, "50", change_rate=-0.08))

    movers = repo.movers(Market.US)
    assert movers[0].asset_id == other.id  # -8% 가 +1% 보다 앞


# --- Source / Fact ---


def test_source_add_unique_dedupes(session: Session):
    repo = SourceRepository(session)
    url, title = "https://opendart.fss.or.kr/x", "삼성전자 자기주식취득 결정"
    for _ in range(2):
        repo.add_unique(
            Source(
                id=new_id("src"),
                url=url,
                publisher="DART",
                title=title,
                source_tier=SourceTier.S,
                hash=content_hash(url, title),
            )
        )
    assert repo.count() == 1


def test_source_by_tier_filters_low_trust(session: Session, sec_source: Source):
    repo = SourceRepository(session)
    repo.add(
        Source(
            id=new_id("src"),
            url="https://community.example/post",
            publisher="community",
            title="루머",
            source_tier=SourceTier.D,
            hash="rumorhash",
        )
    )
    trusted = repo.by_tier(SourceTier.B)
    assert [s.source_tier for s in trusted] == [SourceTier.S]


def test_fact_queries_and_conflict(session: Session, sec_source: Source):
    repo = FactRepository(session)
    q1 = datetime(2026, 5, 27, tzinfo=UTC)
    q2 = datetime(2026, 8, 27, tzinfo=UTC)
    repo.add(make_fact("NASDAQ:NVDA", "revenue", "28000", sec_source.id, q1, "2026-Q1"))
    latest = repo.add(make_fact("NASDAQ:NVDA", "revenue", "30000", sec_source.id, q2, "2026-Q2"))

    assert repo.latest("NASDAQ:NVDA", "revenue") is latest
    assert len(repo.for_subject("NASDAQ:NVDA")) == 2
    assert len(repo.since("NASDAQ:NVDA", q2)) == 1

    dup = repo.add(make_fact("NASDAQ:NVDA", "revenue", "31000", sec_source.id, q2, "2026-Q2"))
    assert repo.find_conflicts(dup) == [latest]


def test_fact_requires_existing_source(session: Session):
    """외래키가 켜져 있어야 출처 없는 Fact 를 막을 수 있다."""
    import pytest
    from sqlalchemy.exc import IntegrityError

    repo = FactRepository(session)
    orphan = make_fact(
        "NASDAQ:NVDA", "revenue", "1", "src_does_not_exist", datetime(2026, 1, 1, tzinfo=UTC)
    )
    with pytest.raises(IntegrityError):
        repo.add(orphan)  # flush 시점에 FK 위반


# --- Event ---


def test_event_add_unique_and_ledger(session: Session, nvda: Asset):
    repo = EventRepository(session)
    when = datetime(2026, 8, 27, 20, 5, tzinfo=UTC)
    for _ in range(2):
        repo.add_unique(make_event(nvda.id, EventType.EARNINGS, when, "FY27 Q2 Results"))
    assert repo.count() == 1

    repo.add_unique(
        make_event(nvda.id, EventType.PRODUCT, when + timedelta(days=7), "신규 GPU 발표")
    )
    ledger = repo.ledger(nvda.id)
    assert [e.type for e in ledger] == [EventType.PRODUCT, EventType.EARNINGS]  # 최신순


def test_event_last_and_previous_of_type(session: Session, nvda: Asset):
    """Change Detector 의 "이번 vs 지난번" 기준점."""
    repo = EventRepository(session)
    q1 = repo.add(make_event(nvda.id, EventType.EARNINGS, datetime(2026, 5, 27, tzinfo=UTC), "Q1"))
    q2 = repo.add(make_event(nvda.id, EventType.EARNINGS, datetime(2026, 8, 27, tzinfo=UTC), "Q2"))

    assert repo.last_of_type(nvda.id, EventType.EARNINGS) is q2
    assert repo.previous_of_type(nvda.id, EventType.EARNINGS) is q1


def test_event_between_filters_importance(session: Session, nvda: Asset):
    repo = EventRepository(session)
    when = utcnow() - timedelta(days=1)
    minor = make_event(nvda.id, EventType.OTHER, when, "사소")
    minor.importance_score = 0.2
    major = make_event(nvda.id, EventType.EARNINGS, when, "중요")
    major.importance_score = 0.9
    repo.add(minor)
    repo.add(major)

    found = repo.between(since=utcnow() - timedelta(days=7), min_importance=0.5)
    assert [e.title for e in found] == ["중요"]


def test_event_links_sources(session: Session, nvda: Asset, sec_source: Source):
    repo = EventRepository(session)
    event = make_event(nvda.id, EventType.EARNINGS, datetime(2026, 8, 27, tzinfo=UTC), "Q2")
    event.sources.append(sec_source)
    repo.add(event)
    session.commit()

    assert repo.get(event.id).has_primary_source


# --- Article ---


def test_article_traceability_links(session: Session, nvda: Asset, sec_source: Source):
    repo = ArticleRepository(session)
    fact = FactRepository(session).add(
        make_fact(
            "NASDAQ:NVDA", "revenue", "30000", sec_source.id, datetime(2026, 8, 27, tzinfo=UTC)
        )
    )
    article = make_article("엔비디아 실적 이후 달라진 4가지", "nvda-what-changed")
    article.assets.append(nvda)
    article.facts.append(fact)
    article.sources.append(sec_source)
    repo.add(article)
    session.commit()

    loaded = repo.get(article.id)
    assert loaded.facts[0].source.source_tier is SourceTier.S  # fact → source 추적 가능
    assert repo.by_slug("nvda-what-changed") is loaded


def test_article_narrative_memory(session: Session, nvda: Asset):
    """Narrative Memory — 최근 같은 종목 글만 돌려준다. 초안은 제외."""
    repo = ArticleRepository(session)

    ready = make_article("지난번 글", "old-one")
    ready.assets.append(nvda)
    ready.status = ArticleStatus.READY
    repo.add(ready)

    draft = make_article("작성 중", "draft-one")
    draft.assets.append(nvda)
    repo.add(draft)

    stale = make_article("오래된 글", "stale-one")
    stale.assets.append(nvda)
    stale.status = ArticleStatus.PUBLISHED
    stale.generated_at = utcnow() - timedelta(days=120)
    repo.add(stale)
    session.commit()

    recent = repo.recent_for_asset(nvda.id, days=45)
    assert [a.slug for a in recent] == ["old-one"]


def test_article_daily_count_and_reject(session: Session, nvda: Asset):
    repo = ArticleRepository(session)
    a = make_article("t", "s")
    a.assets.append(nvda)
    a.status = ArticleStatus.READY
    repo.add(a)
    assert repo.published_count_today(Market.US) == 1

    repo.mark_rejected(a, RejectReason.NOT_ENOUGH_SOURCES)
    assert a.status is ArticleStatus.REJECTED
    assert a.reject_reason is RejectReason.NOT_ENOUGH_SOURCES
    assert repo.published_count_today(Market.US) == 0
    assert repo.by_status(ArticleStatus.REJECTED) == [a]


def test_article_duplicate_candidates(session: Session, nvda: Asset):
    repo = ArticleRepository(session)
    a = make_article("엔비디아 실적", "nvda-earnings")
    a.assets.append(nvda)
    repo.add(a)
    session.commit()

    from market_blog.domain import ArticleType

    assert repo.candidates_for_duplicate_check(ArticleType.WHAT_CHANGED, nvda.id) == [a]
    assert repo.candidates_for_duplicate_check(ArticleType.EARNINGS, nvda.id) == []
