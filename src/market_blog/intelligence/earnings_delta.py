"""Earnings Delta Engine (설계서 §5).

"매출이 얼마다"가 아니라 **"지난번과 비교해 무엇이 달라졌다"**를 계산한다.

핵심 규칙:
- 전년 대비(YoY)와 전분기 대비(QoQ)를 절대 섞지 않는다.
- 마진처럼 파생 수치는 계산 근거가 된 Fact id 를 함께 남긴다.
- 단순 숫자 나열이 아니라 `major_changes` 를 중심으로 글을 쓰게 한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from market_blog.domain.fact import Fact
from market_blog.intelligence.consistency import (
    detect_fact_anomalies,
    unreliable_margin_periods,
)
from market_blog.intelligence.periods import describe, previous_quarter, previous_year, sort_key

# 비교 대상 항목 (설계서 §5)
COMPARED = (
    "revenue",
    "operating_income",
    "net_income",
    "eps",
    "gross_profit",
    "operating_cash_flow",
    "capex",
    "cash",
)

# 마진은 저장된 값이 아니라 계산한다. (분자, 분모)
DERIVED_MARGINS = {
    "operating_margin": ("operating_income", "revenue"),
    "gross_margin": ("gross_profit", "revenue"),
    "net_margin": ("net_income", "revenue"),
}

# major_changes 로 올릴 최소 변화폭
SIGNIFICANT_PCT = 0.05  # 5%
SIGNIFICANT_MARGIN_PP = 1.0  # 1.0%p


@dataclass(frozen=True)
class MetricChange:
    """한 항목의 변화. 어떤 Fact 에서 나왔는지 항상 들고 다닌다."""

    predicate: str
    comparison: str  # QoQ | YoY
    current_period: str
    previous_period: str
    current: float
    previous: float
    fact_ids: tuple[str, ...] = ()
    unit: str | None = None
    is_ratio: bool = False  # 마진처럼 비율이면 변화를 %p 로 읽는다

    @property
    def change_abs(self) -> float:
        return self.current - self.previous

    @property
    def change_pct(self) -> float | None:
        """비율 항목에는 의미가 없으므로 None."""
        if self.is_ratio or self.previous == 0:
            return None
        return (self.current - self.previous) / abs(self.previous)

    @property
    def change_pp(self) -> float | None:
        """비율 항목의 변화폭(%p)."""
        return (self.current - self.previous) * 100 if self.is_ratio else None

    @property
    def direction(self) -> str:
        if self.current > self.previous:
            return "UP"
        return "DOWN" if self.current < self.previous else "FLAT"

    @property
    def is_significant(self) -> bool:
        if self.is_ratio:
            return abs(self.change_pp or 0.0) >= SIGNIFICANT_MARGIN_PP
        return abs(self.change_pct or 0.0) >= SIGNIFICANT_PCT

    def describe_change(self) -> str:
        """사실 문장으로 쓸 수 있는 표현. 기간을 반드시 명시한다."""
        label = _KOREAN_LABELS.get(self.predicate, self.predicate)
        basis = "전분기 대비" if self.comparison == "QoQ" else "전년 동기 대비"
        if self.is_ratio:
            return f"{label} {basis} {self.change_pp:+.1f}%p ({describe(self.current_period)})"
        pct = self.change_pct
        if pct is None:
            return f"{label} {basis} 변화 ({describe(self.current_period)})"
        return f"{label} {basis} {pct:+.1%} ({describe(self.current_period)})"


_KOREAN_LABELS = {
    "revenue": "매출",
    "operating_income": "영업이익",
    "net_income": "순이익",
    "eps": "EPS",
    "gross_profit": "매출총이익",
    "operating_cash_flow": "영업활동 현금흐름",
    "capex": "설비투자(CapEx)",
    "cash": "현금성자산",
    "operating_margin": "영업이익률",
    "gross_margin": "매출총이익률",
    "net_margin": "순이익률",
}


@dataclass
class EarningsDelta:
    """한 기간의 실적 변화 묶음."""

    subject: str
    period: str
    qoq: list[MetricChange] = field(default_factory=list)
    yoy: list[MetricChange] = field(default_factory=list)

    @property
    def changes(self) -> list[MetricChange]:
        return [*self.yoy, *self.qoq]

    @property
    def major_changes(self) -> list[str]:
        """숫자 나열 대신 글의 중심이 될 변화들. 큰 것부터."""
        significant = [c for c in self.changes if c.is_significant]
        significant.sort(key=_magnitude, reverse=True)
        return [c.describe_change() for c in significant]

    @property
    def fact_ids(self) -> list[str]:
        seen: list[str] = []
        for change in self.changes:
            for fact_id in change.fact_ids:
                if fact_id not in seen:
                    seen.append(fact_id)
        return seen

    @property
    def is_empty(self) -> bool:
        return not self.changes

    def find(self, predicate: str, comparison: str = "YoY") -> MetricChange | None:
        pool = self.yoy if comparison == "YoY" else self.qoq
        return next((c for c in pool if c.predicate == predicate), None)


def _magnitude(change: MetricChange) -> float:
    if change.is_ratio:
        return abs(change.change_pp or 0.0) / 100
    return abs(change.change_pct or 0.0)


def compute_earnings_delta(facts: list[Fact], subject: str) -> EarningsDelta | None:
    """Fact 목록에서 최신 기간의 변화를 계산한다.

    비교 대상 기간이 없으면 None — 없는 비교를 지어내지 않는다.

    회계 항등식을 벗어난 기간에서는 **마진을 계산하지 않는다.**
    순이익이 매출보다 큰 원자료로 비율을 만들면 "순이익률 118%" 같은
    팩에 없던 숫자가 생긴다 (`intelligence/consistency.py`).
    """
    by_period = _index_by_period(facts)
    if not by_period:
        return None

    skip_margins = unreliable_margin_periods(detect_fact_anomalies(facts))

    latest = max(by_period, key=sort_key)
    delta = EarningsDelta(subject=subject, period=latest)

    for comparison, previous in (
        ("QoQ", previous_quarter(latest)),
        ("YoY", previous_year(latest)),
    ):
        if previous is None or previous not in by_period:
            continue
        target = delta.qoq if comparison == "QoQ" else delta.yoy
        target.extend(
            _compare(
                by_period[latest],
                by_period[previous],
                comparison,
                latest,
                previous,
                with_margins=not (skip_margins & {latest, previous}),
            )
        )

    return delta


def _index_by_period(facts: list[Fact]) -> dict[str, dict[str, Fact]]:
    """{period: {predicate: Fact}}. 같은 칸에 둘이 오면 최신 것을 쓴다."""
    indexed: dict[str, dict[str, Fact]] = {}
    for fact in facts:
        if not fact.period_label or fact.value_num is None:
            continue
        slot = indexed.setdefault(fact.period_label, {})
        existing = slot.get(fact.predicate)
        if existing is None or fact.created_at > existing.created_at:
            slot[fact.predicate] = fact
    return indexed


def _compare(
    current: dict[str, Fact],
    previous: dict[str, Fact],
    comparison: str,
    current_period: str,
    previous_period: str,
    *,
    with_margins: bool = True,
) -> list[MetricChange]:
    changes: list[MetricChange] = []

    for predicate in COMPARED:
        now, before = current.get(predicate), previous.get(predicate)
        if now is None or before is None:
            continue
        changes.append(
            MetricChange(
                predicate=predicate,
                comparison=comparison,
                current_period=current_period,
                previous_period=previous_period,
                current=now.value_num,
                previous=before.value_num,
                fact_ids=(now.id, before.id),
                unit=now.unit,
            )
        )

    if with_margins:
        changes.extend(
            _derived_margins(current, previous, comparison, current_period, previous_period)
        )
    return changes


def _derived_margins(
    current: dict[str, Fact],
    previous: dict[str, Fact],
    comparison: str,
    current_period: str,
    previous_period: str,
) -> list[MetricChange]:
    """마진은 저장된 값이 아니라 계산값이다. 계산 근거 Fact 를 모두 남긴다."""
    changes: list[MetricChange] = []

    for name, (numerator, denominator) in DERIVED_MARGINS.items():
        now = _ratio(current.get(numerator), current.get(denominator))
        before = _ratio(previous.get(numerator), previous.get(denominator))
        if now is None or before is None:
            continue
        changes.append(
            MetricChange(
                predicate=name,
                comparison=comparison,
                current_period=current_period,
                previous_period=previous_period,
                current=now,
                previous=before,
                fact_ids=(
                    current[numerator].id,
                    current[denominator].id,
                    previous[numerator].id,
                    previous[denominator].id,
                ),
                unit="ratio",
                is_ratio=True,
            )
        )

    return changes


def _ratio(numerator: Fact | None, denominator: Fact | None) -> float | None:
    if numerator is None or denominator is None:
        return None
    if not denominator.value_num:
        return None
    return numerator.value_num / denominator.value_num
