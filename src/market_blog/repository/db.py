"""엔진 / 세션 관리.

SQLite 를 V1 저장소로 쓴다. 외래키 제약은 SQLite 에서 기본 꺼져 있으므로 연결마다 켠다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from market_blog.config import PROJECT_ROOT, get_config
from market_blog.domain.base import Base

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _resolve_sqlite_path(url: str) -> str:
    """상대 경로 SQLite URL 을 프로젝트 루트 기준 절대 경로로 바꾼다."""
    prefix = "sqlite:///"
    if not url.startswith(prefix) or url.startswith("sqlite:////"):
        return url
    rel = url[len(prefix) :]
    if rel == ":memory:" or Path(rel).is_absolute():
        return url
    path = PROJECT_ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"{prefix}{path}"


def database_url() -> str:
    url = get_config().get("app.app.database_url", "sqlite:///data/market_blog.sqlite3")
    return _resolve_sqlite_path(url)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(database_url(), future=True)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False, future=True)
    return _session_factory


@contextmanager
def session_scope() -> Iterator[Session]:
    """트랜잭션 경계. 예외가 나면 롤백한다."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def create_all(engine: Engine | None = None) -> None:
    """테스트/로컬 부트스트랩용. 운영 스키마 변경은 Alembic 으로 한다."""
    Base.metadata.create_all(engine or get_engine())


def reset_engine() -> None:
    """설정을 바꾼 뒤(주로 테스트) 엔진을 다시 만들게 한다."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
