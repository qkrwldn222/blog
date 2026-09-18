"""실제 Provider Adapter — 저장된 API 응답으로 검증.

CI 가 외부 API 에 의존하지 않도록 모든 테스트가 fixture 로 돈다 (설계서 §68).
실제 호출이 필요한 검증은 `@pytest.mark.integration` 이며 키가 없으면 skip 된다.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from market_blog.providers import (
    Capability,
    HttpClient,
    MemoryCache,
    ProviderAuthError,
    ProviderRateLimitError,
)
from market_blog.providers.codes import (
    AssetNotSupportedError,
    StaticCodeResolver,
    require_code,
)
from market_blog.providers.dart import DartProvider, _parse_amount, _parse_kst_date, _period_end
from market_blog.providers.fred import FredProvider
from market_blog.providers.sec import SecProvider, _unzip_columns
from market_blog.providers.upbit import UpbitProvider

FIXTURES = Path(__file__).parent / "fixtures"
KST = ZoneInfo("Asia/Seoul")

CODES = StaticCodeResolver(
    {
        "NASDAQ:NVDA": {"sec_cik": "1045810"},
        "KRX:005930": {"dart": "00126380"},
    }
)


def load(*parts: str) -> object:
    return json.loads((FIXTURES.joinpath(*parts)).read_text(encoding="utf-8"))


def client(routes: dict[str, object], provider: str = "test", **kwargs) -> HttpClient:
    """경로 → 응답 매핑으로 HttpClient 를 만든다. 호출 경로도 기록한다."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        for path, payload in routes.items():
            if request.url.path.startswith(path):
                if isinstance(payload, int):
                    return httpx.Response(payload)
                return httpx.Response(200, json=payload)
        return httpx.Response(404, json={"error": f"no route for {request.url.path}"})

    http = HttpClient(
        provider,
        "https://example.invalid",
        transport=httpx.MockTransport(handler),
        sleep=lambda _s: None,
        cache=MemoryCache(),
        **kwargs,
    )
    http.requests = seen  # 테스트에서 호출 내역 확인용
    return http


# =====================================================================
# Upbit
# =====================================================================


@pytest.fixture
def upbit() -> UpbitProvider:
    return UpbitProvider(
        client(
            {
                "/ticker": load("upbit", "ticker_krw_btc.json"),
                "/candles/days": load("upbit", "candles_days_krw_btc.json"),
            },
            "upbit",
        )
    )


def test_upbit_market_code_conversion(upbit: UpbitProvider):
    assert upbit.market_code("CRYPTO:BTC") == "KRW-BTC"
    with pytest.raises(AssetNotSupportedError):
        upbit.market_code("NASDAQ:NVDA")


def test_upbit_quote_normalizes_response(upbit: UpbitProvider):
    quote = upbit.quote("CRYPTO:BTC")
    assert quote.asset_id == "CRYPTO:BTC"
    assert quote.price == Decimal("158420000")
    assert quote.previous_close == Decimal("152100000")
    assert quote.currency == "KRW"
    assert quote.source_tier.value == "S"  # 거래소 공식 데이터
    # timestamp(ms) → tz-aware UTC
    assert quote.timestamp.tzinfo is UTC
    assert quote.timestamp.year == 2026


def test_upbit_uses_signed_change_rate():
    """`change_rate` 는 절대값이라 하락장을 상승으로 읽게 된다. signed 를 써야 한다."""
    payload = load("upbit", "ticker_krw_btc.json")
    payload[0]["change"] = "FALL"
    payload[0]["change_rate"] = 0.0415516108
    payload[0]["signed_change_rate"] = -0.0415516108

    provider = UpbitProvider(client({"/ticker": payload}, "upbit"))
    assert provider.quote("CRYPTO:BTC").change_rate == pytest.approx(-0.04155, rel=1e-3)


def test_upbit_candles_sorted_ascending(upbit: UpbitProvider):
    candles = upbit.candles("CRYPTO:BTC")
    assert [str(c.close) for c in candles] == ["150800000", "152100000"]  # 오래된 것부터
    assert candles[0].timestamp < candles[1].timestamp
    assert candles[0].timestamp.tzinfo is UTC


def test_upbit_rejects_unknown_interval(upbit: UpbitProvider):
    with pytest.raises(AssetNotSupportedError):
        upbit.candles("CRYPTO:BTC", interval="3s")


def test_upbit_empty_ticker_is_data_error():
    from market_blog.providers import ProviderDataError

    provider = UpbitProvider(client({"/ticker": []}, "upbit"))
    with pytest.raises(ProviderDataError):
        provider.quote("CRYPTO:BTC")


# =====================================================================
# FRED
# =====================================================================


