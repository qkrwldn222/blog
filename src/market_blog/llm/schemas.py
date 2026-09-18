"""LLM 출력 스키마.

설계 규칙: **LLM output 은 문자열 그대로 신뢰하지 않는다.**
모든 응답은 이 Pydantic 모델로 검증된 뒤에야 다음 단계로 넘어간다.

`extra="forbid"` 라서 모델이 없는 필드를 지어내면 검증에서 걸린다.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from market_blog.domain.enums import CommentaryType


class LLMModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ArticleSection(LLMModel):
    """글의 한 섹션. heading 은 `## ` 없이 제목만."""

    heading: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1)
    # 이 섹션이 근거로 삼은 Fact. 수치가 있는 섹션은 비어 있으면 안 된다.
    fact_ids: list[str] = Field(default_factory=list)


class ArticleDraft(LLMModel):
    """Core Writer 의 출력. 코멘트는 아직 없다."""

    title: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
    summary: str = Field(min_length=1, max_length=400)
    sections: list[ArticleSection] = Field(min_length=1)
    keywords: list[str] = Field(default_factory=list, max_length=12)
    data_basis: list[str] = Field(
        default_factory=list,
        description="가격 기준시각, 실적 기준기간 등 '데이터 기준' 섹션에 들어갈 항목",
    )

    def all_fact_ids(self) -> set[str]:
        return {fid for section in self.sections for fid in section.fact_ids}

    def body_text(self) -> str:
        return "\n".join(section.body for section in self.sections)


class Comment(LLMModel):
    """Editorial Commentary 한 줄 (설계서 §85)."""

    type: CommentaryType
    # 어느 섹션 뒤에 붙일지. Writer 가 만든 heading 과 일치해야 한다.
    after_heading: str = Field(min_length=1)
    text: str = Field(min_length=1, max_length=600)
    confidence: float = Field(ge=0.0, le=1.0)
    # 최소 1개 이상의 근거가 있어야 한다 (§94). 검증은 CommentaryReviewer 가 한다.
    fact_ids: list[str] = Field(default_factory=list)


class CommentarySet(LLMModel):
    comments: list[Comment] = Field(default_factory=list)


class SeoSuggestion(LLMModel):
    """SEO Editor 출력 (설계서 §51). 팩트는 수정하지 않는다."""

    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=200)
    keywords: list[str] = Field(default_factory=list, max_length=12)
    tags: list[str] = Field(default_factory=list, max_length=12)
