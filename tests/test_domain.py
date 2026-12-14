"""도메인 모델 — 설계상 지켜야 할 불변식 검증."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from market_blog.domain import (
    Article,
    ArticleType,
    Asset,
    Event,
    EventType,
    Market,
    NaiveDatetimeError,
    PriceSnapshot,
    SourceTier,
)
from tests.conftest import make_article, make_fact, make_price

SEOUL = ZoneInfo("Asia/Seoul")


def test_naive_datetime_is_rejected_by_column_type():
    """미국장/한국장 시각 혼동을 막기 위해 naive datetime 은 저장을 거부한다."""
    from market_blog.domain.base import TZDateTime

    with pytest.raises(NaiveDatetimeError):
        TZDateTime().process_bind_param(datetime(2026, 9, 17, 13, 0), None)


def test_naive_datetime_is_rejected_on_insert(session: Session, nvda: Asset):
    """ORM 경로에서도 막힌다 (SQLAlchemy 가 StatementError 로 감싼다)."""
    from sqlalchemy.exc import StatementError

    session.add(
        PriceSnapshot(
            asset_id=nvda.id,
            timestamp=datetime(2026, 9, 17, 13, 0),  # tzinfo 없음
            price=Decimal("100"),
            source="fixture",
        )
    )
    with pytest.raises(StatementError) as excinfo:
        session.flush()
    assert isinstance(excinfo.value.orig, NaiveDatetimeError)


def test_datetime_roundtrip_is_utc_aware(session: Session, nvda: Asset):
    """한국 시간으로 넣어도 UTC tz-aware 로 돌아오고, 순간은 같아야 한다."""
    seoul_time = datetime(2026, 9, 17, 22, 0, tzinfo=SEOUL)
    snap = make_price(nvda.id, seoul_time, "170.25")
    session.add(snap)
    session.commit()
    session.expire_all()

    loaded = session.get(PriceSnapshot, snap.id)
    assert loaded.timestamp.tzinfo is UTC
    assert loaded.timestamp == seoul_time
    assert loaded.timestamp.hour == 13  # 22:00 KST == 13:00 UTC


def test_decimal_precision_is_preserved(session: Session, nvda: Asset):
    """금융 수치가 float 로 뭉개지면 안 된다."""
    exact = Decimal("123456789.123456789")
    snap = make_price(nvda.id, datetime(2026, 9, 17, tzinfo=UTC), str(exact))
    session.add(snap)
    session.commit()
    session.expire_all()

    loaded = session.get(PriceSnapshot, snap.id)
    assert loaded.price == exact
    assert isinstance(loaded.price, Decimal)


def test_source_tier_ordering():
    assert SourceTier.S.at_least(SourceTier.B)
    assert not SourceTier.C.at_least(SourceTier.A)
    assert SourceTier.S.rank < SourceTier.D.rank
    # 문자열 대소 비교로는 S > B 가 되어 뒤집힌다. rank 를 써야 하는 이유.
    assert "S" > "B"


def test_tier_d_cannot_back_facts(sec_source):
    from market_blog.domain import Source

    assert sec_source.usable_for_facts
    assert sec_source.is_primary
    untrusted = Source(
        id="src_x", url="x", publisher="anon", title="t", source_tier=SourceTier.D, hash="h"
    )
    assert not untrusted.usable_for_facts


def test_event_dedup_key_is_stable():
    when = datetime(2026, 8, 27, 20, 5, tzinfo=UTC)
    a = Event.make_dedup_key("NASDAQ:NVDA", EventType.EARNINGS, when, "FY27 Q2 Results")
    b = Event.make_dedup_key("NASDAQ:NVDA", EventType.EARNINGS, when, "  fy27 q2 results  ")
    assert a == b
    c = Event.make_dedup_key("NASDAQ:NVDA", EventType.GUIDANCE, when, "FY27 Q2 Results")
    assert a != c


def test_fact_conflict_detection(sec_source):
    when = datetime(2026, 8, 27, tzinfo=UTC)
    f1 = make_fact("NASDAQ:NVDA", "revenue", "30000", sec_source.id, when, "2026-Q2")
    f2 = make_fact("NASDAQ:NVDA", "revenue", "31000", sec_source.id, when, "2026-Q2")
    f3 = make_fact("NASDAQ:NVDA", "revenue", "31000", sec_source.id, when, "2026-Q1")

    assert f1.conflicts_with(f2)  # 같은 기간, 다른 값 → 충돌
    assert not f1.conflicts_with(f3)  # 기간이 다르면 충돌 아님


def test_asset_id_helpers():
    assert Asset.make_id("krx", "005930") == "KRX:005930"


def test_article_filename_format(session: Session, nvda: Asset):
    article = make_article("엔비디아 실적 이후 달라진 4가지", "nvda-earnings-what-changed")
    article.assets.append(nvda)
    article.generated_at = datetime(2026, 9, 17, 3, 30, tzinfo=UTC)
    session.add(article)
    session.flush()

    assert article.filename() == "2026-09-17_us_nvda_what-changed_nvda-earnings-what-changed.md"


def test_article_filename_without_asset():
    article = make_article("오늘 미국증시 정리", "us-daily", ArticleType.DAILY_MARKET)
    article.generated_at = datetime(2026, 9, 17, tzinfo=UTC)
    assert article.filename().startswith("2026-09-17_us_market_daily-market_")


def test_article_filename_uses_publication_date_not_data_date():
    """미국장 금요일 종가로 월요일에 쓴 글이 금요일 파일이 되면 안 된다.

    주말·휴장일에는 data_as_of 가 며칠 전이다.
    """
    article = make_article("엔비디아 실적", "nvda-earnings")
    article.generated_at = datetime(2026, 9, 21, tzinfo=UTC)  # 월요일 발행
    article.data_as_of = datetime(2026, 9, 18, 20, 0, tzinfo=UTC)  # 금요일 종가

    assert article.filename().startswith("2026-09-21_")


def test_article_defaults_to_discovered(session: Session):
    article = make_article("t", "s")
    session.add(article)
    session.flush()
    assert article.status.value == "DISCOVERED"
    assert article.market is Market.US
    assert isinstance(article, Article)
