"""Image Planner — 어떤 이미지를 어디에 넣을지 정한다 (설계서 §108~110).

**이미지를 억지로 채우지 않는다** (§109). 재료가 없으면 만들지 않는다.
글 하나에 2~4장이 기본이고, 데이터가 없으면 0장도 정상이다.

Writer 와 분리한 이유는 §108 에 있다 — 본문이 이미지를 전제로 쓰이면
이미지 생성이 실패했을 때 문장이 붕 뜬다. 여기서는 **완성된 본문에 맞춰**
붙일 자리를 찾는다.

`image_manifest.json`(§110)에 생성 근거를 남긴다. 나중에 "이 차트 숫자가
어디서 왔나" 를 되짚을 수 있어야 한다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from market_blog.llm.schemas import ArticleDraft
from market_blog.research.research_pack import ResearchPack
from market_blog.visual.charts import (
    Chart,
    correlation_chart,
    drawdown_comparison_chart,
    price_history_chart,
)

# §109 — 일반 글 2~4장. 넘기면 읽는 흐름이 끊긴다.
MAX_IMAGES = 4


@dataclass
class PlannedImage:
    """본문 어디에 무엇을 넣을지."""

    file: str
    kind: str
    alt: str
    caption: str
    after_heading: str | None
    evidence_ids: tuple[str, ...] = ()


@dataclass
class ImagePlan:
    directory: Path
    images: list[PlannedImage] = field(default_factory=list)

    def manifest(self, article_id: str) -> dict:
        return {
            "article_id": article_id,
            "images": [
                {
                    "file": image.file,
                    "type": image.kind,
                    "insert_after": image.after_heading or "TITLE",
                    "alt": image.alt,
                    "caption": image.caption,
                    "evidence_ids": list(image.evidence_ids),
                }
                for image in self.images
            ],
        }


def build_images(
    pack: ResearchPack,
    draft: ArticleDraft,
    *,
    directory: Path,
    max_images: int = MAX_IMAGES,
) -> ImagePlan:
    """팩에서 만들 수 있는 차트를 만들고 본문 위치를 잡는다.

    **본문에 없는 섹션을 가리키지 않는다** — 자리를 못 찾으면 그 이미지는 버린다.
    """
    plan = ImagePlan(directory=directory)
    headings = [section.heading for section in draft.sections]
    source = _source_label(pack)

    candidates: list[tuple[Chart | None, tuple[str, ...]]] = [
        (_price_chart(pack, directory, source), ("추이", "핵심", "위치", "시세")),
        (_drawdown_chart(pack, directory, source), ("위치", "비교", "고점", "코인")),
        (_correlation_chart(pack, directory, source), ("상관", "동행", "따라", "구조")),
    ]

    used: set[str] = set()
    for chart, hints in candidates:
        if chart is None or len(plan.images) >= max_images:
            continue
        heading = _pick_heading(headings, hints, used)
        if heading is None:
            continue
        used.add(heading)
        plan.images.append(
            PlannedImage(
                file=chart.path.name,
                kind=chart.kind,
                alt=chart.alt,
                caption=chart.caption,
                after_heading=heading,
                evidence_ids=chart.evidence_ids,
            )
        )

    return plan


def write_manifest(plan: ImagePlan, *, article_id: str) -> Path | None:
    if not plan.images:
        return None
    path = plan.directory / "image_manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(plan.manifest(article_id), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def _pick_heading(headings: list[str], hints: tuple[str, ...], used: set[str]) -> str | None:
    """힌트와 맞는 섹션을 찾는다. 이미 이미지가 붙은 섹션은 건너뛴다."""
    for heading in headings:
        if heading in used:
            continue
        if any(hint in heading for hint in hints):
            return heading
    # 힌트가 안 맞으면 아직 비어 있는 섹션 중 앞쪽에 붙인다.
    return next((h for h in headings if h not in used), None)


def _source_label(pack: ResearchPack) -> str:
    publishers = [s.publisher for s in pack.sources if s.publisher]
    return publishers[0] if publishers else "market-blog"


def _price_chart(pack: ResearchPack, directory: Path, source: str) -> Chart | None:
    if not pack.price_history:
        return None
    return price_history_chart(
        directory / "01_price.png",
        points=[(p.at, p.close) for p in pack.price_history],
        asset_name=pack.asset.name or pack.asset.symbol,
        currency=pack.asset.currency or "",
        period_high=pack.price_levels.high if pack.price_levels else None,
        window_label=pack.price_levels.window_label if pack.price_levels else "최근",
        data_as_of=pack.data_as_of,
        source=source,
    )


def _drawdown_chart(pack: ResearchPack, directory: Path, source: str) -> Chart | None:
    if pack.price_levels is None:
        return None
    entries = [(pack.asset.name or pack.asset.symbol, pack.price_levels.drawdown_from_high)]
    entries += [
        (related.name or related.asset_id, related.drawdown_from_high)
        for related in pack.related_assets
        if related.drawdown_from_high is not None
    ]
    return drawdown_comparison_chart(
        directory / "02_drawdown.png",
        entries=entries,
        window_label=pack.price_levels.window_label,
        data_as_of=pack.data_as_of,
        source=source,
    )


def _correlation_chart(pack: ResearchPack, directory: Path, source: str) -> Chart | None:
    if not pack.correlations:
        return None
    return correlation_chart(
        directory / "03_correlation.png",
        entries=[(c.label, c.coefficient, c.pairs) for c in pack.correlations],
        asset_name=pack.asset.name or pack.asset.symbol,
        window_label=(
            f"최근 {pack.correlations[0].window_days}일" if pack.correlations else "최근"
        ),
        data_as_of=pack.data_as_of,
        source=source,
    )
