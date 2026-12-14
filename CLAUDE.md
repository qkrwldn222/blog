# CLAUDE.md

이 파일은 이 저장소에서 작업할 때 Claude Code가 참고하는 가이드다.
**전체 설계 원문은 `BLOG_PROJECT_v3.md` 다. 충돌 시 v3 가 기준이다.**

`BLOG_PROJECT.md`(v1) / `BLOG_PROJECT_v2.md` 는 이력이다. §1~101 은 세 판본이 동일하므로
구현된 부분은 그대로 유효하고, **v2 가 §102~116(이미지·플랫폼 Export·성과), v3 가
§117~136(플랫폼별 발행 안전장치)을 덧붙였다.**

주의: §114 가 §69(V1 범위)를 **덮어쓴다** — 플랫폼별 텍스트 Export 는 V1 이고
이미지 생성은 V1.5 다. §136 은 최종 산출물을 `article.md` 하나가 아니라
`NAVER_POST.md` + `TISTORY_POST.md` 로 재정의한다.

---

## 1. 이 프로젝트가 무엇인가

**Market Blog Generator** — 국내주식 / 미국주식 / 암호화폐 블로그 콘텐츠 자동 생성기.

한 문장 정의:

> 뉴스를 요약하는 AI가 아니라, **사건과 숫자의 변화를 기억하고, 이전 상태와 비교하고, 시장 반응과 연결한 뒤, 검증 가능한 출처를 기반으로 글을 생성하는 Market Intelligence Writer**.

- 언어: Python 3.12+
- 출력: Markdown (`output/ready/`)
- 운영 모델: 자동 조사/초안/검증 → 사람이 최종 확인 후 발행
- 핵심 자산은 프롬프트가 아니라 **축적되는 시장 데이터와 Event History**다.

절대 착각하지 말 것: "키워드 → LLM → 글" 구조로 만들면 이 프로젝트는 실패한 것이다.

---

## 2. 파이프라인 (전체 흐름)

```
Market Scanner → Event Detector → Topic Generator → Topic Scoring
→ Duplicate Check → Research Planner → Data Collection → Fact Normalization
→ Research Pack → Core Writer → Commentary Engine → Commentary Merge
→ Fact Checker → Commentary Reviewer → SEO Editor → Markdown Renderer → READY
```

Writer는 **Research Pack만** 받는다. 인터넷 직접 탐색 권한은 기본적으로 주지 않는다.

---

## 3. 최우선 차별화 5개 (기능 우선순위를 잃지 말 것)

1. **WHAT_CHANGED** — "최신 뉴스"가 아니라 "이전과 달라진 것"
2. **EVENT → PRICE REACTION** — 사건과 실제 시장 반응을 함께 제시
3. **EVIDENCE MATRIX** — 긍정 / 부정 / 미확인 근거를 함께 관리
4. **NARRATIVE MEMORY** — 이전에 쓴 글과 이어지는 스토리
5. **SOURCE TRACEABILITY** — 모든 주요 수치가 출처까지 추적 가능

그다음 중요한 것이 **Editorial Commentary Layer** (사람처럼 읽히는 코멘트).

---

## 4. 도메인 모델

| 모델 | 핵심 필드 |
|---|---|
| `Asset` | id(`KRX:005930` / `NASDAQ:NVDA` / `CRYPTO:BTC`), symbol, market, asset_type, currency, sector, provider_codes |
| `PriceSnapshot` | asset_id, timestamp, price/open/high/low/previous_close, change_rate, volume, source |
| `Event` | id, asset_id, type, title, event_at, discovered_at, importance_score, confidence_score, source_ids |
| `Fact` | id, subject, predicate, value, unit, effective_at, source_id, confidence |
| `Source` | id, url, publisher, title, source_tier, published_at, retrieved_at, hash |
| `Article` | id, article_type, title, slug, assets, topic_id, status, facts, source_ids, similarity_score, output_path |

**Event Type**: EARNINGS, DISCLOSURE, GUIDANCE, DIVIDEND, BUYBACK, CAPITAL_RAISE, MNA, CONTRACT, PRODUCT, LEGAL, REGULATION, MACRO, PRICE_MOVE, VOLUME_SPIKE, TOKEN_UNLOCK, NETWORK_UPGRADE, ETF, OTHER

**Article Status**: DISCOVERED → RESEARCHING → DRAFT → REVIEW → READY / REJECTED / PUBLISHED

**Article Type**: DAILY_MARKET, EVENT, EARNINGS, COMPANY_UPDATE, DEEP_DIVE, CRYPTO_UPDATE, MACRO, WEEKLY_SCHEDULE, EDUCATION, WHAT_CHANGED

저장소는 V1부터 **SQLite + SQLAlchemy 2.x + Alembic**.

---

## 5. 데이터 소스 (Provider Adapter로 분리, 특정 서비스에 종속 금지)

| 용도 | 소스 | 인증 |
|---|---|---|
| 국내 공시 | Open DART (opendart.fss.or.kr) | `DART_API_KEY` |
| 미국 공시 | SEC EDGAR (submissions / companyfacts / XBRL) | User-Agent 규칙 준수 |
| 미국 거시 | FRED | `FRED_API_KEY` |
| 국내/해외 시세 | Korea Investment Open API | `KIS_APP_KEY`, `KIS_APP_SECRET` |
| 크립토(국내) | Upbit Quotation API | 불필요 |
| 크립토(글로벌) | CoinGecko-compatible provider | 선택 |

원칙: `External API → Adapter → Internal DTO`. Provider Response 객체를 Domain Layer까지 전달하지 않는다.

---

## 6. 코딩 규칙 (하드 룰)

1. Provider API Response를 Domain Layer까지 전달하지 않는다. 모든 외부 응답은 DTO로 normalize.
2. LLM output은 **반드시 Pydantic schema validation**을 거친다. 문자열 그대로 신뢰 금지.
3. `datetime`은 항상 **timezone-aware**. 내부 저장은 UTC, 표시는 Asia/Seoul.
4. 금융 수치에 float 남용 금지. 필요한 곳은 `Decimal`.
5. API Key를 코드에 쓰지 않는다. `.env` / `pydantic-settings`로만.
6. 실제 거래/주문 기능은 구현하지 않는다.
7. 모든 금융 숫자는 source traceability 유지 (fact_id → source_id).
8. 임계값(threshold), 가중치, TTL은 하드코딩하지 말고 `config/*.yaml`로 뺀다.

---

## 7. 글쓰기 규칙 (Writer가 반드시 지킴)

```
1. 제공된 Fact 외의 숫자를 만들지 않는다.
2. 가격의 원인을 단정하지 않는다.
3. 미래 가격을 예측하지 않는다.
4. 매수/매도 표현을 사용하지 않는다.
5. 한 방향 주장만 하지 않는다.
6. 긍정/부정 근거가 있으면 둘 다 설명한다.
7. 최신 수치에는 기준 시각을 표기한다.
8. 실적 수치는 기간을 반드시 명시한다.
9. 전년 대비(YoY)와 전분기 대비(QoQ)를 구분한다.
10. 사실/해석을 문장 구조상 구분한다.
```

금지 표현: "지금 매수", "지금 매도", 목표가, 손절가, 비중, 레버리지 추천.
금지 제목: "무조건 오른다", "지금 안 사면 늦는다", "100배 코인", "폭등 확정".

가격 인과 서술 예시:
- ❌ "주가는 A 때문에 떨어졌다."
- ✅ "실적 발표 직후 주가는 X% 움직였다. 같은 시점 시장에서 주목된 요인으로는 A, B, C가 있었다."

### Editorial Commentary
- 코멘트는 사실을 대체하지 않고, Research Pack의 근거를 벗어나지 않는다.
- 모든 코멘트는 최소 1개의 `fact_id` 또는 `evidence_id`를 참조해야 한다.
- 글 하나당 코멘트 2~5개. 문단마다 넣지 않는다.
- Commentary Type: KEY_POINT, WHY_IT_MATTERS, CAUTION, CONTRAST, WHAT_TO_WATCH, SCENARIO, ONE_LINE_TAKE
- Confidence < 0.50 이면 출력하지 않는다.
- **AI가 보유 여부, 매매 이력, 개인 투자 경험을 지어내는 것은 절대 금지.**
- 기본 출력 스타일은 Style B(본문 자연 통합).

---

## 8. 품질 게이트

- **Source Tier**: S(DART/SEC/IR/거래소/중앙은행) > A(Reuters/Bloomberg) > B(경제지) > C(일반기사/블로그) > D(확인불가)
  - Tier D → 사실 문장 생성 금지 / Tier C 단독 → 중요 수치 생성 금지
- **Freshness**: 모든 데이터에 `published_at` / `retrieved_at` / `effective_at` / `freshness_score`. 오래된 현재가를 최신처럼 쓰지 않는다.
- **Duplicate**: similarity ≥ 0.90 → SKIP, 0.75~0.90 → UPDATE/FOLLOW_UP, < 0.75 → NEW
- **Fact Checker**: 숫자 포함 문장은 Fact 매핑 필수. 미검증 숫자가 있으면 READY 불가.
- **Error Policy** → `rejected/` 로 이동: `NO_PRIMARY_SOURCE`, `STALE_PRICE`, `NOT_ENOUGH_SOURCES`, `FACT_CONFLICT`, `DUPLICATE_TOPIC`, `LOW_CONFIDENCE`
- 데이터가 부족하면 **글을 억지로 생성하지 않는다.** "매일 N개"보다 품질 우선.

TopicScore = `0.25*Importance + 0.20*Freshness + 0.15*PriceReaction + 0.15*SearchPotential + 0.10*SourceQuality + 0.10*Novelty + 0.05*DataCompleteness`
→ 0~100 환산. 80+ AUTO_DRAFT / 65+ CANDIDATE / 50+ BACKLOG / <50 SKIP.
(투자 점수가 아니라 **콘텐츠 가치 점수**다.)

---

## 9. 출력 규약

파일명: `YYYY-MM-DD_{market}_{symbol}_{article-type}_{slug}.md`
예: `2026-09-21_us_nvda_what-changed_earnings.md`

**날짜는 발행일(`generated_at`)이다.** `data_as_of`(데이터 기준시각)를 쓰면 주말·휴장일에
며칠 전 날짜로 저장된다 — 금요일 종가로 월요일에 쓴 글이 금요일 파일이 된다.

Front matter 필수 키: `id, title, slug, market, category, article_type, symbols, keywords, description, generated_at, data_as_of, status, confidence`

본문 말미에 `## 데이터 기준`(가격 기준시각, 실적 기준기간)과 `## 참고자료` 포함.

출력 폴더: `output/draft/`, `output/ready/`, `output/rejected/`, `output/published/`

