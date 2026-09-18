"""공용 픽스처. 모든 DB 테스트는 인메모리 SQLite 에서 돈다."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from market_blog.domain import (
    Article,
    ArticleType,
    Asset,
    AssetType,
    Base,
    Event,
    EventType,
    Fact,
    Market,
    PriceSnapshot,
    Source,
    SourceTier,
    new_id,
)
from market_blog.repository.sources import content_hash


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as s:
        yield s
    engine.dispose()


@pytest.fixture
def nvda(session: Session) -> Asset:
    asset = Asset(
        id="NASDAQ:NVDA",
        symbol="NVDA",
        name="NVIDIA",
        market=Market.US,
        asset_type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
        provider_codes={"sec_cik": "0001045810"},
        is_watchlist=True,
    )
    session.add(asset)
    session.flush()
    return asset


@pytest.fixture
def sec_source(session: Session) -> Source:
    url = "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000123/nvda-10q.htm"
    title = "NVIDIA 10-Q"
    source = Source(
        id=new_id("src"),
        url=url,
        publisher="SEC EDGAR",
        title=title,
        source_tier=SourceTier.S,
        published_at=datetime(2026, 8, 27, 20, 5, tzinfo=UTC),
        hash=content_hash(url, title),
    )
    session.add(source)
    session.flush()
    return source


def make_event(asset_id: str, event_type: EventType, when: datetime, title: str) -> Event:
    return Event(
        id=new_id("evt"),
        asset_id=asset_id,
        type=event_type,
        title=title,
        event_at=when,
        dedup_key=Event.make_dedup_key(asset_id, event_type, when, title),
    )


def make_fact(
    subject: str,
    predicate: str,
    value: str,
    source_id: str,
    when: datetime,
    period_label: str | None = None,
    unit: str | None = "USD",
) -> Fact:
    return Fact(
        id=new_id("fact"),
        subject=subject,
        predicate=predicate,
        value=value,
        value_num=float(value) if value.replace(".", "", 1).isdigit() else None,
        unit=unit,
        effective_at=when,
        period_label=period_label,
        source_id=source_id,
    )


def make_price(
    asset_id: str, when: datetime, price: str, change_rate: float | None = None
) -> PriceSnapshot:
    return PriceSnapshot(
        asset_id=asset_id,
        timestamp=when,
        price=Decimal(price),
        change_rate=change_rate,
        source="fixture",
    )


def make_article(
    title: str, slug: str, article_type: ArticleType = ArticleType.WHAT_CHANGED
) -> Article:
    return Article(
        id=new_id("art"),
        article_type=article_type,
        market=Market.US,
        title=title,
        slug=slug,
    )
