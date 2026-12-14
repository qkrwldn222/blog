"""SEO Editor + Markdown Export + 파이프라인 (Step 11)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.base import utcnow
from market_blog.domain.enums import ArticleStatus, SourceTier
from market_blog.llm import FakeLLMClient
from market_blog.llm.schemas import ArticleSection, CommentarySet, SeoSuggestion
from market_blog.writing import ArticlePipeline, FactChecker, SeoEditor, render_article
from tests.test_fact_checker import publish_session  # noqa: F401 - fixture 재사용
from tests.test_writer import make_comment, make_draft, make_pack


def make_seo(**overrides) -> SeoSuggestion:
    defaults = dict(
        title="엔비디아 실적 이후 달라진 3가지",
        description="2026년 2분기 실적에서 매출과 마진이 어떻게 달라졌는지 정리했다.",
        keywords=["엔비디아", "NVDA", "미국주식", "실적"],
        tags=["미국주식", "실적", "반도체"],
    )
    defaults.update(overrides)
    return SeoSuggestion(**defaults)


def seo_client(suggestion: SeoSuggestion) -> FakeLLMClient:
    return FakeLLMClient(responses={"seo": suggestion})


# =====================================================================
# SEO Editor — 팩트를 건드리지 않는지
# =====================================================================


def test_seo_applies_clean_suggestion():
    editor = SeoEditor(seo_client(make_seo()), load_config())
    result = editor.edit(make_draft(), make_pack())

    assert result.applied
    assert result.title == "엔비디아 실적 이후 달라진 3가지"
    assert result.rejections == []


def test_seo_rejects_invented_number_in_title():
    """SEO 가 제목에 지어낸 수치를 넣으면 통째로 버린다."""
    editor = SeoEditor(seo_client(make_seo(title="엔비디아 매출 38.2% 급증")), load_config())
    result = editor.edit(make_draft(), make_pack())

    assert not result.applied
    assert any("38.2%" in r for r in result.rejections)


def test_seo_allows_number_that_exists_in_body():
    """본문에 있는 수치를 제목으로 끌어올리는 건 정상이다."""
    editor = SeoEditor(seo_client(make_seo(title="엔비디아 매출 5.9% 증가, 주가는 하락")))
    result = editor.edit(make_draft(), make_pack())
    assert result.applied


def test_seo_count_in_title_is_allowed():
    """'달라진 3가지' 의 3 은 개수다 — 검증 대상이 아니다."""
    editor = SeoEditor(seo_client(make_seo(title="엔비디아 실적에서 달라진 3가지")))
    assert editor.edit(make_draft(), make_pack()).applied


def test_seo_rejects_banned_phrase():
    editor = SeoEditor(seo_client(make_seo(title="엔비디아 지금 매수 타이밍")), load_config())
    result = editor.edit(make_draft(), make_pack())

    assert not result.applied
    assert any("BANNED_PHRASE" in r for r in result.rejections)


def test_seo_rejects_price_forecast_in_description():
    editor = SeoEditor(
        seo_client(make_seo(description="다음 분기에는 무조건 오른다고 볼 수 있다.")),
        load_config(),
    )
    assert not editor.edit(make_draft(), make_pack()).applied


def test_seo_failure_keeps_original_title():
    """SEO 는 부가 단계다 — 호출이 실패해도 글은 그대로 나간다."""
    editor = SeoEditor(FakeLLMClient(responses={}), load_config())
    result = editor.edit(make_draft(), make_pack())

    assert not result.applied
    assert result.title is None
    assert result.rejections


def test_seo_prompt_says_do_not_touch_facts():
    editor = SeoEditor(seo_client(make_seo()), load_config())
    editor.edit(make_draft(), make_pack())
    system = editor._system()

    assert "본문과 수치를 수정하지 않는다" in system
    assert "새로운 숫자를 만들지 않는다" in system


# =====================================================================
# Markdown Export — front matter 완성도 (§42)
# =====================================================================


def front_matter(markdown: str) -> dict:
    _, raw, _ = markdown.split("---", 2)
    return yaml.safe_load(raw)


def test_front_matter_has_every_designed_key():
    markdown = render_article(
        make_draft(),
        [make_comment()],
        make_pack(),
        article_id="art_1",
        status=ArticleStatus.READY,
        confidence=0.94,
        seo=make_seo(),
    )
    data = front_matter(markdown)

    for key in (
        "id",
        "title",
        "slug",
        "market",
        "category",
        "article_type",
        "symbols",
        "keywords",
        "description",
        "generated_at",
        "data_as_of",
        "status",
        "confidence",
    ):
        assert key in data, f"front matter 에 {key} 가 없다"


def test_seo_replaces_title_and_keywords_only():
    """SEO 는 메타데이터만 바꾼다 — 본문은 그대로여야 한다."""
    draft = make_draft()
    markdown = render_article(draft, [], make_pack(), article_id="art_1", seo=make_seo())
    data = front_matter(markdown)

    assert data["title"] == "엔비디아 실적 이후 달라진 3가지"
    assert data["tags"] == ["미국주식", "실적", "반도체"]
    # 본문 문장은 Writer 가 쓴 그대로
    assert "2026년 2분기 매출은 전분기 대비 5.9% 늘었다." in markdown
    # H1 도 SEO 제목을 따른다
    assert "# 엔비디아 실적 이후 달라진 3가지" in markdown


def test_without_seo_the_draft_title_survives():
    markdown = render_article(make_draft(), [], make_pack(), article_id="art_1")
    data = front_matter(markdown)

    assert data["title"] == "엔비디아 실적에서 실제로 달라진 것"
    assert data["description"] == make_draft().summary
    assert "tags" not in data


def test_category_is_korean():
    data = front_matter(render_article(make_draft(), [], make_pack(), article_id="art_1"))
    assert data["category"] == "미국주식"


# =====================================================================
# 파이프라인
# =====================================================================


def fact_check_failing_draft():
    """Reviewer 는 통과하지만 Fact Checker 에서 걸리는 초안.

    fact_ids 가 있으므로 Reviewer 의 UNSOURCED_NUMBER 검사는 넘어가고,
    팩에 없는 수치라 Fact Checker 에서 걸린다. 두 거부 경로는 다르다.
    """
    return make_draft(
        sections=[
            ArticleSection(heading="핵심", body="매출이 91.3% 늘었다.", fact_ids=["fact_rev_q2"])
        ]
    )


def pipeline_client(seo: SeoSuggestion | None = None) -> FakeLLMClient:
    responses = {
        "writer": make_draft(),
        "commentary": CommentarySet(comments=[make_comment()]),
    }
    if seo is not None:
        responses["seo"] = seo
    return FakeLLMClient(responses=responses)


def test_pipeline_runs_every_stage_in_order(publish_session: Session, tmp_path: Path):  # noqa: F811
    client = pipeline_client(make_seo())
    outcome = ArticlePipeline(client, load_config()).run(
        publish_session, make_pack(), output_root=tmp_path
    )

    assert [stage for stage, _ in client.calls] == ["writer", "commentary", "seo"]
    assert outcome.is_ready
    assert outcome.published.path.exists()


def test_pipeline_skips_seo_for_rejected_article(publish_session: Session, tmp_path: Path):  # noqa: F811
    """떨어질 글의 제목을 다듬는 데 토큰을 쓰지 않는다."""
    client = FakeLLMClient(
        responses={
            "writer": fact_check_failing_draft(),
            "commentary": CommentarySet(comments=[]),
            "seo": make_seo(),
        }
    )
    outcome = ArticlePipeline(client, load_config()).run(
        publish_session, make_pack(), output_root=tmp_path
    )

    assert not outcome.is_ready
    assert "seo" not in [stage for stage, _ in client.calls]


def test_pipeline_can_run_without_seo(publish_session: Session, tmp_path: Path):  # noqa: F811
    client = pipeline_client()
    outcome = ArticlePipeline(client, load_config(), use_seo=False).run(
        publish_session, make_pack(), output_root=tmp_path
    )

    assert outcome.is_ready
    assert outcome.seo is None


def test_pipeline_reports_writer_failure(publish_session: Session, tmp_path: Path):  # noqa: F811
    outcome = ArticlePipeline(FakeLLMClient(responses={}), load_config()).run(
        publish_session, make_pack(), output_root=tmp_path
    )

    assert outcome.errors
    assert outcome.published is None
    assert "실패" in outcome.summary()


def test_pipeline_output_is_readable_markdown(publish_session: Session, tmp_path: Path):  # noqa: F811
    outcome = ArticlePipeline(pipeline_client(make_seo()), load_config()).run(
        publish_session, make_pack(), output_root=tmp_path
    )
    text = outcome.published.path.read_text(encoding="utf-8")

    assert text.startswith("---\n")
    assert "\n# " in text  # H1
    assert "## 데이터 기준" in text
    assert "## 참고자료" in text
    assert "투자 권유가 아닙니다" in text


def test_pipeline_persists_seo_title_on_article(publish_session: Session, tmp_path: Path):  # noqa: F811
    outcome = ArticlePipeline(pipeline_client(make_seo()), load_config()).run(
        publish_session, make_pack(), output_root=tmp_path
    )
    assert outcome.published.article.title == "엔비디아 실적 이후 달라진 3가지"


def test_rejected_seo_does_not_change_stored_title(publish_session: Session, tmp_path: Path):  # noqa: F811
    """SEO 가 걸리면 원래 제목이 저장된다."""
    outcome = ArticlePipeline(
        pipeline_client(make_seo(title="엔비디아 매출 38.2% 급증")), load_config()
    ).run(publish_session, make_pack(), output_root=tmp_path)

    assert not outcome.seo.applied
    assert outcome.published.article.title == make_draft().title


def test_reviewer_rejection_never_reaches_publish(
    publish_session: Session,  # noqa: F811
    tmp_path: Path,
):
    """거부 경로는 둘이다 — Reviewer 에서 걸리면 파일조차 만들지 않는다.

    Fact Checker 에서 걸리면 rejected/ 에 남겨 왜 떨어졌는지 볼 수 있지만,
    Reviewer 단계(금지 표현·근거 없는 수치)는 애초에 글로 취급하지 않는다.
    """
    unsourced = make_draft(
        sections=[ArticleSection(heading="핵심", body="매출이 91.3% 늘었다.", fact_ids=[])]
    )
    outcome = ArticlePipeline(
        FakeLLMClient(responses={"writer": unsourced, "commentary": CommentarySet(comments=[])}),
        load_config(),
        use_seo=False,
    ).run(publish_session, make_pack(), output_root=tmp_path)

    assert outcome.published is None
    assert outcome.errors
    assert not list(tmp_path.rglob("*.md"))


# =====================================================================
# 파일명 규칙 (§43)
# =====================================================================


def test_filename_uses_pack_symbol_even_without_db_asset(tmp_path: Path, session: Session):
    """Asset 조회가 실패해도 파일명에 심볼이 들어가야 한다."""
    outcome = ArticlePipeline(pipeline_client(), load_config(), use_seo=False).run(
        session, make_pack(), output_root=tmp_path
    )
    assert "_nvda_" in outcome.published.path.name


def test_filename_follows_the_convention(publish_session: Session, tmp_path: Path):  # noqa: F811
    outcome = ArticlePipeline(pipeline_client(), load_config(), use_seo=False).run(
        publish_session, make_pack(), output_root=tmp_path
    )
    name = outcome.published.path.name

    parts = name.removesuffix(".md").split("_")
    assert len(parts) >= 5
    # 날짜는 **발행일**이다 — 데이터 기준시각(금요일 종가)이 아니다.
    assert parts[0] == utcnow().strftime("%Y-%m-%d")
    assert parts[1] == "us"  # 시장
    assert parts[2] == "nvda"  # 심볼
    assert parts[3] == "earnings"  # 글 유형
    assert name.islower() or name[0].isdigit()


def test_ready_and_rejected_go_to_separate_folders(
    publish_session: Session,  # noqa: F811
    tmp_path: Path,
):
    good = ArticlePipeline(pipeline_client(), load_config(), use_seo=False).run(
        publish_session, make_pack(), output_root=tmp_path
    )
    bad = ArticlePipeline(
        FakeLLMClient(
            responses={
                "writer": fact_check_failing_draft(),
                "commentary": CommentarySet(comments=[]),
            }
        ),
        load_config(),
        use_seo=False,
    ).run(publish_session, make_pack(), output_root=tmp_path)

    assert good.published.path.parent.name == "ready"
    assert bad.published.path.parent.name == "rejected"


# =====================================================================
# 신뢰도 표기
# =====================================================================


def test_confidence_is_written_to_front_matter():
    report = FactChecker(load_config()).check(make_draft(), make_pack())
    markdown = render_article(
        make_draft(),
        [],
        make_pack(),
        article_id="art_1",
        status=report.status,
        confidence=report.confidence,
    )
    assert front_matter(markdown)["confidence"] == pytest.approx(report.confidence, abs=0.01)


def test_sources_are_listed_with_tier_information():
    markdown = render_article(make_draft(), [], make_pack(), article_id="art_1")
    assert "SEC EDGAR" in markdown
    assert "Reuters" in markdown
    assert make_pack().sources[0].tier is SourceTier.S
