"""허용 수치표 — 글에 쓸 수 있는 숫자를 한 장으로 뽑는다.

수동 작성(`market-blog draft`)에서 필자는 900줄짜리 `pack.json` 을 읽고
"이 숫자를 써도 되는가" 를 머릿속으로 판정해야 했다. 실제로 그 판정이 틀려
멀쩡한 초안이 반려됐다.

**판정 기준은 이미 코드에 있다** — Fact Checker 의 `allowed_values(pack)` 가
그대로 정답이다. 여기서는 그 값을 사람이 읽는 형태로 렌더링만 한다.
표를 따로 계산하면 검증기와 기준이 갈라지므로 **절대 직접 계산하지 않는다.**

렌더링 규칙:
- 비율은 팩에 `0.059` 로 들어 있어도 글에는 `5.9%` 로 쓴다 → 둘 다 보여준다
- 마진 변화는 `%` 가 아니라 **`%p`** 다 — 섞이면 Fact Checker 가 잡는다
- 값이 없는 항목은 **빈 줄로 남긴다.** 없는 것을 감추면 "왜 못 쓰는지" 를 모른다
"""

from __future__ import annotations

from market_blog.intelligence.earnings_delta import _KOREAN_LABELS
from market_blog.research.research_pack import ChangeRef, ResearchPack
from market_blog.writing.claims import extract_claims
from market_blog.writing.fact_checker import allowed_values


def render_allowed_sheet(pack: ResearchPack) -> str:
    """글에 쓸 수 있는 수치 전부를 표로 만든다."""
    allowed = allowed_values(pack)

    lines = [
        f"# 쓸 수 있는 수치 — {pack.asset.symbol} ({pack.topic.article_type.value})",
        "",
        "**여기 없는 숫자는 글에 쓸 수 없다.** 팩트체크에서 반려된다.",
        "직접 계산해서 새 수치를 만드는 것도 금지다 (마진·합계·증감액 모두).",
        "",
        f"기준 시각: {pack.data_as_of:%Y-%m-%d %H:%M} UTC",
        "",
    ]

    lines += _hooks_section(pack)
    lines += _facts_section(pack)
    lines += _changes_section(pack)
    lines += _market_section(pack, allowed)
    lines += _context_section(pack)
    lines += _external_section(pack)
    lines += _news_section(pack)
    lines += _rules_section(pack)
    lines += _evidence_section(pack)

    return "\n".join(lines).rstrip() + "\n"


def _hooks_section(pack: ResearchPack) -> list[str]:
    """제목 후킹. **여기 비어 있으면 "신고가/전고점" 을 쓸 수 없다.**"""
    lines = ["## 0. 제목 후킹", ""]

    if not pack.title_hooks:
        reason = "고점 근거가 없다"
        if pack.price_levels is not None:
            reason = (
                f"시세 이력이 {pack.price_levels.window_days}일뿐이라 "
                "고점을 말할 수 없다"
            )
        lines += [
            f"_사용 불가 — {reason}._",
            "",
            "`신고가` `전고점` `최고가` 를 제목·요약에 쓰면 반려된다.",
            "",
        ]
        return lines

    lines += [
        "질문형으로 쓴다. **단정하지 않는다.**",
        "",
        "| 쓸 수 있는 근거 | 확인된 사실 |",
        "|---|---|",
    ]
    for hook in pack.title_hooks:
        lines.append(f"| {hook.label} | {hook.evidence} |")

    lines += ["", "제목 예시:"]
    for hook in pack.title_hooks:
        lines += [f"- {example}" for example in hook.title_examples]

    lines += [
        "",
        "> 허용: `신고가 갈 수 있을까?` / `전고점까지 8% 남았다`",
        "> 금지: `신고가 간다` / `전고점 돌파 확정`",
        "",
        "**제목의 질문에 본문이 답해야 한다.** 답은 예측이 아니라",
        "\"고점은 얼마고, 지금 몇 % 아래고, 무엇을 확인해야 하는가\" 다.",
        "",
    ]
    return lines


