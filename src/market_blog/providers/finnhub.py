"""Finnhub Adapter — 미국 주식 시세와 종목 뉴스.

https://finnhub.io/docs/api — 무료 플랜 기준으로 되는 것과 안 되는 것이 갈린다.

| 엔드포인트 | 무료 |
|---|---|
| `/quote` | ✅ |
| `/company-news` | ✅ |
| `/stock/candle` | ❌ **HTTP 403 (유료)** |

그래서 이 Adapter 는 **CANDLES 를 선언하지 않는다.** 과거 시세는 매일 스캔하며
`/quote` 를 쌓아 만든다 (`PriceRepository.upsert`). 표본이 쌓이기 전에는
z-score·거래량비가 생략되는데, 그게 지어내는 것보다 낫다.

Tier 는 **A 다 (S 가 아니다).** Finnhub 은 거래소가 아니라 시세 재배포 벤더다.
S 로 올리면 "시세만 있는 글은 Tier S 1건이면 통과"하는 규칙(§출처 요건)을 우회하게 된다.
미국 종목 글은 보통 SEC 공시(Tier S)가 함께 붙으므로 실제로 막히는 경우는 드물다.

두 가지 함정:
1. **없는 티커도 HTTP 200 이다.** 값이 전부 0 이고 `t` 가 0 으로 온다 — 직접 걸러야 한다.
2. **미국 외 종목은 403** 이다("권한 없음"). 장애로 오인하지 않도록 호출 전에 거른다.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from market_blog.config import AppConfig
from market_blog.domain.enums import Market, SourceTier
from market_blog.providers.base import Capability, MarketPriceProvider, NewsProvider
from market_blog.providers.codes import CodeResolver
from market_blog.providers.dto import CandleDTO, NewsItemDTO, QuoteDTO
from market_blog.providers.errors import (
    AssetNotSupportedError,
    ProviderDataError,
    ProviderUnavailableError,
)
from market_blog.providers.http import HttpClient
from market_blog.providers.tiers import source_tier_for

# 무료 플랜이 다루는 거래소. 그 외는 호출해도 403 이라 미리 거른다.
US_VENUES = frozenset({"NASDAQ", "NYSE", "AMEX", "ARCA", "BATS", "OTC"})

DEFAULT_NEWS_DAYS = 7

# 코인은 `/company-news` 가 아니라 카테고리 뉴스로 온다 (종목 단위가 없다).
# 그래서 **제목·요약에서 직접 걸러야 한다.**
#   심볼만 보고 거르면 "SOL" 이 "solution"·"solar" 에 걸린다 → 단어 경계로 본다.
CRYPTO_NEWS_CATEGORY = "crypto"
CRYPTO_KEYWORDS: dict[str, tuple[str, ...]] = {
    "BTC": ("bitcoin", "btc"),
    "ETH": ("ethereum", "ether", "eth"),
    "SOL": ("solana", "sol"),
    "XRP": ("ripple", "xrp"),
    "ADA": ("cardano", "ada"),
    "DOGE": ("dogecoin", "doge"),
    "AVAX": ("avalanche", "avax"),
    "LINK": ("chainlink", "link"),
}


class FinnhubProvider(MarketPriceProvider, NewsProvider):
    """미국 시세 재배포 + 종목 뉴스 — Tier A."""

    # CANDLES 는 무료 플랜에서 막혀 있다 — 선언하지 않으면 Scanner 가 알아서 건너뛴다.
    capabilities = frozenset({Capability.QUOTE, Capability.NEWS})
    default_tier = SourceTier.A
    covered_markets = frozenset({Market.US})

    def __init__(
        self,
        http: HttpClient,
        *,
        api_key: str,
        quote_ttl: float = 60,
        news_ttl: float = 600,
        resolver: CodeResolver | None = None,
        config: AppConfig | None = None,
    ) -> None:
        self.name = "finnhub"
        self._http = http
        self._api_key = api_key
        self._quote_ttl = quote_ttl
        self._news_ttl = news_ttl
        self._resolver = resolver
        self._config = config

    # --- 코드 변환 ---

    def ticker(self, asset_id: str) -> str:
        override = self._resolver.resolve(asset_id, "finnhub") if self._resolver else None
        if override:
            return override

        venue, _, symbol = asset_id.partition(":")
        if venue.upper() not in US_VENUES or not symbol:
            raise AssetNotSupportedError(self.name, f"무료 플랜은 미국 종목만 다룬다: {asset_id}")
        return symbol.upper()

    # --- MarketPriceProvider ---

    def quote(self, asset_id: str) -> QuoteDTO:
        symbol = self.ticker(asset_id)
        payload = self._get("/quote", {"symbol": symbol}, self._quote_ttl)

        timestamp = _to_int(payload.get("t"))
        price = _dec_opt(payload.get("c"))
        # 없는 티커도 HTTP 200 으로 온다 — 값이 전부 0 이면 조회 실패로 본다.
        if not timestamp or price is None or price == 0:
            raise ProviderDataError(self.name, f"시세를 찾을 수 없다: {symbol}")

        # 등락률이 **퍼센트**로 온다 (1.3358 == +1.34%). 내부 표현은 비율이다.
        change_pct = _float_opt(payload.get("dp"))

        return QuoteDTO(
            provider=self.name,
            source_tier=self.default_tier,
            source_url=f"https://finnhub.io/quote/{symbol}",
            asset_id=asset_id,
            timestamp=datetime.fromtimestamp(timestamp, tz=UTC),
            currency="USD",
            price=price,
            open=_dec_opt(payload.get("o")),
            high=_dec_opt(payload.get("h")),
            low=_dec_opt(payload.get("l")),
            previous_close=_dec_opt(payload.get("pc")),
            change_rate=change_pct / 100 if change_pct is not None else None,
        )

    def candles(
        self,
        asset_id: str,
        interval: str = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleDTO]:
        """무료 플랜에서 막혀 있다 (`/stock/candle` → 403).

        `capabilities` 에 CANDLES 가 없으므로 정상 경로에서는 호출되지 않는다.
        직접 부른 경우에만 여기까지 온다.
        """
        raise ProviderUnavailableError(
            self.name, "무료 플랜은 과거 캔들을 제공하지 않는다 (/stock/candle 은 유료)"
        )

    # --- NewsProvider ---

    def news(
        self,
        query: str,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[NewsItemDTO]:
        """종목 뉴스. `query` 는 asset_id 다."""
        venue, _, symbol = query.partition(":")
        start = since or datetime.now(UTC) - timedelta(days=DEFAULT_NEWS_DAYS)

        if venue.upper() == "CRYPTO":
            rows = self._crypto_news(symbol)
        else:
            rows = self._company_news(self.ticker(query), start)

        items: list[NewsItemDTO] = []
        for row in rows:
            item = self._to_news(query, row)
            if item is not None and item.published_at >= start:
                items.append(item)

        items.sort(key=lambda n: n.published_at, reverse=True)
        return items[:limit]

    def _company_news(self, symbol: str, start: datetime) -> list:
        payload = self._get(
            "/company-news",
            {
                "symbol": symbol,
                "from": start.strftime("%Y-%m-%d"),
                "to": datetime.now(UTC).strftime("%Y-%m-%d"),
            },
            self._news_ttl,
        )
        if not isinstance(payload, list):
            raise ProviderDataError(self.name, f"company-news 응답 형식 오류: {symbol}")
        return payload

    def _crypto_news(self, symbol: str) -> list:
        """카테고리 뉴스를 받아 **해당 코인이 실제로 언급된 것만** 남긴다."""
        keywords = CRYPTO_KEYWORDS.get(symbol.upper())
        if not keywords:
            raise AssetNotSupportedError(
                self.name, f"{symbol.upper()} 의 뉴스 키워드를 모른다 — 추측하지 않는다"
            )

        payload = self._get("/news", {"category": CRYPTO_NEWS_CATEGORY}, self._news_ttl)
        if not isinstance(payload, list):
            raise ProviderDataError(self.name, "news 응답 형식 오류")

        pattern = re.compile(
            r"\b(" + "|".join(re.escape(k) for k in keywords) + r")\b", re.IGNORECASE
        )
        return [
            row
            for row in payload
            if isinstance(row, dict)
            and pattern.search(f"{row.get('headline', '')} {row.get('summary', '')}")
        ]

    def _to_news(self, asset_id: str, row: Any) -> NewsItemDTO | None:
        if not isinstance(row, dict):
            return None
        headline = str(row.get("headline") or "").strip()
        url = str(row.get("url") or "").strip()
        published = _to_int(row.get("datetime"))
        if not headline or not url or not published:
            return None

        publisher = str(row.get("source") or "").strip() or "unknown"
        return NewsItemDTO(
            provider=self.name,
            # **매체별 등급이다.** Provider 기본 등급(A)을 그대로 쓰면
            # 개인 블로그 글이 Reuters 와 같은 취급을 받는다.
            source_tier=source_tier_for(url, publisher, config=self._config),
            source_url=url,
            asset_id=asset_id,
            title=headline,
            publisher=publisher,
            published_at=datetime.fromtimestamp(published, tz=UTC),
            summary=(str(row.get("summary") or "").strip() or None),
        )

    # --- 공통 ---

    def _get(self, path: str, params: dict[str, Any], ttl: float) -> Any:
        return self._http.get_json(path, {**params, "token": self._api_key}, ttl=ttl)

    def close(self) -> None:
        self._http.close()


# --- 파싱 헬퍼 ---


def _to_int(raw: Any) -> int | None:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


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
