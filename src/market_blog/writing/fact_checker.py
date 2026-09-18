"""Fact Checker (설계서 §35, §36).

    문장 → 사실 주장이 있는가? → 대응하는 Fact 가 있는가? → 없으면 REJECT

검증되지 않은 수치가 하나라도 있으면 READY 로 갈 수 없다.

Article Fact Map 을 함께 만든다 — 어느 문장이 어느 Fact 에 기대고 있는지
기록해야 나중에 "이 숫자 어디서 나왔나"에 답할 수 있다 (MVP 성공 기준, §78).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from market_blog.config import AppConfig, get_config
from market_blog.domain.enums import ArticleStatus, RejectReason, SourceTier
from market_blog.llm.schemas import ArticleDraft, Comment
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.claims import ClaimKind, NumericClaim, extract_claims, split_sentences

# 표기 반올림을 허용하는 상대 오차. "+5.9%" 는 0.0589... 에서 나온다.
RELATIVE_TOLERANCE = 0.02
# 아주 작은 값은 상대 오차가 무의미하므로 절대 오차를 함께 본다.
ABSOLUTE_TOLERANCE = 0.005


@dataclass(frozen=True)
class SentenceCheck:
    """문장 하나의 검사 결과."""

    sentence_id: int
    text: str
    section: str
    claims: tuple[NumericClaim, ...] = ()
    matched_fact_ids: tuple[str, ...] = ()
    unverified: tuple[NumericClaim, ...] = ()

    @property
    def has_claims(self) -> bool:
        """검증 대상이 하나라도 있는가.

        기간 라벨도 검증 대상이다 — 숫자가 없는 문장의 "2025년 3분기"가
        빠져나가면 기간을 통째로 잘못 쓴 글이 통과한다.
        """
        return any(c.kind is not ClaimKind.DATE for c in self.claims)

    @property
    def is_verified(self) -> bool:
        return not self.unverified

    def as_fact_map_entry(self) -> dict:
        """Article.fact_map 에 저장되는 형태 (§36)."""
        return {
            "sentence_id": self.sentence_id,
            "section": self.section,
            "fact_ids": list(self.matched_fact_ids),
        }


@dataclass
class FactCheckReport:
    sentences: list[SentenceCheck] = field(default_factory=list)
    confidence: float = 0.0
    minimum_confidence: float = 0.80
    reject_reason: RejectReason | None = None

    @property
    def unverified(self) -> list[SentenceCheck]:
        return [s for s in self.sentences if s.has_claims and not s.is_verified]

    @property
    def checked_count(self) -> int:
        return len([s for s in self.sentences if s.has_claims])

    @property
    def passed(self) -> bool:
        """미검증 수치가 없고 신뢰도 기준을 넘겨야 통과다."""
        return not self.unverified and self.confidence >= self.minimum_confidence

    @property
    def status(self) -> ArticleStatus:
        return ArticleStatus.READY if self.passed else ArticleStatus.REJECTED

    def fact_map(self) -> list[dict]:
        return [s.as_fact_map_entry() for s in self.sentences if s.matched_fact_ids]

    def problems(self) -> list[str]:
        lines: list[str] = []
        for check in self.unverified:
            numbers = ", ".join(c.raw for c in check.unverified)
            lines.append(f"[{check.section}] 검증 안 된 수치 {numbers} — {_ellipsis(check.text)}")
        if self.confidence < self.minimum_confidence:
            lines.append(f"신뢰도 {self.confidence:.2f} < 기준 {self.minimum_confidence:.2f}")
        return lines


class FactChecker:
    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or get_config()
        self.minimum_confidence = float(self.config.get("app.quality.minimum_confidence", 0.80))

    def check(
        self,
        draft: ArticleDraft,
        pack: ResearchPack,
        comments: list[Comment] | None = None,
    ) -> FactCheckReport:
        allowed = allowed_values(pack)
        periods = _allowed_periods(pack)
        report = FactCheckReport(minimum_confidence=self.minimum_confidence)
        sentence_id = 0

        for section in draft.sections:
            for sentence in split_sentences(section.body):
                sentence_id += 1
                report.sentences.append(
                    self._check_sentence(
                        sentence_id, sentence, section.heading, section.fact_ids, allowed, periods
                    )
                )

        # 코멘트도 글의 일부다 — 같은 기준으로 검사한다.
        for comment in comments or []:
            for sentence in split_sentences(comment.text):
                sentence_id += 1
                report.sentences.append(
                    self._check_sentence(
                        sentence_id,
                        sentence,
                        f"코멘트/{comment.type.value}",
                        comment.fact_ids,
                        allowed,
                        periods,
                    )
                )

        report.confidence = self._confidence(report, pack)
        report.reject_reason = self._reject_reason(report)
        return report

    def _check_sentence(
        self,
        sentence_id: int,
        sentence: str,
        section: str,
        section_fact_ids: list[str],
        allowed: dict[str, set[float]],
        periods: set[str],
    ) -> SentenceCheck:
        claims = tuple(extract_claims(sentence))
        unverified: list[NumericClaim] = []
        matched: list[str] = []

        for claim in claims:
            if claim.kind is ClaimKind.PERIOD:
                if claim.label and periods and claim.label not in periods:
                    unverified.append(claim)
                continue
            if claim.kind is ClaimKind.DATE:
                continue  # 날짜 자체는 front matter 의 기준 시각으로 검증한다

            fact_id = find_supporting_key(claim, allowed)
            if fact_id is None:
                unverified.append(claim)
            elif fact_id not in matched:
                matched.append(fact_id)

        # 섹션이 선언한 fact_id 도 함께 남긴다 (Writer 가 근거로 지목한 것).
        for fact_id in section_fact_ids:
            if fact_id not in matched:
                matched.append(fact_id)

        return SentenceCheck(
            sentence_id=sentence_id,
            text=sentence,
            section=section,
            claims=claims,
            matched_fact_ids=tuple(matched),
            unverified=tuple(unverified),
        )

    def _confidence(self, report: FactCheckReport, pack: ResearchPack) -> float:
        """0~1. 미검증 수치, 출처 등급, 확인 안 된 항목을 함께 본다."""
        checked = report.checked_count
        verified_ratio = (checked - len(report.unverified)) / checked if checked else 1.0

        best_tier = min((s.tier.rank for s in pack.sources), default=SourceTier.D.rank)
        tier_factor = {0: 1.0, 1: 0.95, 2: 0.9, 3: 0.75, 4: 0.5}.get(best_tier, 0.5)

        # 확인 안 된 항목이 많으면 신뢰도를 낮춘다 — 모르는 게 많은 글이다.
        unknown_penalty = min(0.15, 0.03 * len(pack.unknowns))

        return round(max(0.0, min(1.0, verified_ratio * tier_factor - unknown_penalty)), 3)

    def _reject_reason(self, report: FactCheckReport) -> RejectReason | None:
        if report.unverified:
            return RejectReason.UNSOURCED_NUMBER
        if report.confidence < report.minimum_confidence:
            return RejectReason.LOW_CONFIDENCE
        return None


# --- 팩이 보증하는 값 모으기 ---


def allowed_values(pack: ResearchPack) -> dict[str, set[float]]:
    """팩이 보증하는 수치들. `{근거키: {허용값들}}`.

    fact_id 가 있는 값은 그 id 를, 파생값(변화율·시장반응 등)은 파생 키를 쓴다.
    SEO Editor 도 이 함수를 써서 제목에 지어낸 수치가 없는지 검사한다.
    """
    allowed: dict[str, set[float]] = {}

    for fact in pack.facts:
        if fact.value_num is not None:
            allowed.setdefault(fact.id, set()).update(_forms(fact.value_num))

    for change in (*pack.financial_changes.qoq, *pack.financial_changes.yoy):
        key = f"change:{change.predicate}:{change.comparison}"
        values: set[float] = set()
        values.update(_forms(change.current))
        values.update(_forms(change.previous))
        if change.change_pct is not None:
            values.update(_forms(change.change_pct))
            values.update(_forms(change.change_pct * 100))
        if change.change_pp is not None:
            values.update(_forms(change.change_pp))
        # 변화량 자체를 글에 쓰는 경우
        values.update(_forms(change.current - change.previous))
        allowed[key] = values

    reaction: set[float] = set()
    for value in pack.price_reaction.returns.values():
        reaction.update(_forms(value))
        reaction.update(_forms(value * 100))
    if pack.price_reaction.volume_ratio is not None:
        reaction.update(_forms(pack.price_reaction.volume_ratio))
    for key in ("price_before", "price_at_event"):
        value = getattr(pack.price_reaction, key)
        if value is not None:
            reaction.update(_forms(value))
    if reaction:
        allowed["price_reaction"] = reaction

    market: set[float] = set()
    for value in (pack.current_market.price, pack.current_market.volume):
        if value is not None:
            market.update(_forms(float(value)))
    if pack.current_market.change_rate is not None:
        market.update(_forms(pack.current_market.change_rate))
        market.update(_forms(pack.current_market.change_rate * 100))
    if market:
        allowed["current_market"] = market

    for point in pack.macro_context:
        allowed.setdefault(f"macro:{point.series_id}", set()).update(_forms(point.value))

    for related in pack.related_assets:
        values = set()
        if related.price is not None:
            values.update(_forms(related.price))
        if related.change_rate is not None:
            values.update(_forms(related.change_rate))
            values.update(_forms(related.change_rate * 100))
        if values:
            allowed[f"related:{related.asset_id}"] = values

    for event in pack.events:
        values = set()
        for metric_value in event.metrics.values():
            if isinstance(metric_value, int | float):
                values.update(_forms(float(metric_value)))
                values.update(_forms(float(metric_value) * 100))
        if values:
            allowed[f"event:{event.id}"] = values

    return allowed


def _forms(value: float) -> set[float]:
    """같은 값을 글에서 쓸 수 있는 형태들 (부호 포함/제외)."""
    return {value, abs(value)}


def _allowed_periods(pack: ResearchPack) -> set[str]:
    periods = {f.period_label for f in pack.facts if f.period_label}
    for change in (*pack.financial_changes.qoq, *pack.financial_changes.yoy):
        periods.update({change.current_period, change.previous_period})
    if pack.financial_changes.period:
        periods.add(pack.financial_changes.period)
    return {p for p in periods if p}


def find_supporting_key(claim: NumericClaim, allowed: dict[str, set[float]]) -> str | None:
    """이 수치를 보증하는 근거 키를 찾는다. 없으면 None."""
    for key, values in allowed.items():
        for candidate in claim.candidates or ((claim.value,) if claim.value is not None else ()):
            if candidate is None:
                continue
            if any(_close(candidate, value) for value in values):
                return key
    return None


def _close(left: float, right: float) -> bool:
    if left == right:
        return True
    scale = max(abs(left), abs(right))
    if scale == 0:
        return True
    return abs(left - right) <= max(RELATIVE_TOLERANCE * scale, ABSOLUTE_TOLERANCE)


def _ellipsis(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[:limit] + "…"
