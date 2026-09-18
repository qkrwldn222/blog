"""Provider 예외.

수집 단계는 이 예외들을 보고 "글을 만들지 말지"를 결정한다.
외부 라이브러리 예외(httpx 등)를 그대로 위로 올리지 않는다.
"""

from __future__ import annotations


class ProviderError(Exception):
    """모든 Provider 오류의 최상위."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.message = message


class ProviderAuthError(ProviderError):
    """API Key 누락/만료. 해당 Provider 를 비활성 처리한다."""


class ProviderRateLimitError(ProviderError):
    """호출 한도 초과. backoff 후 재시도 대상."""


class ProviderUnavailableError(ProviderError):
    """네트워크 오류 / 5xx. 재시도 대상."""


class ProviderDataError(ProviderError):
    """응답은 왔지만 우리가 쓸 수 있는 형태가 아니다. 재시도해도 소용없다."""


class AssetNotSupportedError(ProviderError):
    """이 Provider 가 다루지 않는 자산."""


RETRYABLE = (ProviderRateLimitError, ProviderUnavailableError)