**v3(§118·§136)는 여기에 플랫폼 계층을 더한다** — 최종 산출물은 단일 md 가 아니라
`output/ready/{article_id}/{research,naver,tistory}/` 다. 자세한 것은 §14 참고.

---

## 10. CLI (Typer)

```bash
market-blog scan                                   # 시장 스캔
market-blog topics                                 # 글 후보 출력
market-blog generate --count 5                     # 상위 후보 생성
market-blog generate --market us --count 3
market-blog asset NVDA                             # Market DNA 확인
market-blog article --symbol NVDA --type what_changed
market-blog review output/draft/xxx.md
market-blog daily                                  # 전체 Daily Pipeline
market-blog backlog --build 30                     # Evergreen 후보 생성
```

---

## 11. 개발 순서 (Step 단위 — 반드시 준수)

| Step | 내용 | 상태 |
|---|---|---|
| 1 | 프로젝트 Scaffold (CLI 실행 / Config 로드 / pytest 실행) | ✅ 완료 |
| 2 | Domain Model + SQLite + Alembic (Asset/Event/Fact/Source/Article CRUD) | ✅ 완료 |
| 3 | Provider Interface + Fixture Provider (실제 Provider보다 먼저) | ✅ 완료 |
| 4 | DART + SEC + Upbit + FRED Adapter | ✅ 완료 |
| 5 | Market Price Adapter (KIS) | ✅ 완료 (서비스 신청 후 활성화) |
| 6 | Market Scanner + Event Detector | ✅ 완료 |
| 7 | Topic Score + Duplicate Detector | ✅ 완료 |
| 8 | Research Pack | ✅ 완료 |
| 9 | LLM Writer | ✅ 완료 |
| 10 | Fact Checker | ✅ 완료 |
| 11 | Markdown Export | ✅ 완료 |
| 12 | `market-blog daily` | ✅ 완료 |

개발 원칙:
1. 한 번에 전체 프로젝트를 구현하지 않는다. Step 단위로 구현한다.
2. 각 Step 후 테스트를 작성하고, 통과한 뒤 다음 Step으로 간다.
3. 외부 API가 없으면 Fixture로 테스트한다 (`tests/fixtures/{dart,sec,upbit,...}/`).
4. Integration test는 API key가 없으면 skip.
5. 기존 설계를 임의로 대폭 변경하지 않는다.

V1에서 하지 않는 것: 자동매매, 주문, 회원가입, 웹 관리자 화면, 플랫폼 자동 로그인, 모바일 앱, MSA, Redis, Kafka, Kubernetes.

---

## 12. 개발 명령

```bash
# 가상환경 (Python 3.12)
source .venv/bin/activate

# 설치 (개발 모드)
pip install -e ".[dev]"

# CLI
market-blog --help
market-blog config          # 로드된 설정 확인
market-blog db-init         # 스키마 생성
market-blog asset NVDA      # Market DNA(시세 + Event Ledger) 확인
market-blog providers       # Provider 사용 가능 여부 / Capability 라우팅
market-blog scan --market crypto -v   # 시세/공시 수집 + 이벤트 탐지 (--fixtures 로 API 없이)
market-blog topics --explain          # 글감 후보 + TopicScore 구성요소
market-blog research NVDA [--json]    # Writer 가 받을 Research Pack 확인
market-blog generate --dry-run        # 무엇을 쓸지만 확인 (LLM 호출 없음)
market-blog generate --count 3        # 생성 + 팩트체크 → output/ready | rejected
market-blog review <파일명>           # Article Fact Map 확인 (문장 → Fact → 출처)
market-blog article --symbol NVDA --type what_changed   # 종목·유형 직접 지정
market-blog export                    # 발행 대기 목록
market-blog export --publish          # ready/ → published/ 이동 + 상태 변경
market-blog daily                     # 하루치 전체 (수집 → 글 → 검증 → 저장)
market-blog doctor                    # 운영 전 점검 — 무엇이 되고 무엇이 막히는지
market-blog dart-code SK하이닉스       # DART 고유번호 조회 (추측 금지)

# DB 마이그레이션 (모델을 고치면 반드시)
alembic revision --autogenerate -m "설명"
alembic upgrade head

# 테스트 / 린트
pytest
pytest -m "not integration"     # 외부 API 없이
ruff check src tests migrations
ruff format src tests migrations
```

### 저장소 계층 사용법

```python
from market_blog.repository import AssetRepository, EventRepository, session_scope

with session_scope() as session:          # 예외 시 롤백, 정상 종료 시 commit
    asset = AssetRepository(session).get("NASDAQ:NVDA")
    ledger = EventRepository(session).ledger(asset.id)
```

주의사항:
- `TZDateTime` 컬럼에 naive datetime 을 넣으면 `NaiveDatetimeError` 가 난다. 항상 tz 를 붙인다.
- DTO 는 frozen + `extra="forbid"` 다. Provider 응답 필드를 그대로 넘기면 ValidationError 가 난다.
- 금액은 `DecimalText`(TEXT 저장) — **SQL 레벨 크기 비교/정렬 금지**, Python 에서 비교한다. 등락률·점수는 float 라 SQL 정렬 가능.
- Event 중복은 `Event.make_dedup_key()` + `EventRepository.add_unique()` 로 막는다.
- Source 중복은 `content_hash(url, title)` + `SourceRepository.add_unique()` 로 막는다.
- 모델을 바꾸고 마이그레이션을 잊으면 `tests/test_migrations.py` 가 실패한다.

### Provider 계층 (Step 3)

경계: `External API → Adapter → Internal DTO → collectors → Domain`. Adapter는 URL과 파싱만 하고, retry/backoff/timeout/cache/rate-limit은 `HttpClient`가 전담한다.

```python
from market_blog.providers import Capability, build_registry

registry = build_registry(use_fixture_fallback=True)
provider = registry.first_for(Capability.DISCLOSURE)   # 없으면 None → 수집 건너뜀
```

새 Adapter를 추가할 때:
1. `providers/{name}.py`에 해당 인터페이스(`MarketPriceProvider` 등)를 구현한다.
2. 응답은 반드시 DTO로 변환한다 — dict를 위로 올리지 않는다.
3. `providers/registry.py`의 `_ADAPTERS`에 팩토리를 등록한다.
4. `REQUIRED_SECRET_KEYS`에 필요한 키를 적는다 — 없으면 `market-blog providers`가 "키 없음"으로 표시하고 Registry에서 빠진다.
5. 실제 응답 샘플을 `tests/fixtures/{provider}/`에 저장하고, integration test는 `@pytest.mark.integration`으로 표시한다.

Adapter가 지켜야 할 동작 계약 (`FixtureProvider`가 기준, `tests/test_providers.py`가 검증):
- `candles` / `series` → 오래된 것부터 오름차순, 기간 필터 적용
- `disclosures` / `news` → 최신순, `limit` 적용
- `financials(periods=N)` → N은 **기간 수**지 항목 수가 아니다
- 미지원 자산 → `AssetNotSupportedError`
- 401/403 → `ProviderAuthError` (재시도 안 함) / 429 → `ProviderRateLimitError` / 5xx·timeout → `ProviderUnavailableError` (재시도) / 파싱 실패 → `ProviderDataError`
- 뉴스는 Provider 기본 등급이 아니라 **매체별 Tier**를 싣는다

개발용 fixture는 `tests/fixtures/provider/`에 있다 (NVDA 시세/캔들/공시/재무, BTC 시세, DGS10 금리).

### 구현된 Adapter (Step 4)

| Provider | Capability | Tier | 코드 매핑 키 | 실제 응답의 함정 |
|---|---|---|---|---|
| `upbit` | QUOTE, CANDLES | S | (asset_id에서 파생: `CRYPTO:BTC` → `KRW-BTC`) | `change_rate`는 **절대값** — 반드시 `signed_change_rate`를 쓴다 |
| `kis` | QUOTE, CANDLES | S | `kis_exchange` (해외만; venue에서 파생 가능) | 등락률이 **퍼센트**(-2.46)다 — 비율로 나눠야 한다. HTTP 200 + `rt_cd`로 실패를 알림. 국내/해외 필드명이 다름 |
| `sec` | DISCLOSURE, FINANCIALS | S | `sec_cik` | `filings.recent`가 **열 지향 배열**; companyfacts에 분기값과 **YTD 누계가 섞여** 온다 |
| `dart` | DISCLOSURE, FINANCIALS | S | `dart` (corp_code) | HTTP 200 + 본문 `status`로 실패를 알림; 금액은 `"1,234,567"`, 없는 값은 `"-"` |
| `fred` | MACRO | S | (series_id 직접) | 결측 관측치가 `"."` 로 온다 |

공통 처리:
- `Asset.provider_codes`에 코드가 없으면 `AssetNotSupportedError` — 수집을 건너뛰라는 신호다.
- SEC는 재무 항목의 **기간 길이**로 분기/연간을 판별한다 (`QUARTER_DAYS` / `ANNUAL_DAYS`). 같은 기간이 여러 번 보고되면 `filed`가 가장 늦은 것을 쓴다. 10-Q/10-K/20-F 외 양식은 실적으로 취급하지 않는다.
- Adapter 테스트는 전부 저장된 응답 fixture로 돈다(`tests/fixtures/{upbit,sec,dart,fred}/`). 실호출 검증은 `RUN_INTEGRATION=1 pytest -m integration`.

---

## 13. 설정 파일 위치

- `config/app.yaml` — 실행/출력/일일 생성량/품질 임계값
- `config/markets.yaml` — 시장별 활성화, 감시 종목, Surprise 임계값
- `config/sources.yaml` — Provider 엔드포인트, TTL, rate limit, Source Tier 매핑
- `config/scoring.yaml` — TopicScore 가중치, 중복 임계값
- `config/writing.yaml` — 문체, persona, commentary 밀도/스타일
- `config/topics.yaml` — Evergreen 큐, Article Type별 설정
- `.env` — API Key (절대 커밋 금지, `.env.example` 참고)

프롬프트는 `prompts/*.md`에 둔다 (코드 안에 긴 프롬프트 문자열을 넣지 않는다).

### Scanner / Event Detector (Step 6)

```
watchlist 동기화 → 시세·캔들 수집 → 공시 수집 → 이벤트 탐지 → 저장
```

