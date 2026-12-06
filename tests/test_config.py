import pytest
from pydantic import ValidationError

from mimicbot.config import Settings


def test_defaults(monkeypatch):
    s = Settings(_env_file=None)
    assert s.persona_user_id == 1000001
    assert s.namesake_user_id == 1000002
    assert s.random_reply_chance == 0.01 and s.cooldown_minutes == 10
    assert s.daily_request_budget == 200 and s.examples_k == 8 and s.context_messages == 60
    assert s.random_reply_budget == 140
    assert s.context_replies is False and s.context_window_minutes == 3 and s.context_burst_seconds == 5.0
    assert s.database_url == "sqlite+aiosqlite:///data/mimicbot.db"
    # gemini-2.5-flash is deprecated (re-routed from 2026-12-01); Gemini 3.x always "thinks",
    # and thinking tokens count against max_tokens, so leave room for the answer
    assert s.llm_model == "gemini-3.8-flash" and s.llm_max_tokens == 4096
    assert s.llm_reasoning_effort is None


def test_persona_names_comma_list(monkeypatch):
    monkeypatch.setenv("PERSONA_NAMES", "остап, остапчик ,ostap")
    assert Settings(_env_file=None).persona_names == ["остап", "остапчик", "ostap"]


def test_require_bot_lists_missing():
    with pytest.raises(ValueError, match="bot_token.*group_chat_id.*owner_user_id"):
        Settings(_env_file=None).require_bot()


def test_legacy_telegram_bot_token_env_name(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    assert Settings(_env_file=None).bot_token.get_secret_value() == "123:abc"


@pytest.mark.parametrize("chance", [5, -0.1])
def test_random_reply_chance_is_a_probability(chance):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, random_reply_chance=chance)
