# Market Blog Generator — Detailed Project Design

> Version: 0.1
> Date: 2026-09-17
> Target: 국내주식 + 미국주식 + 암호화폐 전문 블로그 콘텐츠 자동 생성기
> Primary output: Markdown
> Recommended language: Python 3.12+
> Initial operating model: 자동 조사/초안/검증 → 사람이 최종 확인 후 발행
> Core principle: **뉴스 요약기가 아니라, 시장 데이터와 이벤트의 변화를 추적하는 투자정보 콘텐츠 엔진**

---

# 1. 프로젝트 목적

## 1.1 목표

이 프로젝트는 단순히 사용자가 입력한 주제를 LLM에 전달해서 글을 생성하는 프로그램이 아니다.

목표는 다음과 같다.

1. 국내주식, 미국주식, 암호화폐 시장의 최신 데이터를 자동 수집한다.
2. 지금 블로그 글로 만들 가치가 있는 주제를 자동 발견한다.
3. 종목/자산별 과거 이벤트와 이전 작성 글을 기억한다.
4. "무슨 일이 있었는가"뿐 아니라 "이전과 무엇이 바뀌었는가"를 계산한다.
5. 가격 움직임, 실적, 공시, 거시경제 데이터를 하나의 글에 연결한다.
6. 출처와 수치가 추적 가능한 상태에서만 글을 생성한다.
7. 여러 출처의 일치 여부와 데이터 신선도를 검증한다.
8. 최종 결과물을 Markdown으로 생성한다.
9. 향후 네이버/티스토리용 포맷 및 발행 자동화로 확장한다.

---

# 2. 이 프로젝트의 차별화 방향

일반적인 AI 블로그 생성기는 다음 구조다.

```text
키워드 입력
    ↓
검색
    ↓
LLM에게 "블로그 글 써줘"
    ↓
글 생성
```

이 방식은 구현은 쉽지만 어떤 AI 도구로도 바로 대체 가능하다.

본 프로젝트는 다음 구조를 목표로 한다.

```text
시장 데이터 수집
    ↓
이벤트 감지
    ↓
종목/코인별 상태 업데이트
    ↓
과거 데이터와 현재 데이터 비교
    ↓
"변화" 계산
    ↓
가격 반응 분석
    ↓
관련 거시/섹터/공시 연결
    ↓
콘텐츠 가치 평가
    ↓
자료 패키지 생성
    ↓
글 작성
    ↓
팩트 체크
    ↓
SEO 편집
    ↓
Markdown 출력
```

즉 핵심 자산은 LLM 프롬프트가 아니라 **축적되는 시장 데이터와 Event History**다.

---

# 3. 핵심 차별화 기능 — Market DNA Engine

프로젝트의 핵심 모듈 이름을 `Market DNA Engine`으로 정의한다.

각 종목/코인에 대해 단순 기사 목록이 아니라 "현재 상태"를 유지한다.

예:

```json
{
  "asset_id": "NASDAQ:NVDA",
  "market": "US",
  "asset_type": "STOCK",
  "price": {},
  "valuation": {},
  "earnings": {},
  "financial_trend": {},
  "events": [],
  "catalysts": [],
  "risks": [],
  "macro_exposure": [],
  "sector_context": {},
  "previous_articles": [],
  "last_updated_at": ""
}
```

이 데이터가 쌓일수록 글의 품질과 차별성이 높아지는 구조로 만든다.

---

# 4. Market DNA 세부 기능

## 4.1 Event Ledger

종목별 사건을 시간순으로 저장한다.

예:

```text
NVDA

2026-08-27 실적 발표
2026-09-03 신규 AI GPU 관련 발표
2026-09-08 주요 고객 투자 확대 뉴스
2026-09-15 주가 -4.2%
2026-09-16 애널리스트 추정치 변경
```

중요한 점은 뉴스 원문을 저장하는 것이 아니라 **사건을 구조화해서 저장**하는 것이다.

```json
{
  "event_id": "evt_xxx",
  "asset_id": "NASDAQ:NVDA",
  "event_type": "EARNINGS",
  "event_time": "",
  "title": "",
  "summary": "",
  "facts": [],
  "sources": [],
  "importance": 0.0,
  "confidence": 0.0
}
```

---

## 4.2 Change Detector

블로그 글의 핵심 질문을 다음으로 바꾼다.

> "오늘 뉴스가 뭐지?"

가 아니라

> **"지난번과 비교해서 실제로 무엇이 바뀌었지?"**

예:

```text
지난 실적
Revenue: X
Guidance: Y
Margin: Z

이번 실적
Revenue: X2
Guidance: Y2
Margin: Z2
```

자동 생성:

```text
- 매출 성장률 변화
- 영업이익률 변화
- 가이던스 상향/하향
- 비용 구조 변화
- 경영진이 강조하는 핵심 사업 변화
```

이 정보를 글의 핵심 섹션으로 사용한다.

### 콘텐츠 예

```text
엔비디아 실적이 좋았다는 것보다 중요한 3가지 변화
```

---

# 5. Earnings Delta Engine

미국주식/국내주식의 실적 콘텐츠를 전용 모듈로 처리한다.

비교 항목:

```text
Revenue
Operating Income
Net Income
EPS
Gross Margin
Operating Margin
FCF
Cash
Debt
CapEx
Guidance
YoY Growth
QoQ Growth
```

가능하면 다음 비교도 수행한다.

```text
Actual vs Previous Quarter
Actual vs Previous Year
Actual vs Guidance
Actual vs Consensus (데이터 제공 가능 시)
```

결과:

```json
{
  "revenue_yoy": 0.22,
  "revenue_qoq": 0.08,
  "operating_margin_change_pp": 1.4,
  "eps_yoy": 0.31,
  "guidance_direction": "UP",
  "major_changes": []
}
```

글 생성 시 단순 숫자 나열을 금지하고, `major_changes`를 중심으로 설명한다.

---

# 6. Price Reaction Map

뉴스 발생과 가격 움직임을 연결한다.

예:

```text
Event
  ↓
발표 전 종가
발표 당일
+1일
+3일
+5일
+20일
```

저장:

```json
{
  "event_id": "",
  "price_before": 100,
  "return_d0": -0.02,
  "return_d1": 0.03,
  "return_d3": 0.08,
  "return_d5": 0.05,
  "volume_ratio": 2.1
}
```

이 기능으로 다음 같은 글이 가능하다.

```text
실적은 좋았는데 주가는 왜 떨어졌을까?
```

중요:

가격 움직임의 "원인"을 단정하지 않는다.

문장 규칙:

```text
금지:
"주가는 A 때문에 떨어졌다."

허용:
"실적 발표 직후 주가는 X% 움직였다.
같은 시점 시장에서 주목된 요인으로는 A, B, C가 있었다."
```

---

# 7. Catalyst / Risk Radar

각 종목에 대해 예정된 이벤트와 잠재 리스크를 유지한다.

## Catalyst 예

```text
실적 발표
제품 출시
규제 승인
생산능력 확대
대형 계약
ETF 관련 이벤트
금리 결정
기업 분할
자사주 매입
```

## Risk 예

```text
실적 둔화
마진 하락
부채 증가
현금흐름 악화
규제
고객 집중도
밸류에이션 부담
락업 해제
토큰 언락
네트워크 장애
```

콘텐츠에서는 매수/매도 판단 대신 다음 표현을 사용한다.

```text
앞으로 확인할 변수
```

---

# 8. Evidence Matrix

한 사건에 대해 긍정/부정 재료를 분리해서 저장한다.

```json
{
  "positive_evidence": [],
  "negative_evidence": [],
  "unknowns": []
}
```

예:

```text
긍정적 데이터
- 매출 YoY +25%
- 영업이익률 개선
- 다음 분기 가이던스 상향

부정적 데이터
- CapEx 급증
- FCF 감소

확인 필요
- 신규 제품의 실제 매출 기여
```

글에서 한 방향으로 과도하게 몰아가는 것을 막는다.

---

# 9. Source Confidence Engine

모든 데이터에 신뢰 점수를 부여한다.

## Tier

### Tier S
- DART
- SEC
- 기업 IR
- 공식 거래소 데이터
- 중앙은행/정부 통계

### Tier A
- Reuters
- Bloomberg
- 주요 금융기관 공식 리서치/자료

### Tier B
- 주요 경제지/전문 매체

### Tier C
- 일반 기사
- 블로그
- 커뮤니티

### Tier D
- 출처 확인 불가
- SNS 단독 주장
- 재인용만 존재

기본 원칙:

```text
Tier D → 사실 문장 생성 금지
Tier C 단독 → 중요 수치 생성 금지
Tier B 이상 1개 → 일반 뉴스 후보
Tier S 존재 → 핵심 팩트
```

---

# 10. Freshness Score

금융 정보는 시간에 민감하므로 모든 수집 데이터에 다음 필드를 둔다.

```json
{
  "published_at": "",
  "retrieved_at": "",
  "effective_at": "",
  "freshness_score": 0.0
}
```

예:

```text
현재가        매우 빠른 감쇠
뉴스          빠른 감쇠
공시          중간
실적          느린 감쇠
기업 기본정보  매우 느린 감쇠
```

오래된 현재가를 최신 정보처럼 글에 사용하는 것을 막는다.

---

# 11. Narrative Memory

프로그램은 이전에 만든 글을 기억한다.

예:

```text
2026-08-20:
"엔비디아 다음 실적에서 볼 4가지"

2026-08-28:
"엔비디아 실적 발표 이후 달라진 것"

2026-09-17:
"최근 엔비디아 주가 움직임"
```

새 글을 만들기 전에 이전 글을 검색한다.

질문:

