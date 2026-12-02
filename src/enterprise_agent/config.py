"""Local provider settings. Read the process environment only when requested."""

from pathlib import Path

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LLM_",
        env_ignore_empty=True,
        env_file_encoding="utf-8-sig",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    api_key: SecretStr | None = Field(default=None, repr=False)
    base_url: AnyHttpUrl | None = None
    model: str | None = Field(default=None, min_length=1)

    @field_validator("base_url")
    @classmethod
    def validate_endpoint(cls, url: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if url is not None and (
            url.scheme != "https" or url.username or url.password or url.query or url.fragment
        ):
            raise ValueError("Use an HTTPS base URL without credentials, a query or a fragment.")
        return url

    @field_validator("api_key")
    @classmethod
    def validate_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is not None and not key.get_secret_value().strip():
            raise ValueError("The configured key contains only whitespace.")
        return key


def load_settings(env_file: Path | None = None) -> Settings:
    if env_file is not None and not env_file.is_file():
        raise FileNotFoundError("The selected configuration file does not exist or is not a file.")
    return Settings(_env_file=env_file)
