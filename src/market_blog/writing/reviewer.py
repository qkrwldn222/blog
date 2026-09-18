"""Commentary Reviewer (설계서 §95) + Writer 규칙 검사.

LLM 이 규칙을 지켰다고 말하는 것을 믿지 않는다. 규칙 기반으로 다시 검사한다.

문제가 있으면 **본문 전체를 다시 생성하지 않고 해당 코멘트만 버린다** (§95).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum

from market_blog.config import AppConfig, get_config
from market_blog.llm.schemas import ArticleDraft, Comment

# 어떤 경우에도 허용하지 않는 표현 (config 와 별개로 코드에 박아 둔다).
HARD_BANNED = (
    "지금 매수",
    "지금 매도",
    "매수 추천",
    "매도 추천",
    "목표가",
    "손절가",
    "풀매수",
    "몰빵",
)

# 가격의 원인을 단정하는 표현
CAUSAL_PATTERNS = (
    re.compile(r"때문에\s*(주가|가격|시세)?\s*(가|는)?\s*(급등|급락|올랐|떨어|하락|상승)"),
    re.compile(r"(주가|가격)[^.]{0,20}(때문에|탓에|덕분에)"),
    re.compile(r"원인은\s"),
)

# 미래 가격 예측
FORECAST_PATTERNS = (
    re.compile(r"(오를|내릴|상승할|하락할)\s*(것이다|것으로 보인다|전망이다|예정이다)"),
    re.compile(r"(무조건|반드시|확실히)\s*(오른다|오를|상승)"),
)

# 수치로 볼 만한 표기 (설계서 §36 의 Hallucination Guard 정규식)
NUMBER_PATTERN = re.compile(r"[-+]?\d+(?:\.\d+)?%|\$[\d,.]+|₩[\d,.]+|\d+억|\d+조|\d[\d,]{2,}")


class ViolationKind(StrEnum):
    BANNED_PHRASE = "BANNED_PHRASE"
    FABRICATED_EXPERIENCE = "FABRICATED_EXPERIENCE"
    CAUSAL_CLAIM = "CAUSAL_CLAIM"
    PRICE_FORECAST = "PRICE_FORECAST"
    NO_FACT_REFERENCE = "NO_FACT_REFERENCE"
    UNKNOWN_FACT_ID = "UNKNOWN_FACT_ID"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    UNKNOWN_HEADING = "UNKNOWN_HEADING"
    DUPLICATE_PHRASING = "DUPLICATE_PHRASING"
    UNSOURCED_NUMBER = "UNSOURCED_NUMBER"


@dataclass(frozen=True)
class Violation:
    kind: ViolationKind
    detail: str
    where: str = ""

    def __str__(self) -> str:
        location = f" ({self.where})" if self.where else ""
        return f"{self.kind.value}{location}: {self.detail}"


@dataclass
class ReviewResult:
    accepted: list[Comment] = field(default_factory=list)
    rejected: list[tuple[Comment, Violation]] = field(default_factory=list)
    draft_violations: list[Violation] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return not self.rejected and not self.draft_violations

    def reasons(self) -> list[str]:
        return [str(v) for _, v in self.rejected] + [str(v) for v in self.draft_violations]


class Reviewer:
    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or get_config()
        banned = self.config.get("writing.banned") or {}
        self.banned_phrases = tuple(banned.get("phrases") or ()) + HARD_BANNED
        self.fabricated = tuple(banned.get("fabricated_experience_patterns") or ())
        commentary = self.config.get("writing.commentary") or {}
        self.min_confidence = float(commentary.get("min_confidence", 0.5))
        self.max_comments = int((commentary.get("density") or {}).get("max", 5))
        self.require_fact = bool(commentary.get("require_fact_reference", True))

    # --- 본문 ---

    def review_draft(self, draft: ArticleDraft, known_fact_ids: set[str]) -> list[Violation]:
        violations: list[Violation] = []
        violations += self.check_text(draft.title, where="title")

        for section in draft.sections:
            where = section.heading
            violations += self.check_text(section.body, where=where)
            unknown = set(section.fact_ids) - known_fact_ids
            if unknown:
                violations.append(
                    Violation(
                        ViolationKind.UNKNOWN_FACT_ID,
                        f"Research Pack 에 없는 fact_id: {sorted(unknown)}",
                        where,
                    )
                )
            # 수치가 있는데 근거가 없는 섹션은 Fact Checker(Step 10) 전에 미리 잡는다.
            if NUMBER_PATTERN.search(section.body) and not section.fact_ids:
                violations.append(
                    Violation(
                        ViolationKind.UNSOURCED_NUMBER,
                        "수치가 있는 섹션인데 참조한 fact_id 가 없다",
                        where,
                    )
                )

        return violations

    # --- 코멘트 ---

    def review_comments(
        self,
        comments: list[Comment],
        draft: ArticleDraft,
        known_fact_ids: set[str],
    ) -> ReviewResult:
        result = ReviewResult()
        headings = {s.heading for s in draft.sections}
        seen_openings: set[str] = set()

        for comment in comments:
            violation = self._check_comment(comment, headings, known_fact_ids, seen_openings)
            if violation is not None:
                result.rejected.append((comment, violation))
                continue
            seen_openings.add(_opening(comment.text))
            result.accepted.append(comment)

        # 개수 상한 — 코멘트가 많아지면 오히려 AI 티가 난다 (§87).
        if len(result.accepted) > self.max_comments:
            for extra in result.accepted[self.max_comments :]:
                result.rejected.append(
                    (
                        extra,
                        Violation(
                            ViolationKind.DUPLICATE_PHRASING,
                            f"코멘트 상한 {self.max_comments}개 초과",
                        ),
                    )
                )
            result.accepted = result.accepted[: self.max_comments]

        return result

    def _check_comment(
        self,
        comment: Comment,
        headings: set[str],
        known_fact_ids: set[str],
        seen_openings: set[str],
    ) -> Violation | None:
        where = comment.type.value

        if comment.confidence < self.min_confidence:
            return Violation(
                ViolationKind.LOW_CONFIDENCE,
                f"confidence {comment.confidence:.2f} < {self.min_confidence}",
                where,
            )

        text_violations = self.check_text(comment.text, where=where)
        if text_violations:
            return text_violations[0]

        if self.require_fact and not comment.fact_ids:
            return Violation(ViolationKind.NO_FACT_REFERENCE, "참조한 fact_id 가 없다", where)

        unknown = set(comment.fact_ids) - known_fact_ids
        if unknown:
            return Violation(
                ViolationKind.UNKNOWN_FACT_ID,
                f"Research Pack 에 없는 fact_id: {sorted(unknown)}",
                where,
            )

        if comment.after_heading not in headings:
            return Violation(
                ViolationKind.UNKNOWN_HEADING,
                f"글에 없는 섹션을 가리킨다: {comment.after_heading!r}",
                where,
            )

        if _opening(comment.text) in seen_openings:
            return Violation(
                ViolationKind.DUPLICATE_PHRASING, "같은 글에서 같은 표현으로 시작한다", where
            )

        return None

    # --- 공통 텍스트 검사 ---

    def check_text(self, text: str, where: str = "") -> list[Violation]:
        """금지 표현·인과 단정·가격 예측을 검사한다. 본문/코멘트/SEO 제목에 공통으로 쓴다."""
        violations: list[Violation] = []

        for phrase in self.banned_phrases:
            if phrase and phrase in text:
                violations.append(
                    Violation(ViolationKind.BANNED_PHRASE, f"금지 표현 {phrase!r}", where)
                )

        for pattern in self.fabricated:
            if pattern and pattern in text:
                violations.append(
                    Violation(
                        ViolationKind.FABRICATED_EXPERIENCE,
                        f"지어낸 투자 경험 {pattern!r}",
                        where,
                    )
                )

        for regex in CAUSAL_PATTERNS:
            if regex.search(text):
                violations.append(
                    Violation(
                        ViolationKind.CAUSAL_CLAIM,
                        "가격 움직임의 원인을 단정하고 있다",
                        where,
                    )
                )
                break

        for regex in FORECAST_PATTERNS:
            if regex.search(text):
                violations.append(
                    Violation(ViolationKind.PRICE_FORECAST, "미래 가격을 예측하고 있다", where)
                )
                break

        return violations


def _opening(text: str) -> str:
    """같은 표현 반복 판정용 — 앞부분을 정규화해서 비교한다."""
    cleaned = re.sub(r"[^0-9a-z가-힣\s]", " ", text.lower())
    return " ".join(cleaned.split()[:3])
