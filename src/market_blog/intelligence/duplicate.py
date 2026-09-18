"""Duplicate Detection (설계서 §37) + Narrative Memory (§11).

두 단계로 판정한다.

1. Exact/Keyword — 같은 자산 + 같은 사건유형 + 같은 날짜면 같은 주제다.
2. Semantic     — 제목/요약 유사도.

판정 결과는 네 가지다.

    SKIP       이미 충분히 다뤘다
    UPDATE     같은 주제지만 새 정보가 있다 → WHAT_CHANGED 로 쓴다
    FOLLOW_UP  이어지는 이야기
    NEW        새 주제

여기서 UPDATE 가 나오는 것이 이 프로젝트의 핵심이다.
"또 같은 뉴스"가 아니라 "지난번 이후 무엇이 달라졌나"로 글을 바꾸는 지점이다.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from market_blog.config import AppConfig, get_config
from market_blog.domain.article import Article
from market_blog.intelligence.similarity import DEFAULT_SIMILARITY, TextSimilarity


class DuplicateDecision(StrEnum):
    NEW = "NEW"
    UPDATE = "UPDATE"
    FOLLOW_UP = "FOLLOW_UP"
    SKIP = "SKIP"


@dataclass(frozen=True)
class DuplicateVerdict:
    decision: DuplicateDecision
    similarity: float
    matched_article_id: str | None = None
    matched_title: str | None = None
    reason: str = ""

    @property
    def is_blocking(self) -> bool:
        return self.decision is DuplicateDecision.SKIP

    @property
    def needs_previous_context(self) -> bool:
        """UPDATE/FOLLOW_UP 은 이전 글 내용을 Research Pack 에 실어야 한다."""
        return self.decision in (DuplicateDecision.UPDATE, DuplicateDecision.FOLLOW_UP)


@dataclass(frozen=True)
class Thresholds:
    skip: float = 0.90
    update: float = 0.75

    @classmethod
    def from_config(cls, config: AppConfig | None = None) -> Thresholds:
        cfg = config or get_config()
        duplicate = cfg.get("scoring.duplicate") or {}
        return cls(
            skip=float(duplicate.get("semantic_skip_threshold", 0.90)),
            update=float(duplicate.get("update_threshold", 0.75)),
        )


class DuplicateDetector:
    def __init__(
        self,
        similarity: TextSimilarity | None = None,
        thresholds: Thresholds | None = None,
        config: AppConfig | None = None,
    ) -> None:
        self.similarity = similarity or DEFAULT_SIMILARITY
        self.thresholds = thresholds or Thresholds.from_config(config)

    def check(
        self,
        title: str,
        previous: list[Article],
        *,
        event_key: str | None = None,
    ) -> DuplicateVerdict:
        """새 주제를 이전 글들과 비교한다. `previous` 는 최신순이라고 가정하지 않는다."""
        if not previous:
            return DuplicateVerdict(DuplicateDecision.NEW, 0.0, reason="이전 글 없음")

        # 1단계 — 같은 사건을 이미 다뤘는가 (제목 유사도와 무관하게 확정)
        if event_key:
            for article in previous:
                if article.topic_id == event_key:
                    return DuplicateVerdict(
                        DuplicateDecision.SKIP,
                        1.0,
                        article.id,
                        article.title,
                        reason="같은 사건을 이미 다뤘다",
                    )

        # 2단계 — 의미 유사도
        best, score = self._most_similar(title, previous)
        return self._verdict(best, score)

    def _most_similar(self, title: str, previous: list[Article]) -> tuple[Article, float]:
        scored = [
            (article, self.similarity.score(title, _comparable_text(article)))
            for article in previous
        ]
        return max(scored, key=lambda pair: pair[1])

    def _verdict(self, article: Article, score: float) -> DuplicateVerdict:
        if score >= self.thresholds.skip:
            return DuplicateVerdict(
                DuplicateDecision.SKIP,
                score,
                article.id,
                article.title,
                reason=f"유사도 {score:.2f} ≥ {self.thresholds.skip}",
            )
        if score >= self.thresholds.update:
            return DuplicateVerdict(
                DuplicateDecision.UPDATE,
                score,
                article.id,
                article.title,
                reason=f"유사도 {score:.2f} — 지난 글 이후 변화로 쓴다",
            )
        if score >= self.thresholds.update * 0.6:
            return DuplicateVerdict(
                DuplicateDecision.FOLLOW_UP,
                score,
                article.id,
                article.title,
                reason=f"유사도 {score:.2f} — 이어지는 이야기",
            )
        return DuplicateVerdict(DuplicateDecision.NEW, score, reason="충분히 다른 주제")


def _comparable_text(article: Article) -> str:
    """제목만으로는 짧아 판정이 흔들린다. 요약이 있으면 함께 본다."""
    return f"{article.title} {article.summary or ''}".strip()
