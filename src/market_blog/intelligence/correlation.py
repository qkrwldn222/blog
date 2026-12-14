"""외부 지표와의 동행성 — 상관계수를 **실제로 계산해서** 싣는다.

"금리가 오르면 코인이 떨어진다" 같은 말은 흔하지만 근거 없이 쓰면 지어낸 문장이다.
여기서는 우리가 가진 시세와 거시 시계열로 **숫자를 직접 낸다.**

지킬 것 네 가지:

1. **수익률로 계산한다.** 가격 수준끼리 비교하면 둘 다 시간에 따라 움직인다는
   이유만으로 높은 상관이 나온다(허위상관). 일간 변화율을 쓴다.
2. **같은 날짜만 짝짓는다.** 코인은 7일, 거시는 평일만이다. 겹치는 날만 본다.
3. **표본이 적으면 계산하지 않는다.** 20일치로 낸 상관계수는 우연이다.
4. **상관은 인과가 아니다.** 결과 문장에 "때문에" 를 쓰지 않는다 —
   `describe()` 가 "함께 움직였다" 로만 말한다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

# 이보다 짝이 적으면 계산하지 않는다. 우연한 수치를 글에 싣지 않기 위해서다.
MIN_PAIRS = 60

# |r| 해석 경계. 통계적 엄밀함보다 독자가 읽을 말을 고르기 위한 것이다.
STRONG = 0.5
MODERATE = 0.3
WEAK = 0.15


@dataclass(frozen=True)
class Correlation:
    """한 자산과 한 지표의 동행성."""

    series_id: str
    label: str
    coefficient: float
    pairs: int
    window_days: int

    @property
    def strength(self) -> str:
        magnitude = abs(self.coefficient)
        if magnitude >= STRONG:
            return "뚜렷하게"
        if magnitude >= MODERATE:
            return "어느 정도"
        if magnitude >= WEAK:
            return "약하게"
        return "거의 무관하게"

    @property
    def direction(self) -> str:
        if abs(self.coefficient) < WEAK:
            return "따로"
        return "같은 방향으로" if self.coefficient > 0 else "반대 방향으로"

    def describe(self) -> str:
        """**인과가 아니라 동행성으로만 말한다.**"""
        if abs(self.coefficient) < WEAK:
            return (
                f"{self.label}와는 최근 {self.window_days}일 동안 뚜렷한 동행성이 없었다 "
                f"(상관계수 {self.coefficient:+.2f}, {self.pairs}일 기준)"
            )
        return (
            f"{self.label}와는 최근 {self.window_days}일 동안 {self.strength} "
            f"{self.direction} 움직였다 "
            f"(상관계수 {self.coefficient:+.2f}, {self.pairs}일 기준)"
        )


def compute_correlation(
    asset_returns: dict[date, float],
    series_values: dict[date, float],
    *,
    series_id: str,
    label: str,
    window_days: int,
    minimum_pairs: int = MIN_PAIRS,
) -> Correlation | None:
    """일간 변화율끼리의 피어슨 상관계수. 표본이 부족하면 None."""
    series_returns = _to_returns(series_values)
    common = sorted(set(asset_returns) & set(series_returns))
    if len(common) < minimum_pairs:
        return None

    left = [asset_returns[day] for day in common]
    right = [series_returns[day] for day in common]
    coefficient = _pearson(left, right)
    if coefficient is None:
        return None

    return Correlation(
        series_id=series_id,
        label=label,
        coefficient=coefficient,
        pairs=len(common),
        window_days=window_days,
    )


def to_daily_returns(points: list[tuple[date, float]]) -> dict[date, float]:
    """(날짜, 값) → 일간 변화율. 값이 0 이거나 순서가 끊기면 건너뛴다."""
    ordered = sorted(points)
    returns: dict[date, float] = {}
    for (_, previous), (day, current) in zip(ordered, ordered[1:], strict=False):
        if previous:
            returns[day] = current / previous - 1
    return returns


def _to_returns(values: dict[date, float]) -> dict[date, float]:
    return to_daily_returns(list(values.items()))


def _pearson(left: list[float], right: list[float]) -> float | None:
    count = len(left)
    if count < 2:
        return None

    mean_left = sum(left) / count
    mean_right = sum(right) / count

    covariance = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right, strict=True))
    variance_left = sum((a - mean_left) ** 2 for a in left)
    variance_right = sum((b - mean_right) ** 2 for b in right)

    denominator = math.sqrt(variance_left * variance_right)
    if denominator == 0:
        return None  # 한쪽이 전혀 움직이지 않았다 (예: 기준금리 동결 구간)

    return max(-1.0, min(1.0, covariance / denominator))
