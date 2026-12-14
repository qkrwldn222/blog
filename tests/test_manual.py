"""수동 작성 모드 — API 비용 없는 경로.

LLM 호출만 사람이 대신한다. **검증은 하나도 건너뛰지 않는다.**
여기서 지킬 것은 두 가지다.

1. 허용 수치표가 **검증기와 같은 기준**을 보여준다 (따로 계산하면 기준이 갈라진다)
2. `--dry-run` 이 **아무것도 남기지 않는다** (고치는 동안 rejected/ 가 차면 안 된다)
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from market_blog.config import load_config
from market_blog.domain.enums import ArticleStatus, Platform
from market_blog.research.research_pack import (
    ChangeRef,
    FinancialChanges,
    MacroPointRef,
    MarketSnapshotRef,
    RelatedAssetRef,
)
from market_blog.writing.allowed_sheet import render_allowed_sheet
from market_blog.writing.claims import extract_claims
from market_blog.writing.fact_checker import allowed_values, find_supporting_key
from market_blog.writing.manual import apply_bundle, apply_draft, export_draft_bundle
from tests.test_writer import NOW, Q2, make_draft, make_pack

# =====================================================================
# B1 — 허용 수치표
# =====================================================================


def test_sheet_lists_every_fact_with_its_id():
    """섹션에 수치를 쓰면 fact_id 를 적어야 한다 — 표에 없으면 찾을 수 없다."""
    pack = make_pack()
    sheet = render_allowed_sheet(pack)

    for fact in pack.facts:
        assert fact.id in sheet
        assert fact.period_label in sheet


def test_sheet_numbers_are_all_backed_by_the_pack():
    """표가 팩에 없는 숫자를 보여주면 그걸 믿고 쓴 글이 반려된다.

    표를 따로 계산하지 않고 `allowed_values` 를 렌더링만 하는 이유다.
    """
    pack = make_pack()
    allowed = allowed_values(pack)

    # 표 본문의 수치만 본다 (fact_id 문자열·기준일은 대상이 아니다).
    body = [
        line
        for line in render_allowed_sheet(pack).splitlines()
        if line.startswith("|") and "fact_id |" not in line and "---" not in line
    ]
    claims = [c for line in body for c in extract_claims(line) if c.is_numeric]

    assert claims  # 표가 비어 있으면 이 테스트가 의미 없다
    unsupported = [c.raw for c in claims if find_supporting_key(c, allowed) is None]
    assert not unsupported


def test_sheet_shows_margin_changes_in_points_not_percent():
    """마진 변화는 `%` 가 아니라 `%p` 다 — 섞이면 Fact Checker 가 잡는다."""
    pack = make_pack(
        financial_changes=FinancialChanges(
            period="2026-Q2",
            qoq=[
                ChangeRef(
                    predicate="operating_margin",
                    label="영업이익률",
                    comparison="QoQ",
                    current_period="2026-Q2",
                    previous_period="2026-Q1",
                    current=0.301,
                    previous=0.289,
                    change_pp=1.2,
                    direction="UP",
                    fact_ids=["fact_rev_q2"],
                )
            ],
        )
    )
    sheet = render_allowed_sheet(pack)

    assert "+1.2%p" in sheet
    assert "30.1%" in sheet  # 비율은 팩에 0.301 이지만 글에는 30.1% 로 쓴다


def test_sheet_says_what_is_missing_instead_of_hiding_it():
    """없는 것을 감추면 '왜 못 쓰는지' 를 모른다."""
    pack = make_pack(
        facts=[],
        financial_changes=FinancialChanges(),
        price_reaction=make_pack().price_reaction.model_copy(update={"returns": {}}),
        current_market=MarketSnapshotRef(),
        macro_context=[],
    )
    sheet = render_allowed_sheet(pack)

    assert "재무/거시 수치를 쓸 수 없다" in sheet
    assert "비교 대상 기간이 없어" in sheet
    assert "주가 반응을 서술할 수 없다" in sheet


def test_sheet_warns_when_price_is_stale():
    """오래된 현재가를 최신처럼 쓰는 것이 STALE_PRICE 의 본질이다."""
    pack = make_pack(
        current_market=MarketSnapshotRef(
            price=170.25, currency="USD", change_rate=-0.042, as_of=NOW, is_stale=True
        )
    )
    assert "STALE" in render_allowed_sheet(pack)


def test_sheet_separates_related_assets_without_prices():
    """이름만 있고 시세가 없는 관련 자산에 숫자를 붙이면 반려된다."""
    pack = make_pack(related_assets=[RelatedAssetRef(asset_id="NASDAQ:AMD")])
    sheet = render_allowed_sheet(pack)

    assert "NASDAQ:AMD" in sheet
    assert "시세 데이터가 없다" in sheet


def test_sheet_shortens_long_macro_titles():
    """FRED 제목은 한 줄에 안 들어갈 만큼 길다 — 표가 읽히지 않는다."""
    long_title = "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity"
    pack = make_pack(
        macro_context=[
            MacroPointRef(series_id="DGS10", title=long_title, value=4.94, unit="%", observed_at=Q2)
        ]
    )
    sheet = render_allowed_sheet(pack)

    assert long_title not in sheet
    assert "4.94" in sheet


def test_bundle_includes_the_sheet(tmp_path: Path):
    bundle = export_draft_bundle(make_pack(), config=load_config(), output_root=tmp_path)

    assert bundle.allowed.exists()
    assert "쓸 수 있는 수치" in bundle.allowed.read_text(encoding="utf-8")
    # 프롬프트가 표를 먼저 읽으라고 안내해야 실제로 읽힌다.
    assert bundle.allowed.name in bundle.prompt.read_text(encoding="utf-8")


# =====================================================================
# B2 — dry-run
# =====================================================================


@pytest.fixture
def bundle_dir(tmp_path: Path) -> Path:
    bundle = export_draft_bundle(make_pack(), config=load_config(), output_root=tmp_path)
    return bundle.directory


def write_draft(directory: Path, **overrides) -> Path:
    draft = make_draft(**overrides)
    path = directory / "draft.json"
    path.write_text(draft.model_dump_json(indent=1), encoding="utf-8")
    return path


def test_dry_run_leaves_no_file_and_no_row(session: Session, bundle_dir: Path, tmp_path: Path):
    """고치는 동안 rejected/ 가 실패한 초안으로 차면 안 된다."""
    from market_blog.domain.article import Article

    output_root = tmp_path / "out"
    path = write_draft(bundle_dir)

    result = apply_draft(session, path, config=load_config(), output_root=output_root, dry_run=True)

    assert result.report is not None
    assert result.published is None
    assert not output_root.exists()
    assert session.query(Article).count() == 0


def test_dry_run_runs_the_same_gates(session: Session, bundle_dir: Path, tmp_path: Path):
    """검증을 건너뛰면 dry-run 통과가 아무 의미가 없다."""
    path = write_draft(
        bundle_dir,
        sections=[
            {
                "heading": "이번 실적",
                "body": "매출은 전분기 대비 99.9% 늘었다.",  # 팩에 없는 수치
                "fact_ids": ["fact_rev_q2"],
            }
        ],
    )

    result = apply_draft(
        session, path, config=load_config(), output_root=tmp_path / "out", dry_run=True
    )

    assert not result.ok
    assert result.report is not None
    assert result.report.unverified


def test_dry_run_reports_ok_for_a_clean_draft(session: Session, bundle_dir: Path, tmp_path: Path):
    result = apply_draft(
        session,
        write_draft(bundle_dir),
        config=load_config(),
        output_root=tmp_path / "out",
        dry_run=True,
    )

    assert result.ok
    assert result.dry_run


def test_real_apply_still_writes(session: Session, bundle_dir: Path, tmp_path: Path):
    """dry-run 을 붙였다고 저장 경로가 망가지면 안 된다."""
    output_root = tmp_path / "out"
    result = apply_draft(
        session, write_draft(bundle_dir), config=load_config(), output_root=output_root
    )

    assert result.published is not None
    assert result.published.path.exists()


def test_apply_requires_the_pack_next_to_the_draft(session: Session, tmp_path: Path):
    """팩이 없으면 무엇과 대조할지 알 수 없다 — 조용히 통과시키지 않는다."""
    path = tmp_path / "draft.json"
    path.write_text(json.dumps({"title": "x"}), encoding="utf-8")

    result = apply_draft(session, path, config=load_config(), dry_run=True)

    assert result.errors
    assert result.report is None


# =====================================================================
# P1 — 플랫폼 발행팩
# =====================================================================


def write_platform_drafts(directory: Path, **per_platform) -> None:
    for platform in (Platform.NAVER, Platform.TISTORY):
        sub = directory / platform.value.lower()
        sub.mkdir(parents=True, exist_ok=True)
        overrides = per_platform.get(platform.value.lower(), {})
        (sub / "draft.json").write_text(
            make_draft(**overrides).model_dump_json(indent=1), encoding="utf-8"
        )


def test_platform_prompts_ask_different_questions(tmp_path: Path):
    """같은 팩이라도 플랫폼마다 독자가 알고 싶은 것이 다르다 (§128)."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )

    naver = bundle.platforms[Platform.NAVER].prompt.read_text(encoding="utf-8")
    tistory = bundle.platforms[Platform.TISTORY].prompt.read_text(encoding="utf-8")

    assert "제일 눈에 들어온" in naver
    assert "어떤 데이터가 바뀌었나" in tistory
    # 문체 지시도 달라야 한다 — 같으면 같은 글이 두 번 나온다.
    assert "모바일" in naver and "모바일" not in tistory
    assert "표" in tistory


