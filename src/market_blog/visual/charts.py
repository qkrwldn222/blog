"""데이터 차트 — **검증된 수치로 직접 그린다** (설계서 §105).

핵심 원칙 하나만 지키면 된다.

    실제 금융 숫자 → 우리가 렌더링한다
    개념/분위기   → AI 이미지로 만들 수 있다

**AI 이미지 모델에 실제 주가·실적 수치를 맡기지 않는다** (§107). 그럴듯한 가짜 차트가
나오면 글 전체의 신뢰가 무너진다. 여기서 그리는 값은 전부 Research Pack 에서 온다.

모든 차트에 기준 기간·단위·`data_as_of`·출처를 넣는다 (§105). 차트만 캡처해
돌아다녀도 언제 기준인지 알 수 있어야 한다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib

# 서버·CI 에서 돌 수 있어야 한다 — 화면이 없는 환경에서 GUI 백엔드를 열면 죽는다.
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

SEOUL = ZoneInfo("Asia/Seoul")

# 한글이 깨지면 차트가 쓸모없다. 있는 것 중 첫 번째를 쓴다.
KOREAN_FONTS = ("Apple SD Gothic Neo", "AppleGothic", "NanumGothic", "Malgun Gothic")

# 블로그 Visual Identity (§116) — 글마다 달라 보이면 안 된다.
PALETTE = {
    "primary": "#2563eb",
    "muted": "#94a3b8",
    "up": "#dc2626",
    "down": "#2563eb",
    "grid": "#e2e8f0",
    "text": "#0f172a",
    "subtle": "#64748b",
}
FIGSIZE = (10, 5.6)
DPI = 140


@dataclass(frozen=True)
class Chart:
    """생성된 차트 하나."""

    path: Path
    kind: str
    alt: str
    caption: str
    # 이 차트가 어떤 근거로 그려졌는지 (§110)
    evidence_ids: tuple[str, ...] = ()


def configure_style() -> None:
    """한 번만 부르면 되는 전역 설정. 폰트가 없으면 조용히 기본값을 쓴다."""
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in KOREAN_FONTS:
        if name in available:
            plt.rcParams["font.family"] = name
            break
    # 한글 폰트는 대부분 마이너스 기호가 없어 □ 로 깨진다.
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = DPI
    plt.rcParams["savefig.dpi"] = DPI
    plt.rcParams["axes.edgecolor"] = PALETTE["grid"]
    plt.rcParams["text.color"] = PALETTE["text"]
    plt.rcParams["axes.labelcolor"] = PALETTE["text"]
    plt.rcParams["xtick.color"] = PALETTE["subtle"]
    plt.rcParams["ytick.color"] = PALETTE["subtle"]


def _finish(fig, ax, *, title: str, footer: str, path: Path) -> None:  # noqa: ANN001
    """공통 마무리 — **기준 시각과 출처를 반드시 남긴다** (§105)."""
    ax.set_title(title, fontsize=14, fontweight="bold", pad=14, loc="left")
    ax.grid(True, color=PALETTE["grid"], linewidth=0.8, alpha=0.9)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    fig.text(0.01, 0.015, footer, fontsize=8.5, color=PALETTE["subtle"])
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _footer(data_as_of: datetime, source: str) -> str:
    return f"데이터 기준 {data_as_of.astimezone(SEOUL):%Y-%m-%d %H:%M} KST · 출처: {source}"


def price_history_chart(
    path: Path,
    *,
    points: list[tuple[datetime, float]],
    asset_name: str,
    currency: str,
    period_high: float | None,
    window_label: str,
    data_as_of: datetime,
    source: str,
) -> Chart | None:
    """기간 시세와 고점선. 표본이 적으면 그리지 않는다 — 선 두 개짜리 차트는 오해를 부른다."""
    if len(points) < 20:
        return None

    configure_style()
    ordered = sorted(points)
    days = [p[0] for p in ordered]
    values = [p[1] for p in ordered]

    fig, ax = plt.subplots(figsize=FIGSIZE)
    ax.plot(days, values, color=PALETTE["primary"], linewidth=1.8)
    ax.fill_between(days, values, min(values), color=PALETTE["primary"], alpha=0.07)

    alt_extra = ""
    if period_high:
        ax.axhline(period_high, color=PALETTE["muted"], linewidth=1.2, linestyle="--")
        ax.annotate(
            f"{window_label} 최고 {period_high:,.0f}",
            xy=(days[0], period_high),
            xytext=(4, 6),
            textcoords="offset points",
            fontsize=9,
            color=PALETTE["subtle"],
        )
        gap = values[-1] / period_high - 1
        alt_extra = f" 현재가는 고점 대비 {gap * 100:.1f}%."

    ax.set_ylabel(currency, fontsize=10)
    _finish(
        fig,
        ax,
        title=f"{asset_name} {window_label} 추이",
        footer=_footer(data_as_of, source),
        path=path,
    )

    return Chart(
        path=path,
        kind="DATA_CHART",
        alt=f"{asset_name}의 {window_label} 가격 추이 그래프.{alt_extra}",
        caption=f"{asset_name} {window_label} 추이 ({currency})",
        evidence_ids=("price_levels", "current_market"),
    )


def drawdown_comparison_chart(
    path: Path,
    *,
    entries: list[tuple[str, float]],
    window_label: str,
    data_as_of: datetime,
    source: str,
) -> Chart | None:
    """고점 대비 위치 비교. 비교 대상이 없으면 그리지 않는다."""
    if len(entries) < 2:
        return None

    configure_style()
    ordered = sorted(entries, key=lambda item: item[1], reverse=True)
    names = [name for name, _ in ordered]
    gaps = [value * 100 for _, value in ordered]

    fig, ax = plt.subplots(figsize=(10, 0.9 * len(names) + 2.4))
    bars = ax.barh(names, gaps, color=PALETTE["primary"], height=0.5)
    ax.invert_yaxis()
    ax.set_xlabel("고점 대비 (%)", fontsize=10)
    ax.axvline(0, color=PALETTE["muted"], linewidth=1)

    # 라벨이 막대 끝 바깥으로 나가면 y축 이름과 겹친다 — 자리를 미리 확보한다.
    span = max(abs(g) for g in gaps) or 1.0
    ax.set_xlim(min(0.0, min(gaps)) - span * 0.22, max(0.0, max(gaps)) + span * 0.22)

    for bar, gap in zip(bars, gaps, strict=True):
        # 막대가 충분히 길면 **안쪽에** 흰 글씨로 넣는다. 짧으면 바깥에.
        inside = abs(gap) >= span * 0.35
        ax.annotate(
            f"{gap:.1f}%",
            xy=(bar.get_width(), bar.get_y() + bar.get_height() / 2),
            xytext=(8 if (gap < 0) == inside else -8, 0),
            textcoords="offset points",
            va="center",
            ha="left" if (gap < 0) == inside else "right",
            fontsize=10,
            fontweight="bold",
            color="white" if inside else PALETTE["text"],
        )

    worst, best = ordered[-1], ordered[0]
    _finish(
        fig,
        ax,
        title=f"{window_label} 최고가 대비 위치",
        footer=_footer(data_as_of, source),
        path=path,
    )

    return Chart(
        path=path,
        kind="DATA_CHART",
        alt=(
            f"{window_label} 최고가 대비 위치 비교 막대그래프. "
            f"{best[0]}가 {best[1] * 100:.1f}%로 가장 가깝고 "
            f"{worst[0]}가 {worst[1] * 100:.1f}%로 가장 멀다."
        ),
        caption=f"{window_label} 최고가 대비 위치",
        evidence_ids=("price_levels",),
    )


def correlation_chart(
    path: Path,
    *,
    entries: list[tuple[str, float, int]],
    asset_name: str,
    window_label: str,
    data_as_of: datetime,
    source: str,
) -> Chart | None:
    """동행성 막대. **상관은 인과가 아니다** — 제목에 그렇게 쓰지 않는다."""
    if len(entries) < 3:
        return None

    configure_style()
    ordered = sorted(entries, key=lambda item: item[1])
    names = [f"{name} ({pairs}일)" for name, _, pairs in ordered]
    values = [value for _, value, _ in ordered]
    colors = [PALETTE["up"] if v > 0 else PALETTE["down"] for v in values]

    fig, ax = plt.subplots(figsize=(10, 0.55 * len(names) + 2.4))
    bars = ax.barh(names, values, color=colors, height=0.6)
    ax.axvline(0, color=PALETTE["muted"], linewidth=1)
    ax.set_xlim(-1, 1)
    ax.set_xlabel("상관계수 (일간 수익률 기준)", fontsize=10)

    for bar, value in zip(bars, values, strict=True):
        ax.annotate(
            f"{value:+.2f}",
            xy=(bar.get_width(), bar.get_y() + bar.get_height() / 2),
            xytext=(6 if value >= 0 else -6, 0),
            textcoords="offset points",
            va="center",
            ha="left" if value >= 0 else "right",
            fontsize=9.5,
            color=PALETTE["text"],
        )

    strongest = max(ordered, key=lambda item: abs(item[1]))
    _finish(
        fig,
        ax,
        title=f"{asset_name}와 함께 움직인 지표 ({window_label})",
        footer=_footer(data_as_of, source),
        path=path,
    )

    return Chart(
        path=path,
        kind="DATA_CHART",
        alt=(
            f"{asset_name}와 각 지표의 일간 수익률 상관계수 막대그래프. "
            f"{strongest[0]}가 {strongest[1]:+.2f}로 가장 강하다."
        ),
        caption=f"{asset_name} 동행성 ({window_label}, 일간 수익률 기준)",
        evidence_ids=tuple(name for name, _, _ in ordered),
    )
