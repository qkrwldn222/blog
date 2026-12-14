"""Market Scanner + Event Detector (Step 6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from market_blog.collectors import MarketScanner, sync_watchlist
from market_blog.collectors.scanner import FINANCIALS_MAX_AGE_DAYS
from market_blog.config import load_config
from market_blog.domain.enums import EventType, Market, SourceKind, SourceTier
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
from market_blog.providers.base import (
    Capability,
    FinancialsProvider,
    MacroProvider,
    MarketPriceProvider,
)
from market_blog.providers.dto import FinancialFactDTO, MacroPointDTO
from market_blog.providers.errors import AssetNotSupportedError, ProviderUnavailableError
from market_blog.providers.registry import ProviderRegistry
from market_blog.repository.assets import PriceRepository
from market_blog.repository.events import EventRepository
from market_blog.repository.sources import FactRepository, SourceRepository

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
    assert by_id["NASDAQ:NVDA"].provider_codes == {
        "sec_cik": "1045810",
        "kis_exchange": "NAS",
    }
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
    # 시세·공시는 1차 출처다. **뉴스는 매체별 등급이라 여기 섞이면 안 된다** —
    # Provider 기본 등급으로 뭉뚱그리면 개인 블로그가 거래소와 같은 취급을 받는다.
    observed = [s for s in sources if s.kind is not SourceKind.NEWS]
    assert observed
    assert all(s.source_tier is SourceTier.S for s in observed)

    news = [s for s in sources if s.kind is SourceKind.NEWS]
    assert all(s.subject_id for s in news)  # 뉴스는 자산에 붙어 있어야 찾을 수 있다


def test_scan_report_summary_is_printable():
    from market_blog.collectors import ScanReport

    report = ScanReport(assets_scanned=3, quotes_collected=2, events_created=1)
    lines = report.summary_lines()
    assert any("3 assets" in line for line in lines)
    assert any("1 new events" in line for line in lines)


# =====================================================================
# 재무 수집 연결
# =====================================================================


class StubFinancialsProvider(FinancialsProvider):
    """호출 여부와 횟수를 기록하는 재무 Provider."""

    capabilities = frozenset({Capability.FINANCIALS})
    default_tier = SourceTier.S

    def __init__(self) -> None:
        self.name = "stub-fin"
        self.calls: list[str] = []

    def financials(self, asset_id: str, periods: int = 8) -> list[FinancialFactDTO]:
        self.calls.append(asset_id)
        return [
            FinancialFactDTO(
                provider=self.name,
                source_tier=SourceTier.S,
                source_url="https://example.invalid/10q",
                subject=asset_id,
                predicate="revenue",
                value="46700000000",
                value_num=46700000000.0,
                unit="USD",
                period_label="2026-Q2",
                effective_at=NOW,
                fiscal_period_end=NOW,
            )
        ]


def test_scan_collects_financials_for_watched_assets(scanner_session: Session):
    """재무를 적재하지 않으면 실적 글에 수치가 하나도 실리지 않는다.

    이 연결이 빠져 있어도 스캔은 성공으로 보이기 때문에 테스트로 못 박는다.
    """
    provider = StubFinancialsProvider()
    report = MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("us")

    assert report.financial_facts_collected > 0
    assert "NASDAQ:NVDA" in provider.calls

    facts = FactRepository(scanner_session).for_subject("NASDAQ:NVDA", "revenue")
    assert [f.value_num for f in facts] == [46700000000.0]


def test_scan_does_not_refetch_fresh_financials(scanner_session: Session):
    """XBRL 응답은 크고 분기마다만 바뀐다 — 매 회차 다시 받지 않는다."""
    provider = StubFinancialsProvider()
    registry = ProviderRegistry([provider])

    MarketScanner(scanner_session, registry, load_config()).scan("us")
    first = len(provider.calls)
    MarketScanner(scanner_session, registry, load_config()).scan("us")

    assert len(provider.calls) == first


def test_scan_refetches_when_stored_financials_are_stale(scanner_session: Session):
    """공시 조회 구간(7일)보다 오래된 실적은 이벤트로 트리거되지 않는다.

    낡은 재무를 그대로 두면 지난 분기 수치로 글을 쓰게 된다.
    """
    provider = StubFinancialsProvider()
    registry = ProviderRegistry([provider])

    MarketScanner(scanner_session, registry, load_config()).scan("us")
    first = len(provider.calls)

    for fact in FactRepository(scanner_session).for_subject("NASDAQ:NVDA"):
        fact.effective_at = NOW - timedelta(days=FINANCIALS_MAX_AGE_DAYS + 1)
    scanner_session.flush()

    MarketScanner(scanner_session, registry, load_config()).scan("us")
    assert len(provider.calls) > first


class StubMacroProvider(MacroProvider):
    """요청된 시리즈를 기록하는 거시 Provider."""

    capabilities = frozenset({Capability.MACRO})
    default_tier = SourceTier.S

    def __init__(self) -> None:
        self.name = "stub-macro"
        self.requested: list[str] = []

    def series(self, series_id: str, since=None, until=None) -> list[MacroPointDTO]:  # noqa: ANN001
        self.requested.append(series_id)
        return [
            MacroPointDTO(
                provider=self.name,
                source_tier=SourceTier.S,
                source_url="https://example.invalid/fred",
                series_id=series_id,
                title=series_id,
                value=4.94,
                unit="percent",
                observed_at=NOW,
            )
        ]


def test_scan_collects_macro_series(scanner_session: Session):
    """이게 없으면 FRED 키를 넣어도 macro_context 가 영원히 비어 있다."""
    provider = StubMacroProvider()
    report = MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("us")

    assert report.macro_facts_collected > 0
    assert "DGS10" in provider.requested


def test_scan_requests_each_macro_series_once(scanner_session: Session):
    """거시지표는 종목이 아니라 시장 단위다 — 종목 수만큼 호출하면 안 된다."""
    provider = StubMacroProvider()
    MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("us")

    assert len(provider.requested) == len(set(provider.requested))


def test_scan_does_not_request_other_markets_series(scanner_session: Session):
    """korea 만 스캔하면서 미국 전용 시리즈까지 받지 않는다."""
    provider = StubMacroProvider()
    MarketScanner(scanner_session, ProviderRegistry([provider]), load_config()).scan("korea")

    assert "DEXKOUS" in provider.requested
    assert "UNRATE" not in provider.requested


# =====================================================================
# 고점 돌파 탐지
# =====================================================================


def level_candles(highs: list[float]) -> list[CandleDTO]:
    """가장 오래된 것부터. 하루 간격."""
    start = NOW - timedelta(days=len(highs))
    return [
        CandleDTO(
            provider="stub",
            source_tier=SourceTier.S,
            source_url="https://example.invalid/c",
            asset_id="CRYPTO:BTC",
            interval="1d",
            timestamp=start + timedelta(days=index),
            open=Decimal(str(value)),
            high=Decimal(str(value)),
            low=Decimal(str(value * 0.98)),
            close=Decimal(str(value)),
        )
        for index, value in enumerate(highs)
    ]


def level_quote(price: float) -> QuoteDTO:
    return QuoteDTO(
        provider="stub",
        source_tier=SourceTier.S,
        source_url="https://example.invalid/q",
        asset_id="CRYPTO:BTC",
        timestamp=NOW,
        currency="KRW",
        price=Decimal(str(price)),
        previous_close=Decimal(str(price)),  # 등락률 0 — 급등락으로는 안 잡힌다
    )


def test_slow_grind_to_a_new_high_is_an_event():
    """**급등락이 없어도 글감이다.**

    천천히 올라 고점을 경신하면 일일 등락률 임계값에는 걸리지 않지만
    독자에게는 분명한 사건이다.
    """
    candles = level_candles([100.0] * 100 + [120.0] + [110.0] * 99)
    events = detect_price_events("CRYPTO:BTC", level_quote(125.0), candles, Threshold())

    assert [e.type for e in events] == [EventType.PRICE_MOVE]
    assert "최고가" in events[0].title
    assert events[0].metrics["period_high"] == 120.0


def test_new_high_needs_enough_history():
    """43일치 "최고가" 는 의미가 없다."""
    candles = level_candles([100.0] * 40)
    assert detect_price_events("CRYPTO:BTC", level_quote(125.0), candles, Threshold()) == []


def test_consecutive_highs_are_not_repeated_events():
    """상승장에서는 매일이 최고가다 — 그대로 두면 매일 사건이 된다."""
    candles = level_candles([100.0] * 195 + [118.0, 119.0, 120.0, 121.0, 122.0])
    assert detect_price_events("CRYPTO:BTC", level_quote(123.0), candles, Threshold()) == []


def test_price_below_the_high_is_not_a_breakout():
    candles = level_candles([100.0] * 100 + [120.0] + [110.0] * 99)
    assert detect_price_events("CRYPTO:BTC", level_quote(119.0), candles, Threshold()) == []


def test_todays_bar_is_excluded_from_the_previous_high():
    """오늘 봉을 포함하면 '직전 고점' 이 오늘이 되어 돌파가 영원히 탐지되지 않는다."""
    candles = level_candles([100.0] * 100 + [120.0] + [110.0] * 98)
    # 마지막 봉(오늘)이 신고가인 상황
    candles.append(
        CandleDTO(
            provider="stub",
            source_tier=SourceTier.S,
            source_url="https://example.invalid/c",
            asset_id="CRYPTO:BTC",
            interval="1d",
            timestamp=NOW,
            open=Decimal("124"),
            high=Decimal("125"),
            low=Decimal("123"),
            close=Decimal("125"),
        )
    )
    events = detect_price_events("CRYPTO:BTC", level_quote(125.0), candles, Threshold())

    assert [e.type for e in events] == [EventType.PRICE_MOVE]