```text
1. 같은 주제로 이미 글을 썼는가?
2. 새 정보가 충분히 추가되었는가?
3. 기존 글과 70% 이상 비슷한가?
4. 업데이트 글로 만드는 편이 나은가?
```

판정:

```text
NEW
UPDATE
FOLLOW_UP
SKIP
```

---

# 12. Cross Asset Linker

개별 종목만 보는 것이 아니라 관련 자산을 연결한다.

예:

```text
NVDA
 ├─ AMD
 ├─ TSM
 ├─ SOXX
 ├─ NASDAQ
 ├─ US10Y
 └─ AI 인프라 CapEx
```

Crypto:

```text
BTC
 ├─ ETH
 ├─ SOL
 ├─ TOTAL crypto market
 ├─ BTC dominance
 ├─ USD
 └─ 금리
```

국내:

```text
삼성전자
 ├─ SK하이닉스
 ├─ KOSPI
 ├─ USD/KRW
 ├─ 반도체 수출
 └─ 미국 반도체 종목
```

이를 통해 단순 종목 뉴스보다 한 단계 깊은 글을 만들 수 있다.

---

# 13. Topic Discovery Engine

주제는 사용자가 매번 입력하지 않아도 자동 생성한다.

수집 대상:

```text
시장 급등락
거래량 증가
실적 발표
공시
기업 주요 뉴스
경제지표
FOMC
한국은행
환율
ETF 관련 이벤트
Crypto network events
Token unlock
대규모 업데이트
규제
```

---

# 14. Topic Score

후보별 콘텐츠 점수를 계산한다.

예:

```text
TopicScore =
  0.25 * Importance
+ 0.20 * Freshness
+ 0.15 * PriceReaction
+ 0.15 * SearchPotential
+ 0.10 * SourceQuality
+ 0.10 * Novelty
+ 0.05 * DataCompleteness
```

0~100 점으로 변환한다.

기본:

```text
80+  AUTO_DRAFT
65+  CANDIDATE
50+  BACKLOG
<50  SKIP
```

주의:

이 점수는 종목 투자 점수가 아니라 **블로그 콘텐츠 가치 점수**다.

---

# 15. Surprise Detector

평소와 다른 움직임을 찾는다.

예:

```text
가격 변화율 Z-score
거래량 ratio
변동성 증가
공시 빈도
뉴스 빈도
```

조건 예:

```text
abs(daily_return) > configurable threshold
volume / avg_volume_20d > 2.0
```

단, 수치 임계값은 Config로 관리하며 시장별로 다르게 설정한다.

---

# 16. Article Types

## 16.1 DAILY_MARKET

```text
오늘 국내증시 정리
오늘 미국증시 정리
오늘 코인시장 정리
```

## 16.2 EVENT

```text
주가 급등/급락
주요 공시
대규모 계약
제품 발표
```

## 16.3 EARNINGS

```text
실적 발표 핵심
이전 분기 대비 변화
```

## 16.4 COMPANY_UPDATE

```text
기업 최근 주요 변화
```

## 16.5 DEEP_DIVE

```text
기업 사업 구조
산업 구조
```

## 16.6 CRYPTO_UPDATE

```text
네트워크
ETF
토큰 업데이트
생태계 변화
```

## 16.7 MACRO

```text
CPI
금리
고용
환율
FOMC
한국은행
```

## 16.8 WEEKLY_SCHEDULE

```text
이번 주 국내 주요 일정
이번 주 미국 주요 일정
이번 주 코인 일정
```

## 16.9 EDUCATION

```text
PER
PBR
EPS
ETF
금리
공매도
스테이킹
토큰 언락
```

## 16.10 WHAT_CHANGED

본 프로젝트의 대표 콘텐츠 타입.

```text
"지난번 이후 무엇이 달라졌나"
```

---

# 17. Market Coverage

## Korea

```text
KOSPI
KOSDAQ
국내 ETF
개별 종목
KRW
```

## USA

```text
NYSE
NASDAQ
US ETF
Index
Treasury yield
USD
```

## Crypto

초기:

```text
BTC
ETH
SOL
Top market-cap assets
KRW major pairs
```

향후:

```text
DeFi
L2
AI tokens
RWA
Stablecoin
```

---

# 18. 공식/우선 데이터 소스

> 아래 목록은 2026-09-17 기준 설계 시 확인한 공식 소스를 우선한다.
> 구현 시 Provider Adapter로 분리하여 특정 서비스에 종속되지 않게 한다.

## 18.1 국내 기업 공시 — Open DART

Official:

https://opendart.fss.or.kr/

활용:

```text
공시검색
기업개황
재무정보
주요사항보고
배당
증자/감자
지분 관련 정보
원문 공시
```

환경변수:

```text
DART_API_KEY=
```

---

# 19. 국내/해외 시세 — Korea Investment Open API

Official:

https://apiportal.koreainvestment.com/

활용 후보:

```text
국내주식 시세
해외주식 시세
종목 정보
거래량
```

주의:

인증 및 서비스 신청이 필요할 수 있다.

Provider 구조:

```python
class MarketPriceProvider:
    def quote(...)
    def candles(...)
    def volume(...)
```

KIS는 이 Interface의 한 구현체다.

---

# 20. 미국 공시 — SEC EDGAR

Official:

https://www.sec.gov/search-filings/edgar-application-programming-interfaces

특징:

```text
Submissions API
Company Facts API
XBRL
10-K
10-Q
8-K
20-F
6-K
```

SEC data API는 공시 및 XBRL 기반 데이터의 핵심 소스로 사용한다.

주의:

SEC automated access 정책 및 User-Agent 규칙을 준수한다.

---

# 21. 미국 거시경제 — FRED

Official:

https://fred.stlouisfed.org/docs/api/fred/

예:

```text
US Treasury yields
Fed Funds
CPI
Unemployment
GDP
Money supply
Credit spreads
```

환경변수:

```text
FRED_API_KEY=
```

---

# 22. Crypto — Upbit

Official:

https://docs.upbit.com/kr

Quotation API는 인증 없이 시장 데이터 조회가 가능한 영역이 존재한다.

활용:

```text
KRW Market
Ticker
OHLCV
Trades
Orderbook
```

한국 투자자 대상 콘텐츠에서 특히 유용하다.

---

# 23. Crypto Global Provider

글로벌 시가총액/글로벌 거래 데이터를 위해 별도 Provider를 둔다.

예:

```text
CoinGecko-compatible provider
Exchange market data provider
```

중요:

코드가 특정 API Response 객체에 직접 의존하지 않게 한다.

```text
External API
   ↓
Adapter
   ↓
Internal DTO
```

---

# 24. 내부 데이터 모델

## Asset

```python
Asset:
    id
    symbol
    name
    market
    asset_type
    currency
    sector
    industry
    provider_codes
```

예:

```text
KRX:005930
NASDAQ:NVDA
CRYPTO:BTC
```

---

# 25. PriceSnapshot

```python
PriceSnapshot:
    asset_id
    timestamp
    price
    open
    high
    low
    previous_close
    change_rate
    volume
    value
    source
```

---

# 26. Event

```python
Event:
    id
    asset_id
    type
    title
    event_at
    discovered_at
    importance_score
    confidence_score
    source_ids
```

Event Type:

```text
EARNINGS
DISCLOSURE
GUIDANCE
DIVIDEND
BUYBACK
CAPITAL_RAISE
MNA
CONTRACT
PRODUCT
LEGAL
REGULATION
MACRO
PRICE_MOVE
VOLUME_SPIKE
TOKEN_UNLOCK
NETWORK_UPGRADE
ETF
OTHER
```

---

# 27. Fact

모든 글은 Fact를 기반으로 작성한다.

```python
Fact:
    id
    subject
    predicate
    value
    unit
    effective_at
    source_id
    confidence
```

예:

```text
NVDA / revenue / XXX / USD / 2026-Q2
BTC / price / XXX / KRW / timestamp
```

---

# 28. Source

```python
Source:
    id
    url
    publisher
    title
    source_tier
    published_at
    retrieved_at
    hash
```

---

# 29. Article

```python
Article:
    id
    article_type
    title
    slug
    assets
    topic_id
    status
    generated_at
    facts
    source_ids
    similarity_score
    output_path
```

Status:

```text
DISCOVERED
RESEARCHING
DRAFT
REVIEW
READY
REJECTED
PUBLISHED
```

---

# 30. 저장 방식

V1부터 SQLite 사용을 권장한다.

이유:

```text
중복 주제 검색
이전 글 조회
이벤트 히스토리
소스 캐시
종목별 상태
```

파일만으로 처리하면 나중에 이 부분이 복잡해진다.

추천:

```text
SQLAlchemy 2.x
SQLite
Alembic
```

향후 필요하면 PostgreSQL로 전환한다.

---

# 31. 프로젝트 구조