def _facts_section(pack: ResearchPack) -> list[str]:
    lines = ["## 1. Fact 수치", ""]
    if not pack.facts:
        lines += ["_없음 — 이 글에는 재무/거시 수치를 쓸 수 없다._", ""]
        return lines

    lines += [
        "섹션에 이 수치를 쓰면 `fact_ids` 에 해당 id 를 적는다.",
        "",
        "| fact_id | 항목 | 기간 | 값 | 단위 |",
        "|---|---|---|---|---|",
    ]
    for fact in sorted(pack.facts, key=lambda f: (f.predicate, f.period_label or "")):
        label = _KOREAN_LABELS.get(fact.predicate, fact.predicate)
        lines.append(
            f"| `{fact.id}` | {label} | {fact.period_label or '—'} "
            f"| {_number(fact.value_num)} | {fact.unit or ''} |"
        )
    lines.append("")
    return lines


def _changes_section(pack: ResearchPack) -> list[str]:
    changes = pack.financial_changes
    lines = ["## 2. 변화율 · 변화폭", ""]

    if changes.is_empty:
        lines += ["_없음 — 비교 대상 기간이 없어 증감을 쓸 수 없다._", ""]
        return lines

    lines += [
        "**전년 동기 대비(YoY)와 전분기 대비(QoQ)를 섞지 않는다.**",
        "비율 지표(마진)의 변화는 `%` 가 아니라 **`%p`** 다.",
        "",
        "| 항목 | 기준 | 이전 → 현재 | 변화 | 근거 fact_ids |",
        "|---|---|---|---|---|",
    ]
    for change in (*changes.yoy, *changes.qoq):
        lines.append(_change_row(change))
    lines.append("")
    return lines


def _change_row(change: ChangeRef) -> str:
    basis = "전년 동기 대비" if change.comparison == "YoY" else "전분기 대비"
    if change.change_pp is not None:
        # 마진은 비율이다 — 0.6623 을 66.2% 로 쓴다.
        moved = f"{change.change_pp:+.1f}%p"
        values = f"{change.previous * 100:.1f}% → {change.current * 100:.1f}%"
    elif change.change_pct is not None:
        moved = f"{change.change_pct * 100:+.1f}%"
        values = f"{_number(change.previous)} → {_number(change.current)}"
    else:
        moved = "—"
        values = f"{_number(change.previous)} → {_number(change.current)}"

    ids = ", ".join(f"`{i}`" for i in change.fact_ids)
    return f"| {change.label} | {basis} | {values} | {moved} | {ids} |"


def _market_section(pack: ResearchPack, allowed: dict[str, set[float]]) -> list[str]:
    lines = ["## 3. 시세 · 시장 반응", ""]
    market = pack.current_market
    reaction = pack.price_reaction

    if market.price is not None:
        rate = f" ({market.change_rate * 100:+.2f}%)" if market.change_rate is not None else ""
        state = " **[STALE — 최신값으로 쓰지 말 것]**" if market.is_stale else ""
        currency = f" {pack.asset.currency}" if pack.asset.currency else ""
        lines += [f"- 현재가: {_number(float(market.price))}{currency}{rate}{state}"]
    else:
        lines += ["- 현재가: _없음_"]

    if reaction.returns:
        lines.append("- 사건 이후 수익률:")
        for horizon, value in sorted(reaction.returns.items()):
            lines.append(f"  - {horizon}: {value * 100:+.2f}%")
        lines += [
            "",
            "  > 수익률은 **원인을 단정하지 않고** 서술한다.",
            '  > "A 때문에 떨어졌다" 가 아니라 "발표 직후 X% 움직였다".',
        ]
    else:
        lines.append("- 사건 이후 수익률: _없음 — 주가 반응을 서술할 수 없다._")

    if reaction.volume_ratio is not None:
        lines.append(f"- 거래량 배수: {reaction.volume_ratio:.2f}배")
    if "price_reaction" not in allowed and "current_market" not in allowed:
        lines.append("")
        lines.append("_시세 근거가 없다 — 가격 관련 수치를 쓰면 반려된다._")

    lines.append("")
    return lines


