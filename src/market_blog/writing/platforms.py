"""플랫폼 프로필 — 네이버/티스토리의 차이를 한 곳에 모은다 (설계서 §119~126).

**사실은 바꾸지 않는다. 서사만 플랫폼별로 다르게 만든다** (§117).

    Research Pack → Verified Facts ─┬─ Naver Writer   → NAVER_POST.md
                                    └─ Tistory Writer → TISTORY_POST.md

같은 글을 복사해 붙이지 않는 이유는 검색 품질 때문만이 아니다. 두 플랫폼은
읽는 맥락이 다르다 — 네이버는 모바일에서 스크롤하며 읽고, 티스토리는 검색으로
들어와 답을 찾는다. 그래서 **중심 질문부터 다르게 잡는다**(§128).

프로필이 한 곳에 모여 있어야 Writer 프롬프트·Export 렌더러·검증이 같은 정의를 쓴다.
흩어지면 "네이버는 문단이 짧아야 한다"가 프롬프트에만 있고 검증에는 없게 된다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from market_blog.domain.enums import ArticleType, Platform

# 광고 클릭 유도 (§131). 네이버 애드포스트 기준이지만 양쪽 모두 금지한다.
AD_SOLICITATION = (
    "광고 한번",
    "광고 클릭",
    "광고 확인해",
    "광고 수익에 도움",
    "클릭 부탁",
)


@dataclass(frozen=True)
class PlatformProfile:
    """한 플랫폼의 문체·구성·산출물 규격."""

    platform: Platform
    label: str
    # §128 — 같은 팩이라도 중심 질문이 다르다
    central_question: dict[ArticleType, str]
    default_question: str
    tone: str
    writing_rules: tuple[str, ...]
    section_guide: dict[ArticleType, tuple[str, ...]]
    default_sections: tuple[str, ...]
    post_filename: str
    # 본문 옆에 함께 쓰는 파일들
    sidecar_files: tuple[str, ...] = ()
    # 모바일 가독성 기준. 0 이면 검사하지 않는다.
    max_sentences_per_paragraph: int = 0
    extra_checklist: tuple[str, ...] = field(default_factory=tuple)


NAVER = PlatformProfile(
    platform=Platform.NAVER,
    label="네이버 블로그",
    central_question={
        ArticleType.EARNINGS: "이번 실적에서 제일 눈에 들어온 건 뭘까?",
        ArticleType.WHAT_CHANGED: "지난번이랑 비교해서 뭐가 달라진 걸까?",
        ArticleType.EVENT: "오늘 이 소식, 지금 확인할 건 뭘까?",
    },
    default_question="이 소식에서 지금 확인할 건 뭘까?",
    tone="정보형 60% / 대화형 40%",
    writing_rules=(
        "모바일에서 읽는다 — 한 문단은 1~3문장으로 끊는다.",
        "초반 3문단 안에 핵심을 제시한다. 배경 설명부터 길게 쓰지 않는다.",
        "전문용어는 처음 나올 때 한 줄로 짧게 푼다.",
        "중간중간 해석을 한 문장씩 섞는다. 사실만 나열하지 않는다.",
        "제목은 검색어 나열이 아니라 사람이 클릭할 문장으로 쓴다.",
        "마지막은 '지켜볼 구간이다' 처럼 열어 둔다 — \"모른다\" 로 끝내지 않는다.",
    ),
    section_guide={
        ArticleType.EARNINGS: (
            "먼저 핵심만 보면",
            "이번에 달라진 부분",
            "이전 분기와 비교하면",
            "주가는 어떻게 반응했을까",
            "그래서 지금 뭘 보면 될까?",
            "총평",
        ),
        ArticleType.WHAT_CHANGED: (
            "먼저 핵심만 보면",
            "지난번 상황",
            "이번에 새로 나온 것",
            "숫자로 보면",
            "그래서 지금 뭘 보면 될까?",
            "총평",
        ),
    },
    default_sections=(
        "먼저 핵심만 보면",
        "무슨 일이 있었나",
        "숫자로 보면",
        "그래서 지금 뭘 보면 될까?",
        "총평",
    ),
    post_filename="NAVER_POST.md",
    sidecar_files=("title.txt", "tags.txt"),
    max_sentences_per_paragraph=3,
    extra_checklist=(
        "기계적인 말투가 심하지 않은가",
        "뉴스 복붙처럼 보이지 않는가",
        "키워드 반복이 없는가",
        "광고 유도성 문장이 없는가",
    ),
)


TISTORY = PlatformProfile(
    platform=Platform.TISTORY,
    label="티스토리",
    central_question={
        ArticleType.EARNINGS: "지난 분기와 비교하면 실제로 어떤 데이터가 바뀌었나?",
        ArticleType.WHAT_CHANGED: "이전 상태 대비 무엇이 얼마나 달라졌나?",
        ArticleType.EVENT: "이벤트 전후로 데이터가 어떻게 달라졌나?",
    },
    default_question="이 사건의 데이터는 무엇을 보여주나?",
    tone="분석형 70% / 대화형 30%",
    writing_rules=(
        "검색으로 들어온 독자가 답을 빨리 찾게 쓴다 — 제목의 질문에 앞부분에서 답한다.",
        "소제목(H2)을 명확히 나눈다. 훑어보기만 해도 구조가 보여야 한다.",
        "비교 수치는 문장보다 **표**로 제시한다.",
        "문단은 네이버보다 길어도 된다. 대신 한 문단에 한 주제만 담는다.",
        "출처 섹션을 분명히 남긴다.",
        "마지막은 다음에 확인할 기준선으로 닫는다 — \"다루지 않는다\" 로 끝내지 않는다.",
    ),
    section_guide={
        ArticleType.EARNINGS: (
            "핵심 요약",
            "이번 실적",
            "지난 분기와 비교하면 무엇이 달라졌나",
            "전년 같은 기간과 비교",
            "마진·현금흐름 변화",
            "발표 이후 주가 반응",
            "긍정적으로 볼 수 있는 데이터",
            "반대로 확인할 부분",
            "총평",
        ),
        ArticleType.WHAT_CHANGED: (
            "핵심 요약",
            "지난번 상황",
            "이번에 새로 나온 정보",
            "숫자로 보면 무엇이 달라졌나",
            "시장 반응",
            "긍정적으로 볼 수 있는 데이터",
            "조심해서 볼 데이터",
            "총평",
        ),
    },
    default_sections=(
        "핵심 요약",
        "무슨 일이 있었나",
        "숫자로 보면",
        "긍정적으로 볼 수 있는 데이터",
        "반대로 확인할 부분",
        "총평",
    ),
    post_filename="TISTORY_POST.md",
    sidecar_files=("title.txt", "description.txt", "tags.txt"),
    extra_checklist=(
        "검색 의도에 앞부분에서 답했는가",
        "표·비교가 실제로 정보를 더하는가",
        "출처가 본문 주장과 연결되는가",
    ),
)


PROFILES: dict[Platform, PlatformProfile] = {
    Platform.NAVER: NAVER,
    Platform.TISTORY: TISTORY,
}


def profile_for(platform: Platform) -> PlatformProfile:
    return PROFILES[platform]


def sections_for(profile: PlatformProfile, article_type: ArticleType) -> tuple[str, ...]:
    """글 유형별 권장 섹션. 재료가 없는 섹션은 Writer 가 뺀다."""
    return profile.section_guide.get(article_type, profile.default_sections)


def central_question(profile: PlatformProfile, article_type: ArticleType) -> str:
    return profile.central_question.get(article_type, profile.default_question)
