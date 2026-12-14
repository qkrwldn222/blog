"""Research Pack (설계서 §33).

Writer 에게 전달되는 **유일한 입력**이다.

    LLM 에게 인터넷 전체를 즉흥적으로 읽고 글을 쓰게 하지 않는다.

여기 없는 숫자는 글에 쓸 수 없다. 그래서 모든 수치가 fact_id 를 달고 들어온다.
Fact Checker(Step 10)는 생성된 글의 숫자를 이 팩의 fact 와 대조한다.
"""

from __future__ import annotations

from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from market_blog.domain.enums import ArticleType, Market, RejectReason, SourceTier


class PackModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FactRef(PackModel):
    """글에 쓸 수 있는 수치 하나. source_id 까지 추적된다."""

    id: str
    subject: str
    predicate: str
    value: str
    value_num: float | None = None
    unit: str | None = None
    period_label: str | None = None
    effective_at: AwareDatetime
    source_id: str
    confidence: float = 1.0


class SourceRef(PackModel):
    id: str
    url: str
    publisher: str
    title: str
    tier: SourceTier
    published_at: AwareDatetime | None = None

    @property
    def is_primary(self) -> bool:
        return self.tier is SourceTier.S


class EventRef(PackModel):
    id: str
    type: str
    title: str
    event_at: AwareDatetime
    summary: str | None = None
    importance: float = 0.0
    metrics: dict[str, Any] = Field(default_factory=dict)
    source_ids: list[str] = Field(default_factory=list)


class ChangeRef(PackModel):
    """실적 변화 한 줄. 어떤 Fact 에서 계산됐는지 남는다."""

    predicate: str
    label: str
    comparison: str  # QoQ | YoY
    current_period: str
    previous_period: str
    current: float
    previous: float
    change_pct: float | None = None
    change_pp: float | None = None
    direction: str
    fact_ids: list[str] = Field(default_factory=list)


class FinancialChanges(PackModel):
    period: str | None = None
    period_label_ko: str | None = None
    qoq: list[ChangeRef] = Field(default_factory=list)
    yoy: list[ChangeRef] = Field(default_factory=list)
    major_changes: list[str] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (self.qoq or self.yoy)


class PriceReactionRef(PackModel):
    event_id: str | None = None
    price_before: float | None = None
    price_at_event: float | None = None
    returns: dict[str, float] = Field(default_factory=dict)
    volume_ratio: float | None = None
    statements: list[str] = Field(default_factory=list)


class EvidenceRef(PackModel):
    text: str
    fact_ids: list[str] = Field(default_factory=list)
    predicate: str | None = None


class RelatedAssetRef(PackModel):
    asset_id: str
    name: str | None = None
    price: float | None = None
    change_rate: float | None = None
    as_of: str | None = None
    period_high: float | None = None
    window_days: int | None = None
    drawdown_from_high: float | None = None


class MacroPointRef(PackModel):
    series_id: str
    title: str | None = None
    value: float
    unit: str | None = None
    observed_at: AwareDatetime
    fact_id: str | None = None


class AssetRef(PackModel):
    id: str
    symbol: str
    name: str
    market: Market
    asset_type: str
    currency: str
    sector: str | None = None


class TopicRef(PackModel):
    title: str
    article_type: ArticleType
    score: float = 0.0
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    duplicate_decision: str = "NEW"
    event_key: str | None = None


class MarketSnapshotRef(PackModel):
    """글에 쓸 현재 시세. 기준 시각을 반드시 함께 적는다 (Writer 규칙 7)."""

    price: float | None = None
    currency: str | None = None
    change_rate: float | None = None
    volume: int | None = None
    as_of: AwareDatetime | None = None
    is_stale: bool = False


class PriceLevelRef(PackModel):
    """기간 내 고점·저점. **구간(window_days)을 반드시 함께 싣는다** —
    43일치로 "전고점" 을 말하면 거짓이다."""

    window_days: int
    window_label: str
    high: float
    high_at: AwareDatetime
    low: float
    current: float
    drawdown_from_high: float
    is_period_high: bool


class TitleHookRef(PackModel):
    """근거가 확인된 제목 후킹. 여기 없는 후킹 표현은 쓸 수 없다."""

    kind: str
    label: str
    evidence: str
    title_examples: list[str] = Field(default_factory=list)


class CorrelationRef(PackModel):
    """외부 지표와의 동행성. **인과가 아니다** — 표본 수를 함께 싣는다."""

    series_id: str
    label: str
    coefficient: float
    pairs: int
    window_days: int
    text: str


class MacroEpisodeRef(PackModel):
    """거시 충격일의 자산 반응. 관측이지 예측이 아니다."""

    series_id: str
    label: str
    condition: str
    direction: str
    episodes: int
    average_return: float
    up_ratio: float
    horizon_days: int
    threshold: float = 0.0
    text: str = ""


class PricePointRef(PackModel):
    """차트용 일봉 한 점. **차트는 검증된 데이터로만 그린다** (§105)."""

    at: AwareDatetime
    close: float


