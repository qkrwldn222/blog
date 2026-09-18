"""글 생성 파이프라인 (설계서 §96).

    Research Pack → Core Writer → Commentary → Merge → Fact Checker → SEO Editor → 저장

CLI 여러 곳(`generate`, `article`, `daily`)에서 같은 순서를 쓰므로 한 곳에 모은다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from market_blog.config import AppConfig, get_config
from market_blog.llm.client import LLMClient
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.fact_checker import FactChecker, FactCheckReport
from market_blog.writing.publisher import PublishResult, publish
from market_blog.writing.seo import SeoEditor, SeoResult
from market_blog.writing.writer import ArticleWriter, WriteResult


@dataclass
class PipelineOutcome:
    """한 편의 글이 어디까지 갔는지."""

    pack: ResearchPack
    write: WriteResult | None = None
    report: FactCheckReport | None = None
    seo: SeoResult | None = None
    published: PublishResult | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def is_ready(self) -> bool:
        return self.published is not None and self.published.is_ready

    def summary(self) -> str:
        if self.errors:
            return f"실패: {self.errors[0]}"
        if self.published is None:
            return "저장되지 않음"
        status = self.published.status.value
        confidence = self.report.confidence if self.report else 0.0
        return f"{status} (신뢰도 {confidence:.2f})"


class ArticlePipeline:
    def __init__(
        self,
        client: LLMClient,
        config: AppConfig | None = None,
        *,
        use_seo: bool = True,
    ) -> None:
        self.config = config or get_config()
        self.writer = ArticleWriter(client, self.config)
        self.checker = FactChecker(self.config)
        self.seo_editor = SeoEditor(client, self.config) if use_seo else None

    def run(
        self,
        session,  # noqa: ANN001
        pack: ResearchPack,
        *,
        output_root: Path | None = None,
    ) -> PipelineOutcome:
        outcome = PipelineOutcome(pack=pack)

        write = self.writer.write(pack)
        outcome.write = write
        if not write.ok or write.draft is None:
            outcome.errors = write.errors
            return outcome

        outcome.report = self.checker.check(write.draft, pack, write.comments)

        # SEO 는 팩트체크를 통과한 글에만 적용한다 — 떨어질 글의 제목을 다듬을 이유가 없다.
        suggestion = None
        if self.seo_editor is not None and outcome.report.passed:
            outcome.seo = self.seo_editor.edit(write.draft, pack)
            suggestion = outcome.seo.suggestion if outcome.seo.applied else None

        outcome.published = publish(
            session,
            write.draft,
            write.comments,
            pack,
            outcome.report,
            config=self.config,
            output_root=output_root,
            seo=suggestion,
        )
        return outcome
