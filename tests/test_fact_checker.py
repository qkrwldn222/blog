"""Fact Checker + Claims 추출 + Publisher (Step 10)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.asset import Asset
from market_blog.domain.base import utcnow
from market_blog.domain.enums import ArticleStatus, RejectReason, SourceTier
from market_blog.domain.source import Source
from market_blog.llm.schemas import ArticleSection
from market_blog.repository.articles import ArticleRepository
from market_blog.repository.sources import FactRepository, SourceRepository
from market_blog.writing import (
    ClaimKind,
    FactChecker,
    extract_claims,
    publish,
    split_sentences,
)
from market_blog.writing.fact_checker import allowed_values, find_supporting_key
from tests.conftest import make_fact
from tests.test_writer import Q2, make_comment, make_draft, make_pack

# =====================================================================
# 수치 추출 — 무엇을 검증 대상으로 볼 것인가
# =====================================================================


def kinds(text: str) -> list[ClaimKind]:
    return [c.kind for c in extract_claims(text)]


def raws(text: str) -> list[str]:
    return [c.raw for c in extract_claims(text)]


def test_counts_are_not_claims():
    """'달라진 4가지' 의 4 를 검증하려 들면 글이 나오지 못한다."""
    assert extract_claims("엔비디아 실적에서 달라진 4가지") == []
    assert extract_claims("주요 변화 3개를 정리했다") == []


def test_percent_is_a_claim():
    claim = extract_claims("매출이 5.9% 늘었다")[0]
    assert claim.kind is ClaimKind.PERCENT
    assert claim.value == 5.9
    # 팩에 0.059 로 저장돼 있어도 매칭돼야 한다
    assert any(c == pytest.approx(0.059) for c in claim.candidates)


def test_percentage_point_is_distinct_from_percent():
    """%p 와 % 는 의미가 다르다 — 섞으면 글이 틀린다."""
    assert kinds("영업이익률이 1.9%p 개선됐다") == [ClaimKind.POINT]
    assert kinds("영업이익률이 1.9% 개선됐다") == [ClaimKind.PERCENT]


def test_negative_percent_keeps_sign():
    claim = extract_claims("주가는 -4.2% 움직였다")[0]
    assert claim.value == -4.2


def test_korean_money_units_are_scaled():
    claim = extract_claims("매출 152조 원을 기록했다")[0]
    assert claim.kind is ClaimKind.MONEY
    assert claim.value == 152 * 1_000_000_000_000


def test_currency_symbol_is_a_claim():
    claim = extract_claims("주가는 $170.25 였다")[0]
    assert claim.kind is ClaimKind.MONEY
    assert claim.value == 170.25


def test_comma_number_is_a_claim():
    assert kinds("거래량은 412,300,000 주였다") == [ClaimKind.NUMBER]


def test_period_label_is_extracted_not_treated_as_number():
    """'2026년 2분기' 의 2026 이 큰 수로 잡히면 안 된다."""
    claims = extract_claims("2026년 2분기 매출이다")
    assert [c.kind for c in claims] == [ClaimKind.PERIOD]
    assert claims[0].label == "2026-Q2"


def test_date_is_extracted_separately():
    assert kinds("2026-09-17 기준이다") == [ClaimKind.DATE]


def test_volume_multiple_is_a_claim():
    claim = extract_claims("거래량은 평소의 2.1배였다")[0]
    assert claim.kind is ClaimKind.MULTIPLE
    assert claim.value == 2.1


def test_overlapping_patterns_are_not_double_counted():
    """'5.9%' 가 PERCENT 와 NUMBER 로 두 번 잡히면 안 된다."""
    assert raws("매출이 5.9% 늘었다") == ["5.9%"]


def test_sentence_split_handles_korean():
    text = "매출이 늘었다. 하지만 마진은 꺾였다. 다음 분기를 봐야 한다."
    assert len(split_sentences(text)) == 3


def test_sentence_split_keeps_decimals_intact():
    """소수점에서 문장을 자르면 수치가 망가진다."""
    sentences = split_sentences("주가는 170.25 달러였다. 전일 대비 하락했다.")
    assert len(sentences) == 2
    assert "170.25" in sentences[0]


# =====================================================================
# Fact Checker
# =====================================================================


@pytest.fixture
def checker() -> FactChecker:
    return FactChecker(load_config())


def test_verified_article_passes(checker: FactChecker):
    """팩에 있는 수치만 쓴 글은 통과한다."""
    report = checker.check(make_draft(), make_pack())
    assert report.unverified == []
    assert report.passed
    assert report.status is ArticleStatus.READY


def test_invented_number_is_rejected(checker: FactChecker):
    """팩에 없는 수치는 반드시 걸려야 한다 — 이게 이 단계의 존재 이유다."""
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="핵심 요약",
                body="매출은 전분기 대비 42.7% 늘었다.",
                fact_ids=["fact_rev_q2"],
            )
        ]
    )
    report = checker.check(draft, make_pack())

    assert report.unverified
    assert report.reject_reason is RejectReason.UNSOURCED_NUMBER
    assert report.status is ArticleStatus.REJECTED
    assert "42.7%" in report.problems()[0]


def test_rounding_is_tolerated(checker: FactChecker):
    """팩의 0.0589 를 글에서 '5.9%' 로 쓰는 건 정상이다."""
    pack = make_pack()
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="핵심 요약", body="매출이 5.9% 늘었다.", fact_ids=["fact_rev_q2"]
            )
        ]
    )
    assert checker.check(draft, pack).unverified == []


def test_fact_value_is_matched(checker: FactChecker):
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="이번 실적",
                body="2026년 2분기 매출은 46,700 이었다.",
                fact_ids=["fact_rev_q2"],
            )
        ]
    )
    assert checker.check(draft, make_pack()).unverified == []


def test_price_reaction_value_is_matched(checker: FactChecker):
    draft = make_draft(
        sections=[ArticleSection(heading="주가 반응", body="주가는 -4.2% 움직였다.", fact_ids=[])]
    )
    assert checker.check(draft, make_pack()).unverified == []


def test_wrong_period_label_is_rejected(checker: FactChecker):
    """팩에 없는 기간을 쓰면 걸린다 — 기간 혼동은 글을 통째로 틀리게 만든다."""
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="이번 실적",
                body="2025년 3분기 매출은 46,700 이었다.",
                fact_ids=["fact_rev_q2"],
            )
        ]
    )
    report = checker.check(draft, make_pack())
    assert any(c.kind is ClaimKind.PERIOD for check in report.unverified for c in check.unverified)


def test_wrong_period_is_caught_even_without_other_numbers(checker: FactChecker):
    """수치가 없는 문장의 잘못된 기간도 걸려야 한다."""
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="비교", body="2025년 3분기와 비교하면 흐름이 다르다.", fact_ids=[]
            )
        ]
    )
    report = checker.check(draft, make_pack())
    assert report.unverified
    assert report.status is ArticleStatus.REJECTED


def test_comments_are_checked_too(checker: FactChecker):
    """코멘트도 글의 일부다 — 코멘트에 지어낸 숫자가 있으면 걸린다."""
    bad = make_comment(text="마진이 12.4%p 개선된 점이 눈에 띈다.")
    report = checker.check(make_draft(), make_pack(), [bad])

    assert report.unverified
    assert "코멘트" in report.unverified[0].section


def test_fact_map_records_which_sentence_used_which_fact(checker: FactChecker):
    """§36 — '이 숫자 어디서 나왔나'에 답할 수 있어야 한다."""
    report = checker.check(make_draft(), make_pack())
    entries = report.fact_map()

    assert entries
    assert all("sentence_id" in e and "fact_ids" in e for e in entries)
    assert any("fact_rev_q2" in e["fact_ids"] for e in entries)


def test_sentences_without_numbers_are_not_flagged(checker: FactChecker):
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="정리", body="다음 분기 흐름을 함께 볼 필요가 있다.", fact_ids=[]
            )
        ]
    )
    report = checker.check(draft, make_pack())
    assert report.checked_count == 0
    assert report.unverified == []


def test_confidence_drops_with_weak_sources(checker: FactChecker):
    """1차 출처가 없으면 같은 글이라도 신뢰도가 낮다."""
    from market_blog.research.research_pack import SourceRef

    weak = make_pack(
        sources=[
            SourceRef(
                id="src_blog",
                url="https://blog.example/x",
                publisher="블로그",
                title="정리글",
                tier=SourceTier.C,
            )
        ]
    )
    strong_score = checker.check(make_draft(), make_pack()).confidence
    weak_score = checker.check(make_draft(), weak).confidence
    assert weak_score < strong_score


def test_confidence_drops_with_many_unknowns(checker: FactChecker):
    from market_blog.research.research_pack import EvidenceRef

    many = make_pack(unknowns=[EvidenceRef(text=f"확인 필요 {i}") for i in range(5)])
    assert (
        checker.check(make_draft(), many).confidence
        < checker.check(make_draft(), make_pack()).confidence
    )


def test_low_confidence_blocks_ready(checker: FactChecker):
    from market_blog.research.research_pack import SourceRef

    pack = make_pack(
        sources=[
            SourceRef(
                id="src_x",
                url="https://x",
                publisher="unknown",
                title="t",
                tier=SourceTier.D,
            )
        ]
    )
    report = checker.check(make_draft(), pack)
    assert not report.passed
    assert report.reject_reason is RejectReason.LOW_CONFIDENCE


def test_minimum_confidence_comes_from_config(checker: FactChecker):
    assert checker.minimum_confidence == 0.80


# =====================================================================
# Publisher — Article 이 DB 에 남아야 Narrative Memory 가 동작한다
# =====================================================================


@pytest.fixture
def publish_session(session: Session, nvda: Asset, sec_source: Source):
    """팩이 참조하는 Fact/Source 가 실제로 DB 에 있는 상태."""
    facts = FactRepository(session)
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "46700", sec_source.id, Q2, "2026-Q2"))
    facts.add(make_fact("NASDAQ:NVDA", "revenue", "44100", sec_source.id, Q2, "2026-Q1"))

    from market_blog.repository.sources import content_hash

    sources = SourceRepository(session)
    # 팩이 참조하는 id 를 그대로 만들어 둔다 (src_sec / src_reuters).
    sources.add(
        Source(
            id="src_sec",
            url="https://www.sec.gov/x",
            publisher="SEC EDGAR",
            title="NVIDIA 10-Q",
            source_tier=SourceTier.S,
            hash=content_hash("https://www.sec.gov/x", "NVIDIA 10-Q"),
        )
    )
    sources.add(
        Source(
            id="src_reuters",
            url="https://www.reuters.com/x",
            publisher="Reuters",
            title="NVIDIA results",
            source_tier=SourceTier.A,
            hash=content_hash("https://www.reuters.com/x", "NVIDIA results"),
        )
    )
    for fact_id, value, period in (
        ("fact_rev_q2", "46700", "2026-Q2"),
        ("fact_rev_q1", "44100", "2026-Q1"),
    ):
        fact = make_fact("NASDAQ:NVDA", "revenue", value, "src_sec", Q2, period)
        fact.id = fact_id
        facts.add(fact)
    session.flush()
    return session


def test_publish_writes_ready_article(publish_session: Session, tmp_path: Path):
    pack = make_pack()
    report = FactChecker(load_config()).check(make_draft(), pack)
    result = publish(
        publish_session, make_draft(), [make_comment()], pack, report, output_root=tmp_path
    )

    assert result.is_ready
    assert result.path.parent.name == "ready"
    assert result.path.exists()
    assert "엔비디아" in result.path.read_text(encoding="utf-8")


def test_publish_routes_rejected_to_its_own_folder(publish_session: Session, tmp_path: Path):
    """실패한 글도 파일로 남겨야 왜 떨어졌는지 볼 수 있다."""
    draft = make_draft(
        sections=[ArticleSection(heading="핵심", body="매출이 99.9% 늘었다.", fact_ids=[])]
    )
    pack = make_pack()
    report = FactChecker(load_config()).check(draft, pack)
    result = publish(publish_session, draft, [], pack, report, output_root=tmp_path)

    assert not result.is_ready
    assert result.path.parent.name == "rejected"
    assert result.article.reject_reason is RejectReason.UNSOURCED_NUMBER


def test_publish_persists_article_for_narrative_memory(
    publish_session: Session, tmp_path: Path, nvda: Asset
):
    """다음 실행에서 같은 주제를 또 쓰지 않으려면 Article 이 DB 에 남아야 한다."""
    pack = make_pack()
    report = FactChecker(load_config()).check(make_draft(), pack)
    publish(publish_session, make_draft(), [], pack, report, output_root=tmp_path)
    publish_session.commit()

    stored = ArticleRepository(publish_session).recent_for_asset(nvda.id)
    assert len(stored) == 1
    assert stored[0].status is ArticleStatus.READY
    assert stored[0].summary


def test_published_article_links_facts_and_sources(publish_session: Session, tmp_path: Path):
    """source traceability — 글에서 Fact 로, Fact 에서 출처로 이어져야 한다."""
    pack = make_pack()
    report = FactChecker(load_config()).check(make_draft(), pack)
    result = publish(publish_session, make_draft(), [], pack, report, output_root=tmp_path)

    assert result.article.facts
    assert result.article.sources
    assert any(s.source_tier is SourceTier.S for s in result.article.sources)


def test_published_article_stores_fact_map(publish_session: Session, tmp_path: Path):
    pack = make_pack()
    report = FactChecker(load_config()).check(make_draft(), pack)
    result = publish(publish_session, make_draft(), [], pack, report, output_root=tmp_path)

    assert result.article.fact_map
    assert result.article.confidence is not None


def test_published_article_records_topic_id_for_dedup(publish_session: Session, tmp_path: Path):
    """같은 사건을 또 다루지 않도록 event_key 를 남긴다."""
    from market_blog.research.research_pack import TopicRef

    pack = make_pack(
        topic=TopicRef(
            title="NVIDIA 실적 발표",
            article_type=make_pack().topic.article_type,
            event_key="evt-dedup-key",
        )
    )
    report = FactChecker(load_config()).check(make_draft(), pack)
    result = publish(publish_session, make_draft(), [], pack, report, output_root=tmp_path)

    assert result.article.topic_id == "evt-dedup-key"


def test_published_filename_follows_convention(publish_session: Session, tmp_path: Path):
    """`YYYY-MM-DD_{market}_{symbol}_{type}_{slug}.md` (§43)."""
    pack = make_pack()
    report = FactChecker(load_config()).check(make_draft(), pack)
    result = publish(publish_session, make_draft(), [], pack, report, output_root=tmp_path)

    name = result.path.name
    # 날짜는 발행일이다 (data_as_of 가 아니다 — 주말이면 며칠 전이 된다)
    assert name.startswith(f"{utcnow():%Y-%m-%d}_us_nvda_earnings_")
    assert name.endswith(".md")


def test_rejected_article_is_not_counted_as_prior_coverage(
    publish_session: Session, tmp_path: Path, nvda: Asset
):
    """떨어진 글은 '이미 다룬 주제'가 아니다 — 다시 시도할 수 있어야 한다."""
    draft = make_draft(
        sections=[ArticleSection(heading="핵심", body="매출이 99.9% 늘었다.", fact_ids=[])]
    )
    pack = make_pack()
    report = FactChecker(load_config()).check(draft, pack)
    publish(publish_session, draft, [], pack, report, output_root=tmp_path)
    publish_session.commit()

    assert ArticleRepository(publish_session).recent_for_asset(nvda.id) == []


def test_comma_before_currency_is_not_a_number():
    """`[\\d,]+` 로 쓰면 쉼표 하나가 금액이 된다.

    "숫자가 없어, 원인을" 의 ", 원" 이 값 없는 MONEY 로 잡혀
    근거를 찾지 못하고 멀쩡한 글이 UNSOURCED_NUMBER 로 반려됐다.
    """
    assert extract_claims("이 자료에는 숫자가 없어, 원인을 단정하지 않는다") == []
    assert extract_claims("매출은 늘었고, 배당은 없다") == []
    assert extract_claims("증가했고, 억지로 추정하지 않는다") == []


def test_digits_are_still_read_after_the_comma_fix():
    values = {c.value for c in extract_claims("매출 962억 달러, 전분기 대비 2.4배")}
    assert 96200000000.0 in values
    assert 2.4 in values


def test_compound_korean_money_is_read_as_one_number():
    """"2조 7,870억 달러" 는 한국어에서 자연스러운 표기다.

    따로 읽지 않으면 "2조" 와 "7,870억" 으로 쪼개져 둘 다 검증에 실패한다.
    """
    claims = extract_claims("전체 시가총액은 2조 7,870억 달러다")

    assert len(claims) == 1
    assert claims[0].value == pytest.approx(2_787_000_000_000)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("1조 2,000억 원", 1_200_000_000_000),
        ("3억 5,000만 원", 350_000_000),
        ("962억 달러", 96_200_000_000),
        ("2조", 2_000_000_000_000),
    ],
)
def test_korean_units_scale_correctly(text: str, expected: float):
    assert extract_claims(text)[0].value == pytest.approx(expected)


def test_reversed_units_are_not_treated_as_compound():
    """"7,870억 2조" 는 말이 안 된다 — 복합으로 읽으면 엉뚱한 값이 나온다."""
    values = {c.value for c in extract_claims("7,870억 2조")}
    assert 787_000_000_000 in values  # 각각 따로 읽힌다


# =====================================================================
# 뉴스 인용
# =====================================================================


def news_pack(**overrides):  # noqa: ANN201
    from market_blog.domain.enums import SourceTier
    from market_blog.research.research_pack import NewsRef
    from tests.test_writer import NOW, make_pack

    defaults = dict(
        news=[
            NewsRef(
                id="src_news",
                title="Bitcoin cycle bottom may already be in at $58K, says analyst",
                publisher="Cointelegraph",
                tier=SourceTier.C,
                published_at=NOW,
                url="https://example.invalid/n",
            )
        ]
    )
    defaults.update(overrides)
    return make_pack(**defaults)


def test_quoted_number_must_exist_in_the_article():
    """"OO에 따르면 X" 를 쓰려면 OO가 정말 X 라고 했어야 한다."""
    allowed = allowed_values(news_pack())
    quoted = allowed["news:src_news"]

    # "$58K" 를 58 로 읽으면 인용 검증이 어긋난다 — 뉴스 제목에 흔한 표기다.
    assert any(pytest.approx(58000) == v for v in quoted)
    assert not any(pytest.approx(99000) == v for v in quoted)


def test_quoting_without_naming_the_outlet_is_rejected():
    """매체를 빼면 남의 주장이 우리 관측처럼 읽힌다."""
    pack = news_pack()
    draft = make_draft(
        sections=[
            ArticleSection(heading="전망", body="사이클 바닥은 58,000달러다.", fact_ids=[])
        ]
    )

    report = FactChecker(load_config()).check(draft, pack)

    assert report.unattributed
    assert not report.passed


def test_quoting_with_attribution_passes():
    pack = news_pack()
    draft = make_draft(
        sections=[
            ArticleSection(
                heading="전망",
                body="Cointelegraph에 따르면 사이클 바닥은 58,000달러라고 한다.",
                fact_ids=[],
            )
        ]
    )

    report = FactChecker(load_config()).check(draft, pack)

    assert not report.unattributed
    assert not report.unverified


def test_own_data_wins_over_a_coincidental_news_number():
    """같은 숫자가 우리 계산에도 뉴스에도 있으면 **인용이 아니라 관측**이다.

    뉴스 키가 먼저 잡히면 멀쩡한 문장이 "매체를 밝혀라" 로 반려된다.
    """
    from market_blog.domain.enums import SourceTier
    from market_blog.research.research_pack import NewsRef
    from tests.test_writer import NOW

    pack = news_pack(
        news=[
            NewsRef(
                id="src_news",
                title="어떤 기사 46,700 관련",
                publisher="CoinDesk",
                tier=SourceTier.C,
                published_at=NOW,
                url="https://example.invalid/n",
            )
        ]
    )
    allowed = allowed_values(pack)
    claim = next(c for c in extract_claims("매출 46,700") if c.is_numeric)

    key = find_supporting_key(claim, allowed)
    assert key is not None
    assert not key.startswith("news:")
