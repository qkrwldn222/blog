"""응답 캐시 (설계서 §59).

동일 데이터는 TTL 이내 재호출하지 않는다.
시간은 주입 가능한 `clock` 으로 다뤄 테스트에서 sleep 없이 만료를 검증한다.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Protocol


def cache_key(provider: str, path: str, params: dict[str, Any] | None = None) -> str:
    payload = json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
    raw = f"{provider}|{path}|{payload}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


class Clock(Protocol):
    def __call__(self) -> float: ...


class Cache(Protocol):
    def get(self, key: str) -> Any | None: ...
    def set(self, key: str, value: Any, ttl: float) -> None: ...


class MemoryCache:
    """프로세스 내 캐시. 단발 CLI 실행에는 이걸로 충분하다."""

    def __init__(self, clock: Clock = time.monotonic) -> None:
        self._clock = clock
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if self._clock() >= expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: Any, ttl: float) -> None:
        if ttl <= 0:
            return
        self._store[key] = (self._clock() + ttl, value)

    def clear(self) -> None:
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)


class FileCache:
    """실행 간 유지되는 캐시. 회사 기본정보처럼 TTL 이 긴 응답에 쓴다."""

    def __init__(self, root: Path, clock: Clock = time.time) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._clock = clock

    def _path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def get(self, key: str) -> Any | None:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            path.unlink(missing_ok=True)
            return None
        if self._clock() >= entry.get("expires_at", 0):
            path.unlink(missing_ok=True)
            return None
        return entry.get("value")

    def set(self, key: str, value: Any, ttl: float) -> None:
        if ttl <= 0:
            return
        entry = {"expires_at": self._clock() + ttl, "value": value}
        self._path(key).write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")


class NullCache:
    """캐시 없음. 테스트나 강제 갱신에 쓴다."""

    def get(self, key: str) -> Any | None:
        return None

    def set(self, key: str, value: Any, ttl: float) -> None:
        return None
