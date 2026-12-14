"""KIS Adapter (Phase B) — 국내/해외 주식 시세.

서비스 신청 전이라 실호출은 못 한다. 저장된 응답으로 계약을 고정해 두고,
키가 생기면 `--integration` 으로 실제 연동만 확인하면 되도록 한다.
"""

from __future__ import annotations

import json
import os
from datetime import UTC
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from market_blog.providers import (
    HttpClient,
    KisAuth,
    KisProvider,
    KisToken,
    MemoryCache,
    ProviderAuthError,
    ProviderDataError,
)
from market_blog.providers.codes import AssetNotSupportedError, StaticCodeResolver

FIXTURES = Path(__file__).parent / "fixtures" / "kis"
KST = ZoneInfo("Asia/Seoul")
NEW_YORK = ZoneInfo("America/New_York")


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def routed_client(routes: dict[str, object], provider: str = "kis", **kwargs) -> HttpClient:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        for path, payload in routes.items():
            if request.url.path.startswith(path):
                if isinstance(payload, int):
                    return httpx.Response(payload)
                return httpx.Response(200, json=payload)
        return httpx.Response(404, json={"error": f"no route: {request.url.path}"})

    http = HttpClient(
        provider,
        "https://openapi.invalid",
        transport=httpx.MockTransport(handler),
        sleep=lambda _s: None,
        cache=MemoryCache(),
        **kwargs,
    )
    http.requests = seen
    return http


def fake_auth(*, clock=None, cache_path: Path | None = None, token_response=None) -> KisAuth:
    payload = token_response if token_response is not None else load("token")

    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(payload, int):
            return httpx.Response(payload, json={"msg1": "거부"})
        return httpx.Response(200, json=payload)

    return KisAuth(
        base_url="https://openapi.invalid",
        app_key="app-key",
        app_secret="app-secret",
        cache_path=cache_path,
        transport=httpx.MockTransport(handler),
        clock=clock or (lambda: 1_000_000.0),
    )


CODES = StaticCodeResolver({"NASDAQ:NVDA": {"kis_exchange": "NAS"}})


# =====================================================================
# 토큰 — KIS 만의 제약
# =====================================================================


def test_token_is_issued_and_reused():
    """토큰 발급도 호출 한도에 포함된다 — 매번 새로 받으면 안 된다."""
    auth = fake_auth()
    first = auth.access_token()
    second = auth.access_token()

    assert first == second
    assert first.startswith("eyJ")


def test_token_is_refreshed_before_expiry():
    """만료 직전에 쓰다 실패하지 않도록 미리 갱신한다."""
    now = [1_000_000.0]
    auth = fake_auth(clock=lambda: now[0])
    auth.access_token()

    # 유효기간 86400초, 갱신 여유 600초
    now[0] += 86_400 - 300
    assert not auth._token.is_valid(now[0])


def test_token_survives_process_restart(tmp_path: Path):
    """프로세스가 끝나도 토큰을 재사용한다."""
    cache = tmp_path / "kis_token.json"
    first = fake_auth(cache_path=cache).access_token()

    reloaded = fake_auth(cache_path=cache, token_response=500)
    assert reloaded.access_token() == first  # 재발급하지 않았다


def test_token_file_is_owner_only(tmp_path: Path):
    """토큰은 비밀값이다."""
    cache = tmp_path / "kis_token.json"
    fake_auth(cache_path=cache).access_token()
    assert oct(cache.stat().st_mode)[-3:] == "600"


def test_missing_credentials_fail_clearly():
    auth = KisAuth(base_url="https://x", app_key="", app_secret="")
    with pytest.raises(ProviderAuthError, match="KIS_APP_KEY"):
        auth.access_token()


def test_rejected_credentials_raise_auth_error():
    with pytest.raises(ProviderAuthError):
        fake_auth(token_response=403).access_token()


