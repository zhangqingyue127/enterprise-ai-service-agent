import pytest
from pydantic import ValidationError

from enterprise_agent.config import load_settings


def test_safe_defaults_ignore_working_directory_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("LLM_MODEL=unrelated", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    settings = load_settings()
    assert (settings.api_key, settings.base_url, settings.model) == (None, None, None)


def test_environment_overrides_selected_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_MODEL=from-file\nLLM_BASE_URL=https://example.invalid/v1\n"
        "LLM_API_KEY=offline-placeholder\n",
        encoding="utf-8-sig",
    )
    monkeypatch.setenv("LLM_MODEL", "from-process")
    settings = load_settings(env_file)
    assert settings.model == "from-process"
    assert str(settings.base_url) == "https://example.invalid/v1"
    assert settings.api_key.get_secret_value() == "offline-placeholder"
    assert "offline-placeholder" not in repr(settings)


@pytest.mark.parametrize("url", [
    "http://example.invalid", "https://user:secret@example.invalid",
    "https://example.invalid?credential=secret", "https://example.invalid/#fragment",
])
def test_invalid_endpoint_fails_without_echoing_input(monkeypatch, url):
    monkeypatch.setenv("LLM_BASE_URL", url)
    with pytest.raises(ValidationError) as exc:
        load_settings()
    assert url not in str(exc.value)
