"""수동 작성 모드 — API 비용 없이 파이프라인을 쓴다.

    market-blog draft NVDA        →  프롬프트와 Research Pack 을 파일로 뽑는다
    (사람 또는 Claude Code 가 글을 쓴다)
    market-blog apply <파일>       →  검증하고 저장한다

LLM 호출만 사람이 대신할 뿐, **검증은 하나도 건너뛰지 않는다.**
스키마 검증 → Reviewer → Fact Checker → 저장이 자동 모드와 동일하게 돈다.

용도:
- API 크레딧 없이 시작할 때
- 첫 글의 품질을 눈으로 확인하고 프롬프트를 조정할 때
- 특정 글만 사람이 직접 쓰고 싶을 때
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from market_blog.config import AppConfig, get_config, project_path
from market_blog.domain.enums import Platform
from market_blog.llm.prompts import writer_system
from market_blog.llm.schemas import ArticleDraft, Comment, CommentarySet
from market_blog.research.research_pack import ResearchPack
from market_blog.writing.allowed_sheet import render_allowed_sheet
from market_blog.writing.fact_checker import FactChecker, FactCheckReport
from market_blog.writing.platforms import central_question, profile_for, sections_for
from market_blog.writing.publisher import (
    PlatformPublishResult,
    PublishResult,
    publish,
    publish_platform_packs,
)
from market_blog.writing.reviewer import Reviewer, Violation
from market_blog.writing.writer import _writer_user_prompt

DRAFT_FILENAME = "draft.json"
ALLOWED_FILENAME = "allowed.md"
COMMENTS_FILENAME = "comments.json"
PACK_FILENAME = "pack.json"
PROMPT_FILENAME = "prompt.md"
SCHEMA_FILENAME = "schema.json"


@dataclass
class PlatformDraft:
    """한 플랫폼의 작성 자리. 프롬프트가 다르고 초안도 따로 쓴다."""

    platform: Platform
    directory: Path
    prompt: Path
    draft_target: Path


@dataclass
class DraftBundle:
    """수동 작성에 필요한 파일 묶음.

    팩·허용 수치표·스키마는 **플랫폼이 공유한다** — 사실은 하나다 (§117).
    프롬프트와 초안만 플랫폼별로 갈라진다.
    """

    directory: Path
    prompt: Path
    pack: Path
    schema: Path
    allowed: Path
    draft_target: Path
    platforms: dict[Platform, PlatformDraft] = field(default_factory=dict)


@dataclass
class ApplyResult:
    draft: ArticleDraft | None = None
    report: FactCheckReport | None = None
    published: PublishResult | None = None
    violations: list[Violation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    dry_run: bool = False

    @property
    def ok(self) -> bool:
        """검증을 모두 통과했는가. dry-run 은 저장하지 않으므로 리포트로 판정한다."""
        if self.errors or self.violations:
            return False
        if self.published is not None:
            return self.published.is_ready
        return self.report is not None and self.report.passed


def export_draft_bundle(
    pack: ResearchPack,
    *,
    config: AppConfig | None = None,
    output_root: Path | None = None,
    platforms: Sequence[Platform] = (),
) -> DraftBundle:
    """글을 쓰는 데 필요한 모든 것을 한 폴더에 뽑는다.

    `platforms` 를 주면 플랫폼별 프롬프트를 함께 만든다 (§117·§128).
    **같은 팩에서 서사만 다르게** 쓰기 위한 것이지 사실을 바꾸기 위한 것이 아니다.
    """
    cfg = config or get_config()
    root = output_root or project_path(str(cfg.get("app.app.output_dir", "output")))

    date = pack.data_as_of.strftime("%Y-%m-%d")
    name = f"{date}_{pack.asset.symbol.lower()}_{pack.topic.article_type.value.lower()}"
    directory = root / "manual" / name
    directory.mkdir(parents=True, exist_ok=True)

    bundle = DraftBundle(
        directory=directory,
        prompt=directory / PROMPT_FILENAME,
        pack=directory / PACK_FILENAME,
        schema=directory / SCHEMA_FILENAME,
        allowed=directory / ALLOWED_FILENAME,
        draft_target=directory / DRAFT_FILENAME,
    )

    bundle.pack.write_text(pack.to_prompt_json(), encoding="utf-8")
    bundle.schema.write_text(
        json.dumps(
            {
                "draft.json": ArticleDraft.model_json_schema(),
                "comments.json": CommentarySet.model_json_schema(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    # 팩의 어떤 숫자를 써도 되는지 한 장으로 — 검증기와 같은 함수에서 뽑는다.
    bundle.allowed.write_text(render_allowed_sheet(pack), encoding="utf-8")
    bundle.prompt.write_text(_render_prompt(pack, cfg, bundle), encoding="utf-8")

    for platform in platforms:
        entry = _platform_draft(directory, platform)
        entry.directory.mkdir(parents=True, exist_ok=True)
        entry.prompt.write_text(
            _render_platform_prompt(pack, cfg, bundle, entry), encoding="utf-8"
        )
        bundle.platforms[platform] = entry

    return bundle


def _platform_draft(directory: Path, platform: Platform) -> PlatformDraft:
    sub = directory / platform.value.lower()
    return PlatformDraft(
        platform=platform,
        directory=sub,
        prompt=sub / PROMPT_FILENAME,
        draft_target=sub / DRAFT_FILENAME,
    )


def apply_draft(
    session,  # noqa: ANN001
    draft_path: Path,
    *,
    config: AppConfig | None = None,
    output_root: Path | None = None,
    dry_run: bool = False,
) -> ApplyResult:
    """사람이 쓴 초안을 자동 모드와 똑같이 검증하고 저장한다.

    `dry_run` 이면 **검증만 하고 아무것도 남기지 않는다** — 파일도, DB 행도.
    반려 사유를 보고 고치는 동안 `rejected/` 가 실패한 초안으로 차는 것을 막는다.
    """
    from pydantic import ValidationError

    cfg = config or get_config()
    result = ApplyResult(dry_run=dry_run)

    pack_path = _find_pack(draft_path)
    if pack_path is None:
        result.errors.append(
            f"{PACK_FILENAME} 을 찾을 수 없다 — `market-blog draft` 로 만든 폴더에 둔다"
        )
        return result

    try:
        pack = ResearchPack.model_validate_json(pack_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        result.errors.append(f"pack.json 을 읽을 수 없다: {exc}")
        return result

    try:
        draft = ArticleDraft.model_validate_json(draft_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        # 스키마가 틀리면 여기서 걸린다 — 자동 모드의 구조화 출력과 같은 관문이다.
        result.errors.append(f"초안이 스키마와 맞지 않는다:\n{exc}")
        return result
    except json.JSONDecodeError as exc:
        result.errors.append(f"JSON 형식 오류: {exc}")
        return result

    result.draft = draft

    reviewer = Reviewer(cfg)
    result.violations = reviewer.review_draft(
        draft, pack.fact_ids(), allowed_hooks=[h.kind for h in pack.title_hooks]
    )
    if result.violations:
        return result

    result.report = FactChecker(cfg).check(draft, pack)
    if dry_run:
        return result

    result.published = publish(
        session, draft, [], pack, result.report, config=cfg, output_root=output_root
    )
    return result


def _render_prompt(pack: ResearchPack, config: AppConfig, bundle: DraftBundle) -> str:
    """사람이 그대로 읽고 쓸 수 있는 형태로 프롬프트를 합친다."""
    return "\n".join(
        [
            f"# 수동 작성: {pack.topic.title}",
            "",
            "아래 규칙과 자료만으로 글을 쓴 뒤, 결과를 **JSON 으로**",
            f"`{bundle.draft_target.name}` 에 저장한다.",
            "",
            f"스키마: `{bundle.schema.name}` / 원본 자료: `{bundle.pack.name}`",
            "",
            f"**먼저 `{bundle.allowed.name}` 를 읽는다** — 쓸 수 있는 숫자가 정리돼 있다.",
            "거기 없는 수치를 쓰면 반려된다.",
            "",
            "저장 후 검증:",
            "",
            "```bash",
            f"market-blog apply {bundle.draft_target}",
            "```",
            "",
            "검증은 자동 모드와 동일하다 — 팩에 없는 숫자를 쓰면 거부된다.",
            "",
            "---",
            "",
            "## 작성 규칙",
            "",
            writer_system(config),
            "",
            "---",
            "",
            _writer_user_prompt(pack),
        ]
    )


def _render_platform_prompt(
    pack: ResearchPack,
    config: AppConfig,
    bundle: DraftBundle,
    entry: PlatformDraft,
) -> str:
    """플랫폼용 작성 지시.

    **사실은 그대로 두고 서사만 바꾼다** (§117). 그래서 여기서 더하는 것은
    중심 질문·문체·섹션 구성뿐이고, 쓸 수 있는 수치는 공통 `allowed.md` 다.
    """
    profile = profile_for(entry.platform)
    article_type = pack.topic.article_type
    sections = sections_for(profile, article_type)

    return "\n".join(
        [
            f"# {profile.label}용 작성: {pack.topic.title}",
            "",
            f"결과를 `{entry.draft_target.name}` 에 JSON 으로 저장한다.",
            "",
            "## 이 글의 중심 질문",
            "",
            f"> {central_question(profile, article_type)}",
            "",
            "같은 자료라도 플랫폼마다 독자가 알고 싶은 것이 다르다.",
            "**다른 플랫폼 글을 그대로 옮기지 않는다** — 사실은 같아도 도입부·문단 순서·",
            "총평은 달라야 한다. 유사도를 낮추려고 **사실을 바꾸지는 않는다**.",
            "",
            f"## 문체 — {profile.tone}",
            "",
            *[f"- {rule}" for rule in profile.writing_rules],
            "",
            "## 권장 섹션",
            "",
            *[f"{index}. {name}" for index, name in enumerate(sections, start=1)],
            "",
            "재료가 없는 섹션은 넣지 않는다. 억지로 채우지 않는다.",
            "",
            "## 쓸 수 있는 수치",
            "",
            f"`../{bundle.allowed.name}` 을 먼저 읽는다. 거기 없는 수치를 쓰면 반려된다.",
            "",
            "## 해석 — 이게 글의 값어치를 만든다 (§81~92)",
            "",
            f"본문과 함께 `{COMMENTS_FILENAME}` 에 코멘트 2~5개를 쓴다.",
            "**수치 나열만 있으면 읽을 이유가 없다.** 데이터에서 무엇이 읽히는지 말한다.",
            "",
            "| type | 무엇을 쓰나 |",
            "|---|---|",
            "| `KEY_POINT` | 이 데이터에서 가장 중요한 한 가지 |",
            "| `WHY_IT_MATTERS` | 그 숫자가 왜 의미가 있나 |",
            "| `CONTRAST` | 통념과 다른 지점, 지표 간 엇갈림 |",
            "| `CAUTION` | 표본이 적거나 해석이 갈릴 수 있는 부분 |",
            "| `SCENARIO` | 경우를 나눈다 — **한 방향으로 단정하지 않는다** |",
            "| `WHAT_TO_WATCH` | 다음에 확인할 것 |",
            "| `ONE_LINE_TAKE` | 한 줄 총평 |",
            "",
            "규칙:",
            "",
            "- 코멘트마다 **`fact_ids` 를 최소 1개** 단다. 근거 없는 해석은 버려진다.",
            "- `after_heading` 은 본문 섹션 제목과 **정확히** 같아야 한다.",
            "- `confidence` 0.50 미만이면 출력되지 않는다.",
            "- 추론은 해도 되지만 **가격 예측·매매 권유는 안 된다.**",
            "  - 허용: \"이 조합은 X 로 읽힌다\", \"A 라면 B 를 의심해볼 만하다\"",
            "  - 금지: \"오를 것이다\", \"지금 사야 한다\", \"목표가\"",
            "- 보유·매매 경험을 **지어내지 않는다.**",
            "",
            "저장 후 검증:",
            "",
            "```bash",
            f"market-blog apply --dry-run {entry.draft_target}",
            "```",
            "",
            "---",
            "",
            "## 공통 작성 규칙",
            "",
            writer_system(config),
            "",
            "---",
            "",
            _writer_user_prompt(pack),
        ]
    )


def _find_pack(draft_path: Path) -> Path | None:
    """팩은 초안 옆 또는 **한 단계 위**에 있다.

    플랫폼별 초안은 `naver/draft.json` 처럼 하위 폴더에 있고 팩은 공유한다 (§117).
    """
    for candidate in (draft_path.parent / PACK_FILENAME, draft_path.parent.parent / PACK_FILENAME):
        if candidate.exists():
            return candidate
    return None


@dataclass
class BundleResult:
    """번들 하나(= Article 하나)의 검증/발행 결과."""

    pack: ResearchPack | None = None
    drafts: dict[Platform, ArticleDraft] = field(default_factory=dict)
    reports: dict[Platform, FactCheckReport] = field(default_factory=dict)
    comments: dict[Platform, list[Comment]] = field(default_factory=dict)
    # 규칙에 걸려 버린 코멘트. **본문은 재생성하지 않는다** (§95).
    dropped_comments: dict[Platform, list[str]] = field(default_factory=dict)
    violations: dict[Platform, list[Violation]] = field(default_factory=dict)
    published: PlatformPublishResult | None = None
    errors: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        if self.errors or any(self.violations.values()) or not self.reports:
            return False
        if self.published is not None:
            return self.published.is_ready
        return all(report.passed for report in self.reports.values())

    def problems(self) -> list[str]:
        lines = list(self.errors)
        for platform, items in self.violations.items():
            lines += [f"[{platform.value}] {v}" for v in items]
        for platform, report in self.reports.items():
            lines += [f"[{platform.value}] {problem}" for problem in report.problems()]
        return lines


def apply_bundle(
    session,  # noqa: ANN001
    directory: Path,
    *,
    config: AppConfig | None = None,
    output_root: Path | None = None,
    dry_run: bool = False,
    platforms: Sequence[Platform] | None = None,
) -> BundleResult:
    """번들 폴더의 플랫폼 초안을 한 번에 검증하고 **Article 하나로** 발행한다.

    플랫폼별로 따로 `apply` 하면 Article 이 두 개 생긴다 — 같은 사건이 두 번
    다뤄진 것으로 기록돼 Narrative Memory 와 중복 판정이 어긋난다.
    """
    from pydantic import ValidationError

    cfg = config or get_config()
    result = BundleResult(dry_run=dry_run)

    pack_path = directory / PACK_FILENAME
    if not pack_path.exists():
        result.errors.append(f"{pack_path} 이 없다 — `market-blog draft` 로 만든 폴더를 지정한다")
        return result

    try:
        result.pack = ResearchPack.model_validate_json(pack_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        result.errors.append(f"pack.json 을 읽을 수 없다: {exc}")
        return result

    wanted = list(platforms) if platforms else list(Platform)
    reviewer = Reviewer(cfg)
    checker = FactChecker(cfg)

    for platform in wanted:
        path = directory / platform.value.lower() / DRAFT_FILENAME
        if not path.exists():
            continue
        try:
            draft = ArticleDraft.model_validate_json(path.read_text(encoding="utf-8"))
        except (ValidationError, json.JSONDecodeError) as exc:
            result.errors.append(f"[{platform.value}] 초안을 읽을 수 없다: {exc}")
            continue

        result.drafts[platform] = draft
        violations = reviewer.review_draft(
            draft,
            result.pack.fact_ids(),
            allowed_hooks=[h.kind for h in result.pack.title_hooks],
        )
        if violations:
            result.violations[platform] = violations
            continue

        comments, dropped = _load_comments(
            directory / platform.value.lower(), draft, result.pack, reviewer
        )
        result.comments[platform] = comments
        if dropped:
            result.dropped_comments[platform] = dropped

        result.reports[platform] = checker.check(draft, result.pack, comments)

    if not result.drafts:
        result.errors.append(
            f"{directory} 에 플랫폼 초안이 없다 — naver/draft.json 또는 tistory/draft.json"
        )
        return result

    # 규칙 위반이 하나라도 있으면 **파일을 만들지 않는다** (자동 모드와 같다).
    if any(result.violations.values()) or dry_run:
        return result

    result.published = publish_platform_packs(
        session,
        result.pack,
        result.drafts,
        result.reports,
        comments=result.comments,
        config=cfg,
        output_root=output_root,
    )
    return result


def _load_comments(
    directory: Path,
    draft: ArticleDraft,
    pack: ResearchPack,
    reviewer: Reviewer,
) -> tuple[list[Comment], list[str]]:
    """플랫폼 폴더의 `comments.json` 을 읽고 검증한다.

    **코멘트가 걸리면 그 코멘트만 버린다. 본문은 그대로 둔다** (§95).
    코멘트 하나 때문에 통과한 본문을 날리는 것은 손해다.
    """
    from pydantic import ValidationError

    path = directory / COMMENTS_FILENAME
    if not path.exists():
        return [], []

    try:
        parsed = CommentarySet.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, json.JSONDecodeError) as exc:
        return [], [f"{COMMENTS_FILENAME} 을 읽을 수 없다: {exc}"]

    # **fact_id 가 아니라 evidence_id 다** (§94).
    # 시세 기반 글은 Fact 가 없어 fact_ids 만 받으면 전부 버려진다.
    result = reviewer.review_comments(parsed.comments, draft, pack.evidence_ids())
    dropped = [f"{comment.type.value}: {violation}" for comment, violation in result.rejected]
    return result.accepted, dropped