@pytest.fixture
def fred() -> FredProvider:
    return FredProvider(
        client(
            {
                "/series/observations": load("fred", "observations_dgs10.json"),
                "/series": load("fred", "series_dgs10.json"),
            },
            "fred",
        ),
        api_key="test-key",
    )


def test_fred_skips_missing_observations(fred: FredProvider):
    """결측치는 '.' 로 온다. 없는 수치를 만들어내지 않고 건너뛴다."""
    points = fred.series("DGS10")
    assert [str(p.value) for p in points] == ["4.12", "4.18", "4.09"]  # '.' 하나 제외
    assert all(p.observed_at.tzinfo is UTC for p in points)


def test_fred_sorted_ascending_with_metadata(fred: FredProvider):
    points = fred.series("DGS10")
    assert points == sorted(points, key=lambda p: p.observed_at)
    assert "10-Year" in points[0].title
    assert points[0].unit == "%"
    assert points[0].source_url == "https://fred.stlouisfed.org/series/DGS10"


def test_fred_series_metadata_is_fetched_once(fred: FredProvider):
    fred.series("DGS10")
    fred.series("DGS10")
    meta_calls = [r for r in fred._http.requests if r.url.path.endswith("/series")]
    assert len(meta_calls) == 1  # 제목은 캐시된다


def test_fred_survives_missing_metadata():
    """시리즈 제목을 못 가져와도 관측치는 버리지 않는다."""
    provider = FredProvider(
        client(
            {
                "/series/observations": load("fred", "observations_dgs10.json"),
                "/series": 404,
            },
            "fred",
            retries=0,
        ),
        api_key="k",
    )
    points = provider.series("DGS10")
    assert len(points) == 3
    assert points[0].title is None


def test_fred_passes_observation_start(fred: FredProvider):
    fred.series("DGS10", since=datetime(2026, 9, 15, tzinfo=UTC))
    request = next(r for r in fred._http.requests if "observations" in r.url.path)
    assert request.url.params["observation_start"] == "2026-09-15"


# =====================================================================
# SEC
# =====================================================================


@pytest.fixture
def sec() -> SecProvider:
    return SecProvider(
        client(
            {
                "/submissions": load("sec", "submissions_nvda.json"),
                "/api/xbrl/companyfacts": load("sec", "companyfacts_nvda.json"),
            },
            "sec",
        ),
        resolver=CODES,
    )


def test_sec_cik_is_zero_padded(sec: SecProvider):
    assert sec.cik("NASDAQ:NVDA") == "0001045810"


def test_sec_requires_cik_mapping(sec: SecProvider):
    with pytest.raises(AssetNotSupportedError):
        sec.cik("NASDAQ:AMD")


def test_unzip_columns_handles_columnar_format():
    """submissions 의 filings.recent 는 열 지향이라 인덱스로 묶어야 한다."""
    rows = _unzip_columns({"form": ["10-Q", "8-K"], "filingDate": ["2026-08-27", "2026-09-03"]})
    assert rows == [
        {"form": "10-Q", "filingDate": "2026-08-27"},
        {"form": "8-K", "filingDate": "2026-09-03"},
    ]


def test_unzip_columns_tolerates_ragged_arrays():
    rows = _unzip_columns({"form": ["10-Q", "8-K"], "filingDate": ["2026-08-27"]})
    assert len(rows) == 1  # 짧은 쪽에 맞춘다


def test_sec_disclosures_use_acceptance_time(sec: SecProvider):
    items = sec.disclosures("NASDAQ:NVDA")
    assert [d.doc_type for d in items] == ["8-K", "10-Q", "10-Q"]  # 최신순

    latest = items[0]
    assert latest.filed_at == datetime(2026, 9, 3, 21, 0, tzinfo=UTC)  # 날짜가 아니라 접수시각
    assert latest.entity_name == "NVIDIA CORP"
    assert latest.disclosure_id == "0001045810-26-000131"
    assert latest.source_url == (
        "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000131/nvda-8k.htm"
    )


def test_sec_disclosures_filter_by_period(sec: SecProvider):
    items = sec.disclosures("NASDAQ:NVDA", since=datetime(2026, 8, 1, tzinfo=UTC))
    assert len(items) == 2


def test_sec_10q_maps_to_earnings_event(sec: SecProvider):
    from market_blog.domain.enums import EventType

    tenq = next(d for d in sec.disclosures("NASDAQ:NVDA") if d.doc_type == "10-Q")
    assert tenq.to_event_type() is EventType.EARNINGS