def test_headers_carry_tr_id():
    """KIS 는 요청마다 tr_id 로 어떤 API 인지 알린다."""
    headers = fake_auth().headers("FHKST01010100")

    assert headers["tr_id"] == "FHKST01010100"
    assert headers["authorization"].startswith("Bearer ")
    assert headers["appkey"] == "app-key"


def test_corrupt_token_cache_is_ignored(tmp_path: Path):
    cache = tmp_path / "kis_token.json"
    cache.write_text("깨진 JSON")
    assert fake_auth(cache_path=cache).access_token().startswith("eyJ")


def test_token_without_expiry_is_conservative():
    """expires_in 이 없으면 보수적으로 잡는다 — 만료된 토큰을 오래 쓰는 것보다 낫다."""
    auth = fake_auth(token_response={"access_token": "t"})
    auth.access_token()
    assert auth._token.expires_at == pytest.approx(1_000_000.0 + 3600)


def test_token_roundtrip():
    token = KisToken(access_token="abc", expires_at=123.0)
    assert KisToken.from_dict(token.to_dict()) == token
    assert KisToken.from_dict({}) is None


# =====================================================================
# 국내 시세
# =====================================================================


@pytest.fixture
def domestic() -> KisProvider:
    return KisProvider(
        routed_client(
            {
                "/uapi/domestic-stock/v1/quotations/inquire-price": load("domestic_quote"),
                "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice": load(
                    "domestic_candles"
                ),
            }
        ),
        fake_auth(),
    )


def test_domestic_quote_is_normalized(domestic: KisProvider):
    quote = domestic.quote("KRX:005930")

    assert quote.asset_id == "KRX:005930"
    assert quote.price == Decimal("71400")
    assert quote.previous_close == Decimal("73200")
    assert quote.currency == "KRW"
    assert quote.source_tier.value == "S"


def test_domestic_change_rate_is_converted_to_ratio(domestic: KisProvider):
    """KIS 는 등락률을 퍼센트(-2.46)로 준다. 우리 내부 표현은 비율(-0.0246)이다.

    그대로 쓰면 -246% 하락으로 읽혀 Surprise Detector 가 매번 발동한다.
    """
    assert domestic.quote("KRX:005930").change_rate == pytest.approx(-0.0246)


def test_domestic_candles_sorted_ascending(domestic: KisProvider):
    candles = domestic.candles("KRX:005930")

    assert [str(c.close) for c in candles] == ["72500", "73200", "71400"]
    assert candles[0].timestamp < candles[-1].timestamp
    assert candles[0].timestamp.tzinfo is not None


def test_domestic_candle_dates_are_korean_time(domestic: KisProvider):
    candle = domestic.candles("KRX:005930")[-1]
    assert candle.timestamp.astimezone(KST).strftime("%Y%m%d") == "20260917"


def test_domestic_request_carries_stock_code(domestic: KisProvider):
    domestic.quote("KRX:005930")
    request = domestic._http.requests[0]
    assert request.url.params["FID_INPUT_ISCD"] == "005930"
    assert request.headers["tr_id"] == "FHKST01010100"


# =====================================================================
# 해외 시세
# =====================================================================


@pytest.fixture
def overseas() -> KisProvider:
    return KisProvider(
        routed_client(
            {
                "/uapi/overseas-price/v1/quotations/price": load("overseas_quote"),
                "/uapi/overseas-price/v1/quotations/dailyprice": load("overseas_candles"),
            }
        ),
        fake_auth(),
        resolver=CODES,
    )


def test_overseas_quote_uses_different_field_names(overseas: KisProvider):
    """해외는 `last`/`base`, 국내는 `stck_prpr`/`stck_sdpr` 로 키가 다르다."""
    quote = overseas.quote("NASDAQ:NVDA")

    assert quote.price == Decimal("170.2500")
    assert quote.previous_close == Decimal("177.7100")
    assert quote.currency == "USD"
    assert quote.change_rate == pytest.approx(-0.042)


