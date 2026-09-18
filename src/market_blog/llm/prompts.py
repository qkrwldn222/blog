"""프롬프트 로딩.

프롬프트는 `prompts/*.md` 에 두고 코드에 긴 문자열을 박지 않는다.
편집 이력이 남고, 프롬프트만 고쳐서 결과를 비교할 수 있다.

system 프롬프트는 요청마다 바뀌지 않으므로 캐시 대상이다 — 페르소나/스타일 설정을
덧붙일 때도 **호출마다 달라지는 값(시각, ID)을 넣지 않는다.**
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from market_blog.config import AppConfig, get_config, project_path

PROMPT_DIR = project_path("prompts")


@lru_cache(maxsize=16)
def load_prompt(name: str, prompt_dir: Path | None = None) -> str:
    path = (prompt_dir or PROMPT_DIR) / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"프롬프트 파일이 없다: {path}")
    return path.read_text(encoding="utf-8").strip()


def persona_block(config: AppConfig | None = None) -> str:
    """`config/writing.yaml` 의 페르소나를 프롬프트 조각으로 만든다."""
    cfg = config or get_config()
    persona = cfg.get("writing.persona") or {}
    tone = persona.get("tone") or {}
    prefs = persona.get("preferences") or {}
    phrases = (persona.get("phrases") or {}).get("allowed") or []
    style_name = cfg.get("writing.writing.commentary_style", "balanced")
    style = (cfg.get("writing.writing.styles") or {}).get(style_name, {})

    lines = [
        "## 이 블로그의 문체 설정",
        "",
        f"- 스타일: {style_name}",
        f"- 의견 강도: {style.get('opinion_strength', 0.45)} (0=사실만, 1=강한 주장)",
        f"- 구어체 정도: {style.get('casualness', 0.35)}",
        f"- 기술적 깊이: {tone.get('technical_depth', 0.6)}",
    ]
    if prefs.get("explain_jargon"):
        lines.append("- 전문용어는 처음 나올 때 한 줄로 풀어 쓴다.")
    if prefs.get("use_short_paragraphs"):
        lines.append("- 문단은 짧게 나눈다.")
    if prefs.get("avoid_hype"):
        lines.append("- 과장 표현을 쓰지 않는다.")
    if phrases:
        lines += ["", "선호 표현: " + " / ".join(phrases)]
    return "\n".join(lines)


def banned_block(config: AppConfig | None = None) -> str:
    """금지 표현 목록을 프롬프트에 싣는다."""
    cfg = config or get_config()
    banned = cfg.get("writing.banned") or {}
    phrases = banned.get("phrases") or []
    fabricated = banned.get("fabricated_experience_patterns") or []
    lines = ["## 금지 표현", ""]
    if phrases:
        lines.append("다음 표현을 쓰지 않는다: " + ", ".join(f'"{p}"' for p in phrases))
    if fabricated:
        lines.append(
            "다음처럼 실제 투자 경험을 지어내지 않는다: " + ", ".join(f'"{p}"' for p in fabricated)
        )
    return "\n".join(lines)


def commentary_rules(config: AppConfig | None = None) -> str:
    """코멘트 개수/종류 제약을 프롬프트에 싣는다."""
    cfg = config or get_config()
    commentary = cfg.get("writing.commentary") or {}
    density = commentary.get("density") or {}
    allowed = commentary.get("allowed_types") or []
    minimum = commentary.get("min_confidence", 0.5)
    return "\n".join(
        [
            "## 이번 글의 제약",
            "",
            f"- 코멘트 개수: {density.get('min', 2)}~{density.get('max', 5)}개",
            f"- 사용 가능한 종류: {', '.join(allowed)}",
            f"- confidence {minimum} 미만인 코멘트는 아예 만들지 않는다.",
        ]
    )


def writer_system(config: AppConfig | None = None) -> str:
    """Core Writer 의 system 프롬프트 (캐시 대상 — 요청마다 동일해야 한다)."""
    cfg = config or get_config()
    return "\n\n".join([load_prompt("writer"), persona_block(cfg), banned_block(cfg)])


def commentary_system(config: AppConfig | None = None) -> str:
    cfg = config or get_config()
    return "\n\n".join(
        [load_prompt("commentary"), persona_block(cfg), banned_block(cfg), commentary_rules(cfg)]
    )
