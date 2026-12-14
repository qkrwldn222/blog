"""Provider Registry.

`config/sources.yaml` 을 읽어 쓸 수 있는 Provider 만 등록하고, Capability 로 라우팅한다.
상위 계층은 "DART 를 쓴다"가 아니라 "DISCLOSURE 를 줄 수 있는 Provider 를 달라"고 요청한다.

키가 없거나 비활성인 Provider 는 조용히 빠진다.
그 자리를 Fixture 로 메울지는 호출자가 정한다 (`use_fixture_fallback`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from market_blog.config import AppConfig, get_config, project_path, resolve_secret
from market_blog.providers.base import Capability, Provider
from market_blog.providers.cache import Cache, MemoryCache
from market_blog.providers.codes import CodeResolver
from market_blog.providers.coingecko import CoinGeckoProvider
from market_blog.providers.dart import DartProvider
from market_blog.providers.finnhub import FinnhubProvider
from market_blog.providers.fixture import FixtureProvider
from market_blog.providers.fred import FredProvider
from market_blog.providers.http import HttpClient, RateLimiter
from market_blog.providers.kis import KisProvider
from market_blog.providers.kis_auth import KisAuth
from market_blog.providers.sec import SecProvider
from market_blog.providers.upbit import UpbitProvider

DEFAULT_FIXTURE_ROOT = project_path("tests", "fixtures", "provider")

# Provider 별로 반드시 있어야 하는 비밀값 (config 의 *_env 키 이름)
REQUIRED_SECRET_KEYS: dict[str, tuple[str, ...]] = {
    "dart": ("api_key_env",),
    "fred": ("api_key_env",),
    "sec": ("user_agent_env",),
    "kis": ("app_key_env", "app_secret_env"),
    "upbit": (),  # Quotation API 는 인증 없이 조회 가능
    "crypto_global": (),
    "finnhub": ("api_key_env",),
}


@dataclass(frozen=True)
class ProviderStatus:
    """왜 이 Provider 를 쓰거나 못 쓰는지."""

    name: str
    enabled: bool
    ready: bool
    reason: str = ""
    missing_secrets: tuple[str, ...] = field(default_factory=tuple)


def inspect_providers(config: AppConfig | None = None) -> list[ProviderStatus]:
    """설정된 Provider 들의 사용 가능 여부를 점검한다. 비밀값은 노출하지 않는다."""
    cfg = config or get_config()
    statuses: list[ProviderStatus] = []

    for name, spec in (cfg.sources.get("providers") or {}).items():
        enabled = bool(spec.get("enabled"))
        missing = tuple(
            spec[key]
            for key in REQUIRED_SECRET_KEYS.get(name, ())
            if spec.get(key) and not resolve_secret(spec[key])
        )
        if not enabled:
            statuses.append(ProviderStatus(name, False, False, "설정에서 비활성"))
        elif missing:
            statuses.append(
                ProviderStatus(name, True, False, "필요한 키 없음", missing_secrets=missing)
            )
        else:
            statuses.append(ProviderStatus(name, True, True, "사용 가능"))

    return statuses


class ProviderRegistry:
    """이름/기능으로 Provider 를 찾는다."""

    def __init__(self, providers: list[Provider] | None = None) -> None:
        self._providers: dict[str, Provider] = {}
        for provider in providers or []:
            self.register(provider)

    def register(self, provider: Provider) -> None:
        self._providers[provider.name] = provider

    def get(self, name: str) -> Provider | None:
        return self._providers.get(name)

    def all(self) -> list[Provider]:
        return list(self._providers.values())

    def for_capability(self, capability: Capability) -> list[Provider]:
        return [p for p in self._providers.values() if p.supports(capability)]

    def first_for(self, capability: Capability) -> Provider | None:
        """해당 기능을 가진 첫 Provider. 없으면 None — 호출자가 수집을 건너뛴다.

        주의: Provider 마다 다루는 자산이 다르다. 특정 자산의 데이터가 필요하면
        `first_for` 가 아니라 `try_each` 를 써야 한다 — 첫 Provider 가 그 자산을
        모르면 다음을 시도해야 하기 때문이다.
        """
        return next(iter(self.for_capability(capability)), None)

    def try_each(self, capability: Capability, call):  # noqa: ANN001
        """해당 기능을 가진 Provider 를 차례로 시도한다.

        `AssetNotSupportedError` 는 "이 Provider 가 다루지 않는 자산"이라는 뜻이므로
        다음 Provider 로 넘어간다. 그 외 오류는 그대로 올린다 — 네트워크 장애를
        "지원하지 않음"으로 잘못 읽으면 조용히 데이터가 비어버린다.

        모두 실패하면 마지막 AssetNotSupportedError 를 올린다.
        """
        from market_blog.providers.errors import AssetNotSupportedError

        last: AssetNotSupportedError | None = None
        for provider in self.for_capability(capability):
            try:
                return provider, call(provider)
            except AssetNotSupportedError as exc:
                last = exc
                continue
        if last is not None:
            raise last
        return None, None

    def close(self) -> None:
        for provider in self._providers.values():
            provider.close()

    def __len__(self) -> int:
        return len(self._providers)


def build_http_client(
    name: str,
    spec: dict[str, Any],
    *,
    cache: Cache | None = None,
    headers: dict[str, str] | None = None,
    http_defaults: dict[str, Any] | None = None,
) -> HttpClient:
    """`config/sources.yaml` 의 Provider 설정으로 HttpClient 를 만든다."""
    http_cfg = http_defaults or {}
    return HttpClient(
        name,
        spec["base_url"],
        timeout=float(spec.get("timeout_sec", 15)),
        retries=int(http_cfg.get("retries", 3)),
        backoff_base=float(http_cfg.get("backoff_base_sec", 0.5)),
        backoff_max=float(http_cfg.get("backoff_max_sec", 8.0)),
        headers=headers,
        cache=cache if cache is not None else MemoryCache(),
        rate_limiter=RateLimiter(
            per_second=spec.get("rate_limit_per_second"),
            per_minute=spec.get("rate_limit_per_minute"),
        ),
    )


@dataclass
class _BuildContext:
    """Adapter 팩토리가 공유하는 설정 묶음."""

    config: AppConfig
    resolver: CodeResolver | None = None
    cache: Cache | None = None

    def spec(self, name: str) -> dict[str, Any]:
        return (self.config.sources.get("providers") or {})[name]

    def http_defaults(self) -> dict[str, Any]:
        return self.config.sources.get("http") or {}

    def ttl(self, key: str, default: float) -> float:
        return float((self.config.sources.get("cache_ttl_sec") or {}).get(key, default))

    def client(self, name: str, headers: dict[str, str] | None = None) -> HttpClient:
        return build_http_client(
            name,
            self.spec(name),
            cache=self.cache,
            headers=headers,
            http_defaults=self.http_defaults(),
        )


def _build_upbit(ctx: _BuildContext) -> Provider:
    return UpbitProvider(
        ctx.client("upbit"),
        quote_ttl=ctx.ttl("quote", 45),
        candle_ttl=ctx.ttl("daily_candle", 600),
        resolver=ctx.resolver,
    )


def _build_finnhub(ctx: _BuildContext) -> Provider:
    spec = ctx.spec("finnhub")
    return FinnhubProvider(
        ctx.client("finnhub"),
        api_key=resolve_secret(spec["api_key_env"]) or "",
        quote_ttl=ctx.ttl("quote", 60),
        resolver=ctx.resolver,
        config=ctx.config,
    )


def _build_coingecko(ctx: _BuildContext) -> Provider:
    # 무료 플랜은 키가 필요 없다 — 있으면 헤더로 붙는다.
    spec = ctx.spec("crypto_global")
    key = resolve_secret(spec.get("api_key_env", "")) if spec.get("api_key_env") else None
    headers = {"x-cg-demo-api-key": key} if key else None
    return CoinGeckoProvider(
        ctx.client("crypto_global", headers=headers),
        quote_ttl=ctx.ttl("quote", 60),
        candle_ttl=ctx.ttl("daily_candle", 900),
        resolver=ctx.resolver,
    )


def _build_fred(ctx: _BuildContext) -> Provider:
    spec = ctx.spec("fred")
    return FredProvider(
        ctx.client("fred"),
        api_key=resolve_secret(spec["api_key_env"]) or "",
        ttl=ctx.ttl("macro_series", 3600),
    )


def _build_sec(ctx: _BuildContext) -> Provider:
    spec = ctx.spec("sec")
    # SEC automated access 정책 — 연락 가능한 User-Agent 가 없으면 차단된다.
    user_agent = resolve_secret(spec["user_agent_env"]) or ""
    return SecProvider(
        ctx.client("sec", headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}),
        resolver=ctx.resolver,
        disclosure_ttl=ctx.ttl("disclosure_list", 300),
        financials_ttl=ctx.ttl("historical_financials", 86400),
    )


def _build_dart(ctx: _BuildContext) -> Provider:
    spec = ctx.spec("dart")
    return DartProvider(
        ctx.client("dart"),
        api_key=resolve_secret(spec["api_key_env"]) or "",
        resolver=ctx.resolver,
        disclosure_ttl=ctx.ttl("disclosure_list", 300),
        financials_ttl=ctx.ttl("historical_financials", 86400),
    )


def _build_kis(ctx: _BuildContext) -> Provider:
    spec = ctx.spec("kis")
    cache_path = spec.get("token_cache")
    auth = KisAuth(
        base_url=spec["base_url"],
        app_key=resolve_secret(spec["app_key_env"]) or "",
        app_secret=resolve_secret(spec["app_secret_env"]) or "",
        cache_path=project_path(str(cache_path)) if cache_path else None,
        timeout=float(spec.get("timeout_sec", 15)),
    )
    return KisProvider(
        ctx.client("kis"),
        auth,
        resolver=ctx.resolver,
        quote_ttl=ctx.ttl("quote", 45),
        candle_ttl=ctx.ttl("daily_candle", 600),
    )


# 실제 Adapter 등록표.
_ADAPTERS: dict[str, Callable[[_BuildContext], Provider]] = {
    "upbit": _build_upbit,
    "crypto_global": _build_coingecko,
    "finnhub": _build_finnhub,
    "fred": _build_fred,
    "sec": _build_sec,
    "dart": _build_dart,
    "kis": _build_kis,
}


def build_registry(
    config: AppConfig | None = None,
    *,
    use_fixture_fallback: bool = False,
    fixture_only: bool = False,
    fixture_root: Path | None = None,
    resolver: CodeResolver | None = None,
    cache: Cache | None = None,
) -> ProviderRegistry:
    """설정과 보유 키에 따라 Registry 를 만든다.

    키가 없거나 비활성인 Provider 는 조용히 빠진다 — 그 기능은 수집 단계에서 건너뛴다.

    `fixture_only` 는 실제 Provider 를 아예 쓰지 않는다 (재현 가능한 개발/디버깅용).
    `use_fixture_fallback` 은 쓸 수 있는 Provider 가 하나도 없을 때만 Fixture 를 넣는다.
    """
    cfg = config or get_config()
    if fixture_only:
        return ProviderRegistry([FixtureProvider(fixture_root or DEFAULT_FIXTURE_ROOT)])

    ctx = _BuildContext(config=cfg, resolver=resolver, cache=cache)
    registry = ProviderRegistry()

    for status in inspect_providers(cfg):
        if not status.ready:
            continue
        factory = _ADAPTERS.get(status.name)
        if factory is None:
            continue  # 아직 구현되지 않은 Adapter
        registry.register(factory(ctx))

    if use_fixture_fallback and len(registry) == 0:
        registry.register(FixtureProvider(fixture_root or DEFAULT_FIXTURE_ROOT))

    return registry