def test_platform_drafts_share_one_pack(tmp_path: Path):
    """사실은 하나다 — 팩을 플랫폼마다 복사하면 숫자가 갈라질 수 있다 (§117)."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )

    for entry in bundle.platforms.values():
        assert not (entry.directory / "pack.json").exists()
    assert bundle.pack.exists()


def test_bundle_publishes_one_article_for_both_platforms(session: Session, tmp_path: Path):
    """플랫폼별로 따로 발행하면 같은 사건이 두 번 다뤄진 것으로 기록된다."""
    from market_blog.domain.article import Article

    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )

    assert result.ok
    assert session.query(Article).count() == 1
    assert set(result.published.packs) == {Platform.NAVER, Platform.TISTORY}


def test_publishing_pack_has_everything_needed_to_paste(session: Session, tmp_path: Path):
    """제목·태그는 본문과 다른 입력칸에 들어간다 — md 에서 잘라내면 실수가 난다."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )
    naver = result.published.packs[Platform.NAVER].directory
    tistory = result.published.packs[Platform.TISTORY].directory

    assert (naver / "NAVER_POST.md").exists()
    assert (naver / "title.txt").exists()
    assert (naver / "tags.txt").exists()
    assert (naver / "publishing-checklist.md").exists()
    # 티스토리는 검색 유입이 중심이라 description 이 더 붙는다 (§124)
    assert (tistory / "description.txt").exists()
    assert not (naver / "description.txt").exists()