```text
market-blog-generator/
│
├── BLOG_PROJECT.md
├── README.md
├── pyproject.toml
├── .env.example
├── .gitignore
│
├── config/
│   ├── app.yaml
│   ├── markets.yaml
│   ├── sources.yaml
│   ├── topics.yaml
│   ├── scoring.yaml
│   └── writing.yaml
│
├── prompts/
│   ├── topic_finder.md
│   ├── research_planner.md
│   ├── writer.md
│   ├── fact_checker.md
│   ├── seo_editor.md
│   ├── market_daily.md
│   ├── earnings.md
│   ├── what_changed.md
│   └── crypto.md
│
├── src/
│   └── market_blog/
│       ├── cli.py
│       ├── config.py
│       │
│       ├── domain/
│       │   ├── asset.py
│       │   ├── event.py
│       │   ├── fact.py
│       │   ├── article.py
│       │   └── source.py
│       │
│       ├── providers/
│       │   ├── base.py
│       │   ├── dart.py
│       │   ├── sec.py
│       │   ├── kis.py
│       │   ├── fred.py
│       │   ├── upbit.py
│       │   └── crypto_global.py
│       │
│       ├── collectors/
│       │   ├── market.py
│       │   ├── disclosure.py
│       │   ├── earnings.py
│       │   ├── news.py
│       │   └── macro.py
│       │
│       ├── intelligence/
│       │   ├── event_detector.py
│       │   ├── change_detector.py
│       │   ├── earnings_delta.py
│       │   ├── price_reaction.py
│       │   ├── evidence_matrix.py
│       │   ├── cross_asset.py
│       │   ├── novelty.py
│       │   └── topic_score.py
│       │
│       ├── research/
│       │   ├── planner.py
│       │   ├── fact_builder.py
│       │   └── research_pack.py
│       │
│       ├── llm/
│       │   ├── client.py
│       │   ├── schemas.py
│       │   └── prompts.py
│       │
│       ├── writing/
│       │   ├── writer.py
│       │   ├── reviewer.py
│       │   ├── seo.py
│       │   └── markdown.py
│       │
│       ├── repository/
│       │   ├── assets.py
│       │   ├── events.py
│       │   ├── articles.py
│       │   └── sources.py
│       │
│       └── scheduler/
│           └── jobs.py
│
├── data/
│   ├── cache/
│   └── exports/
│
├── output/
│   ├── draft/
│   ├── ready/
│   ├── rejected/
│   └── published/
│
└── tests/
```

---

# 32. Main Pipeline

```text
START
  ↓
Market Scanner
  ↓
Event Detector
  ↓
Topic Generator
  ↓
Topic Scoring
  ↓
Duplicate Check
  ↓
Research Planner
  ↓
Data Collection
  ↓
Fact Normalization
  ↓
Research Pack
  ↓
LLM Writer
  ↓
Rule Validator
  ↓
LLM Fact Checker
  ↓
SEO Editor
  ↓
Markdown Renderer
  ↓
READY
```

---

# 33. Research Pack

LLM에게 인터넷 전체를 즉흥적으로 읽고 글을 쓰게 하지 않는다.

Writer에게는 먼저 구조화된 Research Pack을 전달한다.

예:

```json
{
  "topic": {},
  "asset": {},
  "current_market": {},
  "events": [],
  "financial_changes": {},
  "price_reaction": {},
  "positive_evidence": [],
  "negative_evidence": [],
  "unknowns": [],
  "macro_context": [],
  "related_assets": [],
  "previous_article_summary": "",
  "sources": []
}
```

Writer는 Research Pack 밖의 새로운 숫자 생성 금지.

---

# 34. Writer Rules

```text
1. 제공된 Fact 외의 숫자를 만들지 않는다.
2. 가격의 원인을 단정하지 않는다.
3. 미래 가격을 예측하지 않는다.
4. 매수/매도 표현을 사용하지 않는다.
5. 한 방향 주장만 하지 않는다.
6. 긍정/부정 근거가 있으면 둘 다 설명한다.
7. 최신 수치에는 기준 시각을 표기한다.
8. 실적 수치는 기간을 반드시 명시한다.
9. 전년 대비와 전분기 대비를 구분한다.
10. 사실/해석을 문장 구조상 구분한다.
```

---

# 35. Fact Checker

생성 글의 문장을 분해한다.

```text
Sentence
  ↓
contains factual claim?
  ↓ YES
matching Fact?
  ↓ NO
REJECT
```

검사 대상:

```text
가격
등락률
매출
EPS
날짜
공시 내용
경영진 발언
시가총액
금리
경제지표
토큰 공급
거래량
```

검증되지 않는 숫자가 발견되면 READY로 이동할 수 없다.

---

# 36. Hallucination Guard

정규식 + LLM 검사를 함께 사용한다.

예:

```regex
[-+]?\d+(\.\d+)?%
\$[\d,.]+
₩[\d,.]+
\d+억
\d+조
```

문장에 숫자가 있으면 Source Mapping 검사.

Article Fact Map:

```json
{
  "sentence_id": 13,
  "fact_ids": ["fact_1", "fact_4"]
}
```

---

# 37. Duplicate Detection

두 단계 사용.

## Exact/Keyword

```text
asset
event type
date
headline keywords
```

## Semantic

Embedding similarity.

```text
similarity >= 0.90 → SKIP
0.75 ~ 0.90 → UPDATE/FOLLOW_UP 검토
< 0.75 → NEW
```

Threshold는 Config.

---

# 38. WHAT_CHANGED 글 생성 규칙

가장 중요한 차별화 Article Type.

구조:

```markdown
# 제목

## 먼저 핵심만

## 지난번 상황

## 이번에 새로 나온 정보

## 숫자로 보면 무엇이 달라졌나

## 시장 반응

## 긍정적으로 볼 수 있는 데이터

## 조심해서 볼 데이터

## 앞으로 확인할 일정

## 정리
```

---

# 39. EARNINGS 글 생성 규칙

```markdown
# {기업} 실적, 숫자보다 중요한 변화 정리

## 핵심 요약

## 이번 실적

## 이전 분기와 비교

## 전년 같은 기간과 비교

## 마진/현금흐름 변화

## 회사의 다음 가이던스

## 주가 반응

## 시장이 앞으로 볼 포인트

## 참고자료
```

---

# 40. DAILY MARKET 글 생성 규칙

국장:

```text
KOSPI
KOSDAQ
USD/KRW
외국인/기관 수급 (데이터 확보 시)
주요 상승/하락 섹터
거래대금
주요 이벤트
```

미장:

```text
S&P500
NASDAQ
Dow
US10Y
USD
VIX (Provider 사용 가능 시)
주요 섹터
주요 기업 이벤트
```

Crypto:

```text
BTC
ETH
SOL
KRW 시세
USD 시세
주요 거래량 변화
주요 네트워크/ETF/규제 이벤트
```

---

# 41. 문체

목표:

```text
초보 투자자도 이해 가능
과장 없음
유튜브식 선동 없음
숫자 중심
짧은 문단
결론 단정 금지
```

금지 제목:

```text
무조건 오른다
지금 안 사면 늦는다
100배 코인
폭등 확정
인생 역전
```

권장:

```text
엔비디아 실적 이후 달라진 4가지
비트코인이 움직인 날, 함께 확인할 데이터
삼성전자 공시에서 실제로 바뀐 부분
```

---

# 42. Markdown Output

예:

```markdown
---
id: "article_xxx"
title: "엔비디아 실적 이후 달라진 4가지"
slug: "nvda-earnings-what-changed"
market: "US"
category: "미국주식"
article_type: "WHAT_CHANGED"
symbols:
  - "NVDA"
keywords:
  - "엔비디아"
  - "NVDA"
  - "미국주식"
generated_at: "2026-09-17T13:00:00+09:00"
data_as_of: "2026-09-17T12:30:00+09:00"
status: "READY"
confidence: 0.94
---

# 엔비디아 실적 이후 달라진 4가지

...

## 데이터 기준

- 가격 기준시각:
- 실적 기준기간:

## 참고자료

1. ...
2. ...
```

---

# 43. 파일 이름

```text
YYYY-MM-DD_{market}_{symbol}_{article-type}_{slug}.md
```

예:

```text
2026-09-17_us_nvda_what-changed_earnings.md
2026-09-17_crypto_btc_event_market-move.md
2026-09-17_kr_005930_disclosure_buyback.md
```

---

# 44. CLI

Typer 권장.

```bash
market-blog scan
```

시장 스캔.

```bash
market-blog topics
```

현재 글 후보 출력.

```bash
market-blog generate --count 5
```

상위 후보 5개 생성.

```bash
market-blog generate --market us --count 3
```

```bash
market-blog generate --market crypto --count 3
```

```bash
market-blog asset NVDA
```

Market DNA 확인.

```bash
market-blog article --symbol NVDA --type what_changed
```

수동 주제 작성.

```bash
market-blog review output/draft/xxx.md
```

```bash
market-blog daily
```

전체 Daily Pipeline.

---

# 45. 일일 동작

설정:

```yaml
daily:
  korea:
    count: 2
  us:
    count: 2
  crypto:
    count: 2

  max_total: 6
```

실행:

```text
07:00 한국 아침
    미국장 마감 요약 후보
    Crypto overnight 후보

16:30 한국 장 마감 이후
    국내 증시 후보

22:00
    미국장 프리뷰 후보
```

초기에는 Scheduler를 켜지 않고 CLI 수동 실행부터 시작한다.

---

# 46. Config 예

```yaml
markets:
  korea:
    enabled: true

  us:
    enabled: true

  crypto:
    enabled: true

article:
  language: ko
  minimum_sources: 2
  require_primary_source_for_financials: true
  max_articles_per_day: 6

duplicate:
  semantic_skip_threshold: 0.90
  update_threshold: 0.75

quality:
  minimum_confidence: 0.80
```

---

# 47. LLM 사용 전략

LLM 호출을 역할별로 나눈다.

## Call 1 — Topic Analyst

입력:

```text
Event candidates
Price changes
Recent articles
```

출력:

```json
[
  {
    "topic": "",
    "article_type": "",
    "reason": "",
    "score_hint": 0
  }
]
```

---

# 48. Call 2 — Research Planner

질문:

```text
이 글에 필요한 Fact는 무엇인가?
```

출력:

```json
{
  "required_data": [],
  "required_sources": [],
  "comparison_periods": []
}
```

---

# 49. Call 3 — Writer

Research Pack만 받는다.

인터넷 직접 탐색 권한은 주지 않는 것을 기본값으로 한다.

