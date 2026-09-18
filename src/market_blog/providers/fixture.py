"""FixtureProvider — 파일에서 읽는 참조 구현.

목적 두 가지:
1. API Key 없이도 Step 6~12(Scanner → daily)를 개발/테스트할 수 있게 한다.
2. 실제 Adapter 가 지켜야 할 동작(정렬, 기간 필터, 미지원 자산 처리)의 기준이 된다.

디렉터리 구조 (asset_id 의 ':' 는 '_' 로 바꾼다):

    <root>/quotes/NASDAQ_NVDA.json          → QuoteDTO 1건
    <root>/candles/NASDAQ_NVDA_1d.json      → CandleDTO 목록
    <root>/disclosures/NASDAQ_NVDA.json     → DisclosureDTO 목록
    <root>/financials/NASDAQ_NVDA.json      → FinancialFactDTO 목록
    <root>/macro/DGS10.json                 → MacroPointDTO 목록
    <root>/news/NASDAQ_NVDA.json            → NewsItemDTO 목록
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from market_blog.domain.enums import SourceTier
from market_blog.providers.base import (
    Capability,
    DisclosureProvider,
    FinancialsProvider,
    MacroProvider,
    MarketPriceProvider,
    NewsProvider,
)
from market_blog.providers.dto import (
    CandleDTO,
    DisclosureDTO,
    FinancialFactDTO,
    MacroPointDTO,
    NewsItemDTO,
    QuoteDTO,
)
from market_blog.providers.errors import AssetNotSupportedError, ProviderDataError


def _slug(asset_id: str) -> str:
    return asset_id.replace(":", "_").replace("/", "_")


class FixtureProvider(
    MarketPriceProvider,
    DisclosureProvider,
    FinancialsProvider,
    MacroProvider,
    NewsProvider,
):
    """모든 Capability 를 한 번에 제공하는 개발용 Provider."""

    capabilities = frozenset(Capability)

    def __init__(self, root: Path, name: str = "fixture", tier: SourceTier = SourceTier.S) -> None:
        self.name = name
        self.root = Path(root)
        self.default_tier = tier

    # --- 파일 읽기 ---

    def _load(self, kind: str, key: str) -> Any:
        path = self.root / kind / f"{key}.json"
        if not path.exists():
            raise AssetNotSupportedError(self.name, f"fixture 없음: {path}")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProviderDataError(self.name, f"fixture JSON 오류 {path}: {exc}") from exc

    def _defaults(self) -> dict[str, Any]:
        return {"provider": self.name, "source_tier": self.default_tier}

    # --- MarketPriceProvider ---

    def quote(self, asset_id: str) -> QuoteDTO:
        raw = self._load("quotes", _slug(asset_id))
        return QuoteDTO(**{**self._defaults(), "asset_id": asset_id, **raw})

    def candles(
        self,
        asset_id: str,
        interval: str = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleDTO]:
        raw = self._load("candles", f"{_slug(asset_id)}_{interval}")
        candles = [
            CandleDTO(**{**self._defaults(), "asset_id": asset_id, "interval": interval, **item})
            for item in raw
        ]
        candles = [c for c in candles if _in_range(c.timestamp, start, end)]
        return sorted(candles, key=lambda c: c.timestamp)

    # --- DisclosureProvider ---

    def disclosures(
        self,
        asset_id: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
    ) -> list[DisclosureDTO]:
        raw = self._load("disclosures", _slug(asset_id))
        items = [
            DisclosureDTO(**{**self._defaults(), "asset_id": asset_id, **item}) for item in raw
        ]
        items = [d for d in items if _in_range(d.filed_at, since, until)]
        items.sort(key=lambda d: d.filed_at, reverse=True)  # 최신순
        return items[:limit]

    # --- FinancialsProvider ---

    def financials(self, asset_id: str, periods: int = 8) -> list[FinancialFactDTO]:
        raw = self._load("financials", _slug(asset_id))
        facts = [
            FinancialFactDTO(**{**self._defaults(), "subject": asset_id, **item}) for item in raw
        ]
        facts.sort(key=lambda f: f.effective_at, reverse=True)
        # periods 는 "기간 수"지 "항목 수"가 아니다.
        keep = _latest_periods(facts, periods)
        return [f for f in facts if f.period_label in keep or f.period_label is None]

    # --- MacroProvider ---

    def series(self, series_id: str, since: datetime | None = None) -> list[MacroPointDTO]:
        raw = self._load("macro", _slug(series_id))
        points = [
            MacroPointDTO(**{**self._defaults(), "series_id": series_id, **item}) for item in raw
        ]
        points = [p for p in points if _in_range(p.observed_at, since, None)]
        return sorted(points, key=lambda p: p.observed_at)

    # --- NewsProvider ---

    def news(
        self,
        query: str,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[NewsItemDTO]:
        raw = self._load("news", _slug(query))
        items = [NewsItemDTO(**{**self._defaults(), **item}) for item in raw]
        items = [n for n in items if _in_range(n.published_at, since, None)]
        items.sort(key=lambda n: n.published_at, reverse=True)
        return items[:limit]


def _in_range(moment: datetime, start: datetime | None, end: datetime | None) -> bool:
    if start is not None and moment < start:
        return False
    return not (end is not None and moment > end)


def _latest_periods(facts: list[FinancialFactDTO], periods: int) -> set[str]:
    """등장 순서(최신순)를 유지하며 앞에서 N개 기간 라벨을 고른다."""
    seen: list[str] = []
    for fact in facts:
        if fact.period_label and fact.period_label not in seen:
            seen.append(fact.period_label)
        if len(seen) >= periods:
            break
    return set(seen)
