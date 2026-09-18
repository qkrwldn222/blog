# CLAUDE.md

이 파일은 이 저장소에서 작업할 때 Claude Code가 참고하는 가이드다.
전체 설계 원문은 `BLOG_PROJECT.md`에 있다. 충돌 시 `BLOG_PROJECT.md`가 기준이다.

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
예: `2026-09-17_us_nvda_what-changed_earnings.md`

Front matter 필수 키: `id, title, slug, market, category, article_type, symbols, keywords, generated_at, data_as_of, status, confidence`

본문 말미에 `## 데이터 기준`(가격 기준시각, 실적 기준기간)과 `## 참고자료` 포함.

출력 폴더: `output/draft/`, `output/ready/`, `output/rejected/`, `output/published/`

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
| 5 | Market Price Adapter (KIS 등) | ⬜ |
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

## 14. V1 완료 — 남은 것

Step 1~12 중 **Step 5(KIS Adapter)를 제외한 전부가 구현**됐다. 남은 작업:

| 항목 | 설계서 | 상태 |
|---|---|---|
| KIS Adapter (국내/미국 시세) | Step 5 | 서비스 신청 필요 |
| Evergreen Queue (`backlog`) | §53 | 미구현 |
| 자동 스케줄러 (cron) | §45 | V1은 수동 실행부터 |
| 차트 자동 생성 | §56~57 | V2 |
| 네이버/티스토리 HTML | §72 | V2 |
| 성과 피드백 루프 | §73 | V3 |

**운영 시작 전 확인할 것:**
1. `.env`에 `ANTHROPIC_API_KEY` — 없으면 글이 생성되지 않는다.
2. `DART_API_KEY` / `FRED_API_KEY` / `SEC_USER_AGENT` — 없으면 해당 수집만 건너뛴다.
3. `config/markets.yaml`의 `codes:` — **틀리면 다른 회사의 공시를 가져온다.** SK하이닉스는 비워둔 상태.
4. `config/scoring.yaml`의 `freshness_half_life_min.quote`(30분) — 장 마감 후 글을 쓰면 항상 `STALE_PRICE`로 막힌다. 운영 리듬에 맞춰 조정할 것.
5. `config/scoring.yaml`의 중복 임계값(0.90/0.75) — 실제 글이 쌓이기 전에는 적정선을 알 수 없다.
