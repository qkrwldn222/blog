"""거시 충격 구간 — "그때 가격이 어떻게 반응했나" 를 데이터로 답한다.

독자가 궁금한 건 "금리가 오르면 어떻게 되나" 인데, 근거 없이 쓰면 지어낸 문장이다.
여기서는 **실제로 그런 날을 찾아 그때의 수익률을 집계한다.**

    10년물이 하루 10bp 이상 오른 날 7번 → 그 다음날 BTC 평균 -1.2%

이건 관측이지 예측이 아니다. 표본이 7개라는 것도 함께 밝힌다 —
**몇 번 중 몇 번인지 모르면 평균은 아무 의미가 없다.**

지킬 것:

1. **표본 수를 반드시 함께 싣는다.** 2번 일어난 일의 평균은 평균이 아니다.
2. **최소 횟수 미만이면 만들지 않는다** (`MIN_EPISODES`).
3. **인과로 말하지 않는다.** "금리 때문에 떨어졌다" 가 아니라
   "그런 날 다음날 평균 -1.2% 였다" 로만 쓴다.
4. 승률(오른 날 비율)을 함께 준다 — 평균만 보면 한 번의 큰 움직임에 가려진다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

# 이보다 적게 일어난 일은 집계하지 않는다.
MIN_EPISODES = 5

# 지표별 "큰 변동" 기준. 단위가 제각각이라 지표마다 따로 둔다.
#   금리·VIX 는 수준 자체의 변화폭(절대값), 나머지는 변화율.
SHOCK_THRESHOLDS: dict[str, tuple[str, float, str]] = {
    # series_id: (kind, threshold, 설명)
    "DGS10": ("absolute", 0.08, "미국 10년물 금리가 하루 8bp 이상 움직인 날"),
    "DGS2": ("absolute", 0.08, "미국 2년물 금리가 하루 8bp 이상 움직인 날"),
    "VIXCLS": ("relative", 0.10, "VIX 가 하루 10% 이상 움직인 날"),
    "NASDAQCOM": ("relative", 0.015, "나스닥이 하루 1.5% 이상 움직인 날"),
    "SP500": ("relative", 0.015, "S&P500 이 하루 1.5% 이상 움직인 날"),
    "DCOILWTICO": ("relative", 0.03, "WTI 유가가 하루 3% 이상 움직인 날"),
    "DTWEXBGS": ("relative", 0.005, "달러지수가 하루 0.5% 이상 움직인 날"),
    "GOLD_PAXG": ("relative", 0.02, "금이 하루 2% 이상 움직인 날"),
    "GVZCLS": ("relative", 0.10, "금 변동성지수가 하루 10% 이상 움직인 날"),
    "DEXKOUS": ("relative", 0.005, "원/달러 환율이 하루 0.5% 이상 움직인 날"),
}


@dataclass(frozen=True)
class MacroEpisode:
    """한 지표의 충격일들과 그때의 자산 반응."""

    series_id: str
    label: str
    condition: str
    direction: str  # UP | DOWN
    episodes: int
    average_return: float
    up_ratio: float
    horizon_days: int
    # 조건에 쓰인 임계값. 본문에 "10% 이상" 으로 등장하므로 보증 대상이다.
    threshold: float = 0.0
    threshold_kind: str = "relative"

    def describe(self) -> str:
        """**관측이지 예측이 아니다.**"""
        moved = "오른" if self.direction == "UP" else "내린"
        horizon = "같은 날" if self.horizon_days == 0 else f"{self.horizon_days}일 뒤까지"
        return (
            f"{self.condition} 중 {moved} 경우가 {self.episodes}번 있었고, "
            f"{horizon} 평균 {self.average_return * 100:+.1f}% 였다 "
            f"(상승 마감 {self.up_ratio * 100:.0f}%)"
        )


def find_macro_episodes(
    asset_returns: dict[date, float],
    series_values: dict[date, float],
    *,
    series_id: str,
    label: str,
    horizon_days: int = 1,
    minimum_episodes: int = MIN_EPISODES,
) -> list[MacroEpisode]:
    """지표가 크게 움직인 날을 찾아 그 뒤 자산 수익률을 집계한다."""
    rule = SHOCK_THRESHOLDS.get(series_id)
    if rule is None:
        return []
    kind, threshold, condition = rule

    shocks = _shock_days(series_values, kind, threshold)
    results: list[MacroEpisode] = []

    for direction in ("UP", "DOWN"):
        days = [day for day, change in shocks if (change > 0) == (direction == "UP")]
        returns = [
            value
            for day in days
            if (value := _forward_return(asset_returns, day, horizon_days)) is not None
        ]
        if len(returns) < minimum_episodes:
            continue

        results.append(
            MacroEpisode(
                series_id=series_id,
                label=label,
                condition=condition,
                direction=direction,
                episodes=len(returns),
                average_return=sum(returns) / len(returns),
                up_ratio=sum(1 for r in returns if r > 0) / len(returns),
                horizon_days=horizon_days,
                threshold=threshold,
                threshold_kind=kind,
            )
        )

    return results


def _shock_days(
    values: dict[date, float], kind: str, threshold: float
) -> list[tuple[date, float]]:
    ordered = sorted(values.items())
    shocks: list[tuple[date, float]] = []

    for (_, previous), (day, current) in zip(ordered, ordered[1:], strict=False):
        if kind == "absolute":
            change = current - previous
        else:
            if not previous:
                continue
            change = current / previous - 1
        if abs(change) >= threshold:
            shocks.append((day, change))

    return shocks


def _forward_return(
    asset_returns: dict[date, float], start: date, horizon_days: int
) -> float | None:
    """충격일부터 horizon_days 까지의 누적 수익률.

    코인은 매일 값이 있지만 주식은 주말이 비어 있다. 빠진 날은 그냥 건너뛰고,
    **한 칸도 없으면 None** 이다 — 0% 로 채우면 없는 관측을 만드는 셈이다.
    """
    total = 1.0
    seen = 0
    for offset in range(0, horizon_days + 1):
        value = asset_returns.get(start + timedelta(days=offset))
        if value is None:
            continue
        total *= 1 + value
        seen += 1
    return total - 1 if seen else None