---

# 50. Call 4 — Reviewer

검사:

```text
팩트
과장 표현
중복
읽기 어려운 문장
근거 없는 인과
투자권유 표현
```

---

# 51. Call 5 — SEO Editor

수정 범위:

```text
제목
소제목
description
keywords
tags
```

팩트 수정 금지.

---

# 52. 비용 제어

LLM Token Budget 설정.

```yaml
llm:
  daily_token_budget: 500000

  topic:
    max_tokens: 5000

  research:
    max_tokens: 10000

  writer:
    max_tokens: 15000

  review:
    max_tokens: 8000
```

토큰이 많이 남는 날:

```bash
market-blog backlog --build 30
```

검색형 Evergreen 글 후보를 미리 생성한다.

---

# 53. Evergreen Queue

실시간 뉴스가 없을 때 작성.

예:

```text
PER이란?
FCF가 중요한 이유
영업이익과 순이익의 차이
미국주식 실적 발표 보는 법
DART 공시 읽는 법
10-K와 10-Q 차이
Bitcoin dominance
Token unlock
ETF 괴리율
미국 국채금리와 성장주의 관계
```

Evergreen은 별도 Queue로 관리한다.

---

# 54. Topic Balance

하루 6개 기준 예:

```text
국장      2
미장      2
코인      2
```

단 이벤트 강도가 낮으면 억지로 채우지 않는다.

예:

```text
국장 소재 없음
→ 0개 허용
```

"매일 반드시 N개"보다 품질 우선.

---

# 55. 콘텐츠 상태 Dashboard — V2

CLI 이후 간단한 웹 UI 가능.

```text
Today's Topics

[88] NVDA Earnings Change     READY
[85] BTC Market Move          REVIEW
[72] Samsung Disclosure       DRAFT
[48] Random small-cap news    SKIP
```

V1에서는 개발하지 않는다.

---

# 56. 이미지 전략 — V2

초기 글 본문은 이미지 없이도 동작하게 한다.

추후:

```text
가격 차트 자동 생성
실적 비교 차트
매출/마진 차트
Event Timeline
```

차트는 실제 데이터 기반으로 생성한다.

AI 이미지로 금융 차트를 만들지 않는다.

대표 이미지는 별도 생성 가능.

---

# 57. 차트 후보

```text
Price 1M
Price 3M
Price 1Y
Revenue Trend
Operating Margin Trend
EPS Trend
BTC dominance
Event timeline
```

Matplotlib/Plotly 등으로 생성 가능.

---

# 58. 뉴스 수집 정책

뉴스 전문을 저장하거나 재발행하지 않는다.

저장:

```text
제목
URL
발행처
시간
짧은 내부 요약
추출 Fact
```

블로그는 원문 복제가 아니라 여러 데이터와 출처를 기반으로 새로운 설명을 생성한다.

---

# 59. 재시도/캐시

외부 API 장애에 대비.

```text
HTTP retry
exponential backoff
timeout
cache
rate limit
```

동일 데이터는 TTL 이내 재호출하지 않는다.

예:

```text
quote: 30~60 sec
daily candle: 10 min
company profile: 7 days
historical financials: 1 day
```

TTL은 Provider Config.

---

# 60. Logging

Structured Log.

```json
{
  "job_id": "",
  "stage": "FACT_CHECK",
  "asset": "NVDA",
  "status": "FAILED",
  "reason": "UNSOURCED_NUMBER"
}
```

---

# 61. Error Policy

외부 데이터가 부족하면 글을 억지로 생성하지 않는다.

```text
NO_PRIMARY_SOURCE
STALE_PRICE
NOT_ENOUGH_SOURCES
FACT_CONFLICT
DUPLICATE_TOPIC
LOW_CONFIDENCE
```

이 경우 `rejected/`로 이동.

---

# 62. 데이터 충돌 처리

동일 수치가 서로 다른 경우:

```text
Primary source 우선
    ↓
timestamp 비교
    ↓
period/unit 확인
    ↓
그래도 충돌
    ↓
FACT_CONFLICT
```

Writer에게 전달하지 않는다.

---

# 63. Timezone

내부 저장:

```text
UTC
```

표시:

```text
Asia/Seoul
```

미국 시장 시간과 한국 시간을 혼동하지 않도록 모든 Event에 timezone을 명시한다.

---

# 64. 환경변수

`.env.example`

```env
OPENAI_API_KEY=

DART_API_KEY=

KIS_APP_KEY=
KIS_APP_SECRET=

FRED_API_KEY=

# Optional providers
CRYPTO_PROVIDER_API_KEY=
NEWS_PROVIDER_API_KEY=
```

실제 Key는 Git에 Commit 금지.

---

# 65. Python Dependencies

초기 후보:

```text
python >= 3.12
httpx
pydantic
pydantic-settings
typer
rich
sqlalchemy
alembic
pyyaml
tenacity
python-dateutil
beautifulsoup4
lxml
```

선택:

```text
pandas
numpy
matplotlib
sentence-transformers
```

Embedding은 외부 API를 사용해도 됨.

---

# 66. 코딩 규칙

```text
Provider API Response를 Domain Layer까지 전달하지 않는다.
모든 외부 응답은 DTO로 normalize.
LLM output은 반드시 Pydantic schema validation.
datetime은 timezone-aware.
Decimal이 필요한 금융 수치에 float 남용 금지.
```

---

# 67. 테스트

## Unit

```text
TopicScore
ChangeDetector
EarningsDelta
FreshnessScore
DuplicateDetector
MarkdownRenderer
```

## Integration

```text
DART
SEC
FRED
Upbit
KIS
```

Integration test는 API key가 없으면 skip.

---

# 68. 테스트 Fixture

외부 API 응답을 fixture로 저장한다.

```text
tests/fixtures/dart/
tests/fixtures/sec/
tests/fixtures/upbit/
```

CI가 실제 API에 의존하지 않게 한다.

---

# 69. V1 범위

반드시 구현:

```text
[ ] Python 프로젝트
[ ] SQLite
[ ] Asset/Event/Fact/Article
[ ] Provider Interface
[ ] DART
[ ] SEC
[ ] FRED
[ ] Upbit
[ ] 하나의 주가 Provider
[ ] Topic Discovery
[ ] Topic Score
[ ] Research Pack
[ ] Writer
[ ] Fact Checker
[ ] Duplicate Check
[ ] Markdown Export
[ ] CLI
```

---

# 70. V1에서 하지 않는 것

```text
자동매매
포트폴리오 주문
회원가입
웹 관리자 화면
네이버 자동 로그인
티스토리 자동 로그인
모바일 앱
복잡한 MSA
Redis
Kafka
Kubernetes
```

프로젝트가 커지는 것을 방지한다.

---

# 71. V1.5

```text
Earnings Delta
Price Reaction
WHAT_CHANGED
Evidence Matrix
Cross Asset
Narrative Memory
```

실질적인 차별화 완성 단계.

---

# 72. V2

```text
자동 차트
대표 이미지
네이버용 HTML
티스토리용 HTML
예약 발행 Adapter
간단 Dashboard
```

플랫폼 정책 및 공식 지원 방법을 먼저 확인한 뒤 발행 연동한다.

---

# 73. V3

블로그 성과 데이터 Feedback Loop.

```text
글 발행
 ↓
조회수
검색 유입
체류시간
CTR
 ↓
Article Performance
 ↓
Topic Engine
```

예:

```text
WHAT_CHANGED 콘텐츠의 검색 유입이 높음
→ 해당 유형 가중치 증가
```

---

# 74. 최종적으로 만들고 싶은 경험

사용자는 매일 다음 한 줄만 실행한다.

```bash
market-blog daily
```

출력:

```text
Market scan completed.

124 market events collected
18 topic candidates
7 duplicate topics removed
6 research packs completed
5 articles passed fact-check
1 article rejected

READY:

1. 미국주식 / NVDA / WHAT_CHANGED
2. 미국주식 / TSLA / EVENT
3. 국내주식 / 005930 / DISCLOSURE
4. Crypto / BTC / MARKET
5. Crypto / SOL / WHAT_CHANGED

output/ready/
```

사용자는 `ready` 폴더의 글만 확인한 뒤 블로그에 게시한다.

---

# 75. 프로젝트의 진짜 경쟁력

이 프로젝트의 경쟁력은 글 생성 프롬프트가 아니다.

시간이 지날수록 다음 데이터가 쌓이는 것이 핵심이다.

```text
Asset History
Event History
Financial History
Price Reaction History
Article History
Source Reliability
Topic Performance
```

따라서 6개월 후에는 단순 LLM으로 바로 만든 글과 달리,

```text
"지난 3개월간 이 종목에서 실제로 무엇이 바뀌었는지"
```

프로그램 스스로 설명할 수 있게 된다.

이 방향을 프로젝트의 가장 중요한 설계 원칙으로 유지한다.

---

# 76. Codex 구현 순서

Codex는 아래 순서를 반드시 지킨다.

## Step 1

프로젝트 Scaffold 생성.

완료 조건:

```text
CLI 실행 가능
Config 로드 가능
pytest 실행 가능
```

## Step 2

Domain Model + SQLite.

완료 조건:

```text
Asset/Event/Fact/Source/Article CRUD
Alembic migration
```

## Step 3

Provider Interface.

실제 Provider보다 먼저 Interface와 Fixture Provider를 만든다.

## Step 4

DART + SEC + Upbit + FRED Adapter.

## Step 5

Market Price Adapter.

KIS 또는 Configured provider.

## Step 6

Market Scanner + Event Detector.

## Step 7

Topic Score + Duplicate Detector.

## Step 8

Research Pack.

## Step 9

LLM Writer.

