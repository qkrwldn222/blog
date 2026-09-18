"""Research Planner (설계서 §48).

질문: **"이 글에 필요한 Fact 는 무엇인가?"**

V1 은 규칙 기반이다. Article Type 별로 필요한 데이터를 정의해 두고,
실제로 확보된 것과 대조해 부족한 항목을 `unknowns` 로 넘긴다.

이 목록이 있어야 "없는 걸 모른 채 쓰는 글"과 "없다고 밝히고 쓰는 글"을 구분할 수 있다.
나중에 LLM 기반 Planner 로 바꾸더라도 출력 형태는 유지한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from market_blog.domain.enums import ArticleType

# Article Type → 필요한 Fact predicate
REQUIRED_FACTS: dict[ArticleType, tuple[str, ...]] = {
    ArticleType.EARNINGS: ("revenue", "operating_income", "net_income", "eps"),
    ArticleType.WHAT_CHANGED: ("revenue", "operating_income"),
    ArticleType.EVENT: (),
    ArticleType.COMPANY_UPDATE: ("revenue",),
    ArticleType.DEEP_DIVE: ("revenue", "operating_income", "operating_cash_flow"),
    ArticleType.CRYPTO_UPDATE: (),
    ArticleType.MACRO: (),
    ArticleType.DAILY_MARKET: (),
    ArticleType.WEEKLY_SCHEDULE: (),
    ArticleType.EDUCATION: (),
}

# Article Type → 필요한 비교 기간
REQUIRED_COMPARISONS: dict[ArticleType, tuple[str, ...]] = {
    ArticleType.EARNINGS: ("QoQ", "YoY"),
    ArticleType.WHAT_CHANGED: ("QoQ",),
}

# Article Type → 가격 반응이 글의 핵심인가
NEEDS_PRICE_REACTION = frozenset(
    {
        ArticleType.EVENT,
        ArticleType.EARNINGS,
        ArticleType.WHAT_CHANGED,
        ArticleType.CRYPTO_UPDATE,
        ArticleType.DAILY_MARKET,
    }
)

# 사람이 읽는 항목명 (unknowns 문구에 쓴다)
FACT_LABELS = {
    "revenue": "매출",
    "operating_income": "영업이익",
    "net_income": "순이익",
    "eps": "EPS",
    "gross_profit": "매출총이익",
    "operating_cash_flow": "영업활동 현금흐름",
    "capex": "설비투자",
    "cash": "현금성자산",
}


@dataclass
class ResearchPlan:
    """이 글을 쓰려면 무엇이 있어야 하는가."""

    article_type: ArticleType
    required_facts: tuple[str, ...] = ()
    required_comparisons: tuple[str, ...] = ()
    needs_price_reaction: bool = False
    needs_previous_article: bool = False
    macro_series: tuple[str, ...] = field(default_factory=tuple)

    def missing_facts(self, available: set[str]) -> list[str]:
        return [p for p in self.required_facts if p not in available]

    def describe_missing(self, available: set[str]) -> list[str]:
        """부족한 항목을 '확인 필요' 문장으로 만든다."""
        return [
            f"{FACT_LABELS.get(p, p)} 수치를 확보하지 못했다" for p in self.missing_facts(available)
        ]


def plan_research(
    article_type: ArticleType,
    *,
    needs_previous_article: bool = False,
    macro_series: tuple[str, ...] = (),
) -> ResearchPlan:
    return ResearchPlan(
        article_type=article_type,
        required_facts=REQUIRED_FACTS.get(article_type, ()),
        required_comparisons=REQUIRED_COMPARISONS.get(article_type, ()),
        needs_price_reaction=article_type in NEEDS_PRICE_REACTION,
        needs_previous_article=needs_previous_article,
        macro_series=macro_series,
    )
