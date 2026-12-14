"""Claude 클라이언트.

설계 원칙:
- LLM 출력은 반드시 Pydantic 으로 검증한다 (`messages.parse()` 의 구조화 출력 사용).
- 프롬프트는 **고정 부분을 앞에** 둔다 — system(규칙/페르소나)은 캐시되고,
  Research Pack(요청마다 다름)은 user 메시지로 뒤에 붙는다.
- 일일 토큰 예산을 초과하면 호출하지 않는다 (설계서 §52).

`LLMClient` 프로토콜을 두어 테스트에서는 API 키 없이 FakeLLMClient 로 대체한다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel

from market_blog.config import AppConfig, get_config, get_secrets

logger = logging.getLogger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

# 설계 문서 기준 기본 모델.
DEFAULT_MODEL = "claude-opus-5"
# 비스트리밍 요청의 안전한 상한 (더 크면 스트리밍이 필요하다).
DEFAULT_MAX_TOKENS = 16000


class LLMError(Exception):
    """LLM 호출 실패의 최상위."""


class LLMUnavailableError(LLMError):
    """키 없음 / 네트워크 오류 등 — 글 생성을 건너뛴다."""


class LLMRefusalError(LLMError):
    """모델이 응답을 거부했다. 재시도해도 소용없다."""


class LLMValidationError(LLMError):
    """스키마 검증 실패. 출력을 신뢰하지 않는다."""


class TokenBudgetExceeded(LLMError):
    """일일 토큰 예산 초과 (설계서 §52)."""


@dataclass
class TokenBudget:
    """하루에 쓸 수 있는 토큰 상한."""

    daily_limit: int
    used: int = 0
    calls: int = 0

    @classmethod
    def from_config(cls, config: AppConfig | None = None) -> TokenBudget:
        cfg = config or get_config()
        return cls(daily_limit=int(cfg.get("app.llm.daily_token_budget", 500_000) or 0))

    @property
    def remaining(self) -> int:
        return max(0, self.daily_limit - self.used) if self.daily_limit else 2**31

    def check(self, requested: int) -> None:
        if self.daily_limit and self.used + requested > self.daily_limit:
            raise TokenBudgetExceeded(
                f"일일 토큰 예산 초과: 사용 {self.used:,} + 요청 {requested:,} "
                f"> 한도 {self.daily_limit:,}"
            )

    def record(self, tokens: int) -> None:
        self.used += tokens
        self.calls += 1


@dataclass
class LLMCall:
    """한 번의 호출 기록 (로그/비용 추적용)."""

    stage: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMClient(Protocol):
    """상위 계층이 의존하는 인터페이스."""

    def structured(
        self,
        *,
        stage: str,
        system: str,
        user: str,
        schema: type[SchemaT],
        max_tokens: int = DEFAULT_MAX_TOKENS,
        effort: str | None = None,
    ) -> SchemaT: ...


@dataclass
class ClaudeClient:
    """Anthropic Messages API 기반 구현."""

    model: str = DEFAULT_MODEL
    budget: TokenBudget | None = None
    effort: str = "high"
    calls: list[LLMCall] = field(default_factory=list)
    _client: object | None = None

    @classmethod
    def from_config(cls, config: AppConfig | None = None) -> ClaudeClient:
        cfg = config or get_config()
        return cls(
            model=str(cfg.get("app.llm.model", DEFAULT_MODEL)),
            budget=TokenBudget.from_config(cfg),
            effort=str(cfg.get("app.llm.effort", "high")),
        )

    def _ensure_client(self):  # noqa: ANN202
        """SDK 클라이언트를 만든다.

        인증 경로가 여러 개다 — `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
        `ant auth login` 프로필. 키 환경변수만 보고 막으면 프로필로 인증한
        사용자가 쓸 수 없다. **SDK 가 해석하게 두고, 정말 아무것도 없을 때만** 막는다.
        """
        if self._client is not None:
            return self._client

        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - 설치 환경 문제
            raise LLMUnavailableError(f"anthropic 패키지를 설치해야 한다: {exc}") from exc

        try:
            self._client = anthropic.Anthropic()
        except Exception as exc:
            # SDK 가 자격증명을 하나도 찾지 못하면 생성 단계에서 실패한다.
            raise LLMUnavailableError(
                "Anthropic 자격증명을 찾지 못했다. `.env` 에 ANTHROPIC_API_KEY 를 넣거나 "
                "`ant auth login` 으로 로그인한다. 키 없이 확인만 하려면 --dry-run 을 쓴다."
            ) from exc

        return self._client

    def has_credentials(self) -> bool:
        """자격증명이 있어 보이는가. 확정이 아니라 사전 안내용이다."""
        import os

        secrets = get_secrets()
        if secrets.anthropic_api_key or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
            return True
        # `ant auth login` 프로필
        config_dir = Path(
            os.environ.get("ANTHROPIC_CONFIG_DIR", Path.home() / ".config" / "anthropic")
        )
        return (config_dir / "credentials").is_dir()

    def structured(
        self,
        *,
        stage: str,
        system: str,
        user: str,
        schema: type[SchemaT],
        max_tokens: int = DEFAULT_MAX_TOKENS,
        effort: str | None = None,
    ) -> SchemaT:
        """구조화 출력으로 호출하고 Pydantic 검증된 객체를 돌려준다."""
        import anthropic
        from pydantic import ValidationError

        client = self._ensure_client()
        if self.budget is not None:
            self.budget.check(max_tokens)

        try:
            response = client.messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                # 고정 부분을 앞에 두고 캐시한다 — Research Pack 은 user 메시지로 뒤에 붙는다.
                system=[
                    {
                        "type": "text",
                        "text": system,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": user}],
                output_format=schema,
                output_config={"effort": effort or self.effort},
            )
        except anthropic.AuthenticationError as exc:
            raise LLMUnavailableError(
                f"{stage}: 인증 실패 — ANTHROPIC_API_KEY 가 올바른지 확인한다."
            ) from exc
        except anthropic.APIStatusError as exc:
            raise LLMUnavailableError(f"{stage}: API 오류 {exc.status_code} — {exc}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailableError(f"{stage}: 네트워크 오류 — {exc}") from exc

        if response.stop_reason == "refusal":
            detail = getattr(response.stop_details, "explanation", "") or ""
            raise LLMRefusalError(f"{stage}: 모델이 응답을 거부했다. {detail}".strip())

        self._record(stage, response)

        parsed = response.parsed_output
        if parsed is None:
            raise LLMValidationError(f"{stage}: 구조화 출력이 비어 있다")
        if not isinstance(parsed, schema):  # pragma: no cover - SDK 가 보장
            try:
                parsed = schema.model_validate(parsed)
            except ValidationError as exc:
                raise LLMValidationError(f"{stage}: 스키마 검증 실패 — {exc}") from exc
        return parsed

    def _record(self, stage: str, response) -> None:  # noqa: ANN001
        usage = getattr(response, "usage", None)
        call = LLMCall(
            stage=stage,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        )
        self.calls.append(call)
        if self.budget is not None:
            self.budget.record(call.total)
        logger.info(
            "llm_call stage=%s in=%d out=%d cache_read=%d",
            stage,
            call.input_tokens,
            call.output_tokens,
            call.cache_read_tokens,
        )

    def usage_summary(self) -> str:
        total = sum(c.total for c in self.calls)
        cached = sum(c.cache_read_tokens for c in self.calls)
        return f"{len(self.calls)} calls, {total:,} tokens ({cached:,} from cache)"


@dataclass
class FakeLLMClient:
    """테스트/오프라인용. 미리 정해둔 응답을 돌려준다.

    개발 중 API 키 없이 파이프라인 전체를 돌리기 위한 것이기도 하다.
    """

    responses: dict[str, BaseModel] = field(default_factory=dict)
    calls: list[tuple[str, str]] = field(default_factory=list)

    def structured(
        self,
        *,
        stage: str,
        system: str,
        user: str,
        schema: type[SchemaT],
        max_tokens: int = DEFAULT_MAX_TOKENS,
        effort: str | None = None,
    ) -> SchemaT:
        self.calls.append((stage, user))
        if stage not in self.responses:
            raise LLMUnavailableError(f"FakeLLMClient 에 '{stage}' 응답이 없다")
        prepared = self.responses[stage]
        if not isinstance(prepared, schema):
            raise LLMValidationError(f"{stage}: 준비된 응답이 {schema.__name__} 이 아니다")
        return prepared