def test_overseas_request_carries_exchange_code(overseas: KisProvider):
    overseas.quote("NASDAQ:NVDA")
    request = overseas._http.requests[0]

    assert request.url.params["EXCD"] == "NAS"
    assert request.url.params["SYMB"] == "NVDA"


def test_exchange_code_derived_from_venue():
    provider = KisProvider(routed_client({}), fake_auth())
    assert provider._exchange_code("NYSE:TSM") == "NYS"


def test_unknown_exchange_is_rejected():
    provider = KisProvider(routed_client({}), fake_auth())
    with pytest.raises(AssetNotSupportedError, match="거래소"):
        provider._exchange_code("CRYPTO:BTC")


def test_overseas_candles_use_exchange_timezone(overseas: KisProvider):
    candle = overseas.candles("NASDAQ:NVDA")[-1]
    assert candle.timestamp.astimezone(NEW_YORK).strftime("%Y%m%d") == "20260916"


def test_overseas_candles_sorted_ascending(overseas: KisProvider):
    closes = [str(c.close) for c in overseas.candles("NASDAQ:NVDA")]
    assert closes == ["174.5000", "177.7100", "170.2500"]


# =====================================================================
# 오류 처리 — KIS 는 HTTP 200 으로 실패를 알린다
# =====================================================================


def test_body_error_code_becomes_data_error():
    provider = KisProvider(
        routed_client(
            {"/uapi/domestic-stock": load("error_invalid_code")},
        ),
        fake_auth(),
    )
    with pytest.raises(ProviderDataError, match="rt_cd=1"):
        provider.quote("KRX:005930")


def test_error_message_is_surfaced():
    provider = KisProvider(routed_client({"/uapi": load("error_invalid_code")}), fake_auth())
    with pytest.raises(ProviderDataError, match="모의투자"):
        provider.quote("KRX:005930")


def test_empty_output_is_data_error():
    provider = KisProvider(routed_client({"/uapi": {"rt_cd": "0", "output": {}}}), fake_auth())
    with pytest.raises(ProviderDataError):
        provider.quote("KRX:005930")


def test_unsupported_interval_is_rejected():
    provider = KisProvider(routed_client({}), fake_auth())
    with pytest.raises(AssetNotSupportedError, match="일봉"):
        provider.candles("KRX:005930", interval="1h")


def test_malformed_asset_id_is_rejected():
    provider = KisProvider(routed_client({}), fake_auth())
    with pytest.raises(AssetNotSupportedError):
        provider.quote("005930")


# =====================================================================
# Registry 연결
# =====================================================================


def test_kis_fills_the_stock_quote_gap(monkeypatch):
    """KIS 가 붙으면 국내·미국 주식에 시세 Provider 가 생긴다."""
    from market_blog.config import load_config
    from market_blog.providers import Capability
    from market_blog.providers.registry import build_registry

    cfg = load_config()
    cfg.sources["providers"]["kis"]["enabled"] = True
    monkeypatch.setattr("market_blog.providers.registry.resolve_secret", lambda name: "value")

    registry = build_registry(cfg)
    quote_providers = {p.name for p in registry.for_capability(Capability.QUOTE)}

    assert "kis" in quote_providers
    registry.close()


def test_kis_stays_out_while_disabled():
    """서비스 신청 전에는 설정이 꺼져 있어 조용히 빠진다."""
    from market_blog.config import load_config
    from market_blog.providers.registry import build_registry

    registry = build_registry(load_config())
    assert registry.get("kis") is None
    registry.close()


# =====================================================================
# Integration (서비스 신청 후)
# =====================================================================


