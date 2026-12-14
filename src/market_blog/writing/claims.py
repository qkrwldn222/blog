"""문장에서 검증 대상 수치를 뽑아낸다 (설계서 §36).

핵심은 **무엇을 검증 대상으로 볼 것인가**다.

    "달라진 4가지"        → 검증 대상 아님 (개수)
    "2026년 2분기"        → 기간 라벨 (별도 검증)
    "매출 5.9% 증가"      → 검증 대상 (비율)
    "46,700억 원"         → 검증 대상 (금액)

모든 숫자를 검증 대상으로 잡으면 연도·개수까지 걸려 글이 나오지 못하고,
느슨하게 잡으면 지어낸 수치가 통과한다. 그 경계를 여기서 정한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

# 한국어 수 단위
UNIT_MULTIPLIER = {
    "조": 1_000_000_000_000,
    "억": 100_000_000,
    "만": 10_000,
}

# 숫자 뒤에 오면 "개수"로 보고 검증 대상에서 뺀다.
COUNTER_SUFFIXES = ("가지", "개", "곳", "명", "번", "차례", "건", "번째", "위")

# 기간 표기
PERIOD_PATTERNS = (
    re.compile(r"(\d{4})년\s*(\d)분기"),
    re.compile(r"(\d{4})-Q([1-4])"),
    re.compile(r"(\d{4})년\s*(?:연간|전체)"),
)
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}|\d{4}년\s*\d{1,2}월(?:\s*\d{1,2}일)?")

# 검증 대상 수치. 순서가 중요하다 — 앞의 패턴이 먼저 먹는다.
# 주의: 교대는 앞에서부터 매칭되므로 **긴 단위를 먼저** 둔다.
# `%` 를 앞에 두면 "1.9%p" 가 "1.9%" 로 읽혀 %p 와 % 가 섞인다.
# 숫자는 **반드시 숫자로 시작**해야 한다. `[\d,]+` 로 쓰면 쉼표 하나만으로도
# 매칭되어 "숫자가 없어, 원인을" 의 ", 원" 이 금액으로 읽힌다 (값은 None 이 되고
# 근거를 못 찾아 UNSOURCED_NUMBER 로 멀쩡한 글이 반려된다).
_DIGITS = r"\d[\d,]*(?:\.\d+)?"

_PERCENT = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*(%p|%P|퍼센트포인트|pp|%|퍼센트)")
# **복합 단위**: "2조 7,870억 달러" 는 한국어에서 자연스러운 표기다.
# 이걸 따로 읽지 않으면 "2조" 와 "7,870억" 으로 쪼개져 둘 다 검증에 실패한다.
# 큰 단위가 앞에 와야 한다 — "7,870억 2조" 는 말이 안 된다.
_MONEY_COMPOUND = re.compile(
    rf"({_DIGITS})\s*(조|억)\s*({_DIGITS})\s*(억|만)\s*(원|달러)?"
)
_MONEY_KR = re.compile(rf"({_DIGITS})\s*(조|억|만)?\s*(원|달러)")
# 영어권 축약 단위. **뉴스 제목에 흔하다** ("$58K", "$1.2M").
# 이걸 못 읽으면 인용 수치가 58 로 잡혀 검증이 어긋난다.
ENGLISH_UNIT_MULTIPLIER = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}

_MONEY_SYMBOL = re.compile(rf"([$₩€¥])\s*({_DIGITS})\s*([KkMmBb])?(?![A-Za-z0-9])")
_KOREAN_UNIT = re.compile(rf"({_DIGITS})\s*(조|억|만)(?![가-힣])")
_MULTIPLE = re.compile(rf"({_DIGITS})\s*배")
_BIG_NUMBER = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+)")


class ClaimKind(StrEnum):
    PERCENT = "PERCENT"
    POINT = "POINT"  # %p — 비율의 변화폭
    MONEY = "MONEY"
    MULTIPLE = "MULTIPLE"  # 배
    NUMBER = "NUMBER"  # 단위 없는 큰 수
    PERIOD = "PERIOD"  # 2026년 2분기
    DATE = "DATE"


@dataclass(frozen=True)
class NumericClaim:
    """문장 안의 검증 대상 수치 하나."""

    raw: str
    kind: ClaimKind
    value: float | None = None
    # 같은 표기를 여러 방식으로 읽을 수 있다.
    # "5.9%" 는 팩에 0.059 로 저장돼 있을 수도, 5.9 로 있을 수도 있다.
    candidates: tuple[float, ...] = ()
    label: str | None = None  # PERIOD 는 "2026-Q2" 같은 정규화 라벨

    @property
    def is_numeric(self) -> bool:
        return self.kind not in (ClaimKind.PERIOD, ClaimKind.DATE)


def extract_claims(text: str) -> list[NumericClaim]:
    """문장에서 검증해야 할 수치를 뽑는다. 개수·연도는 제외한다."""
    claims: list[NumericClaim] = []
    consumed: list[tuple[int, int]] = []

    def take(start: int, end: int) -> bool:
        """이미 다른 패턴이 가져간 구간이면 건너뛴다."""
        if any(s <= start < e or s < end <= e for s, e in consumed):
            return False
        consumed.append((start, end))
        return True

    # 1. 기간/날짜를 먼저 가져간다 — 연도가 큰 수로 잡히는 것을 막는다.
    for pattern in PERIOD_PATTERNS:
        for match in pattern.finditer(text):
            if not take(*match.span()):
                continue
            claims.append(
                NumericClaim(
                    raw=match.group(0),
                    kind=ClaimKind.PERIOD,
                    label=_normalize_period(match),
                )
            )
    for match in DATE_PATTERN.finditer(text):
        if take(*match.span()):
            claims.append(NumericClaim(raw=match.group(0), kind=ClaimKind.DATE))

    # 2. 비율 — %p 는 별도 종류로 둔다 (% 와 의미가 다르다).
    for match in _PERCENT.finditer(text):
        if not take(*match.span()):
            continue
        number = _to_float(match.group(1))
        is_point = match.group(2) in ("%p", "%P", "퍼센트포인트", "pp")
        claims.append(
            NumericClaim(
                raw=match.group(0),
                kind=ClaimKind.POINT if is_point else ClaimKind.PERCENT,
                value=number,
                # 팩에는 비율이 0.059 로, %p 가 -1.2 로 들어 있을 수 있다.
                candidates=(number, number / 100) if number is not None else (),
            )
        )

    # 3. 금액 — 복합 단위를 먼저 가져간다 (안 그러면 조각으로 쪼개진다)
    for match in _MONEY_COMPOUND.finditer(text):
        major = UNIT_MULTIPLIER.get(match.group(2))
        minor = UNIT_MULTIPLIER.get(match.group(4))
        if major is None or minor is None or minor >= major:
            continue
        head, tail = _to_float(match.group(1)), _to_float(match.group(3))
        if head is None or tail is None:
            continue
        if not take(*match.span()):
            continue
        total = head * major + tail * minor
        claims.append(
            NumericClaim(
                raw=match.group(0),
                kind=ClaimKind.MONEY,
                value=total,
                candidates=_unique(total),
            )
        )

    for match in _MONEY_KR.finditer(text):
        if not take(*match.span()):
            continue
        number = _to_float(match.group(1))
        scaled = _scale(number, match.group(2))
        claims.append(
            NumericClaim(
                raw=match.group(0),
                kind=ClaimKind.MONEY,
                value=scaled,
                candidates=_unique(number, scaled),
            )
        )
    for match in _MONEY_SYMBOL.finditer(text):
        if not take(*match.span()):
            continue
        number = _to_float(match.group(2))
        scaled = _scale_english(number, match.group(3))
        claims.append(
            NumericClaim(
                raw=match.group(0),
                kind=ClaimKind.MONEY,
                value=scaled,
                # "$58K" 를 58,000 으로도 58 로도 쓸 수 있다.
                candidates=_unique(scaled, number),
            )
        )
    for match in _KOREAN_UNIT.finditer(text):
        if not take(*match.span()):
            continue
        number = _to_float(match.group(1))
        scaled = _scale(number, match.group(2))
        claims.append(
            NumericClaim(
                raw=match.group(0),
                kind=ClaimKind.MONEY,
                value=scaled,
                candidates=_unique(number, scaled),
            )
        )

    # 4. 배수
    for match in _MULTIPLE.finditer(text):
        if not take(*match.span()):
            continue
        number = _to_float(match.group(1))
        claims.append(
            NumericClaim(
                raw=match.group(0),
                kind=ClaimKind.MULTIPLE,
                value=number,
                candidates=_unique(number),
            )
        )

    # 5. 단위 없는 큰 수 / 소수 — 개수 표현은 뺀다.
    for match in _BIG_NUMBER.finditer(text):
        if not take(*match.span()):
            continue
        following = text[match.end() : match.end() + 4]
        if following.lstrip().startswith(COUNTER_SUFFIXES):
            continue
        number = _to_float(match.group(1))
        claims.append(
            NumericClaim(
                raw=match.group(0), kind=ClaimKind.NUMBER, value=number, candidates=_unique(number)
            )
        )

    return sorted(claims, key=lambda c: text.find(c.raw))


def split_sentences(text: str) -> list[str]:
    """한국어 문장 분리.

    완벽한 분리가 목표가 아니다 — 수치가 어느 문장에 있는지 알아내
    문제 문장을 짚어주는 것이 목적이다.
    """
    cleaned = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    if not cleaned:
        return []
    # 마침표/물음표/느낌표 뒤에서 자른다. 소수점은 뒤에 숫자가 오므로 제외된다.
    parts = re.split(r"(?<=[.!?。])\s+(?=[^\d])|(?<=다\.)\s+", cleaned)
    return [p.strip() for p in parts if p.strip()]


def _normalize_period(match: re.Match[str]) -> str:
    groups = match.groups()
    if len(groups) >= 2 and groups[1]:
        return f"{groups[0]}-Q{groups[1]}"
    return f"FY{groups[0]}"


def _to_float(raw: str) -> float | None:
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def _scale(number: float | None, unit: str | None) -> float | None:
    if number is None:
        return None
    return number * UNIT_MULTIPLIER[unit] if unit in UNIT_MULTIPLIER else number


def _scale_english(number: float | None, unit: str | None) -> float | None:
    if number is None:
        return None
    multiplier = ENGLISH_UNIT_MULTIPLIER.get((unit or "").lower())
    return number * multiplier if multiplier else number


def _unique(*values: float | None) -> tuple[float, ...]:
    seen: list[float] = []
    for value in values:
        if value is not None and value not in seen:
            seen.append(value)
    return tuple(seen)
