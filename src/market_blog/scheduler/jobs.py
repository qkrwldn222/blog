"""스케줄 정의 (설계서 §45).

V1 은 자체 데몬을 돌리지 않는다. **OS 스케줄러(cron/launchd)에 맡긴다.**

    07:00  미국장 마감 요약 / Crypto overnight
    16:30  국내 증시 마감 후
    22:00  미국장 프리뷰

자체 데몬을 만들면 프로세스 감시·재시작·로그 회전을 전부 우리가 떠안게 된다.
OS 스케줄러는 그걸 이미 한다. 우리는 **언제 무엇을 돌릴지 정의하고,
그에 맞는 crontab/plist 를 만들어주는 것**까지만 한다.

시각은 `config/app.yaml` 의 `scheduler.runs` 에서 읽는다.
"""

from __future__ import annotations

import shlex
import sys
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from market_blog.config import PROJECT_ROOT, AppConfig, get_config


@dataclass(frozen=True)
class ScheduledRun:
    """하루 중 한 번의 실행."""

    at: time
    description: str
    market: str = "all"

    @property
    def cron_expression(self) -> str:
        """`분 시 * * *` — 매일 실행."""
        return f"{self.at.minute} {self.at.hour} * * *"

    @property
    def label(self) -> str:
        return f"{self.at.hour:02d}{self.at.minute:02d}"

    def command(self, executable: Path) -> str:
        parts = [str(executable), "daily"]
        if self.market != "all":
            parts += ["--market", self.market]
        return " ".join(shlex.quote(p) for p in parts)


def scheduled_runs(config: AppConfig | None = None) -> list[ScheduledRun]:
    cfg = config or get_config()
    scheduler = cfg.get("app.scheduler") or {}
    runs: list[ScheduledRun] = []

    for raw in scheduler.get("runs") or []:
        at = _parse_time(raw.get("at", "07:00"))
        runs.append(
            ScheduledRun(
                at=at,
                description=str(raw.get("description", "")),
                market=str(raw.get("market", "all")),
            )
        )
    return sorted(runs, key=lambda r: r.at)


def is_enabled(config: AppConfig | None = None) -> bool:
    return bool(((config or get_config()).get("app.scheduler") or {}).get("enabled", False))


def executable_path() -> Path:
    """현재 가상환경의 `market-blog` 경로.

    cron 은 PATH 가 거의 비어 있다 — 절대 경로가 아니면 실행되지 않는다.
    """
    candidate = Path(sys.executable).parent / "market-blog"
    return candidate if candidate.exists() else Path("market-blog")


def crontab_lines(config: AppConfig | None = None) -> list[str]:
    """`crontab -e` 에 붙여 넣을 내용."""
    cfg = config or get_config()
    executable = executable_path()
    timezone = str(cfg.get("app.app.timezone_display", "Asia/Seoul"))

    lines = [
        "# market-blog — 하루치 파이프라인",
        "# 생성: market-blog schedule --show",
        f"CRON_TZ={timezone}",
        # cron 은 PATH 가 비어 있다. 로그는 파일로 남긴다.
        'MAILTO=""',
    ]
    for run in scheduled_runs(cfg):
        log = PROJECT_ROOT / "data" / f"daily-{run.label}.log"
        comment = f"# {run.description}" if run.description else ""
        if comment:
            lines.append(comment)
        lines.append(
            f"{run.cron_expression} cd {shlex.quote(str(PROJECT_ROOT))} && "
            f"{run.command(executable)} >> {shlex.quote(str(log))} 2>&1"
        )
    return lines


def launchd_plist(run: ScheduledRun, config: AppConfig | None = None) -> str:
    """macOS 용 launchd 정의.

    cron 과 달리 **맥이 잠들어 있던 시간의 실행을 깨어난 뒤 한 번 보충**한다.
    노트북에서 돌린다면 이쪽이 낫다.
    """
    cfg = config or get_config()
    executable = executable_path()
    label = f"com.market-blog.daily.{run.label}"
    log = PROJECT_ROOT / "data" / f"daily-{run.label}.log"
    timezone = str(cfg.get("app.app.timezone_display", "Asia/Seoul"))

    arguments = ["daily"] + ([] if run.market == "all" else ["--market", run.market])
    argument_xml = "\n".join(
        f"        <string>{value}</string>" for value in [str(executable), *arguments]
    )

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{label}</string>
    <key>ProgramArguments</key>
    <array>
{argument_xml}
    </array>
    <key>WorkingDirectory</key>
    <string>{PROJECT_ROOT}</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>TZ</key>
        <string>{timezone}</string>
    </dict>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>{run.at.hour}</integer>
        <key>Minute</key>
        <integer>{run.at.minute}</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>{log}</string>
    <key>StandardErrorPath</key>
    <string>{log}</string>
</dict>
</plist>
"""


def _parse_time(raw: str) -> time:
    hour, _, minute = str(raw).partition(":")
    return time(int(hour), int(minute or 0))
