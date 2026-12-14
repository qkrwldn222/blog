"""SEC EDGAR Adapter — 미국 공시 + XBRL 재무.

https://www.sec.gov/search-filings/edgar-application-programming-interfaces

두 엔드포인트를 쓴다.
- `/submissions/CIK##########.json`        → 제출 이력 (DISCLOSURE)
- `/api/xbrl/companyfacts/CIK#####.json`   → XBRL 재무 (FINANCIALS)

주의 두 가지:
1. SEC automated access 정책상 연락 가능한 User-Agent 가 필수다 (HttpClient 헤더로 넣는다).
2. submissions 의 `filings.recent` 는 **열 지향(columnar)** 이다.
   `{"form": [...], "filingDate": [...]}` 형태라 인덱스로 zip 해야 한다.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from market_blog.domain.enums import SourceTier
from market_blog.providers.base import Capability, DisclosureProvider, FinancialsProvider
from market_blog.providers.codes import CodeResolver, require_code
from market_blog.providers.dto import DisclosureDTO, FinancialFactDTO
from market_blog.providers.errors import ProviderDataError
from market_blog.providers.http import HttpClient

# us-gaap 태그 → 내부 predicate. 앞에 있는 태그를 우선한다.
TAG_MAP: dict[str, tuple[str, ...]] = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss",),
    "eps": ("EarningsPerShareDiluted", "EarningsPerShareBasic"),
    "gross_profit": ("GrossProfit",),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
}

# 실적으로 인정할 보고서 양식
EARNINGS_FORMS = ("10-Q", "10-K", "20-F")

# 기간 길이로 분기/연간을 구분한다 — YTD 누계가 분기 수치로 섞여 들어오는 것을 막는다.
QUARTER_DAYS = (65, 115)
ANNUAL_DAYS = (330, 400)


class SecProvider(DisclosureProvider, FinancialsProvider):
    """1차 출처 — Tier S."""

    capabilities = frozenset({Capability.DISCLOSURE, Capability.FINANCIALS})
    default_tier = SourceTier.S

    def __init__(
        self,
        http: HttpClient,
        *,
        resolver: CodeResolver | None = None,
        disclosure_ttl: float = 300,
        financials_ttl: float = 86400,
    ) -> None:
        self.name = "sec"
        self._http = http
        self._resolver = resolver
        self._disclosure_ttl = disclosure_ttl
        self._financials_ttl = financials_ttl

    def cik(self, asset_id: str) -> str:
        """SEC 는 10자리 zero-padded CIK 를 요구한다."""
        raw = require_code(self._resolver, asset_id, "sec_cik", self.name)
        return raw.strip().lstrip("CIK").zfill(10)

    # --- DisclosureProvider ---

    def disclosures(
        self,
        asset_id: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
    ) -> list[DisclosureDTO]:
        cik = self.cik(asset_id)
        payload = self._http.get_json(f"/submissions/CIK{cik}.json", ttl=self._disclosure_ttl)
        if not isinstance(payload, dict):
            raise ProviderDataError(self.name, "submissions 응답 형식 오류")

        entity = payload.get("name") or asset_id
        recent = (payload.get("filings") or {}).get("recent") or {}
        items: list[DisclosureDTO] = []

        for row in _unzip_columns(recent):
            filed_at = _filing_datetime(row, self.name)
            if filed_at is None:
                continue
            if since is not None and filed_at < since:
                continue
            if until is not None and filed_at > until:
                continue

            accession = str(row.get("accessionNumber") or "")
            items.append(
                DisclosureDTO(
                    provider=self.name,
                    source_tier=self.default_tier,
                    source_url=_filing_url(cik, accession, row.get("primaryDocument")),
                    asset_id=asset_id,
                    entity_name=entity,
                    disclosure_id=accession,
                    doc_type=str(row.get("form") or "OTHER"),
                    title=str(row.get("primaryDocDescription") or row.get("form") or "").strip()
                    or "SEC filing",
                    filed_at=filed_at,
                )
            )

        items.sort(key=lambda d: d.filed_at, reverse=True)
        return items[:limit]

    # --- FinancialsProvider ---

    def financials(self, asset_id: str, periods: int = 8) -> list[FinancialFactDTO]:
        cik = self.cik(asset_id)
        payload = self._http.get_json(
            f"/api/xbrl/companyfacts/CIK{cik}.json", ttl=self._financials_ttl
        )
        us_gaap = ((payload or {}).get("facts") or {}).get("us-gaap") or {}

        # (predicate, period_label) 당 하나만 남긴다.
        # 정렬 키는 (태그 우선순위, filed, end) 다.
        best: dict[tuple[str, str], tuple[tuple[int, str, str], FinancialFactDTO]] = {}

        for predicate, tags in TAG_MAP.items():
            # **태그가 존재한다고 거기서 멈추면 안 된다.**
            # 회사가 도중에 태그를 바꾸면 옛 태그에 과거 데이터만 남는다.
            # (NVDA: RevenueFromContractWith... 는 2022년까지, 이후는 Revenues)
            # 첫 태그에서 break 하면 현재 매출이 통째로 빠진 실적 기사가 나온다.
            for index, tag in enumerate(tags):
                concept = us_gaap.get(tag)
                if not concept:
                    continue
                for unit, entries in (concept.get("units") or {}).items():
                    for entry in entries:
                        fact = self._to_fact(asset_id, cik, predicate, unit, entry)
                        if fact is None or fact.period_label is None:
                            continue
                        key = (predicate, fact.period_label)
                        # 우선순위: 선호 태그 > 최근 제출 > 늦은 기준일.
                        # 같은 보고서 안에 현재값과 전기 비교값이 함께 들어 있고
                        # 둘 다 같은 fy/fp/filed 를 갖는다 — end 까지 봐야 구분된다.
                        rank = (
                            -index,
                            str(entry.get("filed") or ""),
                            str(entry.get("end") or ""),
                        )
                        current = best.get(key)
                        if current is None or rank > current[0]:
                            best[key] = (rank, fact)

        facts = [fact for _, fact in best.values()]
        facts.sort(key=lambda f: f.effective_at, reverse=True)
        keep = _latest_period_labels(facts, periods)
        return [f for f in facts if f.period_label in keep]

    def _to_fact(
        self, asset_id: str, cik: str, predicate: str, unit: str, entry: dict[str, Any]
    ) -> FinancialFactDTO | None:
        form = str(entry.get("form") or "")
        if form not in EARNINGS_FORMS:
            return None

        period_label = _period_label(entry)
        if period_label is None:
            return None

        end = _parse_date(entry.get("end"))
        if end is None:
            return None

        start = _parse_date(entry.get("start"))
        if start is not None and not _duration_matches(start, end, entry.get("fp")):
            return None  # YTD 누계 등 기간이 맞지 않는 값

        value = entry.get("val")
        if value is None:
            return None

        accession = str(entry.get("accn") or "")
        return FinancialFactDTO(
            provider=self.name,
            source_tier=self.default_tier,
            source_url=_filing_url(cik, accession, None),
            subject=asset_id,
            predicate=predicate,
            value=str(value),
            value_num=float(value),
            unit=unit,
            period_label=period_label,
            effective_at=end,
            fiscal_period_end=end,
        )

    def close(self) -> None:
        self._http.close()


# --- 파싱 헬퍼 ---


def _unzip_columns(recent: dict[str, Any]) -> list[dict[str, Any]]:
    """열 지향 응답을 행 목록으로 바꾼다."""
    columns = {k: v for k, v in recent.items() if isinstance(v, list)}
    if not columns:
        return []
    length = min(len(v) for v in columns.values())
    return [{k: v[i] for k, v in columns.items()} for i in range(length)]


def _filing_datetime(row: dict[str, Any], provider: str) -> datetime | None:
    """acceptanceDateTime 이 있으면 그걸 쓰고, 없으면 제출일 자정(UTC)."""
    raw = row.get("acceptanceDateTime")
    if raw:
        try:
            return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            pass
    return _parse_date(row.get("filingDate"))


def _parse_date(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.combine(date.fromisoformat(str(raw)), datetime.min.time(), tzinfo=UTC)
    except ValueError:
        return None


def _filing_url(cik: str, accession: str, document: Any) -> str:
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}"
    if not accession:
        return base
    folder = accession.replace("-", "")
    return f"{base}/{folder}/{document}" if document else f"{base}/{folder}/"


def _period_label(entry: dict[str, Any]) -> str | None:
    """`fy`/`fp` → `2026-Q2` 또는 `FY2026`."""
    fy, fp = entry.get("fy"), entry.get("fp")
    if not fy or not fp:
        return None
    return f"FY{fy}" if str(fp).upper() == "FY" else f"{fy}-{fp}"


def _duration_matches(start: datetime, end: datetime, fp: Any) -> bool:
    days = (end - start).days
    low, high = ANNUAL_DAYS if str(fp).upper() == "FY" else QUARTER_DAYS
    return low <= days <= high


def _latest_period_labels(facts: list[FinancialFactDTO], periods: int) -> set[str]:
    seen: list[str] = []
    for fact in facts:
        if fact.period_label and fact.period_label not in seen:
            seen.append(fact.period_label)
        if len(seen) >= periods:
            break
    return set(seen)
