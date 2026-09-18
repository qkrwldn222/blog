"""SEO Editor (설계서 §51).

제목·설명·키워드·태그만 다듬는다. **팩트 수정 금지.**

LLM 이 "수정 안 했다"고 말하는 것을 믿지 않는다 — 다듬은 제목에 본문에 없는
수치가 들어갔는지 다시 검사하고, 걸리면 SEO 결과를 통째로 버린다.
원래 제목으로 돌아가는 편이 지어낸 숫자가 들어간 제목보다 낫다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from market_blog.config import AppConfig, get_config
from market_blog.llm.client import LLMClient, LLMError, TokenBudgetExceeded
from market_blog.llm.prompts import load_prompt
from market_blog.llm.schemas import ArticleDraft, SeoSuggestion
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.claims import ClaimKind, extract_claims
from market_blog.writing.fact_checker import allowed_values, find_supporting_key
from market_blog.writing.reviewer import Reviewer

logger = logging.getLogger(__name__)

SEO_MAX_TOKENS = 4000


@dataclass
class SeoResult:
    """적용 여부와 이유를 함께 들고 온다."""

    suggestion: SeoSuggestion | None = None
    applied: bool = False
    rejections: list[str] = field(default_factory=list)

    @property
    def title(self) -> str | None:
        return self.suggestion.title if self.applied and self.suggestion else None


class SeoEditor:
    def __init__(
        self,
        client: LLMClient,
        config: AppConfig | None = None,
        reviewer: Reviewer | None = None,
    ) -> None:
        self.client = client
        self.config = config or get_config()
        self.reviewer = reviewer or Reviewer(self.config)

    def edit(self, draft: ArticleDraft, pack: ResearchPack) -> SeoResult:
        result = SeoResult()

        try:
            suggestion = self.client.structured(
                stage="seo",
                system=self._system(),
                user=_user_prompt(draft, pack),
                schema=SeoSuggestion,
                max_tokens=SEO_MAX_TOKENS,
            )
        except TokenBudgetExceeded:
            raise  # 실행 전체를 멈춰야 한다
        except LLMError as exc:
            # SEO 는 부가 단계다 — 실패해도 글은 그대로 나간다.
            logger.warning("SEO 편집 실패, 원래 제목을 유지한다: %s", exc)
            result.rejections.append(f"SEO 호출 실패: {exc}")
            return result

        result.suggestion = suggestion
        result.rejections = self._violations(suggestion, draft, pack)
        result.applied = not result.rejections
        if not result.applied:
            logger.warning("SEO 결과를 버린다: %s", "; ".join(result.rejections))
        return result

    def _system(self) -> str:
        from market_blog.llm.prompts import banned_block

        return "\n\n".join([load_prompt("seo_editor"), banned_block(self.config)])

    def _violations(
        self, suggestion: SeoSuggestion, draft: ArticleDraft, pack: ResearchPack
    ) -> list[str]:
        """금지 표현 + 지어낸 수치를 검사한다."""
        problems: list[str] = []

        for field_name, text in (
            ("title", suggestion.title),
            ("description", suggestion.description),
        ):
            for violation in self.reviewer.check_text(text, where=field_name):
                problems.append(str(violation))

        allowed = allowed_values(pack)
        body = draft.body_text()
        for claim in extract_claims(suggestion.title):
            if claim.kind in (ClaimKind.PERIOD, ClaimKind.DATE):
                continue
            # 본문에 그대로 있는 표기이거나 팩이 보증하는 값이어야 한다.
            if claim.raw in body or find_supporting_key(claim, allowed) is not None:
                continue
            problems.append(f"제목에 근거 없는 수치 {claim.raw!r}")

        return problems


def _user_prompt(draft: ArticleDraft, pack: ResearchPack) -> str:
    sections = "\n\n".join(f"### {s.heading}\n{s.body}" for s in draft.sections)
    return "\n".join(
        [
            f"# 현재 제목: {draft.title}",
            "",
            f"- 자산: {pack.asset.name} ({pack.asset.symbol})",
            f"- 시장: {pack.asset.market.value}",
            f"- 글 유형: {pack.topic.article_type.value}",
            f"- 현재 키워드: {', '.join(draft.keywords) or '없음'}",
            "",
            "## 본문 (수정하지 말 것 — 메타데이터만 다듬는다)",
            "",
            sections,
        ]
    )
