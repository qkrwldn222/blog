"""LLM Writer + Commentary Engine + Reviewer (Step 9).

API 키 없이 FakeLLMClient 로 전부 검증한다.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from market_blog.config import load_config
from market_blog.domain.enums import (
    ArticleType,
    CommentaryType,
    Market,
    RejectReason,
    SourceTier,
)
from market_blog.llm import (
    ArticleDraft,
    ArticleSection,
    ClaudeClient,
    Comment,
    CommentarySet,
    FakeLLMClient,
    TokenBudget,
    TokenBudgetExceeded,
    commentary_system,
    writer_system,
)
from market_blog.research.research_pack import (
    AssetRef,
    ChangeRef,
    EvidenceRef,
    FactRef,
    FinancialChanges,
    MarketSnapshotRef,
    PriceReactionRef,
    ResearchPack,
    SourceRef,
    TopicRef,
)
from market_blog.writing import ArticleWriter, Reviewer, ViolationKind, merge_comments
from market_blog.writing.markdown import render_article

NOW = datetime(2026, 9, 17, 12, 0, tzinfo=UTC)
Q2 = datetime(2026, 8, 27, tzinfo=UTC)


# =====================================================================
# 테스트 재료
# =====================================================================


def make_pack(**overrides) -> ResearchPack:
    defaults = dict(
        topic=TopicRef(
            title="NVIDIA 실적 발표",
            article_type=ArticleType.EARNINGS,
            score=82.0,
        ),
        asset=AssetRef(
            id="NASDAQ:NVDA",
            symbol="NVDA",
            name="NVIDIA",
            market=Market.US,
            asset_type="STOCK",
            currency="USD",
            sector="Semiconductors",
        ),
        current_market=MarketSnapshotRef(
            price=170.25, currency="USD", change_rate=-0.042, as_of=NOW
        ),
        financial_changes=FinancialChanges(
            period="2026-Q2",
            period_label_ko="2026년 2분기",
            qoq=[
                ChangeRef(
                    predicate="revenue",
                    label="매출",
                    comparison="QoQ",
                    current_period="2026-Q2",
                    previous_period="2026-Q1",
                    current=46700.0,
                    previous=44100.0,
                    change_pct=0.059,
                    direction="UP",
                    fact_ids=["fact_rev_q2", "fact_rev_q1"],
                )
            ],
            major_changes=["매출 전분기 대비 +5.9% (2026년 2분기)"],
        ),
        price_reaction=PriceReactionRef(
            returns={"d0": -0.042}, statements=["사건 당일 주가는 -4.2% 움직였다"]
        ),
        positive_evidence=[
            EvidenceRef(text="매출 전분기 대비 +5.9%", fact_ids=["fact_rev_q2", "fact_rev_q1"])
        ],
        negative_evidence=[EvidenceRef(text="영업이익률 -1.2%p", fact_ids=["fact_rev_q2"])],
        unknowns=[EvidenceRef(text="EPS 수치를 확보하지 못했다")],
        facts=[
            FactRef(
                id="fact_rev_q2",
                subject="NASDAQ:NVDA",
                predicate="revenue",
                value="46700",
                value_num=46700.0,
                unit="USD",
                period_label="2026-Q2",
                effective_at=Q2,
                source_id="src_sec",
            ),
            FactRef(
                id="fact_rev_q1",
                subject="NASDAQ:NVDA",
                predicate="revenue",
                value="44100",
                value_num=44100.0,
                unit="USD",
                period_label="2026-Q1",
                effective_at=Q2,
                source_id="src_sec",
            ),
        ],
        sources=[
            SourceRef(
                id="src_sec",
                url="https://www.sec.gov/x",
                publisher="SEC EDGAR",
                title="NVIDIA 10-Q",
                tier=SourceTier.S,
                published_at=Q2,
            ),
            SourceRef(
                id="src_reuters",
                url="https://www.reuters.com/x",
                publisher="Reuters",
                title="NVIDIA results",
                tier=SourceTier.A,
                published_at=Q2,
            ),
        ],
        data_as_of=NOW,
    )
    defaults.update(overrides)
    return ResearchPack(**defaults)


def make_draft(**overrides) -> ArticleDraft:
    defaults = dict(
        title="엔비디아 실적에서 실제로 달라진 것",
        slug="nvda-earnings-what-changed",
        summary="2026년 2분기 매출은 전분기 대비 늘었지만 주가는 하락했다.",
        sections=[
            ArticleSection(
                heading="핵심 요약",
                body="2026년 2분기 매출은 전분기 대비 5.9% 늘었다.",
                fact_ids=["fact_rev_q2", "fact_rev_q1"],
            ),
            ArticleSection(
                heading="주가 반응",
                body="실적 발표 직후 주가는 -4.2% 움직였다.",
                fact_ids=["fact_rev_q2"],
            ),
        ],
        keywords=["엔비디아", "NVDA", "미국주식"],
        data_basis=["실적 기준기간: 2026년 2분기"],
    )
    defaults.update(overrides)
    return ArticleDraft(**defaults)


def make_comment(**overrides) -> Comment:
    defaults = dict(
        type=CommentaryType.KEY_POINT,
        after_heading="핵심 요약",
        text="여기서 중요한 건 매출 증가보다 마진 흐름이다.",
        confidence=0.85,
        fact_ids=["fact_rev_q2"],
    )
    defaults.update(overrides)
    return Comment(**defaults)


def fake_client(draft: ArticleDraft | None = None, comments: list[Comment] | None = None):
    responses: dict = {"writer": draft or make_draft()}
    if comments is not None:
        responses["commentary"] = CommentarySet(comments=comments)
    return FakeLLMClient(responses=responses)


# =====================================================================
# 스키마 — LLM 출력을 문자열로 믿지 않는다
# =====================================================================


def test_draft_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        ArticleDraft(
            title="t",
            slug="s",
            summary="x",
            sections=[ArticleSection(heading="h", body="b")],
            invented_field="모델이 지어낸 필드",
        )


def test_slug_must_be_url_safe():
    with pytest.raises(ValidationError):
        make_draft(slug="한글 슬러그")
    with pytest.raises(ValidationError):
        make_draft(slug="Has Spaces")


def test_draft_requires_at_least_one_section():
    with pytest.raises(ValidationError):
        make_draft(sections=[])


def test_comment_confidence_is_bounded():
    with pytest.raises(ValidationError):
        make_comment(confidence=1.5)


def test_comment_type_must_be_known():
    with pytest.raises(ValidationError):
        Comment(
            type="SPICY_TAKE",
            after_heading="핵심 요약",
            text="t",
            confidence=0.9,
        )


# =====================================================================
# 프롬프트 — 캐시 가능해야 한다
# =====================================================================


def test_writer_system_prompt_is_stable():
    """system 프롬프트에 호출마다 바뀌는 값이 들어가면 캐시가 깨진다."""
    first = writer_system(load_config())
    second = writer_system(load_config())
    assert first == second


def test_prompts_carry_the_hard_rules():
    prompt = writer_system(load_config())
    assert "Research Pack에 없는 숫자를 만들지 않는다" in prompt
    assert "원인을 단정하지 않는다" in prompt
    assert "매수/매도" in prompt


def test_commentary_prompt_forbids_fabricated_experience():
    prompt = commentary_system(load_config())
    assert "지어내지 않는다" in prompt
    assert "내가 이 주식을" in prompt  # config 의 금지 패턴이 실려 있다


def test_persona_settings_reach_the_prompt():
    prompt = writer_system(load_config())
    assert "balanced" in prompt
    assert "여기서 중요한 건" in prompt


# =====================================================================
# 토큰 예산
# =====================================================================


def test_token_budget_blocks_when_exceeded():
    budget = TokenBudget(daily_limit=10_000, used=9_000)
    with pytest.raises(TokenBudgetExceeded):
        budget.check(2_000)


def test_token_budget_tracks_usage():
    budget = TokenBudget(daily_limit=10_000)
    budget.record(3_000)
    budget.record(2_000)
    assert budget.used == 5_000
    assert budget.remaining == 5_000
    assert budget.calls == 2


def test_budget_from_config():
    assert TokenBudget.from_config(load_config()).daily_limit == 500_000


def test_missing_credentials_are_detected(monkeypatch, tmp_path):
    """자격증명이 없으면 doctor 가 미리 알려줄 수 있어야 한다."""
    from market_blog.config import Secrets

    monkeypatch.setattr(
        "market_blog.llm.client.get_secrets", lambda: Secrets(anthropic_api_key=None)
    )
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))

    assert not ClaudeClient().has_credentials()


def test_api_key_counts_as_credentials(monkeypatch):
    from market_blog.config import Secrets

    monkeypatch.setattr(
        "market_blog.llm.client.get_secrets", lambda: Secrets(anthropic_api_key="sk-ant-x")
    )
    assert ClaudeClient().has_credentials()


def test_cli_login_profile_counts_as_credentials(monkeypatch, tmp_path):
    """`ant auth login` 으로 인증한 사용자를 막으면 안 된다.

    환경변수만 보고 차단하면 프로필 사용자가 글을 못 쓴다.
    """
    from market_blog.config import Secrets

    monkeypatch.setattr(
        "market_blog.llm.client.get_secrets", lambda: Secrets(anthropic_api_key=None)
    )
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    (tmp_path / "credentials").mkdir()
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))

    assert ClaudeClient().has_credentials()


def test_client_defaults_to_opus_5():
    assert ClaudeClient.from_config(load_config()).model == "claude-opus-5"


# =====================================================================
# Reviewer — LLM 이 규칙을 지켰다고 믿지 않는다
# =====================================================================


@pytest.fixture
def reviewer() -> Reviewer:
    return Reviewer(load_config())


def test_reviewer_rejects_buy_recommendation(reviewer: Reviewer):
    comment = make_comment(text="지금 매수 타이밍으로 보인다.")
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.accepted == []
    assert result.rejected[0][1].kind is ViolationKind.BANNED_PHRASE


def test_reviewer_rejects_fabricated_holding(reviewer: Reviewer):
    """AI 가 보유 여부를 지어내는 것은 절대 금지 (§82.3)."""
    comment = make_comment(text="내가 이 주식을 들고 있어서 더 유심히 봤다.")
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind is ViolationKind.FABRICATED_EXPERIENCE


def test_reviewer_rejects_causal_claim(reviewer: Reviewer):
    comment = make_comment(text="실적 우려 때문에 주가가 급락했다.")
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind is ViolationKind.CAUSAL_CLAIM


def test_reviewer_allows_non_causal_phrasing(reviewer: Reviewer):
    """같은 사실을 인과 없이 쓰면 통과해야 한다."""
    comment = make_comment(
        text="발표 직후 주가는 -4.2% 움직였다. 같은 시점 시장에서 주목된 요인은 여러 가지다."
    )
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert len(result.accepted) == 1


def test_reviewer_rejects_price_forecast(reviewer: Reviewer):
    comment = make_comment(text="다음 분기에는 무조건 오른다.")
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind in (
        ViolationKind.BANNED_PHRASE,
        ViolationKind.PRICE_FORECAST,
    )


def test_reviewer_requires_fact_reference(reviewer: Reviewer):
    """근거 없는 코멘트는 버린다 (§94)."""
    comment = make_comment(fact_ids=[])
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind is ViolationKind.NO_FACT_REFERENCE


def test_reviewer_rejects_invented_fact_id(reviewer: Reviewer):
    comment = make_comment(fact_ids=["fact_does_not_exist"])
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind is ViolationKind.UNKNOWN_FACT_ID


def test_reviewer_rejects_low_confidence(reviewer: Reviewer):
    comment = make_comment(confidence=0.3)
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind is ViolationKind.LOW_CONFIDENCE


def test_reviewer_rejects_unknown_heading(reviewer: Reviewer):
    comment = make_comment(after_heading="존재하지 않는 섹션")
    result = reviewer.review_comments([comment], make_draft(), {"fact_rev_q2"})
    assert result.rejected[0][1].kind is ViolationKind.UNKNOWN_HEADING


def test_reviewer_rejects_repeated_phrasing(reviewer: Reviewer):
    """같은 글에서 같은 표현 반복 금지 (§89)."""
    first = make_comment(text="여기서 중요한 건 마진이다.")
    second = make_comment(after_heading="주가 반응", text="여기서 중요한 건 거래량이다.")
    result = reviewer.review_comments([first, second], make_draft(), {"fact_rev_q2"})
    assert len(result.accepted) == 1
    assert result.rejected[0][1].kind is ViolationKind.DUPLICATE_PHRASING


def test_reviewer_caps_comment_count(reviewer: Reviewer):
    """코멘트가 많으면 오히려 AI 티가 난다 (§87)."""
    comments = [make_comment(text=f"관점 {i} 에서 보면 매출 흐름이 눈에 띈다.") for i in range(9)]
    result = reviewer.review_comments(comments, make_draft(), {"fact_rev_q2"})
    assert len(result.accepted) <= reviewer.max_comments


def test_reviewer_flags_unsourced_numbers_in_draft(reviewer: Reviewer):
    """수치가 있는데 근거가 없는 섹션을 잡는다 (§36)."""
    draft = make_draft(
        sections=[ArticleSection(heading="핵심", body="매출이 46,700억 늘었다.", fact_ids=[])]
    )
    violations = reviewer.review_draft(draft, {"fact_rev_q2"})
    assert any(v.kind is ViolationKind.UNSOURCED_NUMBER for v in violations)


def test_reviewer_passes_clean_draft(reviewer: Reviewer):
    assert reviewer.review_draft(make_draft(), {"fact_rev_q2", "fact_rev_q1"}) == []


def test_reviewer_catches_banned_title(reviewer: Reviewer):
    draft = make_draft(title="엔비디아 무조건 오른다")
    violations = reviewer.review_draft(draft, {"fact_rev_q2", "fact_rev_q1"})
    assert any(v.kind is ViolationKind.BANNED_PHRASE for v in violations)


# =====================================================================
# Writer 파이프라인
# =====================================================================


def test_writer_produces_draft_and_comments():
    writer = ArticleWriter(fake_client(comments=[make_comment()]), load_config())
    result = writer.write(make_pack())

    assert result.ok
    assert result.draft.title
    assert len(result.comments) == 1


def test_writer_refuses_unwritable_pack():
    """차단 사유가 있는 팩으로는 글을 쓰지 않는다 — LLM 을 호출조차 하지 않는다."""
    client = fake_client()
    pack = make_pack(blocking_reasons=[RejectReason.STALE_PRICE])
    result = ArticleWriter(client, load_config()).write(pack)

    assert not result.ok
    assert "STALE_PRICE" in result.errors[0]
    assert client.calls == []  # 토큰을 쓰지 않았다


def test_writer_receives_only_the_research_pack():
    """Writer 프롬프트에는 Research Pack 외의 자료가 들어가지 않는다."""
    client = fake_client(comments=[])
    ArticleWriter(client, load_config()).write(make_pack())

    stage, user_prompt = client.calls[0]
    assert stage == "writer"
    assert "Research Pack" in user_prompt
    assert "fact_rev_q2" in user_prompt


def test_writer_warns_when_evidence_is_one_sided():
    client = fake_client(comments=[])
    pack = make_pack(negative_evidence=[])
    ArticleWriter(client, load_config()).write(pack)

    _, user_prompt = client.calls[0]
    assert "한쪽 방향 근거만" in user_prompt


def test_writer_flags_previous_article_for_continuity():
    client = fake_client(comments=[])
    pack = make_pack(previous_article_summary="2026-08-20 작성: 지난 분기 실적 정리")
    ArticleWriter(client, load_config()).write(pack)

    _, user_prompt = client.calls[0]
    assert "지난번 이후 달라진 점" in user_prompt


def test_writer_warns_about_stale_price():
    client = fake_client(comments=[])
    pack = make_pack(
        current_market=MarketSnapshotRef(price=170.25, currency="USD", as_of=NOW, is_stale=True)
    )
    ArticleWriter(client, load_config()).write(pack)

    _, user_prompt = client.calls[0]
    assert "낡았다" in user_prompt


def test_writer_blocks_on_draft_violation():
    """본문이 규칙을 어기면 코멘트를 붙이지 않고 중단한다."""
    bad = make_draft(
        sections=[
            ArticleSection(
                heading="정리",
                body="지금 매수 타이밍이다.",
                fact_ids=["fact_rev_q2"],
            )
        ]
    )
    client = fake_client(draft=bad, comments=[make_comment()])
    result = ArticleWriter(client, load_config()).write(make_pack())

    assert not result.ok
    assert result.blocked_by_draft
    assert [stage for stage, _ in client.calls] == ["writer"]  # commentary 호출 안 함


def test_commentary_failure_keeps_the_draft():
    """코멘트는 부가 요소다 — 실패해도 본문은 살린다."""
    client = FakeLLMClient(responses={"writer": make_draft()})  # commentary 응답 없음
    result = ArticleWriter(client, load_config()).write(make_pack())

    assert result.ok
    assert result.draft is not None
    assert result.comments == []


def test_bad_comments_are_dropped_not_regenerated():
    """§95 — 걸린 코멘트만 버리고 본문은 다시 만들지 않는다."""
    good = make_comment(text="숫자만 보면 매출 흐름이 개선됐다.")
    bad = make_comment(after_heading="주가 반응", text="내가 어제 샀는데 마음이 편하다.")
    client = fake_client(comments=[good, bad])
    result = ArticleWriter(client, load_config()).write(make_pack())

    assert result.ok
    assert len(result.comments) == 1
    assert len(result.review.rejected) == 1
    assert [stage for stage, _ in client.calls] == ["writer", "commentary"]


# =====================================================================
# Merge / Render
# =====================================================================


def test_merge_style_b_is_natural_prose():
    merged = merge_comments(make_draft(), [make_comment()], style="B")
    assert "## 핵심 요약" in merged
    assert "여기서 중요한 건" in merged
    assert "💬" not in merged


def test_merge_style_a_marks_comments():
    merged = merge_comments(make_draft(), [make_comment()], style="A")
    assert "💬" in merged


def test_merge_style_c_uses_box():
    merged = merge_comments(make_draft(), [make_comment()], style="C")
    assert "[Editor Note]" in merged


def test_merge_places_comment_after_its_section():
    comment = make_comment(after_heading="주가 반응", text="이 부분은 함께 볼 필요가 있다.")
    merged = merge_comments(make_draft(), [comment], style="B")
    assert merged.index("## 주가 반응") < merged.index("이 부분은 함께 볼 필요가 있다")


def test_render_includes_front_matter_and_sources():
    rendered = render_article(
        make_draft(), [make_comment()], make_pack(), article_id="art_1", confidence=0.92
    )

    assert rendered.startswith("---\n")
    assert "article_type: EARNINGS" in rendered
    assert "slug: nvda-earnings-what-changed" in rendered
    assert "confidence: 0.92" in rendered
    assert "## 참고자료" in rendered
    assert "SEC EDGAR" in rendered


def test_render_states_data_basis():
    """수치의 기준 시각과 기간을 반드시 남긴다 (Writer 규칙 7·8)."""
    rendered = render_article(make_draft(), [], make_pack(), article_id="art_1")
    assert "## 데이터 기준" in rendered
    assert "가격 기준시각" in rendered
    assert "2026년 2분기" in rendered


def test_render_marks_stale_price():
    pack = make_pack(
        current_market=MarketSnapshotRef(price=170.25, currency="USD", as_of=NOW, is_stale=True)
    )
    rendered = render_article(make_draft(), [], pack, article_id="art_1")
    assert "최신 시세가 아님" in rendered


def test_render_includes_disclaimer():
    rendered = render_article(make_draft(), [], make_pack(), article_id="art_1")
    assert "투자 권유가 아닙니다" in rendered


def test_render_uses_seoul_time():
    """내부 저장은 UTC 지만 표시는 한국시간이다 (§63)."""
    rendered = render_article(make_draft(), [], make_pack(), article_id="art_1")
    assert "2026-09-17 21:00" in rendered  # 12:00 UTC == 21:00 KST


def test_reviewer_does_not_read_form_names_as_numbers():
    """Reviewer 가 자체 정규식을 쓰면 Fact Checker 와 판정이 갈린다.

    `\\d[\\d,]{2,}` 는 "Form 144" 의 144 를 수치로 읽어, 숫자가 하나도 없는
    설명 섹션을 UNSOURCED_NUMBER 로 반려했다.
    """
    draft = ArticleDraft(
        title="엔비디아 Form 144 제출",
        slug="nvidia-form-144",
        summary="내부자 매도 사전 신고서가 제출됐다.",
        sections=[
            ArticleSection(
                heading="무슨 일이 있었나",
                body="Form 144 는 내부자가 제한 주식을 팔기 전에 내는 사전 신고서다.",
                fact_ids=[],
            )
        ],
    )

    violations = Reviewer(load_config()).review_draft(draft, set())
    assert not [v for v in violations if v.kind is ViolationKind.UNSOURCED_NUMBER]


def test_reviewer_still_catches_unsourced_numbers():
    draft = ArticleDraft(
        title="실적 정리",
        slug="earnings",
        summary="실적을 정리했다.",
        sections=[ArticleSection(heading="이번 실적", body="매출은 962억 달러였다.", fact_ids=[])],
    )

    violations = Reviewer(load_config()).review_draft(draft, {"fact_rev_q2"})
    assert [v for v in violations if v.kind is ViolationKind.UNSOURCED_NUMBER]


def test_reviewer_skips_the_precheck_when_there_are_no_facts():
    """시세·거시 기반 글의 숫자는 Fact 행이 아니라 current_market·macro 에서 온다.

    인용할 fact_id 자체가 없으므로 이 사전검사는 의미가 없다 — Fact Checker 가 맡는다.
    """
    draft = ArticleDraft(
        title="이더리움 200일 최고가 근접",
        slug="eth-near-high",
        summary="고점까지 1.4% 남았다.",
        sections=[
            ArticleSection(heading="지금 위치", body="현재가는 3,631,000원이다.", fact_ids=[])
        ],
    )

    violations = Reviewer(load_config()).review_draft(draft, set())
    assert not [v for v in violations if v.kind is ViolationKind.UNSOURCED_NUMBER]


def test_reviewer_blocks_pipeline_details():
    """독자는 우리 수집 사정을 알 바가 아니다."""
    reviewer = Reviewer(load_config())
    for text in (
        "200일보다 긴 구간의 고점은 현재 수집 범위 밖이다",
        "거래량은 별도 데이터가 필요하다",
        "매출 수치를 확보하지 못했다",
        "수집된 자료에 포함되지 않았다",
    ):
        kinds = [v.kind for v in reviewer.check_text(text, where="body")]
        assert ViolationKind.PIPELINE_LEAK in kinds, text


def test_reviewer_allows_honest_limits_about_the_market():
    """인식의 한계를 밝히는 문장까지 막으면 글이 단정적으로 변한다."""
    reviewer = Reviewer(load_config())
    for text in (
        "회사는 다음 분기 가이던스를 제시하지 않았다",
        "발표 직후 주가는 -4.2% 움직였다. 원인은 단정할 수 없다",
        "앞으로의 방향은 이 글에서 다루지 않는다",
    ):
        kinds = [v.kind for v in reviewer.check_text(text, where="body")]
        assert ViolationKind.PIPELINE_LEAK not in kinds, text