## Step 10

Fact Checker.

## Step 11

Markdown Export.

## Step 12

`market-blog daily`.

---

# 77. Codex 개발 원칙

Codex에게 다음 규칙을 전달한다.

```text
1. 한 번에 전체 프로젝트를 구현하지 않는다.
2. Step 단위로 구현한다.
3. 각 Step 후 테스트를 작성한다.
4. 테스트 통과 후 다음 Step으로 이동한다.
5. 외부 API가 없으면 Fixture로 테스트한다.
6. API Key를 코드에 작성하지 않는다.
7. 실제 거래 기능을 구현하지 않는다.
8. LLM 출력은 문자열 그대로 신뢰하지 않는다.
9. 금융 숫자는 source traceability를 유지한다.
10. 기존 설계를 임의로 대폭 변경하지 않는다.
```

---

# 78. MVP 성공 기준

아래 명령 한 번으로:

```bash
market-blog daily
```

다음이 가능해야 한다.

```text
1. 국장/미장/코인 데이터를 수집한다.
2. 주제 후보를 10개 이상 발견한다.
3. 중복 주제를 제거한다.
4. 콘텐츠 가치가 높은 후보를 선정한다.
5. 관련 데이터를 Research Pack으로 만든다.
6. 출처 기반 글을 작성한다.
7. 수치/팩트를 검증한다.
8. READY Markdown을 생성한다.
```

그리고 생성된 글 하나를 열었을 때:

```text
왜 이 주제가 선정되었는지
어떤 데이터가 바뀌었는지
어떤 출처를 썼는지
수치 기준 시간이 언제인지
```

추적 가능해야 한다.

---

# 79. 최우선 차별화 5개

개발 중 기능 우선순위를 잃지 않기 위해 다음 5개를 최우선으로 정의한다.

### 1. WHAT_CHANGED

단순 최신 뉴스가 아니라 "이전과 달라진 것".

### 2. EVENT → PRICE REACTION

사건과 실제 시장 반응을 같이 보여준다.

### 3. EVIDENCE MATRIX

긍정/부정/미확인 근거를 같이 관리한다.

### 4. NARRATIVE MEMORY

이전에 쓴 글과 이어지는 스토리.

### 5. SOURCE TRACEABILITY

모든 주요 수치와 사실이 출처까지 추적 가능.

이 5개가 구현되면 일반적인 AI 블로그 자동 생성기와 분명히 다른 프로젝트가 된다.

---

# 80. 최종 설계 문장

> Market Blog Generator는 뉴스를 요약하는 AI가 아니라,
> **국내주식·미국주식·암호화폐의 사건과 숫자의 변화를 기억하고,
> 이전 상태와 비교하고, 시장 반응과 연결한 뒤,
> 검증 가능한 출처를 기반으로 블로그 콘텐츠를 생성하는 Market Intelligence Writer**를 목표로 한다.


---

# 81. Editorial Commentary Layer — 사람처럼 읽히는 코멘트

단순히 사실을 나열하면 글이 지나치게 기계적이고 AI 생성물처럼 보일 수 있다.

따라서 본 프로젝트에는 별도의 `Editorial Commentary Layer`를 둔다.

목표:

```text
Fact
  ↓
Context
  ↓
Interpretation
  ↓
Editorial Comment
```

즉, 사실을 바꾸는 것이 아니라 **사실 사이에 사람이 읽고 생각한 듯한 맥락과 판단을 추가**한다.

중요 원칙:

```text
코멘트는 사실을 대체하지 않는다.
코멘트는 Research Pack에 존재하는 근거를 벗어나지 않는다.
코멘트와 사실 문장을 구조적으로 구분한다.
```

---

# 82. 코멘트 종류

## 82.1 한줄 코멘트

글 중간에 짧게 삽입한다.

예:

```text
여기서 눈에 띄는 건 매출 증가보다 마진 회복이다.
```

```text
숫자만 보면 나쁘지 않지만, 시장 기대치가 이미 높았다는 점은 같이 봐야 한다.
```

```text
이 정도 움직임이면 단순한 하루 변동으로 넘기기보다는 다음 거래일 흐름까지 확인할 필요가 있다.
```

---

## 82.2 왜 중요한가

단순 수치 뒤에 사람의 해석을 추가한다.

예:

```text
매출은 증가했다.

다만 이번 실적에서 더 중요하게 볼 부분은 매출 자체보다 영업이익률이다.
매출이 늘어도 비용이 더 빠르게 증가하면 실제 이익 개선으로 이어지지 않을 수 있기 때문이다.
```

---

## 82.3 내 관점에서 보면

블로그에 자연스러운 화자 느낌을 주기 위한 표현.

예:

```text
내 관점에서는 이번 발표에서 가장 먼저 볼 부분은 신규 계약보다 현금흐름이다.
```

단, 아래 표현은 금지한다.

```text
내가 이 주식을 들고 있는데
내가 어제 샀는데
내 경험상 무조건 오른다
나는 여기서 추가매수했다
```

실제 사용자 경험, 보유 여부, 매매 행동을 AI가 임의로 만들어서는 안 된다.

---

# 83. 대응 관점 코멘트

사용자가 원하는 "그래서 어떻게 봐야 하지?"에 가까운 섹션.

매수/매도 지시 대신 다음 구조를 사용한다.

```text
지금 확인할 것
다음에 체크할 것
상황별로 볼 포인트
```

예:

```text
지금 시점에서는 가격 자체보다 다음 실적 가이던스가 유지되는지 확인하는 편이 중요하다.

다음 분기에도 마진이 유지되면 이번 개선이 일회성이 아닌지 판단하는 데 도움이 된다.
반대로 매출은 늘었는데 마진이 다시 꺾인다면 비용 구조를 다시 봐야 한다.
```

---

# 84. Scenario Commentary

한 방향으로 단정하지 않고 경우를 나눈다.

예:

```text
### 이렇게 흘러가면 긍정적

- 매출 성장 유지
- 마진 개선 지속
- 가이던스 유지 또는 상향

### 반대로 확인할 부분

- FCF 감소 지속
- CapEx 급증
- 주요 고객 의존도 상승
```

이 방식은 글을 단순한 뉴스 요약보다 실제 투자자가 읽을 만한 콘텐츠로 만든다.

---

# 85. Commentary Generation Input

`Commentary Engine`은 원문 뉴스 전체를 직접 받지 않는다.

입력:

```json
{
  "facts": [],
  "changes": [],
  "positive_evidence": [],
  "negative_evidence": [],
  "unknowns": [],
  "price_reaction": {},
  "previous_context": {},
  "future_events": []
}
```

출력:

```json
{
  "comments": [
    {
      "type": "KEY_POINT",
      "position": "after_financials",
      "text": "",
      "confidence": 0.91,
      "fact_ids": []
    }
  ]
}
```

---

# 86. Commentary Type

```text
KEY_POINT
WHY_IT_MATTERS
CAUTION
CONTRAST
WHAT_TO_WATCH
SCENARIO
ONE_LINE_TAKE
```

---

# 87. 코멘트 삽입 규칙

코멘트를 너무 많이 넣으면 오히려 AI 냄새가 강해진다.

기본 설정:

```yaml
commentary:
  enabled: true

  density:
    min: 2
    max: 5

  allowed_types:
    - KEY_POINT
    - WHY_IT_MATTERS
    - CAUTION
    - WHAT_TO_WATCH
    - ONE_LINE_TAKE
```

글 길이에 따라 2~5회 정도만 사용한다.

매 문단마다 코멘트를 넣지 않는다.

---

# 88. 자연스러운 위치

좋은 위치:

```text
실적 숫자 설명 직후
주가 반응 설명 직후
긍정/부정 데이터 사이
향후 일정 직전
마지막 총평
```

나쁜 위치:

```text
문단마다
모든 숫자 뒤
같은 표현 반복
모든 글에서 동일 위치
```

---

# 89. Human Voice Variation

매번 동일한 AI 문투를 피하기 위해 문장 패턴을 순환한다.

예:

```text
여기서 중요한 건...
개인적으로 눈에 들어오는 부분은...
숫자만 보면...
조금 더 길게 보면...
이 부분은 그냥 넘기기 어렵다.
반대로 생각해 보면...
아직 판단하기 이른 부분도 있다.
이건 다음 분기까지 확인할 필요가 있다.
```

단:

```text
같은 글에서 동일 표현 반복 금지
모든 글의 결론 형식 통일 금지
과도한 감탄사 금지
인터넷 커뮤니티식 과장 표현 금지
```

---

# 90. 스타일 강도

Config:

```yaml
writing:
  commentary_style: balanced

  styles:
    conservative:
      opinion_strength: 0.25
      casualness: 0.15

    balanced:
      opinion_strength: 0.45
      casualness: 0.35

    conversational:
      opinion_strength: 0.60
      casualness: 0.55
```

기본은:

```text
balanced
```

---

# 91. 총평 생성기

각 글의 마지막에는 기계적인 "결론" 대신 `총평`을 생성할 수 있다.

예:

```markdown
## 총평

이번 실적만 보면 성장 흐름 자체가 꺾였다고 보기는 어렵다.

다만 주가가 이미 높은 기대를 반영하고 있었다면 좋은 숫자만으로는 추가 상승 재료가 부족할 수도 있다.
결국 다음 분기에서는 매출 성장보다 마진과 가이던스 유지 여부를 같이 볼 필요가 있다.

개인적으로는 이번 숫자 하나만 놓고 판단하기보다,
다음 실적에서 이번 변화가 이어지는지를 확인하는 쪽이 더 중요해 보인다.
```

총평은 반드시 다음 요소 중 2개 이상을 사용한다.

