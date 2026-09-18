"""조사 계층 — Writer 가 받을 자료를 구조화한다."""

from market_blog.research.builder import (
    BuildOptions,
    ResearchPackBuilder,
    build_research_pack,
)
from market_blog.research.fact_builder import (
    collect_financials,
    collect_macro,
    store_financial_facts,
    store_macro_facts,
)
from market_blog.research.planner import (
    REQUIRED_FACTS,
    ResearchPlan,
    plan_research,
)
from market_blog.research.research_pack import (
    AssetRef,
    ChangeRef,
    EventRef,
    EvidenceRef,
    FactRef,
    FinancialChanges,
    MacroPointRef,
    MarketSnapshotRef,
    PriceReactionRef,
    RelatedAssetRef,
    ResearchPack,
    SourceRef,
    TopicRef,
)

__all__ = [
    "REQUIRED_FACTS",
    "AssetRef",
    "BuildOptions",
    "ChangeRef",
    "EventRef",
    "EvidenceRef",
    "FactRef",
    "FinancialChanges",
    "MacroPointRef",
    "MarketSnapshotRef",
    "PriceReactionRef",
    "RelatedAssetRef",
    "ResearchPack",
    "ResearchPackBuilder",
    "ResearchPlan",
    "SourceRef",
    "TopicRef",
    "build_research_pack",
    "collect_financials",
    "collect_macro",
    "plan_research",
    "store_financial_facts",
    "store_macro_facts",
]
