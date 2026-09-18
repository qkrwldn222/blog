"""Freshness Score (설계서 §10).

금융 정보는 종류마다 상하는 속도가 다르다.
현재가는 몇 분이면 낡고, 기업 기본정보는 몇 달이 지나도 쓸 만하다.

half-life 기반 지수 감쇠를 쓴다. 경과 시간이 half-life 면 0.5, 두 배면 0.25.
이 점수로 "오래된 현재가를 최신 정보처럼 쓰는 것"을 막는다.
"""

from __future__ import annotations

from datetime import datetime

from market_blog.config import AppConfig, get_config
from market_blog.domain.base import utcnow
from market_blog.domain.enums import Market

# config 에 값이 없을 때 쓰는 기본 half-life (분)
DEFAULT_HALF_LIFE_MIN: dict[str, float] = {
    "quote": 30,
    "news": 720,
    "disclosure": 4320,
    "earnings": 43200,
    "company_profile": 259200,
}

# 이 점수 미만이면 "낡은 데이터"로 본다 (STALE_PRICE 판정에 사용).
STALE_THRESHOLD = 0.25


def half_life_minutes(kind: str, config: AppConfig | None = None) -> float:
    cfg = config or get_config()
    configured = cfg.get("scoring.freshness_half_life_min") or {}
    return float(configured.get(kind, DEFAULT_HALF_LIFE_MIN.get(kind, 720)))


def freshness_score(
    kind: str,
    moment: datetime,
    *,
    now: datetime | None = None,
    config: AppConfig | None = None,
    market: Market | None = None,
) -> float:
    """0.0 ~ 1.0. 미래 시각은 1.0 으로 취급한다 (시계 오차 방어).

    `market` 을 주면 **장이 닫혀 있을 때 마지막 마감 시각을 기준**으로 잰다.
    미국장 마감 종가는 한국 아침에도 낡은 값이 아니라 최신값이다.
    """
    reference = now or utcnow()
    if market is not None:
        from market_blog.intelligence.market_hours import reference_time

        reference = reference_time(market, reference, config)

    elapsed_min = (reference - moment).total_seconds() / 60
    if elapsed_min <= 0:
        return 1.0

    half_life = half_life_minutes(kind, config)
    if half_life <= 0:
        return 0.0
    return float(0.5 ** (elapsed_min / half_life))


def is_stale(
    kind: str,
    moment: datetime,
    *,
    now: datetime | None = None,
    config: AppConfig | None = None,
    market: Market | None = None,
) -> bool:
    """글에 쓰기엔 너무 낡았는지."""
    return freshness_score(kind, moment, now=now, config=config, market=market) < STALE_THRESHOLD
