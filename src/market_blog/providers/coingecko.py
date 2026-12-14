"""CoinGecko Adapter — 글로벌(USD) 코인 시세와 시장 집계.

https://docs.coingecko.com/reference/introduction — 무료 플랜은 키가 필요 없다.

Upbit 과 역할이 다르다:

| | Upbit | CoinGecko |
|---|---|---|
| 통화 | KRW | USD |
| 성격 | 거래소 1차 출처 (Tier S) | **여러 거래소 집계 (Tier A)** |
| 쓰임 | 이벤트 탐지, 국내 시세 | 글로벌 맥락, 김치 프리미엄, 도미넌스 |

**Tier 를 S 로 올리면 안 된다.** 집계 데이터는 거래소 원장이 아니다.
시세만 있는 글이 Tier S 1건으로 통과하는 규칙(§출처 요건)을 우회하게 된다.

무료 플랜의 제약 두 가지:
- `/ohlc` 의 일봉(`interval=daily`)은 유료다. 무료는 **4시간봉**만 주므로
  UTC 날짜로 직접 합쳐 일봉을 만든다.
- 거래량은 코인 수량이 아니라 **USD 거래대금**이다 → `volume` 이 아니라 `value` 에 넣는다.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from market_blog.domain.enums import Market, SourceTier
from market_blog.providers.base import Capability, MacroProvider, MarketPriceProvider
from market_blog.providers.codes import CodeResolver
from market_blog.providers.dto import CandleDTO, MacroPointDTO, QuoteDTO
from market_blog.providers.errors import AssetNotSupportedError, ProviderDataError
from market_blog.providers.http import HttpClient

# symbol → CoinGecko coin id. **추측하지 않는다** — 목록에 없으면 건너뛴다.
# (BTC 를 "btc" 로 넘기면 엉뚱한 토큰이 조회된다)
DEFAULT_COIN_IDS: dict[str, str] = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "XRP": "ripple",
    "ADA": "cardano",
    "DOGE": "dogecoin",
    "AVAX": "avalanche-2",
    "LINK": "chainlink",
    "DOT": "polkadot",
    "TRX": "tron",
    "BCH": "bitcoin-cash",
    "LTC": "litecoin",
    "ATOM": "cosmos",
    "NEAR": "near",
    "APT": "aptos",
    "ARB": "arbitrum",
    "OP": "optimism",
    "SUI": "sui",
}

# 거시 시리즈 — `/global` 한 번으로 모두 나온다. **현재 값 하나뿐이다.**
TOTAL_MARKET_CAP = "CRYPTO_TOTAL_MARKET_CAP"
TOTAL_VOLUME = "CRYPTO_TOTAL_VOLUME"
DOMINANCE_SUFFIX = "_DOMINANCE"

# 코인 가격을 거시 시계열처럼 쓰는 경우. **과거 이력이 필요한 지표**다.
#   FRED 의 금 가격(GOLDAMGBD228NLBM 등)은 폐기돼 더 이상 조회되지 않는다.
#   PAXG 는 금 1:1 담보 토큰이라 금 가격의 대리 지표로 쓸 수 있다 —
#   **금 그 자체는 아니므로 라벨에 기준을 밝힌다.**
PRICE_SERIES: dict[str, tuple[str, str]] = {
    "GOLD_PAXG": ("pax-gold", "금 (PAXG 기준)"),
}
PRICE_SERIES_DAYS = 200

# `/ohlc` 의 days 는 **임의 값을 받지 않는다** (아무 숫자나 넣으면 HTTP 400).
# 또한 값에 따라 granularity 가 바뀐다: 1일=30분봉, 2~30일=4시간봉, 31일 이상=4일봉.
# 4일봉으로는 일봉을 만들 수 없으므로 **30일이 상한**이다.
ALLOWED_OHLC_DAYS = (1, 7, 14, 30)
MAX_OHLC_DAYS = ALLOWED_OHLC_DAYS[-1]
DEFAULT_CANDLE_DAYS = 30


class CoinGeckoProvider(MarketPriceProvider, MacroProvider):
    """글로벌 집계 — Tier A (거래소 1차 출처가 아니다)."""

    capabilities = frozenset({Capability.QUOTE, Capability.CANDLES, Capability.MACRO})
    default_tier = SourceTier.A
    covered_markets = frozenset({Market.CRYPTO})

    def __init__(
        self,
        http: HttpClient,
        *,
        quote_currency: str = "usd",
        quote_ttl: float = 60,
        candle_ttl: float = 900,
        global_ttl: float = 300,
        resolver: CodeResolver | None = None,
    ) -> None:
        self.name = "coingecko"
        self._http = http
        self._currency = quote_currency.lower()
        self._quote_ttl = quote_ttl
        self._candle_ttl = candle_ttl
        self._global_ttl = global_ttl
        self._resolver = resolver

    # --- 코드 변환 ---

    def coin_id(self, asset_id: str) -> str:
        override = self._resolver.resolve(asset_id, "coingecko") if self._resolver else None
        if override:
            return override

        prefix, _, symbol = asset_id.partition(":")
        if prefix != "CRYPTO" or not symbol:
            raise AssetNotSupportedError(self.name, f"암호화폐 자산이 아니다: {asset_id}")

        coin_id = DEFAULT_COIN_IDS.get(symbol.upper())
        if coin_id is None:
            raise AssetNotSupportedError(
                self.name,
                f"{symbol.upper()} 의 CoinGecko id 를 모른다 "
                "— provider_codes 에 coingecko 를 넣는다",
            )
        return coin_id

    # --- MarketPriceProvider ---

    def quote(self, asset_id: str) -> QuoteDTO:
        coin = self.coin_id(asset_id)
        payload = self._http.get_json(
            "/simple/price",
            {
                "ids": coin,
                "vs_currencies": self._currency,
                "include_24hr_change": "true",
                "include_24hr_vol": "true",
                "include_market_cap": "true",
                "include_last_updated_at": "true",
            },
            ttl=self._quote_ttl,
        )
        row = (payload or {}).get(coin)
        if not isinstance(row, dict) or self._currency not in row:
            raise ProviderDataError(self.name, f"simple/price 응답이 비어 있다: {coin}")

        price = _dec(row.get(self._currency), self.name, f"{coin} price")
        # 24시간 등락률은 **퍼센트**로 온다 (0.52 == +0.52%). 내부 표현은 비율이다.
        change_pct = _float_opt(row.get(f"{self._currency}_24h_change"))
        change_rate = change_pct / 100 if change_pct is not None else None

        return QuoteDTO(
            provider=self.name,
            source_tier=self.default_tier,
            source_url=f"https://www.coingecko.com/en/coins/{coin}",
            asset_id=asset_id,
            timestamp=_from_seconds(row.get("last_updated_at")),
            currency=self._currency.upper(),
            price=price,
            change_rate=change_rate,
            # USD 거래대금이다 — 코인 수량(volume)이 아니다.
            value=_dec_opt(row.get(f"{self._currency}_24h_vol")),
        )

    def candles(
        self,
        asset_id: str,
        interval: str = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleDTO]:
        if interval != "1d":
            raise AssetNotSupportedError(self.name, f"일봉만 지원한다: {interval}")

        coin = self.coin_id(asset_id)
        days = _requested_days(start, end)

        raw = self._http.get_json(
            f"/coins/{coin}/ohlc",
            {"vs_currency": self._currency, "days": str(days)},
            ttl=self._candle_ttl,
        )
        if not isinstance(raw, list):
            raise ProviderDataError(self.name, f"ohlc 응답 형식 오류: {coin}")

        daily = _aggregate_daily(raw)
        volumes = self._daily_values(coin, days)

        candles = [
            CandleDTO(
                provider=self.name,
                source_tier=self.default_tier,
                source_url=f"https://www.coingecko.com/en/coins/{coin}",
                asset_id=asset_id,
                interval="1d",
                timestamp=day,
                open=bar["open"],
                high=bar["high"],
                low=bar["low"],
                close=bar["close"],
                value=volumes.get(day),
            )
            for day, bar in daily.items()
        ]

        candles.sort(key=lambda c: c.timestamp)
        return [c for c in candles if _within(c.timestamp, start, end)]

    def _daily_values(self, coin: str, days: int) -> dict[datetime, Decimal]:
        """일별 USD 거래대금. 실패해도 봉 자체는 살린다."""
        payload = self._http.get_json(
            f"/coins/{coin}/market_chart",
            {"vs_currency": self._currency, "days": str(days), "interval": "daily"},
            ttl=self._candle_ttl,
        )
        rows = (payload or {}).get("total_volumes")
        if not isinstance(rows, list):
            return {}

        values: dict[datetime, Decimal] = {}
        for row in rows:
            if not isinstance(row, list) or len(row) < 2:
                continue
            moment = _from_millis(row[0])
            amount = _dec_opt(row[1])
            if moment is not None and amount is not None:
                values[_utc_day(moment)] = amount
        return values

    # --- MacroProvider ---

    def series(self, series_id: str, since: datetime | None = None) -> list[MacroPointDTO]:
        """시장 집계. `/global` 은 **현재 값 하나만** 준다 — 과거 시계열은 유료다.

        한 점만 돌려주는 것이 정직하다. 없는 과거를 만들지 않는다.
        """
        history = self._price_series(series_id, since)
        if history is not None:
            return history

        payload = self._http.get_json("/global", ttl=self._global_ttl)
        data = (payload or {}).get("data")
        if not isinstance(data, dict):
            raise ProviderDataError(self.name, "global 응답 형식 오류")

        observed_at = _from_seconds(data.get("updated_at"))
        value, unit, title = self._read_series(series_id, data)
        if value is None:
            raise AssetNotSupportedError(self.name, f"지원하지 않는 시리즈: {series_id}")

        if since is not None and observed_at < since:
            return []

        return [
            MacroPointDTO(
                provider=self.name,
                source_tier=self.default_tier,
                source_url="https://www.coingecko.com/en/global-charts",
                series_id=series_id,
                title=title,
                value=value,
                unit=unit,
                observed_at=observed_at,
            )
        ]

    def _price_series(
        self, series_id: str, since: datetime | None
    ) -> list[MacroPointDTO] | None:
        """코인 가격을 거시 시계열로 돌려준다. 모르는 id 면 None (다음 경로로 넘어간다)."""
        entry = PRICE_SERIES.get(series_id.upper())
        if entry is None:
            return None
        coin, title = entry

        payload = self._http.get_json(
            f"/coins/{coin}/market_chart",
            {"vs_currency": self._currency, "days": str(PRICE_SERIES_DAYS), "interval": "daily"},
            ttl=self._candle_ttl,
        )
        rows = (payload or {}).get("prices")
        if not isinstance(rows, list):
            raise ProviderDataError(self.name, f"market_chart 응답 형식 오류: {coin}")

        points: list[MacroPointDTO] = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 2:
                continue
            moment = _from_millis(row[0])
            value = _dec_opt(row[1])
            if moment is None or value is None:
                continue
            if since is not None and moment < since:
                continue
            points.append(
                MacroPointDTO(
                    provider=self.name,
                    source_tier=self.default_tier,
                    source_url=f"https://www.coingecko.com/en/coins/{coin}",
                    series_id=series_id.upper(),
                    title=title,
                    value=value,
                    unit=self._currency.upper(),
                    observed_at=moment,
                )
            )

        points.sort(key=lambda p: p.observed_at)
        return points

    def _read_series(self, series_id: str, data: dict[str, Any]) -> tuple[Decimal | None, str, str]:
        key = series_id.upper()

        if key == TOTAL_MARKET_CAP:
            total = (data.get("total_market_cap") or {}).get(self._currency)
            return _dec_opt(total), self._currency.upper(), "전체 암호화폐 시가총액"

        if key == TOTAL_VOLUME:
            total = (data.get("total_volume") or {}).get(self._currency)
            return _dec_opt(total), self._currency.upper(), "전체 24시간 거래대금"

        if key.endswith(DOMINANCE_SUFFIX):
            symbol = key[: -len(DOMINANCE_SUFFIX)].lower()
            share = (data.get("market_cap_percentage") or {}).get(symbol)
            return _dec_opt(share), "percent", f"{symbol.upper()} 시가총액 비중"

        return None, "", ""

    def close(self) -> None:
        self._http.close()


# --- 파싱 헬퍼 ---


def _aggregate_daily(rows: list[Any]) -> OrderedDict[datetime, dict[str, Decimal]]:
    """4시간봉을 UTC 날짜로 묶어 일봉을 만든다.

    시가는 그날 첫 봉의 시가, 종가는 마지막 봉의 종가다.
    (CoinGecko 무료 플랜은 일봉을 주지 않는다)
    """
    daily: OrderedDict[datetime, dict[str, Decimal]] = OrderedDict()

    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            continue
        moment = _from_millis(row[0])
        if moment is None:
            continue
        values = [_dec_opt(v) for v in row[1:5]]
        if any(v is None for v in values):
            continue
        open_, high, low, close = values  # type: ignore[misc]

        day = _utc_day(moment)
        bar = daily.get(day)
        if bar is None:
            daily[day] = {"open": open_, "high": high, "low": low, "close": close}
            continue
        bar["high"] = max(bar["high"], high)
        bar["low"] = min(bar["low"], low)
        bar["close"] = close  # 마지막 봉이 그날의 종가

    return daily


def _requested_days(start: datetime | None, end: datetime | None) -> int:
    """조회 구간을 CoinGecko 가 받는 days 값으로 맞춘다.

    허용 목록에 없는 값은 HTTP 400 이다. 요청 구간을 **덮는 가장 작은 값**을 고르고,
    30일을 넘는 요청은 30일로 자른다 (그 이상은 4일봉이라 일봉을 만들 수 없다).
    """
    if start is None:
        return DEFAULT_CANDLE_DAYS
    finish = end or datetime.now(UTC)
    span = max(1, (finish - start).days + 1)
    for allowed in ALLOWED_OHLC_DAYS:
        if span <= allowed:
            return allowed
    return MAX_OHLC_DAYS


def _within(moment: datetime, start: datetime | None, end: datetime | None) -> bool:
    if start is not None and moment < _utc_day(start):
        return False
    return not (end is not None and moment > end)


def _utc_day(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def _from_millis(raw: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(raw) / 1000, tz=UTC)
    except (TypeError, ValueError, OSError):
        return None


def _from_seconds(raw: Any) -> datetime:
    try:
        return datetime.fromtimestamp(int(raw), tz=UTC)
    except (TypeError, ValueError, OSError):
        # 시각이 없으면 지금으로 본다 — 신선도 판정이 대신 걸러낸다.
        return datetime.now(UTC)


def _dec(raw: Any, provider: str, what: str) -> Decimal:
    value = _dec_opt(raw)
    if value is None:
        raise ProviderDataError(provider, f"{what} 를 읽을 수 없다: {raw!r}")
    return value


def _dec_opt(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None


def _float_opt(raw: Any) -> float | None:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None
