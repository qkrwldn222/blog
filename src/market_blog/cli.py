"""market-blog CLI.

Step 1 에서는 명령 뼈대와 config/secrets 확인만 동작한다.
아직 구현되지 않은 단계는 `NotImplementedYet` 로 어떤 Step 에서 채워지는지 알려준다.
"""

from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import typer
from rich.console import Console
from rich.table import Table

from market_blog import __version__
from market_blog.config import get_config, get_secrets

SEOUL = ZoneInfo("Asia/Seoul")

app = typer.Typer(
    name="market-blog",
    help="시장 데이터 기반 블로그 콘텐츠 생성기",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _resolve_market(market: str):  # noqa: ANN202
    """CLI 의 시장 이름을 도메인 enum 으로. 알 수 없으면 종료한다."""
    from market_blog.collectors.assets import MARKET_KEYS

    if market == "all":
        return None
    resolved = MARKET_KEYS.get(market.lower())
    if resolved is None:
        console.print(f"[red]알 수 없는 시장[/red] — {market}")
        raise typer.Exit(code=1)
    return resolved


def _print_outcome(outcome) -> None:  # noqa: ANN001 - PipelineOutcome
    """생성 결과를 사람이 읽는 형태로."""
    published = outcome.published
    report = outcome.report

    if published.is_ready:
        console.print(f"  [green]READY[/green] 신뢰도 {report.confidence:.2f} — {published.path}")
    else:
        reason = report.reject_reason.value if report and report.reject_reason else "UNKNOWN"
        console.print(f"  [red]REJECTED[/red] {reason} — {published.path}")
        for problem in report.problems() if report else []:
            console.print(f"    [dim]{problem}[/dim]")

    if outcome.write and outcome.write.review.rejected:
        console.print(f"  [yellow]코멘트 {len(outcome.write.review.rejected)}건 제외[/yellow]")
        for _, violation in outcome.write.review.rejected:
            console.print(f"    [dim]{violation}[/dim]")

    if outcome.seo and outcome.seo.rejections:
        console.print("  [yellow]SEO 결과 폐기[/yellow] — 원래 제목 유지")
        for rejection in outcome.seo.rejections:
            console.print(f"    [dim]{rejection}[/dim]")


def _pending(where: str, what: str) -> None:
    """아직 만들지 않은 기능임을 알리고, 설계서 어디를 보면 되는지 짚어준다."""
    console.print(f"[yellow]미구현[/yellow] — {what} (BLOG_PROJECT.md {where})")
    raise typer.Exit(code=2)


@app.command()
def version() -> None:
    """버전 출력."""
    console.print(f"market-blog {__version__}")


@app.command()
def config() -> None:
    """로드된 설정과 API Key 보유 여부를 확인한다 (키 값은 출력하지 않는다)."""
    cfg = get_config()

    table = Table(title="설정", show_header=True, header_style="bold")
    table.add_column("항목")
    table.add_column("값")
    table.add_row("database_url", str(cfg.get("app.app.database_url")))
    table.add_row(
        "timezone",
        f"저장 {cfg.get('app.app.timezone_internal')} / 표시 {cfg.get('app.app.timezone_display')}",
    )
    table.add_row("활성 시장", ", ".join(cfg.enabled_markets()) or "-")
    table.add_row("활성 Provider", ", ".join(cfg.enabled_providers()) or "-")
    table.add_row("하루 최대 글 수", str(cfg.get("app.article.max_articles_per_day")))
    table.add_row("최소 출처 수", str(cfg.get("app.article.minimum_sources")))
    table.add_row("중복 SKIP 임계값", str(cfg.get("scoring.duplicate.semantic_skip_threshold")))
    style = cfg.get("writing.writing.commentary_style")
    render = cfg.get("writing.writing.comment_render_style")
    table.add_row("commentary", f"{style} / style {render}")
    console.print(table)

    keys = Table(title="API Key", show_header=True, header_style="bold")
    keys.add_column("이름")
    keys.add_column("상태")
    for name, present in get_secrets().available().items():
        keys.add_row(name, "[green]설정됨[/green]" if present else "[dim]없음[/dim]")
    console.print(keys)


@app.command()
def providers() -> None:
    """Provider 별 사용 가능 여부를 확인한다 (키 값은 출력하지 않는다)."""
    from market_blog.providers import Capability, build_registry, inspect_providers

    table = Table(title="Provider", show_header=True, header_style="bold")
    table.add_column("이름")
    table.add_column("상태")
    table.add_column("사유")
    for status in inspect_providers():
        if status.ready:
            mark = "[green]사용 가능[/green]"
        elif status.enabled:
            mark = "[yellow]키 없음[/yellow]"
        else:
            mark = "[dim]비활성[/dim]"
        detail = ", ".join(status.missing_secrets) or status.reason
        table.add_row(status.name, mark, detail)
    console.print(table)

    registry = build_registry()
    if len(registry) == 0:
        console.print(
            "[dim]등록된 Adapter 없음 — Step 4~5 에서 구현한다. "
            "개발 중에는 FixtureProvider 로 대체한다.[/dim]"
        )
        return

    caps = Table(title="Capability 라우팅", show_header=True, header_style="bold")
    caps.add_column("기능")
    caps.add_column("담당 Provider")
    for capability in Capability:
        names = [p.name for p in registry.for_capability(capability)]
        caps.add_row(capability.value, ", ".join(names) or "[dim]없음[/dim]")
    console.print(caps)
    registry.close()


@app.command()
def doctor() -> None:
    """운영 전 점검 — 지금 설정으로 무엇이 되고 무엇이 막히는지."""
    from datetime import timedelta

    from market_blog.collectors.assets import MARKET_KEYS
    from market_blog.domain.base import utcnow
    from market_blog.domain.enums import Market
    from market_blog.intelligence import is_market_open, is_stale
    from market_blog.providers import inspect_providers
    from market_blog.repository import AssetRepository, session_scope

    cfg = get_config()
    now = utcnow()
    problems: list[str] = []

    # 1. Provider
    table = Table(title="1. Provider", show_header=True, header_style="bold")
    table.add_column("이름")
    table.add_column("상태")
    table.add_column("영향")
    for status in inspect_providers(cfg):
        if status.ready:
            table.add_row(status.name, "[green]사용 가능[/green]", "")
        elif status.enabled:
            missing = ", ".join(status.missing_secrets)
            table.add_row(status.name, "[yellow]키 없음[/yellow]", f"{missing} 없이는 수집 불가")
            problems.append(f"{status.name}: {missing} 를 .env 에 넣어야 수집된다")
        else:
            table.add_row(status.name, "[dim]비활성[/dim]", "")
    console.print(table)

    if not get_secrets().anthropic_api_key:
        problems.append("ANTHROPIC_API_KEY 가 없다 — 글이 생성되지 않는다")
        console.print("[yellow]ANTHROPIC_API_KEY 없음[/yellow] — 글 생성 불가\n")

    # 2. 시장별 시세 Provider 유무
    quotes = Table(title="2. 시장별 시세", show_header=True, header_style="bold")
    quotes.add_column("시장")
    quotes.add_column("장 상태")
    quotes.add_column("시세 Provider")
    from market_blog.providers import Capability, build_registry

    registry = build_registry(cfg)
    price_providers = {p.name for p in registry.for_capability(Capability.QUOTE)}
    registry.close()

    for key, market in MARKET_KEYS.items():
        open_now = is_market_open(market, now, cfg)
        covered = (
            "upbit" in price_providers if key == "crypto" else bool(price_providers - {"upbit"})
        )
        quotes.add_row(
            key,
            "[green]장중[/green]" if open_now else "[dim]장 마감[/dim]",
            "[green]있음[/green]" if covered else "[red]없음[/red]",
        )
        if not covered:
            problems.append(f"{key}: 시세 Provider 가 없어 가격 이벤트가 생기지 않는다")
    console.print(quotes)

    # 3. watchlist 코드 매핑
    with session_scope() as session:
        from market_blog.collectors.assets import sync_watchlist

        assets = sync_watchlist(session, cfg)
        missing_codes = Table(title="3. Provider 코드 매핑", show_header=True, header_style="bold")
        missing_codes.add_column("자산")
        missing_codes.add_column("이름")
        missing_codes.add_column("코드")
        for asset in assets:
            codes = asset.provider_codes or {}
            needs_code = asset.market.value in ("KOREA", "US")
            if needs_code and not codes:
                missing_codes.add_row(asset.id, asset.name, "[red]없음 — 공시 수집 불가[/red]")
                problems.append(f"{asset.id}: provider_codes 가 비어 공시를 가져올 수 없다")
            else:
                rendered = ", ".join(f"{k}={v}" for k, v in codes.items()) or "[dim]불필요[/dim]"
                missing_codes.add_row(asset.id, asset.name, rendered)
        console.print(missing_codes)

        counts = AssetRepository(session).count()

    # 4. 신선도 설정이 실제로 어떻게 동작하는지
    freshness = Table(title="4. 시세 신선도 판정", show_header=True, header_style="bold")
    freshness.add_column("상황")
    freshness.add_column("시세 시각")
    freshness.add_column("판정")
    half_life = cfg.get("scoring.freshness_half_life_min.quote", 30)

    from market_blog.intelligence import MarketSession

    cases: list[tuple[Market, str, object]] = []
    for key in ("us", "korea"):
        market = MARKET_KEYS[key]
        session_hours = MarketSession.from_config(market, cfg)
        last_close = session_hours.last_close(now)
        label = "장중" if session_hours.is_open(now) else "장 마감"
        cases.append((market, f"{key} 마지막 종가 ({label})", last_close))
        cases.append((market, f"{key} 직전 거래일 종가", last_close - timedelta(days=1)))

    crypto = MARKET_KEYS["crypto"]
    cases.append((crypto, "코인 10분 전 시세", now - timedelta(minutes=10)))
    cases.append((crypto, "코인 6시간 전 시세", now - timedelta(hours=6)))

    for market, label, moment in cases:
        stale = is_stale("quote", moment, now=now, config=cfg, market=market)
        freshness.add_row(
            label,
            moment.astimezone(SEOUL).strftime("%m-%d %H:%M KST"),
            "[red]STALE[/red]" if stale else "[green]사용 가능[/green]",
        )
    console.print(freshness)
    console.print(
        f"[dim]현재가 half-life: {half_life}분. 장이 닫혀 있으면 마지막 마감 시각을 "
        f"기준으로 잰다 (config/scoring.yaml, config/markets.yaml 의 session).[/dim]\n"
    )

    # 5. 요약
    console.print(f"[dim]DB: 자산 {counts}건[/dim]")
    if problems:
        console.print(f"\n[yellow]확인할 것 {len(problems)}건[/yellow]")
        for item in problems:
            console.print(f"  · {item}")
    else:
        console.print("\n[green]점검 통과 — 바로 운영 가능하다.[/green]")


@app.command("dart-code")
def dart_code(
    query: str = typer.Argument(..., help="종목코드(005930) 또는 회사명(SK하이닉스)"),
) -> None:
    """DART 고유번호를 조회한다 — config/markets.yaml 의 codes.dart 에 넣을 값.

    추측해서 넣으면 다른 회사의 공시를 가져온다. 반드시 여기서 확인한다.
    """
    from market_blog.config import resolve_secret
    from market_blog.providers.dart_codes import (
        fetch_corp_codes,
        find_by_stock_code,
        search_by_name,
    )
    from market_blog.providers.errors import ProviderError

    api_key = resolve_secret("DART_API_KEY")
    if not api_key:
        console.print("[red]DART_API_KEY 가 없다[/red] — .env 에 키를 넣어야 조회할 수 있다.")
        raise typer.Exit(code=1)

    console.print("[dim]DART 고유번호 목록을 받는 중… (수십 MB, 처음엔 오래 걸린다)[/dim]")
    try:
        codes = fetch_corp_codes(api_key)
    except ProviderError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if query.strip().isdigit():
        found = find_by_stock_code(codes, query)
        matches = [found] if found else []
    else:
        matches = search_by_name(codes, query)

    if not matches:
        console.print(f"[yellow]찾지 못했다[/yellow] — {query}")
        raise typer.Exit(code=1)

    table = Table(title=f"DART 고유번호 — {query}", show_header=True, header_style="bold")
    table.add_column("corp_code")
    table.add_column("회사명")
    table.add_column("종목코드")
    for item in matches:
        table.add_row(item.corp_code, item.corp_name, item.stock_code or "[dim]비상장[/dim]")
    console.print(table)
    console.print("\n[dim]config/markets.yaml 의 codes 에 아래처럼 넣는다:[/dim]")
    console.print(f'[dim]        codes:\n          dart: "{matches[0].corp_code}"[/dim]')


@app.command()
def scan(
    market: str = typer.Option("all", help="korea | us | crypto | all"),
    fixtures: bool = typer.Option(
        False, "--fixtures", help="실제 API 를 쓰지 않고 저장된 fixture 로만 스캔한다"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="건너뛴 항목을 모두 출력"),
) -> None:
    """시장을 스캔해 시세/공시를 수집하고 이벤트를 탐지한다."""
    from market_blog.collectors import run_scan
    from market_blog.providers.codes import RepositoryCodeResolver
    from market_blog.providers.registry import build_registry
    from market_blog.repository import session_scope

    with session_scope() as session:
        registry = build_registry(
            resolver=RepositoryCodeResolver(session),
            fixture_only=fixtures,
        )
        if len(registry) == 0:
            console.print(
                "[red]사용 가능한 Provider 가 없다[/red] — `market-blog providers` 로 확인하거나 "
                "`--fixtures` 로 실행한다."
            )
            raise typer.Exit(code=1)

        console.print(f"[dim]Provider: {', '.join(p.name for p in registry.all())}[/dim]")
        report = run_scan(session, registry, market)
        registry.close()

    for line in report.summary_lines():
        console.print(line)

    if not report.skipped:
        return

    console.print(f"\n[yellow]건너뜀 {len(report.skipped)}건[/yellow]")
    shown = report.skipped if verbose else report.skipped[:5]
    for item in shown:
        console.print(f"  [dim]{item}[/dim]")
    if not verbose and len(report.skipped) > len(shown):
        console.print(f"  [dim]… 외 {len(report.skipped) - len(shown)}건 (-v 로 전체 확인)[/dim]")


@app.command()
def topics(
    limit: int = typer.Option(20, help="출력할 후보 수"),
    market: str = typer.Option("all", help="korea | us | crypto | all"),
    days: int = typer.Option(3, help="후보를 만들 사건 조회 구간(일)"),
    explain: bool = typer.Option(False, "--explain", help="점수 구성요소를 함께 출력"),
) -> None:
    """현재 글 후보와 TopicScore 를 출력한다 (투자 점수가 아니라 콘텐츠 가치 점수)."""
    from market_blog.intelligence import generate_candidates, score_candidates
    from market_blog.repository import session_scope

    wanted = _resolve_market(market)

    with session_scope() as session:
        candidates = generate_candidates(session, lookback_days=days, market=wanted)
        if not candidates:
            console.print(
                f"[dim]최근 {days}일 내 글감이 없다. `market-blog scan` 을 먼저 실행한다.[/dim]"
            )
            return
        scored = score_candidates(session, candidates)[:limit]

    table = Table(title="Today's Topics", show_header=True, header_style="bold")
    table.add_column("점수", justify="right")
    table.add_column("자산")
    table.add_column("유형")
    table.add_column("제목")
    table.add_column("판정")
    table.add_column("중복")

    action_color = {
        "AUTO_DRAFT": "green",
        "CANDIDATE": "cyan",
        "BACKLOG": "yellow",
        "SKIP": "dim",
    }
    for topic in scored:
        color = action_color.get(topic.action, "white")
        duplicate = topic.verdict.decision.value
        table.add_row(
            f"[{color}]{topic.score:.0f}[/{color}]",
            topic.asset_id,
            topic.article_type.value,
            topic.title,
            f"[{color}]{topic.action}[/{color}]",
            duplicate if duplicate != "NEW" else "[dim]NEW[/dim]",
        )
    console.print(table)

    if not explain:
        return

    for topic in scored:
        parts = " ".join(f"{k}={v:.2f}" for k, v in topic.breakdown.items())
        console.print(f"[dim]{topic.asset_id} {topic.score:.1f} — {parts}[/dim]")
        if topic.verdict.reason:
            console.print(f"[dim]  중복판정: {topic.verdict.reason}[/dim]")


@app.command()
def research(
    symbol: str = typer.Argument(..., help="예: NVDA"),
    days: int = typer.Option(3, help="사건 조회 구간(일)"),
    json_out: bool = typer.Option(False, "--json", help="Writer 에게 갈 JSON 그대로 출력"),
) -> None:
    """선정된 글감의 Research Pack 을 만들어 확인한다 (Writer 가 받을 유일한 입력)."""
    from market_blog.intelligence import generate_candidates, score_candidates
    from market_blog.repository import AssetRepository, session_scope
    from market_blog.research import build_research_pack

    with session_scope() as session:
        assets = AssetRepository(session)
        asset = assets.get_by_symbol(symbol) or assets.get(symbol)
        if asset is None:
            console.print(f"[red]없음[/red] — {symbol}. `market-blog scan` 을 먼저 실행한다.")
            raise typer.Exit(code=1)

        topics = [
            t
            for t in score_candidates(session, generate_candidates(session, lookback_days=days))
            if t.asset_id == asset.id
        ]
        if not topics:
            console.print(f"[dim]최근 {days}일 내 {asset.id} 글감이 없다.[/dim]")
            raise typer.Exit(code=1)

        pack = build_research_pack(session, topics[0])

    if json_out:
        console.print_json(pack.to_prompt_json())
        return

    console.print(f"[bold]{pack.topic.title}[/bold]")
    console.print(
        f"{pack.asset.id} / {pack.topic.article_type.value} / score {pack.topic.score:.0f} "
        f"/ 중복 {pack.topic.duplicate_decision}"
    )
    if pack.is_writable:
        console.print("[green]작성 가능[/green]")
    else:
        console.print(f"[red]작성 차단[/red] — {', '.join(r.value for r in pack.blocking_reasons)}")

    sections = Table(show_header=True, header_style="bold")
    sections.add_column("섹션")
    sections.add_column("내용", overflow="fold")
    if pack.current_market.price is not None:
        stale = " [red](낡음)[/red]" if pack.current_market.is_stale else ""
        rate = (
            f" ({pack.current_market.change_rate:+.2%})"
            if pack.current_market.change_rate is not None
            else ""
        )
        sections.add_row(
            "현재 시세",
            f"{pack.current_market.price:,} {pack.current_market.currency}{rate}"
            f" @ {pack.current_market.as_of}{stale}",
        )
    for line in pack.financial_changes.major_changes:
        sections.add_row("주요 변화", line)
    for line in pack.price_reaction.statements:
        sections.add_row("시장 반응", line)
    for item in pack.positive_evidence:
        sections.add_row("[green]긍정 근거[/green]", item.text)
    for item in pack.negative_evidence:
        sections.add_row("[yellow]주의 근거[/yellow]", item.text)
    for item in pack.unknowns:
        sections.add_row("[dim]확인 필요[/dim]", item.text)
    if pack.previous_article_summary:
        sections.add_row("이전 글", pack.previous_article_summary)
    sections.add_row("Fact", f"{len(pack.facts)}건")
    sections.add_row(
        "출처", f"{len(pack.sources)}건 (1차 {'있음' if pack.has_primary_source else '없음'})"
    )
    console.print(sections)

    if pack.is_one_sided:
        console.print("[yellow]주의[/yellow] — 한쪽 근거만 있다. 글이 편향되지 않게 볼 것.")


@app.command()
def generate(
    market: str = typer.Option("all", help="korea | us | crypto | all"),
    count: int = typer.Option(5, help="생성할 글 수"),
    days: int = typer.Option(3, help="사건 조회 구간(일)"),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="LLM 을 호출하지 않고 무엇을 쓸지만 출력"
    ),
) -> None:
    """상위 후보로 글을 생성하고 팩트체크까지 수행한다 (output/ready | rejected)."""
    from market_blog.intelligence import generate_candidates, score_candidates
    from market_blog.llm import ClaudeClient, LLMUnavailableError
    from market_blog.repository import session_scope
    from market_blog.research import build_research_pack
    from market_blog.writing import ArticlePipeline

    cfg = get_config()
    wanted = _resolve_market(market)

    with session_scope() as session:
        candidates = generate_candidates(session, lookback_days=days, market=wanted)
        topics = [t for t in score_candidates(session, candidates) if t.is_writable][:count]
        if not topics:
            console.print("[dim]작성할 만한 후보가 없다. `market-blog topics` 로 확인한다.[/dim]")
            return

        packs = [(t, build_research_pack(session, t)) for t in topics]

        table = Table(title="생성 대상", show_header=True, header_style="bold")
        table.add_column("자산")
        table.add_column("유형")
        table.add_column("제목")
        table.add_column("상태")
        for topic, pack in packs:
            state = (
                "[green]작성 가능[/green]"
                if pack.is_writable
                else "[red]" + ", ".join(r.value for r in pack.blocking_reasons) + "[/red]"
            )
            table.add_row(topic.asset_id, pack.topic.article_type.value, topic.title, state)
        console.print(table)

        if dry_run:
            console.print("[dim]--dry-run — LLM 을 호출하지 않았다.[/dim]")
            return

        client = ClaudeClient.from_config(cfg)
        pipeline = ArticlePipeline(client, cfg)
        ready = rejected = 0

        for topic, pack in packs:
            if not pack.is_writable:
                continue
            console.print(f"[dim]작성 중: {topic.title}[/dim]")

            try:
                outcome = pipeline.run(session, pack)
            except LLMUnavailableError as exc:
                console.print(f"[red]{exc}[/red]")
                raise typer.Exit(code=1) from exc

            if outcome.published is None:
                for error in outcome.errors:
                    console.print(f"  [red]거부[/red] {error}")
                continue
            if outcome.is_ready:
                ready += 1
            else:
                rejected += 1
            _print_outcome(outcome)

        console.print(f"\nREADY {ready}건, REJECTED {rejected}건")
        if getattr(client, "calls", None):
            console.print(f"[dim]{client.usage_summary()}[/dim]")


