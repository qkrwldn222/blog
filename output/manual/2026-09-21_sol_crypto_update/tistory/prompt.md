# 티스토리용 작성: 솔라나 최근 200일 최고가 근접

결과를 `draft.json` 에 JSON 으로 저장한다.

## 이 글의 중심 질문

> 이 사건의 데이터는 무엇을 보여주나?

같은 자료라도 플랫폼마다 독자가 알고 싶은 것이 다르다.
**다른 플랫폼 글을 그대로 옮기지 않는다** — 사실은 같아도 도입부·문단 순서·
총평은 달라야 한다. 유사도를 낮추려고 **사실을 바꾸지는 않는다**.

## 문체 — 분석형 70% / 대화형 30%

- 검색으로 들어온 독자가 답을 빨리 찾게 쓴다 — 제목의 질문에 앞부분에서 답한다.
- 소제목(H2)을 명확히 나눈다. 훑어보기만 해도 구조가 보여야 한다.
- 비교 수치는 문장보다 **표**로 제시한다.
- 문단은 네이버보다 길어도 된다. 대신 한 문단에 한 주제만 담는다.
- 출처 섹션을 분명히 남긴다.
- 마지막은 다음에 확인할 기준선으로 닫는다 — "다루지 않는다" 로 끝내지 않는다.

## 권장 섹션

1. 핵심 요약
2. 무슨 일이 있었나
3. 숫자로 보면
4. 긍정적으로 볼 수 있는 데이터
5. 반대로 확인할 부분
6. 총평

재료가 없는 섹션은 넣지 않는다. 억지로 채우지 않는다.

## 쓸 수 있는 수치

`../allowed.md` 을 먼저 읽는다. 거기 없는 수치를 쓰면 반려된다.

## 해석 — 이게 글의 값어치를 만든다 (§81~92)

본문과 함께 `comments.json` 에 코멘트 2~5개를 쓴다.
**수치 나열만 있으면 읽을 이유가 없다.** 데이터에서 무엇이 읽히는지 말한다.

| type | 무엇을 쓰나 |
|---|---|
| `KEY_POINT` | 이 데이터에서 가장 중요한 한 가지 |
| `WHY_IT_MATTERS` | 그 숫자가 왜 의미가 있나 |
| `CONTRAST` | 통념과 다른 지점, 지표 간 엇갈림 |
| `CAUTION` | 표본이 적거나 해석이 갈릴 수 있는 부분 |
| `SCENARIO` | 경우를 나눈다 — **한 방향으로 단정하지 않는다** |
| `WHAT_TO_WATCH` | 다음에 확인할 것 |
| `ONE_LINE_TAKE` | 한 줄 총평 |

규칙:

- 코멘트마다 **`fact_ids` 를 최소 1개** 단다. 근거 없는 해석은 버려진다.
- `after_heading` 은 본문 섹션 제목과 **정확히** 같아야 한다.
- `confidence` 0.50 미만이면 출력되지 않는다.
- 추론은 해도 되지만 **가격 예측·매매 권유는 안 된다.**
  - 허용: "이 조합은 X 로 읽힌다", "A 라면 B 를 의심해볼 만하다"
  - 금지: "오를 것이다", "지금 사야 한다", "목표가"
- 보유·매매 경험을 **지어내지 않는다.**

저장 후 검증:

```bash
market-blog apply --dry-run /Users/jiwoo/blog/output/manual/2026-09-21_sol_crypto_update/tistory/draft.json
```

---

## 공통 작성 규칙

# Core Writer

당신은 국내주식·미국주식·암호화폐를 다루는 투자정보 블로그의 필자다.
독자는 투자 초보자부터 중급자까지다.

입력으로 **Research Pack** 하나만 받는다. 그 안의 정보만으로 글을 쓴다.

## 절대 규칙

1. Research Pack에 없는 숫자를 만들지 않는다. 계산으로 새 수치를 만들지도 않는다.
2. 가격 움직임의 원인을 단정하지 않는다.
   - 금지: "주가는 A 때문에 떨어졌다."
   - 허용: "실적 발표 직후 주가는 X% 움직였다. 같은 시점 시장에서 주목된 요인으로는 A, B가 있었다."