```text
가장 중요한 변화
긍정 요소
주의 요소
다음 확인 일정
아직 모르는 부분
```

---

# 92. "어떻게 대응하지?" 섹션

투자 추천이 아니라 **관찰 전략**으로 작성한다.

예:

```markdown
## 그래서 지금 뭘 보면 될까?

당장 가격만 보기보다 다음 세 가지를 확인하는 편이 낫다.

1. 다음 분기 가이던스가 유지되는지
2. 영업이익률 개선이 이어지는지
3. 실적 발표 후 거래량이 정상화되는지

세 가지가 같이 유지된다면 이번 변화가 단기 이벤트인지,
조금 더 구조적인 변화인지 판단하기 쉬워진다.
```

금지:

```text
지금 매수
지금 매도
몇 % 비중 투자
손절가
목표가
레버리지 추천
```

---

# 93. Commentary Confidence

코멘트에도 Confidence를 둔다.

```text
0.90 이상
→ 비교적 명확한 데이터 기반 코멘트

0.70 ~ 0.90
→ 가능성 표현

0.50 ~ 0.70
→ "확인이 필요하다"

0.50 미만
→ 출력하지 않음
```

표현 예:

```text
HIGH:
"가장 눈에 띄는 변화는 마진 개선이다."

MEDIUM:
"현재 데이터만 보면 마진 개선이 시장의 관심 포인트일 가능성이 있다."

LOW:
출력하지 않는다.
```

---

# 94. Commentary Fact Guard

사람처럼 쓰더라도 새로운 사실을 만들어서는 안 된다.

모든 코멘트는:

```text
1개 이상의 fact_id
또는
1개 이상의 evidence_id
```

를 참조해야 한다.

예:

```json
{
  "text": "이번 실적에서 매출보다 마진 개선이 더 눈에 띈다.",
  "fact_ids": [
    "fact_revenue_yoy",
    "fact_margin_qoq"
  ]
}
```

---

# 95. Commentary Reviewer

Reviewer는 별도로 다음을 검사한다.

```text
실제 투자 경험을 꾸며냈는가?
보유 사실을 꾸며냈는가?
감정 표현이 지나친가?
매수/매도 지시가 되었는가?
근거 없는 확신 표현인가?
Research Pack 밖의 사실을 추가했는가?
```

하나라도 걸리면 코멘트만 재생성한다.

본문 전체를 다시 생성하지 않는다.

---

# 96. 글 작성 Pipeline 변경

기존:

```text
Research Pack
   ↓
Writer
   ↓
Fact Checker
   ↓
SEO
```

변경:

```text
Research Pack
   ↓
Core Writer
   ↓
Commentary Engine
   ↓
Commentary Merge
   ↓
Fact Checker
   ↓
Commentary Reviewer
   ↓
SEO Editor
```

---

# 97. Article Output Example

```markdown
## 이번 실적에서 달라진 점

매출은 전년 대비 증가했고 영업이익률도 이전 분기보다 개선됐다.

> 코멘트
>
> 숫자만 놓고 보면 매출 성장도 중요하지만,
> 이번에는 마진 개선 폭이 더 눈에 들어온다.
> 매출 증가가 실제 이익 개선으로 연결되고 있는지 볼 수 있기 때문이다.

...

## 주가 반응

실적 발표 이후 주가는 ...

> 코멘트
>
> 실적 숫자가 좋았다고 해서 주가가 항상 같은 방향으로 움직이는 건 아니다.
> 이미 기대가 얼마나 반영돼 있었는지도 같이 봐야 한다.

...

## 총평

이번 발표에서 가장 긍정적인 부분은 ...

반대로 ...

개인적으로는 다음 실적에서 ...
```

실제 Markdown Renderer에서는 `> 코멘트` 표현 사용 여부를 Config로 결정한다.

---

# 98. 블로그 공개 스타일

세 가지 출력 스타일을 제공한다.

## Style A — 코멘트 표시

```text
💬 한줄 코멘트
```

장점:

```text
사실과 의견 구분 명확
```

---

## Style B — 자연스럽게 본문에 통합

예:

```text
매출은 증가했다.

그런데 이번 숫자에서 개인적으로 더 눈에 들어오는 건 마진이다.
```

장점:

```text
가장 자연스러운 블로그 문체
```

추천 기본값:

```text
Style B
```

---

## Style C — 박스형

HTML 변환 시:

```text
[Editor Note]
```

형태.

티스토리 등에 향후 적용.

---

# 99. Persona Profile

문체를 일관되게 유지하기 위한 Persona Config를 둔다.

```yaml
persona:
  name: "default_market_editor"

  tone:
    casualness: 0.35
    assertiveness: 0.45
    technical_depth: 0.60

  preferences:
    prefer_numbers: true
    explain_jargon: true
    avoid_hype: true
    use_short_paragraphs: true

  phrases:
    allowed:
      - "여기서 중요한 건"
      - "조금 더 보면"
      - "반대로"
      - "개인적으로 눈에 들어오는 부분은"
      - "아직 확인할 부분도 있다"
```

Persona는 "실제 사람의 신상"을 만들기 위한 것이 아니다.

역할은 오직 문체와 분석 습관을 일정하게 유지하는 것이다.

---

# 100. 사용자 직접 코멘트 Override

향후 사용자가 직접 자신의 생각을 입력할 수도 있다.

예:

```yaml
user_notes:
  NVDA:
    - "나는 마진보다 데이터센터 매출 추이를 더 중요하게 보고 싶음"

  SOL:
    - "ETF보다 실제 네트워크 사용량 변화 중심으로 보고 싶음"
```

이 경우 LLM은 사용자의 관점을 글의 `Editorial Commentary`에 반영할 수 있다.

단:

```text
사용자가 입력하지 않은 투자 경험을 임의로 만들지 않는다.
```

---

# 101. 최종 방향

최종 글은 다음 3개 층으로 구성된다.

```text
FACT
    ↓
CONTEXT
    ↓
EDITORIAL COMMENT
```

따라서 독자가 읽었을 때:

```text
"뉴스를 AI가 정리한 글"
```

보다

```text
"자료를 찾아보고 중요한 부분에 자기 해석을 붙인 블로그 글"
```

에 가까운 느낌을 목표로 한다.

다만 자연스러운 문체를 위해 사실이 아닌 개인 경험이나 매매 이력을 만들어서는 안 된다.

이 `Editorial Commentary Layer`를 Market DNA Engine 다음으로 중요한 콘텐츠 차별화 기능으로 취급한다.

---

# 102. 수익화/플랫폼 운영 반영

운영 모델을 다음처럼 확정한다.

```text
시장 데이터/공시/뉴스 수집
→ 주제 선정
→ Research Pack
→ 본문 + Editorial Commentary
→ Fact Check
→ 이미지/차트 생성
→ Tistory/Naver 전용 발행팩 생성
→ 사람 최종 검수/게시
→ 성과/수익 기록
→ 다음 Topic Score에 반영
```

공식 글쓰기 API가 없는 플랫폼에 대해 Selenium/Playwright 기반 무인 대량발행을 핵심 기능으로 두지 않는다.

기본 원칙:

```text
프로그램 = 발행 직전까지 95% 준비
사용자 = 최종 확인 + 에디터 업로드 + 발행
```

---

# 103. Platform Export Layer

하나의 검증된 Research Pack에서 플랫폼별 별도 결과물을 생성한다.

```text
Core Article
   ├─ Tistory Adapter
   └─ Naver Adapter
```

같은 글을 그대로 복사하지 않는다.

## Tistory

성격:

```text
검색형
정보밀도 높음
H2/H3 구조
표/차트 적극 사용
공식 출처 표시
```

출력:

```text
output/tistory/{article}/
├── post.md
├── post.html
├── title.txt
├── description.txt
├── tags.txt
├── publishing-checklist.md
├── image_manifest.json
└── images/
```

## Naver

성격:

```text
모바일 가독성
짧은 문단
대화형 문체
중간 이미지 적극 배치
사용자 코멘트 자연스럽게 통합
```

출력:

```text
output/naver/{article}/
├── post.md
├── post.txt
├── title.txt
├── tags.txt
├── publishing-guide.md
├── image_manifest.json
└── images/
```

---

# 104. Visual Content Engine

이미지를 단순 장식물이 아니라 콘텐츠 구성 요소로 취급한다.

이미지 유형:

```text
DATA_CHART
INFOGRAPHIC
THUMBNAIL
SECTION_VISUAL
SUMMARY_CARD
```

중요 원칙:

```text
실제 금융 숫자 → 검증 데이터로 직접 렌더링
개념/분위기 이미지 → AI 이미지 생성 가능
```

AI 이미지 생성 모델에게 실제 주가 차트, 실적 수치, 공시 화면을 임의로 만들게 하지 않는다.

---

# 105. DATA_CHART

다음 이미지는 실제 데이터로 생성한다.

```text
가격 1M / 3M / 1Y
거래량
매출 추이
영업이익률
EPS
현금흐름
USD/KRW
미국 국채금리
BTC/ETH 가격
```

Pipeline:

```text
Fact Store
→ Chart Data Validator
→ Chart Builder
→ PNG/WebP
→ Image Manifest
```

모든 차트에는 가능하면 다음을 포함한다.

```text
기준 기간
단위
data_as_of
source
```

추천 구현:

```text
pandas
matplotlib 또는 plotly
```

---

# 106. INFOGRAPHIC

핵심 숫자를 블로그용 카드로 자동 생성한다.

예:

```text
이번 실적 핵심

매출 성장률
영업이익률 변화
EPS 변화
가이던스 방향
```

숫자는 Fact Store에서 가져온다.

구현 후보:

```text
HTML/CSS Template → 이미지 렌더링
또는
Pillow 기반 Template
```

