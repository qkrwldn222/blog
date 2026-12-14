"""한국투자증권 Open API 인증.

https://apiportal.koreainvestment.com/

다른 Provider 와 달리 **요청마다 토큰이 필요하다.**

    POST /oauth2/tokenP  →  access_token (유효기간 24시간)

KIS 는 토큰 발급도 호출 한도에 포함하므로 매 요청마다 새로 받으면 안 된다.
발급받은 토큰을 만료 전까지 재사용하고, 파일에 저장해 프로세스가 끝나도 유지한다.

주의: 토큰은 비밀값이다. 로그에 찍지 않고, 저장 파일은 소유자만 읽게 한다.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from market_blog.providers.errors import ProviderAuthError, ProviderDataError

logger = logging.getLogger(__name__)

TOKEN_PATH = "/oauth2/tokenP"
# 만료 직전에 쓰다가 실패하지 않도록 미리 갱신한다.
REFRESH_MARGIN_SEC = 600


@dataclass
class KisToken:
    access_token: str
    expires_at: float  # epoch seconds

    def is_valid(self, now: float | None = None) -> bool:
        return (now or time.time()) < self.expires_at - REFRESH_MARGIN_SEC

    def to_dict(self) -> dict:
        return {"access_token": self.access_token, "expires_at": self.expires_at}

    @classmethod
    def from_dict(cls, raw: dict) -> KisToken | None:
        token = raw.get("access_token")
        expires = raw.get("expires_at")
        if not token or not expires:
            return None
        return cls(access_token=str(token), expires_at=float(expires))


class KisAuth:
    """토큰을 발급·재사용한다."""

    def __init__(
        self,
        base_url: str,
        app_key: str,
        app_secret: str,
        *,
        cache_path: Path | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 15.0,
        clock=time.time,
    ) -> None:
        self.base_url = base_url
        self._app_key = app_key
        self._app_secret = app_secret
        self._cache_path = cache_path
        self._transport = transport
        self._timeout = timeout
        self._clock = clock
        self._token: KisToken | None = None

    @property
    def app_key(self) -> str:
        return self._app_key

    @property
    def app_secret(self) -> str:
        return self._app_secret

    def access_token(self) -> str:
        """유효한 토큰을 돌려준다. 없으면 발급한다."""
        if self._token is None:
            self._token = self._load_cached()

        if self._token is not None and self._token.is_valid(self._clock()):
            return self._token.access_token

        self._token = self._issue()
        self._save(self._token)
        return self._token.access_token

    def headers(self, tr_id: str) -> dict[str, str]:
        """KIS 는 요청마다 `tr_id` 로 어떤 API 인지 알린다."""
        return {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {self.access_token()}",
            "appkey": self._app_key,
            "appsecret": self._app_secret,
            "tr_id": tr_id,
            "custtype": "P",  # 개인
        }

    # --- 발급 ---

    def _issue(self) -> KisToken:
        if not self._app_key or not self._app_secret:
            raise ProviderAuthError("kis", "KIS_APP_KEY / KIS_APP_SECRET 이 없다")

        payload = {
            "grant_type": "client_credentials",
            "appkey": self._app_key,
            "appsecret": self._app_secret,
        }
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=self._timeout, transport=self._transport
            ) as client:
                response = client.post(TOKEN_PATH, json=payload)
        except httpx.HTTPError as exc:
            raise ProviderAuthError("kis", f"토큰 발급 실패: {exc}") from exc

        if response.status_code in (401, 403):
            raise ProviderAuthError("kis", f"HTTP {response.status_code} — 앱키/시크릿 확인")
        if response.status_code >= 400:
            # 본문에 사유가 담기지만 시크릿이 섞일 수 있어 앞부분만 남긴다.
            raise ProviderAuthError("kis", f"HTTP {response.status_code}: {response.text[:120]}")

        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderDataError("kis", f"토큰 응답 파싱 실패: {exc}") from exc

        token = body.get("access_token")
        if not token:
            raise ProviderAuthError("kis", f"토큰이 없다: {body.get('msg1', '')}")

        # expires_in 이 없으면 보수적으로 1시간만 쓴다.
        expires_in = float(body.get("expires_in") or 3600)
        issued = KisToken(access_token=str(token), expires_at=self._clock() + expires_in)
        logger.info("kis_token_issued expires_in=%.0f", expires_in)
        return issued

    # --- 캐시 ---

    def _load_cached(self) -> KisToken | None:
        if self._cache_path is None or not self._cache_path.exists():
            return None
        try:
            raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        return KisToken.from_dict(raw)

    def _save(self, token: KisToken) -> None:
        if self._cache_path is None:
            return
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_path.write_text(json.dumps(token.to_dict()), encoding="utf-8")
        # 토큰은 비밀값이다 — 소유자만 읽게 한다.
        self._cache_path.chmod(0o600)