def test_research_is_kept_so_numbers_can_be_traced(session: Session, tmp_path: Path):
    """발행된 글만 남으면 '이 수치가 어디서 왔나' 를 되짚을 수 없다."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )
    research = result.published.research

    assert (research / "research_pack.json").exists()
    assert (research / "facts.json").exists()
    assert (research / "sources.json").exists()


def test_one_failing_platform_blocks_the_whole_article(session: Session, tmp_path: Path):
    """한쪽만 내보내면 고치지 않은 글이 같은 폴더에 섞인다."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(
        bundle.directory,
        tistory={
            "sections": [
                {
                    "heading": "이번 실적",
                    "body": "매출이 99.9% 늘었다.",
                    "fact_ids": ["fact_rev_q2"],
                }
            ]
        },
    )

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )

    assert not result.ok
    assert result.published.status is ArticleStatus.REJECTED
    assert not (tmp_path / "out" / "ready").exists()


def test_post_does_not_contain_image_placeholders(session: Session, tmp_path: Path):
    """없는 이미지를 가리키는 표시가 본문에 남으면 그대로 발행된다 (V1.5 전)."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )

    for post in result.published.post_paths():
        assert "[IMAGE:" not in post.read_text(encoding="utf-8")


def test_published_post_only_references_existing_images(session: Session, tmp_path: Path):
    """없는 이미지를 가리키는 표시가 본문에 남으면 그대로 발행된다."""
    import re

    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )

    for pack in result.published.packs.values():
        body = pack.post.read_text(encoding="utf-8")
        for match in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", body):
            assert (pack.directory / match.group(1)).exists(), match.group(1)


def test_paste_body_is_ready_for_the_editor(session: Session, tmp_path: Path):
    """에디터는 YAML 을 본문 글자로 찍고, 상대경로 이미지는 깨진다."""
    bundle = export_draft_bundle(
        make_pack(), config=load_config(), output_root=tmp_path, platforms=list(Platform)
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session, bundle.directory, config=load_config(), output_root=tmp_path / "out"
    )

    for pack in result.published.packs.values():
        paste = (pack.directory / "PASTE.md").read_text(encoding="utf-8")
        assert not paste.startswith("---")  # front matter 제거
        assert "platform:" not in paste.splitlines()[0]
        assert "](images/" not in paste  # 깨질 상대경로 제거
        # 제목은 제목칸에 따로 들어간다 — 본문에 또 넣으면 두 번 나온다.
        assert not paste.lstrip().startswith("# ")


def test_paste_body_tells_where_to_upload_each_image(session: Session, tmp_path: Path):
    from market_blog.research.research_pack import PriceLevelRef, RelatedAssetRef
    from tests.test_visual import price_points

    pack = make_pack(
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
            RelatedAssetRef(asset_id="CRYPTO:ETH", name="이더리움", drawdown_from_high=-0.012)
        ],
    )
    bundle = export_draft_bundle(
        pack, config=load_config(), output_root=tmp_path, platforms=[Platform.TISTORY]
    )
    write_platform_drafts(bundle.directory)

    result = apply_bundle(
        session,
        bundle.directory,
        config=load_config(),
        output_root=tmp_path / "out",
        platforms=[Platform.TISTORY],
    )
    entry = result.published.packs[Platform.TISTORY]
    paste = (entry.directory / "PASTE.md").read_text(encoding="utf-8")

    assert "📷" in paste
    for image in (entry.directory / "images").glob("*.png"):
        assert image.name in paste