숫자와 글자를 AI 이미지 모델에 직접 맡기지 않는다.

---

# 107. AI THUMBNAIL / SECTION VISUAL

AI 이미지 생성은 다음 용도로 사용한다.

```text
대표 썸네일
반도체/AI 산업 분위기
금리와 시장 관계를 설명하는 개념 이미지
Bitcoin/Blockchain 개념 이미지
ETF 자금 흐름 개념 이미지
섹션 구분용 Editorial Illustration
```

금지:

```text
가짜 증권사 화면
가짜 Bloomberg/거래소 캡처
AI가 임의로 만든 실제 주가 숫자
존재하지 않는 공시
가짜 경영진 발언
실제 차트처럼 보이는 허구 데이터
```

기본 Visual Style:

```yaml
visual:
  thumbnail:
    style: clean_editorial_finance
    aspect_ratio: "16:9"
    text_inside_ai_image: false

  section_visual:
    style: clean_explanatory_editorial

  charts:
    show_source: true
    show_data_as_of: true
```

제목/숫자 텍스트는 AI 이미지 안에 직접 생성하지 않고 후처리한다.

---

# 108. Image Planner

Writer와 별개로 `Image Planner`를 둔다.

입력:

```json
{
  "article_type": "WHAT_CHANGED",
  "platform": "tistory",
  "sections": [],
  "facts": [],
  "available_charts": []
}
```

출력 예:

```json
{
  "images": [
    {
      "type": "THUMBNAIL",
      "position": "TOP"
    },
    {
      "type": "DATA_CHART",
      "position": "AFTER_PRICE_REACTION",
      "chart": "PRICE_1M"
    },
    {
      "type": "INFOGRAPHIC",
      "position": "AFTER_EARNINGS",
      "template": "KEY_NUMBERS"
    }
  ]
}
```

Writer가 매번 임의로 이미지 수를 늘리는 것을 막는다.

---

# 109. Image Density

기본 권장:

```text
짧은 글:
1~2장

일반 글:
2~4장

Deep Dive:
3~6장
```

대표적인 일반 글:

```text
제목

[대표 이미지]

도입

실적/공시 변화

[핵심 숫자 카드]

가격 반응

[실제 가격 차트]

Editorial Commentary

앞으로 확인할 것

[Summary Card - 선택]
```

이미지를 억지로 채우지 않는다.

---

# 110. Image Manifest

각 발행팩에 `image_manifest.json`을 생성한다.

```json
{
  "article_id": "article_xxx",
  "images": [
    {
      "file": "00_thumbnail.png",
      "type": "THUMBNAIL",
      "insert_after": "TITLE",
      "alt": "AI 반도체 산업을 표현한 대표 이미지"
    },
    {
      "file": "01_price_chart.png",
      "type": "DATA_CHART",
      "insert_after": "PRICE_REACTION",
      "alt": "최근 1개월 주가 흐름",
      "fact_ids": []
    }
  ]
}
```

추가 저장:

```text
생성 Prompt
생성 시각
사용 모델
원본 데이터 Fact ID
플랫폼별 크기
```

Alt Text도 자동 생성한다.

---

# 111. Performance / Revenue Feedback Engine

수익화를 실제로 검증하려면 발행 이후 데이터를 저장한다.

```python
ArticlePerformance:
    article_id
    platform
    published_at

    views
    search_views
    avg_read_time

    ad_impressions
    ad_clicks
    revenue
    rpm
    ctr

    measured_at
```

플랫폼 또는 광고 서비스에서 얻을 수 없는 값은 임의 추정하지 않는다.

---

# 112. Historical Performance Feedback

콘텐츠 성과를 이후 Topic Discovery에 반영한다.

```text
Published Article
→ 조회/검색/수익 데이터
→ Article Type별 성과
→ Keyword별 성과
→ Asset별 성과
→ HistoricalPerformance
→ Topic Score 보정
```

예:

```text
WHAT_CHANGED:
검색 유입이 장기간 유지

DAILY_MARKET:
발행 당일 유입은 높지만 수명 짧음

EARNINGS:
평균 체류시간 높음
```

그러면 프로그램이 단순히 뉴스가 많은 종목이 아니라 우리 블로그에서 실제 성과가 좋았던 형태의 콘텐츠를 우선 후보로 올릴 수 있다.

이 점수는 투자 점수가 아니라 오직 콘텐츠 성과 점수다.

---

# 113. 최종 Daily Pipeline

```text
Market Scan
   ↓
Event Detector
   ↓
Topic Discovery / Topic Score
   ↓
Narrative Memory / Duplicate Check
   ↓
Research Pack
   ↓
Core Writer
   ↓
Editorial Commentary
   ↓
Fact Checker
   ↓
Image Planner
   ├─ Actual Data Chart
   ├─ Infographic
   └─ AI Visual
   ↓
Tistory Adapter
   ↓
Naver Adapter
   ↓
Publishing Pack
   ↓
Human Review
   ↓
Publish
   ↓
Performance / Revenue Feedback
```

---

# 114. Phase 우선순위 수정

## V1

```text
데이터 수집
Topic Discovery
Research Pack
Writer
Editorial Commentary
Fact Check
Markdown
Tistory/Naver Text Export
```

## V1.5

```text
실제 데이터 Chart Generator
Infographic Generator
Image Planner
AI Thumbnail / Section Visual
Image Manifest
플랫폼별 이미지 배치
```

## V2

```text
Performance / Revenue 데이터
Historical Feedback
Dashboard
```

자동 게시 기능은 공식적으로 안정적이고 허용된 인터페이스가 확보되는 경우에만 별도 Phase로 검토한다.

---

# 115. Publishing Checklist

각 글마다 아래 파일을 자동 생성한다.

```markdown
# Publishing Checklist

- [ ] 제목 확인
- [ ] 데이터 기준 시각 확인
- [ ] 가격/실적 숫자 확인
- [ ] 출처 확인
- [ ] Editorial Commentary 확인
- [ ] 과도한 확신/투자 권유 표현 확인
- [ ] 대표 이미지 확인
- [ ] 차트 숫자/단위 확인
- [ ] 이미지 순서 확인
- [ ] Alt Text 확인
- [ ] 태그 확인
- [ ] 게시
```

---

# 116. Visual 기능의 핵심 원칙

최종적으로 이미지 생성의 목적은 `AI 티를 감추기 위한 장식`이 아니다.

목표는 다음이다.

```text
긴 글의 가독성 개선
숫자를 한눈에 이해
핵심 변화 시각화
블로그 전체 Visual Identity 통일
공유 가능한 콘텐츠 생성
```

따라서:

```text
실제 데이터가 있다 → 차트/Infographic
개념을 설명한다 → Section Visual
대표성이 필요하다 → AI Thumbnail
```

이라는 규칙을 유지한다.

---

# 117. Cross-Platform Publishing Safety

네이버와 티스토리에 같은 주제를 동시에 발행할 수 있도록 지원하되,
두 플랫폼에 동일 본문을 그대로 복제하는 구조는 사용하지 않는다.

핵심 원칙:

```text
동일 Topic       허용
동일 Fact        허용
동일 숫자        허용
동일 출처        허용

동일 제목        지양
동일 도입부      금지
동일 본문        금지
동일 문단 순서   지양
동일 총평        지양
동일 이미지 배열 지양
```

중요:

```text
FACT는 바꾸지 않는다.
NARRATIVE만 플랫폼별로 다르게 만든다.
```

```text
Research Pack
    ↓
Verified Facts
    ↓
┌──────────────────────┐
│                      │
Naver Writer        Tistory Writer
│                      │
NAVER_POST.md       TISTORY_POST.md
```

# 118. 플랫폼별 Markdown을 최종 산출물로 고정

각 Article은 반드시 플랫폼별 Markdown 두 개를 생성할 수 있어야 한다.

```text
output/ready/{article_id}/
│
├── research/
│   ├── research_pack.json
│   ├── facts.json
│   └── sources.json
│
├── naver/
│   ├── NAVER_POST.md
│   ├── title.txt
│   ├── tags.txt
│   ├── publishing-checklist.md
│   └── images/
│
└── tistory/
    ├── TISTORY_POST.md
    ├── title.txt
    ├── description.txt
    ├── tags.txt
    ├── publishing-checklist.md
    └── images/
```

최종 핵심 산출물:

```text
NAVER_POST.md
TISTORY_POST.md
```

# 119. NAVER_POST.md 규격

네이버용 Markdown은 모바일 가독성과 자연스러운 블로그 문체를 우선한다.

```markdown
---
platform: "naver"
article_id: "article_xxx"
title: "엔비디아 실적, 이번에는 매출보다 이 숫자가 더 눈에 들어옵니다"
category: "미국주식"
symbols:
  - "NVDA"
generated_at: "2026-09-21T10:00:00+09:00"
data_as_of: "2026-09-21T09:30:00+09:00"
status: "READY"
---

# 엔비디아 실적, 이번에는 매출보다 이 숫자가 더 눈에 들어옵니다

이번 실적을 쭉 보고 있는데,
단순히 매출이 늘었다는 것보다 조금 더 눈에 들어오는 부분이 있었습니다.

[IMAGE: 00_thumbnail.png]

## 먼저 핵심만 보면

...

## 이번에 달라진 부분

...

[IMAGE: 01_key_numbers.png]

개인적으로는 여기서 매출보다 마진 쪽을 같이 보는 게 더 중요해 보입니다.

...

## 주가는 어떻게 반응했을까

[IMAGE: 02_price_chart.png]

...

## 그래서 지금 뭘 보면 될까?

...

## 총평

...

## 참고자료

- ...
```

