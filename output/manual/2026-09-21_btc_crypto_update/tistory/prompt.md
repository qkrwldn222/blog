# 티스토리용 작성: 비트코인 최근 200일 고점 대비 위치가 또래와 갈림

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
market-blog apply --dry-run /Users/jiwoo/blog/output/manual/2026-09-21_btc_crypto_update/tistory/draft.json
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
12. **뉴스는 사실이 아니라 주장이다.**
    - 뉴스 속 수치를 우리 수치처럼 쓰지 않는다. 반드시 "OO에 따르면" 을 붙인다.
    - **뉴스만으로 글을 만들지 않는다.** 시세·재무·상관계수와 엮어서만 쓴다 (§133).
    - 제목만 보고 내용을 단정하지 않는다.
    - 제3자의 전망을 인용하는 것은 예측이 아니다 — "X가 Y라고 전망했다" 는 사실이다.
      다만 **그 전망에 동의하거나 우리 예측으로 바꾸지 않는다.**
13. **우리가 무엇을 수집했는지는 쓰지 않는다.** 독자는 그걸 알 바가 아니다.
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
    "title": "비트코인 최근 200일 고점 대비 위치가 또래와 갈림",
    "article_type": "CRYPTO_UPDATE",
    "score": 54.6,
    "score_breakdown": {
      "importance": 0.4,
      "freshness": 0.278,
      "price_reaction": 0.186,
      "search_potential": 0.75,
      "source_quality": 1.0,
      "novelty": 1.0,
      "data_completeness": 1.0
    },
    "duplicate_decision": "NEW",
    "event_key": "state:CRYPTO:BTC:PEER_DIVERGENCE"
  },
  "asset": {
    "id": "CRYPTO:BTC",
    "symbol": "BTC",
    "name": "비트코인",
    "market": "CRYPTO",
    "asset_type": "CRYPTO",
    "currency": "KRW"
  },
  "current_market": {
    "price": 111154000.0,
    "currency": "KRW",
    "change_rate": -0.0000179927,
    "volume": 883,
    "as_of": "2026-09-21T05:02:54.373000Z",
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
    "high": 121000000.0,
    "high_at": "2026-05-14T00:00:00Z",
    "low": 88342000.0,
    "current": 111154000.0,
    "drawdown_from_high": -0.0813719008264463,
    "is_period_high": false
  },
  "price_history": [
    {
      "at": "2026-03-06T00:00:00Z",
      "close": 100763000.0
    },
    {
      "at": "2026-03-07T00:00:00Z",
      "close": 99385000.0
    },
    {
      "at": "2026-03-08T00:00:00Z",
      "close": 97845000.0
    },
    {
      "at": "2026-03-09T00:00:00Z",
      "close": 100425000.0
    },
    {
      "at": "2026-03-10T00:00:00Z",
      "close": 102417000.0
    },
    {
      "at": "2026-03-11T00:00:00Z",
      "close": 102731000.0
    },
    {
      "at": "2026-03-12T00:00:00Z",
      "close": 103248000.0
    },
    {
      "at": "2026-03-13T00:00:00Z",
      "close": 104404000.0
    },
    {
      "at": "2026-03-14T00:00:00Z",
      "close": 105131000.0
    },
    {
      "at": "2026-03-15T00:00:00Z",
      "close": 106940000.0
    },
    {
      "at": "2026-03-16T00:00:00Z",
      "close": 110058000.0
    },
    {
      "at": "2026-03-17T00:00:00Z",
      "close": 109012000.0
    },
    {
      "at": "2026-03-18T00:00:00Z",
      "close": 106000000.0
    },
    {
      "at": "2026-03-19T00:00:00Z",
      "close": 104078000.0
    },
    {
      "at": "2026-03-20T00:00:00Z",
      "close": 105314000.0
    },
    {
      "at": "2026-03-21T00:00:00Z",
      "close": 103782000.0
    },
    {
      "at": "2026-03-22T00:00:00Z",
      "close": 102021000.0
    },
    {
      "at": "2026-03-23T00:00:00Z",
      "close": 105247000.0
    },
    {
      "at": "2026-03-24T00:00:00Z",
      "close": 105149000.0
    },
    {
      "at": "2026-03-25T00:00:00Z",
      "close": 106523000.0
    },
    {
      "at": "2026-03-26T00:00:00Z",
      "close": 103849000.0
    },
    {
      "at": "2026-03-27T00:00:00Z",
      "close": 101019000.0
    },
    {
      "at": "2026-03-28T00:00:00Z",
      "close": 100895000.0
    },
    {
      "at": "2026-03-29T00:00:00Z",
      "close": 100379000.0
    },
    {
      "at": "2026-03-30T00:00:00Z",
      "close": 101468000.0
    },
    {
      "at": "2026-03-31T00:00:00Z",
      "close": 103275000.0
    },
    {
      "at": "2026-04-01T00:00:00Z",
      "close": 103129000.0
    },
    {
      "at": "2026-04-02T00:00:00Z",
      "close": 101723000.0
    },
    {
      "at": "2026-04-03T00:00:00Z",
      "close": 101648000.0
    },
    {
      "at": "2026-04-04T00:00:00Z",
      "close": 102147000.0
    },
    {
      "at": "2026-04-05T00:00:00Z",
      "close": 104288000.0
    },
    {
      "at": "2026-04-06T00:00:00Z",
      "close": 103923000.0
    },
    {
      "at": "2026-04-07T00:00:00Z",
      "close": 107255000.0
    },
    {
      "at": "2026-04-08T00:00:00Z",
      "close": 105862000.0
    },
    {
      "at": "2026-04-09T00:00:00Z",
      "close": 106628000.0
    },
    {
      "at": "2026-04-10T00:00:00Z",
      "close": 108308000.0
    },
    {
      "at": "2026-04-11T00:00:00Z",
      "close": 108567000.0
    },
    {
      "at": "2026-04-12T00:00:00Z",
      "close": 105700000.0
    },
    {
      "at": "2026-04-13T00:00:00Z",
      "close": 109806000.0
    },
    {
      "at": "2026-04-14T00:00:00Z",
      "close": 109875000.0
    },
    {
      "at": "2026-04-15T00:00:00Z",
      "close": 110456000.0
    },
    {
      "at": "2026-04-16T00:00:00Z",
      "close": 110782000.0
    },
    {
      "at": "2026-04-17T00:00:00Z",
      "close": 113773000.0
    },
    {
      "at": "2026-04-18T00:00:00Z",
      "close": 112375000.0
    },
    {
      "at": "2026-04-19T00:00:00Z",
      "close": 110020000.0
    },
    {
      "at": "2026-04-20T00:00:00Z",
      "close": 112455000.0
    },
    {
      "at": "2026-04-21T00:00:00Z",
      "close": 113049000.0
    },
    {
      "at": "2026-04-22T00:00:00Z",
      "close": 115901000.0
    },
    {
      "at": "2026-04-23T00:00:00Z",
      "close": 116429000.0
    },
    {
      "at": "2026-04-24T00:00:00Z",
      "close": 115463000.0
    },
    {
      "at": "2026-04-25T00:00:00Z",
      "close": 115696000.0
    },
    {
      "at": "2026-04-26T00:00:00Z",
      "close": 116655000.0
    },
    {
      "at": "2026-04-27T00:00:00Z",
      "close": 115338000.0
    },
    {
      "at": "2026-04-28T00:00:00Z",
      "close": 113437000.0
    },
    {
      "at": "2026-04-29T00:00:00Z",
      "close": 113406000.0
    },
    {
      "at": "2026-04-30T00:00:00Z",
      "close": 113810000.0
    },
    {
      "at": "2026-05-01T00:00:00Z",
      "close": 115947000.0
    },
    {
      "at": "2026-05-02T00:00:00Z",
      "close": 116561000.0
    },
    {
      "at": "2026-05-03T00:00:00Z",
      "close": 116590000.0
    },
    {
      "at": "2026-05-04T00:00:00Z",
      "close": 118620000.0
    },
    {
      "at": "2026-05-05T00:00:00Z",
      "close": 119724000.0
    },
    {
      "at": "2026-05-06T00:00:00Z",
      "close": 119394000.0
    },
    {
      "at": "2026-05-07T00:00:00Z",
      "close": 117896000.0
    },
    {
      "at": "2026-05-08T00:00:00Z",
      "close": 118150000.0
    },
    {
      "at": "2026-05-09T00:00:00Z",
      "close": 118954000.0
    },
    {
      "at": "2026-05-10T00:00:00Z",
      "close": 120433000.0
    },
    {
      "at": "2026-05-11T00:00:00Z",
      "close": 120095000.0
    },
    {
      "at": "2026-05-12T00:00:00Z",
      "close": 119202000.0
    },
    {
      "at": "2026-05-13T00:00:00Z",
      "close": 117854000.0
    },
    {
      "at": "2026-05-14T00:00:00Z",
      "close": 119848000.0
    },
    {
      "at": "2026-05-15T00:00:00Z",
      "close": 117780000.0
    },
    {
      "at": "2026-05-16T00:00:00Z",
      "close": 116697000.0
    },
    {
      "at": "2026-05-17T00:00:00Z",
      "close": 115494000.0
    },
    {
      "at": "2026-05-18T00:00:00Z",
      "close": 114328000.0
    },
    {
      "at": "2026-05-19T00:00:00Z",
      "close": 114473000.0
    },
    {
      "at": "2026-05-20T00:00:00Z",
      "close": 114949000.0
    },
    {
      "at": "2026-05-21T00:00:00Z",
      "close": 115159000.0
    },
    {
      "at": "2026-05-22T00:00:00Z",
      "close": 113350000.0
    },
    {
      "at": "2026-05-23T00:00:00Z",
      "close": 114869000.0
    },
    {
      "at": "2026-05-24T00:00:00Z",
      "close": 115381000.0
    },
    {
      "at": "2026-05-25T00:00:00Z",
      "close": 114891000.0
    },
    {
      "at": "2026-05-26T00:00:00Z",
      "close": 112425000.0
    },
    {
      "at": "2026-05-27T00:00:00Z",
      "close": 109549000.0
    },
    {
      "at": "2026-05-28T00:00:00Z",
      "close": 108465000.0
    },
    {
      "at": "2026-05-29T00:00:00Z",
      "close": 108790000.0
    },
    {
      "at": "2026-05-30T00:00:00Z",
      "close": 109399000.0
    },
    {
      "at": "2026-05-31T00:00:00Z",
      "close": 108445000.0
    },
    {
      "at": "2026-06-01T00:00:00Z",
      "close": 104140000.0
    },
    {
      "at": "2026-06-02T00:00:00Z",
      "close": 98760000.0
    },
    {
      "at": "2026-06-03T00:00:00Z",
      "close": 95032000.0
    },
    {
      "at": "2026-06-04T00:00:00Z",
      "close": 95506000.0
    },
    {
      "at": "2026-06-05T00:00:00Z",
      "close": 93000000.0
    },
    {
      "at": "2026-06-06T00:00:00Z",
      "close": 92560000.0
    },
    {
      "at": "2026-06-07T00:00:00Z",
      "close": 95430000.0
    },
    {
      "at": "2026-06-08T00:00:00Z",
      "close": 94730000.0
    },
    {
      "at": "2026-06-09T00:00:00Z",
      "close": 92555000.0
    },
    {
      "at": "2026-06-10T00:00:00Z",
      "close": 92601000.0
    },
    {
      "at": "2026-06-11T00:00:00Z",
      "close": 95623000.0
    },
    {
      "at": "2026-06-12T00:00:00Z",
      "close": 96029000.0
    },
    {
      "at": "2026-06-13T00:00:00Z",
      "close": 97475000.0
    },
    {
      "at": "2026-06-14T00:00:00Z",
      "close": 99190000.0
    },
    {
      "at": "2026-06-15T00:00:00Z",
      "close": 99588000.0
    },
    {
      "at": "2026-06-16T00:00:00Z",
      "close": 98645000.0
    },
    {
      "at": "2026-06-17T00:00:00Z",
      "close": 97219000.0
    },
    {
      "at": "2026-06-18T00:00:00Z",
      "close": 94988000.0
    },
    {
      "at": "2026-06-19T00:00:00Z",
      "close": 96102000.0
    },
    {
      "at": "2026-06-20T00:00:00Z",
      "close": 97291000.0
    },
    {
      "at": "2026-06-21T00:00:00Z",
      "close": 95395000.0
    },
    {
      "at": "2026-06-22T00:00:00Z",
      "close": 96640000.0
    },
    {
      "at": "2026-06-23T00:00:00Z",
      "close": 94490000.0
    },
    {
      "at": "2026-06-24T00:00:00Z",
      "close": 92583000.0
    },
    {
      "at": "2026-06-25T00:00:00Z",
      "close": 90890000.0
    },
    {
      "at": "2026-06-26T00:00:00Z",
      "close": 91165000.0
    },
    {
      "at": "2026-06-27T00:00:00Z",
      "close": 91144000.0
    },
    {
      "at": "2026-06-28T00:00:00Z",
      "close": 90224000.0
    },
    {
      "at": "2026-06-29T00:00:00Z",
      "close": 91106000.0
    },
    {
      "at": "2026-06-30T00:00:00Z",
      "close": 89290000.0
    },
    {
      "at": "2026-07-01T00:00:00Z",
      "close": 91116000.0
    },
    {
      "at": "2026-07-02T00:00:00Z",
      "close": 92950000.0
    },
    {
      "at": "2026-07-03T00:00:00Z",
      "close": 94387000.0
    },
    {
      "at": "2026-07-04T00:00:00Z",
      "close": 95242000.0
    },
    {
      "at": "2026-07-05T00:00:00Z",
      "close": 95672000.0
    },
    {
      "at": "2026-07-06T00:00:00Z",
      "close": 96040000.0
    },
    {
      "at": "2026-07-07T00:00:00Z",
      "close": 94922000.0
    },
    {
      "at": "2026-07-08T00:00:00Z",
      "close": 92917000.0
    },
    {
      "at": "2026-07-09T00:00:00Z",
      "close": 94317000.0
    },
    {
      "at": "2026-07-10T00:00:00Z",
      "close": 95718000.0
    },
    {
      "at": "2026-07-11T00:00:00Z",
      "close": 95226000.0
    },
    {
      "at": "2026-07-12T00:00:00Z",
      "close": 95003000.0
    },
    {
      "at": "2026-07-13T00:00:00Z",
      "close": 92347000.0
    },
    {
      "at": "2026-07-14T00:00:00Z",
      "close": 95464000.0
    },
    {
      "at": "2026-07-15T00:00:00Z",
      "close": 95130000.0
    },
    {
      "at": "2026-07-16T00:00:00Z",
      "close": 93949000.0
    },
    {
      "at": "2026-07-17T00:00:00Z",
      "close": 94300000.0
    },
    {
      "at": "2026-07-18T00:00:00Z",
      "close": 95485000.0
    },
    {
      "at": "2026-07-19T00:00:00Z",
      "close": 95073000.0
    },
    {
      "at": "2026-07-20T00:00:00Z",
      "close": 95250000.0
    },
    {
      "at": "2026-07-21T00:00:00Z",
      "close": 97200000.0
    },
    {
      "at": "2026-07-22T00:00:00Z",
      "close": 96557000.0
    },
    {
      "at": "2026-07-23T00:00:00Z",
      "close": 95351000.0
    },
    {
      "at": "2026-07-24T00:00:00Z",
      "close": 94019000.0
    },
    {
      "at": "2026-07-25T00:00:00Z",
      "close": 94224000.0
    },
    {
      "at": "2026-07-26T00:00:00Z",
      "close": 95068000.0
    },
    {
      "at": "2026-07-27T00:00:00Z",
      "close": 93147000.0
    },
    {
      "at": "2026-07-28T00:00:00Z",
      "close": 92680000.0
    },
    {
      "at": "2026-07-29T00:00:00Z",
      "close": 91424000.0
    },
    {
      "at": "2026-07-30T00:00:00Z",
      "close": 91620000.0
    },
    {
      "at": "2026-07-31T00:00:00Z",
      "close": 90360000.0
    },
    {
      "at": "2026-08-01T00:00:00Z",
      "close": 90557000.0
    },
    {
      "at": "2026-08-02T00:00:00Z",
      "close": 90890000.0
    },
    {
      "at": "2026-08-03T00:00:00Z",
      "close": 90380000.0
    },
    {
      "at": "2026-08-04T00:00:00Z",
      "close": 91274000.0
    },
    {
      "at": "2026-08-05T00:00:00Z",
      "close": 91729000.0
    },
    {
      "at": "2026-08-06T00:00:00Z",
      "close": 91247000.0
    },
    {
      "at": "2026-08-07T00:00:00Z",
      "close": 91338000.0
    },
    {
      "at": "2026-08-08T00:00:00Z",
      "close": 91351000.0
    },
    {
      "at": "2026-08-09T00:00:00Z",
      "close": 91130000.0
    },
    {
      "at": "2026-08-10T00:00:00Z",
      "close": 90322000.0
    },
    {
      "at": "2026-08-11T00:00:00Z",
      "close": 89639000.0
    },
    {
      "at": "2026-08-12T00:00:00Z",
      "close": 89642000.0
    },
    {
      "at": "2026-08-13T00:00:00Z",
      "close": 89554000.0
    },
    {
      "at": "2026-08-14T00:00:00Z",
      "close": 89120000.0
    },
    {
      "at": "2026-08-15T00:00:00Z",
      "close": 89246000.0
    },
    {
      "at": "2026-08-16T00:00:00Z",
      "close": 89168000.0
    },
    {
      "at": "2026-08-17T00:00:00Z",
      "close": 90959000.0
    },
    {
      "at": "2026-08-18T00:00:00Z",
      "close": 90933000.0
    },
    {
      "at": "2026-08-19T00:00:00Z",
      "close": 95347000.0
    },
    {
      "at": "2026-08-20T00:00:00Z",
      "close": 100591000.0
    },
    {
      "at": "2026-08-21T00:00:00Z",
      "close": 107503000.0
    },
    {
      "at": "2026-08-22T00:00:00Z",
      "close": 105580000.0
    },
    {
      "at": "2026-08-23T00:00:00Z",
      "close": 106736000.0
    },
    {
      "at": "2026-08-24T00:00:00Z",
      "close": 108653000.0
    },
    {
      "at": "2026-08-25T00:00:00Z",
      "close": 109165000.0
    },
    {
      "at": "2026-08-26T00:00:00Z",
      "close": 109830000.0
    },
    {
      "at": "2026-08-27T00:00:00Z",
      "close": 111004000.0
    },
    {
      "at": "2026-08-28T00:00:00Z",
      "close": 107744000.0
    },
    {
      "at": "2026-08-29T00:00:00Z",
      "close": 108746000.0
    },
    {
      "at": "2026-08-30T00:00:00Z",
      "close": 108031000.0
    },
    {
      "at": "2026-08-31T00:00:00Z",
      "close": 108304000.0
    },
    {
      "at": "2026-09-01T00:00:00Z",
      "close": 107005000.0
    },
    {
      "at": "2026-09-02T00:00:00Z",
      "close": 106400000.0
    },
    {
      "at": "2026-09-03T00:00:00Z",
      "close": 110926000.0
    },
    {
      "at": "2026-09-04T00:00:00Z",
      "close": 109126000.0
    },
    {
      "at": "2026-09-05T00:00:00Z",
      "close": 108998000.0
    },
    {
      "at": "2026-09-06T00:00:00Z",
      "close": 109407000.0
    },
    {
      "at": "2026-09-07T00:00:00Z",
      "close": 107714000.0
    },
    {
      "at": "2026-09-08T00:00:00Z",
      "close": 106367000.0
    },
    {
      "at": "2026-09-09T00:00:00Z",
      "close": 106402000.0
    },
    {
      "at": "2026-09-10T00:00:00Z",
      "close": 104712000.0
    },
    {
      "at": "2026-09-11T00:00:00Z",
      "close": 105188000.0
    },
    {
      "at": "2026-09-12T00:00:00Z",
      "close": 105083000.0
    },
    {
      "at": "2026-09-13T00:00:00Z",
      "close": 104523000.0
    },
    {
      "at": "2026-09-14T00:00:00Z",
      "close": 105685000.0
    },
    {
      "at": "2026-09-15T00:00:00Z",
      "close": 102989000.0
    },
    {
      "at": "2026-09-16T00:00:00Z",
      "close": 104852000.0
    },
    {
      "at": "2026-09-17T00:00:00Z",
      "close": 105396000.0
    },
    {
      "at": "2026-09-18T00:00:00Z",
      "close": 105829000.0
    },
    {
      "at": "2026-09-19T00:00:00Z",
      "close": 110917000.0
    },
    {
      "at": "2026-09-20T00:00:00Z",
      "close": 111156000.0
    },
    {
      "at": "2026-09-21T00:00:00Z",
      "close": 111736000.0
    }
  ],
  "title_hooks": [],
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
      "value": 4350.149116438743,
      "unit": "USD",
      "observed_at": "2026-09-21T05:01:50Z",
      "fact_id": "fact_5f69974f78d74003"
    },
    {
      "series_id": "BTC_DOMINANCE",
      "title": "BTC 시가총액 비중",
      "value": 58.15064511926942,
      "unit": "percent",
      "observed_at": "2026-09-21T04:56:52Z",
      "fact_id": "fact_573b696c36a04767"
    },
    {
      "series_id": "ETH_DOMINANCE",
      "title": "ETH 시가총액 비중",
      "value": 11.571655146150878,
      "unit": "percent",
      "observed_at": "2026-09-21T04:56:52Z",
      "fact_id": "fact_31074b504c9d407d"
    },
    {
      "series_id": "CRYPTO_TOTAL_MARKET_CAP",
      "title": "전체 암호화폐 시가총액",
      "value": 2803802046060.692,
      "unit": "USD",
      "observed_at": "2026-09-21T04:56:52Z",
      "fact_id": "fact_98ebb36be07b4ae5"
    }
  ],
  "correlations": [
    {
      "series_id": "CRYPTO:ETH",
      "label": "이더리움",
      "coefficient": 0.8555105180754189,
      "pairs": 199,
      "window_days": 200,
      "text": "이더리움와는 최근 200일 동안 뚜렷하게 같은 방향으로 움직였다 (상관계수 +0.86, 199일 기준)"
    },
    {
      "series_id": "CRYPTO:SOL",
      "label": "솔라나",
      "coefficient": 0.7934778194688902,
      "pairs": 199,
      "window_days": 200,
      "text": "솔라나와는 최근 200일 동안 뚜렷하게 같은 방향으로 움직였다 (상관계수 +0.79, 199일 기준)"
    },
    {
      "series_id": "SP500",
      "label": "S&P500",
      "coefficient": 0.31597956665183574,
      "pairs": 134,
      "window_days": 200,
      "text": "S&P500와는 최근 200일 동안 어느 정도 같은 방향으로 움직였다 (상관계수 +0.32, 134일 기준)"
    },
    {
      "series_id": "NASDAQCOM",
      "label": "나스닥",
      "coefficient": 0.31363363032871605,
      "pairs": 135,
      "window_days": 200,
      "text": "나스닥와는 최근 200일 동안 어느 정도 같은 방향으로 움직였다 (상관계수 +0.31, 135일 기준)"
    },
    {
      "series_id": "DTWEXBGS",
      "label": "달러지수",
      "coefficient": -0.2724766866158397,
      "pairs": 131,
      "window_days": 200,
      "text": "달러지수와는 최근 200일 동안 약하게 반대 방향으로 움직였다 (상관계수 -0.27, 131일 기준)"
    },
    {
      "series_id": "VIXCLS",
      "label": "VIX",
      "coefficient": -0.2649374423608366,
      "pairs": 138,
      "window_days": 200,
      "text": "VIX와는 최근 200일 동안 약하게 반대 방향으로 움직였다 (상관계수 -0.26, 138일 기준)"
    },
    {
      "series_id": "DGS10",
      "label": "미국 10년물 금리",
      "coefficient": -0.19645072111951625,
      "pairs": 135,
      "window_days": 200,
      "text": "미국 10년물 금리와는 최근 200일 동안 약하게 반대 방향으로 움직였다 (상관계수 -0.20, 135일 기준)"
    },
    {
      "series_id": "GVZCLS",
      "label": "금 변동성지수",
      "coefficient": -0.14765398572894664,
      "pairs": 134,
      "window_days": 200,
      "text": "금 변동성지수와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 -0.15, 134일 기준)"
    },
    {
      "series_id": "DCOILWTICO",
      "label": "WTI 유가",
      "coefficient": -0.1450460077161124,
      "pairs": 132,
      "window_days": 200,
      "text": "WTI 유가와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 -0.15, 132일 기준)"
    },
    {
      "series_id": "GOLD_PAXG",
      "label": "금 (PAXG 기준)",
      "coefficient": 0.03645598248479285,
      "pairs": 199,
      "window_days": 200,
      "text": "금 (PAXG 기준)와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 +0.04, 199일 기준)"
    },
    {
      "series_id": "DFF",
      "label": "미국 기준금리",
      "coefficient": 0.03241487866915104,
      "pairs": 195,
      "window_days": 200,
      "text": "미국 기준금리와는 최근 200일 동안 뚜렷한 동행성이 없었다 (상관계수 +0.03, 195일 기준)"
    }
  ],
  "macro_episodes": [
    {
      "series_id": "DGS10",
      "label": "미국 10년물 금리",
      "condition": "미국 10년물 금리가 하루 8bp 이상 움직인 날",
      "direction": "UP",
      "episodes": 5,
      "average_return": -0.024612207782439888,
      "up_ratio": 0.0,
      "horizon_days": 1,
      "threshold": 0.08,
      "text": "미국 10년물 금리가 하루 8bp 이상 움직인 날 중 오른 경우가 5번 있었고, 1일 뒤까지 평균 -2.5% 였다 (상승 마감 0%)"
    },
    {
      "series_id": "DTWEXBGS",
      "label": "달러지수",
      "condition": "달러지수가 하루 0.5% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 7,
      "average_return": 0.017421133021013686,
      "up_ratio": 0.5714285714285714,
      "horizon_days": 1,
      "threshold": 0.005,
      "text": "달러지수가 하루 0.5% 이상 움직인 날 중 내린 경우가 7번 있었고, 1일 뒤까지 평균 +1.7% 였다 (상승 마감 57%)"
    },
    {
      "series_id": "NASDAQCOM",
      "label": "나스닥",
      "condition": "나스닥이 하루 1.5% 이상 움직인 날",
      "direction": "UP",
      "episodes": 20,
      "average_return": 0.003500460308260295,
      "up_ratio": 0.6,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "나스닥이 하루 1.5% 이상 움직인 날 중 오른 경우가 20번 있었고, 1일 뒤까지 평균 +0.4% 였다 (상승 마감 60%)"
    },
    {
      "series_id": "NASDAQCOM",
      "label": "나스닥",
      "condition": "나스닥이 하루 1.5% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 12,
      "average_return": -0.014932452977971772,
      "up_ratio": 0.25,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "나스닥이 하루 1.5% 이상 움직인 날 중 내린 경우가 12번 있었고, 1일 뒤까지 평균 -1.5% 였다 (상승 마감 25%)"
    },
    {
      "series_id": "VIXCLS",
      "label": "VIX",
      "condition": "VIX 가 하루 10% 이상 움직인 날",
      "direction": "UP",
      "episodes": 13,
      "average_return": -0.012862485656489961,
      "up_ratio": 0.3076923076923077,
      "horizon_days": 1,
      "threshold": 0.1,
      "text": "VIX 가 하루 10% 이상 움직인 날 중 오른 경우가 13번 있었고, 1일 뒤까지 평균 -1.3% 였다 (상승 마감 31%)"
    },
    {
      "series_id": "VIXCLS",
      "label": "VIX",
      "condition": "VIX 가 하루 10% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 11,
      "average_return": 0.008696175999746843,
      "up_ratio": 0.6363636363636364,
      "horizon_days": 1,
      "threshold": 0.1,
      "text": "VIX 가 하루 10% 이상 움직인 날 중 내린 경우가 11번 있었고, 1일 뒤까지 평균 +0.9% 였다 (상승 마감 64%)"
    },
    {
      "series_id": "DCOILWTICO",
      "label": "WTI 유가",
      "condition": "WTI 유가가 하루 3% 이상 움직인 날",
      "direction": "UP",
      "episodes": 30,
      "average_return": -0.003781768794219557,
      "up_ratio": 0.43333333333333335,
      "horizon_days": 1,
      "threshold": 0.03,
      "text": "WTI 유가가 하루 3% 이상 움직인 날 중 오른 경우가 30번 있었고, 1일 뒤까지 평균 -0.4% 였다 (상승 마감 43%)"
    },
    {
      "series_id": "DCOILWTICO",
      "label": "WTI 유가",
      "condition": "WTI 유가가 하루 3% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 22,
      "average_return": -0.0027495982137651113,
      "up_ratio": 0.5454545454545454,
      "horizon_days": 1,
      "threshold": 0.03,
      "text": "WTI 유가가 하루 3% 이상 움직인 날 중 내린 경우가 22번 있었고, 1일 뒤까지 평균 -0.3% 였다 (상승 마감 55%)"
    },
    {
      "series_id": "SP500",
      "label": "S&P500",
      "condition": "S&P500 이 하루 1.5% 이상 움직인 날",
      "direction": "UP",
      "episodes": 6,
      "average_return": 0.007556021904148669,
      "up_ratio": 0.5,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "S&P500 이 하루 1.5% 이상 움직인 날 중 오른 경우가 6번 있었고, 1일 뒤까지 평균 +0.8% 였다 (상승 마감 50%)"
    },
    {
      "series_id": "SP500",
      "label": "S&P500",
      "condition": "S&P500 이 하루 1.5% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 7,
      "average_return": -0.010829869229985809,
      "up_ratio": 0.2857142857142857,
      "horizon_days": 1,
      "threshold": 0.015,
      "text": "S&P500 이 하루 1.5% 이상 움직인 날 중 내린 경우가 7번 있었고, 1일 뒤까지 평균 -1.1% 였다 (상승 마감 29%)"
    },
    {
      "series_id": "GVZCLS",
      "label": "금 변동성지수",
      "condition": "금 변동성지수가 하루 10% 이상 움직인 날",
      "direction": "UP",
      "episodes": 9,
      "average_return": 0.0015932571845271983,
      "up_ratio": 0.4444444444444444,
      "horizon_days": 1,
      "threshold": 0.1,
      "text": "금 변동성지수가 하루 10% 이상 움직인 날 중 오른 경우가 9번 있었고, 1일 뒤까지 평균 +0.2% 였다 (상승 마감 44%)"
    },
    {
      "series_id": "GOLD_PAXG",
      "label": "금 (PAXG 기준)",
      "condition": "금이 하루 2% 이상 움직인 날",
      "direction": "UP",
      "episodes": 10,
      "average_return": 0.010394117613569375,
      "up_ratio": 0.3,
      "horizon_days": 1,
      "threshold": 0.02,
      "text": "금이 하루 2% 이상 움직인 날 중 오른 경우가 10번 있었고, 1일 뒤까지 평균 +1.0% 였다 (상승 마감 30%)"
    },
    {
      "series_id": "GOLD_PAXG",
      "label": "금 (PAXG 기준)",
      "condition": "금이 하루 2% 이상 움직인 날",
      "direction": "DOWN",
      "episodes": 17,
      "average_return": 0.004628977407502677,
      "up_ratio": 0.5882352941176471,
      "horizon_days": 1,
      "threshold": 0.02,
      "text": "금이 하루 2% 이상 움직인 날 중 내린 경우가 17번 있었고, 1일 뒤까지 평균 +0.5% 였다 (상승 마감 59%)"
    }
  ],
  "related_assets": [
    {
      "asset_id": "CRYPTO:ETH",
      "name": "이더리움",
      "price": 3640000.0,
      "change_rate": 0.0058027079,
      "as_of": "2026-09-21T05:02:56.955000+00:00",
      "period_high": 3683000.0,
      "window_days": 200,
      "drawdown_from_high": -0.011675264729839818
    },
    {
      "asset_id": "CRYPTO:SOL",
      "name": "솔라나",
      "price": 152300.0,
      "change_rate": 0.0013149244,
      "as_of": "2026-09-21T05:02:55.976000+00:00",
      "period_high": 156700.0,
      "window_days": 200,
      "drawdown_from_high": -0.02807913209955326
    },
    {
      "asset_id": "MACRO:BTC_DOMINANCE"
    },
    {
      "asset_id": "MACRO:DXY"
    },
    {
      "asset_id": "MACRO:DGS10"
    }
  ],
  "previous_article_titles": [],
  "facts": [],
  "news": [
    {
      "id": "src_a1503e1de9c34761",
      "title": "Bitcoin reclaims 50-week moving average: Is the bear market over?",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-21T04:29:59Z",
      "url": "https://cointelegraph.com/markets/bitcoin-reclaims-50-week-moving-average-is-the-bear-market-over?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Bitcoin’s move above its 50-week moving average has historically marked the end of bear markets, but analysts say one weekly close isn’t enough to confirm a new bull run."
    },
    {
      "id": "src_e2f0cf961dbe4790",
      "title": "Who needs CLARITY anyway? ARB could see 70X increase: Hodler’s Digest",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-20T23:37:39Z",
      "url": "https://cointelegraph.com/magazine/who-needs-clarity-anyway-arb-could-see-70x-increase-asia-express?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Crypto missed out CLARITY, but tokenized stocks were legalized and the Bitcoin Reserve advanced. Meanwhile Standard Chartered says Arbitrum’s price could increase 70 times by 2030."
    },
    {
      "id": "src_dffdf3e75bc04851",
      "title": "Crypto traders braced for a total wipeout this week but Bitcoin had other plans",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-20T12:00:00Z",
      "url": "https://www.coindesk.com/markets/2026/09/18/crypto-traders-braced-for-a-total-wipeout-this-week-but-bitcoin-had-other-plans"
    },
    {
      "id": "src_3d9452d153b543e8",
      "title": "REX launches 2x leveraged ETF tied to Bitcoin treasury firm Strive",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-19T19:14:38Z",
      "url": "https://cointelegraph.com/news/rex-launches-2x-leveraged-etf-tied-to-bitcoin-treasury-firm-strive?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "The new ASSX fund offers 2x daily exposure to Strive shares, giving traders a leveraged way to bet on the Bitcoin treasury company."
    },
    {
      "id": "src_7995159efca74965",
      "title": "'The orange tie stays': Michael Saylor responds to venture capitalist's bitcoin obituary",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-19T12:13:57Z",
      "url": "https://www.coindesk.com/markets/2026/09/19/the-orange-tie-stays-michael-saylor-responds-to-venture-capitalist-s-bitcoin-obituary"
    },
    {
      "id": "src_75c43ba91a1147dd",
      "title": "Bitcoin technicals: The price breaks above 100/200 hour MAs and buyers overwhelm the sellers.",
      "publisher": "Forexlive",
      "tier": "C",
      "published_at": "2026-09-18T16:29:19Z",
      "url": "https://investinglive.com/cryptocurrency/bitcoin-technicals-the-price-breaks-above-100-200-hour-mas-and-buyers-overwhelm-the-sellers/",
      "summary": "<p dir=\"ltr\">Bitcoin Surges Back Above $80,000</p><p dir=\"ltr\">The price of bitcoin is surging and back above the $80,000 level. Today's low came in at $76,236, and the high has since extended to $81,113. The current price is trading just below $81,000, up 6% on the day.</p><p dir=\"ltr\"></p><p dir=\"ltr\">How the move got started</p><p dir=\"ltr\">Technically, this upside move got its start after the lows on Tuesday and Wednesday broke below a key floor area between $75,668 and $76,229. In technical analysis, a \"floor\" or support area is a price zone where buying has previously stepped in — so a break below it usually signals more downside is coming. That's exactly what happened at first.</p><p dir=\"ltr\">But the price couldn't extend below its 38.2% retracement of the move up from the August 14 low. (A retracement measures how far a price pulls back against its prior trend, using key Fibonacci ratios like 38.2%, 50%, and 61.8% as reference points — traders watch these levels because price often stalls or reverses there.) That retracement level came in at $74,713, and the low for the week was $74,913 — just $200 away from that target. The inability to break below it gave buyers the green light.</p><p dir=\"ltr\">Buyers take control</p><p dir=\"ltr\">The turning point came when today's price broke back above two key moving averages: the 100-hour moving average (blue line), currently at $76,924, and the 200-hour moving average (green line), currently at $77,104. Moving averages smooth out short-term noise to show the underlying trend, and when price reclaims them — especially both at once — it's often read as a shift in momentum. That's what happened here: buyers overwhelmed sellers.</p><p dir=\"ltr\">The initial push stalled near $78,400 and based around $78,000, but the acceleration intensified over the last few hours, sending price through another swing high ceiling near $79,800. (A \"swing high\" is a local peak where price previously reversed lower — once broken, it often flips from resistance into support.) That $79,800 area is now close support for traders. Stay above it, and buyers remain in firm control.</p><p dir=\"ltr\">What's next on the upside</p><p dir=\"ltr\">The next target on the topside is a swing high zone from late August into September, between $81,517 and the high of $82,281 reached at the start of September. A break above that would put $84,000 into focus as the next key target.</p><p dir=\"ltr\">Bottom line</p><p dir=\"ltr\">With this sharp move up, buyers are clearly back in control. That said, they still need to clear that swing area to break bitcoin out of the trading range that's confined it since August 21. Momentum suggests strong buying interest — the real question now is whether they can keep it going.</p>\n                            This article was written by Greg Michalowski at investinglive.com."
    },
    {
      "id": "src_2257dc8da1aa44a0",
      "title": "Bitcoin hits $81K as US bond yields rebound on global oil woes",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-18T15:35:59Z",
      "url": "https://cointelegraph.com/markets/bitcoin-hits-81k-as-us-bond-yields-rebound-on-global-oil-woes?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Bitcoin price action made swift gains at the start of Friday’s Wall Street trading session as US 30-year bond yields began rising again."
    },
    {
      "id": "src_411443ae31014e30",
      "title": "HYPE hits record above $90 as Hyperliquid launches manual borrowing",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-18T11:54:24Z",
      "url": "https://cointelegraph.com/markets/hype-ath-above-90-hyperliquid-manual-borrowing-lending?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "HYPE hit a record $90.92 after Hyperliquid opened manual borrowing, letting users borrow stablecoins against HYPE and Bitcoin collateral."
    },
    {
      "id": "src_9fe1fc8c86cb4e45",
      "title": "Bitcoin adds to bull-market hopes as price metric prints fourth-ever bullish cross",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-18T10:46:17Z",
      "url": "https://cointelegraph.com/markets/bitcoin-adds-to-bull-market-hopes-as-price-metric-prints-fourth-ever-bullish-cross?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "The Fisher Transform indicator produced a rare crossover for only the fourth time in Bitcoin’s history."
    },
    {
      "id": "src_4f854b0e28e54a7a",
      "title": "Bitcoin weathers September storm as rate hikes and Clarity act setback test bulls",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-18T10:07:33Z",
      "url": "https://www.coindesk.com/markets/2026/09/18/bitcoin-weathers-september-storm-as-rate-hikes-and-clarity-act-setback-test-bulls"
    },
    {
      "id": "src_dd66f49c0a68491a",
      "title": "Live updates: HYPE leads altcoin rally as bitcoin recovers toward $78,000",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-18T09:49:51Z",
      "url": "https://www.coindesk.com/tech/2026/09/18/live-updates-hype-leads-altcoin-rally-as-bitcoin-recovers-toward-usd78-000"
    },
    {
      "id": "src_ea089b8957a04c7c",
      "title": "Bitcoin cycle bottom may already be in at $58K, says analyst James Check",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-18T08:47:20Z",
      "url": "https://cointelegraph.com/markets/bitcoin-cycle-bottom-58k-james-check?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Onchain analyst James Check says Bitcoin may have bottomed near $58,000 after two capitulations and warns against anchoring to an October low."
    },
    {
      "id": "src_8389aacd6a2d40a9",
      "title": "Iran’s Strait of Hormuz toll booth ran through a bitcoin exchange, U.S. says",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-18T06:52:23Z",
      "url": "https://www.coindesk.com/policy/2026/09/18/iran-s-strait-of-hormuz-toll-booth-ran-through-a-bitcoin-exchange-u-s-says"
    },
    {
      "id": "src_fc4a6233960e4a2c",
      "title": "Corporate treasuries bought just 5,900 bitcoin in 3 months. Other demand signals look weak, too.",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-18T05:43:21Z",
      "url": "https://www.coindesk.com/markets/2026/09/18/corporate-treasuries-bought-just-5-900-bitcoin-in-3-months-other-demand-signals-look-weak-too"
    },
    {
      "id": "src_e60c4d98920c4ea0",
      "title": "Ether and XRP ETFs post outflows as bitcoin moves above $77,000",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-18T04:49:17Z",
      "url": "https://www.coindesk.com/markets/2026/09/18/ether-and-xrp-etfs-post-outflows-as-bitcoin-moves-above-usd77-000"
    },
    {
      "id": "src_364485cf665d4830",
      "title": "Bank of Japan raises interest rates by 25 basis points. Bitcoin tops $77,000",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-18T03:03:38Z",
      "url": "https://www.coindesk.com/markets/2026/09/17/boj-rate-hike"
    },
    {
      "id": "src_c3461fe10dd0490e",
      "title": "US sanctions Iran’s BitBank, saying it processes ‘Hormuz Safe’ Bitcoin payments",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-18T01:33:54Z",
      "url": "https://cointelegraph.com/news/us-sanctions-irans-bitbank-saying-it-processes-hormuz-safe-bitcoin-payments?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "US Treasury says the Iranian exchange processed payments received through Iran’s Strait of Hormuz maritime scheme and helped move hundreds of millions of dollars in Bitcoin to the IRGC."
    },
    {
      "id": "src_3c505cdde94645eb",
      "title": "Bitcoin coils near $76.5K as US stocks rebound from Fed rate hike",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-17T16:22:23Z",
      "url": "https://cointelegraph.com/markets/bitcoin-coils-near-765k-as-us-stocks-rebound-from-fed-rate-hike?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Bitcoin made modest daily gains as US stocks saw upside in the aftermath of the US Federal Reserve’s first interest-rate hike since July 2023."
    },
    {
      "id": "src_0cfd93ceb1434425",
      "title": "Bitcoin treasury firms can outperform BTC... but is the risk worth taking?",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-17T13:30:00Z",
      "url": "https://cointelegraph.com/magazine/bitcoin-treasuries-can-outperform-btc-but-is-it-a-risk-worth-taking?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Bitcoin treasury companies promise to amplify returns over investing in Bitcoin alone, but does the potential upside outweigh the risks to the downside?"
    },
    {
      "id": "src_48b7f6d0dbbd41a2",
      "title": "State hackers drive 420% surge in onchain malware, Chainalysis finds",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-17T12:00:00Z",
      "url": "https://cointelegraph.com/news/onchain-malware-writes-surge-420-north-korea-iran-chainalysis?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "North Korea-linked hackers used Tron, Aptos and BNB Chain to maintain malware infrastructure, while suspected Iran-linked actors embedded directions in Bitcoin transactions."
    },
    {
      "id": "src_16668fe3de9c4001",
      "title": "Live updates: Bitcoin continues near $76,000 as stocks surge following Fed rate hike",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-17T10:41:15Z",
      "url": "https://www.coindesk.com/tech/2026/09/17/live-updates-zcash-jumps-17-as-usd345-million-of-liquidations-hit-crypto-traders"
    },
    {
      "id": "src_3082dd97ec4b4b14",
      "title": "Revolut says no direct contact after $3 million public ransom demand",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-17T09:57:51Z",
      "url": "https://cointelegraph.com/news/revolut-data-breach-monero-ransom-no-direct-contact?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Revolut says it received no direct contact despite separate ransom demands for $3 million in Monero and 10,000 Bitcoin from competing breach claimants."
    },
    {
      "id": "src_46c3482fd270459f",
      "title": "Bitcoin treasuries buy just 5.9K BTC in three months as paper losses linger",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-17T09:00:31Z",
      "url": "https://cointelegraph.com/markets/bitcoin-treasuries-buy-just-59k-btc-in-three-months-as-paper-losses-linger?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "Bitcoin corporate treasuries remained at an unrealized loss on their holdings as the price fell below $80,000 and fresh capital inflows dwindled."
    },
    {
      "id": "src_6e6a75c00db54858",
      "title": "Bitcoin faces 2022 parallels as Federal Reserve resumes rate increases",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-17T08:41:48Z",
      "url": "https://www.coindesk.com/markets/2026/09/17/bitcoin-faces-2022-parallels-as-federal-reserve-resumes-rate-hikes"
    },
    {
      "id": "src_9c1c8cc4cd7f4ca6",
      "title": "U.S. diesel prices hit record high as bitcoin and gold struggle",
      "publisher": "CoinDesk",
      "tier": "C",
      "published_at": "2026-09-17T07:27:07Z",
      "url": "https://www.coindesk.com/markets/2026/09/17/u-s-diesel-prices-hit-record-high-as-bitcoin-and-gold-struggle"
    },
    {
      "id": "src_606ffa6c342c4367",
      "title": "BitMEX faces Celsius lawsuit ahead of exchange closure",
      "publisher": "Cointelegraph",
      "tier": "C",
      "published_at": "2026-09-17T05:55:18Z",
      "url": "https://cointelegraph.com/news/celsius-estate-bitmex-6360-btc-liquidation-lawsuit?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound",
      "summary": "The Celsius estate alleges BitMEX wrongfully liquidated and seized 6,360 BTC, worth nearly $490 million, during the March 2020 market crash."
    }
  ],
  "sources": [
    {
      "id": "src_5942a054e94d4ab7",
      "url": "internal://upbit/CRYPTO:BTC",
      "publisher": "upbit",
      "title": "비트코인 시세 (upbit)",
      "tier": "S",
      "published_at": "2026-09-21T05:02:54.373000Z"
    }
  ],
  "data_as_of": "2026-09-21T05:58:15.304507Z",
  "blocking_reasons": [],
  "missing_data": []
}
```