"""Research Pack 조립.

선정된 글감(ScoredTopic) → DB 조회 → 계산 → ResearchPack.

여기서 **Error Policy(설계서 §61)** 를 적용한다.
데이터가 부족하면 글을 억지로 만들지 않고 차단 사유를 붙여 돌려준다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from market_blog.config import AppConfig, get_config
from market_blog.domain.article import Article
from market_blog.domain.base import utcnow
from market_blog.domain.enums import RejectReason
from market_blog.domain.fact import Fact
from market_blog.intelligence.cross_asset import collect_related
from market_blog.intelligence.earnings_delta import (
    EarningsDelta,
    MetricChange,
    compute_earnings_delta,
)
from market_blog.intelligence.evidence_matrix import EvidenceMatrix, build_evidence_matrix
from market_blog.intelligence.freshness import is_stale
from market_blog.intelligence.periods import describe as describe_period
from market_blog.intelligence.price_reaction import PriceReaction, compute_price_reaction
from market_blog.intelligence.topic import ScoredTopic
from market_blog.research.planner import ResearchPlan, plan_research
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

# 가격 반응 계산에 쓸 일봉 구간
PRICE_HISTORY_DAYS = 90
# 재무 Fact 조회 구간 (분기 8개 ≈ 2년)
FINANCIAL_LOOKBACK_DAYS = 800
# 거시지표는 최근 것만 싣는다
MACRO_LOOKBACK_DAYS = 30


@dataclass
class BuildOptions:
    price_history_days: int = PRICE_HISTORY_DAYS
    macro_lookback_days: int = MACRO_LOOKBACK_DAYS
    include_related: bool = True


class ResearchPackBuilder:
    def __init__(
        self,
        session,  # noqa: ANN001
        config: AppConfig | None = None,
        options: BuildOptions | None = None,
    ) -> None:
        self.session = session
        self.config = config or get_config()
        self.options = options or BuildOptions()

    def build(self, topic: ScoredTopic) -> ResearchPack:
        asset = topic.candidate.asset
        plan = plan_research(
            topic.article_type,
            needs_previous_article=topic.verdict.needs_previous_context,
            macro_series=tuple(self._macro_series(asset)),
        )

        facts = self._load_facts(asset.id)
        # 충돌은 **필터링 전 원본** 에서 찾는다. 걸러낸 뒤 보면 이미 한쪽 값만 남아 있다.
        conflicts = detect_fact_conflicts(facts)
        delta = compute_earnings_delta(facts, asset.id)
        reaction = self._price_reaction(topic)
        market = self._current_market(asset)

        available = {f.predicate for f in facts}
        missing = plan.describe_missing(available)
        matrix = build_evidence_matrix(delta, reaction, missing_data=missing)

        used_facts = self._used_facts(facts, delta, matrix)
        sources = self._sources_for(used_facts, topic)

        pack = ResearchPack(
            topic=TopicRef(
                title=topic.title,
                article_type=topic.article_type,
                score=topic.score,
                score_breakdown=topic.breakdown,
                duplicate_decision=topic.verdict.decision.value,
                event_key=topic.candidate.event_key,
            ),
            asset=AssetRef(
                id=asset.id,
                symbol=asset.symbol,
                name=asset.name,
                market=asset.market,
                asset_type=asset.asset_type.value,
                currency=asset.currency,
                sector=asset.sector,
            ),
            current_market=market,
            events=[_event_ref(e) for e in topic.candidate.events],
            financial_changes=_financial_changes(delta),
            price_reaction=_price_reaction_ref(reaction),
            positive_evidence=[_evidence_ref(e) for e in matrix.positive],
            negative_evidence=[_evidence_ref(e) for e in matrix.negative],
            unknowns=[_evidence_ref(e) for e in matrix.unknowns],
            macro_context=self._macro_context(plan),
            related_assets=self._related(asset.id),
            previous_article_summary=_previous_summary(topic.previous_articles),
            previous_article_titles=[a.title for a in topic.previous_articles],
            facts=[_fact_ref(f) for f in used_facts],
            sources=sources,
            data_as_of=utcnow(),
            blocking_reasons=[],
            missing_data=missing,
        )

        return pack.model_copy(
            update={"blocking_reasons": self._blocking_reasons(pack, plan, conflicts)}
        )

    # --- 차단 사유 (Error Policy) ---

    def _blocking_reasons(
        self, pack: ResearchPack, plan: ResearchPlan, conflicts: list[str]
    ) -> list[RejectReason]:
        reasons: list[RejectReason] = []
        minimum_sources = int(self.config.get("app.article.minimum_sources", 2) or 2)
        require_primary = bool(
            self.config.get("app.article.require_primary_source_for_financials", True)
        )

        if len(pack.sources) < minimum_sources:
            reasons.append(RejectReason.NOT_ENOUGH_SOURCES)

        if require_primary and not pack.has_primary_source:
            reasons.append(RejectReason.NO_PRIMARY_SOURCE)

        if pack.current_market.is_stale:
            reasons.append(RejectReason.STALE_PRICE)

        # 실적 글인데 실적 수치가 없으면 쓸 수 없다.
        if plan.required_facts and pack.financial_changes.is_empty:
            available = {f.predicate for f in pack.facts}
            if plan.missing_facts(available):
                reasons.append(RejectReason.NOT_ENOUGH_SOURCES)

        if conflicts:
            reasons.append(RejectReason.FACT_CONFLICT)

        return list(dict.fromkeys(reasons))

    # --- 조회 ---

    def _load_facts(self, asset_id: str) -> list[Fact]:
        from market_blog.repository.sources import FactRepository

        since = utcnow() - timedelta(days=FINANCIAL_LOOKBACK_DAYS)
        return [
            f for f in FactRepository(self.session).for_subject(asset_id) if f.effective_at >= since
        ]

    def _current_market(self, asset) -> MarketSnapshotRef:  # noqa: ANN001
        from market_blog.repository.assets import PriceRepository

        prices = PriceRepository(self.session)
        snapshot = prices.latest(asset.id, interval="quote") or prices.latest(asset.id)
        if snapshot is None:
            return MarketSnapshotRef()

        return MarketSnapshotRef(
            price=float(snapshot.price),
            currency=asset.currency,
            change_rate=snapshot.change_rate,
            volume=snapshot.volume,
            as_of=snapshot.timestamp,
            # 장이 닫혀 있으면 마지막 종가가 최신값이다 — 시장을 넘겨 그렇게 판정한다.
            is_stale=is_stale("quote", snapshot.timestamp, config=self.config, market=asset.market),
        )

    def _price_reaction(self, topic: ScoredTopic) -> PriceReaction | None:
        from market_blog.repository.assets import PriceRepository

        event = topic.candidate.primary_event
        since = event.event_at - timedelta(days=self.options.price_history_days)
        history = PriceRepository(self.session).history(topic.asset_id, since=since, interval="1d")
        if not history:
            return None
        return compute_price_reaction(event.id, topic.asset_id, event.event_at, history)

    def _macro_series(self, asset) -> list[str]:  # noqa: ANN001
        from market_blog.collectors.assets import MARKET_KEYS

        for key, market in MARKET_KEYS.items():
            if market is asset.market:
                cfg = (self.config.markets.get("markets") or {}).get(key, {})
                return list(cfg.get("macro_series") or [])
        return []

    def _macro_context(self, plan: ResearchPlan) -> list[MacroPointRef]:
        """거시지표는 Fact 로 저장돼 있어야만 싣는다 — 없으면 비운다."""
        from market_blog.repository.sources import FactRepository

        facts = FactRepository(self.session)
        since = utcnow() - timedelta(days=self.options.macro_lookback_days)
        points: list[MacroPointRef] = []

        for series_id in plan.macro_series:
            latest = facts.latest(f"MACRO:{series_id}", "value")
            if latest is None or latest.value_num is None or latest.effective_at < since:
                continue
            points.append(
                MacroPointRef(
                    series_id=series_id,
                    title=latest.period_label,
                    value=latest.value_num,
                    unit=latest.unit,
                    observed_at=latest.effective_at,
                    fact_id=latest.id,
                )
            )
        return points

    def _related(self, asset_id: str) -> list[RelatedAssetRef]:
        if not self.options.include_related:
            return []
        return [
            RelatedAssetRef(
                asset_id=r.asset_id,
                name=r.name,
                price=r.price,
                change_rate=r.change_rate,
                as_of=r.as_of,
            )
            for r in collect_related(self.session, asset_id, self.config)
        ]

    def _used_facts(
        self, facts: list[Fact], delta: EarningsDelta | None, matrix: EvidenceMatrix
    ) -> list[Fact]:
        """팩에 싣는 Fact 는 실제로 쓰인 것만. 쓰지 않을 수치를 Writer 에게 주지 않는다."""
        wanted = set(delta.fact_ids if delta else []) | set(matrix.all_fact_ids())
        if not wanted:
            # 실적 비교가 없으면 최신 기간 수치만 참고용으로 싣는다.
            latest_period = max((f.period_label for f in facts if f.period_label), default=None)
            return [f for f in facts if f.period_label == latest_period] if latest_period else []
        return [f for f in facts if f.id in wanted]

    def _sources_for(self, facts: list[Fact], topic: ScoredTopic) -> list[SourceRef]:
        """Fact 의 출처 + 사건의 출처를 합친다."""
        collected: dict[str, SourceRef] = {}

        for fact in facts:
            if fact.source is not None:
                collected[fact.source.id] = _source_ref(fact.source)

        for event in topic.candidate.events:
            for source in event.sources:
                collected[source.id] = _source_ref(source)

        return list(collected.values())


def detect_fact_conflicts(facts: list[Fact]) -> list[str]:
    """같은 대상·항목·기간에 값이 다른 Fact 를 찾는다 (설계서 §62).

    해소 순서:
        Primary source 우선 → 데이터 기준시각 비교 → 그래도 남으면 FACT_CONFLICT

    주의: 여기서 쓰는 "시각"은 `effective_at`(데이터의 기준 시점)이지
    우리가 DB 에 넣은 시각이 아니다. 삽입 순서로 승자를 정하면 충돌이 조용히 덮인다.
    """
    grouped: dict[tuple[str, str, str | None, str | None], list[Fact]] = {}
    for fact in facts:
        key = (fact.subject, fact.predicate, fact.period_label, fact.unit)
        grouped.setdefault(key, []).append(fact)

    conflicts: list[str] = []
    for key, group in grouped.items():
        if len({f.value for f in group}) <= 1:
            continue

        # 1) 1차 출처가 있으면 그것만 본다
        primary = [f for f in group if f.source is not None and f.source.is_primary]
        pool = primary or group
        if len({f.value for f in pool}) <= 1:
            continue

        # 2) 데이터 기준시각이 더 최신인 쪽을 채택한다
        newest = max(f.effective_at for f in pool)
        latest = [f for f in pool if f.effective_at == newest]
        if len({f.value for f in latest}) <= 1:
            continue

        # 3) 그래도 남으면 충돌이다
        subject, predicate, period, _ = key
        conflicts.append(f"{subject}/{predicate}/{period or '기간미상'}")

    return conflicts


# --- 변환 헬퍼 ---


def _fact_ref(fact: Fact) -> FactRef:
    return FactRef(
        id=fact.id,
        subject=fact.subject,
        predicate=fact.predicate,
        value=fact.value,
        value_num=fact.value_num,
        unit=fact.unit,
        period_label=fact.period_label,
        effective_at=fact.effective_at,
        source_id=fact.source_id,
        confidence=fact.confidence,
    )


def _source_ref(source) -> SourceRef:  # noqa: ANN001
    return SourceRef(
        id=source.id,
        url=source.url,
        publisher=source.publisher,
        title=source.title,
        tier=source.source_tier,
        published_at=source.published_at,
    )


def _event_ref(event) -> EventRef:  # noqa: ANN001
    return EventRef(
        id=event.id,
        type=event.type.value,
        title=event.title,
        event_at=event.event_at,
        summary=event.summary,
        importance=event.importance_score,
        metrics=event.metrics or {},
        source_ids=[s.id for s in event.sources],
    )


def _change_ref(change: MetricChange) -> ChangeRef:
    from market_blog.intelligence.earnings_delta import _KOREAN_LABELS

    return ChangeRef(
        predicate=change.predicate,
        label=_KOREAN_LABELS.get(change.predicate, change.predicate),
        comparison=change.comparison,
        current_period=change.current_period,
        previous_period=change.previous_period,
        current=change.current,
        previous=change.previous,
        change_pct=change.change_pct,
        change_pp=change.change_pp,
        direction=change.direction,
        fact_ids=list(change.fact_ids),
    )


def _financial_changes(delta: EarningsDelta | None) -> FinancialChanges:
    if delta is None or delta.is_empty:
        return FinancialChanges()
    return FinancialChanges(
        period=delta.period,
        period_label_ko=describe_period(delta.period),
        qoq=[_change_ref(c) for c in delta.qoq],
        yoy=[_change_ref(c) for c in delta.yoy],
        major_changes=delta.major_changes,
    )


def _price_reaction_ref(reaction: PriceReaction | None) -> PriceReactionRef:
    if reaction is None or not reaction.has_data:
        return PriceReactionRef()
    return PriceReactionRef(
        event_id=reaction.event_id,
        price_before=reaction.price_before,
        price_at_event=reaction.price_at_event,
        returns=reaction.returns,
        volume_ratio=reaction.volume_ratio,
        statements=reaction.describe(),
    )


def _evidence_ref(evidence) -> EvidenceRef:  # noqa: ANN001
    return EvidenceRef(
        text=evidence.text,
        fact_ids=list(evidence.fact_ids),
        predicate=evidence.predicate,
    )


def _previous_summary(articles: list[Article]) -> str | None:
    """Narrative Memory — 이전에 무엇을 썼는지 Writer 가 알아야 이어서 쓸 수 있다."""
    if not articles:
        return None
    latest = articles[0]
    when = latest.generated_at.strftime("%Y-%m-%d")
    body = latest.summary or latest.title
    return f"{when} 작성: {body}"


def build_research_pack(
    session,  # noqa: ANN001
    topic: ScoredTopic,
    config: AppConfig | None = None,
) -> ResearchPack:
    return ResearchPackBuilder(session, config).build(topic)