- **watchlist는 `config/markets.yaml`이 원본이다.** `codes:`에 넣은 값이 `Asset.provider_codes`가 되고, Adapter가 `RepositoryCodeResolver`로 읽는다. **코드가 틀리면 다른 회사의 공시를 가져온다** — 확인된 값만 적고, 모르면 비워둔다(해당 Provider만 skip된다).
- 한 종목이 실패해도 스캔은 계속된다. 이유는 `ScanReport.skipped`에 쌓이고 `-v`로 전부 볼 수 있다.
- **임계값 미만은 이벤트가 아니다.** 조용한 날은 0건이 정상이며, 억지로 글감을 만들지 않는다.
- 임계값은 시장별로 `markets.*.surprise`에서 읽는다 (코인이 주식보다 둔감).
- 중요도는 `임계값에서 0.5, 두 배에서 1.0`으로 정규화한다.
- 표본이 부족하면 z-score·거래량비를 **지어내지 않고 생략**한다 (`MIN_VOLUME_SAMPLES`, `MIN_RETURN_SAMPLES`).
- 탐지 근거 수치는 `Event.metrics`(JSON)에 남는다 — Topic Score와 Price Reaction이 재계산 없이 쓴다.
- 모든 이벤트는 Source와 연결된 채로 저장된다.
- 재실행은 안전하다: 시세는 `PriceRepository.upsert`, 이벤트는 `dedup_key`로 중복을 막는다.

Freshness(`intelligence/freshness.py`)는 half-life 지수감쇠다. 같은 하루가 지나도 현재가는 죽고(<0.001) 실적은 멀쩡하다(>0.9). `is_stale()`이 `STALE_PRICE` 판정의 근거다.

### Topic Score / Duplicate Detector (Step 7)

```
Event → TopicCandidate(자산별 묶기) → 중복 판정 → TopicScore → AUTO_DRAFT/CANDIDATE/BACKLOG/SKIP
```

**WHAT_CHANGED는 여기서 생긴다.** 중복 판정이 UPDATE/FOLLOW_UP이면 `apply_duplicate_decision()`이 article_type을 WHAT_CHANGED로 바꾼다. "또 같은 뉴스"가 "지난번 이후 무엇이 달라졌나"가 되는 지점이고, 차별화 1순위가 규칙으로 구현된 곳이다.

- **한 종목의 여러 사건은 글 한 편으로 묶는다** (`GROUPING_WINDOW` 2일). 실적+급락 → "실적은 좋았는데 왜 떨어졌나" 한 편.
- **실적이 섞여 있으면 실적 글이 된다** — 주가 급락이 더 눈에 띄어도 본질은 실적이다.
- 중복 판정 2단계: ① `event_key`(=Event.dedup_key)가 `Article.topic_id`와 같으면 **제목과 무관하게 SKIP** ② 의미 유사도 → SKIP(≥0.90) / UPDATE(≥0.75) / FOLLOW_UP / NEW.
- **중복이면 점수와 무관하게 SKIP**이다.
- 유사도 기본 구현은 **문자 2-gram Jaccard**(`intelligence/similarity.py`). 한국어 조사 변형("엔비디아가"/"엔비디아는")에 견디려면 단어 토큰이 아니라 문자 n-gram이어야 한다. 임베딩을 쓰려면 `TextSimilarity`를 구현해 갈아끼운다.
- `ScoreBreakdown`이 7개 구성요소를 각각 남긴다 — **왜 이 주제가 뽑혔는지 설명 가능해야 한다**(`--explain`).
- Narrative Memory는 `ArticleRepository.recent_for_asset()`로 읽으며 **READY/PUBLISHED만** 센다. 초안은 "이미 다룬 주제"가 아니다.
- 시장이 반응하지 않았으면 `price_reaction=0`이다. 추정하지 않는다.

주의: TopicScore는 **투자 점수가 아니다.** -6% 급락은 price_reaction 점수를 **올린다** — 주식으로는 나쁜 소식이지만 글감으로는 가치가 높다.

### Research Pack (Step 8)

**Writer가 받는 유일한 입력.** 여기 없는 숫자는 글에 쓸 수 없다.

```
ScoredTopic → Fact 조회 → EarningsDelta / PriceReaction / EvidenceMatrix → ResearchPack
```

구성 계층 (전부 `intelligence/`):
| 모듈 | 하는 일 | 지키는 규칙 |
|---|---|---|
| `periods.py` | `2026-Q2` ↔ `2026-Q1`(QoQ) / `2025-Q2`(YoY) | **YoY와 QoQ를 절대 섞지 않는다** |
| `earnings_delta.py` | 항목별 변화 + `major_changes` | 마진은 계산값 → 입력 Fact id 4개를 모두 남긴다. 비율은 %가 아니라 **%p** |
| `price_reaction.py` | D+0/1/3/5/20 수익률 | **원인을 단정하지 않는다.** 데이터 없는 구간은 계산하지 않음 |
| `evidence_matrix.py` | 긍정/부정/미확인 분리 | 주가 방향은 근거가 아니라 **unknowns**로 간다 (그건 해석) |
| `cross_asset.py` | 관련 자산 시세 | 데이터 없어도 목록엔 남긴다 |

`research/planner.py`가 Article Type별 필수 Fact를 정의하고, 없는 항목은 `unknowns` + `missing_data`로 드러난다 — **모른 채 쓰는 글과 없다고 밝히고 쓰는 글을 구분**하기 위한 것.

`blocking_reasons`가 있으면 `is_writable=False`다 (§61): `NOT_ENOUGH_SOURCES` / `NO_PRIMARY_SOURCE` / `STALE_PRICE` / `FACT_CONFLICT`.

**Fact 충돌 판정은 필터링 전 원본 Fact에서 한다.** 걸러낸 뒤 보면 이미 한쪽 값만 남아 충돌이 조용히 덮인다. 해소 순서는 §62대로 `1차 출처 → effective_at → 그래도 남으면 FACT_CONFLICT`이며, **DB 삽입 시각이 아니라 데이터 기준시각**으로 비교한다.

`pack.numbers()`가 Step 10 Fact Checker의 대조 대상이다.

### LLM Writer (Step 9)

**모델은 Claude Opus 5 (`claude-opus-5`)**. `config/app.yaml`의 `llm.model` / `llm.effort`로 바꾼다.

```
Research Pack → Core Writer → Commentary Engine → Commentary Reviewer → Merge → Markdown
```

Anthropic API 사용 규칙 (2026-09 기준 — 바꾸기 전에 `/claude-api` 스킬로 확인할 것):
- 구조화 출력은 `client.messages.parse(output_format=PydanticModel)` → `.parsed_output`
- **`temperature` / `top_p` / `top_k`는 Opus 5에서 400**이다. 문체는 프롬프트로만 조절한다.
- thinking은 기본 on. 깊이는 `output_config.effort`로 조절한다 (`budget_tokens`는 400).
- `stop_reason == "refusal"`을 `content` 읽기 **전에** 확인한다.
- 비스트리밍 `max_tokens`는 16000 이하로 둔다.

**프롬프트 캐싱이 구조를 결정한다.** system 프롬프트(규칙 + 페르소나 + 금지 표현)는 요청마다 동일해야 캐시된다 — **시각·ID 같은 변동값을 절대 넣지 말 것**. Research Pack은 user 메시지로 뒤에 붙는다. `test_writer_system_prompt_is_stable`이 이를 지킨다.

**LLM이 규칙을 지켰다고 믿지 않는다.** `writing/reviewer.py`가 정규식으로 다시 검사한다:
| 검사 | 예 |
|---|---|
| `BANNED_PHRASE` | "지금 매수", "목표가" |
| `FABRICATED_EXPERIENCE` | "내가 이 주식을 들고 있는데" — **AI가 보유/매매를 지어내는 것은 절대 금지** |
| `CAUSAL_CLAIM` | "실적 우려 때문에 주가가 급락했다" |
| `PRICE_FORECAST` | "무조건 오른다" |
| `NO_FACT_REFERENCE` / `UNKNOWN_FACT_ID` | 근거 없거나 팩에 없는 fact_id |
| `UNSOURCED_NUMBER` | 수치가 있는데 fact_ids가 빈 섹션 |
| `DUPLICATE_PHRASING` | 같은 글에서 같은 표현 반복 |

**코멘트가 걸리면 그 코멘트만 버린다. 본문은 재생성하지 않는다** (§95). 본문이 걸리면 코멘트 단계를 아예 호출하지 않는다.

`FakeLLMClient`로 **API 키 없이** 전체 파이프라인을 테스트한다. 새 LLM 단계를 만들 때도 같은 패턴을 쓴다.

### Fact Checker (Step 10)

```
문장 분리 → 검증 대상 수치 추출 → Research Pack 대조 → Fact Map → READY / REJECTED
```

**핵심은 "무엇을 검증 대상으로 볼 것인가"다** (`writing/claims.py`). 모든 숫자를 잡으면 연도·개수까지 걸려 글이 못 나오고, 느슨하면 지어낸 수치가 통과한다.

| 표기 | 판정 |
|---|---|
| "달라진 4가지", "3개" | 검증 대상 아님 (개수) |
| "2026년 2분기" | `PERIOD` — 팩의 period_label과 대조 |
| "2026-09-17" | `DATE` — front matter 기준시각으로 검증 |
| "5.9%" | `PERCENT` — 팩의 `0.059`와도 매칭 |
| "1.9%p" | `POINT` — **`%`와 별개다** |
| "152조 원", "$170.25" | `MONEY` — 단위 배수 적용 |
| "412,300,000" | `NUMBER` |

주의할 함정:
- **정규식 교대는 긴 단위를 먼저 둔다.** `(%|...|%p)` 순서면 "1.9%p"가 "1.9%"로 읽혀 %p와 %가 섞인다.
- **기간 라벨도 `has_claims`에 포함된다.** 숫자 없는 문장의 "2025년 3분기"가 빠져나가면 기간을 통째로 잘못 쓴 글이 통과한다.
- 반올림 허용 오차는 상대 2% + 절대 0.005 — 팩의 `0.0589`를 "5.9%"로 쓰는 건 정상이다.
- **코멘트도 같은 기준으로 검사한다.** 코멘트에 지어낸 숫자가 있으면 글 전체가 REJECTED다.

신뢰도 = `검증비율 × 출처등급계수 − unknowns 패널티`. `app.quality.minimum_confidence`(0.80) 미만이면 READY 불가.

### Publisher — Narrative Memory 루프가 여기서 닫힌다

`writing/publisher.py`는 파일만 쓰지 않고 **Article 행을 DB에 남긴다**. 이게 없으면 다음 실행에서 Narrative Memory(§11)가 동작하지 않아 같은 주제를 계속 다시 쓴다.

- READY → `output/ready/`, REJECTED → `output/rejected/` (실패한 글도 남겨야 왜 떨어졌는지 본다)
- `Article.topic_id = pack.topic.event_key` → 중복 판정 1단계가 다음 실행에서 동작
- `Article.fact_map` → `market-blog review`가 "이 문장은 이 Fact에 기댔다"를 보여준다
- **REJECTED는 "이미 다룬 주제"로 세지 않는다** — 고쳐서 다시 시도할 수 있어야 한다

### Markdown Export + SEO Editor (Step 11)

파이프라인 전체가 `writing/pipeline.py`의 `ArticlePipeline` 한 곳에 모였다 — `generate` / `article` / `daily`가 같은 순서를 쓴다:

