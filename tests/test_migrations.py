"""Alembic 마이그레이션이 ORM 메타데이터와 일치하는지 검증.

모델을 바꾸고 마이그레이션 생성을 잊는 사고를 막는다.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.command import upgrade
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from market_blog.config import PROJECT_ROOT
from market_blog.domain import Base


@pytest.fixture
def migrated_engine(tmp_path: Path):
    db_path = tmp_path / "test.sqlite3"
    url = f"sqlite:///{db_path}"

    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    # migrations/env.py 가 config/app.yaml 의 URL 로 덮어쓰지 않도록 여기서 고정한다.
    cfg.attributes["configure_logger"] = False
    upgrade(cfg, "head")

    engine = create_engine(url, future=True)
    yield engine
    engine.dispose()


def test_migrations_match_models(migrated_engine):
    with migrated_engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(context, Base.metadata)
    assert diff == [], (
        f"모델과 마이그레이션이 어긋난다. `alembic revision --autogenerate` 필요:\n{diff}"
    )


def test_all_expected_tables_exist(migrated_engine):
    from sqlalchemy import inspect

    tables = set(inspect(migrated_engine).get_table_names())
    expected = {
        "assets",
        "price_snapshots",
        "events",
        "event_sources",
        "sources",
        "facts",
        "articles",
        "article_assets",
        "article_facts",
        "article_sources",
    }
    assert expected <= tables
