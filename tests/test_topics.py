"""Topic Score + Duplicate Detector (Step 7)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.article import Article
from market_blog.domain.asset import Asset
from market_blog.domain.base import new_id
from market_blog.domain.enums import ArticleStatus, ArticleType, EventType, Market
from market_blog.intelligence import (
    DuplicateDecision,
    DuplicateDetector,
    LexicalSimilarity,
    ScoreBreakdown,
    Thresholds,
    TopicCandidate,
    TopicScorer,
    generate_candidates,
    normalize,
    score_candidates,
)
from market_blog.intelligence.topic import EVENT_TO_ARTICLE
from market_blog.repository.articles import ArticleRepository
from market_blog.repository.events import EventRepository
from tests.conftest import make_event

NOW = datetime(2026, 9, 17, 12, 0, tzinfo=UTC)


# =====================================================================
# 유사도
# =====================================================================


def test_normalize_strips_punctuation_and_filler():
    assert normalize("엔비디아 실적, 이번 정리!") == "엔비디아 실적"


def test_korean_particles_do_not_break_similarity():
    """'엔비디아가' vs '엔비디아는' — 조사 차이로 다른 글이 되면 안 된다.

    단어 토큰 방식이면 두 문장이 거의 무관하게 나온다. 문자 n-gram 은 유사도를 유지한다.
    """
    similarity = LexicalSimilarity()
    similar = similarity.score("엔비디아가 실적을 발표했다", "엔비디아는 실적을 발표했다")
    unrelated = similarity.score("엔비디아가 실적을 발표했다", "비트코인 네트워크 업그레이드")

    assert similar > 0.6
    assert similar > unrelated * 5


def test_identical_text_scores_one():
    assert LexicalSimilarity().score("삼성전자 자사주 매입", "삼성전자 자사주 매입") == 1.0


def test_unrelated_text_scores_low():
    score = LexicalSimilarity().score("엔비디아 실적 발표", "비트코인 네트워크 업그레이드")
    assert score < 0.2


def test_empty_text_is_safe():
    assert LexicalSimilarity().score("", "엔비디아") == 0.0


# =====================================================================
# 중복 판정
# =====================================================================


def article(title: str, summary: str = "", topic_id: str | None = None) -> Article:
    return Article(
        id=new_id("art"),
        article_type=ArticleType.EVENT,
        market=Market.US,
        title=title,
        slug="x",
        summary=summary or None,
        topic_id=topic_id,
        status=ArticleStatus.READY,
    )


@pytest.fixture
def detector() -> DuplicateDetector:
    return DuplicateDetector(thresholds=Thresholds(skip=0.90, update=0.75))


def test_no_previous_articles_is_new(detector: DuplicateDetector):
    verdict = detector.check("엔비디아 실적 발표", [])
    assert verdict.decision is DuplicateDecision.NEW
    assert verdict.similarity == 0.0


def test_same_event_key_is_skipped_regardless_of_title(detector: DuplicateDetector):
    """같은 사건을 이미 다뤘으면 제목을 바꿔 써도 중복이다."""
    previous = [article("전혀 다른 제목", topic_id="evt-key-1")]
    verdict = detector.check("엔비디아 실적 발표", previous, event_key="evt-key-1")
    assert verdict.decision is DuplicateDecision.SKIP
    assert "같은 사건" in verdict.reason


def test_near_identical_title_is_skipped(detector: DuplicateDetector):
    verdict = detector.check(
        "엔비디아 실적 발표 이후 주가 급락", [article("엔비디아 실적 발표 이후 주가 급락")]
    )
    assert verdict.decision is DuplicateDecision.SKIP
    assert verdict.is_blocking


def test_similar_topic_becomes_update(detector: DuplicateDetector):
    """비슷하지만 같지 않으면 '지난번 이후 무엇이 달라졌나'로 쓴다."""
    detector.thresholds = Thresholds(skip=0.95, update=0.55)
    verdict = detector.check(
        "엔비디아 실적 발표 이후 주가 하락", [article("엔비디아 실적 발표 이후 주가 급락")]
    )
    assert verdict.decision is DuplicateDecision.UPDATE
    assert verdict.needs_previous_context
    assert not verdict.is_blocking


def test_different_topic_is_new(detector: DuplicateDetector):
    verdict = detector.check("비트코인 네트워크 업그레이드", [article("엔비디아 실적 발표")])
    assert verdict.decision is DuplicateDecision.NEW


def test_verdict_reports_matched_article(detector: DuplicateDetector):
    previous = article("엔비디아 실적 발표 이후 주가 급락")
    verdict = detector.check("엔비디아 실적 발표 이후 주가 급락", [previous])
    assert verdict.matched_article_id == previous.id
    assert verdict.matched_title == previous.title


def test_thresholds_come_from_config():
    thresholds = Thresholds.from_config(load_config())
    assert thresholds.skip == 0.90
    assert thresholds.update == 0.75


def test_summary_participates_in_comparison(detector: DuplicateDetector):
    """제목만으로는 짧아 판정이 흔들린다 — 요약도 함께 본다."""
    with_summary = article("실적 정리", summary="엔비디아 2026 2분기 매출과 마진 변화")
    verdict = detector.check("엔비디아 2026 2분기 매출과 마진 변화 실적 정리", [with_summary])
    assert verdict.similarity > 0.6


# =====================================================================
# Topic Candidate 생성
# =====================================================================


@pytest.fixture
def scored_session(session: Session, nvda: Asset, sec_source):
    """NVDA 에 실적 + 주가급락 두 사건이 있는 상태."""
    repo = EventRepository(session)

    earnings = make_event(nvda.id, EventType.EARNINGS, NOW - timedelta(hours=2), "NVIDIA 실적 발표")
    earnings.importance_score = 0.9
    earnings.sources.append(sec_source)
    repo.add(earnings)

    drop = make_event(nvda.id, EventType.PRICE_MOVE, NOW - timedelta(hours=1), "NVIDIA 급락 6.0%")
    drop.importance_score = 0.75
    drop.metrics = {"change_rate": -0.06, "price": 170.25, "return_z_score": -3.1}
    drop.sources.append(sec_source)
    repo.add(drop)

    session.commit()
    return session


def test_candidates_group_events_of_same_asset(scored_session: Session):
    """실적과 주가 급락은 글 두 편이 아니라 한 편이다."""
    candidates = generate_candidates(scored_session, lookback_days=7)
    assert len(candidates) == 1
    assert len(candidates[0].events) == 2


def test_earnings_wins_article_type_over_price_move(scored_session: Session):
    """주가가 더 눈에 띄어도 본질은 실적이다."""
    candidate = generate_candidates(scored_session, lookback_days=7)[0]
    assert candidate.article_type is ArticleType.EARNINGS


def test_primary_event_is_most_important(scored_session: Session):
    candidate = generate_candidates(scored_session, lookback_days=7)[0]
    assert candidate.primary_event.type is EventType.EARNINGS


def test_distant_events_are_separate_topics(session: Session, nvda: Asset):
    repo = EventRepository(session)
    repo.add(make_event(nvda.id, EventType.PRICE_MOVE, NOW - timedelta(hours=1), "급락"))
    repo.add(make_event(nvda.id, EventType.PRICE_MOVE, NOW - timedelta(days=20), "옛날 급등"))
    session.commit()

    candidates = generate_candidates(session, lookback_days=30)
    assert len(candidates) == 2  # 시간이 멀면 다른 주제


def test_candidates_filtered_by_market(scored_session: Session):
    assert generate_candidates(scored_session, lookback_days=7, market=Market.US)
    assert generate_candidates(scored_session, lookback_days=7, market=Market.KOREA) == []


def test_event_to_article_type_covers_all_event_types():
    """새 EventType 을 추가하고 매핑을 잊으면 EVENT 로 떨어진다 — 의도한 것만 남긴다."""
    missing = [t for t in EventType if t not in EVENT_TO_ARTICLE]
    assert missing == []


# =====================================================================
# Topic Score
# =====================================================================


def test_score_breakdown_sums_weighted_components():
    breakdown = ScoreBreakdown(
        values=dict.fromkeys(
            (
                "importance",
                "freshness",
                "price_reaction",
                "search_potential",
                "source_quality",
                "novelty",
                "data_completeness",
            ),
            1.0,
        ),
        weights=load_config().get("scoring.topic_score.weights"),
    )
    assert breakdown.total == 100.0


def test_score_is_bounded():
    weights = load_config().get("scoring.topic_score.weights")
    assert ScoreBreakdown(values={}, weights=weights).total == 0.0


def test_high_value_topic_scores_well(scored_session: Session):
    topic = score_candidates(
        scored_session, generate_candidates(scored_session, lookback_days=7), now=NOW
    )[0]
    assert topic.score >= 65
    assert topic.action in ("AUTO_DRAFT", "CANDIDATE")
    assert topic.is_writable


def test_breakdown_explains_the_score(scored_session: Session):
    """왜 이 주제가 뽑혔는지 설명 가능해야 한다."""
    topic = score_candidates(
        scored_session, generate_candidates(scored_session, lookback_days=7), now=NOW
    )[0]
    assert topic.breakdown["importance"] >= 0.9
    assert topic.breakdown["source_quality"] == 1.0  # Tier S
    assert topic.breakdown["price_reaction"] > 0.5  # -6% 반응
    assert topic.breakdown["novelty"] == 1.0  # 이전 글 없음


def test_stale_event_scores_lower(session: Session, nvda: Asset, sec_source):
    """같은 사건이라도 오래되면 콘텐츠 가치가 떨어진다."""
    repo = EventRepository(session)
    for label, when in (("fresh", NOW - timedelta(hours=1)), ("old", NOW - timedelta(days=30))):
        event = make_event(nvda.id, EventType.PRICE_MOVE, when, f"NVIDIA 급락 {label}")
        event.importance_score = 0.8
        event.metrics = {"change_rate": -0.06}
        event.sources.append(sec_source)
        repo.add(event)
    session.commit()

    scored = score_candidates(session, generate_candidates(session, lookback_days=60), now=NOW)
    by_title = {t.title: t.score for t in scored}
    assert by_title["NVIDIA 급락 fresh"] > by_title["NVIDIA 급락 old"]


def test_missing_sources_lower_completeness(session: Session, nvda: Asset):
    """출처 없는 사건은 점수가 깎여 자연히 뒤로 밀린다."""
    event = make_event(nvda.id, EventType.PRICE_MOVE, NOW, "출처 없는 급락")
    event.importance_score = 0.9
    EventRepository(session).add(event)
    session.commit()

    topic = score_candidates(session, generate_candidates(session, lookback_days=7), now=NOW)[0]
    assert topic.breakdown["source_quality"] == 0.0
    assert topic.breakdown["data_completeness"] < 0.5


def test_no_price_reaction_scores_zero_not_guessed(session: Session, nvda: Asset, sec_source):
    """시장이 반응하지 않았으면 0 이다 — 수치를 지어내지 않는다."""
    event = make_event(nvda.id, EventType.DISCLOSURE, NOW, "정기 공시")
    event.importance_score = 0.45
    event.sources.append(sec_source)
    EventRepository(session).add(event)
    session.commit()

    topic = score_candidates(session, generate_candidates(session, lookback_days=7), now=NOW)[0]
    assert topic.breakdown["price_reaction"] == 0.0


def test_thresholds_map_score_to_action():
    scorer = TopicScorer(config=load_config())
    from market_blog.intelligence import DuplicateVerdict

    fresh = DuplicateVerdict(DuplicateDecision.NEW, 0.0)
    assert scorer.decide(85, fresh) == "AUTO_DRAFT"
    assert scorer.decide(70, fresh) == "CANDIDATE"
    assert scorer.decide(55, fresh) == "BACKLOG"
    assert scorer.decide(30, fresh) == "SKIP"


def test_duplicate_forces_skip_regardless_of_score():
    """점수가 아무리 높아도 이미 다룬 주제면 쓰지 않는다."""
    from market_blog.intelligence import DuplicateVerdict

    scorer = TopicScorer(config=load_config())
    duplicate = DuplicateVerdict(DuplicateDecision.SKIP, 0.95)
    assert scorer.decide(99, duplicate) == "SKIP"


def test_multiple_events_add_small_importance_bonus(session: Session, nvda: Asset, sec_source):
    repo = EventRepository(session)
    single = make_event(nvda.id, EventType.PRICE_MOVE, NOW, "단일 사건")
    single.importance_score = 0.7
    single.sources.append(sec_source)
    repo.add(single)
    session.commit()

    scorer = TopicScorer(config=load_config(), now=NOW)
    candidate = generate_candidates(session, lookback_days=7)[0]
    one_event = scorer.score(candidate).breakdown["importance"]

    doubled = TopicCandidate(asset=nvda, events=[single, single], article_type=ArticleType.EVENT)
    assert scorer.score(doubled).breakdown["importance"] > one_event


# =====================================================================
# Narrative Memory 연결 — 여기서 WHAT_CHANGED 가 나온다
# =====================================================================


def test_previous_article_turns_topic_into_what_changed(scored_session: Session, nvda: Asset):
    """이미 다룬 종목에 비슷한 소재가 또 나오면 '무엇이 달라졌나'로 쓴다."""
    previous = article("NVIDIA 실적 발표 이후 주가 흐름")
    previous.assets.append(nvda)
    ArticleRepository(scored_session).add(previous)
    scored_session.commit()

    detector = DuplicateDetector(thresholds=Thresholds(skip=0.95, update=0.35))
    scorer = TopicScorer(config=load_config(), detector=detector, now=NOW)
    candidate = generate_candidates(scored_session, lookback_days=7)[0]
    topic = scorer.score(candidate, [previous])

    assert topic.verdict.decision is DuplicateDecision.UPDATE
    assert topic.article_type is ArticleType.WHAT_CHANGED  # EARNINGS 에서 바뀜
    assert topic.verdict.needs_previous_context


def test_narrative_memory_is_read_from_db(scored_session: Session, nvda: Asset):
    """score_candidates 는 이전 글을 DB 에서 직접 읽는다."""
    previous = article("NVIDIA 실적 발표")
    previous.assets.append(nvda)
    ArticleRepository(scored_session).add(previous)
    scored_session.commit()

    topic = score_candidates(
        scored_session, generate_candidates(scored_session, lookback_days=7), now=NOW
    )[0]
    assert topic.previous_articles
    assert topic.breakdown["novelty"] < 1.0  # 이전 글이 있으면 신규성이 깎인다


def test_drafts_do_not_count_as_previous_coverage(scored_session: Session, nvda: Asset):
    """아직 초안인 글은 '이미 다룬 주제'가 아니다."""
    draft = article("NVIDIA 실적 발표 이후 주가 급락")
    draft.status = ArticleStatus.DRAFT
    draft.assets.append(nvda)
    ArticleRepository(scored_session).add(draft)
    scored_session.commit()

    topic = score_candidates(
        scored_session, generate_candidates(scored_session, lookback_days=7), now=NOW
    )[0]
    assert topic.previous_articles == []
    assert topic.verdict.decision is DuplicateDecision.NEW


def test_results_are_sorted_by_score(session: Session, nvda: Asset, sec_source):
    repo = EventRepository(session)
    for importance, title in ((0.3, "사소한 공시"), (0.95, "중요한 실적")):
        event = make_event(
            nvda.id,
            EventType.DISCLOSURE,
            NOW - timedelta(days=importance * 10),
            title,
        )
        event.importance_score = importance
        event.sources.append(sec_source)
        repo.add(event)
    session.commit()

    scored = score_candidates(session, generate_candidates(session, lookback_days=30), now=NOW)
    assert scored == sorted(scored, key=lambda t: t.score, reverse=True)


def test_scoring_empty_candidates_is_safe(session: Session):
    assert score_candidates(session, []) == []


def test_topic_score_is_not_an_investment_score(scored_session: Session):
    """문서화된 의미 확인: 점수가 높다 == 글감으로 좋다 (주식이 좋다가 아니다).

    실제로 -6% 급락이 price_reaction 점수를 **올린다**.
    """
    topic = score_candidates(
        scored_session, generate_candidates(scored_session, lookback_days=7), now=NOW
    )[0]
    change = topic.candidate.events[-1].metrics.get("change_rate")
    assert change < 0  # 주가는 하락했는데
    assert topic.breakdown["price_reaction"] > 0.5  # 콘텐츠 가치는 높다