def _context_section(pack: ResearchPack) -> list[str]:
    lines = ["## 4. 거시 · 관련 자산", ""]

    if pack.macro_context:
        lines.append("| 지표 | 값 | 기준일 |")
        lines.append("|---|---|---|")
        for point in pack.macro_context:
            # FRED 제목은 한 줄에 안 들어갈 만큼 길다 — 표가 읽히지 않는다.
            title = _shorten(point.title or point.series_id)
            unit = f" {point.unit}" if point.unit else ""
            lines.append(
                f"| {title} | {_number(point.value)}{unit} | {point.observed_at:%Y-%m-%d} |"
            )
        lines.append("")
    else:
        lines += ["거시 지표: _없음_", ""]

    usable = [r for r in pack.related_assets if r.price is not None or r.change_rate is not None]
    if usable:
        lines.append("| 관련 자산 | 가격 | 등락률 | 기간 고점 | 고점 대비 |")
        lines.append("|---|---|---|---|---|")
        for related in usable:
            rate = f"{related.change_rate * 100:+.2f}%" if related.change_rate is not None else "—"
            high = _number(related.period_high)
            if related.window_days:
                high += f" ({related.window_days}일)"
            gap = (
                f"{related.drawdown_from_high * 100:+.1f}%"
                if related.drawdown_from_high is not None
                else "—"
            )
            lines.append(
                f"| {related.asset_id} | {_number(related.price)} | {rate} | {high} | {gap} |"
            )
        lines.append("")
    elif pack.related_assets:
        names = ", ".join(r.asset_id for r in pack.related_assets)
        lines += [
            f"관련 자산({names})은 **시세 데이터가 없다** — 이름만 언급할 수 있고",
            "숫자를 붙이면 반려된다.",
            "",
        ]

    return lines


def _external_section(pack: ResearchPack) -> list[str]:
    """외부 지표와의 관계. **여기 없는 관계는 글에 쓸 수 없다.**"""
    if not pack.correlations and not pack.macro_episodes:
        return []

    lines = ["## 4-1. 외부 지표와의 관계", ""]

    if pack.correlations:
        lines += [
            "일간 수익률끼리의 상관계수다. **인과가 아니다** —",
            '"때문에" 가 아니라 "함께 움직였다" 로 쓴다.',
            "",
            "| 지표 | 상관계수 | 표본 | 그대로 쓸 문장 |",
            "|---|---:|---:|---|",
        ]
        for c in pack.correlations:
            lines.append(
                f"| {c.label} | {c.coefficient:+.2f} | {c.pairs}일 | {c.text} |"
            )
        lines.append("")

    if pack.macro_episodes:
        lines += [
            "과거에 그런 날이 실제로 있었을 때의 반응이다. **관측이지 예측이 아니다.**",
            "표본 수를 반드시 함께 쓴다 — 5번 일어난 일의 평균은 평균이 아니다.",
            "",
        ]
        lines += [f"- {e.text}" for e in pack.macro_episodes]
        lines.append("")

    return lines


def _evidence_section(pack: ResearchPack) -> list[str]:
    """코멘트에 달 수 있는 근거 키 (§94). 하나도 안 달면 코멘트가 버려진다."""
    ids = sorted(pack.evidence_ids())
    if not ids:
        return []
    return [
        "## 6. 코멘트 근거 키",
        "",
        "`comments.json` 의 `fact_ids` 에 아래 값 중 **최소 1개**를 넣는다.",
        "안 넣으면 그 코멘트는 버려진다 (`NO_FACT_REFERENCE`).",
        "",
        *[f"- `{key}`" for key in ids],
        "",
    ]


