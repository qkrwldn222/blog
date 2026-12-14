"""가격 수준 — 전고점·신고가 판정.

"신고가 갈 수 있을까?" 같은 제목을 쓰려면 **전고점이 얼마인지 먼저 알아야 한다.**
모르면 그 제목은 근거 없는 후킹이다.

여기서 가장 중요한 규칙:

    **확보한 데이터 구간을 넘는 주장을 하지 않는다.**

43일치 시세로 "전고점"을 말하면 거짓이다. 그래서 계산 결과에 `window_days` 를
항상 싣고, 구간이 짧으면 후킹 표현 자체를 **제공하지 않는다**.
"사상 최고" 는 우리가 가진 데이터로는 영원히 말할 수 없다 — 그게 맞다.

라벨도 구간에 맞춰 붙인다:
    365일 이상 → "52주 최고가"
    그 미만    → "최근 N일 최고가"
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from market_blog.domain.price import PriceSnapshot

# 이보다 짧은 구간으로는 후킹 표현을 쓰지 않는다 (기본값, config 로 덮어쓴다).
DEFAULT_MIN_WINDOW_DAYS = 180
# 고점 대비 이 안쪽이면 "가까이 왔다" 로 본다.
DEFAULT_NEAR_HIGH_PCT = 0.05
# 신고가 판정 여유 — 소수점 오차로 매번 갱신되는 것을 막는다.
HIGH_TOLERANCE = 0.001

WEEKS_52_DAYS = 365


@dataclass(frozen=True)
class PriceLevels:
    """한 자산의 기간 내 고점·저점과 현재 위치."""

    asset_id: str
    window_days: int
    high: float
    high_at: datetime
    low: float
    low_at: datetime
    current: float
    as_of: datetime

    @property
    def window_label(self) -> str:
        """구간을 말로 옮긴다. **가진 데이터보다 크게 말하지 않는다.**"""
        if self.window_days >= WEEKS_52_DAYS:
            return "52주"
        return f"최근 {self.window_days}일"

    @property
    def distance_to_high(self) -> float:
        """고점까지 남은 비율. 0.08 이면 8% 더 올라야 고점이다."""
        if self.high <= 0:
            return 0.0
        return self.high / self.current - 1 if self.current > 0 else 0.0

    @property
    def drawdown_from_high(self) -> float:
        """고점 대비 현재 위치. -0.12 면 고점보다 12% 아래다."""
        if self.high <= 0:
            return 0.0
        return self.current / self.high - 1

    @property
    def is_period_high(self) -> bool:
        return self.current >= self.high * (1 - HIGH_TOLERANCE)

    def describe(self) -> str:
        if self.is_period_high:
            return f"{self.window_label} 최고가를 새로 썼다"
        return f"{self.window_label} 최고가 대비 {self.drawdown_from_high * 100:.1f}%"


def compute_price_levels(
    asset_id: str,
    history: list[PriceSnapshot],
    *,
    current: Decimal | float | None = None,
    as_of: datetime | None = None,
) -> PriceLevels | None:
    """시세 이력에서 고점·저점을 뽑는다.

    표본이 없으면 **None 이다** — 고점을 모르면 후킹 제목을 쓸 수 없다.
    """
    points = [(s.timestamp, float(s.high or s.price), float(s.low or s.price)) for s in history]
    points = [p for p in points if p[1] > 0 and p[2] > 0]
    if not points:
        return None

    points.sort(key=lambda p: p[0])
    high_at, high, _ = max(points, key=lambda p: p[1])
    low_at, _, low = min(points, key=lambda p: p[2])

    latest = points[-1]
    price = float(current) if current is not None else latest[1]
    moment = as_of or latest[0]

    span = (points[-1][0] - points[0][0]).days + 1

    return PriceLevels(
        asset_id=asset_id,
        window_days=max(1, span),
        high=high,
        high_at=high_at,
        low=low,
        low_at=low_at,
        current=price,
        as_of=moment,
    )


def is_window_long_enough(levels: PriceLevels, minimum_days: int) -> bool:
    """짧은 구간으로 '신고가' 를 말하면 거짓이 된다."""
    return levels.window_days >= minimum_days