@app.command("db-init")
def db_init() -> None:
    """스키마를 생성한다 (Alembic 최신 리비전까지 반영된 상태여야 한다)."""
    from market_blog.repository.db import create_all, database_url

    create_all()
    console.print(f"[green]완료[/green] — {database_url()}")


@app.command()
def asset(symbol: str) -> None:
    """종목/코인의 Market DNA 를 확인한다."""
    from market_blog.repository import (
        AssetRepository,
        EventRepository,
        PriceRepository,
        session_scope,
    )

    with session_scope() as session:
        found = AssetRepository(session).get_by_symbol(symbol) or AssetRepository(session).get(
            symbol
        )
        if found is None:
            console.print(f"[red]없음[/red] — {symbol}. `market-blog scan` 이후 다시 시도한다.")
            raise typer.Exit(code=1)

        console.print(f"[bold]{found.id}[/bold] {found.name} ({found.market}/{found.asset_type})")

        prices = PriceRepository(session)
        # quote 스냅샷에만 등락률이 있다. 없으면 일봉으로 내려간다.
        latest = prices.latest(found.id, interval="quote") or prices.latest(found.id)
        if latest is not None:
            rate = f"{latest.change_rate:+.2%}" if latest.change_rate is not None else "-"
            console.print(
                f"최근 시세: {latest.price} {found.currency} ({rate}) @ {latest.timestamp}"
            )
        else:
            console.print("[dim]시세 없음[/dim]")

        events = EventRepository(session).ledger(found.id, limit=10)
        if not events:
            console.print("[dim]기록된 이벤트 없음[/dim]")
            return

        table = Table(title="Event Ledger", show_header=True, header_style="bold")
        table.add_column("일자")
        table.add_column("유형")
        table.add_column("제목")
        table.add_column("중요도", justify="right")
        for e in events:
            table.add_row(
                e.event_at.strftime("%Y-%m-%d"), e.type.value, e.title, f"{e.importance_score:.2f}"
            )
        console.print(table)


