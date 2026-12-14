"""Topic Score (설계서 §14).

    TopicScore = 0.25*Importance + 0.20*Freshness + 0.15*PriceReaction
               + 0.15*SearchPotential + 0.10*SourceQuality + 0.10*Novelty
               + 0.05*DataCompleteness

주의: 이건 **종목 투자 점수가 아니라 블로그 콘텐츠 가치 점수**다.
"좋은 주식"이 아니라 "지금 글로 쓸 가치가 있는 주제"를 고른다.

각 구성요소를 따로 계산해 `breakdown` 으로 남긴다 — 왜 이 주제가 뽑혔는지 설명 가능해야 한다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from market_blog.config import AppConfig, get_config
from market_blog.domain.article import Article
from market_blog.domain.enums import EventType, SourceTier
from market_blog.intelligence.duplicate import DuplicateDetector, DuplicateVerdict
from market_blog.intelligence.freshness import freshness_score
from market_blog.intelligence.topic import ScoredTopic, TopicCandidate, apply_duplicate_decision

COMPONENTS = (
    "importance",
    "freshness",
    "price_reaction",
    "search_potential",
    "source_quality",
    "novelty",
    "data_completeness",
)

DEFAULT_WEIGHTS: dict[str, float] = {
    "importance": 0.25,
    "freshness": 0.20,
    "price_reaction": 0.15,
    "search_potential": 0.15,
    "source_quality": 0.10,
    "novelty": 0.10,
    "data_completeness": 0.05,
}

DEFAULT_THRESHOLDS: dict[str, float] = {
    "auto_draft": 80,
    "candidate": 65,
    "backlog": 50,
}

# 사건 유형 → Freshness 감쇠 종류. 실적은 오래 살고 가격은 금방 죽는다.
FRESHNESS_KIND: dict[EventType, str] = {
    EventType.EARNINGS: "earnings",
    EventType.GUIDANCE: "earnings",
    EventType.PRICE_MOVE: "quote",
    EventType.VOLUME_SPIKE: "quote",
}
DEFAULT_FRESHNESS_KIND = "disclosure"

# 가격 반응 점수를 1.0 으로 보는 등락률 (10% 움직이면 만점)
PRICE_REACTION_FULL_SCALE = 0.10


@dataclass
class ScoreBreakdown:
    values: dict[str, float]
    weights: dict[str, float]

    @property
    def total(self) -> float:
        """0~100."""
        weighted = sum(self.values.get(k, 0.0) * self.weights.get(k, 0.0) for k in COMPONENTS)
        return round(max(0.0, min(1.0, weighted)) * 100, 1)

    def as_dict(self) -> dict[str, float]:
        return {k: round(self.values.get(k, 0.0), 3) for k in COMPONENTS}


class TopicScorer:
    def __init__(
        self,
        config: AppConfig | None = None,
        detector: DuplicateDetector | None = None,
        *,
        now: datetime | None = None,
    ) -> None:
        self.config = config or get_config()
        self.detector = detector or DuplicateDetector(config=self.config)
        self.now = now
        self.weights = {**DEFAULT_WEIGHTS, **(self.config.get("scoring.topic_score.weights") or {})}
        self.thresholds = {
            **DEFAULT_THRESHOLDS,
            **(self.config.get("scoring.topic_score.thresholds") or {}),
        }

    # --- 진입점 ---

    def score(
        self,
        candidate: TopicCandidate,
        previous_articles: list[Article] | None = None,
    ) -> ScoredTopic:
        previous = previous_articles or []
        verdict = self.detector.check(candidate.title, previous, event_key=candidate.event_key)

        breakdown = ScoreBreakdown(
            values={
                "importance": self._importance(candidate),
                "freshness": self._freshness(candidate),
                "price_reaction": self._price_reaction(candidate),
                "search_potential": self._search_potential(candidate, verdict),
                "source_quality": self._source_quality(candidate),
                "novelty": self._novelty(verdict),
                "data_completeness": self._data_completeness(candidate),
            },
            weights=self.weights,
        )
        total = breakdown.total

        return ScoredTopic(
            candidate=candidate,
            score=total,
            breakdown=breakdown.as_dict(),
            verdict=verdict,
            article_type=apply_duplicate_decision(candidate, verdict),
            action=self.decide(total, verdict),
            previous_articles=previous,
        )

    def decide(self, total: float, verdict: DuplicateVerdict) -> str:
        """점수를 행동으로 바꾼다. 중복이면 점수와 무관하게 SKIP."""
        if verdict.is_blocking:
            return "SKIP"
        if total >= self.thresholds["auto_draft"]:
            return "AUTO_DRAFT"
        if total >= self.thresholds["candidate"]:
            return "CANDIDATE"
        if total >= self.thresholds["backlog"]:
            return "BACKLOG"
        return "SKIP"

    # --- 구성요소 ---

    def _importance(self, candidate: TopicCandidate) -> float:
        """가장 중요한 사건의 중요도. 사건이 여럿이면 소폭 가산한다."""
        base = candidate.importance
        extra = min(0.1, 0.05 * (len(candidate.events) - 1))
        return min(1.0, base + extra)

    def _freshness(self, candidate: TopicCandidate) -> float:
        event = candidate.primary_event
        if event is None:
            # 상태 글감은 관측 시각이 곧 기준이다 — 시세 신선도로 잰다.
            return freshness_score(
                "quote", candidate.occurred_at, now=self.now, config=self.config
            )
        kind = FRESHNESS_KIND.get(event.type, DEFAULT_FRESHNESS_KIND)
        return freshness_score(kind, event.event_at, now=self.now, config=self.config)

    def _price_reaction(self, candidate: TopicCandidate) -> float:
        """실제 시장이 반응했는가. 반응이 없으면 0 — 수치를 지어내지 않는다."""
        magnitudes = [
            abs(float(event.metrics.get("change_rate", 0.0) or 0.0)) for event in candidate.events
        ]
        if candidate.is_state_topic:
            # 상태 글감은 "사건 이후 반응" 이 없다. 대신 고점 대비 위치를 본다 —
            # 고점에 가까울수록 읽을 이유가 크다.
            gap = abs(float(candidate.metrics.get("drawdown_from_high", 0.0) or 0.0))
            return max(0.0, 1.0 - gap / PRICE_REACTION_FULL_SCALE) if gap else 0.0
        if not magnitudes or max(magnitudes) == 0.0:
            return 0.0
        return min(1.0, max(magnitudes) / PRICE_REACTION_FULL_SCALE)

    def _search_potential(self, candidate: TopicCandidate, verdict: DuplicateVerdict) -> float:
        cfg = self.config.get("scoring.search_potential") or {}
        by_type = cfg.get("article_type") or {}
        article_type = apply_duplicate_decision(candidate, verdict)
        base = float(by_type.get(article_type.value, cfg.get("default", 0.5)))
        if candidate.asset.is_watchlist:
            base += float(cfg.get("watchlist_bonus", 0.1))
        return min(1.0, base)

    def _source_quality(self, candidate: TopicCandidate) -> float:
        """가장 신뢰도 높은 출처를 기준으로 본다."""
        table = self.config.get("scoring.source_quality_by_tier") or {}
        scores = [
            float(table.get(source.source_tier.value, 0.0))
            for source in candidate.all_sources()
            if isinstance(source.source_tier, SourceTier)
        ]
        return max(scores) if scores else 0.0

    def _novelty(self, verdict: DuplicateVerdict) -> float:
        """이전 글과 다를수록 높다."""
        return max(0.0, 1.0 - verdict.similarity)

    def _data_completeness(self, candidate: TopicCandidate) -> float:
        """글을 쓸 재료가 갖춰졌는가. 부족하면 점수가 깎여 자연히 뒤로 밀린다."""
        metrics = candidate.metrics
        sources = candidate.all_sources()
        checks = {
            "quote": "price" in metrics,
            # 사건이면 z-score, 상태면 고점 판정 구간 — 둘 다 과거 캔들이 있어야 나온다.
            "candles": "return_z_score" in metrics or "window_days" in metrics,
            "sources": bool(sources),
            "primary_source": any(
                getattr(s, "source_tier", None) is SourceTier.S for s in sources
            ),
        }
        return sum(1 for passed in checks.values() if passed) / len(checks)


def score_candidates(
    session,  # noqa: ANN001
    candidates: list[TopicCandidate],
    *,
    config: AppConfig | None = None,
    lookback_days: int = 45,
    now: datetime | None = None,
) -> list[ScoredTopic]:
    """후보들을 점수순으로 정렬해 돌려준다. 이전 글은 DB 에서 읽는다 (Narrative Memory)."""
    from market_blog.repository.articles import ArticleRepository

    scorer = TopicScorer(config=config, now=now)
    articles = ArticleRepository(session)

    scored = [
        scorer.score(candidate, articles.recent_for_asset(candidate.asset_id, days=lookback_days))
        for candidate in candidates
    ]
    scored.sort(key=lambda topic: topic.score, reverse=True)
    return scored
