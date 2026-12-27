"""Tests for the jarvis _bootstrap hidden CLI command."""

from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

import pytest
from click.testing import CliRunner

from openjarvis.cli import cli


def test_bootstrap_command_writes_config(
    tmp_openjarvis_home: Path, monkeypatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "_bootstrap",
            "--write-config",
            "--engine",
            "ollama",
            "--model",
            "qwen3.5:2b",
        ],
    )
    assert result.exit_code == 0, result.output
    cfg = tmp_openjarvis_home / "config.toml"
    assert cfg.exists()
    data = tomllib.loads(cfg.read_text())
    assert data["engine"]["default"] == "ollama"
    assert data["intelligence"]["default_model"] == "qwen3.5:2b"


def test_bootstrap_command_uses_cloud_key_when_present(
    tmp_openjarvis_home: Path, monkeypatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "_bootstrap",
            "--write-config",
            "--prefer-cloud-when-available",
            "--engine",
            "ollama",
            "--model",
            "qwen3.5:2b",
        ],
    )
    assert result.exit_code == 0, result.output
    data = tomllib.loads((tmp_openjarvis_home / "config.toml").read_text())
    # When --prefer-cloud-when-available is set and a key was found,
    # we override engine to cloud.
    assert data["engine"]["default"] == "cloud"
    assert data["intelligence"]["provider"] == "anthropic"


@pytest.mark.parametrize(
    ("env_var", "sdk"),
    [
        ("OPENROUTER_API_KEY", "openai"),
        ("ANTHROPIC_API_KEY", "anthropic"),
        ("OPENAI_API_KEY", "openai"),
        ("GEMINI_API_KEY", "google.genai"),
    ],
)
def test_bootstrap_cloud_default_is_served_by_detected_provider(
    tmp_openjarvis_home: Path, monkeypatch, env_var: str, sdk: str
) -> None:
    """The default model must route to the provider whose key was detected."""
    pytest.importorskip(sdk)
    from openjarvis.engine.cloud import CloudEngine

    for name in (
        "OPENROUTER_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(env_var, "test-key")

    result = CliRunner().invoke(
        cli, ["_bootstrap", "--write-config", "--prefer-cloud-when-available"]
    )
    assert result.exit_code == 0, result.output
    data = tomllib.loads((tmp_openjarvis_home / "config.toml").read_text())

    engine = CloudEngine()
    try:
        assert engine.can_serve(data["intelligence"]["default_model"])
    finally:
        engine.close()


def test_bootstrap_command_is_hidden_from_help(
    tmp_openjarvis_home: Path,
) -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "_bootstrap" not in result.output
