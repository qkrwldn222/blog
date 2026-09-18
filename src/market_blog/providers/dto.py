"""Provider 경계의 내부 DTO.

    External API → Adapter → Internal DTO → (collectors) → Domain

모든 DTO 는 frozen 이고, 어디서 언제 가져왔는지(provenance)를 반드시 들고 다닌다.
그래야 나중에 Fact 로 바뀔 때 source traceability 가 끊기지 않는다.

Provider 응답 객체(dict, httpx.Response 등)는 이 계층을 넘지 못한다.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from market_blog.domain.base import utcnow
from market_blog.domain.enums import EventType, SourceTier


class ProviderRecord(BaseModel):
    """모든 DTO 의 공통 출처 정보."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: str
    source_url: str | None = None
    source_tier: SourceTier = SourceTier.C
    retrieved_at: AwareDatetime = Field(default_factory=utcnow)


class QuoteDTO(ProviderRecord):
    """현재가/일별 시세 한 건."""

    asset_id: str
    timestamp: AwareDatetime
    currency: str
    price: Decimal
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    previous_close: Decimal | None = None
    change_rate: float | None = None  # 0.042 == +4.2%
    volume: int | None = None
    value: Decimal | None = None  # 거래대금

    def computed_change_rate(self) -> float | None:
        """제공자가 등락률을 안 주면 전일 종가로 계산한다."""
        if self.change_rate is not None:
            return self.change_rate
        if self.previous_close in (None, 0):
            return None
        return float((self.price - self.previous_close) / self.previous_close)


class CandleDTO(ProviderRecord):
    """OHLCV 한 봉."""

    asset_id: str
    interval: str  # 1d, 1h, ...
    timestamp: AwareDatetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int | None = None
    value: Decimal | None = None


class DisclosureDTO(ProviderRecord):
    """공시 한 건 (DART / SEC 공통 형태)."""

    asset_id: str | None = None
    entity_name: str
    disclosure_id: str  # rcept_no, accessionNumber ...
    doc_type: str  # 10-Q, 8-K, 주요사항보고서 ...
    title: str
    filed_at: AwareDatetime
    summary: str | None = None

    def to_event_type(self) -> EventType:
        """공시 유형 → Event Type. 모르면 DISCLOSURE 로 둔다."""
        return _DOC_TYPE_TO_EVENT.get(self.doc_type.upper(), EventType.DISCLOSURE)


_DOC_TYPE_TO_EVENT: dict[str, EventType] = {
    "10-Q": EventType.EARNINGS,
    "10-K": EventType.EARNINGS,
    "20-F": EventType.EARNINGS,
    "8-K": EventType.DISCLOSURE,
    "6-K": EventType.DISCLOSURE,
}


class FinancialFactDTO(ProviderRecord):
    """재무 항목 하나. Fact 로 그대로 변환된다."""

    subject: str  # asset_id
    predicate: str  # revenue, operating_income, eps ...
    value: str  # 원문 표기 보존
    value_num: float | None = None
    unit: str | None = None
    period_label: str | None = None  # 2026-Q2, FY2026 ...
    effective_at: AwareDatetime
    fiscal_period_end: datetime | None = None


class MacroPointDTO(ProviderRecord):
    """거시지표 관측치 하나 (FRED 등)."""

    series_id: str
    title: str | None = None
    value: Decimal
    unit: str | None = None
    observed_at: AwareDatetime


class NewsItemDTO(ProviderRecord):
    """뉴스 한 건. 본문 전문은 담지 않는다 (설계서 §58)."""

    title: str
    publisher: str
    published_at: AwareDatetime
    asset_id: str | None = None
    summary: str | None = None  # 내부용 짧은 요약만
