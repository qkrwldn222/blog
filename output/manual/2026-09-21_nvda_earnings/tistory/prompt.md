# 티스토리용 작성: NVIDIA 10-Q

결과를 `draft.json` 에 JSON 으로 저장한다.

## 이 글의 중심 질문

> 지난 분기와 비교하면 실제로 어떤 데이터가 바뀌었나?

같은 자료라도 플랫폼마다 독자가 알고 싶은 것이 다르다.
**다른 플랫폼 글을 그대로 옮기지 않는다** — 사실은 같아도 도입부·문단 순서·
총평은 달라야 한다. 유사도를 낮추려고 **사실을 바꾸지는 않는다**.

## 문체 — 분석형 70% / 대화형 30%

- 검색으로 들어온 독자가 답을 빨리 찾게 쓴다 — 제목의 질문에 앞부분에서 답한다.
- 소제목(H2)을 명확히 나눈다. 훑어보기만 해도 구조가 보여야 한다.
- 비교 수치는 문장보다 **표**로 제시한다.
- 문단은 네이버보다 길어도 된다. 대신 한 문단에 한 주제만 담는다.
- 출처 섹션을 분명히 남긴다.

## 권장 섹션

1. 핵심 요약
2. 이번 실적
3. 지난 분기와 비교하면 무엇이 달라졌나
4. 전년 같은 기간과 비교
5. 마진·현금흐름 변화
6. 발표 이후 주가 반응
7. 긍정적으로 볼 수 있는 데이터
8. 반대로 확인할 부분
9. 총평

재료가 없는 섹션은 넣지 않는다. 억지로 채우지 않는다.

## 쓸 수 있는 수치

`../allowed.md` 을 먼저 읽는다. 거기 없는 수치를 쓰면 반려된다.

저장 후 검증:

