"""Evergreen Queue (Phase C) — 소재 없는 날 쓸 설명글.

핵심 차이: 참조할 Fact 가 없다. 그래서 **구체적 수치를 아예 금지**한다.
이 규칙이 없으면 "현재 국채금리는 4.1%" 가 검증 없이 통과한다.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.enums import ArticleStatus, ArticleType, Market
from market_blog.llm import FakeLLMClient
from market_blog.llm.schemas import ArticleDraft, ArticleSection
from market_blog.repository.articles import ArticleRepository
from market_blog.writing import EvergreenWriter, ViolationKind, publish_evergreen
from market_blog.writing.markdown import render_evergreen


def make_explainer(**overrides) -> ArticleDraft:
    defaults = dict(
        title="PER이란 무엇인가",
        slug="what-is-per",
        summary="PER은 주가가 이익의 몇 배인지 보여주는 지표다. 계산법과 한계를 정리했다.",
        sections=[
            ArticleSection(
                heading="이게 무엇인가",
                body="PER은 주가를 주당순이익으로 나눈 값이다. 이익 대비 주가 수준을 본다.",
            ),
            ArticleSection(
                heading="어떻게 읽는가",
                body="예를 들어 PER이 30배라면 지금 이익이 30년 쌓여야 주가만큼 된다는 뜻이다.",
            ),
        ],
        keywords=["PER", "투자기초", "주식"],
    )
    defaults.update(overrides)
    return ArticleDraft(**defaults)


def writer(draft: ArticleDraft | None = None) -> EvergreenWriter:
    responses = {"evergreen": draft} if draft is not None else {}
    return EvergreenWriter(FakeLLMClient(responses=responses), load_config())


# =====================================================================
# 수치 금지 — 이 단계의 존재 이유
# =====================================================================


def test_hypothetical_example_is_allowed():
    """'예를 들어 PER이 30배라면' 은 가정이므로 통과한다."""
    assert writer().review(make_explainer()) == []


def test_concrete_number_is_rejected():
    """'현재 국채금리는 4.1%' 는 Fact 없이 쓸 수 없다."""
    draft = make_explainer(
        sections=[ArticleSection(heading="금리", body="현재 미국 국채금리는 4.1% 수준이다.")]
    )
    violations = writer().review(draft)

    assert violations
    assert violations[0].kind is ViolationKind.UNSOURCED_NUMBER
    assert "4.1%" in violations[0].detail


def test_hedged_marker_rescues_the_number():
    draft = make_explainer(
        sections=[ArticleSection(heading="금리", body="가령 금리가 4% 라고 하면 어떨까.")]
    )
    assert writer().review(draft) == []


def test_each_sentence_is_judged_separately():
    """한 문단 안에서 가정 문장과 단정 문장이 섞이면 단정만 걸려야 한다."""
    draft = make_explainer(
        sections=[
            ArticleSection(
                heading="설명",
                body="예를 들어 PER이 30배라면 비싸 보인다. 삼성전자 PER은 12.3배다.",
            )
        ]
    )
    violations = writer().review(draft)

    assert len(violations) == 1
    assert "12.3" in violations[0].detail


def test_counts_are_not_treated_as_claims():
    draft = make_explainer(sections=[ArticleSection(heading="정리", body="기억할 것은 3가지다.")])
    assert writer().review(draft) == []


# =====================================================================
# 시간에 의존하는 표현 — 언제 읽어도 유효해야 한다
# =====================================================================


def test_dated_language_is_rejected():
    draft = make_explainer(
        sections=[ArticleSection(heading="배경", body="최근 시장에서 자주 언급되는 지표다.")]
    )
    violations = writer().review(draft)

    assert violations
    assert "최근" in violations[0].detail


def test_multiple_dated_phrases_reported_together():
    draft = make_explainer(
        sections=[ArticleSection(heading="배경", body="올해 들어 요즘 특히 그렇다.")]
    )
    violations = writer().review(draft)
    assert len([v for v in violations if "시간에 의존" in v.detail]) == 1


def test_timeless_phrasing_passes():
    draft = make_explainer(
        sections=[
            ArticleSection(heading="배경", body="금리가 오르는 국면에서 자주 언급되는 지표다.")
        ]
    )
    assert writer().review(draft) == []


# =====================================================================
# 일반 글의 규칙도 그대로 적용된다
# =====================================================================


def test_banned_phrase_still_applies():
    draft = make_explainer(
        sections=[ArticleSection(heading="정리", body="PER이 낮으면 지금 매수 기회다.")]
    )
    violations = writer().review(draft)
    assert any(v.kind is ViolationKind.BANNED_PHRASE for v in violations)


def test_price_forecast_still_applies():
    draft = make_explainer(title="PER 낮은 종목은 무조건 오른다")
    assert writer().review(draft)


# =====================================================================
# 주제 선택
# =====================================================================


def test_topics_come_from_config():
    topics = writer().topics()
    assert topics
    assert any("PER" in t for t in topics)


def test_write_calls_the_evergreen_stage():
    client = FakeLLMClient(responses={"evergreen": make_explainer()})
    result = EvergreenWriter(client, load_config()).write("PER이란 무엇인가")

    assert result.ok
    assert [stage for stage, _ in client.calls] == ["evergreen"]


def test_topic_reaches_the_prompt():
    client = FakeLLMClient(responses={"evergreen": make_explainer()})
    EvergreenWriter(client, load_config()).write("FCF가 중요한 이유")

    _, prompt = client.calls[0]
    assert "FCF가 중요한 이유" in prompt


def test_system_prompt_forbids_concrete_numbers():
    system = writer()._system()
    assert "구체적인 수치를 만들지 않는다" in system
    assert "가정임을 밝힌다" in system


def test_llm_failure_is_reported():
    result = writer().write("PER이란 무엇인가")  # 응답 준비 안 됨
    assert not result.ok
    assert result.errors


def test_budget_exhaustion_stops_the_run():
    from market_blog.llm.client import TokenBudgetExceeded

    class Exhausted(FakeLLMClient):
        def structured(self, **kwargs):
            raise TokenBudgetExceeded("예산 초과")

    with pytest.raises(TokenBudgetExceeded):
        EvergreenWriter(Exhausted(), load_config()).write("PER이란 무엇인가")


# =====================================================================
# 저장
# =====================================================================


def front_matter(markdown: str) -> dict:
    _, raw, _ = markdown.split("---", 2)
    return yaml.safe_load(raw)


def test_render_marks_it_as_evergreen():
    markdown = render_evergreen(make_explainer(), article_id="art_1", topic="PER이란 무엇인가")
    data = front_matter(markdown)

    assert data["evergreen"] is True
    assert data["article_type"] == "EDUCATION"
    assert data["category"] == "투자기초"
    assert data["source_topic"] == "PER이란 무엇인가"


def test_render_omits_time_sensitive_fields():
    """`data_as_of` 를 넣으면 시간이 지나 낡은 글처럼 보인다."""
    data = front_matter(render_evergreen(make_explainer(), article_id="a", topic="t"))

    assert "data_as_of" not in data
    assert "confidence" not in data
    assert "symbols" not in data


def test_render_keeps_the_disclaimer():
    markdown = render_evergreen(make_explainer(), article_id="a", topic="t")
    assert "투자 권유가 아닙니다" in markdown


def test_publish_goes_to_draft_queue(session: Session, tmp_path: Path):
    """설명글은 자동으로 READY 가 되지 않는다 — 검증할 Fact 가 없기 때문이다."""
    result = publish_evergreen(session, make_explainer(), "PER이란 무엇인가", output_root=tmp_path)

    assert result.status is ArticleStatus.DRAFT
    assert result.path.parent.name == "draft"
    assert "evergreen" in result.path.name
    assert result.path.exists()


def test_published_evergreen_is_queryable(session: Session, tmp_path: Path):
    publish_evergreen(session, make_explainer(), "PER이란 무엇인가", output_root=tmp_path)
    session.commit()

    stored = ArticleRepository(session).by_status(ArticleStatus.DRAFT)
    assert len(stored) == 1
    assert stored[0].article_type is ArticleType.EDUCATION
    assert stored[0].market is Market.GLOBAL


def test_topic_id_prevents_writing_the_same_explainer_twice(session: Session, tmp_path: Path):
    result = publish_evergreen(session, make_explainer(), "PER이란 무엇인가", output_root=tmp_path)
    assert result.article.topic_id == "evergreen:PER이란 무엇인가"


def test_evergreen_is_not_counted_as_market_coverage(session: Session, tmp_path: Path):
    """설명글을 썼다고 해서 그 종목을 다뤘다고 볼 수 없다."""
    from market_blog.domain.asset import Asset
    from market_blog.domain.enums import AssetType
    from market_blog.repository.assets import AssetRepository

    asset = AssetRepository(session).upsert(
        Asset(
            id="NASDAQ:NVDA",
            symbol="NVDA",
            name="NVIDIA",
            market=Market.US,
            asset_type=AssetType.STOCK,
            currency="USD",
        )
    )
    publish_evergreen(session, make_explainer(), "PER이란 무엇인가", output_root=tmp_path)
    session.commit()

    assert ArticleRepository(session).recent_for_asset(asset.id) == []
