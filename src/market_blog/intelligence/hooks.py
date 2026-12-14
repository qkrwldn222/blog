"""제목 후킹 — "신고가 갈 수 있을까?" 를 **근거 있게** 쓰기 위한 장치.

## 무엇이 허용되고 무엇이 아닌가

    허용  "비트코인 신고가 갈 수 있을까?"     ← 질문. 단정하지 않는다
    허용  "전고점까지 8% 남았다"              ← 사실
    금지  "비트코인 신고가 간다"              ← 단정
    금지  "전고점 무조건 돌파"                ← 예측

질문형 제목 자체는 금지 대상이 아니다. 설계서가 막는 것은 **예측과 단정**이지
질문이 아니다. 다만 두 가지 조건이 붙는다.

1. **고점을 알아야 한다.** 전고점이 얼마인지 모르면서 "전고점 도달할 수 있을까" 를
   쓰면 독자에게 줄 답이 없다 — 그게 낚시다.
2. **본문이 답해야 한다.** 답은 예측이 아니라
   "고점은 얼마고, 지금 몇 % 아래고, 무엇을 확인해야 하는가" 다.

## 왜 "가끔" 인가

두 겹으로 조절된다.

- **데이터 게이트**: 고점 근처가 아니면 후킹이 아예 생기지 않는다. 자연히 드물다.
- **빈도 상한**: 그래도 자주 나오면 `max_ratio` 로 막는다. 매번 같은 투로 제목을 뽑으면
  §121 의 `MACHINE_GENERATED_STYLE` 에 가까워진다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from market_blog.intelligence.price_levels import (
    DEFAULT_MIN_WINDOW_DAYS,
    DEFAULT_NEAR_HIGH_PCT,
    PriceLevels,
)

# 제목/도입부에 이 표현이 있으면 근거(hook)가 있어야 한다.
HOOK_WORDS = ("신고가", "전고점", "최고가", "사상 최고", "역대 최고")

# **단정은 막는다.** 질문형("갈 수 있을까")은 여기 걸리지 않는다.
ASSERTIVE_HOOK_PATTERNS = (
    re.compile(r"(신고가|전고점|최고가)\s*(간다|갑니다|돌파한다|돌파합니다|뚫는다|뚫습니다)"),
    re.compile(r"(신고가|전고점|최고가)\s*(넘는다|넘어선다|경신한다|찍는다|예상된다)"),
    re.compile(r"(돌파|경신)\s*(확정|확실|임박)"),
)


class HookKind(StrEnum):
    PERIOD_HIGH = "PERIOD_HIGH"  # 기간 내 최고가를 새로 씀
    NEAR_HIGH = "NEAR_HIGH"  # 고점 근처
    DEEP_DRAWDOWN = "DEEP_DRAWDOWN"  # 고점에서 크게 내려옴
    PEER_DIVERGENCE = "PEER_DIVERGENCE"  # 또래와 위치가 갈렸다


@dataclass(frozen=True)
class TitleHook:
    """제목에 쓸 수 있는 후킹 하나. 반드시 근거 문장을 함께 든다."""

    kind: HookKind
    label: str
    evidence: str
    title_examples: tuple[str, ...]

    def describe(self) -> str:
        return f"{self.label} — {self.evidence}"


def available_hooks(
    levels: PriceLevels | None,
    *,
    asset_name: str,
    minimum_window_days: int = DEFAULT_MIN_WINDOW_DAYS,
    near_high_pct: float = DEFAULT_NEAR_HIGH_PCT,
    deep_drawdown_pct: float = 0.20,
) -> list[TitleHook]:
    """사실로 뒷받침되는 후킹만 돌려준다. 없으면 빈 목록이다.

    구간이 짧으면 **아무것도 주지 않는다** — 43일치로 "신고가" 를 말하면 거짓이다.
    """
    if levels is None or levels.window_days < minimum_window_days:
        return []

    window = levels.window_label
    hooks: list[TitleHook] = []

    if levels.is_period_high:
        hooks.append(
            TitleHook(
                kind=HookKind.PERIOD_HIGH,
                label=f"{window} 최고가 경신",
                evidence=(
                    f"현재가가 {window} 최고가({levels.high:,.0f}) 수준이다 "
                    f"({levels.high_at:%Y-%m-%d} 기록)"
                ),
                title_examples=(
                    f"{asset_name}, {window} 최고가를 다시 썼습니다",
                    f"{asset_name} {window} 최고가 — 지금 확인할 것",
                ),
            )
        )
    elif -levels.drawdown_from_high <= near_high_pct:
        gap = levels.distance_to_high * 100
        hooks.append(
            TitleHook(
                kind=HookKind.NEAR_HIGH,
                label=f"{window} 최고가 근접",
                evidence=(
                    f"{window} 최고가({levels.high:,.0f})까지 {gap:.1f}% 남았다 "
                    f"({levels.high_at:%Y-%m-%d} 기록)"
                ),
                title_examples=(
                    f"{asset_name}, {window} 최고가 다시 갈 수 있을까?",
                    f"{asset_name} 전고점까지 {gap:.0f}% — 무엇을 확인해야 하나",
                ),
            )
        )
    elif -levels.drawdown_from_high >= deep_drawdown_pct:
        drop = -levels.drawdown_from_high * 100
        hooks.append(
            TitleHook(
                kind=HookKind.DEEP_DRAWDOWN,
                label=f"{window} 최고가 대비 큰 하락",
                evidence=f"{window} 최고가({levels.high:,.0f}) 대비 {drop:.1f}% 아래다",
                title_examples=(
                    f"{asset_name}, 전고점 대비 {drop:.0f}% — 지금 어디쯤인가",
                ),
            )
        )

    return hooks


def uses_hook_word(text: str) -> bool:
    return any(word in text for word in HOOK_WORDS)


def assertive_hook(text: str) -> str | None:
    """단정형 후킹을 찾는다. 질문형은 걸리지 않는다."""
    for pattern in ASSERTIVE_HOOK_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


# 또래와 이만큼 벌어지면 그 자체가 이야기다.
DEFAULT_DIVERGENCE_PP = 5.0


def divergence_hook(
    levels: PriceLevels | None,
    peers: list[tuple[str, PriceLevels]],
    *,
    asset_name: str,
    minimum_window_days: int = DEFAULT_MIN_WINDOW_DAYS,
    divergence_pp: float = DEFAULT_DIVERGENCE_PP,
) -> TitleHook | None:
    """또래와 고점 대비 위치가 갈렸는가.

    고점 근처도 아니고 크게 내려온 것도 아닌 **중간 구간**에도 이야기가 있을 수 있다.
    같은 시장의 다른 자산은 고점에 붙어 있는데 혼자 처져 있다면 그게 사건이다.

    **비교 대상이 없으면 만들지 않는다** — 혼자만의 숫자로는 "갈렸다" 고 말할 수 없다.
    """
    if levels is None or levels.window_days < minimum_window_days or not peers:
        return None

    # 또래의 중앙값과 비교한다 — 평균은 한 자산이 크게 튀면 끌려간다.
    gaps = sorted(p.drawdown_from_high for _, p in peers)
    middle = _median(gaps)
    spread = (levels.drawdown_from_high - middle) * 100
    if abs(spread) < divergence_pp:
        return None

    window = levels.window_label
    behind = spread < 0
    closest = min(peers, key=lambda item: abs(item[1].drawdown_from_high - middle))
    peer_name, peer_levels = closest

    return TitleHook(
        kind=HookKind.PEER_DIVERGENCE,
        label=f"{window} 고점 대비 위치가 또래와 갈림",
        evidence=(
            f"{window} 최고가 대비 {levels.drawdown_from_high * 100:.1f}% 인데 "
            f"{peer_name}는 {peer_levels.drawdown_from_high * 100:.1f}% 다 "
            f"({abs(spread):.1f}%p 차이)"
        ),
        title_examples=(
            f"{asset_name}만 {'처졌다' if behind else '앞섰다'} — {window} 고점 대비로 보면",
            f"{asset_name}, 왜 혼자 다른 자리에 있나",
        ),
    )


def _median(values: list[float]) -> float:
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / 2