@app.command()
def article(
    symbol: str = typer.Option(..., help="예: NVDA"),
    type: str = typer.Option("what_changed", help="article type (예: what_changed, earnings)"),
    days: int = typer.Option(7, help="사건 조회 구간(일)"),
) -> None:
    """종목과 글 유형을 직접 지정해 한 편 작성한다."""
    from market_blog.domain.enums import ArticleType
    from market_blog.intelligence import generate_candidates, score_candidates
    from market_blog.llm import ClaudeClient, LLMUnavailableError
    from market_blog.repository import AssetRepository, session_scope
    from market_blog.research import build_research_pack
    from market_blog.writing import ArticlePipeline

    cfg = get_config()
    try:
        article_type = ArticleType(type.upper())
    except ValueError:
        valid = ", ".join(t.value.lower() for t in ArticleType)
        console.print(f"[red]알 수 없는 글 유형[/red] — {type}\n[dim]가능: {valid}[/dim]")
        raise typer.Exit(code=1) from None

    with session_scope() as session:
        assets = AssetRepository(session)
        asset = assets.get_by_symbol(symbol) or assets.get(symbol)
        if asset is None:
            console.print(f"[red]없음[/red] — {symbol}. `market-blog scan` 을 먼저 실행한다.")
            raise typer.Exit(code=1)

        topics = [
            t
            for t in score_candidates(session, generate_candidates(session, lookback_days=days))
            if t.asset_id == asset.id
        ]
        if not topics:
            console.print(f"[dim]최근 {days}일 내 {asset.id} 글감이 없다.[/dim]")
            raise typer.Exit(code=1)

        topic = topics[0]
        # 사용자가 유형을 지정했으므로 자동 판정을 덮어쓴다.
        topic.article_type = article_type
        pack = build_research_pack(session, topic)

        if not pack.is_writable:
            reasons = ", ".join(r.value for r in pack.blocking_reasons)
            console.print(f"[red]작성 차단[/red] — {reasons}")
            raise typer.Exit(code=1)

        try:
            outcome = ArticlePipeline(ClaudeClient.from_config(cfg), cfg).run(session, pack)
        except LLMUnavailableError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from exc

        if outcome.published is None:
            for error in outcome.errors:
                console.print(f"[red]거부[/red] {error}")
            raise typer.Exit(code=1)
        _print_outcome(outcome)


