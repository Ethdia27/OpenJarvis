"""A missing cloud API key is named instead of silently changing engines."""

from __future__ import annotations

import importlib
from unittest import mock

import pytest
from click.testing import CliRunner

from openjarvis.cli import cli
from openjarvis.cli.hints import hint_missing_cloud_key
from openjarvis.core.config import JarvisConfig
from openjarvis.engine.cloud import CloudEngine

_CLOUD_KEYS = {
    "openrouter/openai/gpt-4o-mini": "OPENROUTER_API_KEY",
    "openrouter/anthropic/claude-opus-4.6": "OPENROUTER_API_KEY",
    "atlascloud/openai/gpt-4.1-mini": "ATLASCLOUD_API_KEY",
    "codex/gpt-4o": "OPENAI_CODEX_API_KEY",
    "claude-opus-4-6": "ANTHROPIC_API_KEY",
    "gemini-3-pro": "GEMINI_API_KEY",
    "gpt-5": "OPENAI_API_KEY",
    "MiniMax-M3": "MINIMAX_API_KEY",
    "deepseek-v4-flash": "DEEPSEEK_API_KEY",
}


@pytest.fixture(autouse=True)
def _no_cloud_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (*_CLOUD_KEYS.values(), "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(("model", "env_var"), _CLOUD_KEYS.items())
def test_hint_names_the_key_the_model_needs(
    monkeypatch: pytest.MonkeyPatch, model: str, env_var: str
) -> None:
    hint = hint_missing_cloud_key("cloud", model)
    assert hint is not None and env_var in hint

    monkeypatch.setenv(env_var, "test-key")
    assert hint_missing_cloud_key("cloud", model) is None


def test_google_key_alias_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    assert hint_missing_cloud_key("cloud", "gemini-3-pro") is None


@pytest.mark.parametrize(
    ("engine", "model"),
    [
        ("ollama", "openrouter/openai/gpt-4o-mini"),
        ("cloud", "qwen3.5:2b"),
        ("cloud", ""),
        ("cloud", None),
    ],
)
def test_no_hint_when_no_cloud_key_is_needed(engine: str, model: str | None) -> None:
    assert hint_missing_cloud_key(engine, model) is None


def _config() -> JarvisConfig:
    config = JarvisConfig()
    config.engine.default = "cloud"
    config.intelligence.default_model = "openrouter/openai/gpt-4o-mini"
    config.telemetry.enabled = False
    return config


def _run(args: list[str], *, others: list, stdin: str = "") -> object:
    """Run the CLI with a real, keyless cloud engine as the configured default."""
    from openjarvis.core.registry import EngineRegistry

    if not EngineRegistry.contains("cloud"):
        EngineRegistry.register_value("cloud", CloudEngine)
    chat_mod = importlib.import_module("openjarvis.cli.chat_cmd")
    ask_mod = importlib.import_module("openjarvis.cli.ask")
    with (
        mock.patch.object(chat_mod, "load_config", return_value=_config()),
        mock.patch.object(ask_mod, "load_config", return_value=_config()),
        mock.patch(
            "openjarvis.engine._discovery.discover_engines", return_value=others
        ),
    ):
        return CliRunner().invoke(cli, args, input=stdin)


@pytest.mark.parametrize("args", [["chat"], ["ask", "hi"]])
def test_command_stops_and_names_missing_key(args: list[str]) -> None:
    result = _run(args, others=[])
    assert result.exit_code == 1
    assert "OPENROUTER_API_KEY" in result.output
    assert "ollama serve" not in result.output


def test_chat_names_missing_key_when_it_falls_back() -> None:
    local = mock.MagicMock()
    local.is_cloud = False
    result = _run(["chat"], others=[("llamacpp", local)], stdin="/quit\n")
    assert result.exit_code == 0, result.output
    assert "OPENROUTER_API_KEY" in result.output
    assert "Using 'llamacpp' instead" in result.output
