"""Open DART Adapter — 국내 공시 + 재무.

https://opendart.fss.or.kr/

두 엔드포인트를 쓴다.
- `/list.json`                 → 공시검색 (DISCLOSURE)
- `/fnlttSinglAcntAll.json`    → 단일회사 전체 재무제표 (FINANCIALS)

주의:
- HTTP 200 이어도 본문 `status` 가 오류 코드일 수 있다. 반드시 확인한다.
- 날짜(`rcept_dt`)는 `YYYYMMDD` 이고 시각이 없다. 한국시간 자정으로 둔다.
- 금액은 `"1,234,567"` 처럼 콤마가 섞인 문자열이고, 음수는 `"-"` 로 온다.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from market_blog.domain.enums import SourceTier
from market_blog.providers.base import Capability, DisclosureProvider, FinancialsProvider
from market_blog.providers.codes import CodeResolver, require_code
from market_blog.providers.dto import DisclosureDTO, FinancialFactDTO
from market_blog.providers.errors import (
    ProviderAuthError,
    ProviderDataError,
    ProviderRateLimitError,
)
from market_blog.providers.http import HttpClient

KST = ZoneInfo("Asia/Seoul")

STATUS_OK = "000"
STATUS_NO_DATA = "013"

# 본문 status 코드 → 예외
_STATUS_ERRORS: dict[str, type[Exception]] = {
    "020": ProviderRateLimitError,  # 사용한도 초과
    "021": ProviderRateLimitError,
    "900": ProviderDataError,
    "901": ProviderAuthError,  # 인증키 오류
}

# 보고서 코드 → 기간 라벨 접미사
REPORT_CODES = {
    "11013": "Q1",
    "11012": "Q2",  # 반기보고서
    "11014": "Q3",
    "11011": "FY",  # 사업보고서
}

# DART 계정명 → 내부 predicate
#
# **계정명은 보고서 종류마다 바뀐다.** 사업보고서는 "당기순이익", 반기는 "반기순이익",
# 분기는 "분기순이익"이다. 연간 명칭만 넣어두면 분기 순이익이 통째로 빠지는데,
# 매출·영업이익은 정상적으로 들어오므로 스캔은 성공으로 보인다.
#
# 부분 일치로 매칭하면 안 된다 — 아래는 전부 **다른 값**이다:
#   "지배회사지분 반기순이익"   지배주주 지분만
#   "법인세비용차감전순이익"     세전이익
#   "기말 현금및현금성자산"      현금흐름표 값 (재무상태표 잔액이 아니다)
#   "희석주당~"                희석 기준 (기본 EPS 와 다르다)
ACCOUNT_MAP: dict[str, str] = {
    # 매출
    "매출액": "revenue",
    "수익(매출액)": "revenue",
    "영업수익": "revenue",
    # 매출총이익
    "매출총이익": "gross_profit",
    "매출총이익(손실)": "gross_profit",
    # 영업이익
    "영업이익": "operating_income",
    "영업이익(손실)": "operating_income",
    # 순이익 — 기간 명칭이 보고서마다 다르다
    "당기순이익": "net_income",
    "당기순이익(손실)": "net_income",
    "반기순이익": "net_income",
    "반기순이익(손실)": "net_income",
    "분기순이익": "net_income",
    "분기순이익(손실)": "net_income",
    # 기본주당이익 — 회사마다 표기가 다르다
    "기본주당이익": "eps",
    "기본주당이익(손실)": "eps",
    "기본주당순이익": "eps",
    "기본주당순이익(손실)": "eps",
    "기본주당반기순이익": "eps",
    "기본주당분기순이익": "eps",
    # 현금 — 재무상태표 잔액
    "현금및현금성자산": "cash",
}

# 같은 계정명이 여러 재무제표에 중복으로 실리고 **값이 다를 수 있다.**
# 예: 자본변동표(SCE)의 "반기순이익"은 자본 구성요소별로 여러 행이 나온다.
# 손익계산서를 먼저 보고, 없으면 다음 표로 내려간다.
STATEMENT_PRIORITY = ("IS", "CIS", "BS", "CF", "SCE")


class DartProvider(DisclosureProvider, FinancialsProvider):
    """금융감독원 전자공시 — Tier S."""

    capabilities = frozenset({Capability.DISCLOSURE, Capability.FINANCIALS})
    default_tier = SourceTier.S

    def __init__(
        self,
        http: HttpClient,
        api_key: str,
        *,
        resolver: CodeResolver | None = None,
        disclosure_ttl: float = 300,
        financials_ttl: float = 86400,
    ) -> None:
        self.name = "dart"
        self._http = http
        self._api_key = api_key
        self._resolver = resolver
        self._disclosure_ttl = disclosure_ttl
        self._financials_ttl = financials_ttl

    def corp_code(self, asset_id: str) -> str:
        return require_code(self._resolver, asset_id, "dart", self.name)

    def _get(self, path: str, params: dict[str, Any], ttl: float) -> dict[str, Any]:
        """DART 는 HTTP 200 + 본문 오류코드로 실패를 알린다."""
        payload = self._http.get_json(path, {**params, "crtfc_key": self._api_key}, ttl=ttl)
        if not isinstance(payload, dict):
            raise ProviderDataError(self.name, f"{path} 응답 형식 오류")

        status = str(payload.get("status", ""))
        if status == STATUS_OK:
            return payload
        if status == STATUS_NO_DATA:
            return {"list": []}  # 조회 결과 없음은 오류가 아니다

        error_cls = _STATUS_ERRORS.get(status, ProviderDataError)
        raise error_cls(self.name, f"status={status} {payload.get('message', '')}")

    # --- DisclosureProvider ---

    def disclosures(
        self,
        asset_id: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
    ) -> list[DisclosureDTO]:
        params: dict[str, Any] = {
            "corp_code": self.corp_code(asset_id),
            "page_count": min(limit, 100),
        }
        if since is not None:
            params["bgn_de"] = since.astimezone(KST).strftime("%Y%m%d")
        if until is not None:
            params["end_de"] = until.astimezone(KST).strftime("%Y%m%d")

        payload = self._get("/list.json", params, self._disclosure_ttl)
        items: list[DisclosureDTO] = []

        for row in payload.get("list") or []:
            filed_at = _parse_kst_date(row.get("rcept_dt"))
            if filed_at is None:
                continue
            receipt = str(row.get("rcept_no") or "")
            report_name = str(row.get("report_nm") or "").strip()
            items.append(
                DisclosureDTO(
                    provider=self.name,
                    source_tier=self.default_tier,
                    source_url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}",
                    asset_id=asset_id,
                    entity_name=str(row.get("corp_name") or ""),
                    disclosure_id=receipt,
                    doc_type=_doc_type(report_name),
                    title=report_name,
                    summary=str(row.get("rm") or "") or None,
                    filed_at=filed_at,
                )
            )

        items.sort(key=lambda d: (d.filed_at, d.disclosure_id), reverse=True)
        return items[:limit]

    # --- FinancialsProvider ---

    def financials(self, asset_id: str, periods: int = 8) -> list[FinancialFactDTO]:
        """최근 분기부터 거슬러 올라가며 `periods` 개 기간을 모은다.

        DART 는 한 번에 한 보고서만 주므로 기간 수만큼 호출이 필요하다.
        """
        corp_code = self.corp_code(asset_id)
        facts: list[FinancialFactDTO] = []
        collected: list[str] = []

        for year, report_code in _recent_report_slots(periods):
            if len(collected) >= periods:
                break
            payload = self._get(
                "/fnlttSinglAcntAll.json",
                {
                    "corp_code": corp_code,
                    "bsns_year": str(year),
                    "reprt_code": report_code,
                    "fs_div": "CFS",  # 연결재무제표
                },
                self._financials_ttl,
            )
            rows = payload.get("list") or []
            if not rows:
                continue

            period_label = f"{year}-{REPORT_CODES[report_code]}"
            if REPORT_CODES[report_code] == "FY":
                period_label = f"FY{year}"

            found = self._rows_to_facts(asset_id, rows, period_label)
            if found:
                facts.extend(found)
                collected.append(period_label)

        facts.sort(key=lambda f: f.effective_at, reverse=True)
        return facts

    def _rows_to_facts(
        self, asset_id: str, rows: list[dict[str, Any]], period_label: str
    ) -> list[FinancialFactDTO]:
        facts: list[FinancialFactDTO] = []
        seen: set[str] = set()

        # 우선순위가 높은 재무제표를 먼저 본다 (같은 계정명이 여러 표에 나온다).
        for row in sorted(rows, key=_statement_rank):
            account = str(row.get("account_nm") or "").strip()
            predicate = ACCOUNT_MAP.get(account)
            if predicate is None or predicate in seen:
                continue

            amount = _parse_amount(row.get("thstrm_amount"))
            if amount is None:
                continue

            receipt = str(row.get("rcept_no") or "")
            effective_at = _parse_kst_date(row.get("thstrm_dt")) or _period_end(period_label)
            facts.append(
                FinancialFactDTO(
                    provider=self.name,
                    source_tier=self.default_tier,
                    source_url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}",
                    subject=asset_id,
                    predicate=predicate,
                    value=str(amount),
                    value_num=float(amount),
                    unit=str(row.get("currency") or "KRW"),
                    period_label=period_label,
                    effective_at=effective_at,
                )
            )
            seen.add(predicate)

        return facts

    def close(self) -> None:
        self._http.close()


# --- 파싱 헬퍼 ---


def _statement_rank(row: dict[str, Any]) -> int:
    """재무제표 우선순위. 목록에 없는 표는 맨 뒤로."""
    division = str(row.get("sj_div") or "")
    return (
        STATEMENT_PRIORITY.index(division)
        if division in STATEMENT_PRIORITY
        else len(STATEMENT_PRIORITY)
    )


def _parse_kst_date(raw: Any) -> datetime | None:
    """`20260917` 또는 `2026-09-17` → 한국시간 자정."""
    if not raw:
        return None
    text = str(raw).strip().replace("-", "").replace(".", "")[:8]
    try:
        parsed = date(int(text[0:4]), int(text[4:6]), int(text[6:8]))
    except (ValueError, IndexError):
        return None
    return datetime.combine(parsed, datetime.min.time(), tzinfo=KST)


def _parse_amount(raw: Any) -> int | None:
    """`"1,234,567"` → 1234567. 빈 값이나 `-` 는 None."""
    if raw is None:
        return None
    text = str(raw).strip().replace(",", "").replace(" ", "")
    if text in ("", "-"):
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _doc_type(report_name: str) -> str:
    """보고서명에서 대표 유형을 뽑는다. 상세 분류는 Event Detector 가 한다."""
    for keyword in ("분기보고서", "반기보고서", "사업보고서", "감사보고서"):
        if keyword in report_name:
            return keyword
    if "주요사항보고서" in report_name:
        return "주요사항보고서"
    return "공시"


def _period_end(period_label: str) -> datetime:
    """`2026-Q2` / `FY2026` → 해당 기간 말일(KST)."""
    if period_label.startswith("FY"):
        return datetime(int(period_label[2:]), 12, 31, tzinfo=KST)
    year_text, _, quarter = period_label.partition("-")
    month, day = {"Q1": (3, 31), "Q2": (6, 30), "Q3": (9, 30)}.get(quarter, (12, 31))
    return datetime(int(year_text), month, day, tzinfo=KST)


def _recent_report_slots(periods: int) -> list[tuple[int, str]]:
    """오늘 기준으로 최근 보고서 슬롯을 최신순으로 만든다.

    실제 제출 여부는 알 수 없으므로 후보만 만들고, 응답이 비면 건너뛴다.
    """
    today = datetime.now(KST).date()
    slots: list[tuple[int, str]] = []
    year, quarter = today.year, (today.month - 1) // 3 + 1

    # 최근 분기는 아직 공시 전일 수 있으므로 넉넉히 만든다.
    for _ in range(periods + 2):
        code = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}[quarter]
        slots.append((year, code))
        quarter -= 1
        if quarter == 0:
            quarter, year = 4, year - 1
    return slots