```bash
market-blog apply --dry-run /Users/jiwoo/blog/output/manual/2026-09-21_nvda_earnings/tistory/draft.json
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

# 작성 요청: EARNINGS

숫자를 나열하지 말고 `financial_changes.major_changes` 를 중심으로 설명한다. 전년 동기 대비와 전분기 대비를 분명히 구분한다.

## Research Pack

```json
{
  "topic": {
    "title": "NVIDIA 10-Q",
    "article_type": "EARNINGS",
    "score": 71.2,
    "score_breakdown": {
      "importance": 0.9,
      "freshness": 0.558,
      "price_reaction": 0.0,
      "search_potential": 1.0,
      "source_quality": 1.0,
      "novelty": 1.0,
      "data_completeness": 0.5
    },
    "duplicate_decision": "NEW",
    "event_key": "b8d49897e0d2c37759f1dff16e9fdd15"
  },
  "asset": {
    "id": "NASDAQ:NVDA",
    "symbol": "NVDA",
    "name": "NVIDIA",
    "market": "US",
    "asset_type": "STOCK",
    "currency": "USD",
    "sector": "Semiconductors"
  },
  "current_market": {
    "price": 222.27,
    "currency": "USD",
    "change_rate": 0.013358000000000002,
    "as_of": "2026-09-18T20:00:00Z",
    "is_stale": false
  },
  "events": [
    {
      "id": "evt_21d1981861fc4789",
      "type": "EARNINGS",
      "title": "NVIDIA 10-Q",
      "event_at": "2026-08-26T20:36:00Z",
      "importance": 0.9,
      "metrics": {
        "doc_type": "10-Q"
      },
      "source_ids": [
        "src_d417a055d4924366"
      ]
    }
  ],
  "financial_changes": {
    "period": "2027-Q2",
    "period_label_ko": "2027년 2분기",
    "qoq": [
      {
        "predicate": "revenue",
        "label": "매출",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 96221000000.0,
        "previous": 81615000000.0,
        "change_pct": 0.17896220057587453,
        "direction": "UP",
        "fact_ids": [
          "fact_27794d1e57cf45e7",
          "fact_1c3aa4ea112041d2"
        ]
      },
      {
        "predicate": "operating_income",
        "label": "영업이익",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 63734000000.0,
        "previous": 53536000000.0,
        "change_pct": 0.19048864315600716,
        "direction": "UP",
        "fact_ids": [
          "fact_c6c8bf0d4a244a6e",
          "fact_0f0d6ca0cb084dbf"
        ]
      },
      {
        "predicate": "net_income",
        "label": "순이익",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 59688000000.0,
        "previous": 58321000000.0,
        "change_pct": 0.023439241439618664,
        "direction": "UP",
        "fact_ids": [
          "fact_9080865403444fc9",
          "fact_ddf09cd77a2e442e"
        ]
      },
      {
        "predicate": "eps",
        "label": "EPS",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 2.46,
        "previous": 2.39,
        "change_pct": 0.029288702928870224,
        "direction": "UP",
        "fact_ids": [
          "fact_7fb205af41ee4c78",
          "fact_a0fab0485bcf4475"
        ]
      },
      {
        "predicate": "gross_profit",
        "label": "매출총이익",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 72142000000.0,
        "previous": 61157000000.0,
        "change_pct": 0.17961966741337868,
        "direction": "UP",
        "fact_ids": [
          "fact_6c3218d6dabc4d67",
          "fact_162c4a4653504d20"
        ]
      },
      {
        "predicate": "cash",
        "label": "현금성자산",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 22443000000.0,
        "previous": 13237000000.0,
        "change_pct": 0.6954748054695172,
        "direction": "UP",
        "fact_ids": [
          "fact_ad88506615984726",
          "fact_dc34f46849764400"
        ]
      },
      {
        "predicate": "operating_margin",
        "label": "영업이익률",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 0.6623710000935347,
        "previous": 0.6559578508852539,
        "change_pp": 0.6413149208280733,
        "direction": "UP",
        "fact_ids": [
          "fact_c6c8bf0d4a244a6e",
          "fact_27794d1e57cf45e7",
          "fact_0f0d6ca0cb084dbf",
          "fact_1c3aa4ea112041d2"
        ]
      },
      {
        "predicate": "gross_margin",
        "label": "매출총이익률",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 0.7497531723844068,
        "previous": 0.749335293757275,
        "change_pp": 0.04178786271317181,
        "direction": "UP",
        "fact_ids": [
          "fact_6c3218d6dabc4d67",
          "fact_27794d1e57cf45e7",
          "fact_162c4a4653504d20",
          "fact_1c3aa4ea112041d2"
        ]
      },
      {
        "predicate": "net_margin",
        "label": "순이익률",
        "comparison": "QoQ",
        "current_period": "2027-Q2",
        "previous_period": "2027-Q1",
        "current": 0.6203219671381507,
        "previous": 0.7145867793910433,
        "change_pp": -9.426481225289262,
        "direction": "DOWN",
        "fact_ids": [
          "fact_9080865403444fc9",
          "fact_27794d1e57cf45e7",
          "fact_ddf09cd77a2e442e",
          "fact_1c3aa4ea112041d2"
        ]
      }
    ],
    "yoy": [
      {
        "predicate": "revenue",
        "label": "매출",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 96221000000.0,
        "previous": 46743000000.0,
        "change_pct": 1.0585114348672529,
        "direction": "UP",
        "fact_ids": [
          "fact_27794d1e57cf45e7",
          "fact_6185efde43444dc5"
        ]
      },
      {
        "predicate": "operating_income",
        "label": "영업이익",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 63734000000.0,
        "previous": 28440000000.0,
        "change_pct": 1.240998593530239,
        "direction": "UP",
        "fact_ids": [
          "fact_c6c8bf0d4a244a6e",
          "fact_ed0680662921459e"
        ]
      },
      {
        "predicate": "net_income",
        "label": "순이익",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 59688000000.0,
        "previous": 26422000000.0,
        "change_pct": 1.2590265687684505,
        "direction": "UP",
        "fact_ids": [
          "fact_9080865403444fc9",
          "fact_6d0f95d228224de5"
        ]
      },
      {
        "predicate": "eps",
        "label": "EPS",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 2.46,
        "previous": 1.08,
        "change_pct": 1.2777777777777777,
        "direction": "UP",
        "fact_ids": [
          "fact_7fb205af41ee4c78",
          "fact_667442e0c17142a1"
        ]
      },
      {
        "predicate": "gross_profit",
        "label": "매출총이익",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 72142000000.0,
        "previous": 33853000000.0,
        "change_pct": 1.1310371311257497,
        "direction": "UP",
        "fact_ids": [
          "fact_6c3218d6dabc4d67",
          "fact_16ff18df81f54f49"
        ]
      },
      {
        "predicate": "cash",
        "label": "현금성자산",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 22443000000.0,
        "previous": 11639000000.0,
        "change_pct": 0.9282584414468597,
        "direction": "UP",
        "fact_ids": [
          "fact_ad88506615984726",
          "fact_9f5b370ea084455a"
        ]
      },
      {
        "predicate": "operating_margin",
        "label": "영업이익률",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 0.6623710000935347,
        "previous": 0.6084333483088377,
        "change_pp": 5.3937651784697005,
        "direction": "UP",
        "fact_ids": [
          "fact_c6c8bf0d4a244a6e",
          "fact_27794d1e57cf45e7",
          "fact_ed0680662921459e",
          "fact_6185efde43444dc5"
        ]
      },
      {
        "predicate": "gross_margin",
        "label": "매출총이익률",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 0.7497531723844068,
        "previous": 0.724236784117408,
        "change_pp": 2.5516388266998757,
        "direction": "UP",
        "fact_ids": [
          "fact_6c3218d6dabc4d67",
          "fact_27794d1e57cf45e7",
          "fact_16ff18df81f54f49",
          "fact_6185efde43444dc5"
        ]
      },
      {
        "predicate": "net_margin",
        "label": "순이익률",
        "comparison": "YoY",
        "current_period": "2027-Q2",
        "previous_period": "2026-Q2",
        "current": 0.6203219671381507,
        "previous": 0.5652611086151937,
        "change_pp": 5.506085852295694,
        "direction": "UP",
        "fact_ids": [
          "fact_9080865403444fc9",
          "fact_27794d1e57cf45e7",
          "fact_6d0f95d228224de5",
          "fact_6185efde43444dc5"
        ]
      }
    ],
    "major_changes": [
      "EPS 전년 동기 대비 +127.8% (2027년 2분기)",
      "순이익 전년 동기 대비 +125.9% (2027년 2분기)",
      "영업이익 전년 동기 대비 +124.1% (2027년 2분기)",
      "매출총이익 전년 동기 대비 +113.1% (2027년 2분기)",
      "매출 전년 동기 대비 +105.9% (2027년 2분기)",
      "현금성자산 전년 동기 대비 +92.8% (2027년 2분기)",
      "현금성자산 전분기 대비 +69.5% (2027년 2분기)",
      "영업이익 전분기 대비 +19.0% (2027년 2분기)",
      "매출총이익 전분기 대비 +18.0% (2027년 2분기)",
      "매출 전분기 대비 +17.9% (2027년 2분기)",
      "순이익률 전분기 대비 -9.4%p (2027년 2분기)",
      "순이익률 전년 동기 대비 +5.5%p (2027년 2분기)",
      "영업이익률 전년 동기 대비 +5.4%p (2027년 2분기)",
      "매출총이익률 전년 동기 대비 +2.6%p (2027년 2분기)"
    ]
  },
  "price_reaction": {
    "returns": {},
    "statements": []
  },
  "positive_evidence": [
    {
      "text": "매출 전년 동기 대비 +105.9% (2027년 2분기)",
      "fact_ids": [
        "fact_27794d1e57cf45e7",
        "fact_6185efde43444dc5"
      ],
      "predicate": "revenue"
    },
    {
      "text": "영업이익 전년 동기 대비 +124.1% (2027년 2분기)",
      "fact_ids": [
        "fact_c6c8bf0d4a244a6e",
        "fact_ed0680662921459e"
      ],
      "predicate": "operating_income"
    },
    {
      "text": "순이익 전년 동기 대비 +125.9% (2027년 2분기)",
      "fact_ids": [
        "fact_9080865403444fc9",
        "fact_6d0f95d228224de5"
      ],
      "predicate": "net_income"
    },
    {
      "text": "EPS 전년 동기 대비 +127.8% (2027년 2분기)",
      "fact_ids": [
        "fact_7fb205af41ee4c78",
        "fact_667442e0c17142a1"
      ],
      "predicate": "eps"
    },
    {
      "text": "매출총이익 전년 동기 대비 +113.1% (2027년 2분기)",
      "fact_ids": [
        "fact_6c3218d6dabc4d67",
        "fact_16ff18df81f54f49"
      ],
      "predicate": "gross_profit"
    },
    {
      "text": "현금성자산 전년 동기 대비 +92.8% (2027년 2분기)",
      "fact_ids": [
        "fact_ad88506615984726",
        "fact_9f5b370ea084455a"
      ],
      "predicate": "cash"
    },
    {
      "text": "영업이익률 전년 동기 대비 +5.4%p (2027년 2분기)",
      "fact_ids": [
        "fact_c6c8bf0d4a244a6e",
        "fact_27794d1e57cf45e7",
        "fact_ed0680662921459e",
        "fact_6185efde43444dc5"
      ],
      "predicate": "operating_margin"
    },
    {
      "text": "매출총이익률 전년 동기 대비 +2.6%p (2027년 2분기)",
      "fact_ids": [
        "fact_6c3218d6dabc4d67",
        "fact_27794d1e57cf45e7",
        "fact_16ff18df81f54f49",
        "fact_6185efde43444dc5"
      ],
      "predicate": "gross_margin"
    },
    {
      "text": "순이익률 전년 동기 대비 +5.5%p (2027년 2분기)",
      "fact_ids": [
        "fact_9080865403444fc9",
        "fact_27794d1e57cf45e7",
        "fact_6d0f95d228224de5",
        "fact_6185efde43444dc5"
      ],
      "predicate": "net_margin"
    },
    {
      "text": "매출 전분기 대비 +17.9% (2027년 2분기)",
      "fact_ids": [
        "fact_27794d1e57cf45e7",
        "fact_1c3aa4ea112041d2"
      ],
      "predicate": "revenue"
    },
    {
      "text": "영업이익 전분기 대비 +19.0% (2027년 2분기)",
      "fact_ids": [
        "fact_c6c8bf0d4a244a6e",
        "fact_0f0d6ca0cb084dbf"
      ],
      "predicate": "operating_income"
    },
    {
      "text": "매출총이익 전분기 대비 +18.0% (2027년 2분기)",
      "fact_ids": [
        "fact_6c3218d6dabc4d67",
        "fact_162c4a4653504d20"
      ],
      "predicate": "gross_profit"
    },
    {
      "text": "현금성자산 전분기 대비 +69.5% (2027년 2분기)",
      "fact_ids": [
        "fact_ad88506615984726",
        "fact_dc34f46849764400"
      ],
      "predicate": "cash"
    }
  ],
  "negative_evidence": [
    {
      "text": "순이익률 전분기 대비 -9.4%p (2027년 2분기)",
      "fact_ids": [
        "fact_9080865403444fc9",
        "fact_27794d1e57cf45e7",
        "fact_ddf09cd77a2e442e",
        "fact_1c3aa4ea112041d2"
      ],
      "predicate": "net_margin"
    }
  ],
  "unknowns": [],
  "macro_context": [
    {
      "series_id": "DGS10",
      "title": "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity, Quoted on an Investment Basis",
      "value": 4.94,
      "unit": "%",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_485d794aec194ea0"
    },
    {
      "series_id": "DGS2",
      "title": "Market Yield on U.S. Treasury Securities at 2-Year Constant Maturity, Quoted on an Investment Basis",
      "value": 4.67,
      "unit": "%",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_14488866cd5e440a"
    },
    {
      "series_id": "DFF",
      "title": "Federal Funds Effective Rate",
      "value": 3.88,
      "unit": "%",
      "observed_at": "2026-09-17T00:00:00Z",
      "fact_id": "fact_6738bd731a0b4099"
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
    }
  ],
  "related_assets": [
    {
      "asset_id": "NASDAQ:AMD"
    },
    {
      "asset_id": "NYSE:TSM"
    },
    {
      "asset_id": "ETF:SOXX"
    },
    {
      "asset_id": "INDEX:NDX"
    },
    {
      "asset_id": "MACRO:DGS10"
    }
  ],
  "previous_article_titles": [],
  "facts": [
    {
      "id": "fact_c6c8bf0d4a244a6e",
      "subject": "NASDAQ:NVDA",
      "predicate": "operating_income",
      "value": "63734000000",
      "value_num": 63734000000.0,
      "unit": "USD",
      "period_label": "2027-Q2",
      "effective_at": "2026-07-26T00:00:00Z",
      "source_id": "src_3c94f28ffe9d46e2",
      "confidence": 1.0
    },
    {
      "id": "fact_9080865403444fc9",
      "subject": "NASDAQ:NVDA",
      "predicate": "net_income",
      "value": "59688000000",
      "value_num": 59688000000.0,
      "unit": "USD",
      "period_label": "2027-Q2",
      "effective_at": "2026-07-26T00:00:00Z",
      "source_id": "src_08a3d4752c4c44ac",
      "confidence": 1.0
    },
    {
      "id": "fact_7fb205af41ee4c78",
      "subject": "NASDAQ:NVDA",
      "predicate": "eps",
      "value": "2.46",
      "value_num": 2.46,
      "unit": "USD/shares",
      "period_label": "2027-Q2",
      "effective_at": "2026-07-26T00:00:00Z",
      "source_id": "src_5c39aa0c04154e31",
      "confidence": 1.0
    },
    {
      "id": "fact_6c3218d6dabc4d67",
      "subject": "NASDAQ:NVDA",
      "predicate": "gross_profit",
      "value": "72142000000",
      "value_num": 72142000000.0,
      "unit": "USD",
      "period_label": "2027-Q2",
      "effective_at": "2026-07-26T00:00:00Z",
      "source_id": "src_d8d4b5e3a03d4707",
      "confidence": 1.0
    },
    {
      "id": "fact_ad88506615984726",
      "subject": "NASDAQ:NVDA",
      "predicate": "cash",
      "value": "22443000000",
      "value_num": 22443000000.0,
      "unit": "USD",
      "period_label": "2027-Q2",
      "effective_at": "2026-07-26T00:00:00Z",
      "source_id": "src_d12fdfc2822b4143",
      "confidence": 1.0
    },
    {
      "id": "fact_27794d1e57cf45e7",
      "subject": "NASDAQ:NVDA",
      "predicate": "revenue",
      "value": "96221000000",
      "value_num": 96221000000.0,
      "unit": "USD",
      "period_label": "2027-Q2",
      "effective_at": "2026-07-26T00:00:00Z",
      "source_id": "src_fc12edf204d9424e",
      "confidence": 1.0
    },
    {
      "id": "fact_0f0d6ca0cb084dbf",
      "subject": "NASDAQ:NVDA",
      "predicate": "operating_income",
      "value": "53536000000",
      "value_num": 53536000000.0,
      "unit": "USD",
      "period_label": "2027-Q1",
      "effective_at": "2026-04-26T00:00:00Z",
      "source_id": "src_113acb21a4974c5c",
      "confidence": 1.0
    },
    {
      "id": "fact_ddf09cd77a2e442e",
      "subject": "NASDAQ:NVDA",
      "predicate": "net_income",
      "value": "58321000000",
      "value_num": 58321000000.0,
      "unit": "USD",
      "period_label": "2027-Q1",
      "effective_at": "2026-04-26T00:00:00Z",
      "source_id": "src_31ebb57e86824624",
      "confidence": 1.0
    },
    {
      "id": "fact_a0fab0485bcf4475",
      "subject": "NASDAQ:NVDA",
      "predicate": "eps",
      "value": "2.39",
      "value_num": 2.39,
      "unit": "USD/shares",
      "period_label": "2027-Q1",
      "effective_at": "2026-04-26T00:00:00Z",
      "source_id": "src_b08500f5e0cb4576",
      "confidence": 1.0
    },
    {
      "id": "fact_162c4a4653504d20",
      "subject": "NASDAQ:NVDA",
      "predicate": "gross_profit",
      "value": "61157000000",
      "value_num": 61157000000.0,
      "unit": "USD",
      "period_label": "2027-Q1",
      "effective_at": "2026-04-26T00:00:00Z",
      "source_id": "src_53eb348f49f04ab8",
      "confidence": 1.0
    },
    {
      "id": "fact_dc34f46849764400",
      "subject": "NASDAQ:NVDA",
      "predicate": "cash",
      "value": "13237000000",
      "value_num": 13237000000.0,
      "unit": "USD",
      "period_label": "2027-Q1",
      "effective_at": "2026-04-26T00:00:00Z",
      "source_id": "src_a9b71206e21e45af",
      "confidence": 1.0
    },
    {
      "id": "fact_1c3aa4ea112041d2",
      "subject": "NASDAQ:NVDA",
      "predicate": "revenue",
      "value": "81615000000",
      "value_num": 81615000000.0,
      "unit": "USD",
      "period_label": "2027-Q1",
      "effective_at": "2026-04-26T00:00:00Z",
      "source_id": "src_41a8bbc0b86247c4",
      "confidence": 1.0
    },
    {
      "id": "fact_6185efde43444dc5",
      "subject": "NASDAQ:NVDA",
      "predicate": "revenue",
      "value": "46743000000",
      "value_num": 46743000000.0,
      "unit": "USD",
      "period_label": "2026-Q2",
      "effective_at": "2025-07-27T00:00:00Z",
      "source_id": "src_4b5470824a7844b1",
      "confidence": 1.0
    },
    {
      "id": "fact_ed0680662921459e",
      "subject": "NASDAQ:NVDA",
      "predicate": "operating_income",
      "value": "28440000000",
      "value_num": 28440000000.0,
      "unit": "USD",
      "period_label": "2026-Q2",
      "effective_at": "2025-07-27T00:00:00Z",
      "source_id": "src_d81b4a4ff8164fd6",
      "confidence": 1.0
    },
    {
      "id": "fact_6d0f95d228224de5",
      "subject": "NASDAQ:NVDA",
      "predicate": "net_income",
      "value": "26422000000",
      "value_num": 26422000000.0,
      "unit": "USD",
      "period_label": "2026-Q2",
      "effective_at": "2025-07-27T00:00:00Z",
      "source_id": "src_e27f3ed639ee46be",
      "confidence": 1.0
    },
    {
      "id": "fact_667442e0c17142a1",
      "subject": "NASDAQ:NVDA",
      "predicate": "eps",
      "value": "1.08",
      "value_num": 1.08,
      "unit": "USD/shares",
      "period_label": "2026-Q2",
      "effective_at": "2025-07-27T00:00:00Z",
      "source_id": "src_b2b44ebeed5a4fda",
      "confidence": 1.0
    },
    {
      "id": "fact_16ff18df81f54f49",
      "subject": "NASDAQ:NVDA",
      "predicate": "gross_profit",
      "value": "33853000000",
      "value_num": 33853000000.0,
      "unit": "USD",
      "period_label": "2026-Q2",
      "effective_at": "2025-07-27T00:00:00Z",
      "source_id": "src_c9cc6590196f45a3",
      "confidence": 1.0
    },
    {
      "id": "fact_9f5b370ea084455a",
      "subject": "NASDAQ:NVDA",
      "predicate": "cash",
      "value": "11639000000",
      "value_num": 11639000000.0,
      "unit": "USD",
      "period_label": "2026-Q2",
      "effective_at": "2025-07-27T00:00:00Z",
      "source_id": "src_68c20d410d7849f3",
      "confidence": 1.0
    }
  ],
  "sources": [
    {
      "id": "src_3c94f28ffe9d46e2",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA operating_income 2027-Q2",
      "tier": "S",
      "published_at": "2026-07-26T00:00:00Z"
    },
    {
      "id": "src_08a3d4752c4c44ac",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA net_income 2027-Q2",
      "tier": "S",
      "published_at": "2026-07-26T00:00:00Z"
    },
    {
      "id": "src_5c39aa0c04154e31",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA eps 2027-Q2",
      "tier": "S",
      "published_at": "2026-07-26T00:00:00Z"
    },
    {
      "id": "src_d8d4b5e3a03d4707",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA gross_profit 2027-Q2",
      "tier": "S",
      "published_at": "2026-07-26T00:00:00Z"
    },
    {
      "id": "src_d12fdfc2822b4143",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA cash 2027-Q2",
      "tier": "S",
      "published_at": "2026-07-26T00:00:00Z"
    },
    {
      "id": "src_fc12edf204d9424e",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA revenue 2027-Q2",
      "tier": "S",
      "published_at": "2026-07-26T00:00:00Z"
    },
    {
      "id": "src_113acb21a4974c5c",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA operating_income 2027-Q1",
      "tier": "S",
      "published_at": "2026-04-26T00:00:00Z"
    },
    {
      "id": "src_31ebb57e86824624",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA net_income 2027-Q1",
      "tier": "S",
      "published_at": "2026-04-26T00:00:00Z"
    },
    {
      "id": "src_b08500f5e0cb4576",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA eps 2027-Q1",
      "tier": "S",
      "published_at": "2026-04-26T00:00:00Z"
    },
    {
      "id": "src_53eb348f49f04ab8",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA gross_profit 2027-Q1",
      "tier": "S",
      "published_at": "2026-04-26T00:00:00Z"
    },
    {
      "id": "src_a9b71206e21e45af",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA cash 2027-Q1",
      "tier": "S",
      "published_at": "2026-04-26T00:00:00Z"
    },
    {
      "id": "src_41a8bbc0b86247c4",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA revenue 2027-Q1",
      "tier": "S",
      "published_at": "2026-04-26T00:00:00Z"
    },
    {
      "id": "src_4b5470824a7844b1",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA revenue 2026-Q2",
      "tier": "S",
      "published_at": "2025-07-27T00:00:00Z"
    },
    {
      "id": "src_d81b4a4ff8164fd6",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA operating_income 2026-Q2",
      "tier": "S",
      "published_at": "2025-07-27T00:00:00Z"
    },
    {
      "id": "src_e27f3ed639ee46be",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA net_income 2026-Q2",
      "tier": "S",
      "published_at": "2025-07-27T00:00:00Z"
    },
    {
      "id": "src_b2b44ebeed5a4fda",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA eps 2026-Q2",
      "tier": "S",
      "published_at": "2025-07-27T00:00:00Z"
    },
    {
      "id": "src_c9cc6590196f45a3",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA gross_profit 2026-Q2",
      "tier": "S",
      "published_at": "2025-07-27T00:00:00Z"
    },
    {
      "id": "src_68c20d410d7849f3",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/",
      "publisher": "sec",
      "title": "NASDAQ:NVDA cash 2026-Q2",
      "tier": "S",
      "published_at": "2025-07-27T00:00:00Z"
    },
    {
      "id": "src_d417a055d4924366",
      "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/nvda-20260726.htm",
      "publisher": "SEC EDGAR",
      "title": "10-Q",
      "tier": "S",
      "published_at": "2026-08-26T20:36:00Z"
    }
  ],
  "data_as_of": "2026-09-21T01:57:04.209129Z",
  "blocking_reasons": [],
  "missing_data": []
}
```