"""설정 로딩.

- `config/*.yaml` : 동작 파라미터 (커밋 대상)
- `.env`          : 비밀 키 (커밋 금지)

두 계층을 섞지 않는다. YAML 은 키 이름(`*_env`)만 갖고, 실제 값은 Secrets 에서 읽는다.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"

CONFIG_FILES = ("app", "markets", "sources", "scoring", "writing", "topics")


class Secrets(BaseSettings):
    """`.env` 에서 읽는 비밀 값. 값이 없으면 None — 해당 Provider 는 비활성 처리한다."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    dart_api_key: str | None = None
    kis_app_key: str | None = None
    kis_app_secret: str | None = None
    fred_api_key: str | None = None
    sec_user_agent: str | None = None
    finnhub_api_key: str | None = None
    crypto_provider_api_key: str | None = None
    news_provider_api_key: str | None = None

    def available(self) -> dict[str, bool]:
        """키별 보유 여부. 로그/CLI 표시에 사용하며 값 자체는 노출하지 않는다."""
        return {name: bool(getattr(self, name)) for name in type(self).model_fields}


class AppConfig(BaseModel):
    """YAML 설정 묶음. 세부 스키마는 각 Step 에서 구체화한다."""

    app: dict[str, Any] = Field(default_factory=dict)
    markets: dict[str, Any] = Field(default_factory=dict)
    sources: dict[str, Any] = Field(default_factory=dict)
    scoring: dict[str, Any] = Field(default_factory=dict)
    writing: dict[str, Any] = Field(default_factory=dict)
    topics: dict[str, Any] = Field(default_factory=dict)

    def get(self, dotted_path: str, default: Any = None) -> Any:
        """`scoring.topic_score.weights.importance` 같은 경로로 값을 읽는다."""
        node: Any = self.model_dump()
        for part in dotted_path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def enabled_markets(self) -> list[str]:
        markets = self.markets.get("markets", {})
        return [name for name, cfg in markets.items() if cfg.get("enabled")]

    def enabled_providers(self) -> list[str]:
        providers = self.sources.get("providers", {})
        return [name for name, cfg in providers.items() if cfg.get("enabled")]


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_config(config_dir: Path | None = None) -> AppConfig:
    """`config/` 의 YAML 을 모두 읽어 AppConfig 로 만든다."""
    base = config_dir or CONFIG_DIR
    return AppConfig(**{name: _load_yaml(base / f"{name}.yaml") for name in CONFIG_FILES})


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    return load_config()


@lru_cache(maxsize=1)
def get_secrets() -> Secrets:
    return Secrets()


def resolve_secret(env_name: str | None) -> str | None:
    """YAML 의 `*_env` 값(예: "DART_API_KEY")을 실제 비밀 값으로 바꾼다."""
    if not env_name:
        return None
    secrets = get_secrets()
    return getattr(secrets, env_name.lower(), None) or os.environ.get(env_name)


def project_path(*parts: str) -> Path:
    return PROJECT_ROOT.joinpath(*parts)
