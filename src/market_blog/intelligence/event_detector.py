"""Event Detector — 평소와 다른 움직임을 사건으로 바꾼다 (설계서 §15).

두 갈래다.
1. 가격/거래량에서 만드는 사건 (PRICE_MOVE, VOLUME_SPIKE) — 우리가 계산한다.
2. 공시에서 만드는 사건 (EARNINGS, DISCLOSURE ...) — 외부 데이터가 이미 사건이다.

임계값은 시장마다 다르므로 전부 `config/markets.yaml` 에서 읽는다.
탐지 근거 수치는 `Event.metrics` 에 남겨 Topic Score 가 재계산하지 않게 한다.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from market_blog.domain.enums import EventType
from market_blog.providers.dto import CandleDTO, DisclosureDTO, QuoteDTO

# 기준 거래량을 계산할 최소 표본 수. 이보다 적으면 거래량 급증 판정을 하지 않는다.
MIN_VOLUME_SAMPLES = 5
# 수익률 z-score 계산 최소 표본 수
MIN_RETURN_SAMPLES = 10


@dataclass(frozen=True)
class Threshold:
    """시장별 민감도."""

    abs_daily_return: float = 0.05
    volume_ratio_20d: float = 2.0

    @classmethod
    def from_config(cls, market_config: dict[str, Any] | None) -> Threshold:
        surprise = (market_config or {}).get("surprise") or {}
        return cls(
            abs_daily_return=float(surprise.get("abs_daily_return", 0.05)),
            volume_ratio_20d=float(surprise.get("volume_ratio_20d", 2.0)),
        )


@dataclass(frozen=True)
class DetectedEvent:
    """아직 저장되지 않은 사건 후보."""

    asset_id: str
    type: EventType
    title: str
    event_at: datetime
    importance: float
    confidence: float
    summary: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    source_url: str | None = None


def detect_price_events(
    asset_id: str,
    quote: QuoteDTO,
    history: list[CandleDTO],
    threshold: Threshold,
    *,
    display_name: str | None = None,
) -> list[DetectedEvent]:
    """현재 시세 + 과거 캔들 → 가격/거래량 사건.

    history 는 오래된 것부터 정렬되어 있고, quote 자신은 포함하지 않는다고 가정한다.
    """
    name = display_name or asset_id
    events: list[DetectedEvent] = []

    change_rate = quote.computed_change_rate()
    if change_rate is not None and abs(change_rate) >= threshold.abs_daily_return:
        z_score = _return_z_score(change_rate, history)
        events.append(
            DetectedEvent(
                asset_id=asset_id,
                type=EventType.PRICE_MOVE,
                title=f"{name} {_direction(change_rate)} {abs(change_rate):.1%}",
                event_at=quote.timestamp,
                importance=_magnitude_score(abs(change_rate), threshold.abs_daily_return),
                confidence=1.0,  # 거래소 시세는 관측값이다
                summary=(
                    f"기준시각 {quote.timestamp:%Y-%m-%d %H:%M %Z} 종가 {quote.price} "
                    f"{quote.currency}, 전일 대비 {change_rate:+.2%}"
                ),
                metrics=_clean(
                    {
                        "change_rate": change_rate,
                        "price": float(quote.price),
                        "previous_close": _as_float(quote.previous_close),
                        "return_z_score": z_score,
                    }
                ),
                source_url=quote.source_url,
            )
        )

    ratio = _volume_ratio(quote.volume, history)
    if ratio is not None and ratio >= threshold.volume_ratio_20d:
        events.append(
            DetectedEvent(
                asset_id=asset_id,
                type=EventType.VOLUME_SPIKE,
                title=f"{name} 거래량 평소의 {ratio:.1f}배",
                event_at=quote.timestamp,
                importance=_magnitude_score(ratio, threshold.volume_ratio_20d),
                confidence=1.0,
                summary=f"최근 평균 대비 거래량 {ratio:.2f}배",
                metrics=_clean({"volume_ratio": ratio, "volume": quote.volume}),
                source_url=quote.source_url,
            )
        )

    return events


def detect_disclosure_event(
    disclosure: DisclosureDTO,
    *,
    display_name: str | None = None,
) -> DetectedEvent:
    """공시는 그 자체가 사건이다. 유형만 분류하고 중요도를 매긴다."""
    event_type = disclosure.to_event_type()
    name = display_name or disclosure.entity_name
    return DetectedEvent(
        asset_id=disclosure.asset_id or "",
        type=event_type,
        title=f"{name} {disclosure.title}".strip(),
        event_at=disclosure.filed_at,
        importance=_disclosure_importance(event_type, disclosure),
        confidence=1.0,  # 1차 출처 공시
        summary=disclosure.summary,
        metrics={"doc_type": disclosure.doc_type},
        source_url=disclosure.source_url,
    )


# --- 점수 계산 ---


def _magnitude_score(value: float, threshold: float) -> float:
    """임계값에서 0.5, 두 배면 1.0. 임계값 미만은 0."""
    if threshold <= 0 or value < threshold:
        return 0.0
    return min(1.0, 0.5 * value / threshold)


# 공시 유형별 기본 중요도. 실적/가이던스가 콘텐츠 가치가 가장 높다.
_DISCLOSURE_IMPORTANCE: dict[EventType, float] = {
    EventType.EARNINGS: 0.9,
    EventType.GUIDANCE: 0.85,
    EventType.MNA: 0.8,
    EventType.CAPITAL_RAISE: 0.7,
    EventType.BUYBACK: 0.7,
    EventType.DIVIDEND: 0.6,
    EventType.CONTRACT: 0.6,
    EventType.PRODUCT: 0.55,
    EventType.REGULATION: 0.6,
    EventType.LEGAL: 0.5,
    EventType.DISCLOSURE: 0.45,
}

# 제목에 이 단어가 있으면 유형을 다시 판정한다 (DART report_nm 은 자유 서식이다).
_TITLE_HINTS: tuple[tuple[str, EventType], ...] = (
    ("자기주식취득", EventType.BUYBACK),
    ("자기주식", EventType.BUYBACK),
    ("현금ㆍ현물배당", EventType.DIVIDEND),
    ("배당", EventType.DIVIDEND),
    ("유상증자", EventType.CAPITAL_RAISE),
    ("무상증자", EventType.CAPITAL_RAISE),
    ("전환사채", EventType.CAPITAL_RAISE),
    ("합병", EventType.MNA),
    ("영업양수", EventType.MNA),
    ("분할", EventType.MNA),
    ("단일판매ㆍ공급계약", EventType.CONTRACT),
    ("공급계약", EventType.CONTRACT),
    ("소송", EventType.LEGAL),
    ("분기보고서", EventType.EARNINGS),
    ("반기보고서", EventType.EARNINGS),
    ("사업보고서", EventType.EARNINGS),
)


def classify_disclosure_title(title: str, fallback: EventType) -> EventType:
    """공시 제목에서 사건 유형을 추정한다. 못 찾으면 fallback."""
    for keyword, event_type in _TITLE_HINTS:
        if keyword in title:
            return event_type
    return fallback


def _disclosure_importance(event_type: EventType, disclosure: DisclosureDTO) -> float:
    return _DISCLOSURE_IMPORTANCE.get(event_type, 0.4)


def _direction(change_rate: float) -> str:
    return "급등" if change_rate > 0 else "급락"


def _volume_ratio(volume: int | None, history: list[CandleDTO]) -> float | None:
    """오늘 거래량 / 최근 평균 거래량. 표본이 부족하면 판정하지 않는다."""
    if not volume:
        return None
    volumes = [c.volume for c in history[-20:] if c.volume]
    if len(volumes) < MIN_VOLUME_SAMPLES:
        return None
    average = statistics.fmean(volumes)
    if average <= 0:
        return None
    return volume / average


def _return_z_score(change_rate: float, history: list[CandleDTO]) -> float | None:
    """평소 변동성 대비 얼마나 특이한 움직임인지."""
    returns = _daily_returns(history)
    if len(returns) < MIN_RETURN_SAMPLES:
        return None
    stdev = statistics.pstdev(returns)
    if stdev <= 0:
        return None
    return (change_rate - statistics.fmean(returns)) / stdev


def _daily_returns(history: list[CandleDTO]) -> list[float]:
    returns: list[float] = []
    for previous, current in zip(history, history[1:], strict=False):
        if previous.close and previous.close != 0:
            returns.append(float((current.close - previous.close) / previous.close))
    return returns


def _as_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _clean(metrics: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in metrics.items() if v is not None}