```
Writer → Commentary → Reviewer → Fact Checker → SEO Editor → Publisher
```

**SEO는 팩트체크를 통과한 글에만 돈다.** 떨어질 글의 제목을 다듬는 데 토큰을 쓰지 않는다.

**SEO Editor도 검증한다** (§51 "팩트 수정 금지"). LLM이 안 건드렸다고 말하는 걸 믿지 않고, 다듬은 제목에 본문·팩에 없는 수치가 들어갔는지 `allowed_values()`로 다시 본다. 걸리면 **SEO 결과를 통째로 버리고 원래 제목을 쓴다** — 지어낸 숫자가 든 제목보다 낫다. 단, "달라진 3가지"의 3은 개수라 통과한다.

**거부 경로는 둘이고 결과가 다르다:**
| 단계 | 예 | 결과 |
|---|---|---|
| Reviewer | 금지 표현, 근거 없는 수치 | **파일을 만들지 않는다** — 글로 취급 안 함 |
| Fact Checker | 팩에 없는 수치, 잘못된 기간 | `rejected/`에 남긴다 — 왜 떨어졌는지 보려고 |

**파일명은 팩의 심볼을 직접 쓴다.** `Article.filename()`의 asset fallback에 기대면 DB 조회 실패 시 심볼이 조용히 `market`으로 바뀐다.

front matter 필수 키 (§42): `id, title, slug, market, category, article_type, symbols, keywords, description, generated_at, data_as_of, status, confidence` (+ SEO 적용 시 `tags`). 시각은 전부 **KST 표시**, 저장은 UTC.

### Daily Pipeline (Step 12)

```
scan → 글감 발견 → 점수 → 중복 제거 → 시장별 배분 → Research Pack → 작성 → 검증 → 저장
```

`scheduler/daily.py`의 `DailyRunner`. 설계서 §74의 요약 출력을 그대로 만든다.

**억지로 채우지 않는다** (§54). 국장 소재가 없으면 0개가 정상이고, 부족분은 `underfilled`로 보고만 한다.

시장별 배분은 `app.daily.<market>.count` → 없으면 `topics.balance.<market>` 순으로 읽고, `app.daily.max_total`이 전체 상한이다. 점수 내림차순으로 각 시장 쿼터까지만 채운다.

**토큰 예산 소진은 글 하나의 실패가 아니라 실행 전체의 문제다.** `TokenBudgetExceeded`는 `LLMError`의 하위라 Writer/SEO가 삼키기 쉬운데, 삼키면 예산이 바닥난 뒤에도 남은 글을 계속 시도한다. 두 곳 모두 명시적으로 re-raise한다.

**알 수 없는 시장 이름을 `None`(=전체)으로 흘리지 않는다.** `MARKET_KEYS.get("mars")`가 `None`을 주는데 그게 "전체"와 같은 값이라, 그냥 넘기면 요청하지 않은 시장까지 글을 쓴다.

**차단 사유에 무엇이 없는지 함께 적는다.** 출처가 2건 있는데 실적 수치가 없어 `NOT_ENOUGH_SOURCES`가 뜨면 운영자가 엉뚱한 곳(출처)을 찾는다. `missing_data`를 괄호로 덧붙인다.

---

## 14. 어디까지 왔나 — v3 기준

Step 1~12(§76)은 전부 구현됐다. **하지만 그게 V1 완료는 아니다** — §114 가 V1 범위를
다시 정의했기 때문이다.

### v3 가 바꾼 것

**§136: 최종 산출물이 `article.md` 하나가 아니다.**

```
[구현된 것]  output/ready/2026-09-21_us_nvda_earnings_xxx.md

[v3 요구]    output/ready/{article_id}/
               ├── research/   research_pack.json, facts.json, sources.json
               ├── naver/      NAVER_POST.md, title.txt, tags.txt, checklist
               └── tistory/    TISTORY_POST.md, description.txt, ...
```

**§114 가 §69(V1 범위)를 덮어쓴다.** 아래가 현재 기준이다:

| Phase | 내용 | 상태 |
|---|---|---|
| V1 | 수집 → Topic → Research Pack → Writer → Commentary → Fact Check → Markdown | ✅ |
| V1 | **Tistory/Naver Text Export** (§103·§118~125) | ⬜ **남은 V1 작업** |
| V1.5 | 차트·인포그래픽·Image Planner·AI 썸네일 (§104~110) | ⬜ |
| V2 | 성과/수익 피드백·Dashboard (§111~112) | ⬜ |

이전 판에 "네이버/티스토리 → V2", "차트 → V2", "성과 → V3" 라고 적혀 있었는데
**전부 틀렸다.** v3 기준으로는 위 표가 맞다.

### 부가 상태

| 항목 | 상태 |
|---|---|
| KIS Adapter | ✅ 구현 — 계좌가 없어 미사용. 미국 주가는 Finnhub 이 대체 |
| Evergreen Queue (§53) | ✅ |
| 스케줄 실행 (§45) | ✅ cron/launchd 설정 생성 |
| DART / FRED / SEC / Upbit / CoinGecko / Finnhub | ✅ 연동 |
| 국내 주가 | ❌ 소스 없음 (KIS 또는 공공데이터포털 필요) |

### v3 신규 요구 — 아직 없는 것

| § | 요구 | 현재 |
|---|---|---|
| 118·136 | `article_id` 폴더 + 플랫폼별 MD | ❌ 단일 md |
| 119~125 | 네이버/티스토리 별도 문체·구성 | ❌ |
| 123 | `HUMAN_REVIEW_REQUIRED` 상태 | ❌ ArticleStatus 에 없음 |
| 126 | 티스토리 READY 최소 가치조건 3개 이상 | ❌ 판정 코드 없음 |
| 127 | Cross-Platform Similarity Guard | ❌ (`similarity.py` 재사용 가능) |
| 130 | 생성량 ≠ 발행 준비량 분리 | ❌ `max_articles_per_day` 하나뿐 |
| 133 | News Rewriting 금지 가드 | ❌ **뉴스를 붙인 지금 실제 위험** |
| 134 | `export --platform naver\|tistory\|all` | ⚠️ `export` 가 발행 큐 관리로 선점됨 |
| 115 | publishing-checklist.md 자동 생성 | ❌ |

이미 지켜지는 것: §132 경험 위조 방지(Reviewer `FABRICATED_EXPERIENCE`),
§102 사람 최종 검수 모델, §107 AI 가 가짜 차트 못 만듦(이미지 기능 자체가 없음).

**운영 시작 전 확인은 `market-blog doctor` 가 전부 짚어준다.** 키 발급 절차는 [`docs/SETUP.md`](docs/SETUP.md).

### 출처 요건 — 시세와 재무를 구분한다

`minimum_sources: 2` 를 모든 글에 적용하면 **가격 사건 글이 영구히 막힌다.** "BTC가 9% 움직였다"를 확인해 줄 두 번째 출처가 구조적으로 없기 때문이다 — 거래소 자체가 1차 출처다. 실제로 점수 87점짜리 AUTO_DRAFT 가 `NOT_ENOUGH_SOURCES` 로 차단됐다.

| 글의 성격 | 필요한 출처 | 판정 |
|---|---|---|
| 시세·거래량만 (`facts` 비어 있고 `financial_changes` 없음) | **1건 — 단 Tier S 여야 함** | `minimum_sources_for_market_data` |
| 재무 수치나 뉴스 주장 포함 | 2건 | `minimum_sources` |

1건으로 충분하다고 해서 아무 출처나 되는 건 아니다 — Tier C 커뮤니티 글 1건이면 `NO_PRIMARY_SOURCE` 로 막힌다.

남은 수동 확인:
- `config/markets.yaml`의 `codes:` — **틀리면 다른 회사의 공시를 가져온다.** 추측하지 말고 `market-blog dart-code <회사명>` 으로 확인한다. SK하이닉스는 아직 비어 있다.
- `config/scoring.yaml`의 중복 임계값(0.90/0.75) — 실제 글이 쌓이기 전에는 적정선을 알 수 없다.

### 시장 운영 시간 기반 신선도 (Phase A)

**신선도를 벽시계로만 재면 안 된다.** 미국장 마감 종가를 한국 아침에 쓰면 15시간 전 데이터지만, 장이 닫혀 있으므로 그게 최신값이다. 이 보정이 없으면 미국장 글이 **항상 `STALE_PRICE`로 막힌다.**

`intelligence/market_hours.py`가 장 개폐를 판정하고, 닫혀 있으면 기준 시각을 **"지금"이 아니라 "마지막 마감 시각"**으로 잡는다. 정규장 시간은 `config/markets.yaml`의 `session:`에서 읽는다 (코인은 `always_open: true`).

주의:
- **휴장일 달력은 없다.** 주말과 정규장 시간만 본다. 공휴일에는 장이 열린 것으로 계산되지만, 그 경우 마지막 거래일 종가가 "마감 이후"로 판정돼 신선하게 취급되므로 안전한 쪽으로 틀린다.
- 어제 종가는 여전히 STALE이다 — 무조건 신선하게 만들지 않는다.
- 장중에는 벽시계 기준이 그대로 적용된다.

### KIS Adapter (Phase B)

**국내·미국 주식 시세는 KIS가 유일한 소스다.** Upbit은 코인만, SEC는 공시·재무만 준다.

`config/sources.yaml`의 `kis.enabled: false` → 서비스 신청 후 `true`로 바꾸고 `.env`에 `KIS_APP_KEY` / `KIS_APP_SECRET`를 넣으면 붙는다. 실제 연동 확인:
```bash
RUN_INTEGRATION=1 pytest -m integration tests/test_kis.py
```

KIS만의 제약:
- **토큰이 필요하다** (`kis_auth.py`). 유효기간 24시간이고 **발급도 호출 한도에 포함**되므로 파일에 캐시해 재사용한다(0600). 매 요청 재발급하면 그것만으로 한도를 소진한다.
- 요청마다 `tr_id` 헤더로 어떤 API인지 알린다 → `HttpClient.get_json(headers=...)`. **이 헤더는 캐시 키에 넣지 않는다** — 토큰이 바뀔 때마다 캐시가 날아가면 갱신이 곧 캐시 초기화가 된다.
- **등락률이 퍼센트다** (`-2.46`). 내부 표현은 비율(`-0.0246`)이라 100으로 나눈다. 그대로 쓰면 -246% 하락으로 읽혀 Surprise Detector가 매번 발동한다.
- HTTP 200이어도 `rt_cd != "0"`이면 실패다.
- 국내는 `output`/`stck_prpr`, 해외는 `output`/`last`로 필드명이 다르다.

### Provider 라우팅 — `first_for` vs `try_each`

