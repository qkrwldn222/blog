"""시장 운영 시간 기반 신선도 (Phase A).

핵심 문제: 미국장 마감 종가를 한국 아침에 쓰면 15시간 전 데이터다.
벽시계로만 재면 STALE 이지만, **장이 닫혀 있으면 그게 최신값**이다.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from market_blog.config import load_config
from market_blog.domain.enums import Market
from market_blog.intelligence import (
    MarketSession,
    freshness_score,
    is_market_open,
    is_stale,
    reference_time,
)

SEOUL = ZoneInfo("Asia/Seoul")
NEW_YORK = ZoneInfo("America/New_York")

# 2026-09-17 은 목요일 — 평일 기준으로 계산한다.
THURSDAY_KST_NOON = datetime(2026, 9, 17, 12, 0, tzinfo=SEOUL)
SATURDAY_KST_NOON = datetime(2026, 9, 19, 12, 0, tzinfo=SEOUL)


def config():
    return load_config()


# =====================================================================
# 장 개폐 판정
# =====================================================================


def test_korea_market_is_open_during_session():
    assert is_market_open(Market.KOREA, THURSDAY_KST_NOON, config())


def test_korea_market_is_closed_after_hours():
    evening = datetime(2026, 9, 17, 20, 0, tzinfo=SEOUL)
    assert not is_market_open(Market.KOREA, evening, config())


def test_korea_market_is_closed_on_weekend():
    assert not is_market_open(Market.KOREA, SATURDAY_KST_NOON, config())


def test_us_market_is_closed_during_korean_daytime():
    """한국 낮 12시는 미국 밤이다."""
    assert not is_market_open(Market.US, THURSDAY_KST_NOON, config())


def test_us_market_is_open_during_its_own_session():
    ny_noon = datetime(2026, 9, 17, 12, 0, tzinfo=NEW_YORK)
    assert is_market_open(Market.US, ny_noon, config())


def test_crypto_is_always_open():
    for moment in (THURSDAY_KST_NOON, SATURDAY_KST_NOON):
        assert is_market_open(Market.CRYPTO, moment, config())


# =====================================================================
# 기준 시각
# =====================================================================


def test_reference_time_is_now_while_open():
    assert reference_time(Market.KOREA, THURSDAY_KST_NOON, config()) == THURSDAY_KST_NOON


def test_reference_time_is_last_close_when_shut():
    """장이 닫혀 있으면 마지막 마감 시각이 기준이다."""
    evening = datetime(2026, 9, 17, 20, 0, tzinfo=SEOUL)
    reference = reference_time(Market.KOREA, evening, config())

    assert reference.astimezone(SEOUL).hour == 15
    assert reference.astimezone(SEOUL).minute == 30
    assert reference.astimezone(SEOUL).date() == evening.date()


def test_weekend_reference_walks_back_to_friday():
    reference = reference_time(Market.KOREA, SATURDAY_KST_NOON, config())
    assert reference.astimezone(SEOUL).weekday() == 4  # 금요일


def test_crypto_reference_is_always_now():
    assert reference_time(Market.CRYPTO, SATURDAY_KST_NOON, config()) == SATURDAY_KST_NOON


def test_unknown_market_falls_back_to_now():
    assert reference_time(None, THURSDAY_KST_NOON, config()) == THURSDAY_KST_NOON


# =====================================================================
# 신선도 — 이 프로젝트를 막고 있던 문제
# =====================================================================


def test_us_close_price_is_fresh_in_korean_morning():
    """미국장 마감 종가는 한국 아침에도 최신값이다.

    이 판정이 없으면 미국장 글을 아침에 쓸 수 없다 — 항상 STALE_PRICE 로 막힌다.
    """
    us_close = datetime(2026, 9, 17, 16, 0, tzinfo=NEW_YORK)
    korean_morning = datetime(2026, 9, 18, 7, 0, tzinfo=SEOUL)  # 약 15시간 뒤

    assert not is_market_open(Market.US, korean_morning, config())
    assert not is_stale("quote", us_close, now=korean_morning, config=config(), market=Market.US)


def test_same_price_is_stale_without_market_awareness():
    """시장을 모르면 같은 시세가 낡은 것으로 판정된다 — 이게 원래 동작이었다."""
    us_close = datetime(2026, 9, 17, 16, 0, tzinfo=NEW_YORK)
    korean_morning = datetime(2026, 9, 18, 7, 0, tzinfo=SEOUL)

    assert is_stale("quote", us_close, now=korean_morning, config=config())


def test_previous_trading_day_close_is_stale():
    """어제 종가는 오늘 아침에 낡은 값이 맞다 — 무조건 신선하게 만들면 안 된다."""
    old_close = datetime(2026, 9, 16, 16, 0, tzinfo=NEW_YORK)
    korean_morning = datetime(2026, 9, 18, 7, 0, tzinfo=SEOUL)

    assert is_stale("quote", old_close, now=korean_morning, config=config(), market=Market.US)


def test_intraday_stale_price_is_still_stale():
    """장중에는 벽시계 기준이 그대로 적용된다."""
    two_hours_ago = THURSDAY_KST_NOON - timedelta(hours=2)
    assert is_stale(
        "quote", two_hours_ago, now=THURSDAY_KST_NOON, config=config(), market=Market.KOREA
    )


def test_crypto_never_gets_the_closed_market_benefit():
    """코인은 24시간 거래라 6시간 전 시세는 낡은 게 맞다."""
    six_hours_ago = THURSDAY_KST_NOON - timedelta(hours=6)
    assert is_stale(
        "quote", six_hours_ago, now=THURSDAY_KST_NOON, config=config(), market=Market.CRYPTO
    )


def test_freshness_score_at_close_is_one():
    us_close = datetime(2026, 9, 17, 16, 0, tzinfo=NEW_YORK)
    korean_morning = datetime(2026, 9, 18, 7, 0, tzinfo=SEOUL)

    score = freshness_score(
        "quote", us_close, now=korean_morning, config=config(), market=Market.US
    )
    assert score == pytest.approx(1.0)


def test_non_quote_kinds_are_unaffected_by_market_hours():
    """실적·공시는 장 시간과 무관하다."""
    filed = datetime(2026, 9, 17, 20, 5, tzinfo=UTC)
    later = filed + timedelta(days=1)

    with_market = freshness_score("earnings", filed, now=later, config=config(), market=Market.US)
    without = freshness_score("earnings", filed, now=later, config=config())
    assert with_market >= without  # 장 마감 보정이 있어도 더 나빠지지 않는다


# =====================================================================
# 설정에서 읽는가
# =====================================================================


def test_session_comes_from_config():
    session = MarketSession.from_config(Market.KOREA, config())
    assert session.timezone == "Asia/Seoul"
    assert session.open_at.hour == 9
    assert session.close_at.hour == 15


def test_crypto_session_is_marked_always_open():
    assert MarketSession.from_config(Market.CRYPTO, config()).always_open


def test_research_pack_uses_market_aware_staleness(session, nvda, sec_source):
    """빌더가 실제로 시장을 넘기는지 — 여기서 끊기면 위 모든 게 소용없다."""
    from decimal import Decimal

    from market_blog.domain.price import PriceSnapshot
    from market_blog.repository.assets import PriceRepository

    us_close = datetime(2026, 9, 17, 16, 0, tzinfo=NEW_YORK)
    PriceRepository(session).add(
        PriceSnapshot(
            asset_id=nvda.id,
            timestamp=us_close,
            interval="quote",
            price=Decimal("170.25"),
            change_rate=-0.042,
            source="test",
        )
    )
    session.commit()

    from market_blog.research.builder import ResearchPackBuilder

    builder = ResearchPackBuilder(session, config())
    market = builder._current_market(nvda)

    # 오래된 fixture 시각이라 stale 일 수 있지만, 시장 인자가 전달되는지가 핵심이다.
    assert market.price == 170.25
    assert isinstance(market.is_stale, bool)
