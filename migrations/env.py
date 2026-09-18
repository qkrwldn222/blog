"""Alembic 환경 설정.

DB URL 과 메타데이터는 alembic.ini 대신 프로젝트 설정(config/app.yaml)에서 가져온다.
그래야 CLI 와 마이그레이션이 같은 DB 를 본다.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from market_blog.domain import Base  # 모든 모델을 메타데이터에 등록한다
from market_blog.repository.db import database_url

config = context.config

# 호출자가 URL 을 명시했으면(예: 테스트) 그것을 존중하고,
# 아니면 프로젝트 설정의 DB 를 쓴다.
if not config.get_main_option("sqlalchemy.url", None):
    config.set_main_option("sqlalchemy.url", database_url())

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # SQLite 는 ALTER 지원이 약해 batch 모드가 필요하다.
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
