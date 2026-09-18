"""watchlist 동기화.

`config/markets.yaml` 의 감시 종목을 DB 의 Asset 으로 만든다.
provider_codes 는 여기서 들어가고, 이후 Adapter 가 RepositoryCodeResolver 로 읽는다.
"""

from __future__ import annotations

from market_blog.config import AppConfig, get_config
from market_blog.domain.asset import Asset
from market_blog.domain.enums import AssetType, Market
from market_blog.repository.assets import AssetRepository

# config 의 market 키 → 도메인 enum
MARKET_KEYS: dict[str, Market] = {
    "korea": Market.KOREA,
    "us": Market.US,
    "crypto": Market.CRYPTO,
}


def sync_watchlist(session, config: AppConfig | None = None) -> list[Asset]:  # noqa: ANN001
    """설정의 watchlist 를 DB 에 반영하고 Asset 목록을 돌려준다."""
    cfg = config or get_config()
    repo = AssetRepository(session)
    markets = cfg.markets.get("markets") or {}
    synced: list[Asset] = []

    for key, market_cfg in markets.items():
        if not market_cfg.get("enabled"):
            continue
        market = MARKET_KEYS.get(key)
        if market is None:
            continue

        currency = market_cfg.get("currency", "KRW")
        for entry in market_cfg.get("watchlist") or []:
            asset_id = entry["id"]
            _, _, symbol = asset_id.partition(":")
            synced.append(
                repo.upsert(
                    Asset(
                        id=asset_id,
                        symbol=symbol,
                        name=entry.get("name", symbol),
                        market=market,
                        asset_type=AssetType(entry.get("asset_type", "STOCK")),
                        currency=entry.get("currency", currency),
                        sector=entry.get("sector"),
                        industry=entry.get("industry"),
                        provider_codes=entry.get("codes") or {},
                        is_watchlist=True,
                    )
                )
            )

    return synced
