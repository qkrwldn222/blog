"""Provider 계층 — 인터페이스 계약, HTTP 부수처리, Fixture 구현."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from market_blog.config import load_config
from market_blog.domain.enums import EventType, SourceTier
from market_blog.providers import (
    Capability,
    FixtureProvider,
    HttpClient,
    MemoryCache,
    ProviderAuthError,
    ProviderDataError,
    ProviderRateLimitError,
    ProviderUnavailableError,
    QuoteDTO,
    RateLimiter,
    build_registry,
    cache_key,
    inspect_providers,
)
from market_blog.providers.cache import FileCache
from market_blog.providers.registry import ProviderRegistry

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "provider"


@pytest.fixture
def provider() -> FixtureProvider:
    return FixtureProvider(FIXTURE_ROOT)


# --- DTO ---


def test_dto_is_frozen_and_rejects_unknown_fields(provider: FixtureProvider):
    quote = provider.quote("NASDAQ:NVDA")
    with pytest.raises(ValidationError):
        quote.price = Decimal("1")  # frozen

    with pytest.raises(ValidationError):
        QuoteDTO(
            provider="x",
            asset_id="a",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            currency="USD",
            price=Decimal("1"),
            unexpected_field="provider 응답을 그대로 흘려보내면 안 된다",
        )


def test_dto_requires_timezone_aware_datetime():
    with pytest.raises(ValidationError):
        QuoteDTO(
            provider="x",
            asset_id="a",
            timestamp=datetime(2026, 1, 1),  # naive
            currency="USD",
            price=Decimal("1"),
        )


def test_quote_keeps_decimal_precision(provider: FixtureProvider):
    quote = provider.quote("NASDAQ:NVDA")
    assert quote.price == Decimal("170.25")
    assert isinstance(quote.price, Decimal)


def test_computed_change_rate_falls_back_to_previous_close(provider: FixtureProvider):
    """제공자가 등락률을 안 줘도 전일 종가로 계산한다."""
    nvda = provider.quote("NASDAQ:NVDA")
    assert nvda.change_rate is None
    assert nvda.computed_change_rate() == pytest.approx(-0.04198, rel=1e-3)

    btc = provider.quote("CRYPTO:BTC")  # 제공자가 직접 준 값은 그대로 쓴다
    assert btc.computed_change_rate() == 0.0415


def test_disclosure_maps_to_event_type(provider: FixtureProvider):
    items = provider.disclosures("NASDAQ:NVDA")
    by_type = {d.doc_type: d.to_event_type() for d in items}
    assert by_type["10-Q"] is EventType.EARNINGS
    assert by_type["8-K"] is EventType.DISCLOSURE


# --- FixtureProvider 동작 계약 ---


def test_candles_sorted_ascending_and_range_filtered(provider: FixtureProvider):
    candles = provider.candles("NASDAQ:NVDA")
    assert [c.timestamp for c in candles] == sorted(c.timestamp for c in candles)

    since = datetime(2026, 9, 15, tzinfo=UTC)
    assert len(provider.candles("NASDAQ:NVDA", start=since)) == 2


def test_disclosures_sorted_desc_and_limited(provider: FixtureProvider):
    items = provider.disclosures("NASDAQ:NVDA")
    assert [d.doc_type for d in items] == ["8-K", "10-Q"]  # 최신순
    assert len(provider.disclosures("NASDAQ:NVDA", limit=1)) == 1


def test_disclosures_filtered_by_period(provider: FixtureProvider):
    since = datetime(2026, 9, 1, tzinfo=UTC)
    assert [d.doc_type for d in provider.disclosures("NASDAQ:NVDA", since=since)] == ["8-K"]


def test_financials_periods_counts_periods_not_rows(provider: FixtureProvider):
    """periods=2 는 "최근 2개 분기"지 "2개 항목"이 아니다."""
    facts = provider.financials("NASDAQ:NVDA", periods=2)
    assert {f.period_label for f in facts} == {"2026-Q2", "2026-Q1"}
    assert len(facts) == 5  # Q2 3항목 + Q1 2항목


def test_financials_give_earnings_delta_inputs(provider: FixtureProvider):
    facts = provider.financials("NASDAQ:NVDA", periods=2)
    revenue = {f.period_label: f.value_num for f in facts if f.predicate == "revenue"}
    assert revenue["2026-Q2"] > revenue["2026-Q1"]  # QoQ 계산 가능


def test_macro_series_sorted_ascending(provider: FixtureProvider):
    points = provider.series("DGS10")
    assert [str(p.value) for p in points] == ["4.12", "4.18", "4.09"]


def test_news_carries_its_own_tier(provider: FixtureProvider):
    """뉴스는 Provider 기본 등급이 아니라 매체 등급을 따른다."""
    item = provider.news("NASDAQ:NVDA")[0]
    assert item.source_tier is SourceTier.A
    assert item.publisher == "Reuters"


def test_unknown_asset_raises_not_supported(provider: FixtureProvider):
    from market_blog.providers import AssetNotSupportedError

    with pytest.raises(AssetNotSupportedError):
        provider.quote("KRX:000000")


def test_fixture_provider_declares_all_capabilities(provider: FixtureProvider):
    for capability in Capability:
        assert provider.supports(capability)


# --- 캐시 ---


def test_memory_cache_expires(monkeypatch):
    now = [1000.0]
    cache = MemoryCache(clock=lambda: now[0])
    cache.set("k", {"v": 1}, ttl=60)
    assert cache.get("k") == {"v": 1}

    now[0] += 61
    assert cache.get("k") is None
    assert len(cache) == 0


def test_zero_ttl_is_not_cached():
    cache = MemoryCache()
    cache.set("k", 1, ttl=0)
    assert cache.get("k") is None


def test_file_cache_survives_new_instance(tmp_path: Path):
    now = [1000.0]
    FileCache(tmp_path, clock=lambda: now[0]).set("k", {"v": 2}, ttl=600)
    assert FileCache(tmp_path, clock=lambda: now[0]).get("k") == {"v": 2}

    now[0] += 601
    assert FileCache(tmp_path, clock=lambda: now[0]).get("k") is None


def test_cache_key_is_param_order_independent():
    assert cache_key("p", "/x", {"a": 1, "b": 2}) == cache_key("p", "/x", {"b": 2, "a": 1})
    assert cache_key("p", "/x", {"a": 1}) != cache_key("p", "/x", {"a": 2})


# --- HTTP 부수처리 ---


def _client(handler, **kwargs) -> HttpClient:
    """실제 네트워크 없이 HttpClient 를 만든다."""
    kwargs.setdefault("sleep", lambda _s: None)
    return HttpClient(
        "test",
        "https://example.invalid",
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def test_http_retries_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    assert _client(handler).get_json("/data") == {"ok": True}
    assert len(calls) == 3


def test_http_gives_up_after_retries():
    client = _client(lambda request: httpx.Response(503), retries=2)
    with pytest.raises(ProviderUnavailableError):
        client.get_json("/data")


def test_http_auth_error_is_not_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401)

    with pytest.raises(ProviderAuthError):
        _client(handler).get_json("/data")
    assert len(calls) == 1  # 키 문제는 재시도 무의미


def test_http_rate_limit_is_classified():
    with pytest.raises(ProviderRateLimitError):
        _client(lambda request: httpx.Response(429), retries=0).get_json("/data")


def test_http_bad_json_is_data_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>")

    with pytest.raises(ProviderDataError):
        _client(handler, retries=0).get_json("/data")


def test_http_timeout_becomes_provider_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(ProviderUnavailableError):
        _client(handler, retries=0).get_json("/data")


def test_http_cache_prevents_second_call():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={"n": len(calls)})

    client = _client(handler, cache=MemoryCache())
    assert client.get_json("/q", {"s": "NVDA"}, ttl=60) == {"n": 1}
    assert client.get_json("/q", {"s": "NVDA"}, ttl=60) == {"n": 1}
    assert len(calls) == 1

    client.get_json("/q", {"s": "AMD"}, ttl=60)  # 다른 파라미터는 별도 호출
    assert len(calls) == 2


def test_http_backoff_grows_and_is_capped():
    client = _client(
        lambda request: httpx.Response(200, json={}), backoff_base=0.5, backoff_max=2.0
    )
    assert [client._backoff(i) for i in range(5)] == [0.5, 1.0, 2.0, 2.0, 2.0]


def test_rate_limiter_waits_between_calls():
    slept: list[float] = []
    now = [0.0]

    def fake_sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(per_second=2, clock=lambda: now[0], sleep=fake_sleep)
    limiter.wait()  # 첫 호출은 즉시
    assert slept == []

    limiter.wait()  # 0.5초 간격 강제
    assert slept == [pytest.approx(0.5)]


def test_rate_limiter_uses_strictest_limit():
    limiter = RateLimiter(per_second=10, per_minute=6)  # 분당 6회 == 10초 간격
    assert limiter.min_interval == 10.0


def test_rate_limiter_noop_when_unset():
    limiter = RateLimiter(sleep=lambda s: pytest.fail("기다리면 안 된다"))
    limiter.wait()
    limiter.wait()


# --- Registry ---


def test_inspect_providers_reports_missing_keys(monkeypatch):
    """키가 없으면 ready=False 이고, 어떤 키가 없는지 알려준다 (값은 노출 안 함)."""
    monkeypatch.setattr("market_blog.providers.registry.resolve_secret", lambda name: None)
    statuses = {s.name: s for s in inspect_providers(load_config())}

    assert statuses["dart"].enabled and not statuses["dart"].ready
    assert statuses["dart"].missing_secrets == ("DART_API_KEY",)
    assert statuses["upbit"].ready  # 인증 불필요
    assert not statuses["kis"].enabled  # 설정에서 비활성


def test_inspect_providers_ready_when_keys_present(monkeypatch):
    monkeypatch.setattr("market_blog.providers.registry.resolve_secret", lambda name: "value")
    statuses = {s.name: s for s in inspect_providers(load_config())}
    assert statuses["dart"].ready
    assert statuses["sec"].ready


def test_registry_routes_by_capability(provider: FixtureProvider):
    registry = ProviderRegistry([provider])
    assert registry.first_for(Capability.DISCLOSURE) is provider
    assert registry.get("fixture") is provider
    assert len(registry.for_capability(Capability.MACRO)) == 1


def test_registry_returns_none_for_unavailable_capability():
    """Provider 가 없으면 예외가 아니라 None. 호출자가 수집을 건너뛴다."""
    assert ProviderRegistry().first_for(Capability.QUOTE) is None


def test_build_registry_skips_unimplemented_adapters(monkeypatch):
    """아직 Adapter 가 없는 Provider(crypto_global 등)는 등록되지 않는다."""
    monkeypatch.setattr("market_blog.providers.registry.resolve_secret", lambda name: "value")
    registry = build_registry(load_config())
    assert "crypto_global" not in {p.name for p in registry.all()}
    registry.close()


def test_build_registry_fixture_fallback():
    registry = build_registry(load_config(), use_fixture_fallback=True, fixture_root=FIXTURE_ROOT)
    assert registry.first_for(Capability.QUOTE) is not None
