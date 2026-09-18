"""Market Scanner + Event Detector (Step 6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from market_blog.collectors import MarketScanner, sync_watchlist
from market_blog.config import load_config
from market_blog.domain.enums import EventType, Market, SourceTier
from market_blog.intelligence import (
    STALE_THRESHOLD,
    Threshold,
    classify_disclosure_title,
    detect_disclosure_event,
    detect_price_events,
    freshness_score,
    is_stale,
)
from market_blog.providers import CandleDTO, DisclosureDTO, FixtureProvider, QuoteDTO
from market_blog.providers.base import Capability, MarketPriceProvider
from market_blog.providers.errors import AssetNotSupportedError, ProviderUnavailableError
from market_blog.providers.registry import ProviderRegistry
from market_blog.repository.assets import PriceRepository
from market_blog.repository.events import EventRepository
from market_blog.repository.sources import SourceRepository

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "provider"
NOW = datetime(2026, 9, 17, 0, 0, tzinfo=UTC)


def quote(price: str, previous: str | None = None, volume: int | None = None) -> QuoteDTO:
    return QuoteDTO(
        provider="test",
        source_tier=SourceTier.S,
        source_url="https://example.invalid/q",
        asset_id="NASDAQ:NVDA",
        timestamp=NOW,
        currency="USD",
        price=Decimal(price),
        previous_close=Decimal(previous) if previous else None,
        volume=volume,
    )


def candles(closes: list[str], volume: int = 100) -> list[CandleDTO]:
    start = NOW - timedelta(days=len(closes))
    return [
        CandleDTO(
            provider="test",
            asset_id="NASDAQ:NVDA",
            interval="1d",
            timestamp=start + timedelta(days=i),
            open=Decimal(close),
            high=Decimal(close),
            low=Decimal(close),
            close=Decimal(close),
            volume=volume,
        )
        for i, close in enumerate(closes)
    ]


# =====================================================================
# Freshness
# =====================================================================


def test_freshness_decays_by_half_life():
    """현재가의 half-life 는 30분 — 30분 지나면 0.5."""
    assert freshness_score("quote", NOW, now=NOW) == 1.0
    assert freshness_score("quote", NOW - timedelta(minutes=30), now=NOW) == pytest.approx(0.5)
    assert freshness_score("quote", NOW - timedelta(minutes=60), now=NOW) == pytest.approx(0.25)


def test_freshness_differs_by_data_kind():
    """같은 하루가 지나도 현재가는 죽고 실적은 멀쩡하다."""
    day_ago = NOW - timedelta(days=1)
    assert freshness_score("quote", day_ago, now=NOW) < 0.001
    assert freshness_score("earnings", day_ago, now=NOW) > 0.9


def test_stale_price_detection():
    assert is_stale("quote", NOW - timedelta(hours=2), now=NOW)
    assert not is_stale("quote", NOW - timedelta(minutes=10), now=NOW)
    assert freshness_score("quote", NOW - timedelta(hours=2), now=NOW) < STALE_THRESHOLD


def test_future_timestamp_is_not_penalized():
    """시계 오차로 미래 시각이 들어와도 0 점을 주지 않는다."""
    assert freshness_score("quote", NOW + timedelta(minutes=5), now=NOW) == 1.0


# =====================================================================
# Event Detector — 가격
# =====================================================================

THRESHOLD = Threshold(abs_daily_return=0.04, volume_ratio_20d=2.0)


def test_price_move_below_threshold_is_not_an_event():
    """평범한 움직임은 사건이 아니다. 억지로 글감을 만들지 않는다."""
    events = detect_price_events(
        "NASDAQ:NVDA", quote("101", "100"), candles(["100"] * 20), THRESHOLD
    )
    assert events == []


def test_price_move_above_threshold_creates_event():
    events = detect_price_events(
        "NASDAQ:NVDA", quote("94", "100"), candles(["100"] * 20), THRESHOLD
    )
    assert len(events) == 1
    event = events[0]
    assert event.type is EventType.PRICE_MOVE
    assert "급락" in event.title
    assert event.metrics["change_rate"] == pytest.approx(-0.06)
    assert event.confidence == 1.0  # 시세는 관측값


def test_price_move_importance_scales_with_magnitude():
    """임계값에서 0.5, 두 배면 1.0."""
    at_threshold = detect_price_events(
        "NASDAQ:NVDA", quote("104", "100"), candles(["100"] * 20), THRESHOLD
    )[0]
    double = detect_price_events(
        "NASDAQ:NVDA", quote("108", "100"), candles(["100"] * 20), THRESHOLD
    )[0]
    assert at_threshold.importance == pytest.approx(0.5)
    assert double.importance == pytest.approx(1.0)
    assert double.importance > at_threshold.importance


def test_price_move_importance_is_capped():
    huge = detect_price_events("NASDAQ:NVDA", quote("50", "100"), candles(["100"] * 20), THRESHOLD)[
        0
    ]
    assert huge.importance == 1.0


def test_z_score_uses_recent_volatility():
    """조용하던 종목의 -6% 는 평소 출렁이던 종목의 -6% 보다 특이하다."""
    calm = candles([str(100 + (i % 2)) for i in range(20)])  # ±1% 수준
    event = detect_price_events("NASDAQ:NVDA", quote("94", "100"), calm, THRESHOLD)[0]
    assert event.metrics["return_z_score"] < -3


def test_z_score_omitted_when_history_too_short():
    """표본이 적으면 z-score 를 지어내지 않는다."""
    event = detect_price_events("NASDAQ:NVDA", quote("94", "100"), candles(["100"] * 3), THRESHOLD)[
        0
    ]
    assert "return_z_score" not in event.metrics


def test_volume_spike_detected():
    events = detect_price_events(
        "NASDAQ:NVDA", quote("100", "100", volume=500), candles(["100"] * 20, volume=100), THRESHOLD
    )
    assert [e.type for e in events] == [EventType.VOLUME_SPIKE]
    assert events[0].metrics["volume_ratio"] == pytest.approx(5.0)


def test_volume_spike_needs_enough_samples():
    """거래량 표본이 부족하면 판정하지 않는다."""
    events = detect_price_events(
        "NASDAQ:NVDA", quote("100", "100", volume=500), candles(["100"] * 3, volume=100), THRESHOLD
    )
    assert events == []


def test_price_and_volume_events_are_independent():
    events = detect_price_events(
        "NASDAQ:NVDA", quote("94", "100", volume=500), candles(["100"] * 20, volume=100), THRESHOLD
    )
    assert {e.type for e in events} == {EventType.PRICE_MOVE, EventType.VOLUME_SPIKE}


def test_threshold_comes_from_market_config():
    """시장마다 민감도가 다르다 — 코인은 주식보다 둔감하게 설정한다."""
    cfg = load_config().markets["markets"]
    us = Threshold.from_config(cfg["us"])
    crypto = Threshold.from_config(cfg["crypto"])
    assert crypto.abs_daily_return > us.abs_daily_return


def test_change_rate_computed_when_provider_omits_it():
    event = detect_price_events(
        "NASDAQ:NVDA", quote("90", "100"), candles(["100"] * 20), THRESHOLD
    )[0]
    assert event.metrics["change_rate"] == pytest.approx(-0.10)


# =====================================================================
# Event Detector — 공시
# =====================================================================


def disclosure(doc_type: str, title: str) -> DisclosureDTO:
    return DisclosureDTO(
        provider="dart",
        source_tier=SourceTier.S,
        source_url="https://dart.fss.or.kr/x",
        asset_id="KRX:005930",
        entity_name="삼성전자",
        disclosure_id="1",
        doc_type=doc_type,
        title=title,
        filed_at=NOW,
    )


def test_disclosure_becomes_event_with_high_confidence():
    event = detect_disclosure_event(disclosure("10-Q", "Quarterly report"))
    assert event.type is EventType.EARNINGS
    assert event.confidence == 1.0  # 1차 출처
    assert event.importance >= 0.8  # 실적은 콘텐츠 가치가 높다


def test_disclosure_title_refines_event_type():
    """DART 보고서명은 자유 서식이라 제목으로 유형을 다시 판정한다."""
    assert (
        classify_disclosure_title("주요사항보고서(자기주식취득결정)", EventType.DISCLOSURE)
        is EventType.BUYBACK
    )
    assert (
        classify_disclosure_title("단일판매ㆍ공급계약 체결", EventType.DISCLOSURE)
        is EventType.CONTRACT
    )
    assert classify_disclosure_title("반기보고서 (2026.06)", EventType.DISCLOSURE) is (
        EventType.EARNINGS
    )


def test_unknown_title_keeps_fallback_type():
    assert classify_disclosure_title("기타경영사항", EventType.DISCLOSURE) is EventType.DISCLOSURE


def test_earnings_outranks_generic_disclosure():
    earnings = detect_disclosure_event(disclosure("10-Q", "Quarterly report"))
    generic = detect_disclosure_event(disclosure("8-K", "Other events"))
    assert earnings.importance > generic.importance


# =====================================================================
# Scanner 통합
# =====================================================================


class StubPriceProvider(MarketPriceProvider):
    """자산별 응답을 지정할 수 있는 시세 Provider."""

    capabilities = frozenset({Capability.QUOTE, Capability.CANDLES})
    default_tier = SourceTier.S

    def __init__(self, quotes: dict[str, QuoteDTO], history: list[CandleDTO] | None = None) -> None:
        self.name = "stub"
        self._quotes = quotes
        self._history = history or []

    def quote(self, asset_id: str) -> QuoteDTO:
        if asset_id not in self._quotes:
            raise AssetNotSupportedError(self.name, f"미지원: {asset_id}")
        return self._quotes[asset_id]

    def candles(self, asset_id, interval="1d", start=None, end=None):  # noqa: ANN001
        return [c.model_copy(update={"asset_id": asset_id}) for c in self._history]


def moving_quote(asset_id: str, change: float) -> QuoteDTO:
    return QuoteDTO(
        provider="stub",
        source_tier=SourceTier.S,
        source_url="https://example.invalid/q",
        asset_id=asset_id,
        timestamp=NOW,
        currency="USD",
        price=Decimal(str(100 * (1 + change))),
        previous_close=Decimal("100"),
        volume=100,
    )


@pytest.fixture
def scanner_session(session: Session):
    sync_watchlist(session, load_config())
    return session


def test_sync_watchlist_creates_assets_with_codes(session: Session):
    assets = sync_watchlist(session, load_config())
    by_id = {a.id: a for a in assets}

    assert by_id["KRX:005930"].provider_codes == {"dart": "00126380"}
    assert by_id["NASDAQ:NVDA"].provider_codes == {"sec_cik": "1045810"}
    assert by_id["NASDAQ:NVDA"].market is Market.US
    assert all(a.is_watchlist for a in assets)


def test_sync_watchlist_is_idempotent(session: Session):
    sync_watchlist(session, load_config())
    first = len(sync_watchlist(session, load_config()))
    assert len(sync_watchlist(session, load_config())) == first


def test_scan_persists_prices_and_events(scanner_session: Session):
    provider = StubPriceProvider(
        {"NASDAQ:NVDA": moving_quote("NASDAQ:NVDA", -0.08)}, candles(["100"] * 20)
    )
    report = MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("us")

    assert report.quotes_collected == 1
    assert report.events_created == 1

    events = EventRepository(scanner_session).ledger("NASDAQ:NVDA")
    assert events[0].type is EventType.PRICE_MOVE
    assert events[0].metrics["change_rate"] == pytest.approx(-0.08)
    assert PriceRepository(scanner_session).latest("NASDAQ:NVDA", interval="quote") is not None


def test_scan_links_event_to_source(scanner_session: Session):
    """모든 이벤트는 출처를 갖는다 — source traceability."""
    provider = StubPriceProvider(
        {"NASDAQ:NVDA": moving_quote("NASDAQ:NVDA", -0.08)}, candles(["100"] * 20)
    )
    MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("us")

    event = EventRepository(scanner_session).ledger("NASDAQ:NVDA")[0]
    assert event.sources
    assert event.has_primary_source


def test_scan_is_idempotent_for_same_event(scanner_session: Session):
    """같은 스캔을 두 번 돌려도 이벤트가 중복 생성되지 않는다."""
    provider = StubPriceProvider(
        {"NASDAQ:NVDA": moving_quote("NASDAQ:NVDA", -0.08)}, candles(["100"] * 20)
    )
    registry = ProviderRegistry([provider])
    config = load_config()

    first = MarketScanner(scanner_session, registry, config).scan("us")
    second = MarketScanner(scanner_session, registry, config).scan("us")

    assert first.events_created == 1
    assert second.events_created == 0
    assert second.events_duplicate == 1
    assert EventRepository(scanner_session).count() == 1


def test_scan_does_not_duplicate_candles(scanner_session: Session):
    provider = StubPriceProvider(
        {"NASDAQ:NVDA": moving_quote("NASDAQ:NVDA", 0.0)}, candles(["100"] * 20)
    )
    registry = ProviderRegistry([provider])
    config = load_config()

    first = MarketScanner(scanner_session, registry, config).scan("us")
    second = MarketScanner(scanner_session, registry, config).scan("us")

    assert first.candles_collected == 20
    assert second.candles_collected == 0  # 같은 봉을 다시 저장하지 않는다


def test_scan_skips_unsupported_assets_without_failing(scanner_session: Session):
    """한 종목이 실패해도 스캔 전체가 멈추지 않는다."""
    provider = StubPriceProvider(
        {"NASDAQ:NVDA": moving_quote("NASDAQ:NVDA", -0.08)}, candles(["100"] * 20)
    )
    report = MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("all")

    assert report.quotes_collected == 1  # NVDA 만 성공
    assert report.events_created == 1
    assert any("TSLA" in line for line in report.skipped)
    assert any("CRYPTO:BTC" in line for line in report.skipped)


def test_scan_records_provider_failure_reason(scanner_session: Session):
    class BrokenProvider(StubPriceProvider):
        def quote(self, asset_id: str) -> QuoteDTO:
            raise ProviderUnavailableError("stub", "HTTP 503")

    report = MarketScanner(
        scanner_session, ProviderRegistry([BrokenProvider({})]), load_config()
    ).scan("us")

    assert report.quotes_collected == 0
    assert report.events_created == 0
    assert any("HTTP 503" in line for line in report.skipped)


def test_scan_without_any_provider_is_safe(scanner_session: Session):
    """Provider 가 없으면 조용히 아무것도 수집하지 않는다 — 추정값을 만들지 않는다."""
    report = MarketScanner(scanner_session, ProviderRegistry(), load_config()).scan("us")
    assert report.quotes_collected == 0
    assert report.events_created == 0
    assert len(report.skipped) == 2  # US watchlist 2종목


def test_scan_filters_by_market(scanner_session: Session):
    provider = StubPriceProvider({}, [])
    report = MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan(
        "crypto"
    )
    assert report.assets_scanned == 3  # BTC, ETH, SOL


def test_scan_unknown_market_scans_nothing(scanner_session: Session):
    report = MarketScanner(scanner_session, ProviderRegistry(), load_config()).scan("mars")
    assert report.assets_scanned == 0


def test_scan_with_fixture_provider_end_to_end(scanner_session: Session):
    """FixtureProvider 만으로 전체 스캔이 돈다 — API 키 없이 개발 가능."""
    registry = ProviderRegistry([FixtureProvider(FIXTURE_ROOT)])
    # fixture 공시는 몇 주 전 날짜라 기본 lookback(7일) 밖이다.
    report = MarketScanner(
        scanner_session, registry, load_config(), disclosure_lookback_days=90
    ).scan("all")

    assert report.quotes_collected >= 1
    assert report.disclosures_collected >= 1

    sources = SourceRepository(scanner_session).list()
    assert all(s.source_tier is SourceTier.S for s in sources)


def test_scan_report_summary_is_printable():
    from market_blog.collectors import ScanReport

    report = ScanReport(assets_scanned=3, quotes_collected=2, events_created=1)
    lines = report.summary_lines()
    assert any("3 assets" in line for line in lines)
    assert any("1 new events" in line for line in lines)
