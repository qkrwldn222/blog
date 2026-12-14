"""Provider 인터페이스.

실제 서비스(DART/SEC/KIS/Upbit/FRED)는 이 인터페이스의 구현체일 뿐이다.
상위 계층은 구현체 이름을 알지 못한 채 이 타입에만 의존한다.

KIS 가 막히면 다른 시세 Provider 로 갈아끼울 수 있어야 한다 — 그게 이 계층의 목적이다.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from enum import StrEnum

from market_blog.domain.enums import Market, SourceTier
from market_blog.providers.dto import (
    CandleDTO,
    DisclosureDTO,
    FinancialFactDTO,
    MacroPointDTO,
    NewsItemDTO,
    QuoteDTO,
)


class Capability(StrEnum):
    """Provider 가 제공하는 기능. Registry 가 이걸 보고 라우팅한다."""

    QUOTE = "QUOTE"
    CANDLES = "CANDLES"
    DISCLOSURE = "DISCLOSURE"
    FINANCIALS = "FINANCIALS"
    MACRO = "MACRO"
    NEWS = "NEWS"


class Provider(ABC):
    """모든 Provider 의 공통 계약."""

    name: str
    capabilities: frozenset[Capability] = frozenset()
    # 이 Provider 가 만들어내는 Source 의 기본 신뢰 등급
    default_tier: SourceTier = SourceTier.C
    # 이 Provider 가 다루는 시장. **Provider 가 직접 선언한다** —
    # 상위 계층이 이름으로 판정하면(`{"us": {"kis"}}`) Provider 를 추가할 때마다
    # 그 목록을 같이 고쳐야 하고, 잊으면 붙어 있는 Provider 를 "없음"으로 보고한다.
    covered_markets: frozenset[Market] = frozenset()

    def supports(self, capability: Capability) -> bool:
        return capability in self.capabilities

    def close(self) -> None:  # noqa: B027 — 정리할 자원이 없는 Provider 가 더 많다
        """네트워크 자원 정리. 필요 없으면 그대로 둔다."""

    def __repr__(self) -> str:
        caps = ",".join(sorted(self.capabilities))
        return f"<{type(self).__name__} {self.name} [{caps}]>"


class MarketPriceProvider(Provider):
    """시세. 설계서 §19 의 Interface."""

    capabilities = frozenset({Capability.QUOTE, Capability.CANDLES})

    @abstractmethod
    def quote(self, asset_id: str) -> QuoteDTO:
        """현재가(또는 최신 종가) 한 건."""

    @abstractmethod
    def candles(
        self,
        asset_id: str,
        interval: str = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleDTO]:
        """기간 내 OHLCV. 오래된 것부터 정렬해서 돌려준다."""


class DisclosureProvider(Provider):
    """공시 (DART, SEC EDGAR)."""

    capabilities = frozenset({Capability.DISCLOSURE})

    @abstractmethod
    def disclosures(
        self,
        asset_id: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
    ) -> list[DisclosureDTO]:
        """최신순 공시 목록."""


class FinancialsProvider(Provider):
    """재무/실적 (DART 재무정보, SEC Company Facts)."""

    capabilities = frozenset({Capability.FINANCIALS})

    @abstractmethod
    def financials(self, asset_id: str, periods: int = 8) -> list[FinancialFactDTO]:
        """최근 N개 기간의 재무 항목. Earnings Delta 의 입력."""


class MacroProvider(Provider):
    """거시경제 시계열 (FRED 등)."""

    capabilities = frozenset({Capability.MACRO})

    @abstractmethod
    def series(self, series_id: str, since: datetime | None = None) -> list[MacroPointDTO]:
        """시계열 관측치. 오래된 것부터 정렬."""


class NewsProvider(Provider):
    """뉴스. 본문 전문을 가져오지 않는다."""

    capabilities = frozenset({Capability.NEWS})

    @abstractmethod
    def news(
        self,
        query: str,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[NewsItemDTO]:
        """제목/URL/발행처/시각만 수집한다."""
