"""Provider 공용 HTTP 클라이언트 (설계서 §59).

retry / exponential backoff / timeout / cache / rate limit 을 한 곳에 모은다.
각 Adapter 는 URL 과 파싱만 담당하고 이 부수 처리를 다시 쓰지 않는다.

httpx 예외는 여기서 ProviderError 계열로 변환해 위 계층으로 새어나가지 않게 한다.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from market_blog.providers.cache import Cache, NullCache, cache_key
from market_blog.providers.errors import (
    ProviderAuthError,
    ProviderDataError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)


class RateLimiter:
    """최소 호출 간격을 강제한다 (SEC 의 automated access 정책 등).

    sleep 을 주입할 수 있어 테스트에서 실제로 기다리지 않는다.
    """

    def __init__(
        self,
        per_second: float | None = None,
        per_minute: float | None = None,
        clock=time.monotonic,
        sleep=time.sleep,
    ) -> None:
        intervals = [
            60.0 / per_minute if per_minute else 0.0,
            1.0 / per_second if per_second else 0.0,
        ]
        self.min_interval = max(intervals)
        self._clock = clock
        self._sleep = sleep
        self._last_call: float | None = None

    def wait(self) -> None:
        if self.min_interval <= 0:
            return
        now = self._clock()
        if self._last_call is not None:
            remaining = self.min_interval - (now - self._last_call)
            if remaining > 0:
                self._sleep(remaining)
                now = self._clock()
        self._last_call = now


class HttpClient:
    """Provider 하나가 쓰는 HTTP 창구."""

    def __init__(
        self,
        provider: str,
        base_url: str,
        *,
        timeout: float = 15.0,
        retries: int = 3,
        backoff_base: float = 0.5,
        backoff_max: float = 8.0,
        headers: dict[str, str] | None = None,
        cache: Cache | None = None,
        rate_limiter: RateLimiter | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ) -> None:
        self.provider = provider
        self.retries = retries
        self.backoff_base = backoff_base
        self.backoff_max = backoff_max
        # `or` 를 쓰면 안 된다 — 빈 MemoryCache 는 falsy 라 조용히 버려진다.
        self.cache = NullCache() if cache is None else cache
        self.rate_limiter = RateLimiter() if rate_limiter is None else rate_limiter
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers=headers or {},
            transport=transport,
        )

    def get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        ttl: float = 0.0,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """GET 후 JSON 파싱. TTL 이내면 캐시를 쓴다.

        `headers` 는 호출마다 달라지는 헤더용이다 (예: KIS 의 `tr_id`).
        **캐시 키에는 넣지 않는다** — 토큰이 바뀔 때마다 캐시가 무효화되면
        토큰 갱신이 곧 캐시 초기화가 되어 호출 한도를 빠르게 소진한다.
        """
        key = cache_key(self.provider, path, params)
        cached = self.cache.get(key)
        if cached is not None:
            return cached

        payload = self._request_with_retry(path, params, headers)
        self.cache.set(key, payload, ttl)
        return payload

    def _request_with_retry(
        self,
        path: str,
        params: dict[str, Any] | None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        last_error: Exception | None = None

        for attempt in range(self.retries + 1):
            self.rate_limiter.wait()
            try:
                response = self._client.get(path, params=params, headers=headers)
            except httpx.TimeoutException as exc:
                last_error = ProviderUnavailableError(self.provider, f"timeout: {exc}")
            except httpx.HTTPError as exc:
                last_error = ProviderUnavailableError(self.provider, f"network error: {exc}")
            else:
                error = self._classify(response)
                if error is None:
                    return self._parse_json(response)
                if isinstance(error, ProviderAuthError):
                    raise error  # 키 문제는 재시도해도 소용없다
                last_error = error

            if attempt < self.retries:
                self._sleep(self._backoff(attempt))

        raise last_error or ProviderUnavailableError(self.provider, "unknown failure")

    def _classify(self, response: httpx.Response) -> Exception | None:
        status = response.status_code
        if status < 400:
            return None
        if status in (401, 403):
            return ProviderAuthError(self.provider, f"HTTP {status} — API Key/권한 확인")
        if status == 429:
            return ProviderRateLimitError(self.provider, "HTTP 429 — 호출 한도 초과")
        if status >= 500:
            return ProviderUnavailableError(self.provider, f"HTTP {status}")
        return ProviderDataError(self.provider, f"HTTP {status}: {response.text[:200]}")

    def _parse_json(self, response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderDataError(self.provider, f"JSON 파싱 실패: {exc}") from exc

    def _backoff(self, attempt: int) -> float:
        return min(self.backoff_base * (2**attempt), self.backoff_max)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