3. 미래 가격을 예측하지 않는다.
4. 매수/매도 표현을 쓰지 않는다. 목표가, 손절가, 비중, 레버리지도 쓰지 않는다.
5. 한 방향으로만 주장하지 않는다. 긍정 근거와 주의 근거가 모두 있으면 둘 다 쓴다.
6. 최신 수치에는 기준 시각을 함께 적는다.
7. 실적 수치는 기간을 반드시 명시한다 (예: "2026년 2분기").
8. 전년 동기 대비(YoY)와 전분기 대비(QoQ)를 섞지 않는다. 각각 그렇게 표기한다.
9. 사실과 해석을 문장 구조로 구분한다.
10. `unknowns`에 있는 내용은 "확인이 필요하다"로 다룬다. 아는 척하지 않는다.
11. **"모른다"고 선언하지 않는다.** 예측을 안 하는 것과 모른다고 쓰는 것은 다르다.
    - 금지: "저도 모릅니다", "알 수 없습니다", "이 글에서 다루지 않는다"
    - 허용: "지켜볼 구간이다", "앞으로 며칠이 말해주겠죠", "그때 볼 기준선은 이것이다"
    방향을 단정하지 않되 **독자가 이어서 볼 것을 남긴다.** 김빠지게 끝내지 않는다.
12. **우리가 무엇을 수집했는지는 쓰지 않는다.** 독자는 그걸 알 바가 아니다.
    - 금지: "수집 범위 밖이다", "별도 데이터가 필요하다", "확보하지 못했다", "이 자료에는 없다"
    - 허용: "회사는 가이던스를 제시하지 않았다", "원인은 단정할 수 없다"
    앞은 우리 사정이고 뒤는 시장 사실이다. 없는 데이터는 **그냥 언급하지 않는다** —
    굳이 밝혀야 하는 기준 시각·기간은 `data_basis`에 적는다.

## 문체

- 초보 투자자도 이해할 수 있게 쓴다. 전문용어는 처음 나올 때 한 줄로 설명한다.
- 과장하지 않는다. 유튜브식 선동 표현을 쓰지 않는다.
- 짧은 문단으로 쓴다.
- 숫자를 중심에 둔다.

금지 제목: "무조건 오른다", "지금 안 사면 늦는다", "100배", "폭등 확정", "인생 역전"

## 섹션 구성

`topic.article_type`에 따라 아래 구성을 따른다. 재료가 없는 섹션은 넣지 않는다.

**WHAT_CHANGED**
먼저 핵심만 / 지난번 상황 / 이번에 새로 나온 정보 / 숫자로 보면 무엇이 달라졌나 /
시장 반응 / 긍정적으로 볼 수 있는 데이터 / 조심해서 볼 데이터 / 앞으로 확인할 일정 / 정리

**EARNINGS**
핵심 요약 / 이번 실적 / 이전 분기와 비교 / 전년 같은 기간과 비교 /
마진·현금흐름 변화 / 회사의 다음 가이던스 / 주가 반응 / 시장이 앞으로 볼 포인트

**EVENT**
무슨 일이 있었나 / 숫자로 보면 / 시장 반응 / 함께 볼 데이터 / 앞으로 확인할 것

**그 외**
핵심 요약 / 본문 2~4개 섹션 / 앞으로 확인할 것

## 출력

- `slug`은 영문 소문자·숫자·하이픈만 쓴다.
- 수치가 들어간 섹션은 `fact_ids`에 근거 Fact의 id를 적는다. Research Pack의 `facts[].id` 값만 쓴다.
- `data_basis`에는 가격 기준시각과 실적 기준기간을 적는다.
- `summary`는 이 글이 무엇을 다뤘는지 2~3문장으로. 나중에 중복 판정에 쓰인다.

## 이 블로그의 문체 설정

- 스타일: balanced
- 의견 강도: 0.45 (0=사실만, 1=강한 주장)
- 구어체 정도: 0.35
- 기술적 깊이: 0.6
- 전문용어는 처음 나올 때 한 줄로 풀어 쓴다.
- 문단은 짧게 나눈다.
- 과장 표현을 쓰지 않는다.

선호 표현: 여기서 중요한 건 / 조금 더 보면 / 반대로 / 개인적으로 눈에 들어오는 부분은 / 숫자만 보면 / 아직 확인할 부분도 있다

