"""Research Pack 조립.

선정된 글감(ScoredTopic) → DB 조회 → 계산 → ResearchPack.

여기서 **Error Policy(설계서 §61)** 를 적용한다.
데이터가 부족하면 글을 억지로 만들지 않고 차단 사유를 붙여 돌려준다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from market_blog.config import AppConfig, get_config
from market_blog.domain.article import Article
from market_blog.domain.base import utcnow
from market_blog.domain.enums import RejectReason
from market_blog.domain.fact import Fact
from market_blog.intelligence.consistency import detect_fact_anomalies
from market_blog.intelligence.correlation import MIN_PAIRS, compute_correlation, to_daily_returns
from market_blog.intelligence.cross_asset import collect_related
from market_blog.intelligence.earnings_delta import (
    EarningsDelta,
    MetricChange,
    compute_earnings_delta,
)
from market_blog.intelligence.evidence_matrix import EvidenceMatrix, build_evidence_matrix
from market_blog.intelligence.freshness import is_stale
from market_blog.intelligence.hooks import available_hooks, uses_hook_word
from market_blog.intelligence.macro_episodes import find_macro_episodes
from market_blog.intelligence.periods import describe as describe_period
from market_blog.intelligence.price_levels import (
    DEFAULT_MIN_WINDOW_DAYS,
    DEFAULT_NEAR_HIGH_PCT,
    PriceLevels,
    compute_price_levels,
)
from market_blog.intelligence.price_reaction import PriceReaction, compute_price_reaction
from market_blog.intelligence.topic import ScoredTopic
from market_blog.research.fact_builder import MACRO_SUBJECT_PREFIX
from market_blog.research.planner import ResearchPlan, plan_research
from market_blog.research.research_pack import (
    AssetRef,
    ChangeRef,
    CorrelationRef,
    EventRef,
    EvidenceRef,
    FactRef,
    FinancialChanges,
    MacroEpisodeRef,
    MacroPointRef,
    MarketSnapshotRef,
    NewsRef,
    PriceLevelRef,
    PricePointRef,
    PriceReactionRef,
    RelatedAssetRef,
    ResearchPack,
    SourceRef,
    TitleHookRef,
    TopicRef,
)

# 가격 반응 계산에 쓸 일봉 구간
PRICE_HISTORY_DAYS = 90
# 재무 Fact 조회 구간 (분기 8개 ≈ 2년)
FINANCIAL_LOOKBACK_DAYS = 800
# 거시지표는 최근 것만 싣는다
MACRO_LOOKBACK_DAYS = 30
# 뉴스는 맥락 재료다 — 넓게 가져오면 오래된 기사를 최신처럼 인용하게 된다.
# 필자가 읽고 고른다 — 후보가 좁으면 인용할 만한 것이 안 걸린다.
NEWS_LOOKBACK_DAYS = 30
NEWS_LIMIT = 40

# 거시 지표의 읽을 만한 이름. FRED 원제는 한 줄에 안 들어간다.
MACRO_LABELS = {
    "DGS10": "미국 10년물 금리",
    "DGS2": "미국 2년물 금리",
    "DFF": "미국 기준금리",
    "VIXCLS": "VIX",
    "NASDAQCOM": "나스닥",
    "SP500": "S&P500",
    "DCOILWTICO": "WTI 유가",
    "DTWEXBGS": "달러지수",
    "DEXKOUS": "원/달러 환율",
    "CPIAUCSL": "미국 CPI",
    "UNRATE": "미국 실업률",
    "GOLD_PAXG": "금 (PAXG 기준)",
    "GVZCLS": "금 변동성지수",
    "BTC_DOMINANCE": "비트코인 시가총액 비중",
}

# 고점 판정용 구간 — **길게 본다.** 짧으면 "신고가" 가 거짓이 된다.
LEVEL_HISTORY_DAYS = 400


@dataclass
class _ExternalContext:
    correlations: list = field(default_factory=list)
    episodes: list = field(default_factory=list)


@dataclass
class BuildOptions:
    price_history_days: int = PRICE_HISTORY_DAYS
    level_history_days: int = LEVEL_HISTORY_DAYS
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
        levels = self._price_levels(asset, market)
        external = self._external_context(asset, plan)

        available = {f.predicate for f in facts}
        missing = plan.describe_missing(available)
        matrix = build_evidence_matrix(delta, reaction, missing_data=missing)

        # 회계 항등식을 벗어난 값은 숨기지 않고 "확인 필요"로 드러낸다.
        # 원자료가 틀렸다고 단정하지 않는다 — 일회성 이익으로 실제 그럴 수 있다.
        for anomaly in detect_fact_anomalies(facts):
            matrix.add_unknown(anomaly.describe())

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
            price_levels=_price_level_ref(levels),
            price_history=self._price_history(asset),
            title_hooks=self._title_hooks(levels, asset),
            positive_evidence=[_evidence_ref(e) for e in matrix.positive],
            negative_evidence=[_evidence_ref(e) for e in matrix.negative],
            unknowns=[_evidence_ref(e) for e in matrix.unknowns],
            macro_context=self._macro_context(plan),
            correlations=external.correlations,
            macro_episodes=external.episodes,
            related_assets=self._related(asset.id),
            previous_article_summary=_previous_summary(topic.previous_articles),
            previous_article_titles=[a.title for a in topic.previous_articles],
            news=self._news(asset),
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
        require_primary = bool(
            self.config.get("app.article.require_primary_source_for_financials", True)
        )

        if len(pack.sources) < self._required_sources(pack):
            reasons.append(RejectReason.NOT_ENOUGH_SOURCES)

        # 시세만 다루는 글은 1건으로 충분하지만, 그 1건이 1차 출처가 아니면
        # 아무것도 보증하지 못한다 — 여기서는 예외를 두지 않는다.
        if (require_primary or _is_market_data_only(pack)) and not pack.has_primary_source:
            reasons.append(RejectReason.NO_PRIMARY_SOURCE)

        if pack.current_market.is_stale:
            reasons.append(RejectReason.STALE_PRICE)

        # 실적 글인데 실적 수치가 없으면 쓸 수 없다.
        if plan.required_facts and pack.financial_changes.is_empty:
            available = {f.predicate for f in pack.facts}
            if plan.missing_facts(available):
                reasons.append(RejectReason.NOT_ENOUGH_SOURCES)

        # §133 — 뉴스만으로 만든 글은 "뉴스 요약 블로그" 다.
        # 우리가 직접 계산하거나 1차 출처에서 받은 근거가 하나도 없으면 쓰지 않는다.
        if not _has_own_evidence(pack):
            reasons.append(RejectReason.NOT_ENOUGH_SOURCES)

        if conflicts:
            reasons.append(RejectReason.FACT_CONFLICT)

        return list(dict.fromkeys(reasons))

    def _required_sources(self, pack: ResearchPack) -> int:
        """이 글에 필요한 출처 수.

        시세 사건("BTC가 9% 움직였다")은 거래소 자체가 1차 출처이고,
        이를 확인해 줄 두 번째 출처가 구조적으로 존재하지 않는다.
        2건을 요구하면 가격 사건 글이 영구히 막힌다.

        재무 수치나 뉴스 기반 주장이 섞이면 원래 기준을 그대로 적용한다.
        """
        minimum = int(self.config.get("app.article.minimum_sources", 2) or 2)
        if not _is_market_data_only(pack):
            return minimum
        return int(self.config.get("app.article.minimum_sources_for_market_data", 1) or 1)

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

    def _price_levels(self, asset, market: MarketSnapshotRef) -> PriceLevels | None:  # noqa: ANN001
        """고점 판정용 시세 이력. **길게 본다** — 짧으면 후킹 자체가 막힌다."""
        from market_blog.repository.assets import PriceRepository

        since = utcnow() - timedelta(days=self.options.level_history_days)
        history = PriceRepository(self.session).history(asset.id, since=since, interval="1d")
        return compute_price_levels(asset.id, history, current=market.price, as_of=market.as_of)

    def _title_hooks(self, levels: PriceLevels | None, asset) -> list[TitleHookRef]:  # noqa: ANN001
        """사실로 뒷받침되는 후킹만 싣는다 (§121 LOW_VALUE_CONTENT 방지)."""
        hooks_cfg = self.config.get("writing.hooks", {}) or {}
        if not hooks_cfg.get("enabled", True):
            return []

        # 데이터가 받쳐줘도 **매번 쓰지는 않는다.** 같은 투의 제목이 이어지면
        # 읽는 사람에게도 기계가 찍어낸 것으로 보인다 (§121).
        if self._hook_quota_used(hooks_cfg):
            return []

        found = available_hooks(
            levels,
            asset_name=asset.name or asset.symbol,
            minimum_window_days=int(hooks_cfg.get("min_window_days", DEFAULT_MIN_WINDOW_DAYS)),
            near_high_pct=float(hooks_cfg.get("near_high_pct", DEFAULT_NEAR_HIGH_PCT)),
            deep_drawdown_pct=float(hooks_cfg.get("deep_drawdown_pct", 0.20)),
        )
        return [
            TitleHookRef(
                kind=hook.kind.value,
                label=hook.label,
                evidence=hook.evidence,
                title_examples=list(hook.title_examples),
            )
            for hook in found
        ]

    def _hook_quota_used(self, hooks_cfg: dict) -> bool:
        """최근 글 중 후킹 제목이 이미 상한에 닿았는가."""
        from market_blog.repository.articles import ArticleRepository

        ratio = float(hooks_cfg.get("max_ratio", 0.3))
        window = int(hooks_cfg.get("recent_window", 10))
        if ratio >= 1.0 or window <= 0:
            return False

        recent = ArticleRepository(self.session).recently_published(limit=window)
        if not recent:
            return False

        used = sum(1 for article in recent if uses_hook_word(article.title))
        return used / len(recent) >= ratio

    def _price_history(self, asset) -> list[PricePointRef]:  # noqa: ANN001
        """차트용 일봉. 본문 수치가 아니라 **그림 재료**다."""
        from market_blog.repository.assets import PriceRepository

        since = utcnow() - timedelta(days=self.options.level_history_days)
        history = PriceRepository(self.session).history(asset.id, since=since, interval="1d")
        return [PricePointRef(at=s.timestamp, close=float(s.price)) for s in history]

    def _news(self, asset) -> list[NewsRef]:  # noqa: ANN001
        """최근 뉴스. **글감이 아니라 맥락 재료다** (§121).

        오래된 뉴스를 최신처럼 인용하지 않도록 구간을 좁게 잡는다.
        """
        from market_blog.repository.sources import SourceRepository

        since = utcnow() - timedelta(days=NEWS_LOOKBACK_DAYS)
        items = SourceRepository(self.session).news_for(asset.id, since=since, limit=NEWS_LIMIT)
        return [
            NewsRef(
                id=item.id,
                title=item.title,
                publisher=item.publisher,
                tier=item.source_tier,
                published_at=item.published_at,
                url=item.url,
                summary=item.summary,
            )
            for item in items
            if item.published_at is not None
        ]

    def _external_context(self, asset, plan: ResearchPlan) -> _ExternalContext:  # noqa: ANN001
        """외부 지표와의 관계. **여기 없는 관계는 글에 쓸 수 없다.**

        "금리가 오르면 코인이 떨어진다" 는 흔한 말이지만 근거 없이 쓰면 지어낸 문장이다.
        상관계수와 과거 반응을 직접 계산해 싣는다.
        """
        from market_blog.intelligence.cross_asset import related_asset_ids
        from market_blog.repository.assets import AssetRepository, PriceRepository
        from market_blog.repository.sources import FactRepository

        window = self.options.level_history_days
        since = utcnow() - timedelta(days=window)

        history = PriceRepository(self.session).history(asset.id, since=since, interval="1d")
        if len(history) < MIN_PAIRS:
            return _ExternalContext()

        # **요청한 구간이 아니라 실제로 확보한 구간을 쓴다.**
        # 400일을 요청해도 200일치뿐이면 "최근 400일" 은 거짓이다.
        window = (history[-1].timestamp - history[0].timestamp).days + 1

        asset_returns = to_daily_returns(
            [(s.timestamp.date(), float(s.price)) for s in history]
        )

        facts = FactRepository(self.session)
        correlations: list[CorrelationRef] = []
        episodes: list[MacroEpisodeRef] = []

        for series_id in plan.macro_series:
            points = [
                (f.effective_at.date(), f.value_num)
                for f in facts.for_subject(f"{MACRO_SUBJECT_PREFIX}{series_id}")
                if f.value_num is not None and f.effective_at >= since
            ]
            if len(points) < MIN_PAIRS:
                continue

            values = dict(points)
            label = _macro_label(series_id, facts)

            found = compute_correlation(
                asset_returns,
                values,
                series_id=series_id,
                label=label,
                window_days=window,
            )
            if found is not None:
                correlations.append(
                    CorrelationRef(
                        series_id=found.series_id,
                        label=found.label,
                        coefficient=found.coefficient,
                        pairs=found.pairs,
                        window_days=found.window_days,
                        text=found.describe(),
                    )
                )

            for episode in find_macro_episodes(
                asset_returns, values, series_id=series_id, label=label
            ):
                episodes.append(
                    MacroEpisodeRef(
                        series_id=episode.series_id,
                        label=episode.label,
                        condition=episode.condition,
                        direction=episode.direction,
                        episodes=episode.episodes,
                        average_return=episode.average_return,
                        up_ratio=episode.up_ratio,
                        horizon_days=episode.horizon_days,
                        threshold=episode.threshold,
                        text=episode.describe(),
                    )
                )

        # 관련 자산과의 동행성. 도미넌스는 과거 이력이 없어 계산할 수 없지만
        # **"이 코인이 비트코인을 따라 움직이나"** 는 우리 시세로 직접 낼 수 있다.
        for peer_id in related_asset_ids(asset.id, self.config):
            if not peer_id.startswith("CRYPTO:") or peer_id == asset.id:
                continue
            peer_history = PriceRepository(self.session).history(
                peer_id, since=since, interval="1d"
            )
            if len(peer_history) < MIN_PAIRS:
                continue
            peer_values = {s.timestamp.date(): float(s.price) for s in peer_history}
            peer_asset = AssetRepository(self.session).get(peer_id)
            found = compute_correlation(
                asset_returns,
                peer_values,
                series_id=peer_id,
                label=(peer_asset.name if peer_asset else peer_id),
                window_days=window,
            )
            if found is not None:
                correlations.append(
                    CorrelationRef(
                        series_id=found.series_id,
                        label=found.label,
                        coefficient=found.coefficient,
                        pairs=found.pairs,
                        window_days=found.window_days,
                        text=found.describe(),
                    )
                )

        # 동행성이 뚜렷한 것부터 — 약한 관계를 앞세우면 글이 산만해진다.
        correlations.sort(key=lambda c: abs(c.coefficient), reverse=True)
        return _ExternalContext(correlations=correlations, episodes=episodes)

    def _price_reaction(self, topic: ScoredTopic) -> PriceReaction | None:
        from market_blog.repository.assets import PriceRepository

        event = topic.candidate.primary_event
        if event is None:
            return None  # 사건이 없으면 "사건 이후 수익률" 도 없다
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
                period_high=r.period_high,
                window_days=r.window_days,
                drawdown_from_high=r.drawdown_from_high,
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

        for source in topic.candidate.all_sources():
            collected[source.id] = _source_ref(source)

        return list(collected.values())


def _has_own_evidence(pack: ResearchPack) -> bool:
    """뉴스 말고 **우리 데이터**가 있는가 (설계서 §133).

    허용되는 파이프라인은 "이벤트 → 뉴스 + 공식자료 + 시장데이터 → 자체 분석" 이다.
    뉴스 요약만 남으면 금지된 구조가 된다.
    """
    return bool(
        pack.facts
        or not pack.financial_changes.is_empty
        or pack.current_market.price is not None
        or pack.price_levels is not None
        or pack.correlations
        or pack.price_reaction.returns
    )


def _is_market_data_only(pack: ResearchPack) -> bool:
    """이 글이 시세·거래량만 다루는가.

    Fact(재무 수치)가 하나라도 있거나 실적 변화가 계산됐다면 시세 전용이 아니다.
    """
    return not pack.facts and pack.financial_changes.is_empty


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


def _price_level_ref(levels: PriceLevels | None) -> PriceLevelRef | None:
    if levels is None:
        return None
    return PriceLevelRef(
        window_days=levels.window_days,
        window_label=levels.window_label,
        high=levels.high,
        high_at=levels.high_at,
        low=levels.low,
        current=levels.current,
        drawdown_from_high=levels.drawdown_from_high,
        is_period_high=levels.is_period_high,
    )


def _macro_label(series_id: str, facts) -> str:  # noqa: ANN001
    """FRED 제목은 길다 — 글에 쓸 짧은 이름을 붙인다."""
    return MACRO_LABELS.get(series_id, series_id)