**Provider마다 다루는 자산이 다르다.** 특정 자산의 데이터가 필요하면 `first_for`가 아니라 **`try_each`**를 써야 한다. Upbit이 먼저 등록된 상태에서 `first_for(QUOTE)`로 삼성전자를 조회하면 실패하고, **KIS는 시도조차 되지 않는다.** Provider가 하나일 때는 드러나지 않는 결함이다.

`try_each`는 `AssetNotSupportedError`("이 Provider가 다루지 않는 자산")만 건너뛰고 다음을 시도한다. **네트워크 오류는 그대로 올린다** — 장애를 "지원하지 않음"으로 읽으면 조용히 데이터가 비어버린다.

### Evergreen Queue (Phase C)

소재 없는 날 쓸 **설명글**. 일반 글과 검증 방식이 근본적으로 다르다.

| | 일반 글 | 설명글 |
|---|---|---|
| 근거 | Research Pack의 Fact | **없다** |
| 수치 | 팩에 있는 값만 | **구체적 수치 자체를 금지** |
| 검증 | Fact Checker | `EvergreenWriter.review()` |
| 저장 | READY / REJECTED | **항상 DRAFT** (검증할 Fact가 없으니 자동 READY 불가) |

두 번째 줄이 핵심이다. Fact가 없으면 "현재 국채금리는 4.1%"가 **검증 없이 통과**한다. 그래서 규칙을 뒤집어 수치를 금지하고, `예를 들어 / 가령 / ~라면` 등으로 **가정임이 명시된 경우만** 허용한다. 판정은 문장 단위다.

**시간 의존 표현도 막는다** (`최근`, `올해`, `요즘`). Evergreen은 반년 뒤에도 유효해야 한다.

front matter에 `data_as_of` / `confidence` / `symbols`를 **넣지 않는다** — 넣으면 시간이 지나 낡은 글처럼 보인다. `topic_id`는 `evergreen:<주제>`이고, **종목 커버리지로 세지 않는다**(PER 설명글을 썼다고 NVDA를 다룬 게 아니다).

```bash
market-blog backlog              # 큐 확인
market-blog backlog --build 5    # 아직 안 쓴 주제 5개 작성
```
`daily`가 소재 부족을 보고할 때 큐 잔량을 알려주지만 **자동으로 끼워 넣지는 않는다** — §54의 품질 우선 원칙에 따라 사람이 판단한다.

### 스케줄 실행 (Phase D)

**자체 데몬을 돌리지 않는다.** 프로세스 감시·재시작·로그 회전을 떠안지 않으려고 OS 스케줄러(cron/launchd)에 맡기고, 설정만 만들어 준다.

```bash
market-blog schedule            # 스케줄 확인
market-blog schedule --show     # crontab 에 붙여 넣을 내용
market-blog schedule --launchd  # macOS plist 생성 (설치는 직접)
```

**설치는 절대 자동으로 하지 않는다.** `--launchd`는 파일만 쓰고 `launchctl load` 명령을 안내한다 — 되돌리기 어려운 작업이기 때문이다.

cron 설정에서 놓치기 쉬운 것들 (`scheduler/jobs.py`가 처리):
- **절대 경로** — cron은 PATH가 거의 비어 있어 `market-blog`만 쓰면 실행되지 않는다
- **`CRON_TZ`** — 서버가 UTC면 07:00이 한국 16:00에 돈다
- **`MAILTO=""` + 로그 리다이렉트** — cron 기본 동작은 메일 발송이다
- **실행별 로그 분리** — 어느 회차가 실패했는지 알려면 파일이 나뉘어야 한다

시각별 대상 시장은 `config/app.yaml`의 `scheduler.runs[].market`에서 읽는다 (16:30은 `korea`, 22:00은 `us`). macOS 노트북이면 **launchd를 권한다** — cron과 달리 잠들어 있던 실행을 깨어난 뒤 한 번 보충한다.

### 수동 작성 모드 — API 비용 없는 경로

```
market-blog draft NVDA    → output/manual/<날짜>_<심볼>_<유형>/{prompt.md, pack.json, schema.json}
(사람 또는 Claude Code 가 draft.json 을 쓴다)
market-blog apply <draft.json>
```

LLM 호출만 사람이 대신한다. **검증은 하나도 건너뛰지 않는다** — 스키마 → Reviewer
→ Fact Checker → publish 가 자동 모드와 같은 코드로 돈다. 팩에 없는 숫자를 쓰면 반려된다.

실제로 NVDA 2027-Q2 실적 글을 이 경로로 뽑아 READY / 신뢰도 1.00 을 확인했다.

### 실데이터에서만 드러난 버그 (2026-09-18)

전부 **스캔은 성공으로 보이는데 결과물이 조용히 틀리는** 종류다. 테스트로 못 박아 뒀다.

**1. SEC 태그 대체가 동작하지 않았다** (`providers/sec.py`)

`TAG_MAP` 은 선호 태그 → 대체 태그 순서인데, 태그가 **존재하기만 하면** `break` 했다.
회사가 도중에 XBRL 태그를 바꾸면 옛 태그에 과거 데이터만 남는다
(NVDA: `RevenueFromContractWith...` 는 2022년까지, 이후는 `Revenues`).
→ 현재 매출이 통째로 빠진 실적 기사가 나왔다.

`break` 를 없애고 정렬 키에 태그 우선순위를 넣었다: `(-태그index, filed, end)`.
선호 태그가 같은 기간을 보고하면 그쪽이 이기고, 비어 있으면 대체 태그가 메운다.

**2. 재무 수집이 어느 명령에도 연결돼 있지 않았다** (`collectors/scanner.py`)

`collect_financials` 는 구현돼 있었지만 **호출하는 곳이 없었다.** 정상 운영에서는
재무 Fact 가 DB 에 들어갈 경로가 아예 없어, 모든 실적 기사에서 재무가 빠진다.
스캔은 성공으로 보이기 때문에 드러나지 않았다.

`_collect_financials` 를 `_scan_asset` 에 연결했다. 트리거 조건이 중요하다:

- 이번 스캔에서 실적 공시가 잡혔거나
- 재무를 한 번도 받은 적이 없거나
- 보유 재무가 `FINANCIALS_MAX_AGE_DAYS`(100일)보다 낡았을 때

"실적 공시가 잡혔을 때"만으로는 부족하다 — 공시 조회 구간이 7일이라
그보다 오래된 실적 발표는 영영 트리거되지 않는다.

주의: `research` 가 `collectors` 를 import 하므로 `collect_financials` 는
**메서드 안에서 지연 import** 해야 한다. 최상단에 두면 순환 import 가 되는데,
`scan` 경로에서는 import 순서 덕에 우연히 통과하고 `research` 에서만 터진다.

**3. 쉼표 하나가 금액으로 읽혔다** (`writing/claims.py`)

`_MONEY_KR` 등 네 패턴이 `([\d,]+...)` 로 시작해 **숫자 없이 쉼표만으로도** 매칭됐다.
"숫자가 없어, 원인을" 의 `, 원` 이 값 `None` 인 MONEY claim 이 되고,
근거를 찾지 못해 멀쩡한 글이 `UNSOURCED_NUMBER` 로 반려됐다.

`_DIGITS = r"\d[\d,]*(?:\.\d+)?"` 로 통일 — 반드시 숫자로 시작해야 한다.

**4. Reviewer 가 폼 번호를 수치로 읽었다** (`writing/reviewer.py`)

Reviewer 만 자체 정규식(`NUMBER_PATTERN`)으로 수치를 판정해 Fact Checker 와 기준이 갈렸다.
`\d[\d,]{2,}` 가 **"Form 144" 의 144** 를 수치로 읽어, 숫자가 하나도 없는 설명 섹션이
`UNSOURCED_NUMBER` 로 반려됐다 (연도 같은 3자리 이상 정수도 같은 문제).

**수치 판정은 `claims.py` 하나만 쓴다.** Reviewer 는 `extract_claims(...).is_numeric` 을
재사용한다 — 두 관문이 서로 다른 기준을 갖는 것 자체가 결함이다.

### DART 계정명 — 보고서 종류마다 바뀐다 (2026-09-21)

**연간 명칭만 매핑하면 분기 순이익이 통째로 빠진다.** 매출·영업이익은 정상적으로
들어오므로 스캔은 성공으로 보이고, 국내 실적 글에서 순이익만 조용히 사라진다.

| 보고서 | 순이익 계정명 |
|---|---|
| 사업보고서 | `당기순이익` |
| 반기보고서 | `반기순이익` |
| 분기보고서 | `분기순이익` |

EPS 는 회사마다도 다르다 — 삼성전자 `기본주당이익(손실)`, SK하이닉스 `기본주당반기순이익`.

**부분 일치로 매칭하면 안 된다.** 아래는 전부 다른 값이다:
`지배회사지분 반기순이익`(지배주주분) / `법인세비용차감전순이익`(세전) /
`기말 현금및현금성자산`(현금흐름표) / `희석주당~`(희석). 반드시 완전 일치로 본다.

**같은 계정명이 여러 재무제표에 중복으로 실리고 값이 다르다.** 자본변동표(SCE)의
`반기순이익`은 자본 구성요소별로 여러 행이 나온다. `STATEMENT_PRIORITY`
(`IS → CIS → BS → CF → SCE`) 순으로 정렬한 뒤 첫 행을 쓴다.

확인된 것: `thstrm_amount` 는 **3개월 금액**이고 `thstrm_add_amount` 가 누적이다
(삼성전자 2026 Q1+Q2 = 누적값과 정확히 일치). SEC 와 달리 YTD 혼입 문제는 없다.
단, **4분기는 단독 보고서가 없다** — 사업보고서가 연간이라 Q4 는 직접 얻을 수 없다.

알려진 불일치: EPS 를 SEC 는 희석(diluted) 우선, DART 는 기본(basic)으로 잡는다.
국내/미국 종목의 EPS 를 나란히 비교하는 글에서는 주의한다.

### 재무 정합성 검사 (`intelligence/consistency.py`)

**원자료가 틀렸다고 단정하지 않는다.** 일회성 이익으로 순이익이 매출을 넘는 일은 실제로 있다.
(SK하이닉스 2026-Q2 는 DART 응답 자체가 순이익 93.9조 > 매출 79.3조다. 추출 오류가 아니다.)

그래서 하는 일은 글을 막는 것이 아니라 두 가지다:
1. `unknowns` 에 "확인 필요"로 드러낸다 — 숨기지 않는다
2. **그 기간의 파생 마진을 계산하지 않는다**

두 번째가 핵심이다. 순이익률 118% 는 Fact 가 아니라 **우리가 만들어낸 숫자**다.
원자료가 이상할 때 이상한 파생값까지 만들어 글에 싣는 것이 진짜 사고다.
원본 수치 비교(매출 +x%)는 그대로 남는다 — 마진만 빼는 것이지 글을 막지 않는다.

