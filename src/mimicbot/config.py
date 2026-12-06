from pathlib import Path
from typing import Annotated, Any

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Repo-root .env, so the bot finds it no matter which directory it is started from.
# Inside Docker the file does not exist; docker compose passes the values as env vars.
ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"

REQUIRED_FOR_BOT = ("bot_token", "group_chat_id", "owner_user_id")


class ConfigError(ValueError):
    """Required configuration is missing."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        extra="ignore",  # unrelated keys in .env must not crash startup
        env_ignore_empty=True,  # `OWNER_USER_ID=` in .env means "not set", not "invalid int"
    )

    # Telegram
    bot_token: SecretStr | None = Field(default=None, validation_alias=AliasChoices("bot_token", "telegram_bot_token"))
    group_chat_id: int | None = None
    owner_user_id: int | None = None

    # Who is who
    persona_user_id: int = 1000001
    namesake_user_id: int = 1000002  # "Ostap 2" — a different person
    persona_names: Annotated[list[str], NoDecode] = ["остап", "остап", "остап", "ostap"]

    # LLM (any OpenAI-compatible endpoint)
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "gemini-3.8-flash"
    llm_max_tokens: int = 4096  # includes "thinking" tokens on Gemini 3.x
    llm_temperature: float = 0.9
    llm_reasoning_effort: str | None = None  # e.g. "low": faster, cheaper thinking; unset = provider default

    # Behaviour
    random_reply_chance: float = Field(0.01, ge=0, le=1)  # probability, not percent
    daily_request_budget: int = 200
    random_reply_budget: int = 140  # requests/day random replies may use; direct triggers get the rest
    cooldown_minutes: int = 10
    # Context replies: a message soon after the bot spoke may be aimed at Ostap without a reply,
    # @mention or name; the model is asked first. Off unless switched on.
    context_replies: bool = False
    context_window_minutes: int = Field(3, ge=1)  # how long after the bot's last message
    context_burst_seconds: float = Field(5.0, ge=0)  # quiet time that ends one person's burst
    context_messages: int = 60
    examples_k: int = 8

    # Storage / offline prep
    data_dir: Path = Path("data")
    database_url: str = "sqlite+aiosqlite:///data/mimicbot.db"  # SQLAlchemy URL, see .env.example
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
    prepare_rpm: int = 5

    @field_validator("persona_names", mode="before")
    @classmethod
    def _split_names(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.split(",")
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        return value

    def require_bot(self) -> None:
        missing = [name for name in REQUIRED_FOR_BOT if getattr(self, name) is None]
        if self.bot_token is not None and not self.bot_token.get_secret_value():
            missing.insert(0, "bot_token")
        if missing:
            env_names = ", ".join(name.upper() for name in missing)
            raise ConfigError(f"Missing required settings: {', '.join(missing)} (set {env_names} in .env)")
