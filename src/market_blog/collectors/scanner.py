"""Market Scanner — 파이프라인의 첫 단계.

    watchlist 동기화 → 시세/캔들 수집 → 공시 수집 → 이벤트 탐지 → 저장

설계 원칙 두 가지를 지킨다.
1. Provider 가 없거나 실패해도 스캔 전체를 중단하지 않는다. 건너뛴 이유를 기록한다.
2. 억지로 데이터를 만들지 않는다 — 수집 실패는 빈 결과이지 추정값이 아니다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from market_blog.collectors.assets import MARKET_KEYS, sync_watchlist
from market_blog.collectors.persistence import (
    candle_to_snapshot,
    detected_to_event,
    quote_to_snapshot,
)
from market_blog.config import AppConfig, get_config
from market_blog.domain.asset import Asset
from market_blog.domain.base import utcnow
from market_blog.domain.enums import EventType, Market
from market_blog.intelligence.event_detector import (
    DetectedEvent,
    Threshold,
    classify_disclosure_title,
    detect_disclosure_event,
    detect_price_events,
)
from market_blog.providers.base import Capability, DisclosureProvider, MarketPriceProvider
from market_blog.providers.errors import ProviderError
from market_blog.providers.registry import ProviderRegistry
from market_blog.repository.assets import PriceRepository
from market_blog.repository.events import EventRepository
from market_blog.repository.sources import FactRepository

logger = logging.getLogger(__name__)

# 이벤트 탐지에 쓸 과거 캔들 구간.
# **초기 1회는 길게 받아 두는 편이 낫다** — 고점 판정(제목 후킹)과 z-score 는
# 표본이 쌓여야 동작한다. Upbit 은 한 번에 200봉까지 준다.
HISTORY_DAYS = 40
# 공시 조회 기본 구간
DISCLOSURE_LOOKBACK_DAYS = 7
# 뉴스 조회 구간과 종목당 상한. 많이 쌓아도 글에 쓰는 것은 몇 건뿐이다.
NEWS_LOOKBACK_DAYS = 30
NEWS_LIMIT = 60
# 보유 재무가 이보다 낡으면 다시 받는다 (분기 보고 주기 + 여유)
FINANCIALS_MAX_AGE_DAYS = 100


@dataclass
class ScanReport:
    """스캔 결과 요약. CLI 가 그대로 출력한다."""

    assets_scanned: int = 0
    quotes_collected: int = 0
    candles_collected: int = 0
    disclosures_collected: int = 0
    financial_facts_collected: int = 0
    macro_facts_collected: int = 0
    news_collected: int = 0
    events_created: int = 0
    events_duplicate: int = 0
    skipped: list[str] = field(default_factory=list)

    def skip(self, asset_id: str, what: str, reason: str) -> None:
        self.skipped.append(f"{asset_id} / {what}: {reason}")

    def summary_lines(self) -> list[str]:
        return [
            f"{self.assets_scanned} assets scanned",
            f"{self.quotes_collected} quotes, {self.candles_collected} candles",
            f"{self.disclosures_collected} disclosures, "
            f"{self.financial_facts_collected} financial facts, "
            f"{self.macro_facts_collected} macro facts, "
            f"{self.news_collected} news",
            f"{self.events_created} new events ({self.events_duplicate} duplicates skipped)",
        ]


class MarketScanner:
    def __init__(
        self,
        session,  # noqa: ANN001
        registry: ProviderRegistry,
        config: AppConfig | None = None,
        *,
        history_days: int = HISTORY_DAYS,
        disclosure_lookback_days: int = DISCLOSURE_LOOKBACK_DAYS,
        news_lookback_days: int = NEWS_LOOKBACK_DAYS,
        news_limit: int = NEWS_LIMIT,
    ) -> None:
        self.session = session
        self.registry = registry
        self.config = config or get_config()
        # 설정이 있으면 그것을 쓰고, 인자로 준 값이 있으면 그것이 이긴다.
        configured = self.config.get("app.scan.history_days")
        self.history_days = (
            history_days if history_days != HISTORY_DAYS else int(configured or HISTORY_DAYS)
        )
        self.disclosure_lookback_days = disclosure_lookback_days
        self.news_lookback_days = news_lookback_days
        self.news_limit = news_limit

    # --- 진입점 ---

    def scan(self, market: str = "all") -> ScanReport:
        report = ScanReport()
        assets = self._targets(market)
        report.assets_scanned = len(assets)

        for asset in assets:
            self._scan_asset(asset, report)

        # 거시지표는 종목이 아니라 **시장 단위**로 한 번만 받는다.
        self._collect_macro({a.market for a in assets}, report)

        return report

    def _targets(self, market: str) -> list[Asset]:
        assets = sync_watchlist(self.session, self.config)
        if market == "all":
            return assets
        wanted = MARKET_KEYS.get(market.lower())
        if wanted is None:
            return []
        return [a for a in assets if a.market is wanted]

    def _scan_asset(self, asset: Asset, report: ScanReport) -> None:
        detected: list[DetectedEvent] = []
        detected += self._collect_prices(asset, report)
        detected += self._collect_disclosures(asset, report)
        self._collect_financials(asset, detected, report)
        self._collect_news(asset, report)
        self._store_events(asset, detected, report)

    # --- 시세 ---

    def _collect_prices(self, asset: Asset, report: ScanReport) -> list[DetectedEvent]:
        if not self.registry.for_capability(Capability.QUOTE):
            report.skip(asset.id, "quote", "시세 Provider 없음")
            return []

        # Provider 마다 다루는 자산이 다르다 (Upbit=코인, KIS=주식).
        # 첫 Provider 만 보면 그 Provider 가 모르는 자산은 영영 수집되지 않는다.
        try:
            provider, quote = self.registry.try_each(Capability.QUOTE, lambda p: p.quote(asset.id))
        except ProviderError as exc:
            report.skip(asset.id, "quote", exc.message)
            return []

        if quote is None or not isinstance(provider, MarketPriceProvider):
            report.skip(asset.id, "quote", "이 자산을 다루는 시세 Provider 가 없다")
            return []

        price_repo = PriceRepository(self.session)
        price_repo.upsert(quote_to_snapshot(quote))
        report.quotes_collected += 1

        history = self._collect_candles(asset, provider, report)
        threshold = Threshold.from_config(self._market_config(asset.market))
        return detect_price_events(asset.id, quote, history, threshold, display_name=asset.name)

    def _collect_candles(
        self, asset: Asset, provider: MarketPriceProvider, report: ScanReport
    ) -> list:
        if not provider.supports(Capability.CANDLES):
            return []

        start = utcnow() - timedelta(days=self.history_days)
        try:
            candles = provider.candles(asset.id, interval="1d", start=start)
        except ProviderError as exc:
            report.skip(asset.id, "candles", exc.message)
            return []

        price_repo = PriceRepository(self.session)
        for candle in candles:
            if price_repo.exists(asset.id, candle.timestamp, candle.interval):
                continue  # 같은 봉을 두 번 세지 않는다
            price_repo.add(candle_to_snapshot(candle))
            report.candles_collected += 1

        return candles

    # --- 공시 ---

    def _collect_disclosures(self, asset: Asset, report: ScanReport) -> list[DetectedEvent]:
        providers = [
            p
            for p in self.registry.for_capability(Capability.DISCLOSURE)
            if isinstance(p, DisclosureProvider)
        ]
        if not providers:
            return []

        since = utcnow() - timedelta(days=self.disclosure_lookback_days)
        detected: list[DetectedEvent] = []

        for provider in providers:
            try:
                items = provider.disclosures(asset.id, since=since)
            except ProviderError as exc:
                # 코드 매핑이 없는 종목은 여기서 걸러진다 — 정상 경로다.
                report.skip(asset.id, f"disclosure/{provider.name}", exc.message)
                continue

            report.disclosures_collected += len(items)
            for item in items:
                event = detect_disclosure_event(item, display_name=asset.name)
                # DART 보고서명은 자유 서식이라 제목으로 유형을 다시 판정한다.
                refined = classify_disclosure_title(item.title, event.type)
                detected.append(
                    event
                    if refined is event.type
                    else DetectedEvent(
                        asset_id=event.asset_id,
                        type=refined,
                        title=event.title,
                        event_at=event.event_at,
                        importance=event.importance,
                        confidence=event.confidence,
                        summary=event.summary,
                        metrics=event.metrics,
                        source_url=event.source_url,
                    )
                )

        return detected

    # --- 뉴스 ---

    def _collect_news(self, asset: Asset, report: ScanReport) -> None:
        """종목 뉴스. **글감을 만들지는 않는다** — 맥락 재료일 뿐이다 (§121).

        뉴스 하나가 사건이 되면 "뉴스 요약 블로그" 가 된다. 설계서가 금지하는
        구조다(§133). 여기서는 Source 로만 쌓고, 글에 인용할지는 Writer 가 정한다.
        """
        from market_blog.research.fact_builder import collect_news

        since = utcnow() - timedelta(days=self.news_lookback_days)
        stored, skipped = collect_news(
            self.session, self.registry, asset.id, since=since, limit=self.news_limit
        )
        report.news_collected += len(stored)
        report.skipped.extend(skipped)

    # --- 거시 ---

    def _collect_macro(self, markets: set[Market], report: ScanReport) -> None:
        """시장별 macro_series 를 Fact 로 적재한다.

        이게 없으면 FRED 키를 넣어도 Research Pack 의 `macro_context` 가
        영원히 비어 있다 — 재무 수집과 같은 종류의 누락이었다.
        """
        from market_blog.research.fact_builder import collect_macro

        series = sorted(self._macro_series(markets))
        if not series:
            return

        # **시세와 같은 창으로 받는다.** 구간이 다르면 상관계수를 낼 표본이 안 맞는다.
        facts, skipped = collect_macro(
            self.session, self.registry, series, lookback_days=self.history_days
        )
        report.macro_facts_collected += len(facts)
        report.skipped.extend(skipped)

    def _macro_series(self, markets: set[Market]) -> set[str]:
        """스캔 대상 시장들이 요구하는 시리즈를 합친다 (중복 호출을 막는다)."""
        wanted: set[str] = set()
        for key, value in MARKET_KEYS.items():
            if value not in markets:
                continue
            configured = self.config.get(f"markets.markets.{key}.macro_series", []) or []
            wanted.update(str(s) for s in configured)
        return wanted

    # --- 재무 ---

    def _collect_financials(
        self, asset: Asset, detected: list[DetectedEvent], report: ScanReport
    ) -> None:
        """재무가 필요한 종목만 XBRL 을 적재한다.

        이걸 하지 않으면 실적 글에 재무 수치가 하나도 실리지 않는다.
        전 종목·매 회차마다 받지 않는 이유는 XBRL 응답이 크고 분기마다만 바뀌기 때문이다.

        "이번 스캔에서 실적 공시가 잡혔을 때"만으로는 부족하다 — 공시 조회 구간이
        7일이라 그보다 오래된 실적 발표는 영영 트리거되지 않는다. 그래서
        보유한 재무가 낡았거나 아예 없을 때도 받는다.
        """
        if not self._needs_financials(asset, detected):
            return

        # research 가 collectors 를 import 하므로 모듈 최상단에서 끌어오면 순환한다.
        from market_blog.research.fact_builder import collect_financials

        facts, skipped = collect_financials(self.session, self.registry, asset.id)
        report.financial_facts_collected += len(facts)
        report.skipped.extend(skipped)

    def _needs_financials(self, asset: Asset, detected: list[DetectedEvent]) -> bool:
        if any(event.type is EventType.EARNINGS for event in detected):
            return True

        latest = FactRepository(self.session).for_subject(asset.id)
        if not latest:
            return True  # 한 번도 받은 적이 없다
        return latest[0].effective_at < utcnow() - timedelta(days=FINANCIALS_MAX_AGE_DAYS)

    # --- 저장 ---

    def _store_events(
        self, asset: Asset, detected: list[DetectedEvent], report: ScanReport
    ) -> None:
        repo = EventRepository(self.session)

        for candidate in detected:
            source = self._source_for(asset, candidate)
            event = detected_to_event(candidate, source)
            stored = repo.add_unique(event)
            if stored is event:
                report.events_created += 1
            else:
                report.events_duplicate += 1

    def _source_for(self, asset: Asset, detected: DetectedEvent):
        from market_blog.collectors.persistence import ensure_source
        from market_blog.domain.enums import SourceTier

        return ensure_source(
            self.session,
            url=detected.source_url or f"internal://scanner/{asset.id}",
            publisher=_publisher_for(detected),
            title=detected.title,
            tier=SourceTier.S,  # 거래소 시세·1차 공시만 이벤트 근거로 쓴다
            published_at=detected.event_at,
            summary=detected.summary,
            freshness_kind="disclosure",
        )

    def _market_config(self, market: Market) -> dict:
        for key, value in MARKET_KEYS.items():
            if value is market:
                return (self.config.markets.get("markets") or {}).get(key, {})
        return {}


def _publisher_for(detected: DetectedEvent) -> str:
    url = detected.source_url or ""
    if "dart.fss.or.kr" in url:
        return "DART"
    if "sec.gov" in url:
        return "SEC EDGAR"
    if "upbit" in url:
        return "Upbit"
    return "market-blog scanner"


def run_scan(
    session,  # noqa: ANN001
    registry: ProviderRegistry,
    market: str = "all",
    config: AppConfig | None = None,
    history_days: int = HISTORY_DAYS,
) -> ScanReport:
    return MarketScanner(session, registry, config, history_days=history_days).scan(market)
