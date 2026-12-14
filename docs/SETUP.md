# 운영 준비

키를 넣기 전에 무엇이 막혀 있는지 확인한다:

```bash
market-blog doctor
```

---

## 키 없이도 되는 것

- **Upbit** (코인 시세 KRW) — 인증이 필요 없다. 이미 동작한다.
- **CoinGecko** (코인 USD 시세 / 도미넌스 / 전체 시총) — 무료 플랜은 키가 없어도 된다.
  분당 5~15회 한도가 있어 `rate_limit_per_minute: 8` 로 묶어 뒀다.
- `market-blog scan --fixtures` — 저장된 응답으로 파이프라인 전체를 돌려볼 수 있다.
- `market-blog generate --dry-run` — 무엇을 쓸지만 확인 (LLM 호출 없음).

---

## 1. Anthropic API — 필수

**이게 없으면 글이 생성되지 않는다.**

1. https://console.anthropic.com → 로그인
2. **Settings → API Keys → Create Key**
3. 생성 직후 한 번만 보인다. 복사해서 `.env` 의 `ANTHROPIC_API_KEY=` 뒤에 붙인다.
4. **Billing** 에서 크레딧 충전 (최소 $5)

> **claude.ai 구독(Pro/Max)과 API는 별개로 과금된다.** 구독은 웹/Claude Code 용이고,
> 이 프로그램이 직접 호출하는 API 는 크레딧에서 나간다. `ant auth login` 으로 인증해도
> 과금은 API 크레딧이다.

### 비용 조절

`config/app.yaml`:

```yaml
llm:
  model: claude-opus-5        # claude-sonnet-5 로 바꾸면 절반 이하
  effort: high                # medium 이면 추론 토큰 감소
  daily_token_budget: 500000  # 초과하면 남은 글을 시도하지 않고 중단한다

article:
  max_articles_per_day: 6
```

처음에는 **Sonnet 5 + 하루 2편**으로 며칠 돌려 실측 비용을 확인한 뒤 올리는 편이 안전하다.
호출마다 토큰이 기록되므로 `daily` 실행 끝에 사용량이 출력된다.

---

## 2. SEC — 키가 아니다 (1분)

SEC 는 API 키를 발급하지 않는다. **연락 가능한 User-Agent** 만 요구한다
(automated access 정책). `.env` 의 이메일을 본인 것으로 바꾸면 끝이다.

```
SEC_USER_AGENT="market-blog 이름 you@example.com"
```

가짜 주소를 쓰면 차단될 수 있다.

→ 미국 공시(10-Q/10-K/8-K)와 XBRL 재무제표

---

## 3. FRED — 무료, 즉시 (3분)

1. https://fred.stlouisfed.org → **My Account** → 계정 생성
2. **My Account → API Keys → Request API Key**
3. `.env` 의 `FRED_API_KEY=` 뒤에 붙인다

→ 미국 금리·CPI·고용 등 거시지표

---

## 4. DART — 무료 (5분 + 승인)

1. https://opendart.fss.or.kr → **인증키 신청/관리 → 인증키 신청**
2. 회원가입 후 신청서 작성
3. `.env` 의 `DART_API_KEY=` 뒤에 붙인다

→ 국내 공시와 재무제표

발급 후 watchlist 의 빈 corp_code 를 채운다. **추측하지 말 것 — 틀리면 다른 회사의
공시를 가져온다:**

```bash
market-blog dart-code SK하이닉스
```

출력된 `corp_code` 를 `config/markets.yaml` 의 해당 종목 `codes.dart` 에 넣는다.

일일 호출 한도가 있다. watchlist 를 크게 늘리면 부딪힐 수 있다 (TTL 캐시가 걸려 있다).

---

## 5. Finnhub — 미국 주가 + 종목 뉴스 (2분, 무료)

**계좌가 필요 없다.** KIS 없이 미국 주가를 받는 경로다.

1. https://finnhub.io/register → 이메일 가입
2. 로그인하면 대시보드에 API key 가 바로 보인다
3. `.env` 의 `FINNHUB_API_KEY=` 뒤에 붙인다

→ 미국 **현재가**와 **종목 뉴스**. 무료 플랜은 분당 60회.

무료 플랜에서 **과거 캔들(`/stock/candle`)은 막혀 있다.** 과거 시세는 매일
스캔하며 쌓인다 — 며칠 돌려야 급등락 판정에 쓸 표본이 모인다.

---

## 6. KIS — 국내 주가 (며칠, 계좌 필요)

**한국투자증권 계좌가 먼저 있어야 한다.**

1. KIS 계좌 개설
2. https://apiportal.koreainvestment.com → 로그인
3. **KIS Developers → 앱 신청** → 앱키/시크릿 발급
4. `.env` 에 `KIS_APP_KEY` / `KIS_APP_SECRET`
5. `config/sources.yaml` 에서 `kis.enabled: true`

→ 국내·미국 **주식 시세**. 이게 없으면 주가 급등락 사건이 생기지 않는다.

모의투자로 먼저 시험하려면 `base_url` 을
`https://openapivts.koreainvestment.com:29443` 로 바꾼다 (조회 제한이 더 빡빡하다).

발급 후 실제 연동 확인:

```bash
RUN_INTEGRATION=1 pytest -m integration tests/test_kis.py
```

---

## 키별로 열리는 것

| 키 | 열리는 글 |
|---|---|
| Anthropic | **코인 가격 사건** (Upbit 은 키 불필요) |
| + SEC | + 미국 실적·공시 |
| + FRED | + 거시 맥락이 Research Pack 에 실림 |
| + DART | + 국내 공시 |
| + KIS | + 국내·미국 **주가** 사건 |

**Anthropic + SEC(이메일 한 줄) 만으로 코인 글과 미국 실적 글이 나온다.**

---

## 첫 실행

```bash
market-blog doctor                  # 점검
market-blog scan --market crypto    # 수집
market-blog topics                  # 글감 확인
market-blog generate --dry-run      # 무엇을 쓸지 확인 (LLM 호출 없음)
market-blog generate --count 1      # 실제 생성
```

결과는 `output/ready/` 에 쌓인다. 내용을 확인한 뒤:

```bash
market-blog export --publish
```

---

## 자동 실행

```bash
market-blog schedule --show      # crontab 내용
market-blog schedule --launchd   # macOS plist 생성
```

**설치는 직접 한다.** 명령은 파일을 만들거나 내용을 출력할 뿐이다.
자동 실행 전에 반드시 `market-blog doctor` 로 점검할 것.