@app.command()
def review(path: str) -> None:
    """생성된 글의 검증 결과를 확인한다 — 어느 문장이 어느 Fact 에 기댔는지."""
    from market_blog.repository import ArticleRepository, session_scope

    with session_scope() as session:
        articles = ArticleRepository(session)
        target = next(
            (
                a
                for a in articles.list()
                if a.output_path and a.output_path.endswith(Path(path).name)
            ),
            None,
        )
        if target is None:
            console.print(
                f"[red]기록 없음[/red] — {path}. `market-blog generate` 로 만든 글만 조회된다."
            )
            raise typer.Exit(code=1)

        color = "green" if target.status.value == "READY" else "red"
        console.print(f"[bold]{target.title}[/bold]")
        console.print(
            f"{target.id} / {target.article_type.value} / "
            f"[{color}]{target.status.value}[/{color}]"
            + (f" ({target.reject_reason.value})" if target.reject_reason else "")
        )
        if target.confidence is not None:
            console.print(f"신뢰도: {target.confidence:.2f}")

        table = Table(title="Article Fact Map", show_header=True, header_style="bold")
        table.add_column("문장", justify="right")
        table.add_column("섹션")
        table.add_column("근거 Fact", overflow="fold")
        for entry in target.fact_map or []:
            table.add_row(
                str(entry.get("sentence_id", "")),
                str(entry.get("section", "")),
                ", ".join(entry.get("fact_ids", [])) or "[dim]-[/dim]",
            )
        console.print(table)

        console.print(f"연결된 Fact {len(target.facts)}건 / 출처 {len(target.sources)}건")
        for source in target.sources:
            console.print(
                f"  [dim][{source.source_tier.value}] {source.publisher} — {source.url}[/dim]"
            )


