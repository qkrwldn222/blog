"""Price Reaction Map (설계서 §6).

사건 발생 시점의 가격과 이후 D+1/D+3/D+5/D+20 수익률을 연결한다.

    "실적은 좋았는데 주가는 왜 떨어졌을까?"

라는 글은 이 데이터가 있어야 쓸 수 있다.

**절대 규칙**: 가격 움직임의 원인을 단정하지 않는다.
여기서는 "무엇이 일어났는지"만 계산하고, 인과는 만들지 않는다.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from market_blog.domain.price import PriceSnapshot

DEFAULT_WINDOWS = (1, 3, 5, 20)
# D+N 가격을 찾을 때 허용하는 오차 (휴장일 대응)
TOLERANCE_DAYS = 3
VOLUME_BASELINE_DAYS = 20


@dataclass
class PriceReaction:
    """사건 이후 시장이 실제로 어떻게 움직였는가."""

    event_id: str
    asset_id: str
    event_at: datetime
    price_before: float | None = None
    price_at_event: float | None = None
    returns: dict[str, float] = field(default_factory=dict)  # {"d0": -0.04, "d1": 0.03}
    volume_ratio: float | None = None

    @property
    def has_data(self) -> bool:
        return bool(self.returns)

    @property
    def immediate_return(self) -> float | None:
        return self.returns.get("d0")

    def describe(self) -> list[str]:
        """사실 문장만 만든다. 원인을 말하지 않는다."""
        lines: list[str] = []
        if self.immediate_return is not None:
            lines.append(f"사건 당일 주가는 {self.immediate_return:+.1%} 움직였다")
        for window in DEFAULT_WINDOWS:
            value = self.returns.get(f"d{window}")
            if value is not None:
                lines.append(f"사건 {window}거래일 후 누적 {value:+.1%}")
        if self.volume_ratio is not None:
            lines.append(f"같은 시점 거래량은 평소의 {self.volume_ratio:.1f}배")
        return lines


def compute_price_reaction(
    event_id: str,
    asset_id: str,
    event_at: datetime,
    history: list[PriceSnapshot],
    *,
    windows: tuple[int, ...] = DEFAULT_WINDOWS,
) -> PriceReaction:
    """사건 시각 기준으로 전후 가격을 연결한다.

    `history` 는 일봉 스냅샷이며 정렬 여부를 가정하지 않는다.
    데이터가 없는 구간은 계산하지 않는다 — 추정값을 채우지 않는다.
    """
    reaction = PriceReaction(event_id=event_id, asset_id=asset_id, event_at=event_at)
    daily = sorted((s for s in history if s.interval != "quote"), key=lambda s: s.timestamp)
    if not daily:
        return reaction

    index = _index_at_or_before(daily, event_at)
    if index is None:
        return reaction

    at_event = daily[index]
    reaction.price_at_event = float(at_event.price)

    if index > 0:
        before = daily[index - 1]
        reaction.price_before = float(before.price)
        reaction.returns["d0"] = _pct_change(float(before.price), float(at_event.price))
    elif at_event.previous_close:
        reaction.price_before = float(at_event.previous_close)
        reaction.returns["d0"] = _pct_change(reaction.price_before, float(at_event.price))

    base = reaction.price_before if reaction.price_before is not None else float(at_event.price)
    for window in windows:
        target = _snapshot_after(daily, index, window)
        if target is not None:
            reaction.returns[f"d{window}"] = _pct_change(base, float(target.price))

    reaction.volume_ratio = _volume_ratio(daily, index)
    return reaction


def _index_at_or_before(daily: list[PriceSnapshot], moment: datetime) -> int | None:
    """사건 시각 이하의 마지막 봉. 사건 당일 종가를 쓰기 위한 것."""
    candidates = [i for i, s in enumerate(daily) if s.timestamp.date() <= moment.date()]
    return candidates[-1] if candidates else None


def _snapshot_after(
    daily: list[PriceSnapshot], index: int, trading_days: int
) -> PriceSnapshot | None:
    """N 거래일 후 봉. 데이터가 모자라면 None (추정하지 않는다)."""
    target_index = index + trading_days
    if target_index >= len(daily):
        return None

    candidate = daily[target_index]
    # 봉이 듬성듬성하면 실제 경과일이 과하게 벌어질 수 있다 — 그 경우 신뢰하지 않는다.
    expected_max = timedelta(days=trading_days + TOLERANCE_DAYS + trading_days // 5 * 2)
    if candidate.timestamp - daily[index].timestamp > expected_max:
        return None
    return candidate


def _volume_ratio(daily: list[PriceSnapshot], index: int) -> float | None:
    baseline = [s.volume for s in daily[max(0, index - VOLUME_BASELINE_DAYS) : index] if s.volume]
    current = daily[index].volume
    if not current or len(baseline) < 5:
        return None
    average = statistics.fmean(baseline)
    return current / average if average > 0 else None


def _pct_change(before: float, after: float) -> float:
    return (after - before) / before if before else 0.0
