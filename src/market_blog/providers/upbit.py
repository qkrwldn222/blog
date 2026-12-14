"""Upbit Quotation API Adapter.

https://docs.upbit.com/kr — 시장 데이터 조회는 인증 없이 가능하다.

asset_id `CRYPTO:BTC` → market `KRW-BTC` 로 변환한다.
기준 통화는 생성 시 정한다 (한국 투자자 대상이므로 기본 KRW).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from market_blog.domain.enums import Market, SourceTier
from market_blog.providers.base import Capability, MarketPriceProvider
from market_blog.providers.codes import CodeResolver
from market_blog.providers.dto import CandleDTO, QuoteDTO
from market_blog.providers.errors import AssetNotSupportedError, ProviderDataError
from market_blog.providers.http import HttpClient

# 우리 interval → Upbit 엔드포인트
_CANDLE_PATHS = {
    "1d": "/candles/days",
    "1w": "/candles/weeks",
    "1M": "/candles/months",
    "1h": "/candles/minutes/60",
    "1m": "/candles/minutes/1",
}


class UpbitProvider(MarketPriceProvider):
    """거래소 공식 시세 — Tier S."""

    capabilities = frozenset({Capability.QUOTE, Capability.CANDLES})
    default_tier = SourceTier.S
    covered_markets = frozenset({Market.CRYPTO})

    def __init__(
        self,
        http: HttpClient,
        *,
        quote_currency: str = "KRW",
        quote_ttl: float = 45,
        candle_ttl: float = 600,
        resolver: CodeResolver | None = None,
    ) -> None:
        self.name = "upbit"
        self._http = http
        self._currency = quote_currency
        self._quote_ttl = quote_ttl
        self._candle_ttl = candle_ttl
        self._resolver = resolver

    # --- 코드 변환 ---

    def market_code(self, asset_id: str) -> str:
        override = self._resolver.resolve(asset_id, "upbit") if self._resolver else None
        if override:
            return override
        prefix, _, symbol = asset_id.partition(":")
        if prefix != "CRYPTO" or not symbol:
            raise AssetNotSupportedError(self.name, f"암호화폐 자산이 아니다: {asset_id}")
        return f"{self._currency}-{symbol.upper()}"

    # --- MarketPriceProvider ---

    def quote(self, asset_id: str) -> QuoteDTO:
        market = self.market_code(asset_id)
        payload = self._http.get_json("/ticker", {"markets": market}, ttl=self._quote_ttl)
        if not isinstance(payload, list) or not payload:
            raise ProviderDataError(self.name, f"ticker 응답이 비어 있다: {market}")

        row = payload[0]
        return QuoteDTO(
            provider=self.name,
            source_tier=self.default_tier,
            source_url=f"https://upbit.com/exchange?code=CRIX.UPBIT.{market}",
            asset_id=asset_id,
            timestamp=_from_millis(row.get("timestamp"), self.name),
            currency=self._currency,
            price=_dec(row, "trade_price", self.name),
            open=_dec_opt(row, "opening_price"),
            high=_dec_opt(row, "high_price"),
            low=_dec_opt(row, "low_price"),
            previous_close=_dec_opt(row, "prev_closing_price"),
            # signed_change_rate 는 부호가 있는 등락률. change_rate 는 절대값이라 쓰지 않는다.
            change_rate=_float_opt(row, "signed_change_rate"),
            volume=_int_opt(row, "acc_trade_volume_24h"),
            value=_dec_opt(row, "acc_trade_price_24h"),
        )

    def candles(
        self,
        asset_id: str,
        interval: str = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleDTO]:
        path = _CANDLE_PATHS.get(interval)
        if path is None:
            raise AssetNotSupportedError(self.name, f"지원하지 않는 interval: {interval}")

        market = self.market_code(asset_id)
        params: dict[str, Any] = {"market": market, "count": 200}
        if end is not None:
            # Upbit 는 `to` 이전 구간을 돌려준다 (UTC).
            params["to"] = end.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S")

        payload = self._http.get_json(path, params, ttl=self._candle_ttl)
        if not isinstance(payload, list):
            raise ProviderDataError(self.name, "candles 응답 형식이 예상과 다르다")

        candles = [
            CandleDTO(
                provider=self.name,
                source_tier=self.default_tier,
                asset_id=asset_id,
                interval=interval,
                timestamp=_from_utc_text(row.get("candle_date_time_utc"), self.name),
                open=_dec(row, "opening_price", self.name),
                high=_dec(row, "high_price", self.name),
                low=_dec(row, "low_price", self.name),
                close=_dec(row, "trade_price", self.name),
                volume=_int_opt(row, "candle_acc_trade_volume"),
                value=_dec_opt(row, "candle_acc_trade_price"),
            )
            for row in payload
        ]
        if start is not None:
            candles = [c for c in candles if c.timestamp >= start]
        if end is not None:
            candles = [c for c in candles if c.timestamp <= end]
        return sorted(candles, key=lambda c: c.timestamp)

    def close(self) -> None:
        self._http.close()


# --- 파싱 헬퍼: 응답 형태가 어긋나면 ProviderDataError 로 바꾼다 ---


def _dec(row: dict[str, Any], key: str, provider: str) -> Decimal:
    value = row.get(key)
    if value is None:
        raise ProviderDataError(provider, f"필수 필드 누락: {key}")
    return Decimal(str(value))


def _dec_opt(row: dict[str, Any], key: str) -> Decimal | None:
    value = row.get(key)
    return None if value is None else Decimal(str(value))


def _float_opt(row: dict[str, Any], key: str) -> float | None:
    value = row.get(key)
    return None if value is None else float(value)


def _int_opt(row: dict[str, Any], key: str) -> int | None:
    value = row.get(key)
    return None if value is None else int(float(value))


def _from_millis(value: Any, provider: str) -> datetime:
    if value is None:
        raise ProviderDataError(provider, "timestamp 누락")
    return datetime.fromtimestamp(int(value) / 1000, tz=UTC)


def _from_utc_text(value: Any, provider: str) -> datetime:
    """`2026-09-17T00:00:00` — Upbit 가 UTC 로 주지만 오프셋 표기가 없다."""
    if not value:
        raise ProviderDataError(provider, "candle_date_time_utc 누락")
    return datetime.fromisoformat(str(value)).replace(tzinfo=UTC)