def test_sec_financials_reject_ytd_duration(sec: SecProvider):
    """Q2 에는 분기값과 YTD 누계가 같이 들어온다. 누계를 분기값으로 쓰면 안 된다."""
    facts = sec.financials("NASDAQ:NVDA", periods=4)
    q2_revenue = [f for f in facts if f.predicate == "revenue" and f.period_label == "2026-Q2"]
    assert len(q2_revenue) == 1
    assert q2_revenue[0].value_num == 46700000000.0  # 90800000000(YTD) 아님


def test_sec_financials_prefer_latest_filing(sec: SecProvider):
    """같은 기간이 여러 번 보고되면 가장 최근 제출본을 쓴다."""
    facts = sec.financials("NASDAQ:NVDA", periods=4)
    q2 = next(f for f in facts if f.predicate == "revenue" and f.period_label == "2026-Q2")
    assert q2.value_num == 46700000000.0  # 46650000000(2026-08-20 제출) 아님


def test_sec_financials_ignore_non_earnings_forms(sec: SecProvider):
    """S-1 같은 양식의 수치는 실적으로 취급하지 않는다."""
    facts = sec.financials("NASDAQ:NVDA", periods=4)
    assert all("S-1" not in (f.source_url or "") for f in facts)
    assert {f.period_label for f in facts} <= {"2026-Q2", "2026-Q1", "2025-Q4"}


def test_sec_financials_keep_instant_facts(sec: SecProvider):
    """현금처럼 시점 값(start 없음)은 기간 검사를 적용하지 않는다."""
    facts = sec.financials("NASDAQ:NVDA", periods=4)
    cash = next(f for f in facts if f.predicate == "cash")
    assert cash.value_num == 15200000000.0
    assert cash.period_label == "2026-Q2"


def test_sec_financials_periods_limit(sec: SecProvider):
    facts = sec.financials("NASDAQ:NVDA", periods=1)
    assert {f.period_label for f in facts} == {"2026-Q2"}


def test_sec_financials_give_qoq_inputs(sec: SecProvider):
    facts = sec.financials("NASDAQ:NVDA", periods=2)
    revenue = {f.period_label: f.value_num for f in facts if f.predicate == "revenue"}
    assert revenue == {"2026-Q2": 46700000000.0, "2026-Q1": 44100000000.0}


def test_sec_unit_is_preserved(sec: SecProvider):
    facts = sec.financials("NASDAQ:NVDA", periods=4)
    eps = next(f for f in facts if f.predicate == "eps")
    assert eps.unit == "USD/shares"  # 주당 단위를 USD 로 뭉개면 안 된다


# =====================================================================
# DART
# =====================================================================


@pytest.fixture
def dart() -> DartProvider:
    return DartProvider(
        client(
            {
                "/list.json": load("dart", "list_005930.json"),
                "/fnlttSinglAcntAll.json": load("dart", "fnltt_005930.json"),
            },
            "dart",
        ),
        api_key="test-key",
        resolver=CODES,
    )


def test_dart_body_error_code_becomes_auth_error():
    """DART 는 HTTP 200 + 본문 status 로 실패를 알린다."""
    provider = DartProvider(
        client({"/list.json": load("dart", "error_auth.json")}, "dart"),
        api_key="bad",
        resolver=CODES,
    )
    with pytest.raises(ProviderAuthError):
        provider.disclosures("KRX:005930")


def test_dart_rate_limit_status_is_classified():
    provider = DartProvider(
        client({"/list.json": {"status": "020", "message": "사용한도 초과"}}, "dart"),
        api_key="k",
        resolver=CODES,
    )
    with pytest.raises(ProviderRateLimitError):
        provider.disclosures("KRX:005930")


def test_dart_no_data_status_is_not_an_error():
    """'조회된 데이터 없음'은 오류가 아니라 빈 결과다."""
    provider = DartProvider(
        client({"/list.json": load("dart", "no_data.json")}, "dart"),
        api_key="k",
        resolver=CODES,
    )
    assert provider.disclosures("KRX:005930") == []


def test_dart_disclosures_normalized(dart: DartProvider):
    items = dart.disclosures("KRX:005930")
    assert [d.doc_type for d in items] == ["주요사항보고서", "반기보고서"]  # 최신순

    latest = items[0]
    assert latest.entity_name == "삼성전자"
    assert latest.title == "주요사항보고서(자기주식취득결정)"
    assert latest.source_url.endswith("rcpNo=20260917000123")
    # rcept_dt 에는 시각이 없다 — 한국시간 자정으로 둔다
    assert latest.filed_at == datetime(2026, 9, 17, tzinfo=KST)


def test_dart_sends_api_key_and_period(dart: DartProvider):
    dart.disclosures("KRX:005930", since=datetime(2026, 9, 1, tzinfo=KST))
    request = dart._http.requests[0]
    assert request.url.params["crtfc_key"] == "test-key"
    assert request.url.params["bgn_de"] == "20260901"