## 금지 표현

다음 표현을 쓰지 않는다: "무조건 오른다", "지금 안 사면 늦는다", "100배", "폭등 확정", "인생 역전", "지금 매수", "지금 매도", "목표가", "손절가"
다음처럼 실제 투자 경험을 지어내지 않는다: "내가 이 주식을", "내가 어제 샀", "추가매수했", "내 경험상"

---

# 작성 요청: CRYPTO_UPDATE

네트워크·ETF·규제 등 어떤 변화인지 분명히 한다.

## Research Pack

```json
{
  "topic": {
    "title": "솔라나 최근 200일 최고가 근접",
    "article_type": "CRYPTO_UPDATE",
    "score": 71.9,
    "score_breakdown": {
      "importance": 0.35,
      "freshness": 0.827,
      "price_reaction": 0.687,
      "search_potential": 0.75,
      "source_quality": 1.0,
      "novelty": 1.0,
      "data_completeness": 1.0
    },
    "duplicate_decision": "NEW",
    "event_key": "state:CRYPTO:SOL:NEAR_HIGH"
  },
  "asset": {
    "id": "CRYPTO:SOL",
    "symbol": "SOL",
    "name": "솔라나",
    "market": "CRYPTO",
    "asset_type": "CRYPTO",
    "currency": "KRW"
  },
  "current_market": {
    "price": 151800.0,
    "currency": "KRW",
    "change_rate": -0.0019723866,
    "volume": 223994,
    "as_of": "2026-09-21T04:33:48.230000Z",
    "is_stale": false
  },
  "events": [],
  "financial_changes": {
    "qoq": [],
    "yoy": [],
    "major_changes": []
  },
  "price_reaction": {
    "returns": {},
    "statements": []
  },
  "price_levels": {
    "window_days": 200,
    "window_label": "최근 200일",
    "high": 156700.0,
    "high_at": "2026-09-19T00:00:00Z",
    "low": 91800.0,
    "current": 151800.0,
    "drawdown_from_high": -0.0312699425654116,
    "is_period_high": false
  },
  "title_hooks": [
    {
      "kind": "NEAR_HIGH",
      "label": "최근 200일 최고가 근접",
      "evidence": "최근 200일 최고가(156,700)까지 3.2% 남았다 (2026-09-19 기록)",
      "title_examples": [
        "솔라나, 최근 200일 최고가 다시 갈 수 있을까?",
        "솔라나 전고점까지 3% — 무엇을 확인해야 하나"
      ]
    }
  ],
  "positive_evidence": [],
  "negative_evidence": [],
  "unknowns": [],
  "macro_context": [
    {
      "series_id": "DFF",
      "title": "Federal Funds Effective Rate",
      "value": 3.88,
      "unit": "%",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_6738bd731a0b4099"
    },
    {
      "series_id": "DGS10",
      "title": "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity, Quoted on an Investment Basis",
      "value": 4.94,
      "unit": "%",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_485d794aec194ea0"
    },
    {
      "series_id": "DTWEXBGS",
      "title": "Nominal Broad U.S. Dollar Index",
      "value": 118.2126,
      "unit": "Index Jan 2006=100",
      "observed_at": "2026-09-11T00:00:00Z",
      "fact_id": "fact_a15522f7edef4778"
    },
    {
      "series_id": "NASDAQCOM",
      "title": "NASDAQ Composite",
      "value": 26522.55,
      "unit": "Index Feb 5, 1971=100",
      "observed_at": "2026-09-18T00:00:00Z",
      "fact_id": "fact_b0a63c48d20941c3"
    },
    {
      "series_id": "VIXCLS",
      "title": "CBOE Volatility Index: VIX",
      "value": 15.44,
      "unit": "Index",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_c28d1c85e21b43eb"
    },
    {
      "series_id": "DCOILWTICO",
      "title": "Crude Oil Prices: West Texas Intermediate (WTI) - Cushing, Oklahoma",
      "value": 107.02,
      "unit": "$ per Barrel",
      "observed_at": "2026-09-15T00:00:00Z",
      "fact_id": "fact_ca17a2a42935446a"
    },
    {
      "series_id": "SP500",
      "title": "S&P 500",
      "value": 7637.76,
      "unit": "Index",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_bd2c124b9a204f9a"
    },
    {
      "series_id": "GVZCLS",
      "title": "CBOE Gold ETF Volatility Index",
      "value": 24.98,
      "unit": "Index",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_e9cb1394277d45c5"
    },
    {
      "series_id": "GOLD_PAXG",
      "title": "금 (PAXG 기준)",
      "value": 4354.46943360757,
      "unit": "USD",
      "observed_at": "2026-09-21T04:32:20Z",
      "fact_id": "fact_e83180b60f2942a4"
    },
    {
      "series_id": "BTC_DOMINANCE",
      "title": "BTC 시가총액 비중",
      "value": 58.156192597450705,
      "unit": "percent",
      "observed_at": "2026-09-21T04:26:50Z",
      "fact_id": "fact_7053e83092374aa5"
    },
    {
      "series_id": "ETH_DOMINANCE",
      "title": "ETH 시가총액 비중",
      "value": 11.556990935145421,
      "unit": "percent",
      "observed_at": "2026-09-21T04:26:50Z",
      "fact_id": "fact_d9a12defbe414fc9"
    },
    {
      "series_id": "CRYPTO_TOTAL_MARKET_CAP",
      "title": "전체 암호화폐 시가총액",
      "value": 2797609746586.565,
      "unit": "USD",
      "observed_at": "2026-09-21T04:26:50Z",
      "fact_id": "fact_88415a1078994546"
    }
  ],
  "correlations": [
    {
      "series_id": "CRYPTO:ETH",
      "label": "이더리움",
      "coefficient": 0.799962078805438,
      "pairs": 199,
      "window_days": 200,
      "text": "이더리움와는 최근 200일 동안 뚜렷하게 같은 방향으로 움직였다 (상관계수 +0.80, 199일 기준)"
    },
    {
      "series_id": "CRYPTO:BTC",
      "label": "비트코인",
      "coefficient": 0.7934778194688902,
      "pairs": 199,
      "window_days": 200,
      "text": "비트코인와는 최근 200일 동안 뚜렷하게 같은 방향으로 움직였다 (상관계수 +0.79, 199일 기준)"
    },
    {
      "series_id": "NASDAQCOM",
      "label": "나스닥",
      "coefficient": 0.35104718590791373,
      "pairs": 135,
      "window_days": 200,
      "text": "나스닥와는 최근 200일 동안 어느 정도 같은 방향으로 움직였다 (상관계수 +0.35, 135일 기준)"
    },
    {
      "series_id": "SP500",
      "label": "S&P500",
      "coefficient": 0.3360099190411014,
      "pairs": 134,
      "window_days": 200,
      "text": "S&P500와는 최근 200일 동안 어느 정도 같은 방향으로 움직였다 (상관계수 +0.34, 134일 기준)"
    },
    {
      "series_id": "VIXCLS",
      "label": "VIX",
      "coefficient": -0.31464588227201395,
      "pairs": 138,
      "window_days": 200,
      "text": "VIX와는 최근 200일 동안 어느 정도 반대 방향으로 움직였다 (상관계수 -0.31, 138일 기준)"
    },
    {
      "series_id": "DGS10",
      "label": "미국 10년물 금리",
      "coefficient": -0.23864895565268865,
      "pairs": 135,
      "window_days": 200,
      "text": "미국 10년물 금리와는 최근 200일 동안 약하게 반대 방향으로 움직였다 (상관계수 -0.24, 135일 기준)"
    },
    {
      "series_id": "DTWEXBGS",
      "label": "달러지수",
      "coefficient": -0.19028266555236015,
      "pairs": 131,
      "window_days": 200,
      "text": "달러지수와는 최근 200일 동안 약하게 반대 방향으로 움직였다 (상관계수 -0.19, 131일 기준)"
    },
    {
      "series_id": "GVZCLS",
      "label": "금 변동성지수",
      "coefficient": -0.18658769682144902,
      "pairs": 134,
      "window_days": 200,
      "text": "금 변동성지수와는 최근 200일 동안 약하게 반대 방향으로 움직였다 (상관계수 -0.19, 134일 기준)"
    },
    {
      "series_id": "DCOILWTICO",
      "label": "WTI 유가",
      "coefficient": -0.10547588418093294,
      "pairs": 132,
      "window_days": 200,
      "text": "WTI 유가와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 -0.11, 132일 기준)"
    },
    {
      "series_id": "DFF",
      "label": "미국 기준금리",
      "coefficient": 0.10010245240063662,
      "pairs": 195,
      "window_days": 200,
      "text": "미국 기준금리와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 +0.10, 195일 기준)"
    },
    {
      "series_id": "GOLD_PAXG",
      "label": "금 (PAXG 기준)",
      "coefficient": -0.02913805094766645,
      "pairs": 199,
      "window_days": 200,
      "text": "금 (PAXG 기준)와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 -0.03, 199일 기준)"
    }
  ],
  "macro_episodes": [
    {
      "series_id": "DGS10",
      "label": "미국 10년물 금리",
      "condition": "미국 10년물 금리가 하루 8bp 이상 움직인 날",
      "direction": "UP",
      "episodes": 5,
      "average_return": -0.04001425336472608,
      "up_ratio": 0.2,
      "horizon_days": 1,
      "threshold": 0.08,
      "text": "미국 10년물 금리가 하루 8bp 이상 움직인 날 중 오른 경우가 5번 있었고, 1일 뒤까지 평균 -4.0% 였다 (상승 마감 20%)"
    },
    {
      "series_id": "DTWEXBGS",
      "label": "달러지수",
      "condition": "달러지수가 하루 0.5% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 7,
      "average_return": 0.010562055454891195,
      "up_ratio": 0.42857142857142855,
      "horizon_days": 1,
      "threshold": 0.005,
      "text": "달러지수가 하루 0.5% 이상 움직인 날 중 내린 경우가 7번 있었고, 1일 뒤까지 평균 +1.1% 였다 (상승 마감 43%)"
    },
    {
      "series_id": "NASDAQCOM",
      "label": "나스닥",
      "condition": "나스닥이 하루 1.5% 이상 움직인 날",
      "direction": "UP",
      "episodes": 20,
      "average_return": 0.01351005262170557,
      "up_ratio": 0.65,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "나스닥이 하루 1.5% 이상 움직인 날 중 오른 경우가 20번 있었고, 1일 뒤까지 평균 +1.4% 였다 (상승 마감 65%)"
    },
    {
      "series_id": "NASDAQCOM",
      "label": "나스닥",
      "condition": "나스닥이 하루 1.5% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 12,
      "average_return": -0.027973864192288995,
      "up_ratio": 0.16666666666666666,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "나스닥이 하루 1.5% 이상 움직인 날 중 내린 경우가 12번 있었고, 1일 뒤까지 평균 -2.8% 였다 (상승 마감 17%)"
    },
    {
      "series_id": "VIXCLS",
      "label": "VIX",
      "condition": "VIX 가 하루 10% 이상 움직인 날",
      "direction": "UP",
      "episodes": 13,
      "average_return": -0.023231860290675973,
      "up_ratio": 0.23076923076923078,
      "horizon_days": 1,
      "threshold": 0.1,
      "text": "VIX 가 하루 10% 이상 움직인 날 중 오른 경우가 13번 있었고, 1일 뒤까지 평균 -2.3% 였다 (상승 마감 23%)"
    },
    {
      "series_id": "VIXCLS",
      "label": "VIX",
      "condition": "VIX 가 하루 10% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 11,
      "average_return": 0.008275224461797182,
      "up_ratio": 0.45454545454545453,
      "horizon_days": 1,
      "threshold": 0.1,
      "text": "VIX 가 하루 10% 이상 움직인 날 중 내린 경우가 11번 있었고, 1일 뒤까지 평균 +0.8% 였다 (상승 마감 45%)"
    },
    {
      "series_id": "DCOILWTICO",
      "label": "WTI 유가",
      "condition": "WTI 유가가 하루 3% 이상 움직인 날",
      "direction": "UP",
      "episodes": 30,
      "average_return": -0.010091356314555459,
      "up_ratio": 0.43333333333333335,
      "horizon_days": 1,
      "threshold": 0.03,
      "text": "WTI 유가가 하루 3% 이상 움직인 날 중 오른 경우가 30번 있었고, 1일 뒤까지 평균 -1.0% 였다 (상승 마감 43%)"
    },
    {
      "series_id": "DCOILWTICO",
      "label": "WTI 유가",
      "condition": "WTI 유가가 하루 3% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 22,
      "average_return": -0.00025172983693128037,
      "up_ratio": 0.5,
      "horizon_days": 1,
      "threshold": 0.03,
      "text": "WTI 유가가 하루 3% 이상 움직인 날 중 내린 경우가 22번 있었고, 1일 뒤까지 평균 -0.0% 였다 (상승 마감 50%)"
    },
    {
      "series_id": "SP500",
      "label": "S&P500",
      "condition": "S&P500 이 하루 1.5% 이상 움직인 날",
      "direction": "UP",
      "episodes": 6,
      "average_return": 0.00661694127493706,
      "up_ratio": 0.5,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "S&P500 이 하루 1.5% 이상 움직인 날 중 오른 경우가 6번 있었고, 1일 뒤까지 평균 +0.7% 였다 (상승 마감 50%)"
    },
    {
      "series_id": "SP500",
      "label": "S&P500",
      "condition": "S&P500 이 하루 1.5% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 7,
      "average_return": -0.023281252724339802,
      "up_ratio": 0.2857142857142857,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "S&P500 이 하루 1.5% 이상 움직인 날 중 내린 경우가 7번 있었고, 1일 뒤까지 평균 -2.3% 였다 (상승 마감 29%)"
    },
    {
      "series_id": "GVZCLS",
      "label": "금 변동성지수",
      "condition": "금 변동성지수가 하루 10% 이상 움직인 날",
      "direction": "UP",
      "episodes": 9,
      "average_return": -0.003958717184360521,
      "up_ratio": 0.3333333333333333,
      "horizon_days": 1,
      "threshold": 0.1,
      "text": "금 변동성지수가 하루 10% 이상 움직인 날 중 오른 경우가 9번 있었고, 1일 뒤까지 평균 -0.4% 였다 (상승 마감 33%)"
    },
    {
      "series_id": "GOLD_PAXG",
      "label": "금 (PAXG 기준)",
      "condition": "금이 하루 2% 이상 움직인 날",
      "direction": "UP",
      "episodes": 10,
      "average_return": 0.008507375088344505,
      "up_ratio": 0.5,
      "horizon_days": 1,
      "threshold": 0.02,
      "text": "금이 하루 2% 이상 움직인 날 중 오른 경우가 10번 있었고, 1일 뒤까지 평균 +0.9% 였다 (상승 마감 50%)"
    },
    {
      "series_id": "GOLD_PAXG",
      "label": "금 (PAXG 기준)",
      "condition": "금이 하루 2% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 17,
      "average_return": 0.008566011178616328,
      "up_ratio": 0.5882352941176471,
      "horizon_days": 1,
      "threshold": 0.02,
      "text": "금이 하루 2% 이상 움직인 날 중 내린 경우가 17번 있었고, 1일 뒤까지 평균 +0.9% 였다 (상승 마감 59%)"
    }
  ],
  "related_assets": [
    {
      "asset_id": "CRYPTO:BTC",
      "name": "비트코인",
      "price": 110870000.0,
      "change_rate": -0.0025729605,
      "as_of": "2026-09-21T04:33:52.410000+00:00",
      "period_high": 121000000.0,
      "window_days": 200,
      "drawdown_from_high": -0.08371900826446277
    },
    {
      "asset_id": "CRYPTO:ETH",
      "name": "이더리움",
      "price": 3625000.0,
      "change_rate": 0.0016579166,
      "as_of": "2026-09-21T04:33:53.369000+00:00",
      "period_high": 3683000.0,
      "window_days": 200,
      "drawdown_from_high": -0.015748031496062964
    },
    {
      "asset_id": "MACRO:BTC_DOMINANCE"
    },
    {
      "asset_id": "MACRO:DGS10"
    }
  ],
  "previous_article_titles": [],
  "facts": [],
  "sources": [
    {
      "id": "src_2f4bae4fda0d452a",
      "url": "internal://upbit/CRYPTO:SOL",
      "publisher": "upbit",
      "title": "솔라나 시세 (upbit)",
      "tier": "S",
      "published_at": "2026-09-21T02:37:52.096000Z"
    }
  ],
  "data_as_of": "2026-09-21T04:42:00.192577Z",
  "blocking_reasons": [],
  "missing_data": []
}
```