"""플랫폼 발행팩 — 붙여넣을 수 있는 형태로 내보낸다 (설계서 §118·§119·§124·§134).

    output/ready/{article_id}/
    ├── research/   research_pack.json · facts.json · sources.json
    ├── naver/      NAVER_POST.md · title.txt · tags.txt · publishing-checklist.md
    └── tistory/    TISTORY_POST.md · title.txt · description.txt · tags.txt · checklist

`research/` 를 함께 남기는 이유는 **나중에 이 글의 숫자를 다시 검증할 수 있어야 하기
때문이다.** 발행된 글만 남으면 "이 수치가 어디서 왔나" 를 되짚을 수 없다.

`title.txt` / `tags.txt` 를 따로 두는 것은 편의가 아니다 — 에디터에 붙여넣을 때
제목·태그는 본문과 **다른 입력칸**에 들어간다. 매번 md 에서 잘라내면 실수가 난다.

`[IMAGE: ...]` 자리표시자는 Image Planner 가 **실제로 만든 파일만** 가리킨다 (§108·§110).
없는 이미지를 가리키는 표시가 남으면 그대로 발행되므로, 생성에 실패한 차트는
본문에도 넣지 않는다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from market_blog.domain.enums import ArticleStatus, Platform
from market_blog.llm.schemas import ArticleDraft, Comment
from market_blog.research.research_pack import ResearchPack
from market_blog.visual.planner import build_images, write_manifest
from market_blog.writing.markdown import (
    MARKET_CATEGORY,
    data_basis_lines,
    disclaimer,
    seoul_time,
    source_lines,
)
from market_blog.writing.platforms import PlatformProfile, profile_for
from market_blog.writing.writer import merge_comments

RESEARCH_DIR = "research"
PASTE_FILENAME = "PASTE.md"

IMAGE_LINE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")

# §115 — 모든 발행팩에 공통으로 들어가는 검수 항목
BASE_CHECKLIST = (
    "제목 확인",
    "데이터 기준 시각 확인",
    "가격/실적 숫자 확인",
    "출처 확인",
    "Editorial Commentary 확인",
    "과도한 확신/투자 권유 표현 확인",
    "태그 확인",
)

# 이미지가 있을 때만 붙는 항목 (§115)
IMAGE_CHECKLIST = (
    "차트 숫자·단위 확인",
    "이미지 순서 확인",
    "Alt Text 확인",
)


@dataclass
class PlatformPack:
    """한 플랫폼의 발행팩."""

    platform: Platform
    directory: Path
    post: Path
    files: list[Path] = field(default_factory=list)


@dataclass
class ExportResult:
    article_id: str
    directory: Path
    research: Path
    packs: dict[Platform, PlatformPack] = field(default_factory=dict)

    def post_paths(self) -> list[Path]:
        return [pack.post for pack in self.packs.values()]


def export_platform_pack(
    draft: ArticleDraft,
    comments: list[Comment],
    pack: ResearchPack,
    *,
    platform: Platform,
    article_id: str,
    root: Path,
    status: ArticleStatus = ArticleStatus.READY,
    confidence: float | None = None,
    comment_style: str = "B",
) -> PlatformPack:
    """한 플랫폼의 발행팩을 쓴다."""
    profile = profile_for(platform)
    directory = root / article_id / platform.value.lower()
    directory.mkdir(parents=True, exist_ok=True)

    result = PlatformPack(
        platform=platform,
        directory=directory,
        post=directory / profile.post_filename,
    )

    # 이미지는 본문을 쓴 **뒤에** 붙인다 (§108) — 본문이 이미지를 전제로 쓰이면
    # 생성 실패 시 문장이 붕 뜬다.
    plan = build_images(pack, draft, directory=directory / "images")
    manifest = write_manifest(plan, article_id=article_id)

    result.post.write_text(
        render_platform_post(
            draft,
            comments,
            pack,
            profile=profile,
            article_id=article_id,
            status=status,
            confidence=confidence,
            comment_style=comment_style,
            images=plan.images,
        ),
        encoding="utf-8",
    )
    result.files.append(result.post)

    # 에디터에 **그대로 붙여넣을** 본문. front matter 를 빼고 이미지는 업로드 안내로 바꾼다.
    paste = directory / PASTE_FILENAME
    paste.write_text(
        render_paste_body(result.post.read_text(encoding="utf-8"), plan.images),
        encoding="utf-8",
    )
    result.files.append(paste)

    if manifest is not None:
        result.files.append(manifest)
        result.files.extend(plan.directory / image.file for image in plan.images)

    for name, content in _sidecars(draft, profile).items():
        path = directory / name
        path.write_text(content, encoding="utf-8")
        result.files.append(path)

    checklist = directory / "publishing-checklist.md"
    checklist.write_text(
        render_checklist(profile, pack, draft, has_images=bool(plan.images)), encoding="utf-8"
    )
    result.files.append(checklist)

    return result


def export_research(pack: ResearchPack, *, article_id: str, root: Path) -> Path:
    """검증에 쓴 자료를 그대로 남긴다 — 나중에 숫자를 되짚을 수 있어야 한다."""
    directory = root / article_id / RESEARCH_DIR
    directory.mkdir(parents=True, exist_ok=True)

    (directory / "research_pack.json").write_text(pack.to_prompt_json(), encoding="utf-8")
    (directory / "facts.json").write_text(
        json.dumps([f.model_dump(mode="json") for f in pack.facts], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (directory / "sources.json").write_text(
        json.dumps([s.model_dump(mode="json") for s in pack.sources], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return directory


def render_platform_post(
    draft: ArticleDraft,
    comments: list[Comment],
    pack: ResearchPack,
    *,
    profile: PlatformProfile,
    article_id: str,
    status: ArticleStatus = ArticleStatus.READY,
    confidence: float | None = None,
    comment_style: str = "B",
    images: list | None = None,
) -> str:
    """플랫폼용 본문. **사실은 공통이고 front matter 와 서사만 다르다.**"""
    front = _platform_front_matter(draft, pack, profile, article_id, status, confidence)
    body = merge_comments(draft, comments, comment_style)
    body = _insert_images(body, images or [])

    parts = [front, f"# {draft.title}", body]

    basis = data_basis_lines(draft, pack)
    if basis:
        parts.append("## 데이터 기준\n\n" + "\n".join(f"- {line}" for line in basis))

    sources = source_lines(pack)
    if sources:
        parts.append("## 참고자료\n\n" + "\n".join(sources))

    parts.append(disclaimer())
    return "\n\n".join(parts).strip() + "\n"


def _insert_images(body: str, images: list) -> str:
    """섹션 제목 바로 뒤에 이미지를 끼운다.

    에디터에 붙여넣을 때 사람이 그림을 올릴 자리를 알아야 한다 —
    캡션까지 함께 남긴다.
    """
    if not images:
        return body

    by_heading: dict[str, list] = {}
    for image in images:
        if image.after_heading:
            by_heading.setdefault(image.after_heading, []).append(image)

    lines: list[str] = []
    for line in body.splitlines():
        lines.append(line)
        if not line.startswith("## "):
            continue
        for image in by_heading.pop(line[3:].strip(), []):
            lines += [
                "",
                f"![{image.alt}](images/{image.file})",
                "",
                f"*{image.caption}*",
            ]

    return "\n".join(lines)


def render_paste_body(post: str, images: list) -> str:
    """에디터에 붙여넣을 본문.

    세 가지를 바꾼다.
    - **front matter 제거** — 티스토리/네이버는 YAML 을 본문 글자로 찍어버린다.
    - **이미지 상대경로 제거** — `images/01.png` 는 에디터에서 깨진다.
      그 자리에 "여기에 이것을 올려라" 를 남긴다.
    - 앞뒤 공백 정리.

    제목·태그는 본문과 다른 입력칸에 들어가므로 여기 넣지 않는다.
    """
    body = _strip_leading_title(_strip_front_matter(post))

    by_file = {image.file: image for image in images}
    lines: list[str] = []
    for line in body.splitlines():
        match = IMAGE_LINE.match(line.strip())
        if match is None:
            lines.append(line)
            continue
        image = by_file.get(Path(match.group(2)).name)
        name = Path(match.group(2)).name
        alt = image.alt if image else match.group(1)
        lines.append(f"> 📷 **{name}** 를 여기에 업로드")
        lines.append(f"> (대체 텍스트: {alt})")

    return "\n".join(lines).strip() + "\n"


def _strip_leading_title(body: str) -> str:
    """맨 앞 H1 제거. 에디터에는 **제목칸이 따로 있어** 그대로 두면 제목이 두 번 나온다."""
    stripped = body.lstrip("\n")
    if not stripped.startswith("# "):
        return body
    _, _, rest = stripped.partition("\n")
    return rest


def _strip_front_matter(post: str) -> str:
    if not post.startswith("---"):
        return post
    _, _, rest = post.partition("---\n")
    _, separator, body = rest.partition("\n---\n")
    return body if separator else post


def _upload_steps(profile: PlatformProfile, draft, *, has_images: bool) -> list[str]:  # noqa: ANN001
    """에디터마다 입력칸이 달라 순서를 적어 둔다."""
    editor = (
        "글쓰기 → 우측 상단 모드를 **마크다운**으로 바꾼다 "
        "(한 번 저장하면 기본모드로 되돌릴 수 없다)"
        if profile.platform is Platform.TISTORY
        else "글쓰기 → 본문 영역에 붙여넣는다 (서식이 깨지면 붙여넣기 후 정리)"
    )
    steps = [
        f"1. {editor}",
        f"2. `{PASTE_FILENAME}` 내용을 본문에 붙여넣는다",
    ]
    if has_images:
        steps.append("3. `📷` 로 표시된 자리마다 `images/` 의 파일을 올리고 그 줄을 지운다")
    steps += [
        f"{len(steps) + 1}. 제목: `title.txt`",
        f"{len(steps) + 2}. 태그: {', '.join(draft.keywords) if draft.keywords else '없음'}",
    ]
    if "description.txt" in profile.sidecar_files:
        steps.append(f"{len(steps) + 1}. 설명: `description.txt`")
    return steps


def render_checklist(
    profile: PlatformProfile,
    pack: ResearchPack,
    draft: ArticleDraft,
    *,
    has_images: bool = False,
) -> str:
    """§115 — 발행 전에 사람이 확인할 것. 플랫폼별 항목을 덧붙인다."""
    items = [*BASE_CHECKLIST, *profile.extra_checklist]
    if has_images:
        items = [*items, *IMAGE_CHECKLIST]
    lines = [
        f"# Publishing Checklist — {profile.label}",
        "",
        f"주제: {pack.topic.title}",
        f"데이터 기준: {seoul_time(pack.data_as_of)} (KST)",
        "",
        "## 올리는 순서",
        "",
        *_upload_steps(profile, draft, has_images=has_images),
        "",
        "## 확인",
        "",
        *[f"- [ ] {item}" for item in items],
        "- [ ] 게시",
    ]

    if pack.unknowns:
        lines += ["", "## 확인이 필요하다고 표시된 항목"]
        lines += [f"- {u.text}" for u in pack.unknowns]

    return "\n".join(lines) + "\n"


def _platform_front_matter(
    draft: ArticleDraft,
    pack: ResearchPack,
    profile: PlatformProfile,
    article_id: str,
    status: ArticleStatus,
    confidence: float | None,
) -> str:
    data: dict = {
        "platform": profile.platform.value.lower(),
        "article_id": article_id,
        "title": draft.title,
        "category": MARKET_CATEGORY.get(pack.asset.market, pack.asset.market.value),
        "symbols": [pack.asset.symbol],
    }
    # 티스토리는 검색 유입이 중심이라 description/keywords 를 함께 싣는다 (§124).
    if "description.txt" in profile.sidecar_files:
        data["description"] = draft.summary
        data["keywords"] = draft.keywords

    data["generated_at"] = seoul_time(pack.data_as_of)
    data["data_as_of"] = seoul_time(pack.current_market.as_of or pack.data_as_of)
    data["status"] = status.value
    if confidence is not None:
        data["confidence"] = round(confidence, 2)

    dumped = yaml.safe_dump(data, allow_unicode=True, sort_keys=False).strip()
    return f"---\n{dumped}\n---"


def _sidecars(draft: ArticleDraft, profile: PlatformProfile) -> dict[str, str]:
    """에디터의 다른 입력칸에 들어가는 값들."""
    contents = {
        "title.txt": draft.title,
        "tags.txt": "\n".join(draft.keywords),
        "description.txt": draft.summary,
    }
    return {name: contents[name] + "\n" for name in profile.sidecar_files if name in contents}