def test_dart_financials_parse_comma_amounts(dart: DartProvider):
    facts = dart.financials("KRX:005930", periods=1)
    by_predicate = {f.predicate: f.value_num for f in facts}
    assert by_predicate["revenue"] == 152300000000000.0
    assert by_predicate["operating_income"] == 18400000000000.0
    assert by_predicate["net_income"] == 14200000000000.0
    assert "cash" not in by_predicate  # 값이 "-" 인 항목은 버린다
    assert all(f.unit == "KRW" for f in facts)


def test_dart_financials_carry_source_url(dart: DartProvider):
    fact = dart.financials("KRX:005930", periods=1)[0]
    assert "rcpNo=20260814000456" in fact.source_url
    assert fact.source_tier.value == "S"


def test_dart_requires_corp_code(dart: DartProvider):
    with pytest.raises(AssetNotSupportedError):
        dart.disclosures("KRX:000660")


def test_dart_amount_parsing():
    assert _parse_amount("1,234,567") == 1234567
    assert _parse_amount("-1,234") == -1234
    assert _parse_amount("-") is None  # DART 의 "값 없음" 표기
    assert _parse_amount("") is None
    assert _parse_amount(None) is None


def test_dart_date_parsing():
    assert _parse_kst_date("20260917") == datetime(2026, 9, 17, tzinfo=KST)
    assert _parse_kst_date("2026-09-17") == datetime(2026, 9, 17, tzinfo=KST)
    assert _parse_kst_date("bad") is None
    assert _parse_kst_date(None) is None


def test_dart_period_end_mapping():
    assert _period_end("2026-Q1") == datetime(2026, 3, 31, tzinfo=KST)
    assert _period_end("2026-Q2") == datetime(2026, 6, 30, tzinfo=KST)
    assert _period_end("FY2026") == datetime(2026, 12, 31, tzinfo=KST)


def test_require_code_error_is_actionable():
    with pytest.raises(AssetNotSupportedError, match="provider_codes"):
        require_code(StaticCodeResolver(), "KRX:005930", "dart", "dart")


# =====================================================================
# Registry 통합
# =====================================================================


def test_registry_registers_all_adapters(monkeypatch):
    """키가 모두 있으면 4개 Adapter 가 붙고 Capability 라우팅이 된다."""
    from market_blog.config import load_config
    from market_blog.providers.registry import build_registry

    monkeypatch.setattr("market_blog.providers.registry.resolve_secret", lambda name: "test-value")
    registry = build_registry(load_config(), resolver=CODES)

    assert {p.name for p in registry.all()} == {"upbit", "fred", "sec", "dart"}
    assert {p.name for p in registry.for_capability(Capability.DISCLOSURE)} == {"sec", "dart"}
    assert {p.name for p in registry.for_capability(Capability.MACRO)} == {"fred"}
    assert {p.name for p in registry.for_capability(Capability.QUOTE)} == {"upbit"}
    registry.close()


def test_registry_skips_providers_without_keys(monkeypatch):
    """키 없는 Provider 는 조용히 빠진다 — upbit 만 인증이 필요 없다."""
    from market_blog.config import load_config
    from market_blog.providers.registry import build_registry

    monkeypatch.setattr("market_blog.providers.registry.resolve_secret", lambda name: None)
    registry = build_registry(load_config())
    assert {p.name for p in registry.all()} == {"upbit"}
    registry.close()


def test_sec_client_sends_user_agent(monkeypatch):
    """SEC automated access 정책 — User-Agent 없이 호출하면 차단된다."""
    from market_blog.config import load_config
    from market_blog.providers.registry import build_registry

    monkeypatch.setattr(
        "market_blog.providers.registry.resolve_secret", lambda name: "market-blog you@example.com"
    )
    registry = build_registry(load_config())
    sec_provider = registry.get("sec")
    assert sec_provider._http._client.headers["User-Agent"] == "market-blog you@example.com"
    registry.close()


# =====================================================================
# Integration (키가 있을 때만)
# =====================================================================

integration = pytest.mark.integration


@integration
@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="RUN_INTEGRATION=1 필요")
def test_upbit_live_quote():
    """Upbit Quotation API 는 인증이 필요 없어 실호출 검증이 가능하다."""
    from market_blog.config import load_config
    from market_blog.providers.registry import _build_upbit, _BuildContext

    provider = _build_upbit(_BuildContext(config=load_config()))
    quote = provider.quote("CRYPTO:BTC")
    assert quote.price > 0
    assert quote.currency == "KRW"
    provider.close()
