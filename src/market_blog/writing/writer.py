"""Core Writer + Commentary Engine + Merge (설계서 §96).

    Research Pack → Core Writer → Commentary Engine → Commentary Merge → (Fact Checker)

Writer 는 Research Pack 만 받는다. 인터넷 접근도, 다른 자료도 주지 않는다.
Commentary Reviewer 에서 걸린 코멘트는 버리고 본문은 다시 만들지 않는다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from market_blog.config import AppConfig, get_config
from market_blog.domain.enums import ArticleType
from market_blog.llm.client import LLMClient, LLMError, TokenBudgetExceeded
from market_blog.llm.prompts import commentary_system, writer_system
from market_blog.llm.schemas import ArticleDraft, Comment, CommentarySet
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.reviewer import Reviewer, ReviewResult

logger = logging.getLogger(__name__)

WRITER_MAX_TOKENS = 15000
COMMENTARY_MAX_TOKENS = 8000


@dataclass
class WriteResult:
    """생성 결과. 실패해도 이유를 들고 돌아온다."""

    draft: ArticleDraft | None = None
    comments: list[Comment] = field(default_factory=list)
    review: ReviewResult = field(default_factory=ReviewResult)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.draft is not None and not self.errors

    @property
    def blocked_by_draft(self) -> bool:
        """본문 자체가 규칙을 어겼으면 코멘트 문제와 달리 글을 낼 수 없다."""
        return bool(self.review.draft_violations)


class ArticleWriter:
    def __init__(
        self,
        client: LLMClient,
        config: AppConfig | None = None,
        reviewer: Reviewer | None = None,
    ) -> None:
        self.client = client
        self.config = config or get_config()
        self.reviewer = reviewer or Reviewer(self.config)

    def write(self, pack: ResearchPack) -> WriteResult:
        """Research Pack 하나로 초안 + 코멘트를 만든다."""
        result = WriteResult()

        if not pack.is_writable:
            reasons = ", ".join(r.value for r in pack.blocking_reasons)
            result.errors.append(f"Research Pack 이 작성 불가 상태다: {reasons}")
            return result

        try:
            draft = self.client.structured(
                stage="writer",
                system=writer_system(self.config),
                user=_writer_user_prompt(pack),
                schema=ArticleDraft,
                max_tokens=int(self.config.get("app.llm.writer.max_tokens", WRITER_MAX_TOKENS)),
            )
        except TokenBudgetExceeded:
            # 예산 소진은 이 글 하나의 문제가 아니라 실행 전체의 문제다.
            # 여기서 삼키면 남은 글까지 계속 시도하게 된다.
            raise
        except LLMError as exc:
            result.errors.append(f"Writer 실패: {exc}")
            return result

        known_facts = pack.fact_ids()
        result.draft = draft
        result.review.draft_violations = self.reviewer.review_draft(
            draft, known_facts, allowed_hooks=[h.kind for h in pack.title_hooks]
        )
        if result.review.draft_violations:
            # 본문이 규칙을 어겼으면 코멘트를 붙이지 않는다.
            result.errors.extend(str(v) for v in result.review.draft_violations)
            return result

        if not self._commentary_enabled():
            return result

        try:
            commentary = self.client.structured(
                stage="commentary",
                system=commentary_system(self.config),
                user=_commentary_user_prompt(pack, draft),
                schema=CommentarySet,
                max_tokens=int(self.config.get("app.llm.review.max_tokens", COMMENTARY_MAX_TOKENS)),
            )
        except TokenBudgetExceeded:
            raise
        except LLMError as exc:
            # 코멘트는 부가 요소다 — 실패해도 본문은 살린다.
            logger.warning("commentary 생성 실패, 본문만 사용한다: %s", exc)
            return result

        review = self.reviewer.review_comments(
            commentary.comments, draft, pack.evidence_ids()
        )
        result.review.accepted = review.accepted
        result.review.rejected = review.rejected
        result.comments = review.accepted
        return result

    def _commentary_enabled(self) -> bool:
        return bool((self.config.get("writing.commentary") or {}).get("enabled", True))


# --- 프롬프트 조립 (user 메시지 — 요청마다 다르므로 캐시 뒤에 온다) ---


def _writer_user_prompt(pack: ResearchPack) -> str:
    guidance = _article_type_guidance(pack.topic.article_type)
    notes: list[str] = []

    if pack.is_one_sided:
        notes.append(
            "주의: 한쪽 방향 근거만 확보됐다. 반대 근거가 없다는 점을 글에서 솔직히 드러낸다."
        )
    if pack.previous_article_summary:
        notes.append(
            "이 종목으로 이전에 쓴 글이 있다. 같은 내용을 반복하지 말고 "
            "'지난번 이후 달라진 점'을 중심에 둔다."
        )
    if pack.current_market.is_stale:
        notes.append("현재 시세가 낡았다. 가격을 최신 정보처럼 쓰지 않는다.")
    if pack.unknowns:
        notes.append("unknowns 항목은 '확인이 필요하다'로 다룬다. 추정하지 않는다.")

    parts = [
        f"# 작성 요청: {pack.topic.article_type.value}",
        "",
        guidance,
        "",
        "## Research Pack",
        "",
        "```json",
        pack.to_prompt_json(),
        "```",
    ]
    if notes:
        parts += ["", "## 이 글에서 특히 주의할 점", ""] + [f"- {n}" for n in notes]
    return "\n".join(parts)


def _commentary_user_prompt(pack: ResearchPack, draft: ArticleDraft) -> str:
    sections = "\n\n".join(f"### {s.heading}\n{s.body}" for s in draft.sections)
    evidence = {
        "positive_evidence": [e.model_dump() for e in pack.positive_evidence],
        "negative_evidence": [e.model_dump() for e in pack.negative_evidence],
        "unknowns": [e.model_dump() for e in pack.unknowns],
        "financial_changes": pack.financial_changes.model_dump(),
        "price_reaction": pack.price_reaction.model_dump(),
        "facts": [f.model_dump(mode="json") for f in pack.facts],
        "previous_article_summary": pack.previous_article_summary,
    }
    import json

    return "\n".join(
        [
            f"# 코멘트를 붙일 글: {draft.title}",
            "",
            "## 본문",
            "",
            sections,
            "",
            "## 사용 가능한 근거",
            "",
            "```json",
            json.dumps(evidence, ensure_ascii=False, indent=2, default=str),
            "```",
            "",
            "`after_heading` 에는 위 본문에 실제로 있는 섹션 제목만 쓴다.",
        ]
    )


_TYPE_GUIDANCE: dict[ArticleType, str] = {
    ArticleType.WHAT_CHANGED: (
        "이 글의 중심은 '지난번과 비교해 무엇이 달라졌는가'다. "
        "최신 뉴스 요약이 아니라 변화를 설명한다."
    ),
    ArticleType.EARNINGS: (
        "숫자를 나열하지 말고 `financial_changes.major_changes` 를 중심으로 설명한다. "
        "전년 동기 대비와 전분기 대비를 분명히 구분한다."
    ),
    ArticleType.EVENT: (
        "무슨 일이 있었는지와 시장이 어떻게 반응했는지를 연결한다. 인과를 단정하지 않는다."
    ),
    ArticleType.CRYPTO_UPDATE: "네트워크·ETF·규제 등 어떤 변화인지 분명히 한다.",
    ArticleType.MACRO: "지표가 무엇을 뜻하는지 초보자도 알 수 있게 설명한다.",
    ArticleType.DAILY_MARKET: "지수와 주요 종목 움직임을 사실 위주로 정리한다.",
}


def _article_type_guidance(article_type: ArticleType) -> str:
    return _TYPE_GUIDANCE.get(article_type, "핵심 요약으로 시작해 사실 위주로 정리한다.")


def merge_comments(draft: ArticleDraft, comments: list[Comment], style: str = "B") -> str:
    """본문에 코멘트를 합쳐 Markdown 본문을 만든다 (설계서 §98).

    Style A — `💬` 표시로 사실과 의견을 분리
    Style B — 본문에 자연스럽게 이어 붙임 (기본값)
    Style C — 인용 박스
    """
    by_heading: dict[str, list[Comment]] = {}
    for comment in comments:
        by_heading.setdefault(comment.after_heading, []).append(comment)

    blocks: list[str] = []
    for section in draft.sections:
        blocks.append(f"## {section.heading}\n\n{section.body.strip()}")
        for comment in by_heading.get(section.heading, []):
            blocks.append(_render_comment(comment, style))

    return "\n\n".join(blocks)


def _render_comment(comment: Comment, style: str) -> str:
    text = comment.text.strip()
    if style == "A":
        return f"💬 {text}"
    if style == "C":
        return f"> **[Editor Note]**\n>\n> {text}"
    return text  # Style B — 본문에 그대로 이어진다
