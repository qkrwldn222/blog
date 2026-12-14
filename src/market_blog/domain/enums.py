"""도메인 열거형. 설계서(BLOG_PROJECT.md)의 타입 목록을 그대로 따른다."""

from __future__ import annotations

from enum import StrEnum


class Market(StrEnum):
    KOREA = "KOREA"
    US = "US"
    CRYPTO = "CRYPTO"
    GLOBAL = "GLOBAL"


class AssetType(StrEnum):
    STOCK = "STOCK"
    ETF = "ETF"
    INDEX = "INDEX"
    CRYPTO = "CRYPTO"
    FX = "FX"
    RATE = "RATE"
    MACRO = "MACRO"


class EventType(StrEnum):
    EARNINGS = "EARNINGS"
    DISCLOSURE = "DISCLOSURE"
    GUIDANCE = "GUIDANCE"
    DIVIDEND = "DIVIDEND"
    BUYBACK = "BUYBACK"
    CAPITAL_RAISE = "CAPITAL_RAISE"
    MNA = "MNA"
    CONTRACT = "CONTRACT"
    PRODUCT = "PRODUCT"
    LEGAL = "LEGAL"
    REGULATION = "REGULATION"
    MACRO = "MACRO"
    PRICE_MOVE = "PRICE_MOVE"
    VOLUME_SPIKE = "VOLUME_SPIKE"
    TOKEN_UNLOCK = "TOKEN_UNLOCK"
    NETWORK_UPGRADE = "NETWORK_UPGRADE"
    ETF = "ETF"
    OTHER = "OTHER"


class ArticleType(StrEnum):
    DAILY_MARKET = "DAILY_MARKET"
    EVENT = "EVENT"
    EARNINGS = "EARNINGS"
    COMPANY_UPDATE = "COMPANY_UPDATE"
    DEEP_DIVE = "DEEP_DIVE"
    CRYPTO_UPDATE = "CRYPTO_UPDATE"
    MACRO = "MACRO"
    WEEKLY_SCHEDULE = "WEEKLY_SCHEDULE"
    EDUCATION = "EDUCATION"
    WHAT_CHANGED = "WHAT_CHANGED"


class ArticleStatus(StrEnum):
    DISCOVERED = "DISCOVERED"
    RESEARCHING = "RESEARCHING"
    DRAFT = "DRAFT"
    REVIEW = "REVIEW"
    # 사람이 봐야 하는 글. **자동으로 건너뛰지 않는다** (설계서 §123).
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    READY = "READY"
    REJECTED = "REJECTED"
    PUBLISHED = "PUBLISHED"


class SourceKind(StrEnum):
    """이 출처가 무엇인가.

    뉴스는 **주장**이고 공시·시세는 **관측**이다. 섞어서 보관하면
    "이 수치가 어디서 왔나" 를 되짚을 때 구분이 안 된다.
    """

    NEWS = "NEWS"
    FILING = "FILING"
    FINANCIAL = "FINANCIAL"
    MARKET = "MARKET"
    MACRO = "MACRO"
    OTHER = "OTHER"


class Platform(StrEnum):
    """발행 플랫폼 (설계서 §103·§118).

    사실은 공유하고 서사만 분리한다 — 같은 Article 에서 플랫폼별 본문이 나온다.
    """

    NAVER = "NAVER"
    TISTORY = "TISTORY"


class SourceTier(StrEnum):
    """S 가 가장 신뢰도 높음. 비교는 `rank` 로 한다 (문자열 대소 비교 금지)."""

    S = "S"
    A = "A"
    B = "B"
    C = "C"
    D = "D"

    @property
    def rank(self) -> int:
        """작을수록 신뢰도가 높다. S=0 … D=4."""
        return _TIER_RANK[self]

    def at_least(self, other: SourceTier) -> bool:
        return self.rank <= other.rank


_TIER_RANK: dict[SourceTier, int] = {
    SourceTier.S: 0,
    SourceTier.A: 1,
    SourceTier.B: 2,
    SourceTier.C: 3,
    SourceTier.D: 4,
}


class RejectReason(StrEnum):
    """데이터가 부족하면 글을 억지로 만들지 않고 이 사유로 rejected 처리한다."""

    NO_PRIMARY_SOURCE = "NO_PRIMARY_SOURCE"
    STALE_PRICE = "STALE_PRICE"
    NOT_ENOUGH_SOURCES = "NOT_ENOUGH_SOURCES"
    FACT_CONFLICT = "FACT_CONFLICT"
    DUPLICATE_TOPIC = "DUPLICATE_TOPIC"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    UNSOURCED_NUMBER = "UNSOURCED_NUMBER"


class CommentaryType(StrEnum):
    KEY_POINT = "KEY_POINT"
    WHY_IT_MATTERS = "WHY_IT_MATTERS"
    CAUTION = "CAUTION"
    CONTRAST = "CONTRAST"
    WHAT_TO_WATCH = "WHAT_TO_WATCH"
    SCENARIO = "SCENARIO"
    ONE_LINE_TAKE = "ONE_LINE_TAKE"
