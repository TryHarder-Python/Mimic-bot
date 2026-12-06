from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from mimicbot.services.triggers import QueueSlot, Trigger, TriggerInput, TriggerPolicy, build_name_pattern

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


C = replace(P, context_window=timedelta(minutes=3))
SPOKE = NOW - timedelta(minutes=1)


def cinp(text="x", reply_to=None, sender=5):
    return TriggerInput(text, reply_to, False, from_user_id=sender)


def test_trigger_budget_and_queue_slot():
    assert all(t.is_direct for t in (Trigger.NAME, Trigger.MENTION, Trigger.REPLY_TO_BOT))
    assert not Trigger.CONTEXT.is_direct and not Trigger.RANDOM.is_direct
    assert Trigger.NAME.queue_slot is QueueSlot.DIRECT and Trigger.CONTEXT.queue_slot is QueueSlot.CONTEXT
    assert Trigger.RANDOM.queue_slot is None


def test_context_candidate_inside_window():
    assert C.detect(cinp(), NOW, SPOKE, rng=lambda: 1.0) is Trigger.CONTEXT


def test_context_window_is_inclusive():  # Review Focus 3
    assert C.detect(cinp(), NOW, NOW - timedelta(minutes=3), rng=lambda: 1.0) is Trigger.CONTEXT
    assert C.detect(cinp(), NOW, NOW - timedelta(minutes=3, seconds=1), rng=lambda: 1.0) is None


def test_context_off_without_window():
    assert P.detect(cinp(), NOW, SPOKE, rng=lambda: 1.0) is None


def test_context_needs_the_bot_to_have_spoken():
    assert C.detect(cinp(), NOW, None, rng=lambda: 1.0) is None


def test_context_not_for_replies_to_other_people():  # Review Focus 4
    assert C.detect(cinp(reply_to=7), NOW, SPOKE, rng=lambda: 1.0) is None
    assert C.detect(cinp("остап", reply_to=1000002), NOW, SPOKE, rng=lambda: 1.0) is None
    assert C.detect(cinp(reply_to=5), NOW, SPOKE, rng=lambda: 1.0) is Trigger.CONTEXT  # own message


def test_context_needs_a_sender_id():
    assert C.detect(cinp(sender=None), NOW, SPOKE, rng=lambda: 1.0) is None


def test_direct_triggers_beat_context():
    assert C.detect(cinp("остап"), NOW, SPOKE) is Trigger.NAME
    assert C.detect(cinp(reply_to=99), NOW, SPOKE) is Trigger.REPLY_TO_BOT


def test_bot_messages_never_context():
    assert C.detect(TriggerInput("x", None, True, from_user_id=5), NOW, SPOKE) is None