반올림 오차까지 잡으면 멀쩡한 실적이 매번 걸리므로 `TOLERANCE`(0.1%) 를 둔다.

### 거시 수집도 연결돼 있지 않았다 (`collectors/scanner.py`)

`collect_macro` 역시 **호출하는 곳이 없었다** — 재무(`collect_financials`)와 같은 종류의 누락이다.
FRED 키를 넣어도 Research Pack 의 `macro_context` 가 영원히 비어 있었다.

`MarketScanner.scan()` 끝에서 **시장 단위로 한 번만** 받는다. 종목마다 받으면
같은 시리즈를 watchlist 크기만큼 중복 호출한다. 스캔 대상 시장의 `macro_series` 만
합쳐서 요청한다 — korea 만 스캔하면서 미국 전용 지표까지 받지 않는다.

시장별 기본 시리즈 (`config/markets.yaml`):
| 시장 | 시리즈 |
|---|---|
| korea | DEXKOUS(원/달러), DGS10, DTWEXBGS(달러지수), NASDAQCOM |
| us | DGS10, DGS2, DFF, CPIAUCSL, UNRATE, NASDAQCOM, VIXCLS |
| crypto | DFF, DGS10, DTWEXBGS, NASDAQCOM, VIXCLS |

**FRED 키 하나로 지수·변동성·환율까지 들어온다.** KIS 가 없어 개별 주가는 못 받지만
나스닥종합·S&P500·VIX 는 FRED 에서 받으므로 시장 맥락은 서술할 수 있다.

### CoinGecko Adapter — 글로벌 코인 (키 불필요)

Upbit 과 **역할이 다르다.** 대체재가 아니라 보완재다.

| | Upbit | CoinGecko |
|---|---|---|
| 통화 | KRW | USD |
| 성격 | 거래소 1차 출처 (**Tier S**) | 여러 거래소 집계 (**Tier A**) |
| 쓰임 | 이벤트 탐지, 국내 시세 | 글로벌 맥락, 김치 프리미엄, 도미넌스 |

**Tier 를 S 로 올리지 않는다.** 집계 데이터는 거래소 원장이 아니다. S 로 두면
"시세만 있는 글은 Tier S 1건이면 통과"하는 규칙(§출처 요건)을 우회하게 된다.

무료 플랜의 함정:
- **`/ohlc` 의 `days` 는 임의 값을 받지 않는다** — 8 을 넣으면 HTTP 400.
  `ALLOWED_OHLC_DAYS`(1/7/14/30) 에서 요청 구간을 덮는 가장 작은 값을 고른다.
- **일봉을 주지 않는다.** 1일=30분봉, 2~30일=4시간봉, 31일 이상=4일봉이다.
  4시간봉을 UTC 날짜로 합쳐 일봉을 만들고, **30일이 상한**이다(그 이상은 4일봉이라 불가).
- **거래량이 코인 수량이 아니라 USD 거래대금**이다 → `volume` 이 아니라 `value` 에 넣는다.
- **24시간 등락률이 퍼센트**로 온다 (2.52 == +2.52%). 100 으로 나눠 비율로 만든다.
- 호출 한도가 분당 5~15회다. `rate_limit_per_minute: 8` 로 묶어 뒀다.
- `/global` 은 **현재 값 하나만** 준다 — 도미넌스 과거 시계열은 유료다.
  한 점만 돌려주는 것이 정직하다. 없는 과거를 지어내지 않는다.

**심볼을 coin id 로 그대로 쓰지 않는다** — `DEFAULT_COIN_IDS` 에 없으면
`AssetNotSupportedError` 다. `btc` 를 넘기면 엉뚱한 토큰이 조회된다.
새 코인은 `provider_codes.coingecko` 에 넣거나 목록에 추가한다.

거시 시리즈: `BTC_DOMINANCE` / `ETH_DOMINANCE`(임의 심볼 가능) /
`CRYPTO_TOTAL_MARKET_CAP` / `CRYPTO_TOTAL_VOLUME`.

김치 프리미엄은 **Upbit(KRW) ÷ (CoinGecko USD × DEXKOUS)** 로 계산된다 —
세 소스가 모두 있어야 한다.

### Finnhub Adapter — 미국 주가 + 종목 뉴스 (KIS 대체)

한국투자증권 계좌가 없어도 **미국 주가가 들어온다.** 무료 플랜 기준:

| 엔드포인트 | 무료 | 쓰임 |
|---|---|---|
| `/quote` | ✅ | 현재가·전일종가·등락률 |
| `/company-news` | ✅ | **NEWS Capability 의 유일한 공급자** |
| `/stock/candle` | ❌ HTTP 403 (유료) | — |

**CANDLES 를 `capabilities` 에 선언하지 않는다.** 선언해두면 Scanner 가 매번 호출해
403 을 맞는다. 빼두면 `_collect_candles` 가 조용히 건너뛴다. 과거 시세는 매일
`/quote` 를 쌓아 만든다 — 표본이 쌓이기 전에는 z-score·거래량비가 생략되는데,
그게 지어내는 것보다 낫다.

Tier 는 **A 다.** Finnhub 은 거래소가 아니라 시세 재배포 벤더다. S 로 올리면
"시세만 있는 글은 Tier S 1건이면 통과"하는 규칙(§출처 요건)을 우회하게 된다.
미국 종목 글은 보통 SEC 공시(Tier S)가 함께 붙으므로 실제로 막히는 경우는 드물다.

함정 둘:
1. **없는 티커도 HTTP 200 이다** — 값이 전부 0 이고 `t` 가 0 으로 온다.
   걸러내지 않으면 **가격 0 짜리 시세가 DB 에 들어간다.**
2. **미국 외 종목은 403** 이다("권한 없음"). 장애로 오인하면 조용히 데이터가 빈다 —
   `US_VENUES` 로 호출 **전에** 걸러 `AssetNotSupportedError` 를 낸다.

등락률(`dp`)은 퍼센트다 (1.3358 == +1.34%). 100 으로 나눈다.

### 매체별 Source Tier (`providers/tiers.py`)

`config/sources.yaml` 의 `source_tiers` 는 **읽는 코드가 없었다** — 설정만 있고
아무도 쓰지 않았다. 뉴스가 들어오면서 필요해졌다.

**뉴스는 Provider 기본 등급을 쓰면 안 된다.** 같은 Finnhub 을 통해 와도
Reuters(A) 와 Yahoo 재배포(C) 는 신뢰도가 다르다. 등급은 기사마다 URL·매체명으로 매긴다.

**같은 등급 안에서는 긴 패턴이 이긴다.** 목록 순서대로 보면 `ir.` 같은 짧은 패턴이
엉뚱한 URL 을 Tier S 로 올린다. 모르는 매체는 **C 로 두지 올려잡지 않는다.**

### Provider 가 다루는 시장은 Provider 가 선언한다 (`covered_markets`)

doctor 가 `market_coverage = {"us": {"kis"}, ...}` 를 **CLI 안에 하드코딩**하고 있었다.
Finnhub 을 붙여 미국 시세가 실제로 들어온 뒤에도 "미국 시세 Provider 없어
가격 이벤트가 생기지 않는다" 라고 보고했다 — 운영자가 멀쩡한 설정을 계속 의심하게 된다.

`Provider.covered_markets` 로 옮겼다. Provider 를 추가할 때 **한 곳만** 고치면 된다.

| Provider | covered_markets |
|---|---|
| upbit / coingecko | CRYPTO |
| finnhub | US |
| kis | KOREA, US |

상위 계층이 Provider 이름을 나열하는 코드를 보면 같은 종류의 결함을 의심한다.

### 허용 수치표 (`writing/allowed_sheet.py`) — B1

`market-blog draft` 가 `allowed.md` 를 함께 뽑는다. **900줄짜리 `pack.json` 을 읽고
"이 숫자를 써도 되는가" 를 사람이 판정할 필요가 없어진다** — 실제로 그 판정이 틀려
멀쩡한 초안이 반려됐다.

**표를 따로 계산하지 않는다.** Fact Checker 의 `allowed_values(pack)` 를 렌더링만 한다.
직접 계산하면 검증기와 기준이 갈라지고, 그 순간 표는 쓸모없어진다
(`test_sheet_numbers_are_all_backed_by_the_pack` 이 이를 못 박는다).

표가 담는 것:
| 절 | 내용 |
|---|---|
| 1 | fact_id ↔ 항목/기간/값 — 섹션 `fact_ids` 에 그대로 적는다 |
| 2 | YoY/QoQ 변화율. **마진은 `%` 가 아니라 `%p`** |
| 3 | 현재가(STALE 표시) / 사건 이후 수익률 |
| 4 | 거시 지표 / 관련 자산 (시세 없으면 "숫자 붙이면 반려") |
| 5 | 자주 걸리는 것 + `unknowns` + 팩에 없는 항목 |

**없는 것을 감추지 않는다.** "매출 없음" 이 아니라 "비교 대상 기간이 없어 증감을
쓸 수 없다" 라고 적는다 — 왜 못 쓰는지를 알아야 다른 각도로 쓴다.

### `apply --dry-run` — B2

검증만 하고 **파일도 DB 행도 남기지 않는다.** 없을 때는 고치는 동안
`rejected/` 가 실패한 초안으로 찼다.

검증은 하나도 건너뛰지 않는다 — 스키마 → Reviewer → Fact Checker 가 그대로 돈다.
`dry_run` 에서 게이트를 건너뛰면 통과가 아무 의미가 없다
(`test_dry_run_runs_the_same_gates`).

```bash
market-blog apply --dry-run <draft.json>   # 반려 사유만 본다
market-blog apply <draft.json>             # 통과하면 저장
```

`ApplyResult.ok` 는 dry-run 일 때 `published` 가 없으므로 **리포트로 판정**한다.

### P1 — 플랫폼 발행팩 (§103·§117~128·§134·§136)

**사실은 공유하고 서사만 분리한다** (§117). 같은 글을 복사해 붙이지 않는다.

```
Research Pack → Verified Facts ─┬─ Naver Writer   → NAVER_POST.md
                                └─ Tistory Writer → TISTORY_POST.md
```

출력:
```
output/ready/{article_id}/
├── research/   research_pack.json · facts.json · sources.json
├── naver/      NAVER_POST.md · title.txt · tags.txt · publishing-checklist.md
└── tistory/    TISTORY_POST.md · title.txt · description.txt · tags.txt · checklist
```

- `research/` 를 남기는 이유는 **나중에 숫자를 되짚기 위해서다.** 발행된 글만 남으면
  "이 수치가 어디서 왔나" 를 확인할 수 없다.
- `title.txt` / `tags.txt` 는 편의가 아니다 — 에디터에서 제목·태그는 본문과
  **다른 입력칸**에 들어간다. 매번 md 에서 잘라내면 실수가 난다.
