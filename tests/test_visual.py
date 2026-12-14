"""Visual Content Engine (설계서 §104~110).

지킬 것은 하나다.

    **실제 금융 숫자는 우리가 렌더링한다.** AI 이미지 모델에 맡기지 않는다 (§107).

그리고 **이미지를 억지로 채우지 않는다** (§109) — 재료가 없으면 0장이 정상이다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from market_blog.research.research_pack import (
    PriceLevelRef,
    PricePointRef,
    RelatedAssetRef,
)
from market_blog.visual.charts import (
    correlation_chart,
    drawdown_comparison_chart,
    price_history_chart,
)
from market_blog.visual.planner import build_images, write_manifest
from tests.test_writer import NOW, make_draft, make_pack


def price_points(count: int) -> list[PricePointRef]:
    start = NOW - timedelta(days=count)
    return [
        PricePointRef(at=start + timedelta(days=i), close=100.0 + (i % 17)) for i in range(count)
    ]


def chart_pack(**overrides):  # noqa: ANN201
    defaults = dict(
        price_history=price_points(200),
        price_levels=PriceLevelRef(
            window_days=200,
            window_label="최근 200일",
            high=120.0,
            high_at=NOW,
            low=90.0,
            current=110.0,
            drawdown_from_high=-0.083,
            is_period_high=False,
        ),
        related_assets=[
            RelatedAssetRef(asset_id="CRYPTO:ETH", name="이더리움", drawdown_from_high=-0.012),
            RelatedAssetRef(asset_id="CRYPTO:SOL", name="솔라나", drawdown_from_high=-0.028),
        ],
    )
    defaults.update(overrides)
    return make_pack(**defaults)


# =====================================================================
# 차트 — 재료가 없으면 그리지 않는다
# =====================================================================


def test_price_chart_needs_enough_points(tmp_path: Path):
    """선 두 개짜리 차트는 오해를 부른다."""
    result = price_history_chart(
        tmp_path / "p.png",
        points=[(datetime.now(UTC), 100.0)],
        asset_name="비트코인",
        currency="KRW",
        period_high=120.0,
        window_label="최근 200일",
        data_as_of=datetime.now(UTC),
        source="upbit",
    )
    assert result is None


def test_drawdown_chart_needs_a_peer(tmp_path: Path):
    """비교 대상이 없으면 "갈렸다" 를 그릴 수 없다."""
    result = drawdown_comparison_chart(
        tmp_path / "d.png",
        entries=[("비트코인", -0.08)],
        window_label="최근 200일",
        data_as_of=datetime.now(UTC),
        source="upbit",
    )
    assert result is None


def test_correlation_chart_needs_several_series(tmp_path: Path):
    result = correlation_chart(
        tmp_path / "c.png",
        entries=[("나스닥", 0.31, 135)],
        asset_name="비트코인",
        window_label="최근 200일",
        data_as_of=datetime.now(UTC),
        source="upbit",
    )
    assert result is None


def test_chart_carries_alt_text_and_evidence(tmp_path: Path):
    """Alt Text 는 자동 생성한다 (§110). 근거도 함께 남긴다."""
    chart = drawdown_comparison_chart(
        tmp_path / "d.png",
        entries=[("비트코인", -0.083), ("이더리움", -0.012)],
        window_label="최근 200일",
        data_as_of=datetime.now(UTC),
        source="upbit",
    )

    assert chart is not None
    assert chart.path.exists()
    assert "이더리움" in chart.alt and "비트코인" in chart.alt
    assert chart.evidence_ids


# =====================================================================
# Planner — 억지로 채우지 않는다
# =====================================================================


def test_plan_makes_charts_from_pack_data(tmp_path: Path):
    plan = build_images(chart_pack(), make_draft(), directory=tmp_path)

    assert plan.images
    for image in plan.images:
        assert (tmp_path / image.file).exists()


def test_plan_is_empty_without_material(tmp_path: Path):
    """데이터가 없으면 0장이 정상이다 (§109)."""
    pack = make_pack(price_history=[], price_levels=None, related_assets=[], correlations=[])
    plan = build_images(pack, make_draft(), directory=tmp_path)

    assert plan.images == []
    assert write_manifest(plan, article_id="art_x") is None


def test_plan_respects_the_image_cap(tmp_path: Path):
    """이미지가 많아지면 읽는 흐름이 끊긴다."""
    plan = build_images(chart_pack(), make_draft(), directory=tmp_path, max_images=1)
    assert len(plan.images) == 1


def test_images_only_point_at_existing_sections(tmp_path: Path):
    """본문에 없는 섹션을 가리키면 자리표시자가 붕 뜬다."""
    draft = make_draft()
    plan = build_images(chart_pack(), draft, directory=tmp_path)
    headings = {s.heading for s in draft.sections}

    assert all(image.after_heading in headings for image in plan.images)


def test_manifest_records_how_the_chart_was_made(tmp_path: Path):
    """나중에 "이 차트 숫자가 어디서 왔나" 를 되짚을 수 있어야 한다 (§110)."""
    plan = build_images(chart_pack(), make_draft(), directory=tmp_path)
    path = write_manifest(plan, article_id="art_x")

    assert path is not None
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["article_id"] == "art_x"
    for entry in data["images"]:
        assert entry["alt"]
        assert entry["insert_after"]
        assert entry["type"] == "DATA_CHART"
