"""asset_id ↔ Provider 고유 코드 변환.

우리 내부 식별자는 `NASDAQ:NVDA` 인데, SEC 는 CIK(0001045810), DART 는 corp_code(00126380),
Upbit 는 market(KRW-BTC) 을 쓴다. 이 매핑을 Adapter 안에 흩뿌리지 않고 여기로 모은다.

매핑 출처는 `Asset.provider_codes` 다 (DB). 테스트에서는 StaticCodeResolver 로 대체한다.
"""

from __future__ import annotations

from typing import Protocol

from market_blog.providers.errors import AssetNotSupportedError


class CodeResolver(Protocol):
    """asset_id 를 특정 Provider 의 코드로 바꾼다. 없으면 None."""

    def resolve(self, asset_id: str, key: str) -> str | None: ...


class StaticCodeResolver:
    """`{asset_id: {key: code}}` 고정 매핑."""

    def __init__(self, mapping: dict[str, dict[str, str]] | None = None) -> None:
        self._mapping = mapping or {}

    def resolve(self, asset_id: str, key: str) -> str | None:
        return self._mapping.get(asset_id, {}).get(key)

    def add(self, asset_id: str, key: str, code: str) -> None:
        self._mapping.setdefault(asset_id, {})[key] = code


class RepositoryCodeResolver:
    """DB 의 `Asset.provider_codes` 를 읽는다.

    session 을 들고 있으므로 수명이 짧은 수집 작업 안에서만 쓴다.
    """

    def __init__(self, session) -> None:  # noqa: ANN001 — sqlalchemy Session
        self._session = session

    def resolve(self, asset_id: str, key: str) -> str | None:
        from market_blog.domain.asset import Asset

        asset = self._session.get(Asset, asset_id)
        if asset is None:
            return None
        return (asset.provider_codes or {}).get(key)


def require_code(resolver: CodeResolver | None, asset_id: str, key: str, provider: str) -> str:
    """코드가 없으면 수집을 건너뛰도록 명시적으로 실패시킨다."""
    code = resolver.resolve(asset_id, key) if resolver is not None else None
    if not code:
        raise AssetNotSupportedError(
            provider, f"{asset_id} 의 provider_codes['{key}'] 가 없다 — 종목 매핑을 먼저 등록한다"
        )
    return code
