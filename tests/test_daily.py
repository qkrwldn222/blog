"""Daily Pipeline (Step 12) — 하루치 전체 실행."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.asset import Asset
from market_blog.domain.base import utcnow
from market_blog.domain.enums import ArticleStatus, AssetType, EventType, Market, SourceTier
from market_blog.domain.source import Source
from market_blog.llm import FakeLLMClient
from market_blog.llm.schemas import ArticleSection, CommentarySet
from market_blog.repository.articles import ArticleRepository
from market_blog.repository.assets import AssetRepository
from market_blog.repository.events import EventRepository
from market_blog.repository.sources import FactRepository, SourceRepository, content_hash
from market_blog.scheduler import DailyReport, DailyRunner
from market_blog.writing.pipeline import ArticlePipeline
from tests.conftest import make_event, make_fact
from tests.test_writer import Q2, make_comment, make_draft

# =====================================================================
# 재료
# =====================================================================


def add_asset(session: Session, asset_id: str, symbol: str, name: str, market: Market) -> Asset:
    return AssetRepository(session).upsert(
        Asset(
            id=asset_id,
            symbol=symbol,
            name=name,
            market=market,
            asset_type=AssetType.STOCK if market is not Market.CRYPTO else AssetType.CRYPTO,
            currency="USD" if market is Market.US else "KRW",
            is_watchlist=True,
        )
    )


def add_event(session: Session, asset: Asset, title: str, importance: float, *sources: Source):
    when = utcnow() - timedelta(hours=1)
    event = make_event(asset.id, EventType.EARNINGS, when, title)
    event.importance_score = importance
    event.metrics = {"change_rate": -0.042, "price": 170.25}
    event.sources.extend(sources)
    return EventRepository(session).add(event)


@pytest.fixture
def market_day(session: Session) -> Session:
    """세 시장 모두에 글감이 있는 하루."""
    sources = SourceRepository(session)
    primary = sources.add(
        Source(
            id="src_sec",
            url="https://www.sec.gov/x",
            publisher="SEC EDGAR",
            title="10-Q",
            source_tier=SourceTier.S,
            hash=content_hash("https://www.sec.gov/x", "10-Q"),
        )
    )
    secondary = sources.add(
        Source(
            id="src_reuters",
            url="https://www.reuters.com/x",
            publisher="Reuters",
            title="results",
            source_tier=SourceTier.A,
            hash=content_hash("https://www.reuters.com/x", "results"),
        )
    )

    facts = FactRepository(session)
    for fact_id, value, period in (
        ("fact_rev_q2", "46700", "2026-Q2"),
        ("fact_rev_q1", "44100", "2026-Q1"),
    ):
        fact = make_fact("NASDAQ:NVDA", "revenue", value, "src_sec", Q2, period)
        fact.id = fact_id
        facts.add(fact)

    plan = [
        ("NASDAQ:NVDA", "NVDA", "NVIDIA", Market.US, 0.95),
        ("NASDAQ:TSLA", "TSLA", "Tesla", Market.US, 0.90),
        ("NASDAQ:AMD", "AMD", "AMD", Market.US, 0.85),
        ("KRX:005930", "005930", "삼성전자", Market.KOREA, 0.88),
        ("CRYPTO:BTC", "BTC", "비트코인", Market.CRYPTO, 0.86),
        ("CRYPTO:ETH", "ETH", "이더리움", Market.CRYPTO, 0.84),
        ("CRYPTO:SOL", "SOL", "솔라나", Market.CRYPTO, 0.82),
    ]
    for asset_id, symbol, name, market, importance in plan:
        asset = add_asset(session, asset_id, symbol, name, market)
        # minimum_sources=2 를 충족해야 글로 나간다.
        add_event(session, asset, f"{name} 실적 발표", importance, primary, secondary)

    session.commit()
    return session


def working_client() -> FakeLLMClient:
    return FakeLLMClient(
        responses={
            "writer": make_draft(),
            "commentary": CommentarySet(comments=[make_comment()]),
        }
    )


def runner(client: FakeLLMClient | None = None) -> DailyRunner:
    cfg = load_config()
    llm = client or working_client()
    return DailyRunner(llm, cfg, pipeline=ArticlePipeline(llm, cfg, use_seo=False))


# =====================================================================
# 시장별 배분 (§54)
# =====================================================================


def test_daily_respects_per_market_quota(market_day: Session, tmp_path: Path):
    """config/topics.yaml 의 시장별 배분을 지킨다 (미장 2, 국장 2, 코인 2)."""
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)

    by_market: dict[Market, int] = {}
    for item in report.ready:
        by_market[item.market] = by_market.get(item.market, 0) + 1

    assert by_market.get(Market.US, 0) <= 2
    assert by_market.get(Market.CRYPTO, 0) <= 2
    assert by_market.get(Market.KOREA, 0) <= 2


def test_daily_respects_max_total(market_day: Session, tmp_path: Path):
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    assert len(report.ready) + len(report.rejected) <= 6


def test_daily_picks_highest_scoring_first(market_day: Session, tmp_path: Path):
    """미장 후보가 3개인데 2개만 쓸 수 있다면 점수가 높은 쪽이 선택된다."""
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    us_symbols = {item.symbol for item in report.ready if item.market is Market.US}

    assert "AMD" not in us_symbols  # 가장 낮은 점수


def test_daily_does_not_force_fill(session: Session, tmp_path: Path):
    """국장 소재가 없으면 0개가 정상이다 (§54)."""
    sources = SourceRepository(session)
    primary = sources.add(
        Source(
            id="src_sec",
            url="https://www.sec.gov/x",
            publisher="SEC EDGAR",
            title="10-Q",
            source_tier=SourceTier.S,
            hash=content_hash("https://www.sec.gov/x", "10-Q"),
        )
    )
    secondary = sources.add(
        Source(
            id="src_reuters",
            url="https://www.reuters.com/x",
            publisher="Reuters",
            title="results",
            source_tier=SourceTier.A,
            hash=content_hash("https://www.reuters.com/x", "results"),
        )
    )
    asset = add_asset(session, "CRYPTO:BTC", "BTC", "비트코인", Market.CRYPTO)
    add_event(session, asset, "비트코인 네트워크 변화", 0.9, primary, secondary)
    session.commit()

    report = runner().run(session, skip_scan=True, output_root=tmp_path)

    assert all(item.market is Market.CRYPTO for item in report.ready)
    assert report.underfilled.get("korea") == 2
    assert report.underfilled.get("us") == 2


def test_no_candidates_is_a_quiet_day_not_an_error(session: Session, tmp_path: Path):
    report = runner().run(session, skip_scan=True, output_root=tmp_path)

    assert report.candidates_found == 0
    assert report.ready == []
    assert report.errors == []


# =====================================================================
# 요약 출력 (§74)
# =====================================================================


def test_summary_matches_the_designed_shape(market_day: Session, tmp_path: Path):
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    lines = report.summary_lines()

    assert any("topic candidates" in line for line in lines)
    assert any("duplicate topics removed" in line for line in lines)
    assert any("research packs completed" in line for line in lines)
    assert any("passed fact-check" in line for line in lines)
    assert any("rejected" in line for line in lines)


def test_ready_entries_read_like_the_design(market_day: Session, tmp_path: Path):
    """'미국주식 / NVDA / EARNINGS' 형태."""
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    assert report.ready

    rendered = str(report.ready[0])
    assert rendered.count("/") == 2
    assert any(label in rendered for label in ("미국주식", "국내주식", "Crypto"))


def test_ready_articles_land_in_ready_folder(market_day: Session, tmp_path: Path):
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)

    for item in report.ready:
        assert item.path.parent.name == "ready"
        assert item.path.exists()


# =====================================================================
# 실패 처리
# =====================================================================


def test_blocked_pack_is_reported_not_crashed(session: Session, tmp_path: Path):
    """출처가 부족한 글감은 거부 목록에 남고 실행은 계속된다."""
    asset = add_asset(session, "NASDAQ:NVDA", "NVDA", "NVIDIA", Market.US)
    event = make_event(asset.id, EventType.PRICE_MOVE, utcnow(), "NVIDIA 급락")
    event.importance_score = 0.9
    event.metrics = {"change_rate": -0.08}
    EventRepository(session).add(event)  # 출처 없음
    session.commit()

    report = runner().run(session, skip_scan=True, output_root=tmp_path)

    assert report.ready == []
    assert report.rejected
    assert "SOURCE" in report.rejected[0][1] or "NOT_ENOUGH" in report.rejected[0][1]


def test_blocking_reason_names_the_missing_data(market_day: Session, tmp_path: Path):
    """'출처 부족'만 보여주면 운영자가 엉뚱한 곳을 찾는다 — 무엇이 없는지 적는다."""
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    blocked = [r for _, r in report.rejected if "NOT_ENOUGH_SOURCES" in r]

    assert blocked
    assert any("확보하지 못했다" in reason for reason in blocked)


def test_llm_failure_does_not_stop_the_run(market_day: Session, tmp_path: Path):
    """한 글이 실패해도 나머지는 계속 시도한다."""
    broken = FakeLLMClient(responses={})  # writer 응답 없음
    report = runner(broken).run(market_day, skip_scan=True, output_root=tmp_path)

    assert report.ready == []
    assert len(report.rejected) >= 1


def test_token_budget_exhaustion_stops_remaining_articles(market_day: Session, tmp_path: Path):
    """예산이 바닥나면 남은 글을 시도하지 않는다 (§52)."""

    class BudgetExhausted(FakeLLMClient):
        def structured(self, **kwargs):
            from market_blog.llm.client import TokenBudgetExceeded

            raise TokenBudgetExceeded("일일 토큰 예산 초과")

    report = runner(BudgetExhausted()).run(market_day, skip_scan=True, output_root=tmp_path)

    assert report.ready == []
    assert any("토큰 예산" in e for e in report.errors)


def test_fact_check_rejection_is_recorded(market_day: Session, tmp_path: Path):
    invented = make_draft(
        sections=[
            ArticleSection(heading="핵심", body="매출이 88.8% 늘었다.", fact_ids=["fact_rev_q2"])
        ]
    )
    client = FakeLLMClient(responses={"writer": invented, "commentary": CommentarySet(comments=[])})
    report = runner(client).run(market_day, skip_scan=True, output_root=tmp_path)

    assert report.ready == []
    assert any("UNSOURCED_NUMBER" in reason for _, reason in report.rejected)


# =====================================================================
# 반복 실행 — Narrative Memory 가 동작하는가
# =====================================================================


def test_second_run_skips_already_covered_topics(market_day: Session, tmp_path: Path):
    """오늘 쓴 글을 내일 또 쓰지 않는다 — 이 프로젝트의 핵심 고리."""
    first = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    market_day.commit()
    assert first.ready

    second = runner().run(market_day, skip_scan=True, output_root=tmp_path)

    assert second.duplicates_removed >= len(first.ready)
    assert len(second.ready) < len(first.ready)


def test_published_articles_are_queryable_after_run(market_day: Session, tmp_path: Path):
    report = runner().run(market_day, skip_scan=True, output_root=tmp_path)
    market_day.commit()

    stored = ArticleRepository(market_day).by_status(ArticleStatus.READY)
    assert len(stored) == len(report.ready)
    assert all(a.output_path for a in stored)
    assert all(a.fact_map for a in stored)


def test_market_filter_limits_the_run(market_day: Session, tmp_path: Path):
    report = runner().run(market_day, skip_scan=True, market="crypto", output_root=tmp_path)
    assert all(item.market is Market.CRYPTO for item in report.ready)


def test_unknown_market_selects_nothing(market_day: Session, tmp_path: Path):
    """알 수 없는 시장이 조용히 '전체'로 처리되면 요청하지 않은 글까지 쓴다."""
    report = runner().run(market_day, skip_scan=True, market="mars", output_root=tmp_path)
    assert report.ready == []
    assert any("mars" in e for e in report.errors)


def test_empty_report_summary_is_printable():
    lines = DailyReport().summary_lines()
    assert len(lines) == 6
    assert "0 topic candidates" in lines[1]
