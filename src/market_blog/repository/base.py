"""Repository 공통 기반."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from market_blog.domain.base import Base


class BaseRepository[ModelT: Base]:
    model: type[ModelT]

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, obj: ModelT) -> ModelT:
        self.session.add(obj)
        self.session.flush()
        return obj

    def get(self, obj_id: object) -> ModelT | None:
        return self.session.get(self.model, obj_id)

    def list(self, limit: int | None = None) -> list[ModelT]:
        stmt = select(self.model)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt))

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(self.model)) or 0

    def delete(self, obj: ModelT) -> None:
        self.session.delete(obj)
        self.session.flush()
