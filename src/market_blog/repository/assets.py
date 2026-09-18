"""Asset / PriceSnapshot 저장소."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from market_blog.domain.asset import Asset
from market_blog.domain.enums import Market
from market_blog.domain.price import PriceSnapshot
from market_blog.repository.base import BaseRepository


class AssetRepository(BaseRepository[Asset]):
    model = Asset

    def get_by_symbol(self, symbol: str) -> Asset | None:
        """`NVDA` 처럼 venue 없이 조회. 중복 심볼이 있으면 첫 번째를 준다."""
        stmt = select(Asset).where(Asset.symbol == symbol.upper()).limit(1)
        return self.session.scalars(stmt).first()

    def by_market(self, market: Market) -> list[Asset]:
        return list(self.session.scalars(select(Asset).where(Asset.market == market)))

    def watchlist(self, market: Market | None = None) -> list[Asset]:
        stmt = select(Asset).where(Asset.is_watchlist.is_(True))
        if market is not None:
            stmt = stmt.where(Asset.market == market)
        return list(self.session.scalars(stmt))

    def upsert(self, asset: Asset) -> Asset:
        """id(자연키) 기준으로 있으면 갱신, 없으면 추가한다."""
        existing = self.get(asset.id)
        if existing is None:
            return self.add(asset)
        for field in (
            "symbol",
            "name",
            "market",
            "asset_type",
            "currency",
            "sector",
            "industry",
            "provider_codes",
            "is_watchlist",
        ):
            setattr(existing, field, getattr(asset, field))
        self.session.flush()
        return existing


class PriceRepository(BaseRepository[PriceSnapshot]):
    model = PriceSnapshot

    def upsert(self, snapshot: PriceSnapshot) -> PriceSnapshot:
        """(asset_id, timestamp, interval) 이 같으면 갱신한다.

        같은 시각의 시세를 다시 받는 일은 정상이다 (재스캔, 캐시 응답).
        그대로 insert 하면 UNIQUE 위반으로 수집이 통째로 중단된다.
        """
        stmt = select(PriceSnapshot).where(
            PriceSnapshot.asset_id == snapshot.asset_id,
            PriceSnapshot.timestamp == snapshot.timestamp,
            PriceSnapshot.interval == snapshot.interval,
        )
        existing = self.session.scalars(stmt).first()
        if existing is None:
            return self.add(snapshot)

        for field in (
            "price",
            "open",
            "high",
            "low",
            "previous_close",
            "change_rate",
            "volume",
            "value",
            "source",
            "retrieved_at",
        ):
            setattr(existing, field, getattr(snapshot, field))
        self.session.flush()
        return existing

    def exists(self, asset_id: str, timestamp, interval: str) -> bool:  # noqa: ANN001
        stmt = select(PriceSnapshot.id).where(
            PriceSnapshot.asset_id == asset_id,
            PriceSnapshot.timestamp == timestamp,
            PriceSnapshot.interval == interval,
        )
        return self.session.scalars(stmt).first() is not None

    def latest(self, asset_id: str, interval: str = "1d") -> PriceSnapshot | None:
        stmt = (
            select(PriceSnapshot)
            .where(PriceSnapshot.asset_id == asset_id, PriceSnapshot.interval == interval)
            .order_by(PriceSnapshot.timestamp.desc())
            .limit(1)
        )
        return self.session.scalars(stmt).first()

    def history(
        self,
        asset_id: str,
        since: datetime | None = None,
        until: datetime | None = None,
        interval: str = "1d",
    ) -> list[PriceSnapshot]:
        stmt = select(PriceSnapshot).where(
            PriceSnapshot.asset_id == asset_id, PriceSnapshot.interval == interval
        )
        if since is not None:
            stmt = stmt.where(PriceSnapshot.timestamp >= since)
        if until is not None:
            stmt = stmt.where(PriceSnapshot.timestamp <= until)
        return list(self.session.scalars(stmt.order_by(PriceSnapshot.timestamp)))

    def movers(self, market: Market, limit: int = 20) -> list[PriceSnapshot]:
        """등락률 절대값이 큰 최신 스냅샷 — Surprise Detector 의 입력."""
        stmt = (
            select(PriceSnapshot)
            .join(Asset)
            .where(Asset.market == market, PriceSnapshot.change_rate.is_not(None))
            .order_by(PriceSnapshot.timestamp.desc())
            .limit(limit * 5)
        )
        rows = list(self.session.scalars(stmt))
        rows.sort(key=lambda p: abs(p.change_rate or 0.0), reverse=True)
        return rows[:limit]
