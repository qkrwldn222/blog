# Market Blog Generator

국내주식 · 미국주식 · 암호화폐 시장 데이터를 수집해 **출처가 추적 가능한** 블로그 글(Markdown)을 생성하는 도구.

뉴스를 요약하는 도구가 아니라, 사건과 숫자의 **변화를 기억하고 비교하는** 콘텐츠 엔진을 목표로 한다.

- **운영 준비(API 키 발급): [`docs/SETUP.md`](docs/SETUP.md)**
- 전체 설계: [`BLOG_PROJECT.md`](BLOG_PROJECT.md)
- 개발 가이드(규칙·우선순위·Step): [`CLAUDE.md`](CLAUDE.md)

## 시작하기

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env   # 필요한 API Key 입력

alembic upgrade head   # SQLite 스키마 생성
market-blog config     # 설정 / 키 보유 여부 확인
pytest
```

## 현재 상태

V1 파이프라인 완료 (Step 1~12, Step 5 KIS Adapter 제외 — 서비스 신청 필요).

```bash
market-blog doctor    # 운영 전 점검 — 무엇이 되고 무엇이 막히는지
market-blog daily     # 수집 → 글감 선정 → 작성 → 팩트체크 → output/ready/
market-blog export    # 발행 대기 목록 확인
```

소재가 없는 날을 대비해 설명글을 미리 쌓아둘 수 있다:

```bash
market-blog backlog --build 5
```

정해진 시각에 자동 실행하려면 (설치는 직접):

```bash
market-blog schedule --show      # crontab
market-blog schedule --launchd   # macOS
```

생성된 글은 사람이 확인한 뒤 `market-blog export --publish` 로 발행 처리한다.

LLM은 Claude Opus 5를 쓴다. `.env`에 `ANTHROPIC_API_KEY`가 필요하며, 없으면 `--dry-run`으로 확인한다.

## 면책

생성되는 글은 정보 제공 목적이며 투자 권유가 아니다. 매수/매도 판단, 목표가, 손절가는 생성하지 않는다.
