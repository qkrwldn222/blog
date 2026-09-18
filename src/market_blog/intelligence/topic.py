"""Topic Candidate — 저장된 Event 를 "글감"으로 묶는다.

한 종목에서 하루에 여러 사건이 나면 글을 여러 개 쓰는 게 아니라 하나로 묶는다.
(실적 발표 + 주가 급락 → "실적은 좋았는데 주가는 왜 떨어졌을까" 한 편)

Article Type 은 대표 사건에서 정하고, 중복 판정이 UPDATE 면 WHAT_CHANGED 로 바꾼다.
이 프로젝트의 대표 콘텐츠 타입이 자연스럽게 나오는 지점이다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from market_blog.domain.article import Article
from market_blog.domain.asset import Asset
from market_blog.domain.base import utcnow
from market_blog.domain.enums import ArticleType, EventType, Market
from market_blog.domain.event import Event

# 사건 유형 → 기본 Article Type
EVENT_TO_ARTICLE: dict[EventType, ArticleType] = {
    EventType.EARNINGS: ArticleType.EARNINGS,
    EventType.GUIDANCE: ArticleType.EARNINGS,
    EventType.PRICE_MOVE: ArticleType.EVENT,
    EventType.VOLUME_SPIKE: ArticleType.EVENT,
    EventType.DISCLOSURE: ArticleType.EVENT,
    EventType.BUYBACK: ArticleType.EVENT,
    EventType.DIVIDEND: ArticleType.EVENT,
    EventType.CAPITAL_RAISE: ArticleType.EVENT,
    EventType.MNA: ArticleType.EVENT,
    EventType.CONTRACT: ArticleType.EVENT,
    EventType.PRODUCT: ArticleType.COMPANY_UPDATE,
    EventType.LEGAL: ArticleType.EVENT,
    EventType.REGULATION: ArticleType.EVENT,
    EventType.MACRO: ArticleType.MACRO,
    EventType.TOKEN_UNLOCK: ArticleType.CRYPTO_UPDATE,
    EventType.NETWORK_UPGRADE: ArticleType.CRYPTO_UPDATE,
    EventType.ETF: ArticleType.CRYPTO_UPDATE,
    EventType.OTHER: ArticleType.EVENT,
}

# 같은 주제로 묶을 시간 창
GROUPING_WINDOW = timedelta(days=2)
# 후보를 만들 사건 조회 구간
DEFAULT_LOOKBACK_DAYS = 3


@dataclass
class TopicCandidate:
    """아직 점수도 중복 판정도 안 된 글감."""

    asset: Asset
    events: list[Event]
    article_type: ArticleType

    @property
    def primary_event(self) -> Event:
        """가장 중요한 사건이 글의 중심이 된다."""
        return max(self.events, key=lambda e: (e.importance_score, e.event_at))

    @property
    def asset_id(self) -> str:
        return self.asset.id

    @property
    def market(self) -> Market:
        return self.asset.market

    @property
    def title(self) -> str:
        return self.primary_event.title

    @property
    def event_key(self) -> str:
        """같은 사건을 이미 다뤘는지 판정하는 키 (Article.topic_id 로 저장된다)."""
        return self.primary_event.dedup_key

    @property
    def occurred_at(self):
        return self.primary_event.event_at

    def has_event_type(self, event_type: EventType) -> bool:
        return any(e.type is event_type for e in self.events)

    def all_sources(self) -> list:
        seen: dict[str, object] = {}
        for event in self.events:
            for source in event.sources:
                seen[source.id] = source
        return list(seen.values())


def generate_candidates(
    session,  # noqa: ANN001
    *,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    min_importance: float = 0.0,
    market: Market | None = None,
) -> list[TopicCandidate]:
    """최근 사건을 자산별로 묶어 글감 후보를 만든다."""
    from market_blog.repository.assets import AssetRepository
    from market_blog.repository.events import EventRepository

    since = utcnow() - timedelta(days=lookback_days)
    events = EventRepository(session).between(since=since, min_importance=min_importance)
    assets = AssetRepository(session)

    grouped: dict[str, list[Event]] = {}
    for event in events:
        grouped.setdefault(event.asset_id, []).append(event)

    candidates: list[TopicCandidate] = []
    for asset_id, asset_events in grouped.items():
        asset = assets.get(asset_id)
        if asset is None:
            continue  # 자산 정보가 없으면 글을 쓸 수 없다
        if market is not None and asset.market is not market:
            continue
        for cluster in _cluster_by_time(asset_events):
            candidates.append(
                TopicCandidate(
                    asset=asset,
                    events=cluster,
                    article_type=_pick_article_type(cluster),
                )
            )

    candidates.sort(key=lambda c: c.primary_event.importance_score, reverse=True)
    return candidates


def _cluster_by_time(events: list[Event]) -> list[list[Event]]:
    """시간적으로 가까운 사건을 한 글감으로 묶는다."""
    ordered = sorted(events, key=lambda e: e.event_at)
    clusters: list[list[Event]] = []

    for event in ordered:
        if clusters and event.event_at - clusters[-1][-1].event_at <= GROUPING_WINDOW:
            clusters[-1].append(event)
        else:
            clusters.append([event])

    return clusters


def _pick_article_type(events: list[Event]) -> ArticleType:
    """가장 중요한 사건의 유형을 따른다.

    단, 실적이 섞여 있으면 실적 글이 된다 — 주가 급락보다 실적이 본질이다.
    """
    if any(e.type in (EventType.EARNINGS, EventType.GUIDANCE) for e in events):
        return ArticleType.EARNINGS
    primary = max(events, key=lambda e: (e.importance_score, e.event_at))
    return EVENT_TO_ARTICLE.get(primary.type, ArticleType.EVENT)


def apply_duplicate_decision(
    candidate: TopicCandidate,
    verdict,  # noqa: ANN001 — DuplicateVerdict
) -> ArticleType:
    """중복 판정을 Article Type 에 반영한다.

    이미 다룬 주제에 새 정보가 생겼다면 "또 같은 뉴스"가 아니라
    "지난번 이후 무엇이 달라졌나"(WHAT_CHANGED)로 쓴다.
    """
    from market_blog.intelligence.duplicate import DuplicateDecision

    if verdict.decision in (DuplicateDecision.UPDATE, DuplicateDecision.FOLLOW_UP):
        return ArticleType.WHAT_CHANGED
    return candidate.article_type


@dataclass
class ScoredTopic:
    """점수와 중복 판정이 끝난 글감."""

    candidate: TopicCandidate
    score: float
    breakdown: dict[str, float]
    verdict: object  # DuplicateVerdict
    article_type: ArticleType
    action: str  # AUTO_DRAFT | CANDIDATE | BACKLOG | SKIP
    previous_articles: list[Article] = field(default_factory=list)

    @property
    def asset_id(self) -> str:
        return self.candidate.asset_id

    @property
    def title(self) -> str:
        return self.candidate.title

    @property
    def is_writable(self) -> bool:
        return self.action in ("AUTO_DRAFT", "CANDIDATE")
