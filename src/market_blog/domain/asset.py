"""Asset — 종목 / 코인 / 지수 / 거시지표의 식별 단위.

id 는 `{VENUE}:{SYMBOL}` 형식의 자연키다.
예: `KRX:005930`, `NASDAQ:NVDA`, `CRYPTO:BTC`, `MACRO:US10Y`
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Enum, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from market_blog.domain.base import Base, TZDateTime, utcnow
from market_blog.domain.enums import AssetType, Market

if TYPE_CHECKING:
    from market_blog.domain.event import Event
    from market_blog.domain.price import PriceSnapshot


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(200))
    market: Mapped[Market] = mapped_column(Enum(Market, native_enum=False), index=True)
    asset_type: Mapped[AssetType] = mapped_column(Enum(AssetType, native_enum=False))
    currency: Mapped[str] = mapped_column(String(8))
    sector: Mapped[str | None] = mapped_column(String(100), default=None)
    industry: Mapped[str | None] = mapped_column(String(100), default=None)

    # Provider 별 코드 매핑. 예: {"dart": "00126380", "sec_cik": "0001045810"}
    # Provider 응답 원본이 아니라 "식별자만" 담는다.
    provider_codes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # 관심 종목 여부 — Market Scanner 의 기본 대상
    is_watchlist: Mapped[bool] = mapped_column(default=False, index=True)

    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, onupdate=utcnow)

    events: Mapped[list[Event]] = relationship(back_populates="asset", cascade="all, delete-orphan")
    prices: Mapped[list[PriceSnapshot]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )

    @staticmethod
    def make_id(venue: str, symbol: str) -> str:
        return f"{venue.upper()}:{symbol.upper()}"

    @property
    def venue(self) -> str:
        return self.id.split(":", 1)[0]

    def __repr__(self) -> str:
        return f"<Asset {self.id} {self.name!r}>"
