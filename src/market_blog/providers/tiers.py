"""매체별 Source Tier 해석.

뉴스는 **Provider 기본 등급을 쓰면 안 된다.** 같은 Provider 를 통해 와도
Reuters 기사와 개인 블로그 글의 신뢰도는 다르다. 등급은 기사마다 매긴다.

매핑은 `config/sources.yaml` 의 `source_tiers` 에 있다:

    S: ["sec.gov", "opendart.fss.or.kr", ...]
    A: ["reuters.com", "bloomberg.com"]
    ...

**좁은 패턴이 먼저 이기게 둔다.** 목록 순서(S→A→B→C→D)대로 보면
`ir.` 같은 짧은 패턴이 엉뚱한 URL 을 Tier S 로 올릴 수 있으므로,
같은 등급 안에서는 **긴 패턴을 먼저** 본다.
"""

from __future__ import annotations

from market_blog.config import AppConfig, get_config
from market_blog.domain.enums import SourceTier

# 매체를 알 수 없는 뉴스의 기본 등급. C 단독으로는 중요 수치를 못 쓴다(§품질 게이트).
DEFAULT_NEWS_TIER = SourceTier.C


def source_tier_for(
    url: str | None = None,
    publisher: str | None = None,
    *,
    config: AppConfig | None = None,
    default: SourceTier = DEFAULT_NEWS_TIER,
) -> SourceTier:
    """URL·매체명으로 Tier 를 정한다. 모르면 기본값(C) — 올려잡지 않는다."""
    cfg = config or get_config()
    mapping = cfg.get("sources.source_tiers", {}) or {}

    haystack = " ".join(part.lower() for part in (url, publisher) if part)
    if not haystack:
        return default

    best: tuple[int, SourceTier] | None = None
    for name, patterns in mapping.items():
        tier = _as_tier(name)
        if tier is None:
            continue
        for pattern in patterns or []:
            text = str(pattern).lower()
            # 자리표시자는 실제 매체명이 아니다.
            if not text or text in ("default_news", "unknown"):
                continue
            if text in haystack and (best is None or len(text) > best[0]):
                best = (len(text), tier)

    return best[1] if best else default


def _as_tier(name: str) -> SourceTier | None:
    try:
        return SourceTier(str(name).upper())
    except ValueError:
        return None