class NewsRef(PackModel):
    """뉴스 한 건. **관측이 아니라 주장이다.**

    수치가 있어도 우리가 검증한 값이 아니다 — 인용할 때 반드시 매체를 밝힌다.
    본문 전문은 담지 않는다 (§58).
    """

    id: str
    title: str
    publisher: str
    tier: SourceTier
    published_at: AwareDatetime
    url: str
    summary: str | None = None


class ResearchPack(PackModel):
    """Writer 가 받는 전부."""

    topic: TopicRef
    asset: AssetRef
    current_market: MarketSnapshotRef = Field(default_factory=MarketSnapshotRef)
    events: list[EventRef] = Field(default_factory=list)
    financial_changes: FinancialChanges = Field(default_factory=FinancialChanges)
    price_reaction: PriceReactionRef = Field(default_factory=PriceReactionRef)
    price_levels: PriceLevelRef | None = None
    # 차트 재료. 본문 수치로는 쓰지 않는다 — 그리기 위한 것이다.
    price_history: list[PricePointRef] = Field(default_factory=list)
    # 사실로 뒷받침되는 제목 후킹. 비어 있으면 "신고가/전고점" 을 쓸 수 없다.
    title_hooks: list[TitleHookRef] = Field(default_factory=list)
    positive_evidence: list[EvidenceRef] = Field(default_factory=list)
    negative_evidence: list[EvidenceRef] = Field(default_factory=list)
    unknowns: list[EvidenceRef] = Field(default_factory=list)
    macro_context: list[MacroPointRef] = Field(default_factory=list)
    # 외부 지표와의 관계 — 글에 읽을 거리를 더하는 재료다.
    correlations: list[CorrelationRef] = Field(default_factory=list)
    macro_episodes: list[MacroEpisodeRef] = Field(default_factory=list)
    related_assets: list[RelatedAssetRef] = Field(default_factory=list)
    previous_article_summary: str | None = None
    previous_article_titles: list[str] = Field(default_factory=list)
    facts: list[FactRef] = Field(default_factory=list)
    # 맥락 재료. **뉴스만으로 글을 만들지 않는다** (§133).
    news: list[NewsRef] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    data_as_of: AwareDatetime
    blocking_reasons: list[RejectReason] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)

    # --- Writer / Fact Checker 가 쓰는 조회 도우미 ---

    @property
    def is_writable(self) -> bool:
        """차단 사유가 있으면 글을 쓰지 않는다."""
        return not self.blocking_reasons

    @property
    def has_primary_source(self) -> bool:
        return any(s.tier is SourceTier.S for s in self.sources)

    @property
    def is_one_sided(self) -> bool:
        """한쪽 근거만 있으면 Writer 가 균형을 신경 써야 한다."""
        return bool(self.positive_evidence) != bool(self.negative_evidence)

    def fact_ids(self) -> set[str]:
        return {f.id for f in self.facts}

    def evidence_ids(self) -> set[str]:
        """코멘트가 근거로 댈 수 있는 키 전부 (설계서 §94).

        §94 는 "fact_id **또는 evidence_id**" 라고 한다. Fact 가 하나도 없는
        시세 기반 글(CRYPTO_UPDATE 등)에서도 근거를 댈 수 있어야 하는데,
        fact_id 만 받으면 **모든 코멘트가 버려진다** — 해석 없는 글이 나간다.
        """
        ids = self.fact_ids()
        ids.update(c.series_id for c in self.correlations)
        ids.update(e.series_id for e in self.macro_episodes)
        ids.update(p.series_id for p in self.macro_context)
        ids.update(r.asset_id for r in self.related_assets)
        if self.price_levels is not None:
            ids.add("price_levels")
        if self.current_market.price is not None:
            ids.add("current_market")
        if self.price_reaction.returns:
            ids.add("price_reaction")
        return ids

    def find_fact(self, fact_id: str) -> FactRef | None:
        return next((f for f in self.facts if f.id == fact_id), None)

    def numbers(self) -> set[float]:
        """팩이 보증하는 수치들. Fact Checker 가 글의 숫자와 대조한다."""
        values: set[float] = {f.value_num for f in self.facts if f.value_num is not None}
        values.update(self.price_reaction.returns.values())
        if self.current_market.price is not None:
            values.add(self.current_market.price)
        if self.current_market.change_rate is not None:
            values.add(self.current_market.change_rate)
        for change in (*self.financial_changes.qoq, *self.financial_changes.yoy):
            values.update({change.current, change.previous})
            if change.change_pct is not None:
                values.add(change.change_pct)
        return values

    def source_for_fact(self, fact_id: str) -> SourceRef | None:
        fact = self.find_fact(fact_id)
        if fact is None:
            return None
        return next((s for s in self.sources if s.id == fact.source_id), None)

    def to_prompt_json(self) -> str:
        """Writer 프롬프트에 그대로 싣는 형태."""
        return self.model_dump_json(indent=2, exclude_none=True)
