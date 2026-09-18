"""회계 기간 라벨 다루기.

`2026-Q2`, `FY2026` 형식을 쓴다. 전분기/전년동기 비교의 기준점을 여기서 계산한다.

전년 대비(YoY)와 전분기 대비(QoQ)를 섞으면 글이 통째로 틀린다 — 그래서 별도 함수로 나눈다.
"""

from __future__ import annotations

import re

QUARTER_PATTERN = re.compile(r"^(\d{4})-Q([1-4])$")
FY_PATTERN = re.compile(r"^FY(\d{4})$")


def is_quarter(label: str) -> bool:
    return bool(QUARTER_PATTERN.match(label))


def is_fiscal_year(label: str) -> bool:
    return bool(FY_PATTERN.match(label))


def previous_quarter(label: str) -> str | None:
    """`2026-Q2` → `2026-Q1`, `2026-Q1` → `2025-Q4`."""
    match = QUARTER_PATTERN.match(label)
    if match is None:
        return previous_year(label) if is_fiscal_year(label) else None
    year, quarter = int(match.group(1)), int(match.group(2))
    return f"{year - 1}-Q4" if quarter == 1 else f"{year}-Q{quarter - 1}"


def previous_year(label: str) -> str | None:
    """`2026-Q2` → `2025-Q2`, `FY2026` → `FY2025`."""
    match = QUARTER_PATTERN.match(label)
    if match is not None:
        return f"{int(match.group(1)) - 1}-Q{match.group(2)}"
    fy = FY_PATTERN.match(label)
    if fy is not None:
        return f"FY{int(fy.group(1)) - 1}"
    return None


def sort_key(label: str) -> tuple[int, int]:
    """기간 라벨을 시간순으로 정렬하기 위한 키. 연간은 해당 연도 말로 본다."""
    match = QUARTER_PATTERN.match(label)
    if match is not None:
        return (int(match.group(1)), int(match.group(2)))
    fy = FY_PATTERN.match(label)
    if fy is not None:
        return (int(fy.group(1)), 4)
    return (0, 0)


def describe(label: str) -> str:
    """사람이 읽는 표기. 글에서 기간을 반드시 명시해야 한다 (Writer 규칙 8)."""
    match = QUARTER_PATTERN.match(label)
    if match is not None:
        return f"{match.group(1)}년 {match.group(2)}분기"
    fy = FY_PATTERN.match(label)
    if fy is not None:
        return f"{fy.group(1)}년 연간"
    return label
