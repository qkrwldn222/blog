"""ORM 공통 기반 — Base, 커스텀 타입, ID 생성기.

설계 규칙 반영:
- datetime 은 항상 timezone-aware. 내부 저장은 UTC (`TZDateTime`).
- 금액/수량 같은 금융 수치에 float 를 쓰지 않는다 (`DecimalText`).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, String, TypeDecorator
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class NaiveDatetimeError(ValueError):
    """timezone 없는 datetime 이 저장 경로로 들어온 경우."""


class TZDateTime(TypeDecorator):
    """timezone-aware datetime 전용 컬럼.

    저장: UTC 로 변환해 naive 로 기록 (SQLite 는 tzinfo 를 보존하지 못한다).
    조회: UTC tzinfo 를 다시 붙여 반환한다.
    naive datetime 을 넣으면 조용히 추측하지 않고 예외를 던진다.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise NaiveDatetimeError(
                f"timezone 없는 datetime 은 저장할 수 없다: {value!r}. "
                "미국장/한국장 시각 혼동을 막기 위해 tzinfo 를 반드시 붙인다."
            )
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class DecimalText(TypeDecorator):
    """Decimal 을 문자열로 저장해 정밀도 손실을 막는다.

    주의: TEXT 로 저장하므로 SQL 레벨의 크기 비교/정렬은 사전순이 된다.
    금액 기준 정렬·비교는 Python 에서 수행한다.
    """

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | int | str | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return str(Decimal(str(value)))

    def process_result_value(self, value: str | None, dialect: Any) -> Decimal | None:
        if value is None:
            return None
        return Decimal(value)


def utcnow() -> datetime:
    """저장용 현재 시각 (항상 tz-aware UTC)."""
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    """`evt_1f3c…` 형태의 읽기 쉬운 ID."""
    return f"{prefix}_{uuid.uuid4().hex[:16]}"
