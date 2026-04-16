"""Smoke tests for CLI commands — ensure they don't crash on the synthetic DB."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from fusiongraph.cli import main


def test_cli_stats(synthetic_db):
    runner = CliRunner()
    result = runner.invoke(main, ["stats", "--db", str(synthetic_db)])
    assert result.exit_code == 0, result.output
    assert "FusionGraph" in result.output
    assert "Nodes by type" in result.output


def test_cli_stats_json(synthetic_db):
    import json

    runner = CliRunner()
    result = runner.invoke(main, ["stats", "--db", str(synthetic_db), "--json"])
    assert result.exit_code == 0, result.output
    parsed = json.loads(result.output)
    assert parsed["n_nodes"] > 0


def test_cli_build_writes_graphml(synthetic_db, tmp_path):
    out = tmp_path / "g.graphml"
    runner = CliRunner()
    result = runner.invoke(
        main, ["build", "--db", str(synthetic_db), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    assert out.exists() and out.stat().st_size > 0


def test_cli_gaps(synthetic_db, tmp_path):
    csv_out = tmp_path / "gaps.csv"
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["gaps", "--db", str(synthetic_db), "--csv", str(csv_out)],
    )
    assert result.exit_code == 0, result.output
    assert csv_out.exists()
    assert "White-space" in result.output


def test_cli_render_html(synthetic_db, tmp_path):
    out = tmp_path / "viz.html"
    runner = CliRunner()
    result = runner.invoke(
        main, ["render", "--db", str(synthetic_db), "--html", str(out)]
    )
    assert result.exit_code == 0, result.output
    assert out.exists() and out.stat().st_size > 0