- `[IMAGE:]` 자리표시자는 **넣지 않는다.** 없는 이미지를 가리키는 표시가 본문에 남으면
  그대로 발행된다. V1.5 의 Image Planner 가 붙을 때 함께 넣는다.

**`writing/platforms.py` 가 플랫폼 차이의 단일 출처다.** 중심 질문(§128)·문체·섹션 구성·
산출 파일·체크리스트 항목이 한 곳에 있다. 흩어지면 "네이버는 문단이 짧아야 한다" 가
프롬프트에만 있고 검증에는 없게 된다.

| | 네이버 | 티스토리 |
|---|---|---|
| 중심 질문 | 이번 실적에서 제일 눈에 들어온 건? | 지난 분기 대비 어떤 데이터가 바뀌었나? |
| 문체 | 정보형 60 / 대화형 40 | 분석형 70 / 대화형 30 |
| 형식 | 모바일·1~3문장 문단 | 표·명확한 H2 |
| 추가 파일 | — | `description.txt` |

**Article 행은 하나만 만든다.** 플랫폼별로 따로 `apply` 하면 Article 이 둘이 되고,
같은 사건을 두 번 다룬 것으로 기록돼 Narrative Memory 와 중복 판정이 어긋난다.
그래서 `apply` 는 **번들 폴더**를 받는다:

```bash
market-blog draft NVDA --platform all          # naver/prompt.md + tistory/prompt.md
market-blog apply --dry-run <번들폴더>          # 둘 다 검증, 저장 안 함
market-blog apply <번들폴더>                    # 둘 다 통과해야 READY
```

**요청한 플랫폼이 전부 통과해야 READY 다.** 하나만 내보내면 같은 `article_id` 아래
검증을 통과한 글과 통과하지 못한 글이 섞인다. 수동 모드에서는 고쳐서 다시 넣으면 된다.

`ArticleStatus.HUMAN_REVIEW_REQUIRED` 를 추가했다 (§123) — 아직 판정 코드는 없고
enum 과 마이그레이션만 있다. P2 에서 채운다.

### 제목 후킹 — "신고가 갈 수 있을까?" (§121·§122)

**설계서가 막는 것은 예측과 단정이지 질문이 아니다.**

```
허용   "비트코인 신고가 갈 수 있을까?"      질문 — 단정하지 않는다
허용   "전고점까지 8% 남았다"               사실
금지   "비트코인 신고가 간다"               단정
금지   "전고점 돌파 확정"                   예측
```

질문형을 허용하는 대신 두 조건이 붙는다.

**1. 고점을 실제로 알아야 한다.** 전고점이 얼마인지 모르면서 "전고점 도달할 수 있을까" 를
쓰면 독자에게 줄 답이 없다 — 그게 낚시다(§121 `LOW_VALUE_CONTENT`).
`pack.title_hooks` 가 비어 있으면 `UNSUPPORTED_HOOK` 으로 반려한다.

**2. 확보한 데이터 구간을 넘는 주장을 하지 않는다.** 43일치 시세로 "전고점" 을 말하면
거짓이다. `PriceLevels.window_days` 를 항상 싣고, 라벨도 구간에 맞춘다:
365일 이상이면 "52주", 그 미만이면 "최근 N일". **"사상 최고" 는 우리 데이터로
영원히 말할 수 없다** — 그게 맞다.

후킹 종류 (`intelligence/hooks.py`):
| 조건 | 후킹 |
|---|---|
| 현재가 ≥ 기간 고점 | `PERIOD_HIGH` |
| 고점 대비 -5% 이내 | `NEAR_HIGH` ← "다시 갈 수 있을까" |
| 고점 대비 -20% 이하 | `DEEP_DRAWDOWN` ← "지금 어디쯤인가" |

**중간 구간이면 후킹이 없다.** 억지로 만들지 않는다.

"가끔" 은 두 겹으로 조절된다:
- **데이터 게이트** — 고점 근처가 아니면 후킹이 아예 생기지 않는다. 자연히 드물다.
- **빈도 상한** — `hooks.max_ratio`(기본 0.3). 최근 10편 중 3편까지.
  매번 같은 투로 제목을 뽑으면 §121 의 `MACHINE_GENERATED_STYLE` 에 가까워진다.

후킹은 **제목·요약에서만** 검사한다. 본문에 반복해 박는 것은 §122 가 막는
키워드 반복이라 애초에 권장하지 않는다.

설정은 `config/writing.yaml` 의 `hooks:` 다. `min_window_days: 180` 이 기본이라
**현재 43일치뿐인 코인 시세로는 후킹이 나오지 않는다** — 매일 스캔하며 쌓이면 열린다.

### 고점 돌파 탐지 — 급등락이 없어도 글감이다

Event Detector 가 **일일 등락률과 거래량만** 보고 있었다. 천천히 올라 200일 최고가를
경신한 경우 임계값(코인 7%)에 걸리지 않아 **아무 일도 없던 날로 처리됐다.**
독자에게는 분명한 사건인데 보이지 않는다.

`_level_breakout()` 을 추가했다. 두 가지를 막는다:

- **표본이 짧으면 판정하지 않는다** (`level_window_days`, 기본 180일).
  43일치 "최고가" 는 의미가 없다.
- **직전 고점이 최근이면 사건이 아니다** (`level_min_days_since_high`, 기본 20일).
  상승장에서는 매일이 최고가라 그대로 두면 매일 사건이 된다.

중요도는 돌파 폭이 아니라 **"얼마나 오래된 고점을 넘었나"** 로 매긴다.

**오늘 봉은 직전 고점 계산에서 뺀다.** 포함하면 "직전 고점 = 오늘" 이 되어
돌파가 영원히 탐지되지 않는다. 실제로 이 버그를 먼저 만들고 고쳤다.

### 초기 백필 — `scan --history-days`

고점 판정과 z-score 는 **표본이 쌓여야 동작한다.** 기본 `HISTORY_DAYS`(40)로는
후킹이 막혀 있다. Upbit 은 한 번에 200봉까지 주므로 처음 한 번은 길게 받는다:

```bash
market-blog scan --market crypto --history-days 200
```

설정으로도 둘 수 있다 (`app.scan.history_days`). 인자가 있으면 인자가 이긴다.

### 상태 글감 — 사건이 없어도 쓸 것이 있는 날 (§16.6 CRYPTO_UPDATE)

글감 후보가 **전부 사건에서만** 나오고 있었다. 그런데 "200일 최고가 대비 -1.4%" 는
사건이 아니다 — 아무 일도 일어나지 않았다. **데이터는 흥미로운데 글감이 0인 날**이 생긴다.

`intelligence/state_topics.py` 가 상태 자체를 글감으로 만든다. 세 가지로 양을 제한한다:

1. **후킹이 있을 때만 만든다.** 고점 근처도 아니고 크게 내려온 것도 아니면 쓸 이야기가 없다
2. **상태가 바뀔 때만 새 글이다.** `key = state:{asset_id}:{HOOK_KIND}` 라
   "고점 근접" 글을 쓴 뒤 상태가 그대로면 중복 판정에 걸린다
3. **표본이 짧으면 만들지 않는다** (후킹 판정이 `min_window_days` 로 막는다)

중요도는 사건 기반(0.45~0.9)보다 낮게 둔다 — 진짜 사건이 있는 날엔 그쪽이 먼저다.
CLI 의 `_all_candidates()` 가 둘을 합치고, **같은 종목에 사건이 있으면 상태 글감은 뺀다.**

`TopicCandidate.primary_event` 가 **`Event | None`** 이 됐다. 상태 글감은 사건이 없다.
`title` / `event_key` / `occurred_at` / `importance` / `metrics` 는 사건이 없으면
`MarketState` 에서 읽는다.

**상태 글감은 시세 출처를 직접 들고 다닌다.** 거래소가 1차 출처(Tier S)인데
이걸 남기지 않으면 `NO_PRIMARY_SOURCE` 로 막힌다 — 실제로는 거래소 원장에서 온
값인데 출처가 비어 보이기 때문이다. `source_quality` 와 `data_completeness` 도
`candidate.events` 대신 `candidate.metrics` / `all_sources()` 를 본다.

### 시세 기반 글에는 fact_id 가 없다

Reviewer 의 `UNSOURCED_NUMBER` 사전검사가 **모든 수치에 `fact_id` 를 요구**하고 있었다.
시세·거시 기반 글(CRYPTO_UPDATE 등)의 숫자는 Fact 행이 아니라
`current_market` / `macro_context` / `related_assets` / `price_levels` 에서 온다 —
**인용할 fact_id 자체가 존재하지 않는다.** 그래서 모든 섹션이 반려됐다.

팩에 Fact 가 하나도 없으면 이 사전검사를 건너뛴다. 검증은 Fact Checker 가 맡는다
(`allowed_values` 에 `price_levels` 키를 추가했다 — 고점·저점·고점까지 남은 거리).

### 복합 단위 금액 — "2조 7,870억 달러"

한국어에서 자연스러운 표기인데 `"2조"` 와 `"7,870억"` 으로 쪼개져 **둘 다 검증에 실패**했다.
`_MONEY_COMPOUND` 를 `_MONEY_KR` 보다 **먼저** 돌려 한 덩어리로 읽는다.
큰 단위가 앞에 와야 한다 — "7,870억 2조" 는 복합으로 읽지 않는다.

### 우리 수집 사정을 본문에 쓰지 않는다

`describe_missing()` 이 `"매출 수치를 확보하지 못했다"` 를 만들어 **`unknowns` 에 넣고**,
Writer 규칙 10번이 그걸 "확인이 필요하다" 로 본문에 쓰라고 지시하고 있었다.
독자는 우리 파이프라인 사정을 알 바가 아니다.

```
❌ "현재 수집 범위 밖이다"  "별도 데이터가 필요하다"  "매출 수치를 확보하지 못했다"
✅ "회사는 가이던스를 제시하지 않았다"  "원인은 단정할 수 없다"
```

위는 **우리 사정**이고 아래는 **시장 사실**이다. 앞의 것만 막는다 — 인식의 한계를
밝히는 문장(Writer 규칙 2·10)까지 막으면 글이 단정적으로 변한다.

| 어디로 | 성격 | 본문에 |
|---|---|---|
| `pack.unknowns` | 시장에서 확인되지 않은 것 | 쓴다 ("확인이 필요하다") |
| `pack.missing_data` | 우리가 수집하지 못한 것 | **쓰지 않는다** — 운영자·차단 판정용 |

`missing_data` 는 여전히 신뢰도 패널티에는 반영한다. 본문에 쓰지 않을 뿐
글이 덜 완전한 것은 사실이기 때문이다.

