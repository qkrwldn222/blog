"""한국투자증권 Open API Adapter — 국내/해외 주식 시세.

설계서 §19 의 `MarketPriceProvider` 구현체. KIS 가 막히면 다른 시세 Provider 로
갈아끼울 수 있어야 하므로, 이 파일 밖으로 KIS 고유 개념이 새지 않게 한다.

KIS 의 특징:
- 요청마다 `tr_id` 로 어떤 API 인지 알린다 (국내/해외, 실전/모의가 다르다).
- 응답은 `rt_cd == "0"` 이 성공이다. HTTP 200 이어도 실패일 수 있다.
- 국내는 `output`, 해외는 `output1`/`output2` 로 키 이름이 다르다.
- 해외 시세는 거래소 코드(NAS/NYS/AMS)가 필요하다.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from market_blog.domain.enums import Market, SourceTier
from market_blog.providers.base import Capability, MarketPriceProvider
from market_blog.providers.codes import CodeResolver
from market_blog.providers.dto import CandleDTO, QuoteDTO
from market_blog.providers.errors import AssetNotSupportedError, ProviderDataError
from market_blog.providers.kis_auth import KisAuth

KST = ZoneInfo("Asia/Seoul")
NEW_YORK = ZoneInfo("America/New_York")

# 국내
DOMESTIC_QUOTE_PATH = "/uapi/domestic-stock/v1/quotations/inquire-price"
DOMESTIC_QUOTE_TR = "FHKST01010100"
DOMESTIC_CANDLE_PATH = "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice"
DOMESTIC_CANDLE_TR = "FHKST03010100"

# 해외
OVERSEAS_QUOTE_PATH = "/uapi/overseas-price/v1/quotations/price"
OVERSEAS_QUOTE_TR = "HHDFS00000300"
OVERSEAS_CANDLE_PATH = "/uapi/overseas-price/v1/quotations/dailyprice"
OVERSEAS_CANDLE_TR = "HHDFS76240000"

# 우리 venue → KIS 해외 거래소 코드
EXCHANGE_CODES = {
    "NASDAQ": "NAS",
    "NYSE": "NYS",
    "AMEX": "AMS",
}

SUCCESS_CODE = "0"


class KisProvider(MarketPriceProvider):
    """거래소 공식 시세를 중계하므로 Tier S."""

    capabilities = frozenset({Capability.QUOTE, Capability.CANDLES})
    default_tier = SourceTier.S
    covered_markets = frozenset({Market.KOREA, Market.US})

    def __init__(
        self,
        http,  # noqa: ANN001 - HttpClient
        auth: KisAuth,
        *,
        resolver: CodeResolver | None = None,
        quote_ttl: float = 45,
        candle_ttl: float = 600,
    ) -> None:
        self.name = "kis"
        self._http = http
        self._auth = auth
        self._resolver = resolver
        self._quote_ttl = quote_ttl
        self._candle_ttl = candle_ttl

    # --- 종목 코드 ---

    def _venue_and_symbol(self, asset_id: str) -> tuple[str, str]:
        venue, _, symbol = asset_id.partition(":")
        if not symbol:
            raise AssetNotSupportedError(self.name, f"형식이 아니다: {asset_id}")
        return venue.upper(), symbol.upper()

    def _is_domestic(self, asset_id: str) -> bool:
        return self._venue_and_symbol(asset_id)[0] == "KRX"

    def _exchange_code(self, asset_id: str) -> str:
        override = self._resolver.resolve(asset_id, "kis_exchange") if self._resolver else None
        if override:
            return override
        venue, _ = self._venue_and_symbol(asset_id)
        code = EXCHANGE_CODES.get(venue)
        if code is None:
            raise AssetNotSupportedError(self.name, f"KIS 가 다루지 않는 거래소: {venue}")
        return code

    # --- MarketPriceProvider ---

    def quote(self, asset_id: str) -> QuoteDTO:
        if self._is_domestic(asset_id):
            return self._domestic_quote(asset_id)
        return self._overseas_quote(asset_id)

    def candles(
        self,
        asset_id: str,
        interval: str = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleDTO]:
        if interval != "1d":
            raise AssetNotSupportedError(self.name, f"일봉만 지원한다: {interval}")

        candles = (
            self._domestic_candles(asset_id, start, end)
            if self._is_domestic(asset_id)
            else self._overseas_candles(asset_id, start, end)
        )
        if start is not None:
            candles = [c for c in candles if c.timestamp >= start]
        if end is not None:
            candles = [c for c in candles if c.timestamp <= end]
        return sorted(candles, key=lambda c: c.timestamp)

    # --- 국내 ---

    def _domestic_quote(self, asset_id: str) -> QuoteDTO:
        _, symbol = self._venue_and_symbol(asset_id)
        payload = self._get(
            DOMESTIC_QUOTE_PATH,
            DOMESTIC_QUOTE_TR,
            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol},
            ttl=self._quote_ttl,
        )
        row = payload.get("output") or {}
        if not row:
            raise ProviderDataError(self.name, f"시세 응답이 비어 있다: {asset_id}")

        price = _dec(row, "stck_prpr", self.name)
        previous_close = _dec_opt(row, "stck_sdpr")
        return QuoteDTO(
            provider=self.name,
            source_tier=self.default_tier,
            source_url=f"https://finance.naver.com/item/main.naver?code={symbol}",
            asset_id=asset_id,
            timestamp=_domestic_timestamp(row),
            currency="KRW",
            price=price,
            open=_dec_opt(row, "stck_oprc"),
            high=_dec_opt(row, "stck_hgpr"),
            low=_dec_opt(row, "stck_lwpr"),
            previous_close=previous_close,
            change_rate=_rate(row.get("prdy_ctrt")),
            volume=_int_opt(row, "acml_vol"),
            value=_dec_opt(row, "acml_tr_pbmn"),
        )

    def _domestic_candles(
        self, asset_id: str, start: datetime | None, end: datetime | None
    ) -> list[CandleDTO]:
        _, symbol = self._venue_and_symbol(asset_id)
        begin, finish = _date_range(start, end, KST)
        payload = self._get(
            DOMESTIC_CANDLE_PATH,
            DOMESTIC_CANDLE_TR,
            {
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": symbol,
                "FID_INPUT_DATE_1": begin,
                "FID_INPUT_DATE_2": finish,
                "FID_PERIOD_DIV_CODE": "D",
                "FID_ORG_ADJ_PRC": "0",  # 수정주가
            },
            ttl=self._candle_ttl,
        )
        rows = payload.get("output2") or []
        return [
            CandleDTO(
                provider=self.name,
                source_tier=self.default_tier,
                asset_id=asset_id,
                interval="1d",
                timestamp=_parse_day(row.get("stck_bsop_date"), KST, self.name),
                open=_dec(row, "stck_oprc", self.name),
                high=_dec(row, "stck_hgpr", self.name),
                low=_dec(row, "stck_lwpr", self.name),
                close=_dec(row, "stck_clpr", self.name),
                volume=_int_opt(row, "acml_vol"),
                value=_dec_opt(row, "acml_tr_pbmn"),
            )
            for row in rows
            if row.get("stck_bsop_date")
        ]

    # --- 해외 ---

    def _overseas_quote(self, asset_id: str) -> QuoteDTO:
        _, symbol = self._venue_and_symbol(asset_id)
        exchange = self._exchange_code(asset_id)
        payload = self._get(
            OVERSEAS_QUOTE_PATH,
            OVERSEAS_QUOTE_TR,
            {"AUTH": "", "EXCD": exchange, "SYMB": symbol},
            ttl=self._quote_ttl,
        )
        row = payload.get("output") or {}
        if not row:
            raise ProviderDataError(self.name, f"해외 시세 응답이 비어 있다: {asset_id}")

        price = _dec(row, "last", self.name)
        previous_close = _dec_opt(row, "base")
        return QuoteDTO(
            provider=self.name,
            source_tier=self.default_tier,
            source_url=f"https://finance.yahoo.com/quote/{symbol}",
            asset_id=asset_id,
            timestamp=_overseas_timestamp(row),
            currency="USD",
            price=price,
            open=_dec_opt(row, "open"),
            high=_dec_opt(row, "high"),
            low=_dec_opt(row, "low"),
            previous_close=previous_close,
            change_rate=_rate(row.get("rate")),
            volume=_int_opt(row, "tvol"),
            value=_dec_opt(row, "tamt"),
        )

    def _overseas_candles(
        self, asset_id: str, start: datetime | None, end: datetime | None
    ) -> list[CandleDTO]:
        _, symbol = self._venue_and_symbol(asset_id)
        exchange = self._exchange_code(asset_id)
        _, finish = _date_range(start, end, NEW_YORK)
        payload = self._get(
            OVERSEAS_CANDLE_PATH,
            OVERSEAS_CANDLE_TR,
            {
                "AUTH": "",
                "EXCD": exchange,
                "SYMB": symbol,
                "GUBN": "0",  # 일봉
                "BYMD": finish,
                "MODP": "1",  # 수정주가
            },
            ttl=self._candle_ttl,
        )
        rows = payload.get("output2") or []
        return [
            CandleDTO(
                provider=self.name,
                source_tier=self.default_tier,
                asset_id=asset_id,
                interval="1d",
                timestamp=_parse_day(row.get("xymd"), NEW_YORK, self.name),
                open=_dec(row, "open", self.name),
                high=_dec(row, "high", self.name),
                low=_dec(row, "low", self.name),
                close=_dec(row, "clos", self.name),
                volume=_int_opt(row, "tvol"),
            )
            for row in rows
            if row.get("xymd")
        ]

    # --- 공통 ---

    def _get(self, path: str, tr_id: str, params: dict[str, Any], *, ttl: float) -> dict[str, Any]:
        """KIS 는 HTTP 200 + `rt_cd` 로 실패를 알린다."""
        payload = self._http.get_json(path, params, ttl=ttl, headers=self._auth.headers(tr_id))
        if not isinstance(payload, dict):
            raise ProviderDataError(self.name, f"{path} 응답 형식 오류")

        code = str(payload.get("rt_cd", ""))
        if code and code != SUCCESS_CODE:
            message = payload.get("msg1") or payload.get("msg_cd") or ""
            raise ProviderDataError(self.name, f"rt_cd={code} {message}".strip())
        return payload

    def close(self) -> None:
        self._http.close()


# --- 파싱 헬퍼 ---


def _dec(row: dict[str, Any], key: str, provider: str) -> Decimal:
    value = _dec_opt(row, key)
    if value is None:
        raise ProviderDataError(provider, f"필수 필드 누락: {key}")
    return value


def _dec_opt(row: dict[str, Any], key: str) -> Decimal | None:
    raw = row.get(key)
    if raw is None or str(raw).strip() in ("", "-"):
        return None
    try:
        return Decimal(str(raw).replace(",", "").strip())
    except InvalidOperation:
        return None


def _int_opt(row: dict[str, Any], key: str) -> int | None:
    value = _dec_opt(row, key)
    return None if value is None else int(value)


def _rate(raw: Any) -> float | None:
    """KIS 는 등락률을 퍼센트로 준다 (-4.2). 우리는 비율로 쓴다 (-0.042)."""
    if raw is None or str(raw).strip() in ("", "-"):
        return None
    try:
        return float(str(raw).replace(",", "").strip()) / 100
    except ValueError:
        return None


def _domestic_timestamp(row: dict[str, Any]) -> datetime:
    """국내 시세는 별도 시각 필드가 없다 — 조회 시점을 쓴다."""
    stamp = str(row.get("stck_bsop_date") or "").strip()
    if len(stamp) == 8:
        return _parse_day(stamp, KST, "kis")
    return datetime.now(UTC)


def _overseas_timestamp(row: dict[str, Any]) -> datetime:
    stamp = str(row.get("xymd") or "").strip()
    if len(stamp) == 8:
        return _parse_day(stamp, NEW_YORK, "kis")
    return datetime.now(UTC)


def _parse_day(raw: Any, zone: ZoneInfo, provider: str) -> datetime:
    """`20260917` → 해당 거래소 시간대의 그날."""
    text = str(raw or "").strip()
    if len(text) != 8 or not text.isdigit():
        raise ProviderDataError(provider, f"날짜 형식 오류: {raw}")
    parsed = date(int(text[0:4]), int(text[4:6]), int(text[6:8]))
    return datetime.combine(parsed, datetime.min.time(), tzinfo=zone)


def _date_range(start: datetime | None, end: datetime | None, zone: ZoneInfo) -> tuple[str, str]:
    finish = (end or datetime.now(zone)).astimezone(zone)
    begin = (start or finish - timedelta(days=120)).astimezone(zone)
    return begin.strftime("%Y%m%d"), finish.strftime("%Y%m%d")
