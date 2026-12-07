from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from mimicbot.services.triggers import Trigger, TriggerInput, TriggerPolicy, build_name_pattern

NOW = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
P = TriggerPolicy(
    bot_user_id=99,
    bot_username="mimic_test_bot",
    namesake_ids=frozenset({1000002}),
    name_pattern=build_name_pattern(["остап", "ostap"]),
    random_chance=0.01,
    cooldown=timedelta(minutes=10),
)


def inp(text="", reply_to=None, from_bot=False):
    return TriggerInput(text, reply_to, from_bot)


@pytest.mark.parametrize("text", ["остап де ти", "ОСТАПЕ!", "бачив остапа?", "остапу привіт", "Ostap go", "остапчик"])
def test_name_forms(text):
    assert P.detect(inp(text), NOW, None, rng=lambda: 1.0) is Trigger.NAME


@pytest.mark.parametrize("text", ["костап", "прийшов"])  # stem must start a word
def test_no_false_name(text):
    assert P.detect(inp(text), NOW, None, rng=lambda: 1.0) is None


def test_name_ignored_when_replying_to_namesake():
    assert P.detect(inp("остап", reply_to=1000002), NOW, None, rng=lambda: 1.0) is None


def test_persona_name_is_a_whole_word():
    p = build_name_pattern([], words=["Sam"])
    assert p.search("hey Sam!") and p.search("sam?")
    assert not p.search("same here") and not p.search("Samsung") and not p.search("sample")


def test_name_wakes_even_when_stems_are_set():
    p = build_name_pattern(["сем"], words=["Sam"])
    assert p.search("Sam, go") and p.search("Семчику привіт") and not p.search("same")


def test_empty_stems_never_match():
    assert build_name_pattern([]).search("hello ostap") is None


def test_stems_are_escaped():
    p = build_name_pattern(["jo.", "mary-jane"])
    assert p.search("hey mary-jane!") and not p.search("joe")


def test_without_namesakes_a_name_in_any_reply_wakes():
    p = replace(P, namesake_ids=frozenset())
    assert p.detect(inp("остап", reply_to=1000002), NOW, None, rng=lambda: 1.0) is Trigger.NAME


def test_priority():
    assert P.detect(inp("остап @mimic_test_bot", reply_to=99), NOW, None) is Trigger.REPLY_TO_BOT
    assert P.detect(inp("остап @mimic_test_bot"), NOW, None) is Trigger.MENTION


def test_mention_case_insensitive():
    assert P.detect(inp("@Mimic_Test_Bot привіт"), NOW, None, rng=lambda: 1.0) is Trigger.MENTION


def test_no_mention_without_bot_username():
    p = replace(P, bot_username=None, name_pattern=build_name_pattern(["zzz"]))
    assert p.detect(inp("@mimic_test_bot привіт"), NOW, None, rng=lambda: 1.0) is None


def test_from_bot_never():
    assert P.detect(inp("остап", from_bot=True), NOW, None) is None


def test_random_respects_cooldown():
    assert P.detect(inp("x"), NOW, NOW - timedelta(minutes=5), rng=lambda: 0.0) is None
    assert P.detect(inp("x"), NOW, NOW - timedelta(minutes=11), rng=lambda: 0.0) is Trigger.RANDOM
    assert P.detect(inp("x"), NOW, None, rng=lambda: 0.5) is None


def test_is_direct():
    assert Trigger.NAME.is_direct and Trigger.MENTION.is_direct and Trigger.REPLY_TO_BOT.is_direct
    assert not Trigger.RANDOM.is_direct
