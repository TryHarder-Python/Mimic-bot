from dataclasses import replace
from datetime import UTC, datetime

import pytest

from mimicbot.dto import ChatMessage, CorpusEntry, Persona
from mimicbot.llm.prompt import (
    build_address_check_messages,
    build_messages,
    format_line,
    is_yes,
    prompt_line,
    split_reply,
)

OSTAP = Persona("Ostap", "Ukrainian", ("остап", "ostap"))
SAM = Persona("Sam", "Polish", ("sam", "семен"))


def test_build_messages_sections_in_order():
    msgs = build_messages(
        persona=OSTAP,
        profile="PROFILE",
        facts="",
        notes=[("Марко", "друг")],
        examples=[CorpusEntry("export", 1, "Марко: де ти", "тут")],
        history=["A: one", "B: two"],
        trigger_line="B: остап?",
    )
    assert [m["role"] for m in msgs] == ["system", "user"]
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert "PROFILE" in system and "none" in system.lower() and "are you a bot" in system
    assert user.index("Марко: друг") < user.index("Ostap: тут") < user.index("A: one") < user.index("B: остап?")
    assert user.rstrip().endswith("B: остап?")


def test_build_messages_with_facts():
    msgs = build_messages(
        persona=OSTAP, profile="", facts="він у Львові", notes=[], examples=[], history=[], trigger_line="x"
    )
    assert "він у Львові" in msgs[0]["content"] and "stay vague" not in msgs[0]["content"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Остап: та норм", ["та норм"]),
        ('"йо"', ["йо"]),
        ("a\n\nb\nc\nd", ["a", "b", "c"]),
        ("", []),
        ("   \n ", []),
        ("ostap: «ок»", ["ок"]),
        ("а: та", ["а: та"]),  # only the persona's name and stems are speaker prefixes
        ("а що", ["а що"]),
    ],
)
def test_split_reply(raw, expected):
    assert split_reply(raw, OSTAP) == expected


def test_prompt_uses_persona_name_and_language():
    msgs = build_messages(persona=SAM, profile="", facts="", notes=[], examples=[], history=[], trigger_line="x")
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert "You are Sam" in system and "Write in Polish" in system and "Ostap" not in system
    assert user.endswith("Reply as Sam to:\nx")


def test_examples_labelled_with_persona_name():
    msgs = build_messages(
        persona=SAM,
        profile="",
        facts="",
        notes=[],
        examples=[CorpusEntry("export", 1, "Марко: де ти", "тут")],
        history=[],
        trigger_line="x",
    )
    assert "Sam: тут" in msgs[1]["content"]


def test_bot_lines_shown_as_persona():
    bot = ChatMessage(5, 99, "MimicBot", "mimic_test_bot", "йо", None, datetime.now(UTC), is_bot=True)
    assert prompt_line(bot, None, 99, "Sam") == "Sam: йо"


def test_address_check_names_the_persona():
    system = build_address_check_messages(["x"], "Марко", "Sam")[0]["content"]
    assert "aimed at Sam" in system and "Ostap" not in system


@pytest.mark.parametrize(
    "raw, parts",
    [("Sam: йо", ["йо"]), ("семенчик: йо", ["йо"]), ("Mary-Jane: hi", ["hi"]), ("а: так", ["а: так"])],
)
def test_split_reply_strips_persona_prefix(raw, parts):
    assert split_reply(raw, replace(SAM, names=("sam", "семен", "Mary-Jane"))) == parts


def test_format_line_reply_and_truncate():
    m = ChatMessage(1, 5, "Марко", "marko", "x" * 600, 9, datetime.now(UTC))
    line = format_line(m, reply_to_name="Ярема")
    assert line.startswith("Марко (@marko) → Ярема: ")
    assert line.endswith("…") and len(line) < 540


def test_format_line_plain_and_single_line():
    m = ChatMessage(1, 5, "Марко", None, "раз\nдва", None, datetime.now(UTC))
    assert format_line(m) == "Марко: раз два"


T = datetime(2026, 12, 6, 11, 5, tzinfo=UTC)


def test_prompt_line_shows_bot_as_persona():
    bot = ChatMessage(5, 99, "MimicBot", "mimic_test_bot", "та я норм", None, T, is_bot=True)
    user = ChatMessage(6, 1, "Зоряна", None, "ну ок", 5, T)
    assert prompt_line(bot, None, 99, "Ostap") == "Ostap: та я норм"
    assert prompt_line(user, bot, 99, "Ostap") == "Зоряна → Ostap: ну ок"
    assert prompt_line(bot, None, None, "Ostap") == "MimicBot (@mimic_test_bot): та я норм"


def test_address_check_messages():
    msgs = build_address_check_messages(["Ostap: та я норм", "Myroslava M: Сука"], "Myroslava M", "Ostap")
    assert [m["role"] for m in msgs] == ["system", "user"]
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert "YES or NO" in system and "Ostap" in system
    assert "Ostap: та я норм\nMyroslava M: Сука" in user and "Myroslava M" in user.splitlines()[-1]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("YES", True),
        ("yes.", True),
        (" Yes, to him", True),
        ("NO", False),
        ("", False),
        ("не знаю", False),
        ("YESNO", False),
        ("**YES**", True),
        ('"YES"', True),
        ("«Yes»", True),
        ("`yes`", True),
    ],
)
def test_is_yes(text, expected):
    assert is_yes(text) is expected
