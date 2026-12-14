"""Evergreen Queue (설계서 §53).

실시간 소재가 없는 날 쓸 **설명글**. "PER이란?", "DART 공시 읽는 법" 같은 것.

일반 글과 근본적으로 다른 점:

    일반 글  — Research Pack 의 Fact 만 쓸 수 있다. 팩에 없는 숫자는 REJECT.
    설명글   — 참조할 Fact 가 없다. 대신 **구체적 수치를 아예 금지**한다.

두 번째 규칙이 없으면 "현재 국채금리는 4.1%" 같은 문장이 검증 없이 통과한다.
설명글에서 허용되는 숫자는 "PER이 30배라면" 처럼 **가정임이 명시된 예시**뿐이다.

토큰이 남는 날 미리 만들어 두고(§52), 소재가 없는 날 꺼내 쓴다.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from market_blog.config import AppConfig, get_config
from market_blog.domain.enums import ArticleType, Market
from market_blog.llm.client import LLMClient, LLMError, TokenBudgetExceeded
from market_blog.llm.prompts import banned_block, load_prompt, persona_block
from market_blog.llm.schemas import ArticleDraft
from market_blog.writing.claims import ClaimKind, extract_claims
from market_blog.writing.reviewer import Reviewer, Violation, ViolationKind

logger = logging.getLogger(__name__)

EVERGREEN_MAX_TOKENS = 12000

# 숫자 앞뒤에 이런 말이 있으면 "가정임을 밝힌 예시"로 본다.
HYPOTHETICAL_MARKERS = (
    "예를 들어",
    "예를들어",
    "가령",
    "예컨대",
    "이라면",
    "라면",
    "라고 하면",
    "가정",
    "예시",
)

# 시간이 지나면 틀려지는 표현
DATED_PHRASES = ("최근", "요즘", "올해", "작년", "이번 주", "지난주", "현재까지")


@dataclass
class EvergreenResult:
    draft: ArticleDraft | None = None
    topic: str = ""
    violations: list[Violation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.draft is not None and not self.violations and not self.errors


class EvergreenWriter:
    def __init__(
        self,
        client: LLMClient,
        config: AppConfig | None = None,
        reviewer: Reviewer | None = None,
    ) -> None:
        self.client = client
        self.config = config or get_config()
        self.reviewer = reviewer or Reviewer(self.config)

    def topics(self) -> list[str]:
        """`config/topics.yaml` 의 Evergreen 목록."""
        return list(self.config.get("topics.evergreen") or [])

    def write(self, topic: str) -> EvergreenResult:
        result = EvergreenResult(topic=topic)

        try:
            draft = self.client.structured(
                stage="evergreen",
                system=self._system(),
                user=_user_prompt(topic),
                schema=ArticleDraft,
                max_tokens=EVERGREEN_MAX_TOKENS,
            )
        except TokenBudgetExceeded:
            raise  # 실행 전체를 멈춰야 한다
        except LLMError as exc:
            result.errors.append(f"Evergreen 작성 실패: {exc}")
            return result

        result.draft = draft
        result.violations = self.review(draft)
        return result

    def review(self, draft: ArticleDraft) -> list[Violation]:
        """설명글 전용 검사.

        Fact 가 없으므로 Fact Checker 를 쓸 수 없다. 대신 구체적 수치가
        들어갔는지, 날짜에 기대는 표현이 있는지를 본다.
        """
        violations: list[Violation] = []
        violations += self.reviewer.check_text(draft.title, where="title")

        for section in draft.sections:
            where = section.heading
            violations += self.reviewer.check_text(section.body, where=where)
            violations += _unhedged_numbers(section.body, where)
            violations += _dated_language(section.body, where)

        return violations

    def _system(self) -> str:
        return "\n\n".join(
            [load_prompt("evergreen"), persona_block(self.config), banned_block(self.config)]
        )


def _user_prompt(topic: str) -> str:
    return "\n".join(
        [
            f"# 설명할 주제: {topic}",
            "",
            "투자를 막 시작한 사람이 이 글 하나로 개념을 잡을 수 있게 쓴다.",
            "구체적인 수치를 쓰지 않는다. 예시 숫자는 가정임을 분명히 밝힌다.",
        ]
    )


def _unhedged_numbers(text: str, where: str) -> list[Violation]:
    """가정임을 밝히지 않은 구체적 수치를 잡는다."""
    violations: list[Violation] = []

    for sentence in re.split(r"(?<=[.!?])\s+|(?<=다\.)\s*", text):
        if not sentence.strip():
            continue
        claims = [
            c for c in extract_claims(sentence) if c.kind not in (ClaimKind.PERIOD, ClaimKind.DATE)
        ]
        if not claims:
            continue
        if any(marker in sentence for marker in HYPOTHETICAL_MARKERS):
            continue
        numbers = ", ".join(c.raw for c in claims)
        violations.append(
            Violation(
                ViolationKind.UNSOURCED_NUMBER,
                f"가정임을 밝히지 않은 수치 {numbers} — 설명글에는 실제 수치를 쓸 수 없다",
                where,
            )
        )

    return violations


def _dated_language(text: str, where: str) -> list[Violation]:
    """시간이 지나면 틀려지는 표현. Evergreen 은 언제 읽어도 유효해야 한다."""
    found = [phrase for phrase in DATED_PHRASES if phrase in text]
    if not found:
        return []
    return [
        Violation(
            ViolationKind.BANNED_PHRASE,
            f"시간에 의존하는 표현 {', '.join(found)} — 설명글은 언제 읽어도 유효해야 한다",
            where,
        )
    ]


def evergreen_article_meta(market: Market = Market.GLOBAL) -> tuple[ArticleType, Market]:
    """설명글은 특정 시장에 속하지 않는다."""
    return ArticleType.EDUCATION, market