# 120. 네이버용 Writer 규칙

```text
짧은 문단
모바일 기준
한 문단 1~3문장 권장
초반 3문단 안에 핵심 제시
중간중간 Editorial Commentary
이미지 사이 간격 충분히 확보
전문용어는 짧게 설명
```

문체:

```text
정보형 60%
대화형 40%
```

금지:

```text
제가 직접 매수했습니다
제가 보유 중입니다
제 경험상 무조건 갑니다
100% 오릅니다
지금 사야 합니다
```

사용자가 직접 입력한 경험이 없는 한 실제 경험을 생성하지 않는다.

# 121. 네이버 검색 안전 규칙

네이버용 글 생성 시 아래 항목을 검사한다.

```text
NEWS_REWRITE_RISK
MACHINE_GENERATED_STYLE
KEYWORD_STUFFING
DUPLICATE_CONTENT
LOW_VALUE_CONTENT
FAKE_EXPERIENCE
EXCESSIVE_EXTERNAL_LINKS
MASS_PUBLISH_PATTERN
```

하나의 기사 내용을 대부분 재작성한 글은 생성하지 않는다.

최소 구성:

```text
공식자료 또는 Primary Source
+
시장 데이터
+
이전 상태 비교
+
자체 생성 차트 또는 비교표
+
Editorial Commentary
```

뉴스는 Research Source 중 하나일 뿐이다.

# 122. 네이버 키워드 반복 방지

SEO 목적으로 같은 키워드를 기계적으로 반복하지 않는다.

```text
자연스러운 문맥 > 키워드 빈도
```

Keyword Density는 경고용으로만 사용하고 특정 비율을 맞추기 위한 삽입은 하지 않는다.

# 123. 네이버 Human Review Gate

```text
DRAFT
→ SAFETY_REVIEW
→ HUMAN_REVIEW_REQUIRED
→ READY
```

`HUMAN_REVIEW_REQUIRED`를 자동으로 생략하지 않는다.

검수 항목:

```text
기계적인 말투가 심하지 않은가
뉴스 복붙처럼 보이지 않는가
가짜 경험이 없는가
키워드 반복이 없는가
광고 유도성 문장이 없는가
과도한 투자 권유가 없는가
이미지가 실제 내용과 맞는가
```

# 124. TISTORY_POST.md 규격

티스토리용 Markdown은 검색형/분석형 구조를 우선한다.

```markdown
---
platform: "tistory"
article_id: "article_xxx"
title: "엔비디아 실적 이후 달라진 4가지"
description: "엔비디아 최근 실적을 이전 분기와 비교하고, 마진·가이던스·주가 반응을 정리합니다."
category: "미국주식"
symbols:
  - "NVDA"
keywords:
  - "엔비디아 실적"
  - "NVDA"
  - "미국주식"
generated_at: "2026-09-21T10:00:00+09:00"
data_as_of: "2026-09-21T09:30:00+09:00"
status: "READY"
---

# 엔비디아 실적 이후 달라진 4가지

[IMAGE: 00_thumbnail.png]

## 핵심 요약

...

## 지난 분기와 비교하면 무엇이 달라졌나

...

[IMAGE: 01_earnings_chart.png]

## 숫자로 보는 핵심 변화

| 항목 | 이전 | 현재 | 변화 |
|---|---:|---:|---:|
| ... | ... | ... | ... |

## 발표 이후 주가 반응

[IMAGE: 02_price_chart.png]

...

## 긍정적으로 볼 수 있는 데이터

...

## 반대로 확인할 부분

...

## 앞으로 확인할 일정

...

## 총평

...

## 참고자료

1. ...
2. ...
```

# 125. 티스토리용 Writer 규칙

```text
검색형 제목
명확한 H2/H3
표 적극 사용
차트 적극 사용
검색 의도에 빠르게 답변
문단은 네이버보다 조금 길어도 허용
출처 섹션 명확히 유지
```

문체:

```text
분석형 70%
대화형 30%
```

# 126. 티스토리 검색/광고 품질 규칙

다음 위험을 검사한다.

```text
SCALED_CONTENT_RISK
THIN_CONTENT
DUPLICATE_CONTENT
SOURCE_COPYING
NO_ADDED_VALUE
KEYWORD_STUFFING
```

최소 가치 추가 조건은 다음 중 3개 이상을 충족하는 것이다.

```text
WHAT_CHANGED
Earnings Delta
Price Reaction
Evidence Matrix
Original Chart
Original Infographic
Cross Asset Context
Editorial Commentary
Future Checkpoints
```

조건 부족 시 `READY` 처리하지 않는다.

# 127. Cross-Platform Similarity Guard

네이버용과 티스토리용 MD를 생성한 뒤 두 파일을 비교한다.

비교 대상:

```text
제목
도입부
소제목
문단 순서
본문
총평
Editorial Commentary
이미지 배치
```

```python
CrossPlatformSimilarity:
    title_similarity
    intro_similarity
    body_similarity
    structure_similarity
    conclusion_similarity
```

처리:

```text
너무 유사함
→ 한쪽 Platform Adapter 재작성

사실 숫자만 동일
→ 정상
```

유사도를 낮추기 위해 사실을 변경하지 않는다.

# 128. 플랫폼별 Narrative Strategy

같은 Research Pack이라도 중심 질문을 다르게 잡는다.

Naver 예:

```text
이번 실적에서 개인적으로 제일 눈에 들어온 건 뭘까?
```

Tistory 예:

```text
지난 분기와 비교하면 실제로 어떤 데이터가 바뀌었나?
```

또는:

```text
Naver:
오늘 주가가 움직였는데, 지금 확인할 건 뭘까?

Tistory:
이벤트 발생 전후 1일·3일·5일 수익률은 어떻게 달라졌나?
```

# 129. 플랫폼별 이미지 구성 분리

같은 이미지 자산을 일부 재사용할 수 있지만 배치와 선택은 다르게 할 수 있다.

```text
NAVER
Thumbnail
→ Key Numbers Card
→ Price Chart
→ Summary Card
```

```text
TISTORY
Thumbnail
→ Earnings Comparison Chart
→ Price Chart
→ Data Table
```

대표 이미지는 동일 주제라도 별도 Variant 생성 가능.

# 130. Publishing Velocity Guard

프로그램은 생성량과 발행 준비량을 분리한다.

```yaml
generation:
  max_articles_per_day: 20

publishing:
  naver:
    max_ready_per_day: 3

  tistory:
    max_ready_per_day: 3
```

이 수치는 플랫폼의 공식 안전 기준이 아니라 사용자의 품질 관리용 설정값이다.
프로그램이 특정 숫자 이하이면 정책상 안전하다고 판단해서는 안 된다.

# 131. AdPost Safety Guard

네이버용 발행팩 생성 시 다음 표현을 자동 검사한다.

```text
광고 한번 눌러주세요
광고 클릭 부탁드립니다
아래 광고 확인해주세요
광고 수익에 도움됩니다
```

광고 클릭을 유도하는 문장은 자동 Reject.

다음 기능은 개발하지 않는다.

```text
광고 자동 클릭
자기 광고 반복 클릭
클릭 테스트 자동화
지인 클릭 유도 자동 메시지
트래픽 봇
```

# 132. 사용자 경험 위조 방지

네이버/티스토리 공통.

Writer는 다음 표현을 임의 생성하지 않는다.

```text
제가 직접 샀습니다
실제로 사용해보니
제가 몇 년 동안 투자하면서
저도 손절했습니다
제 계좌에서는
직접 방문해보니
```

사용자가 `user_notes`로 실제 경험을 제공한 경우에만 해당 경험을 사용할 수 있다.

```text
AI는 분석 관점은 만들 수 있다.
AI는 사용자 경험은 만들 수 없다.
```

# 133. News Rewriting Prohibition

금지 Pipeline:

```text
뉴스 1건
→ 요약
→ 말투 변경
→ 블로그 게시
```

허용 Pipeline:

```text
이벤트 감지
→ 뉴스 + 공식자료 + 시장데이터 수집
→ Fact 추출
→ 과거 데이터 비교
→ 자체 분석
→ 차트
→ Commentary
→ 새로운 Article
```

# 134. 플랫폼별 Markdown Export CLI

```bash
market-blog export article_123 --platform naver
```

출력:

```text
NAVER_POST.md
```

```bash
market-blog export article_123 --platform tistory
```

출력:

```text
TISTORY_POST.md
```

두 플랫폼 동시:

```bash
market-blog export article_123 --platform all
```

출력:

```text
naver/NAVER_POST.md
tistory/TISTORY_POST.md
```

# 135. Daily 실행 결과 예

```text
$ market-blog daily

Market scan completed.

Topic Candidates: 18
Selected: 6
Research Packs: 6
Fact Check Passed: 5

Platform Export:

Article: NVDA earnings change
  Naver    READY
  Tistory  READY
  Cross-platform similarity: PASS

Article: BTC ETF update
  Naver    HUMAN_REVIEW_REQUIRED
  Tistory  READY

Article: Samsung disclosure
  Naver    READY
  Tistory  READY

Output:
output/ready/
```

# 136. 최종 프로젝트 Output 정의

프로그램의 최종 목적은 `article.md` 하나가 아니다.

```text
검증된 Market Research Pack
             ↓
       Platform Writing
        ┌────┴────┐
        │         │
NAVER_POST.md   TISTORY_POST.md
        │         │
Images Pack    Images Pack
        │         │
Checklist      Checklist
```

사용자는 하나의 시장 이슈를 선택하면 프로그램이 **네이버에 바로 붙여넣을 수 있는 MD**와 **티스토리에 바로 붙여넣을 수 있는 MD**를 각각 생성하도록 운영한다.

