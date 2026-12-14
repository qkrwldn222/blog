"""Cross Asset Linker (설계서 §12).

개별 종목만 보지 않고 관련 자산을 함께 본다.
NVDA 를 쓸 때 AMD/TSM/SOXX/NASDAQ/US10Y 를 같이 보면 한 단계 깊은 글이 된다.

관계는 `config/markets.yaml` 의 `cross_asset` 에서 읽는다 (하드코딩하지 않는다).
"""

from __future__ import annotations

from dataclasses import dataclass

from market_blog.config import AppConfig, get_config


@dataclass(frozen=True)
class RelatedAsset:
    asset_id: str
    name: str | None = None
    change_rate: float | None = None
    price: float | None = None
    as_of: str | None = None
    # 고점 대비 위치. 비교 글의 핵심 재료라 현재가만으로는 부족하다.
    period_high: float | None = None
    window_days: int | None = None
    drawdown_from_high: float | None = None

    @property
    def has_data(self) -> bool:
        return self.change_rate is not None or self.price is not None


def related_asset_ids(asset_id: str, config: AppConfig | None = None) -> list[str]:
    cfg = config or get_config()
    return list((cfg.markets.get("cross_asset") or {}).get(asset_id) or [])


LEVEL_HISTORY_DAYS = 400


def collect_related(
    session,  # noqa: ANN001
    asset_id: str,
    config: AppConfig | None = None,
) -> list[RelatedAsset]:
    """관련 자산의 최신 시세를 붙여 돌려준다.

    데이터가 없는 자산도 목록에는 남긴다 — Writer 가 "아직 확인되지 않음"으로 다룰 수 있게.
    """
    from market_blog.repository.assets import AssetRepository, PriceRepository

    assets = AssetRepository(session)
    prices = PriceRepository(session)
    related: list[RelatedAsset] = []

    for related_id in related_asset_ids(asset_id, config):
        asset = assets.get(related_id)
        snapshot = prices.latest(related_id, interval="quote") or prices.latest(related_id)
        # **관련 자산의 고점 대비 위치까지 싣는다.**
        # "이더리움은 고점 -1.4%인데 비트코인은 -8.3%" 같은 비교가 이 글의 핵심인데,
        # 현재가만 실으면 그 비교를 쓸 수 없다 (팩에 없는 수치가 되어 반려된다).
        levels = _levels_for(prices, related_id, snapshot)
        related.append(
            RelatedAsset(
                asset_id=related_id,
                name=asset.name if asset else None,
                change_rate=snapshot.change_rate if snapshot else None,
                price=float(snapshot.price) if snapshot else None,
                as_of=snapshot.timestamp.isoformat() if snapshot else None,
                period_high=levels.high if levels else None,
                window_days=levels.window_days if levels else None,
                drawdown_from_high=levels.drawdown_from_high if levels else None,
            )
        )

    return related


def _levels_for(prices, related_id: str, snapshot):  # noqa: ANN001, ANN202
    """관련 자산의 기간 고점. 이력이 없으면 None — 지어내지 않는다."""
    from datetime import timedelta

    from market_blog.domain.base import utcnow
    from market_blog.intelligence.price_levels import compute_price_levels

    if snapshot is None:
        return None
    history = prices.history(
        related_id, since=utcnow() - timedelta(days=LEVEL_HISTORY_DAYS), interval="1d"
    )
    if not history:
        return None
    return compute_price_levels(
        related_id, history, current=snapshot.price, as_of=snapshot.timestamp
    )
