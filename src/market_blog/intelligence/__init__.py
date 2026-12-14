"""분석 계층 — 수집된 데이터에서 "무엇이 달라졌는지"를 계산한다."""

from market_blog.intelligence.cross_asset import RelatedAsset, collect_related, related_asset_ids
from market_blog.intelligence.duplicate import (
    DuplicateDecision,
    DuplicateDetector,
    DuplicateVerdict,
    Thresholds,
)
from market_blog.intelligence.earnings_delta import (
    EarningsDelta,
    MetricChange,
    compute_earnings_delta,
)
from market_blog.intelligence.event_detector import (
    DetectedEvent,
    Threshold,
    classify_disclosure_title,
    detect_disclosure_event,
    detect_price_events,
)
from market_blog.intelligence.evidence_matrix import (
    Evidence,
    EvidenceKind,
    EvidenceMatrix,
    build_evidence_matrix,
)
from market_blog.intelligence.freshness import (
    STALE_THRESHOLD,
    freshness_score,
    half_life_minutes,
    is_stale,
)
from market_blog.intelligence.market_hours import (
    MarketSession,
    is_market_open,
    reference_time,
)
from market_blog.intelligence.periods import previous_quarter, previous_year
from market_blog.intelligence.price_reaction import PriceReaction, compute_price_reaction
from market_blog.intelligence.similarity import (
    DEFAULT_SIMILARITY,
    LexicalSimilarity,
    TextSimilarity,
    normalize,
)
from market_blog.intelligence.state_topics import generate_state_candidates
from market_blog.intelligence.topic import (
    ScoredTopic,
    TopicCandidate,
    apply_duplicate_decision,
    generate_candidates,
)
from market_blog.intelligence.topic_score import (
    COMPONENTS,
    ScoreBreakdown,
    TopicScorer,
    score_candidates,
)

__all__ = [
    "COMPONENTS",
    "EarningsDelta",
    "Evidence",
    "EvidenceKind",
    "EvidenceMatrix",
    "MarketSession",
    "MetricChange",
    "PriceReaction",
    "RelatedAsset",
    "build_evidence_matrix",
    "collect_related",
    "compute_earnings_delta",
    "compute_price_reaction",
    "previous_quarter",
    "reference_time",
    "previous_year",
    "related_asset_ids",
    "DEFAULT_SIMILARITY",
    "STALE_THRESHOLD",
    "DetectedEvent",
    "DuplicateDecision",
    "DuplicateDetector",
    "DuplicateVerdict",
    "LexicalSimilarity",
    "ScoreBreakdown",
    "ScoredTopic",
    "TextSimilarity",
    "Threshold",
    "Thresholds",
    "TopicCandidate",
    "TopicScorer",
    "apply_duplicate_decision",
    "classify_disclosure_title",
    "detect_disclosure_event",
    "detect_price_events",
    "freshness_score",
    "generate_candidates",
    "generate_state_candidates",
    "half_life_minutes",
    "is_market_open",
    "is_stale",
    "normalize",
    "score_candidates",
]