def _news_section(pack: ResearchPack) -> list[str]:
    """뉴스는 **관측이 아니라 주장이다.** 인용 규칙을 함께 적는다."""
    if not pack.news:
        return []

    lines = [
        "## 4-2. 뉴스 (맥락 재료)",
        "",
        "**뉴스 속 수치는 우리가 검증한 값이 아니다.**",
        '인용할 때는 반드시 매체를 밝힌다 — "OO에 따르면 ~라고 한다".',
        "매체를 빼고 쓰면 남의 주장이 우리 관측처럼 읽혀 반려된다.",
        "",
        "**뉴스만으로 글을 만들지 않는다** (§133). 위의 시세·상관계수와 엮어서만 쓴다.",
        "",
        "`인용 가능 수치` 는 **그 기사에 실제로 있는 숫자**다. 없는 값은 쓸 수 없다.",
        "",
        "| 매체 | 등급 | 날짜 | 제목 | 인용 가능 수치 |",
        "|---|---|---|---|---|",
    ]
    for item in pack.news:
        numbers = _quotable_numbers(item)
        lines.append(
            f"| {item.publisher} | {item.tier.value} | {item.published_at:%m-%d} "
            f"| [{item.title}]({item.url}) | {numbers} |"
        )

    lines += [
        "",
        "> Tier C 단독으로는 중요 수치를 쓸 수 없다 (§품질 게이트).",
        "> 제목만 보고 내용을 단정하지 않는다 — 확인되지 않으면 인용하지 않는다.",
        "",
    ]
    return lines


def _quotable_numbers(item) -> str:  # noqa: ANN001
    """기사 제목·요약에 실제로 있는 수치. 검증기와 같은 추출기를 쓴다."""
    seen: list[str] = []
    for claim in extract_claims(f"{item.title} {item.summary or ''}"):
        if claim.is_numeric and claim.raw not in seen:
            seen.append(claim.raw)
    return ", ".join(f"`{n}`" for n in seen[:6]) if seen else "—"


def _rules_section(pack: ResearchPack) -> list[str]:
    lines = [
        "## 5. 자주 걸리는 것",
        "",
        "- 수치가 들어간 섹션은 `fact_ids` 를 반드시 채운다 (비면 `UNSOURCED_NUMBER`)",
        "- 개수 표현(`3가지`, `2개`)은 검증 대상이 아니다 — 그대로 써도 된다",
        "- 기간은 팩에 있는 라벨만 쓴다: " + (", ".join(sorted(_periods(pack))) or "_없음_"),
        "- 반올림은 상대 2%까지 허용된다 (`0.0589` → `5.9%` 정상)",
    ]

    if pack.unknowns:
        lines += ["", "### 확인 필요 (아는 척하지 않는다)"]
        lines += [f"- {u.text}" for u in pack.unknowns]

    if pack.missing_data:
        lines += [
            "",
            "### 확보하지 못한 항목 — **글에 쓰지 말 것**",
            "",
            "아래는 우리 수집 사정이다. 독자는 알 바가 아니다.",
            "\"~를 확보하지 못했다\" 같은 문장을 쓰면 반려된다. 그냥 언급하지 않는다.",
            "",
        ]
        lines += [f"- {m}" for m in pack.missing_data]

    lines.append("")
    return lines


def _periods(pack: ResearchPack) -> set[str]:
    periods = {f.period_label for f in pack.facts if f.period_label}
    for change in (*pack.financial_changes.qoq, *pack.financial_changes.yoy):
        periods.update({change.current_period, change.previous_period})
    return {p for p in periods if p}


def _shorten(text: str, limit: int = 46) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _number(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    if abs(value) >= 1:
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:.4f}".rstrip("0").rstrip(".")
