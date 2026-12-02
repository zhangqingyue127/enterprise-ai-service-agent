import subprocess
import sys
from pathlib import Path

import pytest

from enterprise_agent.cli import main


def test_example_passes_without_credentials(capsys):
    example = Path(__file__).resolve().parents[1] / ".env.example"
    assert main(["doctor", "--env-file", str(example)]) == 0
    out = capsys.readouterr().out
    assert "LLM_API_KEY: unset" in out
    assert "FakeLLM offline check: passed" in out
    assert "Provider capability: live_unverified" in out


def test_complete_configuration_still_reports_unverified(monkeypatch, capsys):
    monkeypatch.setenv("LLM_API_KEY", "redaction-test")
    monkeypatch.setenv("LLM_MODEL", "example-model")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid")
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "LLM_API_KEY: present" in out and "live_unverified" in out
    assert "redaction-test" not in out


def test_invalid_configuration_does_not_echo_credentials(monkeypatch, capsys):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid?key=redaction-test")
    assert main(["doctor"]) == 1
    captured = capsys.readouterr()
    assert "base_url" in captured.err
    assert "redaction-test" not in captured.out + captured.err


def test_missing_env_file_is_an_error(tmp_path, capsys):
    assert main(["doctor", "--env-file", str(tmp_path / "missing.env")]) == 1
    assert "FileNotFoundError" in capsys.readouterr().err


def test_unknown_command_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["unknown-command"])
    assert exc.value.code == 2


def test_installed_module_runs_outside_checkout(tmp_path):
    process = subprocess.run(
        [sys.executable, "-I", "-m", "enterprise_agent.cli", "doctor"],
        cwd=tmp_path, capture_output=True, text=True, timeout=20, check=False,
    )
    assert process.returncode == 0, process.stderr
    assert "FakeLLM offline check: passed" in process.stdout
