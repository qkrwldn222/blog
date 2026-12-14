"""Commentary Reviewer (설계서 §95) + Writer 규칙 검사.

LLM 이 규칙을 지켰다고 말하는 것을 믿지 않는다. 규칙 기반으로 다시 검사한다.

문제가 있으면 **본문 전체를 다시 생성하지 않고 해당 코멘트만 버린다** (§95).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from market_blog.config import AppConfig, get_config
from market_blog.intelligence.hooks import assertive_hook, uses_hook_word
from market_blog.llm.schemas import ArticleDraft, Comment
from market_blog.writing.claims import extract_claims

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
# **독자는 우리 파이프라인 사정을 알 바가 아니다.**
#
#   ❌ "현재 수집 범위 밖이다"  "별도 데이터가 필요하다"  "매출 수치를 확보하지 못했다"
#   ✅ "회사는 가이던스를 제시하지 않았다"  "원인은 단정할 수 없다"
#
# 위는 우리 사정이고 아래는 시장 사실이다. 앞의 것만 막는다 —
# 인식의 한계를 밝히는 문장(§Writer 규칙 2·10)까지 막으면 글이 단정적으로 변한다.
PIPELINE_LEAK_PATTERNS = (
    re.compile(r"확보하지\s*(못|않)"),
    re.compile(r"수집(된)?\s*(범위|자료|데이터)"),
    re.compile(r"별도\s*(의\s*)?(데이터|자료)가\s*필요"),
    re.compile(r"데이터가\s*부족"),
)

FORECAST_PATTERNS = (
    re.compile(r"(오를|내릴|상승할|하락할)\s*(것이다|것으로 보인다|전망이다|예정이다)"),
    re.compile(r"(무조건|반드시|확실히)\s*(오른다|오를|상승)"),
)

# 수치로 볼 만한 표기 (설계서 §36 의 Hallucination Guard 정규식)
# 수치 판정은 **claims.py 하나만** 쓴다.
# 여기서 따로 정규식을 두면 Fact Checker 와 판정이 갈린다 — 실제로
# `\d[\d,]{2,}` 가 "Form 144" 의 144 를 수치로 읽어 멀쩡한 섹션을 반려했다.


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
    # 근거 없이 "신고가/전고점" 을 제목에 쓴 경우 (설계서 §121 LOW_VALUE_CONTENT)
    UNSUPPORTED_HOOK = "UNSUPPORTED_HOOK"
    # 우리 수집 사정이 본문에 새어 나온 경우
    PIPELINE_LEAK = "PIPELINE_LEAK"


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

    def review_draft(
        self,
        draft: ArticleDraft,
        known_fact_ids: set[str],
        *,
        allowed_hooks: Sequence[str] = (),
    ) -> list[Violation]:
        violations: list[Violation] = []
        violations += self.check_text(draft.title, where="title")
        # 후킹은 제목·요약에서만 검사한다. 본문에 반복해 박는 것은
        # §122 가 막는 키워드 반복이라 애초에 권장하지 않는다.
        violations += self.check_hooks(draft.title, allowed_hooks, where="title")
        violations += self.check_hooks(draft.summary, allowed_hooks, where="summary")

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
            #
            # **팩에 Fact 가 하나도 없으면 이 검사는 의미가 없다.** 시세·거시 기반 글
            # (CRYPTO_UPDATE 등)의 숫자는 Fact 행이 아니라 current_market·macro·
            # price_levels 에서 온다 — 인용할 fact_id 자체가 존재하지 않는다.
            # 그 경우 검증은 Fact Checker 가 맡는다.
            if known_fact_ids and _has_numeric_claim(section.body) and not section.fact_ids:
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

        for regex in PIPELINE_LEAK_PATTERNS:
            match = regex.search(text)
            if match:
                violations.append(
                    Violation(
                        ViolationKind.PIPELINE_LEAK,
                        f"우리 수집 사정을 본문에 쓰고 있다: {match.group(0)!r} "
                        "— 독자가 알 바가 아니다",
                        where,
                    )
                )
                break

        # "신고가 갈 수 있을까?"(질문)는 허용하고 "신고가 간다"(단정)만 막는다.
        assertive = assertive_hook(text)
        if assertive:
            violations.append(
                Violation(
                    ViolationKind.PRICE_FORECAST,
                    f"고점 도달을 단정하고 있다: {assertive!r} — 질문형으로 쓴다",
                    where,
                )
            )

        return violations

    def check_hooks(
        self, text: str, allowed_hooks: Sequence[str], where: str = ""
    ) -> list[Violation]:
        """후킹 표현에 근거가 있는지 본다.

        전고점이 얼마인지 모르면서 "전고점 도달할 수 있을까" 를 쓰면
        독자에게 줄 답이 없다 — 그게 낚시다.
        """
        if not uses_hook_word(text) or allowed_hooks:
            return []
        return [
            Violation(
                ViolationKind.UNSUPPORTED_HOOK,
                "고점 근거가 팩에 없는데 신고가/전고점을 쓰고 있다",
                where,
            )
        ]


def _opening(text: str) -> str:
    """같은 표현 반복 판정용 — 앞부분을 정규화해서 비교한다."""
    cleaned = re.sub(r"[^0-9a-z가-힣\s]", " ", text.lower())
    return " ".join(cleaned.split()[:3])


def _has_numeric_claim(text: str) -> bool:
    """검증 대상 수치가 있는가. 기간·날짜는 수치로 세지 않는다."""
    return any(claim.is_numeric for claim in extract_claims(text))