@app.command()
def export(
    publish_them: bool = typer.Option(
        False, "--publish", help="READY 글을 published/ 로 옮기고 상태를 PUBLISHED 로 바꾼다"
    ),
) -> None:
    """작성 완료된 글을 확인하고, 확인이 끝나면 발행 처리한다."""
    import shutil

    from market_blog.domain.base import utcnow
    from market_blog.domain.enums import ArticleStatus
    from market_blog.repository import ArticleRepository, session_scope

    with session_scope() as session:
        repo = ArticleRepository(session)
        ready = repo.by_status(ArticleStatus.READY)
        if not ready:
            console.print("[dim]발행 대기 중인 글이 없다.[/dim]")
            return

        table = Table(title="output/ready", show_header=True, header_style="bold")
        table.add_column("신뢰도", justify="right")
        table.add_column("시장")
        table.add_column("유형")
        table.add_column("제목")
        table.add_column("파일", overflow="fold")
        for item in ready:
            table.add_row(
                f"{item.confidence:.2f}" if item.confidence is not None else "-",
                item.market.value,
                item.article_type.value,
                item.title,
                Path(item.output_path).name if item.output_path else "-",
            )
        console.print(table)

        if not publish_them:
            console.print(f"\n{len(ready)}건 대기 — 내용 확인 후 아래로 발행한다.")
            console.print("[dim]market-blog export --publish[/dim]")
            return

        moved = 0
        for item in ready:
            if not item.output_path:
                continue
            source = Path(item.output_path)
            if not source.exists():
                console.print(f"[yellow]파일 없음[/yellow] — {source}")
                continue
            target_dir = source.parent.parent / "published"
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / source.name
            shutil.move(str(source), str(target))

            item.status = ArticleStatus.PUBLISHED
            item.published_at = utcnow()
            item.output_path = str(target)
            moved += 1
            console.print(f"  [green]발행[/green] {target}")

        console.print(f"\n{moved}건 발행 처리")


