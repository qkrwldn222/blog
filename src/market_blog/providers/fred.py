"""FRED Adapter — 미국 거시경제 시계열.

https://fred.stlouisfed.org/docs/api/fred/

주의: 결측 관측치는 값이 "." 로 온다. 그대로 Decimal 로 바꾸면 터지므로 건너뛴다.
관측 날짜는 시각 정보가 없으므로 UTC 자정으로 둔다.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from market_blog.domain.enums import SourceTier
from market_blog.providers.base import Capability, MacroProvider
from market_blog.providers.dto import MacroPointDTO
from market_blog.providers.errors import ProviderDataError
from market_blog.providers.http import HttpClient

MISSING = "."


class FredProvider(MacroProvider):
    """중앙은행/정부 통계 계열 — Tier S."""

    capabilities = frozenset({Capability.MACRO})
    default_tier = SourceTier.S

    def __init__(self, http: HttpClient, api_key: str, *, ttl: float = 3600) -> None:
        self.name = "fred"
        self._http = http
        self._api_key = api_key
        self._ttl = ttl
        self._titles: dict[str, str | None] = {}

    def series(self, series_id: str, since: datetime | None = None) -> list[MacroPointDTO]:
        params: dict[str, Any] = {
            "series_id": series_id,
            "api_key": self._api_key,
            "file_type": "json",
        }
        if since is not None:
            params["observation_start"] = since.astimezone(UTC).date().isoformat()

        payload = self._http.get_json("/series/observations", params, ttl=self._ttl)
        observations = payload.get("observations") if isinstance(payload, dict) else None
        if observations is None:
            raise ProviderDataError(self.name, f"observations 없음: {series_id}")

        title = self._series_title(series_id)
        points: list[MacroPointDTO] = []
        for row in observations:
            value = self._parse_value(row.get("value"))
            if value is None:
                continue  # 결측치는 조용히 건너뛴다 — 없는 수치를 만들지 않는다
            points.append(
                MacroPointDTO(
                    provider=self.name,
                    source_tier=self.default_tier,
                    source_url=f"https://fred.stlouisfed.org/series/{series_id}",
                    series_id=series_id,
                    title=title,
                    value=value,
                    unit=self._units.get(series_id),
                    observed_at=_parse_date(row.get("date"), self.name),
                )
            )
        return sorted(points, key=lambda p: p.observed_at)

    def _parse_value(self, raw: Any) -> Decimal | None:
        if raw is None or str(raw).strip() in ("", MISSING):
            return None
        try:
            return Decimal(str(raw).strip())
        except InvalidOperation:
            return None

    _units: dict[str, str | None] = {}

    def _series_title(self, series_id: str) -> str | None:
        """시리즈 메타데이터는 거의 안 바뀌므로 길게 캐시하고 실패해도 넘어간다."""
        if series_id in self._titles:
            return self._titles[series_id]

        title: str | None = None
        try:
            payload = self._http.get_json(
                "/series",
                {"series_id": series_id, "api_key": self._api_key, "file_type": "json"},
                ttl=604800,
            )
            entries = payload.get("seriess") if isinstance(payload, dict) else None
            if entries:
                title = entries[0].get("title")
                self._units[series_id] = entries[0].get("units_short") or entries[0].get("units")
        except ProviderDataError:
            title = None  # 제목이 없다고 관측치를 버리지는 않는다

        self._titles[series_id] = title
        return title

    def close(self) -> None:
        self._http.close()


def _parse_date(raw: Any, provider: str) -> datetime:
    if not raw:
        raise ProviderDataError(provider, "observation date 누락")
    try:
        return datetime.combine(date.fromisoformat(str(raw)), datetime.min.time(), tzinfo=UTC)
    except ValueError as exc:
        raise ProviderDataError(provider, f"날짜 형식 오류: {raw}") from exc
