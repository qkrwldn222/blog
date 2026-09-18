"""시장 운영 시간.

신선도를 **벽시계 기준으로만 재면 안 된다.**

    미국장 마감(16:00 ET)  →  한국 아침 07:00 에 글을 쓴다  →  시세가 15시간 전

이때 그 시세는 낡은 게 아니라 **마지막 종가, 즉 현재 최신값**이다.
장이 닫혀 있으면 기준 시각을 "지금"이 아니라 "마지막 마감 시각"으로 잡는다.

한계: 휴장일 달력은 없다. 주말과 정규장 시간만 본다.
공휴일에 장이 열린 것으로 계산되지만, 그 경우 마지막 거래일 종가가
"마감 이후"로 판정돼 신선하게 취급되므로 안전한 쪽으로 틀린다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from market_blog.config import AppConfig, get_config
from market_blog.domain.enums import Market

# 설정이 없을 때 쓰는 기본값
DEFAULT_SESSIONS: dict[Market, dict] = {
    Market.KOREA: {"timezone": "Asia/Seoul", "open": "09:00", "close": "15:30"},
    Market.US: {"timezone": "America/New_York", "open": "09:30", "close": "16:00"},
    Market.CRYPTO: {"always_open": True},
}
WEEKDAYS = (0, 1, 2, 3, 4)  # 월~금


@dataclass(frozen=True)
class MarketSession:
    """한 시장의 정규장 시간."""

    timezone: str = "UTC"
    open_at: time = time(0, 0)
    close_at: time = time(23, 59)
    days: tuple[int, ...] = WEEKDAYS
    always_open: bool = False

    @classmethod
    def from_config(cls, market: Market, config: AppConfig | None = None) -> MarketSession:
        from market_blog.collectors.assets import MARKET_KEYS

        cfg = config or get_config()
        markets = cfg.markets.get("markets") or {}
        raw: dict = {}
        for key, value in MARKET_KEYS.items():
            if value is market:
                raw = (markets.get(key) or {}).get("session") or {}
                break
        if not raw:
            raw = DEFAULT_SESSIONS.get(market, {})

        if raw.get("always_open"):
            return cls(timezone=raw.get("timezone", "UTC"), always_open=True)

        return cls(
            timezone=raw.get("timezone", "UTC"),
            open_at=_parse_time(raw.get("open", "00:00")),
            close_at=_parse_time(raw.get("close", "23:59")),
            days=tuple(raw.get("days", WEEKDAYS)),
        )

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def is_open(self, at: datetime) -> bool:
        if self.always_open:
            return True
        local = at.astimezone(self.zone)
        if local.weekday() not in self.days:
            return False
        return self.open_at <= local.time() <= self.close_at

    def last_close(self, at: datetime) -> datetime:
        """`at` 시점에서 가장 최근의 마감 시각 (tz-aware)."""
        if self.always_open:
            return at

        local = at.astimezone(self.zone)
        candidate = local.replace(
            hour=self.close_at.hour,
            minute=self.close_at.minute,
            second=0,
            microsecond=0,
        )
        # 아직 오늘 마감 전이거나 휴장일이면 이전 거래일로 거슬러 올라간다.
        for _ in range(8):
            if candidate <= local and candidate.weekday() in self.days:
                return candidate
            candidate -= timedelta(days=1)
        return candidate

    def reference_time(self, at: datetime) -> datetime:
        """신선도를 잴 기준 시각.

        장중이면 지금, 장 마감 후면 마지막 마감 시각.
        """
        return at if self.is_open(at) else self.last_close(at)


def reference_time(market: Market | None, now: datetime, config: AppConfig | None = None):
    """시장을 모르면 지금을 그대로 쓴다."""
    if market is None:
        return now
    return MarketSession.from_config(market, config).reference_time(now)


def is_market_open(market: Market, at: datetime, config: AppConfig | None = None) -> bool:
    return MarketSession.from_config(market, config).is_open(at)


def _parse_time(raw: str) -> time:
    hour, _, minute = str(raw).partition(":")
    return time(int(hour), int(minute or 0))
