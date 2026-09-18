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
from market_blog.domain.enums import Market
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

logger = logging.getLogger(__name__)

# 이벤트 탐지에 쓸 과거 캔들 구간
HISTORY_DAYS = 40
# 공시 조회 기본 구간
DISCLOSURE_LOOKBACK_DAYS = 7


@dataclass
class ScanReport:
    """스캔 결과 요약. CLI 가 그대로 출력한다."""

    assets_scanned: int = 0
    quotes_collected: int = 0
    candles_collected: int = 0
    disclosures_collected: int = 0
    events_created: int = 0
    events_duplicate: int = 0
    skipped: list[str] = field(default_factory=list)

    def skip(self, asset_id: str, what: str, reason: str) -> None:
        self.skipped.append(f"{asset_id} / {what}: {reason}")

    def summary_lines(self) -> list[str]:
        return [
            f"{self.assets_scanned} assets scanned",
            f"{self.quotes_collected} quotes, {self.candles_collected} candles",
            f"{self.disclosures_collected} disclosures",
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
    ) -> None:
        self.session = session
        self.registry = registry
        self.config = config or get_config()
        self.history_days = history_days
        self.disclosure_lookback_days = disclosure_lookback_days

    # --- 진입점 ---

    def scan(self, market: str = "all") -> ScanReport:
        report = ScanReport()
        assets = self._targets(market)
        report.assets_scanned = len(assets)

        for asset in assets:
            self._scan_asset(asset, report)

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
        self._store_events(asset, detected, report)

    # --- 시세 ---

    def _collect_prices(self, asset: Asset, report: ScanReport) -> list[DetectedEvent]:
        provider = self.registry.first_for(Capability.QUOTE)
        if not isinstance(provider, MarketPriceProvider):
            report.skip(asset.id, "quote", "시세 Provider 없음")
            return []

        try:
            quote = provider.quote(asset.id)
        except ProviderError as exc:
            report.skip(asset.id, "quote", exc.message)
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
) -> ScanReport:
    return MarketScanner(session, registry, config).scan(market)
