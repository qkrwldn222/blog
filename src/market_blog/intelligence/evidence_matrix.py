"""Evidence Matrix (설계서 §8).

한 사건에 대해 긍정/부정/미확인 근거를 **분리해서** 보관한다.
글이 한 방향으로 몰려가는 것을 막는 장치다.

각 근거는 반드시 Fact id 를 참조한다. 근거 없는 주장은 만들지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from market_blog.intelligence.earnings_delta import EarningsDelta, MetricChange
from market_blog.intelligence.price_reaction import PriceReaction


class EvidenceKind(StrEnum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    UNKNOWN = "UNKNOWN"


# 항목별로 "증가가 좋은가". CapEx 증가는 성장 투자일 수도, 비용 부담일 수도 있어
# 단정하지 않고 주의 항목으로 본다.
_GOOD_WHEN_UP = {
    "revenue": True,
    "operating_income": True,
    "net_income": True,
    "eps": True,
    "gross_profit": True,
    "operating_cash_flow": True,
    "cash": True,
    "operating_margin": True,
    "gross_margin": True,
    "net_margin": True,
}
_ALWAYS_WATCH = {"capex"}


@dataclass(frozen=True)
class Evidence:
    kind: EvidenceKind
    text: str
    fact_ids: tuple[str, ...] = ()
    predicate: str | None = None

    @property
    def is_sourced(self) -> bool:
        return bool(self.fact_ids)


@dataclass
class EvidenceMatrix:
    positive: list[Evidence] = field(default_factory=list)
    negative: list[Evidence] = field(default_factory=list)
    unknowns: list[Evidence] = field(default_factory=list)

    @property
    def is_one_sided(self) -> bool:
        """한쪽 근거만 있으면 글이 편향될 위험이 있다 — Writer 에게 알린다."""
        return bool(self.positive) != bool(self.negative)

    @property
    def is_empty(self) -> bool:
        return not (self.positive or self.negative or self.unknowns)

    def all_fact_ids(self) -> list[str]:
        seen: list[str] = []
        for item in (*self.positive, *self.negative, *self.unknowns):
            for fact_id in item.fact_ids:
                if fact_id not in seen:
                    seen.append(fact_id)
        return seen

    def add_unknown(self, text: str) -> None:
        self.unknowns.append(Evidence(EvidenceKind.UNKNOWN, text))


def build_evidence_matrix(
    delta: EarningsDelta | None = None,
    reaction: PriceReaction | None = None,
    *,
    missing_data: list[str] | None = None,
) -> EvidenceMatrix:
    """실적 변화와 시장 반응에서 근거를 분류한다."""
    matrix = EvidenceMatrix()

    if delta is not None:
        for change in delta.changes:
            if not change.is_significant:
                continue
            _classify(matrix, change)

    if reaction is not None and reaction.has_data:
        _add_price_evidence(matrix, reaction)

    # **수집 한계는 unknowns 가 아니다.**
    # "매출 수치를 확보하지 못했다" 는 우리 파이프라인 사정이지 시장 이야기가 아니다.
    # unknowns 는 Writer 가 "확인이 필요하다" 로 본문에 쓰는 자리라,
    # 여기에 넣으면 독자가 알 바 아닌 내부 사정이 글에 실린다.
    # 부족한 항목은 `pack.missing_data` 로 따로 전달돼 운영자와 차단 판정만 본다.

    return matrix


def _classify(matrix: EvidenceMatrix, change: MetricChange) -> None:
    text = change.describe_change()
    evidence_args = {"fact_ids": change.fact_ids, "predicate": change.predicate}

    if change.predicate in _ALWAYS_WATCH:
        # CapEx 급증은 좋다/나쁘다를 단정하지 않는다.
        matrix.unknowns.append(
            Evidence(
                EvidenceKind.UNKNOWN,
                f"{text} — 성장 투자인지 비용 부담인지는 추가 확인이 필요하다",
                **evidence_args,
            )
        )
        return

    good_when_up = _GOOD_WHEN_UP.get(change.predicate)
    if good_when_up is None:
        matrix.unknowns.append(Evidence(EvidenceKind.UNKNOWN, text, **evidence_args))
        return

    improving = (change.direction == "UP") == good_when_up
    if change.direction == "FLAT":
        return
    if improving:
        matrix.positive.append(Evidence(EvidenceKind.POSITIVE, text, **evidence_args))
    else:
        matrix.negative.append(Evidence(EvidenceKind.NEGATIVE, text, **evidence_args))


def _add_price_evidence(matrix: EvidenceMatrix, reaction: PriceReaction) -> None:
    """가격 반응은 사실로만 기록한다. 원인을 붙이지 않는다."""
    immediate = reaction.immediate_return
    if immediate is None:
        return

    # 주가 방향을 긍정/부정 '근거'로 분류하지 않는다 — 그건 해석이다.
    matrix.add_unknown(
        f"사건 당일 주가는 {immediate:+.1%} 움직였다 — "
        "이 움직임이 어떤 요인을 반영한 것인지는 단정할 수 없다"
    )
