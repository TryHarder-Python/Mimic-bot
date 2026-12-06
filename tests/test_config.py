import pytest
from pydantic import ValidationError

from mimicbot.config import ConfigError, Settings
from mimicbot.dto import Persona


def test_defaults(monkeypatch):
    s = Settings(_env_file=None)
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


def test_persona_defaults_unset():
    s = Settings(_env_file=None)
    assert s.persona_user_id is None and s.persona_name is None
    assert s.persona_names == [] and s.namesake_user_ids == [] and s.chat_language == "English"


def test_lists_split_from_env(monkeypatch):
    monkeypatch.setenv("PERSONA_NAMES", " sam , семен,")
    monkeypatch.setenv("NAMESAKE_USER_IDS", "1000002, 1000003")
    s = Settings(_env_file=None)
    assert s.persona_names == ["sam", "семен"] and s.namesake_user_ids == [1000002, 1000003]


def test_persona_stems_fall_back_to_name():
    assert Settings(_env_file=None, persona_name="Sam").persona() == Persona("Sam", "English", ("Sam",))


def test_persona_uses_stems_and_language():
    s = Settings(_env_file=None, persona_name="Sam", persona_names=["sam", "семен"], chat_language="Polish")
    assert s.persona() == Persona("Sam", "Polish", ("sam", "семен"))


def test_persona_needs_a_name():
    with pytest.raises(ConfigError, match="PERSONA_NAME"):
        Settings(_env_file=None).persona()


def test_bot_and_prepare_need_the_persona():
    s = Settings(_env_file=None, bot_token="t", group_chat_id=-1, owner_user_id=1)
    for check in (s.require_bot, s.require_prepare):
        with pytest.raises(ConfigError, match="PERSONA_USER_ID, PERSONA_NAME"):
            check()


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
