"""텍스트 유사도.

중복 판정에 쓴다. 기본 구현은 외부 의존성이 없는 **문자 n-gram Jaccard** 다.

왜 단어 토큰이 아니라 문자 n-gram 인가:
한국어는 조사·어미가 붙어 "엔비디아가"와 "엔비디아는"이 다른 토큰이 된다.
문자 2-gram 을 쓰면 이런 변형에도 유사도가 유지된다.

임베딩을 쓰고 싶으면 `TextSimilarity` 를 구현해 갈아끼운다.
설계서는 임베딩을 권장하지만, 외부 API 없이도 파이프라인이 돌아야 하므로 기본값은 어휘 기반이다.
"""

from __future__ import annotations

import re
from typing import Protocol

# 유사도에 기여하지 않는 흔한 수식어. 제목 앞뒤에 붙어 유사도를 부풀린다.
STOPWORDS = frozenset(
    {
        "정리",
        "요약",
        "관련",
        "오늘",
        "이번",
        "최근",
        "주요",
        "the",
        "a",
        "an",
        "of",
        "for",
        "and",
    }
)

NGRAM_SIZE = 2


class TextSimilarity(Protocol):
    """0.0(무관) ~ 1.0(동일)."""

    def score(self, left: str, right: str) -> float: ...


def normalize(text: str) -> str:
    """대소문자·구두점·불용어를 제거해 비교 가능한 형태로 만든다."""
    lowered = text.lower()
    cleaned = re.sub(r"[^0-9a-z가-힣\s]", " ", lowered)
    words = [w for w in cleaned.split() if w not in STOPWORDS]
    return " ".join(words)


def char_ngrams(text: str, size: int = NGRAM_SIZE) -> set[str]:
    compact = normalize(text).replace(" ", "")
    if len(compact) < size:
        return {compact} if compact else set()
    return {compact[i : i + size] for i in range(len(compact) - size + 1)}


class LexicalSimilarity:
    """문자 n-gram Jaccard. 결정적이고 빠르며 외부 의존성이 없다."""

    def __init__(self, ngram_size: int = NGRAM_SIZE) -> None:
        self.ngram_size = ngram_size

    def score(self, left: str, right: str) -> float:
        a = char_ngrams(left, self.ngram_size)
        b = char_ngrams(right, self.ngram_size)
        if not a or not b:
            return 0.0
        intersection = len(a & b)
        union = len(a | b)
        return intersection / union if union else 0.0


DEFAULT_SIMILARITY: TextSimilarity = LexicalSimilarity()
