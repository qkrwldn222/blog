"""스케줄 정의 (Phase D).

자체 데몬을 돌리지 않는다 — OS 스케줄러에 맡기고 설정만 만들어 준다.
그래서 여기서 검증할 것은 **생성된 설정이 실제로 동작할 형태인가**다.
"""

from __future__ import annotations

from datetime import time
from pathlib import Path
from xml.etree import ElementTree

import pytest

from market_blog.config import load_config
from market_blog.scheduler import (
    ScheduledRun,
    crontab_lines,
    executable_path,
    is_enabled,
    launchd_plist,
    scheduled_runs,
)


def config():
    return load_config()


# =====================================================================
# 스케줄 정의
# =====================================================================


def test_runs_come_from_config():
    runs = scheduled_runs(config())
    assert len(runs) == 3
    assert [r.at.strftime("%H:%M") for r in runs] == ["07:00", "16:30", "22:00"]


def test_runs_are_sorted_by_time():
    runs = scheduled_runs(config())
    assert runs == sorted(runs, key=lambda r: r.at)


def test_each_run_targets_the_right_market():
    """국내 장 마감 직후에 미국장을 스캔할 이유가 없다."""
    by_time = {r.at.strftime("%H:%M"): r for r in scheduled_runs(config())}

    assert by_time["16:30"].market == "korea"
    assert by_time["22:00"].market == "us"
    assert by_time["07:00"].market == "all"


def test_scheduler_is_off_by_default():
    """설정을 켜도 자동 실행되지 않는다 — 설치는 사람이 한다."""
    assert not is_enabled(config())


# =====================================================================
# cron
# =====================================================================


def test_cron_expression_is_daily():
    run = ScheduledRun(at=time(16, 30), description="")
    assert run.cron_expression == "30 16 * * *"


def test_crontab_uses_absolute_executable_path():
    """cron 은 PATH 가 거의 비어 있다 — 상대 경로면 실행되지 않는다."""
    lines = crontab_lines(config())
    commands = [line for line in lines if line.startswith(("0 ", "30 "))]

    assert commands
    for command in commands:
        assert "/market-blog daily" in command or "market-blog' daily" in command
        assert " cd /" in command  # 작업 디렉터리도 절대 경로


def test_crontab_sets_timezone():
    """서버 시간대가 UTC 면 07:00 이 한국 16:00 에 돈다."""
    assert any(line.startswith("CRON_TZ=Asia/Seoul") for line in crontab_lines(config()))


def test_crontab_redirects_output_to_a_file():
    """cron 기본 동작은 메일 발송이다 — 로그 파일로 돌린다."""
    lines = crontab_lines(config())
    commands = [line for line in lines if line.startswith(("0 ", "30 "))]

    assert any('MAILTO=""' in line for line in lines)
    for command in commands:
        assert ">>" in command and "2>&1" in command


def test_crontab_passes_market_flag():
    commands = " ".join(crontab_lines(config()))
    assert "--market korea" in commands
    assert "--market us" in commands


def test_crontab_log_files_are_distinct():
    """실행마다 로그를 나눠야 어느 회차가 실패했는지 안다."""
    lines = crontab_lines(config())
    logs = [part for line in lines for part in line.split() if part.endswith(".log")]

    assert len(logs) == len(set(logs)) == 3


# =====================================================================
# launchd (macOS)
# =====================================================================


def test_launchd_plist_is_valid_xml():
    run = ScheduledRun(at=time(7, 0), description="아침", market="all")
    root = ElementTree.fromstring(launchd_plist(run, config()))
    assert root.tag == "plist"


def test_launchd_label_is_unique_per_run():
    labels = {
        _plist_value(launchd_plist(run, config()), "Label") for run in scheduled_runs(config())
    }
    assert len(labels) == 3


def test_launchd_schedule_matches_the_run():
    run = ScheduledRun(at=time(16, 30), description="", market="korea")
    plist = launchd_plist(run, config())

    assert "<integer>16</integer>" in plist
    assert "<integer>30</integer>" in plist


def test_launchd_passes_market_argument():
    run = ScheduledRun(at=time(16, 30), description="", market="korea")
    plist = launchd_plist(run, config())

    assert "<string>--market</string>" in plist
    assert "<string>korea</string>" in plist


def test_launchd_omits_market_flag_for_all():
    run = ScheduledRun(at=time(7, 0), description="", market="all")
    assert "--market" not in launchd_plist(run, config())


def test_launchd_sets_working_directory_and_timezone():
    plist = launchd_plist(ScheduledRun(at=time(7, 0), description=""), config())

    assert "<key>WorkingDirectory</key>" in plist
    assert "Asia/Seoul" in plist


def test_executable_path_prefers_the_current_venv():
    path = executable_path()
    assert path.name == "market-blog"


# =====================================================================
# CLI
# =====================================================================


def test_schedule_command_shows_the_table():
    from typer.testing import CliRunner

    from market_blog.cli import app

    result = CliRunner().invoke(app, ["schedule"])
    assert result.exit_code == 0
    assert "07:00" in result.stdout
    assert "16:30" in result.stdout


def test_schedule_show_prints_crontab():
    from typer.testing import CliRunner

    from market_blog.cli import app

    result = CliRunner().invoke(app, ["schedule", "--show"])
    assert result.exit_code == 0
    assert "CRON_TZ" in result.stdout


def test_schedule_launchd_writes_plists(tmp_path: Path):
    from typer.testing import CliRunner

    from market_blog.cli import app

    result = CliRunner().invoke(app, ["schedule", "--launchd", "--install-dir", str(tmp_path)])
    assert result.exit_code == 0

    written = sorted(tmp_path.glob("*.plist"))
    assert len(written) == 3
    for path in written:
        ElementTree.fromstring(path.read_text(encoding="utf-8"))


def test_schedule_launchd_does_not_install_by_itself(tmp_path: Path):
    """파일만 만들고 launchctl 은 사람이 실행한다 — 설치는 되돌리기 어렵다."""
    from typer.testing import CliRunner

    from market_blog.cli import app

    result = CliRunner().invoke(app, ["schedule", "--launchd", "--install-dir", str(tmp_path)])
    assert "launchctl load" in result.stdout  # 안내만 한다


def _plist_value(plist: str, key: str) -> str:
    root = ElementTree.fromstring(plist)
    children = list(root.find("dict"))
    for index, node in enumerate(children):
        if node.tag == "key" and node.text == key:
            return children[index + 1].text or ""
    raise AssertionError(f"{key} 가 없다")


def test_empty_schedule_is_reported(monkeypatch):
    from typer.testing import CliRunner

    from market_blog.cli import app

    cfg = load_config()
    cfg.app["scheduler"]["runs"] = []
    monkeypatch.setattr("market_blog.cli.get_config", lambda: cfg)

    result = CliRunner().invoke(app, ["schedule"])
    assert result.exit_code == 1
    assert "실행 시각이 없다" in result.stdout


@pytest.mark.parametrize("raw,expected", [("7:05", (7, 5)), ("22:00", (22, 0))])
def test_time_parsing(raw, expected):
    from market_blog.scheduler.jobs import _parse_time

    parsed = _parse_time(raw)
    assert (parsed.hour, parsed.minute) == expected
