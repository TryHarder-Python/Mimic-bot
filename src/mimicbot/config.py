from pathlib import Path
from typing import Annotated, Any

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from mimicbot.dto.persona import Persona

# Repo-root .env, so the bot finds it no matter which directory it is started from.
# Inside Docker the file does not exist; docker compose passes the values as env vars.
ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"

REQUIRED_FOR_PERSONA = ("persona_user_id", "persona_name")
REQUIRED_FOR_BOT = ("bot_token", "group_chat_id", "owner_user_id", *REQUIRED_FOR_PERSONA)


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

    # Who the bot imitates (see .env.example)
    persona_user_id: int | None = None  # their Telegram user id
    persona_name: str | None = None  # how prompts call them
    persona_names: Annotated[list[str], NoDecode] = []  # name stems that wake the bot; empty = persona_name
    namesake_user_ids: Annotated[list[int], NoDecode] = []  # others with the same name: replies to them don't count
    chat_language: str = "English"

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
    # Context replies: a message soon after the bot spoke may be aimed at the persona without a reply,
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

    @field_validator("persona_names", "namesake_user_ids", mode="before")
    @classmethod
    def _split_list(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.split(",")
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        return value

    def persona(self) -> Persona:
        if not self.persona_name:
            raise ConfigError("Missing required setting: persona_name (set PERSONA_NAME in .env)")
        return Persona(self.persona_name, self.chat_language, tuple(self.persona_names or [self.persona_name]))

    def require_bot(self) -> None:
        missing = [name for name in REQUIRED_FOR_BOT if getattr(self, name) is None]
        if self.bot_token is not None and not self.bot_token.get_secret_value():
            missing.insert(0, "bot_token")
        self._require(missing)

    def require_prepare(self) -> None:
        self._require([name for name in REQUIRED_FOR_PERSONA if getattr(self, name) is None])

    @staticmethod
    def _require(missing: list[str]) -> None:
        if missing:
            env_names = ", ".join(name.upper() for name in missing)
            raise ConfigError(f"Missing required settings: {', '.join(missing)} (set {env_names} in .env)")
