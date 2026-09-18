"""Daily Pipeline (설계서 §74).

    scan → 글감 발견 → 점수 → 중복 제거 → 시장별 배분 → Research Pack → 작성 → 검증 → 저장

사용자는 하루에 이 한 줄만 실행한다.

    market-blog daily

**억지로 채우지 않는다** (§54). 국장에 소재가 없으면 0개가 정상이다.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from market_blog.collectors.assets import MARKET_KEYS
from market_blog.collectors.scanner import ScanReport, run_scan
from market_blog.config import AppConfig, get_config
from market_blog.domain.enums import ArticleType, Market
from market_blog.intelligence.duplicate import DuplicateDecision
from market_blog.intelligence.topic import ScoredTopic
from market_blog.intelligence.topic_score import score_candidates
from market_blog.llm.client import LLMClient, LLMError, TokenBudgetExceeded
from market_blog.providers.registry import ProviderRegistry
from market_blog.research.builder import build_research_pack
from market_blog.writing.pipeline import ArticlePipeline, PipelineOutcome

logger = logging.getLogger(__name__)

# 글감을 만들 사건 조회 구간
LOOKBACK_DAYS = 2


@dataclass
class ReadyArticle:
    """READY 목록 한 줄 (§74 의 출력)."""

    market: Market
    symbol: str
    article_type: ArticleType
    title: str
    confidence: float
    path: Path

    def __str__(self) -> str:
        category = MARKET_LABEL.get(self.market, self.market.value)
        return f"{category} / {self.symbol} / {self.article_type.value}"


MARKET_LABEL = {
    Market.KOREA: "국내주식",
    Market.US: "미국주식",
    Market.CRYPTO: "Crypto",
    Market.GLOBAL: "글로벌",
}


@dataclass
class DailyReport:
    """하루치 실행 결과. 설계서 §74 의 요약 출력을 그대로 만든다."""

    scan: ScanReport | None = None
    candidates_found: int = 0
    duplicates_removed: int = 0
    packs_built: int = 0
    packs_blocked: int = 0
    ready: list[ReadyArticle] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)  # (제목, 사유)
    underfilled: dict[str, int] = field(default_factory=dict)  # {시장: 부족분}
    errors: list[str] = field(default_factory=list)

    @property
    def events_collected(self) -> int:
        return self.scan.events_created if self.scan else 0

    def summary_lines(self) -> list[str]:
        return [
            f"{self.events_collected} market events collected",
            f"{self.candidates_found} topic candidates",
            f"{self.duplicates_removed} duplicate topics removed",
            f"{self.packs_built} research packs completed",
            f"{len(self.ready)} articles passed fact-check",
            f"{len(self.rejected)} article{'s' if len(self.rejected) != 1 else ''} rejected",
        ]


class DailyRunner:
    def __init__(
        self,
        client: LLMClient,
        config: AppConfig | None = None,
        *,
        pipeline: ArticlePipeline | None = None,
    ) -> None:
        self.config = config or get_config()
        self.pipeline = pipeline or ArticlePipeline(client, self.config)

    def run(
        self,
        session,  # noqa: ANN001
        registry: ProviderRegistry | None = None,
        *,
        market: str = "all",
        skip_scan: bool = False,
        output_root: Path | None = None,
    ) -> DailyReport:
        report = DailyReport()

        if not skip_scan and registry is not None:
            report.scan = run_scan(session, registry, market, self.config)

        selected = self._select(session, report, market)
        if not selected:
            return report

        for topic in selected:
            self._write_one(session, topic, report, output_root)
            # 토큰 예산이 바닥나면 남은 글은 시도하지 않는다.
            if any("토큰 예산" in e for e in report.errors):
                break

        return report

    # --- 주제 선정 ---

    def _select(
        self,
        session,  # noqa: ANN001
        report: DailyReport,
        market: str,
    ) -> list[ScoredTopic]:
        from market_blog.intelligence.topic import generate_candidates

        wanted = None
        if market != "all":
            wanted = MARKET_KEYS.get(market.lower())
            if wanted is None:
                # 알 수 없는 시장을 None(=전체)으로 흘리면 요청하지 않은 시장까지 쓴다.
                report.errors.append(f"알 수 없는 시장: {market}")
                return []

        candidates = generate_candidates(session, lookback_days=LOOKBACK_DAYS, market=wanted)
        report.candidates_found = len(candidates)
        if not candidates:
            return []

        scored = score_candidates(session, candidates)
        report.duplicates_removed = sum(
            1 for t in scored if t.verdict.decision is DuplicateDecision.SKIP
        )

        return self._balance(scored, report)

    def _balance(self, scored: list[ScoredTopic], report: DailyReport) -> list[ScoredTopic]:
        """시장별 배분 (§54). 소재가 없으면 억지로 채우지 않는다."""
        quotas = self._quotas()
        max_total = self._max_total()

        picked: list[ScoredTopic] = []
        per_market: dict[str, int] = defaultdict(int)

        for topic in scored:  # 점수 내림차순
            if not topic.is_writable:
                continue
            if len(picked) >= max_total:
                break
            key = _market_key(topic.candidate.market)
            if key is None or per_market[key] >= quotas.get(key, 0):
                continue
            picked.append(topic)
            per_market[key] += 1

        for key, quota in quotas.items():
            shortfall = quota - per_market[key]
            if shortfall > 0:
                report.underfilled[key] = shortfall

        return picked

    def _quotas(self) -> dict[str, int]:
        balance = self.config.get("topics.balance") or {}
        daily = self.config.get("app.daily") or {}
        quotas: dict[str, int] = {}
        for key in MARKET_KEYS:
            # app.daily.<market>.count 가 있으면 그것을, 없으면 topics.balance.<market>
            configured = (daily.get(key) or {}).get("count")
            quotas[key] = int(configured if configured is not None else balance.get(key, 0))
        return quotas

    def _max_total(self) -> int:
        daily_max = (self.config.get("app.daily") or {}).get("max_total")
        article_max = self.config.get("app.article.max_articles_per_day", 6)
        return int(daily_max if daily_max is not None else article_max)

    # --- 작성 ---

    def _write_one(
        self,
        session,  # noqa: ANN001
        topic: ScoredTopic,
        report: DailyReport,
        output_root: Path | None,
    ) -> None:
        pack = build_research_pack(session, topic, self.config)

        if not pack.is_writable:
            report.packs_blocked += 1
            report.rejected.append((topic.title, _blocking_detail(pack)))
            return

        report.packs_built += 1

        try:
            outcome = self.pipeline.run(session, pack, output_root=output_root)
        except TokenBudgetExceeded as exc:
            report.errors.append(f"토큰 예산 소진 — 남은 글은 건너뛴다: {exc}")
            return
        except LLMError as exc:
            report.rejected.append((topic.title, f"LLM 오류: {exc}"))
            return

        _record_outcome(outcome, topic, report)


def _blocking_detail(pack) -> str:  # noqa: ANN001 - ResearchPack
    """차단 사유를 사람이 조치할 수 있는 형태로.

    출처는 충분한데 실적 수치가 없어 NOT_ENOUGH_SOURCES 가 뜨면
    운영자가 엉뚱한 곳(출처)을 찾게 된다 — 무엇이 없는지 함께 적는다.
    """
    reasons = ", ".join(r.value for r in pack.blocking_reasons)
    if pack.missing_data:
        return f"{reasons} ({'; '.join(pack.missing_data)})"
    return reasons


def _record_outcome(outcome: PipelineOutcome, topic: ScoredTopic, report: DailyReport) -> None:
    if outcome.published is None:
        reason = outcome.errors[0] if outcome.errors else "작성 실패"
        report.rejected.append((topic.title, reason))
        return

    if outcome.is_ready:
        report.ready.append(
            ReadyArticle(
                market=outcome.pack.asset.market,
                symbol=outcome.pack.asset.symbol,
                article_type=outcome.pack.topic.article_type,
                title=outcome.published.article.title,
                confidence=outcome.report.confidence if outcome.report else 0.0,
                path=outcome.published.path,
            )
        )
        return

    reason = (
        outcome.report.reject_reason.value
        if outcome.report and outcome.report.reject_reason
        else "UNKNOWN"
    )
    report.rejected.append((topic.title, reason))


def _market_key(market: Market) -> str | None:
    for key, value in MARKET_KEYS.items():
        if value is market:
            return key
    return None