Reviewer 의 `PIPELINE_LEAK` 가 이를 지킨다. 허용 수치표의 해당 절도
"**글에 쓰지 말 것**" 으로 표시한다.

### 관련 자산도 고점 정보를 싣는다

`RelatedAssetRef` 에 `period_high` / `window_days` / `drawdown_from_high` 를 추가했다.

"이더리움은 고점 -1.1%인데 비트코인은 -8.1%" 같은 **비교가 이런 글의 본체인데**,
현재가만 실으면 그 비교를 쓸 수 없다 — 팩에 없는 수치가 되어 반려된다.
실제로 이 반려를 먼저 겪고 추가했다.

### 외부 맥락 — 상관계수와 과거 반응을 **직접 계산한다**

글이 "가격 세 개와 고점 거리" 만 담으면 읽을 이유가 없다. 그렇다고
"금리가 오르면 코인이 떨어진다" 를 근거 없이 쓰면 지어낸 문장이다.
그래서 **숫자를 직접 낸다.**

**`intelligence/correlation.py`** — 자산과 거시 지표의 동행성

1. **수익률로 계산한다.** 가격 수준끼리 비교하면 둘 다 시간에 따라 움직인다는
   이유만으로 높은 상관이 나온다(허위상관).
2. **같은 날짜만 짝짓는다.** 코인은 7일, 거시는 평일만이다.
3. **`MIN_PAIRS`(60) 미만이면 계산하지 않는다.** 20일치 상관계수는 우연이다.
4. **인과로 말하지 않는다.** `describe()` 가 "함께 움직였다" 로만 쓴다.
5. 한쪽이 전혀 안 움직이면(기준금리 동결 구간) 분모가 0 이라 None 이다.

**`intelligence/macro_episodes.py`** — "그때 가격이 어떻게 반응했나"

```
나스닥이 하루 1.5% 이상 빠진 날 12번 → 다음날까지 평균 -2.3% (상승 마감 25%)
```

- **표본 수를 반드시 함께 싣는다.** 2번 일어난 일의 평균은 평균이 아니다.
- `MIN_EPISODES`(5) 미만이면 만들지 않는다.
- 승률을 함께 준다 — 평균만 보면 한 번의 큰 움직임에 가려진다.
- 기준을 정하지 않은 지표(`SHOCK_THRESHOLDS` 밖)는 **판정하지 않는다.**
- 주말로 값이 비면 건너뛰되 **한 칸도 없으면 None** 이다. 0% 로 채우면
  없는 관측을 만드는 셈이다.

**구간은 요청값이 아니라 실제 확보분을 쓴다.** 400일을 요청해도 200일치뿐이면
"최근 400일" 은 거짓이다.

임계값은 `abs(change) >= threshold` 라 **상하 대칭**이다 — 본문에
"나스닥 -1.5% 이상" 으로 써도 같은 조건이라 `allowed_values` 에 음수 형태도 넣는다.

거시 계열은 `scan --history-days` 를 **시세와 같은 창**으로 받는다.
구간이 다르면 상관계수를 낼 표본이 안 맞는다. 유가(`DCOILWTICO`)와
S&P500 을 기본 계열에 추가했다.

### 수동 경로가 중복 판정을 우회하고 있었다

`draft` / `research` 가 `topics[0]` 을 그대로 썼다. 점수 옆에 `SKIP` 이 떠 있어도
팩을 만들어 글을 쓸 수 있었다 — 실제로 같은 주제를 세 번 발행했다.
`_reject_if_duplicate()` 가 이를 막는다.

상태 글감의 `topic_id` 는 `state:{asset}:{HOOK_KIND}` 라 **상태가 바뀔 때만** 다시 쓴다.

### 금과 도미넌스 — 되는 것과 안 되는 것

**FRED 의 금 가격 시리즈는 폐기됐다.** `GOLDAMGBD228NLBM` / `GOLDPMGBD228NLBM` 모두
HTTP 400 이다. 대신 두 가지를 쓴다:

| 지표 | 출처 | 비고 |
|---|---|---|
| `GOLD_PAXG` | CoinGecko `/coins/pax-gold/market_chart` | 금 1:1 담보 토큰. **금 그 자체는 아니므로 라벨에 기준을 밝힌다** |
| `GVZCLS` | FRED | 금 ETF 변동성 지수 (가격이 아니라 변동성) |

CoinGecko Adapter 의 `PRICE_SERIES` 가 **코인 가격을 거시 시계열로** 돌려준다.
`/global`(현재 값 하나) 경로보다 먼저 확인한다.

**도미넌스는 과거 이력을 받을 수 없다.** `/global` 은 현재 값 하나만 주고
과거 시계열은 유료다. 매일 스캔하며 쌓이므로 시간이 지나면 상관계수를 낼 수 있다.

그때까지는 **관련 코인과의 동행성**이 같은 질문에 답한다 — "이 코인이 비트코인을
따라 움직이나" 는 우리 시세로 직접 계산된다. `cross_asset` 의 관련 자산 중
코인만 골라 상관계수를 낸다.

실제로 이게 글의 핵심이 됐다:
```
솔라나 — 이더리움 +0.80 / 비트코인 +0.79 / 나스닥 +0.35 / 금 -0.03
```
코인 내부 상관이 거시의 두 배 이상이다. "솔라나가 잘 간다" 가 아니라
"코인이 같이 간다" 였다는 것이 숫자로 드러난다.

### Editorial Commentary — 차별화 6순위가 통째로 빠져 있었다

설계서 §81~101 에 Commentary Layer 가 있는데 **수동 모드가 빈 배열을 넘기고 있었다.**
그래서 글이 "측정값 나열" 로만 나왔다. 해석이 붙으면 이렇게 달라진다:

> 0.80과 0.35. 이 격차가 이 글의 핵심이라고 봅니다. (…) 이더리움과 0.80이면
> 사실상 같은 배를 탄 셈이거든요.

**추론은 원래 허용이다.** 금지된 것은 가격 예측(규칙 3)과 매매 권유(규칙 4)뿐이다.
§84 Scenario Commentary 는 "경우를 나눈다" 를 명시적으로 권한다.

수동 모드에서는 플랫폼 폴더의 `comments.json` 에 쓴다:
```
output/manual/<번들>/naver/comments.json
```
`CommentarySet` 스키마이고 검증은 자동 모드와 같다 — `Reviewer.review_comments()`.
**코멘트가 걸리면 그 코멘트만 버리고 본문은 그대로 둔다** (§95).

버려진 코멘트는 CLI 가 반드시 보고한다. 조용히 넘기면 **해석 없는 글이 발행된다.**

#### `fact_id` 가 아니라 `evidence_id` 다 (§94)

§94 는 "fact_id **또는 evidence_id**" 라고 하는데 evidence 쪽이 구현돼 있지 않았다.
Fact 가 0건인 시세 기반 글에서 **모든 코멘트가 `NO_FACT_REFERENCE` 로 버려졌다.**

`ResearchPack.evidence_ids()` 가 근거로 댈 수 있는 키를 전부 모은다 —
fact id + 상관계수 series_id + 거시 series_id + 관련자산 asset_id +
`price_levels` / `current_market` / `price_reaction`.

### 뉴스 (N1) — 맥락 재료이지 글감이 아니다

Finnhub 이 준다. 미국 종목은 `/company-news`, **코인은 `/news?category=crypto`** 다
(종목 단위가 없어 제목·요약에서 직접 거른다). 심볼만 보고 거르면 "SOL" 이
"solution"·"solar" 에 걸리므로 **단어 경계**로 본다.

저장은 §58 그대로 — 제목·URL·발행처·시각·짧은 요약만. **본문 전문은 저장하지 않는다.**

`Source` 에 `kind`(SourceKind)와 `subject_id` 를 추가했다. 공시는 Event, 재무는 Fact 를
통해 자산과 연결되지만 **뉴스는 그런 고리가 없어서** 직접 붙여야 찾을 수 있다.

| | 성격 | 취급 |
|---|---|---|
| 시세·공시·재무 | 관측 | 우리가 보증 |
| **뉴스** | **주장** | 매체를 밝히고 인용만 ("OO에 따르면") |

**뉴스만으로 글을 만들지 않는다** (§133). `_has_own_evidence()` 가
시세·재무·상관계수 중 하나라도 없으면 `NOT_ENOUGH_SOURCES` 로 막는다.

제3자의 전망을 인용하는 것은 예측이 아니다 — "X가 Y라고 전망했다" 는 사실이다.
다만 **그 전망에 동의하거나 우리 예측으로 바꾸지 않는다.**

### Visual Content Engine (V1.5) — §104~110

**실제 금융 숫자는 우리가 렌더링한다.** AI 이미지 모델에 맡기지 않는다 (§107) —
그럴듯한 가짜 차트가 나오면 글 전체의 신뢰가 무너진다.

```
실제 데이터가 있다  → 차트 (matplotlib, Agg 백엔드)
개념을 설명한다     → Section Visual (AI, 아직 미구현)
대표성이 필요하다   → Thumbnail (AI, 아직 미구현)
```

`visual/charts.py` 가 만드는 것 — **전부 Research Pack 에서 온 값이다**:

| 차트 | 조건 |
|---|---|
| 기간 시세 + 고점선 | 일봉 20개 이상 |
| 고점 대비 위치 비교 | 비교 대상 1개 이상 |
| 동행성(상관계수) 막대 | 지표 3개 이상 |

**모든 차트에 `data_as_of` 와 출처를 넣는다** (§105). 차트만 캡처해 돌아다녀도
언제 기준인지 알 수 있어야 한다.

한글 폰트가 없으면 차트가 쓸모없다 — `KOREAN_FONTS` 에서 있는 것을 고르고,
`axes.unicode_minus = False` 로 마이너스 기호 깨짐을 막는다(한글 폰트에 대부분 없다).

`visual/planner.py` 는 **본문을 쓴 뒤에** 자리를 잡는다 (§108). 본문이 이미지를
전제로 쓰이면 생성 실패 시 문장이 붕 뜬다. 섹션 제목과 힌트를 맞춰 끼우고,
**본문에 없는 섹션은 가리키지 않는다.**

- `MAX_IMAGES` 4장 (§109). 넘기면 읽는 흐름이 끊긴다.
- **재료가 없으면 0장이 정상이다.** 억지로 채우지 않는다.
- `image_manifest.json`(§110)에 파일·타입·위치·alt·근거를 남긴다.
- Alt Text 는 자동 생성한다 — 데이터에서 문장을 만든다.
- 이미지가 있을 때만 체크리스트에 차트 항목이 붙는다 (§115).

막대 라벨은 **막대가 길면 안쪽 흰 글씨, 짧으면 바깥**이다. 바깥으로만 두면
음수 막대에서 y축 이름과 겹친다 (실제로 "비트코인 --8.1%" 로 겹쳤다).
