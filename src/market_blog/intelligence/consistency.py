"""재무 Fact 의 내부 정합성 검사.

원자료가 **틀렸다고 단정하지 않는다.** 일회성 이익으로 순이익이 매출을 넘는 일은
실제로 있다. 그래서 여기서 하는 일은 글을 막는 것이 아니라,

1. "확인이 필요한 항목"으로 드러내고 (`unknowns`)
2. 그 기간의 **파생 마진을 계산하지 않는 것**이다.

두 번째가 핵심이다. 순이익이 매출보다 크면 순이익률이 118% 로 계산되는데,
이 값은 Fact 가 아니라 우리가 만들어낸 숫자다. 원자료가 이상할 때
**이상한 파생값까지 만들어 글에 싣는 것**이 진짜 사고다.

실제 사례: SK하이닉스 2026-Q2 는 DART 응답 자체가 순이익 93.9조 > 매출 79.3조다
(누적으로도 134.3조 > 131.9조). 추출 오류가 아니라 원자료가 그렇다.
"""

from __future__ import annotations

from dataclasses import dataclass

from market_blog.domain.fact import Fact

# (항목, 이보다 클 수 없는 기준 항목, 설명)
# 회계 항등식상 상위 항목을 넘을 수 없는 관계만 넣는다.
IDENTITY_RULES: tuple[tuple[str, str, str], ...] = (
    ("gross_profit", "revenue", "매출총이익이 매출보다 크다"),
    ("operating_income", "revenue", "영업이익이 매출보다 크다"),
    ("net_income", "revenue", "순이익이 매출보다 크다"),
)

# 반올림·단위 오차로 인한 오탐을 막는다. 이 비율까지는 넘어도 위반으로 보지 않는다.
TOLERANCE = 0.001


@dataclass(frozen=True)
class FactAnomaly:
    """한 기간 안에서 회계 항등식을 벗어난 항목."""

    period_label: str
    predicate: str
    reference: str
    text: str
    fact_ids: tuple[str, ...]

    def describe(self) -> str:
        return f"{self.text} ({self.period_label}) — 원자료 확인 필요"


def detect_fact_anomalies(facts: list[Fact]) -> list[FactAnomaly]:
    """기간별로 회계 항등식을 확인한다. 위반은 '틀림'이 아니라 '확인 필요'다."""
    by_period: dict[str, dict[str, Fact]] = {}
    for fact in facts:
        if fact.period_label and fact.value_num is not None:
            by_period.setdefault(fact.period_label, {})[fact.predicate] = fact

    anomalies: list[FactAnomaly] = []
    for period in sorted(by_period, reverse=True):
        entries = by_period[period]
        for predicate, reference, text in IDENTITY_RULES:
            value, base = entries.get(predicate), entries.get(reference)
            if value is None or base is None:
                continue
            # 매출이 음수/0 이면 비교 자체가 의미 없다.
            if base.value_num is None or base.value_num <= 0:
                continue
            if value.value_num is None:
                continue
            if value.value_num > base.value_num * (1 + TOLERANCE):
                anomalies.append(
                    FactAnomaly(
                        period_label=period,
                        predicate=predicate,
                        reference=reference,
                        text=text,
                        fact_ids=(value.id, base.id),
                    )
                )

    return anomalies


def unreliable_margin_periods(anomalies: list[FactAnomaly]) -> set[str]:
    """파생 마진을 계산하면 안 되는 기간.

    분자가 분모를 넘은 기간에서 비율을 만들면 "순이익률 118%" 같은
    **팩에 없던 숫자**가 생긴다.
    """
    return {anomaly.period_label for anomaly in anomalies}