@app.command()
def backlog(
    build: int = typer.Option(10, help="생성할 Evergreen 후보 수"),
) -> None:
    """Evergreen 글 후보를 미리 만들어 둔다."""
    _pending("§53 Evergreen Queue", f"실시간 소재가 없을 때 쓸 글 후보 {build}개 생성")


@app.command()
def daily(
    market: str = typer.Option("all", help="korea | us | crypto | all"),
    skip_scan: bool = typer.Option(False, "--skip-scan", help="수집을 건너뛰고 기존 데이터로"),
    fixtures: bool = typer.Option(False, "--fixtures", help="실제 API 대신 fixture 로 수집"),
) -> None:
    """하루치 전체 파이프라인 — 수집부터 검증된 글까지 한 번에."""
    from market_blog.llm import ClaudeClient, LLMUnavailableError
    from market_blog.providers.codes import RepositoryCodeResolver
    from market_blog.providers.registry import build_registry
    from market_blog.repository import session_scope
    from market_blog.scheduler import DailyRunner

    cfg = get_config()
    _resolve_market(market)  # 잘못된 시장 이름이면 여기서 끝난다

    try:
        client = ClaudeClient.from_config(cfg)
    except LLMUnavailableError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    with session_scope() as session:
        registry = None
        if not skip_scan:
            registry = build_registry(
                resolver=RepositoryCodeResolver(session), fixture_only=fixtures
            )
            if len(registry) == 0:
                console.print("[yellow]사용 가능한 Provider 가 없다[/yellow] — 수집을 건너뛴다.")
                registry = None

        console.print("[dim]Daily pipeline 시작…[/dim]\n")
        report = DailyRunner(client, cfg).run(
            session, registry, market=market, skip_scan=skip_scan or registry is None
        )
        if registry is not None:
            registry.close()

    _print_daily_report(report, client)


def _print_daily_report(report, client) -> None:  # noqa: ANN001 - DailyReport
    """설계서 §74 의 출력 형태."""
    if report.scan is not None:
        console.print("[bold]Market scan completed.[/bold]\n")

    for line in report.summary_lines():
        console.print(line)

    if report.ready:
        console.print("\n[bold green]READY:[/bold green]\n")
        for index, item in enumerate(report.ready, start=1):
            console.print(f"{index}. {item}  [dim](신뢰도 {item.confidence:.2f})[/dim]")
        console.print(f"\n[dim]{report.ready[0].path.parent}[/dim]")

    if report.rejected:
        console.print("\n[yellow]REJECTED:[/yellow]")
        for title, reason in report.rejected:
            console.print(f"  [dim]{title} — {reason}[/dim]")

    if report.underfilled:
        parts = ", ".join(f"{k} {v}개" for k, v in report.underfilled.items())
        console.print(f"\n[dim]소재 부족: {parts} — 억지로 채우지 않았다.[/dim]")

    for error in report.errors:
        console.print(f"\n[red]{error}[/red]")

    if getattr(client, "calls", None):
        console.print(f"\n[dim]{client.usage_summary()}[/dim]")


if __name__ == "__main__":  # pragma: no cover
    app()
