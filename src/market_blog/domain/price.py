"""PriceSnapshot — 시점별 시세.

설계서 §25 의 모델. 금액은 Decimal, 비율/배수는 float 로 둔다.
(등락률·거래량배수는 SQL 정렬 대상이므로 float, 금액은 정밀도 우선으로 Decimal)
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from market_blog.domain.base import Base, DecimalText, TZDateTime, utcnow

if TYPE_CHECKING:
    from market_blog.domain.asset import Asset


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"
    __table_args__ = (
        UniqueConstraint("asset_id", "timestamp", "interval", name="uq_price_asset_ts"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)

    # 해당 캔들/시세의 기준 시각 (tz-aware, UTC 저장)
    timestamp: Mapped[datetime] = mapped_column(TZDateTime, index=True)
    interval: Mapped[str] = mapped_column(String(8), default="1d")  # quote | 1d | 1h ...

    price: Mapped[Decimal] = mapped_column(DecimalText(40))
    open: Mapped[Decimal | None] = mapped_column(DecimalText(40), default=None)
    high: Mapped[Decimal | None] = mapped_column(DecimalText(40), default=None)
    low: Mapped[Decimal | None] = mapped_column(DecimalText(40), default=None)
    previous_close: Mapped[Decimal | None] = mapped_column(DecimalText(40), default=None)

    # 등락률 (0.042 = +4.2%). 정렬/스크리닝 대상이라 float.
    change_rate: Mapped[float | None] = mapped_column(Float, default=None, index=True)

    volume: Mapped[int | None] = mapped_column(BigInteger, default=None)
    value: Mapped[Decimal | None] = mapped_column(DecimalText(40), default=None)  # 거래대금

    source: Mapped[str] = mapped_column(String(40))  # provider 이름 (upbit, kis, ...)
    retrieved_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)

    asset: Mapped[Asset] = relationship(back_populates="prices")

    def __repr__(self) -> str:
        return f"<PriceSnapshot {self.asset_id} {self.timestamp:%Y-%m-%d} {self.price}>"
