"""Research Pack + Earnings Delta / Price Reaction / Evidence Matrix (Step 8)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.article import Article
from market_blog.domain.asset import Asset
from market_blog.domain.base import new_id, utcnow
from market_blog.domain.enums import (
    ArticleStatus,
    ArticleType,
    EventType,
    Market,
    RejectReason,
    SourceTier,
)
from market_blog.domain.source import Source
from market_blog.intelligence import (
    DuplicateDecision,
    DuplicateVerdict,
    EvidenceKind,
    ScoredTopic,
    TopicCandidate,
    build_evidence_matrix,
    compute_earnings_delta,
    compute_price_reaction,
    previous_quarter,
    previous_year,
    related_asset_ids,
)
from market_blog.intelligence.periods import describe, sort_key
from market_blog.providers import FinancialFactDTO
from market_blog.repository.articles import ArticleRepository
from market_blog.repository.assets import PriceRepository
from market_blog.repository.events import EventRepository
from market_blog.repository.sources import FactRepository, content_hash
from market_blog.research import (
    ResearchPackBuilder,
    build_research_pack,
    plan_research,
    store_financial_facts,
)
from tests.conftest import make_event, make_fact, make_price

NOW = datetime(2026, 9, 17, 12, 0, tzinfo=UTC)
Q2 = datetime(2026, 8, 27, tzinfo=UTC)
Q1 = datetime(2026, 5, 28, tzinfo=UTC)
Q2_LAST_YEAR = datetime(2025, 8, 27, tzinfo=UTC)


# =====================================================================
# 기간 라벨
# =====================================================================


def test_previous_quarter_wraps_year():
    assert previous_quarter("2026-Q2") == "2026-Q1"
    assert previous_quarter("2026-Q1") == "2025-Q4"


def test_previous_year_keeps_quarter():
    """YoY 는 '같은 분기의 작년'이다 — 전분기와 섞으면 글이 통째로 틀린다."""
    assert previous_year("2026-Q2") == "2025-Q2"
    assert previous_year("FY2026") == "FY2025"


def test_period_sorting_and_description():
    assert sort_key("2026-Q2") > sort_key("2026-Q1")
    assert sort_key("2026-Q1") > sort_key("2025-Q4")
    assert describe("2026-Q2") == "2026년 2분기"
    assert describe("FY2026") == "2026년 연간"


def test_unknown_period_label_is_safe():
    assert previous_quarter("garbage") is None
    assert describe("garbage") == "garbage"


# =====================================================================
# Earnings Delta
# =====================================================================


def financial_facts(source_id: str) -> list:
    """Q2(현재) / Q1(전분기) / 작년 Q2 — 매출은 늘고 마진은 나빠진 상황."""
    return [
        make_fact("NASDAQ:NVDA", "revenue", "46700", source_id, Q2, "2026-Q2"),
        make_fact("NASDAQ:NVDA", "operating_income", "14000", source_id, Q2, "2026-Q2"),
        make_fact("NASDAQ:NVDA", "revenue", "44100", source_id, Q1, "2026-Q1"),
        make_fact("NASDAQ:NVDA", "operating_income", "14500", source_id, Q1, "2026-Q1"),
        make_fact("NASDAQ:NVDA", "revenue", "36000", source_id, Q2_LAST_YEAR, "2025-Q2"),
        make_fact("NASDAQ:NVDA", "operating_income", "11000", source_id, Q2_LAST_YEAR, "2025-Q2"),
    ]


def test_earnings_delta_separates_qoq_and_yoy(session: Session, sec_source: Source):
    repo = FactRepository(session)
    facts = [repo.add(f) for f in financial_facts(sec_source.id)]
    session.commit()

    delta = compute_earnings_delta(facts, "NASDAQ:NVDA")
    assert delta.period == "2026-Q2"

    qoq_revenue = delta.find("revenue", "QoQ")
    yoy_revenue = delta.find("revenue", "YoY")
    assert qoq_revenue.previous_period == "2026-Q1"
    assert yoy_revenue.previous_period == "2025-Q2"
    assert yoy_revenue.change_pct > qoq_revenue.change_pct  # 전년 대비가 더 큰 성장


def test_margin_is_derived_and_carries_input_facts(session: Session, sec_source: Source):
    """마진은 저장값이 아니라 계산값이다 — 계산 근거 Fact 를 모두 남긴다."""
    repo = FactRepository(session)
    facts = [repo.add(f) for f in financial_facts(sec_source.id)]
    session.commit()

    delta = compute_earnings_delta(facts, "NASDAQ:NVDA")
    margin = delta.find("operating_margin", "QoQ")

    assert margin.is_ratio
    assert margin.current == pytest.approx(14000 / 46700)
    assert margin.change_pp < 0  # 매출은 늘었지만 마진은 나빠졌다
    assert len(margin.fact_ids) == 4  # 분자/분모 × 현재/이전


def test_ratio_changes_use_pp_not_pct():
    """비율 항목에 '%  변화'를 쓰면 오독된다. %p 로 읽어야 한다."""
    from market_blog.intelligence import MetricChange

    change = MetricChange(
        predicate="operating_margin",
        comparison="QoQ",
        current_period="2026-Q2",
        previous_period="2026-Q1",
        current=0.30,
        previous=0.33,
        is_ratio=True,
    )
    assert change.change_pct is None
    assert change.change_pp == pytest.approx(-3.0)
    assert "%p" in change.describe_change()


def test_major_changes_are_sorted_and_labelled(session: Session, sec_source: Source):
    repo = FactRepository(session)
    facts = [repo.add(f) for f in financial_facts(sec_source.id)]
    session.commit()

    delta = compute_earnings_delta(facts, "NASDAQ:NVDA")
    major = delta.major_changes

    assert major
    assert any("매출" in line for line in major)
    # 기간을 반드시 명시한다 (Writer 규칙 8)
    assert all("분기" in line or "연간" in line for line in major)
    # 전년/전분기를 구분해 표기한다 (Writer 규칙 9)
    assert any("전년 동기 대비" in line for line in major)
    assert any("전분기 대비" in line for line in major)


def test_no_comparison_period_returns_no_changes(session: Session, sec_source: Source):
    """비교 대상이 없으면 비교를 지어내지 않는다."""
    repo = FactRepository(session)
    only_one = [
        repo.add(make_fact("NASDAQ:NVDA", "revenue", "46700", sec_source.id, Q2, "2026-Q2"))
    ]
    session.commit()

    delta = compute_earnings_delta(only_one, "NASDAQ:NVDA")
    assert delta.is_empty
    assert delta.major_changes == []


def test_empty_facts_return_none():
    assert compute_earnings_delta([], "NASDAQ:NVDA") is None


def test_small_changes_are_not_major(session: Session, sec_source: Source):
    repo = FactRepository(session)
    facts = [
        repo.add(make_fact("NASDAQ:NVDA", "revenue", "10000", sec_source.id, Q2, "2026-Q2")),
        repo.add(make_fact("NASDAQ:NVDA", "revenue", "10100", sec_source.id, Q1, "2026-Q1")),
    ]
    session.commit()

    delta = compute_earnings_delta(facts, "NASDAQ:NVDA")
    assert delta.find("revenue", "QoQ") is not None  # 변화는 계산되지만
    assert delta.major_changes == []  # 1% 는 글의 중심이 아니다


# =====================================================================
# Price Reaction
# =====================================================================


def daily_history(asset_id: str, closes: list[str], volume: int = 100) -> list:
    start = NOW - timedelta(days=len(closes))
    return [
        make_price(asset_id, start + timedelta(days=i), close, change_rate=None)
        for i, close in enumerate(closes)
    ]


def test_price_reaction_computes_windows(session: Session, nvda: Asset):
    repo = PriceRepository(session)
    closes = [str(100 + i) for i in range(30)]
    for snapshot in daily_history(nvda.id, closes):
        snapshot.volume = 100
        repo.add(snapshot)
    session.commit()

    event_at = NOW - timedelta(days=10)
    history = repo.history(nvda.id, interval="1d")
    reaction = compute_price_reaction("evt", nvda.id, event_at, history)

    assert reaction.has_data
    assert "d0" in reaction.returns
    assert "d1" in reaction.returns
    assert "d5" in reaction.returns
    assert reaction.returns["d5"] > reaction.returns["d1"]  # 계속 오르는 구간


def test_price_reaction_omits_windows_without_data(session: Session, nvda: Asset):
    """D+20 데이터가 없으면 계산하지 않는다 — 추정값을 채우지 않는다."""
    repo = PriceRepository(session)
    for snapshot in daily_history(nvda.id, ["100", "104", "106"]):
        repo.add(snapshot)
    session.commit()

    history = repo.history(nvda.id, interval="1d")
    reaction = compute_price_reaction("evt", nvda.id, NOW - timedelta(days=3), history)

    assert "d1" in reaction.returns
    assert "d20" not in reaction.returns


def test_price_reaction_statements_avoid_causation(session: Session, nvda: Asset):
    """가격의 '원인'을 단정하지 않는다 (Writer 규칙 2)."""
    repo = PriceRepository(session)
    for snapshot in daily_history(nvda.id, ["100", "94", "95", "97"]):
        repo.add(snapshot)
    session.commit()

    history = repo.history(nvda.id, interval="1d")
    reaction = compute_price_reaction("evt", nvda.id, NOW - timedelta(days=3), history)

    text = " ".join(reaction.describe())
    assert "움직였다" in text
    for banned in ("때문에", "원인은", "덕분에", "탓에"):
        assert banned not in text


def test_price_reaction_without_history_is_empty():
    reaction = compute_price_reaction("evt", "NASDAQ:NVDA", NOW, [])
    assert not reaction.has_data
    assert reaction.describe() == []


def test_price_reaction_ignores_quote_snapshots(session: Session, nvda: Asset):
    """quote 스냅샷은 일봉이 아니라 시점 시세다 — 수익률 계산에 섞으면 안 된다."""
    repo = PriceRepository(session)
    quote = make_price(nvda.id, NOW, "999")
    quote.interval = "quote"
    repo.add(quote)
    session.commit()

    reaction = compute_price_reaction("evt", nvda.id, NOW, repo.history(nvda.id, interval="quote"))
    assert not reaction.has_data


# =====================================================================
# Evidence Matrix
# =====================================================================


def test_evidence_splits_positive_and_negative(session: Session, sec_source: Source):
    """매출은 늘고 마진은 꺾인 상황 — 양쪽 근거가 모두 나와야 한다."""
    repo = FactRepository(session)
    facts = [repo.add(f) for f in financial_facts(sec_source.id)]
    session.commit()

    matrix = build_evidence_matrix(compute_earnings_delta(facts, "NASDAQ:NVDA"))

    assert matrix.positive
    assert matrix.negative
    assert not matrix.is_one_sided  # 한 방향으로 몰리지 않았다
    assert any("매출" in e.text for e in matrix.positive)
    assert any("영업이익률" in e.text for e in matrix.negative)


def test_every_evidence_cites_facts(session: Session, sec_source: Source):
    repo = FactRepository(session)
    facts = [repo.add(f) for f in financial_facts(sec_source.id)]
    session.commit()

    matrix = build_evidence_matrix(compute_earnings_delta(facts, "NASDAQ:NVDA"))
    for evidence in (*matrix.positive, *matrix.negative):
        assert evidence.is_sourced


def test_capex_increase_is_not_judged(session: Session, sec_source: Source):
    """CapEx 급증은 성장 투자일 수도 비용 부담일 수도 있다 — 단정하지 않는다."""
    repo = FactRepository(session)
    facts = [
        repo.add(make_fact("NASDAQ:NVDA", "capex", "5000", sec_source.id, Q2, "2026-Q2")),
        repo.add(make_fact("NASDAQ:NVDA", "capex", "3000", sec_source.id, Q1, "2026-Q1")),
    ]
    session.commit()

    matrix = build_evidence_matrix(compute_earnings_delta(facts, "NASDAQ:NVDA"))
    assert not matrix.positive
    assert not matrix.negative
    assert any("확인이 필요" in e.text for e in matrix.unknowns)


def test_price_move_goes_to_unknowns_not_evidence(session: Session, nvda: Asset):
    """주가 방향을 긍정/부정 '근거'로 분류하지 않는다 — 그건 해석이다."""
    repo = PriceRepository(session)
    for snapshot in daily_history(nvda.id, ["100", "94", "95"]):
        repo.add(snapshot)
    session.commit()

    reaction = compute_price_reaction(
        "evt", nvda.id, NOW - timedelta(days=2), repo.history(nvda.id, interval="1d")
    )
    matrix = build_evidence_matrix(reaction=reaction)

    assert not matrix.positive
    assert not matrix.negative
    assert any("단정할 수 없다" in e.text for e in matrix.unknowns)


def test_missing_data_becomes_unknown():
    matrix = build_evidence_matrix(missing_data=["매출 수치를 확보하지 못했다"])
    assert [e.kind for e in matrix.unknowns] == [EvidenceKind.UNKNOWN]


# =====================================================================
# Planner
# =====================================================================


def test_earnings_plan_requires_both_comparisons():
    plan = plan_research(ArticleType.EARNINGS)
    assert "revenue" in plan.required_facts
    assert set(plan.required_comparisons) == {"QoQ", "YoY"}
    assert plan.needs_price_reaction


def test_plan_reports_missing_facts():
    plan = plan_research(ArticleType.EARNINGS)
    missing = plan.describe_missing({"revenue"})
    assert any("영업이익" in line for line in missing)
    assert not any("매출" in line for line in missing)


def test_event_plan_needs_no_financials():
    plan = plan_research(ArticleType.EVENT)
    assert plan.required_facts == ()
    assert plan.missing_facts(set()) == []


# =====================================================================
# Research Pack 조립
# =====================================================================


def scored_topic(
    asset: Asset,
    events: list,
    article_type: ArticleType = ArticleType.EARNINGS,
    previous: list[Article] | None = None,
    decision: DuplicateDecision = DuplicateDecision.NEW,
) -> ScoredTopic:
    candidate = TopicCandidate(asset=asset, events=events, article_type=article_type)
    return ScoredTopic(
        candidate=candidate,
        score=82.0,
        breakdown={"importance": 0.9},
        verdict=DuplicateVerdict(decision, 0.1),
        article_type=article_type,
        action="AUTO_DRAFT",
        previous_articles=previous or [],
    )


@pytest.fixture
def full_pack_session(session: Session, nvda: Asset, sec_source: Source):
    """실적 Fact + 일봉 + 실적 사건 + 두 번째 출처까지 갖춘 상태."""
    facts = FactRepository(session)
    for fact in financial_facts(sec_source.id):
        facts.add(fact)

    prices = PriceRepository(session)
    for snapshot in daily_history(nvda.id, [str(100 - i) for i in range(30)]):
        snapshot.volume = 100
        prices.add(snapshot)
    # 신선도는 실제 현재 시각으로 판정되므로 고정 시각을 쓰면 하루 뒤 테스트가 깨진다.
    quote = make_price(nvda.id, utcnow(), "70", change_rate=-0.06)
    quote.interval = "quote"
    prices.add(quote)

    # 두 번째 출처 (minimum_sources=2 충족)
    from market_blog.repository.sources import SourceRepository

    second = SourceRepository(session).add(
        Source(
            id=new_id("src"),
            url="https://www.reuters.com/x",
            publisher="Reuters",
            title="NVIDIA quarterly results",
            source_tier=SourceTier.A,
            published_at=Q2,
            hash=content_hash("https://www.reuters.com/x", "NVIDIA quarterly results"),
        )
    )

    event = make_event(nvda.id, EventType.EARNINGS, NOW - timedelta(days=10), "NVIDIA 실적 발표")
    event.importance_score = 0.9
    event.metrics = {"change_rate": -0.06}
    event.sources.extend([sec_source, second])
    EventRepository(session).add(event)

    session.commit()
    return session, nvda, event


def test_pack_contains_all_designed_sections(full_pack_session):
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))

    assert pack.topic.title == "NVIDIA 실적 발표"
    assert pack.asset.id == "NASDAQ:NVDA"
    assert pack.current_market.price == 70.0
    assert pack.events
    assert not pack.financial_changes.is_empty
    assert pack.price_reaction.returns
    assert pack.positive_evidence
    assert pack.negative_evidence
    assert pack.unknowns
    assert pack.facts
    assert pack.sources
    assert pack.data_as_of


def test_every_number_in_pack_is_traceable_to_a_source(full_pack_session):
    """source traceability — 팩의 모든 Fact 가 출처까지 이어져야 한다."""
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))

    assert pack.facts
    for fact in pack.facts:
        assert pack.source_for_fact(fact.id) is not None


def test_evidence_fact_ids_exist_in_pack(full_pack_session):
    """근거가 참조하는 fact_id 가 팩 안에 없으면 Writer 가 검증할 수 없다."""
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))

    available = pack.fact_ids()
    for evidence in (*pack.positive_evidence, *pack.negative_evidence):
        assert set(evidence.fact_ids) <= available


def test_pack_is_writable_when_data_is_sufficient(full_pack_session):
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))
    assert pack.is_writable
    assert pack.blocking_reasons == []
    assert pack.has_primary_source


def test_pack_blocks_when_not_enough_sources(session: Session, nvda: Asset):
    """출처가 부족하면 글을 쓰지 않는다 (§61)."""
    event = make_event(nvda.id, EventType.PRICE_MOVE, NOW, "급락")
    EventRepository(session).add(event)
    session.commit()

    pack = build_research_pack(session, scored_topic(nvda, [event], ArticleType.EVENT))
    assert not pack.is_writable
    assert RejectReason.NOT_ENOUGH_SOURCES in pack.blocking_reasons
    assert RejectReason.NO_PRIMARY_SOURCE in pack.blocking_reasons


def test_pack_blocks_on_stale_price(session: Session, nvda: Asset, sec_source: Source):
    """오래된 현재가를 최신 정보처럼 쓰지 않는다 (§10)."""
    prices = PriceRepository(session)
    old_quote = make_price(nvda.id, NOW - timedelta(days=5), "100", change_rate=-0.06)
    old_quote.interval = "quote"
    prices.add(old_quote)

    event = make_event(nvda.id, EventType.PRICE_MOVE, NOW, "급락")
    event.sources.append(sec_source)
    EventRepository(session).add(event)
    session.commit()

    pack = build_research_pack(session, scored_topic(nvda, [event], ArticleType.EVENT))
    assert pack.current_market.is_stale
    assert RejectReason.STALE_PRICE in pack.blocking_reasons


def test_pack_detects_fact_conflict(session: Session, nvda: Asset, sec_source: Source):
    """같은 기간 같은 항목에 다른 값이 있으면 Writer 에게 넘기지 않는다 (§62)."""
    facts = FactRepository(session)
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "46700", sec_source.id, Q2, "2026-Q2"))
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "99999", sec_source.id, Q2, "2026-Q2"))
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "44100", sec_source.id, Q1, "2026-Q1"))

    event = make_event(nvda.id, EventType.EARNINGS, NOW, "실적")
    event.sources.append(sec_source)
    EventRepository(session).add(event)
    session.commit()

    pack = build_research_pack(session, scored_topic(nvda, [event]))
    assert RejectReason.FACT_CONFLICT in pack.blocking_reasons
    assert not pack.is_writable


def test_missing_required_facts_surface_as_unknowns(
    session: Session, nvda: Asset, sec_source: Source
):
    """실적 글인데 EPS 가 없으면 '확인 필요'로 드러난다 — 모른 채 쓰지 않는다."""
    facts = FactRepository(session)
    for fact in financial_facts(sec_source.id):
        facts.add(fact)

    event = make_event(nvda.id, EventType.EARNINGS, NOW, "실적")
    event.sources.append(sec_source)
    EventRepository(session).add(event)
    session.commit()

    pack = build_research_pack(session, scored_topic(nvda, [event]))
    unknown_text = " ".join(e.text for e in pack.unknowns)
    assert "EPS" in unknown_text
    assert "순이익" in unknown_text
    assert "EPS 수치를 확보하지 못했다" in pack.missing_data


def test_pack_carries_previous_article_for_what_changed(full_pack_session):
    """UPDATE 판정이면 이전 글 맥락이 실려야 이어서 쓸 수 있다 (Narrative Memory)."""
    session, nvda, event = full_pack_session
    previous = Article(
        id=new_id("art"),
        article_type=ArticleType.EARNINGS,
        market=Market.US,
        title="지난 분기 엔비디아 실적 정리",
        slug="prev",
        summary="매출은 늘었지만 마진이 정체됐다",
        status=ArticleStatus.PUBLISHED,
    )
    ArticleRepository(session).add(previous)
    session.commit()

    topic = scored_topic(
        nvda, [event], ArticleType.WHAT_CHANGED, [previous], DuplicateDecision.UPDATE
    )
    pack = build_research_pack(session, topic)

    assert pack.topic.article_type is ArticleType.WHAT_CHANGED
    assert pack.previous_article_summary
    assert "마진이 정체" in pack.previous_article_summary
    assert previous.title in pack.previous_article_titles


def test_pack_includes_related_assets(full_pack_session):
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))

    ids = {r.asset_id for r in pack.related_assets}
    assert "NASDAQ:AMD" in ids  # config/markets.yaml 의 cross_asset
    assert ids == set(related_asset_ids("NASDAQ:NVDA", load_config()))


def test_related_assets_without_data_are_still_listed(full_pack_session):
    """데이터가 없어도 목록에는 남긴다 — Writer 가 '확인되지 않음'으로 다룰 수 있게."""
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))
    assert any(r.price is None for r in pack.related_assets)


def test_pack_numbers_expose_verifiable_values(full_pack_session):
    """Fact Checker 가 대조할 수치 집합."""
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))

    numbers = pack.numbers()
    assert 46700.0 in numbers  # Q2 매출
    assert 70.0 in numbers  # 현재가
    assert -0.06 in numbers  # 등락률


def test_pack_serializes_for_prompt(full_pack_session):
    session, nvda, event = full_pack_session
    pack = build_research_pack(session, scored_topic(nvda, [event]))

    payload = pack.to_prompt_json()
    assert '"topic"' in payload
    assert '"negative_evidence"' in payload
    assert "NASDAQ:NVDA" in payload


def test_pack_rejects_unknown_fields():
    """Writer 가 임의 필드를 끼워 넣을 수 없다."""
    from pydantic import ValidationError

    from market_blog.research import ResearchPack

    with pytest.raises(ValidationError):
        ResearchPack(
            topic={"title": "t", "article_type": "EVENT"},
            asset={
                "id": "a",
                "symbol": "s",
                "name": "n",
                "market": "US",
                "asset_type": "STOCK",
                "currency": "USD",
            },
            data_as_of=NOW,
            surprise_field="이건 들어갈 수 없다",
        )


def test_one_sided_evidence_is_flagged(session: Session, nvda: Asset, sec_source: Source):
    """긍정 근거만 있으면 Writer 가 균형을 신경 쓰도록 표시된다."""
    facts = FactRepository(session)
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "46700", sec_source.id, Q2, "2026-Q2"))
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "36000", sec_source.id, Q1, "2026-Q1"))

    event = make_event(nvda.id, EventType.EARNINGS, NOW, "실적")
    event.sources.append(sec_source)
    EventRepository(session).add(event)
    session.commit()

    pack = build_research_pack(session, scored_topic(nvda, [event]))
    assert pack.positive_evidence
    assert not pack.negative_evidence
    assert pack.is_one_sided


def test_builder_can_skip_related_assets(full_pack_session):
    from market_blog.research import BuildOptions

    session, nvda, event = full_pack_session
    builder = ResearchPackBuilder(session, load_config(), BuildOptions(include_related=False))
    assert builder.build(scored_topic(nvda, [event])).related_assets == []


# =====================================================================
# Fact Builder
# =====================================================================


def test_store_financial_facts_creates_sources(session: Session):
    dtos = [
        FinancialFactDTO(
            provider="sec",
            source_tier=SourceTier.S,
            source_url="https://www.sec.gov/x",
            subject="NASDAQ:NVDA",
            predicate="revenue",
            value="46700000000",
            value_num=46700000000.0,
            unit="USD",
            period_label="2026-Q2",
            effective_at=Q2,
        )
    ]
    stored = store_financial_facts(session, dtos)
    session.commit()

    assert len(stored) == 1
    assert stored[0].source.source_tier is SourceTier.S
    assert stored[0].freshness_score is not None


def test_store_financial_facts_is_idempotent(session: Session):
    dto = FinancialFactDTO(
        provider="sec",
        source_tier=SourceTier.S,
        source_url="https://www.sec.gov/x",
        subject="NASDAQ:NVDA",
        predicate="revenue",
        value="46700000000",
        value_num=46700000000.0,
        period_label="2026-Q2",
        effective_at=Q2,
    )
    store_financial_facts(session, [dto])
    store_financial_facts(session, [dto])
    session.commit()

    assert len(FactRepository(session).for_subject("NASDAQ:NVDA", "revenue")) == 1