@pytest.mark.integration
@pytest.mark.skipif(
    os.environ.get("RUN_INTEGRATION") != "1" or not os.environ.get("KIS_APP_KEY"),
    reason="RUN_INTEGRATION=1 + KIS_APP_KEY 필요",
)
def test_kis_live_quote():
    """서비스 신청 후 이 테스트로 실제 연동을 확인한다."""
    from market_blog.config import load_config
    from market_blog.providers.registry import _build_kis, _BuildContext

    cfg = load_config()
    cfg.sources["providers"]["kis"]["enabled"] = True
    provider = _build_kis(_BuildContext(config=cfg))

    quote = provider.quote("KRX:005930")
    assert quote.price > 0
    assert quote.currency == "KRW"
    assert quote.timestamp.tzinfo is not None
    provider.close()


def test_utc_import_is_used():
    """헬퍼가 tz-aware 시각만 만드는지 (naive 가 들어가면 저장에서 막힌다)."""
    from market_blog.providers.kis import _parse_day

    parsed = _parse_day("20260917", KST, "kis")
    assert parsed.tzinfo is not None
    assert parsed.astimezone(UTC).tzinfo is UTC


# =====================================================================
# Provider 라우팅 — 여러 시세 Provider 가 공존할 때
# =====================================================================


def test_scanner_finds_the_provider_that_handles_each_asset(session, tmp_path):
    """Upbit 은 코인만, KIS 는 주식만 다룬다.

    첫 Provider 만 보면 그것이 모르는 자산은 영영 수집되지 않는다 —
    Provider 가 하나일 때는 드러나지 않는 결함이다.
    """
    from market_blog.collectors import MarketScanner, sync_watchlist
    from market_blog.config import load_config
    from market_blog.providers import UpbitProvider
    from market_blog.providers.registry import ProviderRegistry
    from market_blog.repository.assets import PriceRepository

    upbit = UpbitProvider(routed_client({"/ticker": load_upbit_ticker()}, "upbit"))
    kis = KisProvider(
        routed_client(
            {
                "/uapi/domestic-stock/v1/quotations/inquire-price": load("domestic_quote"),
                "/uapi/overseas-price/v1/quotations/price": load("overseas_quote"),
            }
        ),
        fake_auth(),
        resolver=CODES,
    )

    cfg = load_config()
    sync_watchlist(session, cfg)
    # Upbit 을 먼저 등록한다 — 주식 조회가 여기서 막히면 안 된다.
    registry = ProviderRegistry([upbit, kis])
    MarketScanner(session, registry, cfg).scan("all")

    prices = PriceRepository(session)
    assert prices.latest("KRX:005930", interval="quote") is not None  # KIS 가 처리
    assert prices.latest("CRYPTO:BTC", interval="quote") is not None  # Upbit 이 처리


def test_try_each_raises_when_nothing_handles_the_asset():
    from market_blog.providers import Capability
    from market_blog.providers.registry import ProviderRegistry

    kis = KisProvider(routed_client({}), fake_auth())
    registry = ProviderRegistry([kis])

    with pytest.raises(AssetNotSupportedError):
        registry.try_each(Capability.QUOTE, lambda p: p.quote("CRYPTO:BTC"))


def test_try_each_does_not_swallow_real_failures():
    """네트워크 장애를 '지원하지 않음' 으로 읽으면 조용히 데이터가 비어버린다."""
    from market_blog.providers import Capability, ProviderUnavailableError
    from market_blog.providers.registry import ProviderRegistry

    broken = KisProvider(routed_client({"/uapi": 503}, retries=0), fake_auth())
    registry = ProviderRegistry([broken])

    with pytest.raises(ProviderUnavailableError):
        registry.try_each(Capability.QUOTE, lambda p: p.quote("KRX:005930"))


def test_try_each_returns_nothing_when_no_provider_has_the_capability():
    from market_blog.providers import Capability
    from market_blog.providers.registry import ProviderRegistry

    provider, result = ProviderRegistry().try_each(Capability.QUOTE, lambda p: None)
    assert provider is None and result is None


def load_upbit_ticker() -> list:
    path = Path(__file__).parent / "fixtures" / "upbit" / "ticker_krw_btc.json"
    return json.loads(path.read_text(encoding="utf-8"))
