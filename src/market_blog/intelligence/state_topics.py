"""상태 글감 — 사건이 없어도 쓸 것이 있는 날 (설계서 §16.6 CRYPTO_UPDATE).

글감 후보는 전부 **사건**에서 나온다. 그런데 "200일 최고가 대비 -1.4%" 는 사건이
아니다 — 아무 일도 일어나지 않았다. 그래서 데이터는 흥미로운데 글감이 0인 날이 생긴다.

여기서는 **상태 자체를 글감으로** 만든다. 다만 세 가지로 양을 제한한다.

1. **후킹이 있을 때만 만든다.** 고점 근처도 아니고 크게 내려온 것도 아니면
   쓸 이야기가 없다 (§54 — 억지로 채우지 않는다).
2. **상태가 바뀔 때만 새 글이다.** `dedup_key` 에 후킹 종류를 넣는다.
   "고점 근접" 글을 쓴 뒤 상태가 그대로면 중복 판정에 걸려 다시 쓰지 않는다.
3. **표본이 짧으면 만들지 않는다.** 후킹 판정 자체가 `min_window_days` 로 막힌다.

사건 기반 글감보다 중요도를 낮게 잡는다 — 진짜 사건이 있는 날에는 그쪽이 먼저다.
"""

from __future__ import annotations

from market_blog.config import AppConfig, get_config
from market_blog.domain.asset import Asset
from market_blog.domain.enums import ArticleType, Market
from market_blog.intelligence.hooks import (
    HookKind,
    TitleHook,
    available_hooks,
    divergence_hook,
)
from market_blog.intelligence.price_levels import (
    DEFAULT_MIN_WINDOW_DAYS,
    DEFAULT_NEAR_HIGH_PCT,
    compute_price_levels,
)
from market_blog.intelligence.topic import MarketState, TopicCandidate

# 후킹 종류별 중요도. 사건 기반 글감(0.45~0.9)보다 낮게 둔다.
HOOK_IMPORTANCE = {
    HookKind.PERIOD_HIGH: 0.55,
    HookKind.NEAR_HIGH: 0.40,
    HookKind.DEEP_DRAWDOWN: 0.40,
    HookKind.PEER_DIVERGENCE: 0.45,
}

# 시장별 상태 글 유형
STATE_ARTICLE_TYPE = {
    Market.CRYPTO: ArticleType.CRYPTO_UPDATE,
    Market.KOREA: ArticleType.COMPANY_UPDATE,
    Market.US: ArticleType.COMPANY_UPDATE,
}

LEVEL_HISTORY_DAYS = 400


def generate_state_candidates(
    session,  # noqa: ANN001
    *,
    market: Market | None = None,
    config: AppConfig | None = None,
) -> list[TopicCandidate]:
    """시세 위치만으로 만들 수 있는 글감. 후킹이 없으면 빈 목록이다."""
    from datetime import timedelta

    from market_blog.domain.base import utcnow
    from market_blog.repository.assets import AssetRepository, PriceRepository

    cfg = config or get_config()
    hooks_cfg = cfg.get("writing.hooks", {}) or {}
    if not hooks_cfg.get("enabled", True):
        return []

    prices = PriceRepository(session)
    since = utcnow() - timedelta(days=LEVEL_HISTORY_DAYS)
    candidates: list[TopicCandidate] = []

    assets = list(AssetRepository(session).watchlist(market))
    # 또래 비교를 하려면 같은 시장 자산들의 위치를 먼저 알아야 한다.
    all_levels: dict[str, tuple[str, object]] = {}
    for other in assets:
        history = prices.history(other.id, since=since, interval="1d")
        quote = prices.latest(other.id, interval="quote") or prices.latest(other.id)
        if not history or quote is None:
            continue
        levels = compute_price_levels(
            other.id, history, current=quote.price, as_of=quote.timestamp
        )
        if levels is not None:
            all_levels[other.id] = (other.name or other.symbol, levels)

    for asset in assets:
        history = prices.history(asset.id, since=since, interval="1d")
        quote = prices.latest(asset.id, interval="quote") or prices.latest(asset.id)
        if not history or quote is None:
            continue

        levels = compute_price_levels(
            asset.id, history, current=quote.price, as_of=quote.timestamp
        )
        hooks = available_hooks(
            levels,
            asset_name=asset.name or asset.symbol,
            minimum_window_days=int(
                hooks_cfg.get("min_window_days", DEFAULT_MIN_WINDOW_DAYS)
            ),
            near_high_pct=float(hooks_cfg.get("near_high_pct", DEFAULT_NEAR_HIGH_PCT)),
            deep_drawdown_pct=float(hooks_cfg.get("deep_drawdown_pct", 0.20)),
        )
        if levels is not None and not hooks:
            # 중간 구간이라도 **또래와 갈렸으면** 이야기가 된다.
            peers = [
                (name, peer)
                for asset_id, (name, peer) in all_levels.items()
                if asset_id != asset.id and peer.asset_id != asset.id
            ]
            divergence = divergence_hook(
                levels,
                peers,
                asset_name=asset.name or asset.symbol,
                minimum_window_days=int(
                    hooks_cfg.get("min_window_days", DEFAULT_MIN_WINDOW_DAYS)
                ),
                divergence_pp=float(hooks_cfg.get("divergence_pp", 5.0)),
            )
            if divergence is not None:
                hooks = [divergence]

        if not hooks or levels is None:
            continue

        candidates.append(
            TopicCandidate(
                asset=asset,
                events=[],
                article_type=STATE_ARTICLE_TYPE.get(asset.market, ArticleType.COMPANY_UPDATE),
                state=_state_for(session, asset, hooks[0], levels, quote),
            )
        )

    candidates.sort(key=lambda c: c.importance, reverse=True)
    return candidates


def _state_for(session, asset: Asset, hook: TitleHook, levels, quote) -> MarketState:  # noqa: ANN001
    name = asset.name or asset.symbol
    return MarketState(
        # **상태가 바뀔 때만 새 글이다.** 종류가 같으면 같은 주제로 본다.
        key=f"state:{asset.id}:{hook.kind.value}",
        title=f"{name} {hook.label}",
        summary=hook.evidence,
        importance=HOOK_IMPORTANCE.get(hook.kind, 0.35),
        observed_at=quote.timestamp,
        sources=[_price_source(session, asset, quote)],
        metrics={
            "price": levels.current,
            "period_high": levels.high,
            "window_days": levels.window_days,
            "drawdown_from_high": levels.drawdown_from_high,
        },
    )


def _price_source(session, asset: Asset, quote):  # noqa: ANN001, ANN202
    """시세를 준 거래소가 1차 출처다.

    이걸 남기지 않으면 상태 글이 `NO_PRIMARY_SOURCE` 로 막힌다 —
    실제로는 거래소 원장에서 온 값인데 출처가 비어 보이기 때문이다.
    """
    from market_blog.collectors.persistence import ensure_source
    from market_blog.domain.enums import SourceTier

    return ensure_source(
        session,
        url=f"internal://{quote.source}/{asset.id}",
        publisher=quote.source,
        title=f"{asset.name or asset.symbol} 시세 ({quote.source})",
        tier=SourceTier.S,
        published_at=quote.timestamp,
        freshness_kind="quote",
    )
