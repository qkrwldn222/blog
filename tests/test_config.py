"""Step 1 완료 조건 검증: Config 로드 / CLI 실행."""

from __future__ import annotations

from typer.testing import CliRunner

from market_blog.cli import app
from market_blog.config import CONFIG_FILES, load_config

runner = CliRunner()


def test_all_config_files_load():
    cfg = load_config()
    for name in CONFIG_FILES:
        assert getattr(cfg, name), f"{name}.yaml 이 비어 있다"


def test_enabled_markets_and_providers():
    cfg = load_config()
    assert set(cfg.enabled_markets()) == {"korea", "us", "crypto"}
    assert "dart" in cfg.enabled_providers()
    assert "kis" not in cfg.enabled_providers()  # 서비스 신청 전이라 비활성


def test_dotted_get():
    cfg = load_config()
    assert cfg.get("app.article.language") == "ko"
    assert cfg.get("scoring.duplicate.semantic_skip_threshold") == 0.90
    assert cfg.get("없는.경로", "fallback") == "fallback"


def test_topic_score_weights_sum_to_one():
    weights = load_config().get("scoring.topic_score.weights")
    assert abs(sum(weights.values()) - 1.0) < 1e-9


def test_commentary_density_is_sane():
    cfg = load_config()
    lo = cfg.get("writing.commentary.density.min")
    hi = cfg.get("writing.commentary.density.max")
    assert 1 <= lo <= hi <= 8, "코멘트가 많아지면 오히려 AI 티가 난다"


def test_internal_storage_is_utc():
    assert load_config().get("app.app.timezone_internal") == "UTC"


def test_cli_version():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert "market-blog" in result.stdout


def test_cli_config_runs():
    result = runner.invoke(app, ["config"])
    assert result.exit_code == 0


def test_unimplemented_command_points_at_the_design_doc():
    """아직 없는 기능은 조용히 실패하지 않고 어디를 보면 되는지 알려준다."""
    result = runner.invoke(app, ["backlog"])
    assert result.exit_code == 2
    assert "Evergreen" in result.stdout
