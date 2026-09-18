"""DART corp_code 조회.

`config/markets.yaml` 의 `codes.dart` 는 **틀리면 다른 회사의 공시를 가져온다.**
추측하지 말고 DART 가 제공하는 고유번호 목록에서 찾는다.

DART 는 전체 목록을 ZIP 안의 XML 하나로 준다 (`/api/corpCode.xml`).
수십 MB 이므로 받아서 한 번만 파싱하고 캐시한다.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

import httpx

from market_blog.providers.errors import ProviderAuthError, ProviderDataError

CORP_CODE_URL = "https://opendart.fss.or.kr/api/corpCode.xml"
TIMEOUT_SEC = 60.0


@dataclass(frozen=True)
class CorpCode:
    corp_code: str
    corp_name: str
    stock_code: str

    @property
    def is_listed(self) -> bool:
        return bool(self.stock_code.strip())


def fetch_corp_codes(
    api_key: str, *, transport: httpx.BaseTransport | None = None
) -> list[CorpCode]:
    """DART 고유번호 전체 목록을 받아 파싱한다."""
    with httpx.Client(timeout=TIMEOUT_SEC, transport=transport) as client:
        response = client.get(CORP_CODE_URL, params={"crtfc_key": api_key})

    if response.status_code in (401, 403):
        raise ProviderAuthError("dart", f"HTTP {response.status_code} — API Key 확인")
    if response.status_code >= 400:
        raise ProviderDataError("dart", f"HTTP {response.status_code}")

    # 키가 틀리면 ZIP 대신 XML 오류 문서가 온다.
    if not response.content.startswith(b"PK"):
        raise ProviderAuthError("dart", f"ZIP 이 아닌 응답: {response.text[:200]}")

    try:
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".xml"))
            raw = archive.read(name)
    except (zipfile.BadZipFile, StopIteration) as exc:
        raise ProviderDataError("dart", f"corpCode ZIP 파싱 실패: {exc}") from exc

    root = ElementTree.fromstring(raw)
    return [
        CorpCode(
            corp_code=(node.findtext("corp_code") or "").strip(),
            corp_name=(node.findtext("corp_name") or "").strip(),
            stock_code=(node.findtext("stock_code") or "").strip(),
        )
        for node in root.iter("list")
    ]


def find_by_stock_code(codes: list[CorpCode], stock_code: str) -> CorpCode | None:
    """종목코드(005930)로 찾는다. 상장사는 이게 가장 확실하다."""
    wanted = stock_code.strip().zfill(6)
    return next((c for c in codes if c.stock_code.strip().zfill(6) == wanted), None)


def search_by_name(codes: list[CorpCode], query: str, limit: int = 10) -> list[CorpCode]:
    """회사명으로 찾는다. 동명이인이 있으므로 목록으로 돌려준다."""
    needle = query.strip()
    matched = [c for c in codes if needle in c.corp_name]
    matched.sort(key=lambda c: (not c.is_listed, len(c.corp_name)))
    return matched[:limit]
