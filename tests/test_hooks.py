"""제목 후킹 — "신고가 갈 수 있을까?" 를 근거 있게 쓰기 위한 장치.

설계서가 막는 것은 **예측과 단정**이지 질문이 아니다.
여기서 지킬 것은 세 가지다.

1. 질문형은 통과하고 단정형은 막힌다
2. **확보한 데이터 구간을 넘는 주장을 하지 않는다** (43일치로 "전고점" 은 거짓)
3. 근거 없는 후킹 단어는 반려된다
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from market_blog.config import load_config
from market_blog.domain.base import utcnow
from market_blog.domain.price import PriceSnapshot
from market_blog.intelligence.hooks import (
    HookKind,
    assertive_hook,
    available_hooks,
    uses_hook_word,
)
from market_blog.intelligence.price_levels import compute_price_levels
from market_blog.writing import Reviewer, ViolationKind

NOW = utcnow()


def snapshots(highs: list[float]) -> list[PriceSnapshot]:
    """가장 오래된 것부터. 하루 간격 일봉."""
    start = NOW - timedelta(days=len(highs) - 1)
    return [
        PriceSnapshot(
            asset_id="CRYPTO:BTC",
            interval="1d",
            timestamp=start + timedelta(days=index),
            price=Decimal(str(value)),
            high=Decimal(str(value)),
            low=Decimal(str(value * 0.98)),
            source="test",
        )
        for index, value in enumerate(highs)
    ]


def levels_for(highs: list[float], current: float | None = None):  # noqa: ANN201
    return compute_price_levels(
        "CRYPTO:BTC", snapshots(highs), current=Decimal(str(current)) if current else None
    )


# =====================================================================
# 구간을 넘는 주장 금지
# =====================================================================


def test_short_history_gives_no_hook():
    """43일치로 "전고점" 을 말하면 거짓이다."""
    levels = levels_for([100.0] * 40 + [110.0])

    assert levels.window_days == 41
    assert available_hooks(levels, asset_name="비트코인", minimum_window_days=180) == []


def test_window_label_never_overstates_the_data():
    """365일이 안 되면 "52주" 라고 하지 않는다."""
    assert levels_for([100.0] * 200).window_label == "최근 200일"
    assert levels_for([100.0] * 400).window_label == "52주"


def test_hook_evidence_names_the_window():
    """독자가 "무엇 기준 최고가인지" 를 알 수 있어야 한다."""
    hooks = available_hooks(
        levels_for([100.0] * 199 + [120.0]), asset_name="비트코인", minimum_window_days=30
    )
    assert "최근 200일" in hooks[0].evidence


# =====================================================================
# 어떤 후킹이 생기는가
# =====================================================================


def test_new_high_is_offered_when_actually_at_the_high():
    hooks = available_hooks(
        levels_for([100.0] * 199 + [150.0]), asset_name="비트코인", minimum_window_days=30
    )
    assert [h.kind for h in hooks] == [HookKind.PERIOD_HIGH]


def test_near_high_is_offered_within_threshold():
    levels = levels_for([100.0] * 199 + [150.0], current=147.0)  # 고점 대비 -2%
    hooks = available_hooks(levels, asset_name="비트코인", minimum_window_days=30)

    assert [h.kind for h in hooks] == [HookKind.NEAR_HIGH]
    assert any("갈 수 있을까" in example for example in hooks[0].title_examples)


def test_middle_of_the_range_gives_no_hook():
    """고점도 저점도 아니면 후킹할 것이 없다 — 억지로 만들지 않는다."""
    levels = levels_for([100.0] * 199 + [150.0], current=135.0)  # -10%
    assert available_hooks(levels, asset_name="비트코인", minimum_window_days=30) == []


def test_deep_drawdown_is_offered():
    levels = levels_for([100.0] * 199 + [150.0], current=100.0)  # -33%
    hooks = available_hooks(levels, asset_name="비트코인", minimum_window_days=30)

    assert [h.kind for h in hooks] == [HookKind.DEEP_DRAWDOWN]


def test_no_history_means_no_levels():
    assert compute_price_levels("CRYPTO:BTC", []) is None
    assert available_hooks(None, asset_name="비트코인") == []


# =====================================================================
# 질문 vs 단정
# =====================================================================


@pytest.mark.parametrize(
    "title",
    [
        "비트코인 신고가 갈 수 있을까?",
        "엔비디아 전고점 도달할 수 있을까",
        "전고점까지 8% 남았다",
        "최고가 대비 지금 어디쯤인가",
    ],
)
def test_question_form_titles_are_allowed(title: str):
    """설계서가 막는 것은 예측과 단정이지 질문이 아니다."""
    assert assertive_hook(title) is None


@pytest.mark.parametrize(
    "title",
    [
        "비트코인 신고가 간다",
        "엔비디아 전고점 돌파한다",
        "최고가 경신한다",
        "전고점 돌파 확정",
    ],
)
def test_assertive_titles_are_blocked(title: str):
    assert assertive_hook(title) is not None


def test_reviewer_blocks_assertive_hooks():
    violations = Reviewer(load_config()).check_text("비트코인 신고가 간다", where="title")
    assert ViolationKind.PRICE_FORECAST in [v.kind for v in violations]


def test_reviewer_allows_question_hooks():
    violations = Reviewer(load_config()).check_text(
        "비트코인 신고가 갈 수 있을까?", where="title"
    )
    assert violations == []


# =====================================================================
# 근거 없는 후킹
# =====================================================================


def test_hook_word_without_evidence_is_rejected():
    """전고점을 모르면서 묻는 것은 독자에게 줄 답이 없다는 뜻이다."""
    reviewer = Reviewer(load_config())
    violations = reviewer.check_hooks("비트코인 신고가 갈 수 있을까?", [], where="title")

    assert [v.kind for v in violations] == [ViolationKind.UNSUPPORTED_HOOK]


def test_hook_word_with_evidence_passes():
    reviewer = Reviewer(load_config())
    assert reviewer.check_hooks("비트코인 신고가 갈 수 있을까?", ["NEAR_HIGH"]) == []


def test_ordinary_title_is_untouched():
    assert not uses_hook_word("엔비디아 실적, 매출보다 이 숫자가 눈에 들어왔습니다")
    assert Reviewer(load_config()).check_hooks("엔비디아 실적 정리", []) == []
