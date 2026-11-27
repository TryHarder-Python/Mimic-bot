import pytest

from mimicbot.models import CorpusEntry
from mimicbot.prompt import build_messages, split_reply


def test_build_messages_sections_in_order():
    msgs = build_messages(profile="PROFILE", facts="", notes=[("Марко", "друг")],
                          examples=[CorpusEntry("export", 1, "Марко: де ти", "тут")],
                          history=["A: one", "B: two"], trigger_line="B: остап?")
    assert [m["role"] for m in msgs] == ["system", "user"]
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert "PROFILE" in system and "none" in system.lower() and "ти бот" in system
    assert user.index("Марко: друг") < user.index("Ostap: тут") < user.index("A: one") < user.index("B: остап?")
    assert user.rstrip().endswith("B: остап?")


def test_build_messages_with_facts():
    msgs = build_messages(profile="", facts="він у Львові", notes=[], examples=[], history=[], trigger_line="x")
    assert "він у Львові" in msgs[0]["content"] and "stay vague" not in msgs[0]["content"]


@pytest.mark.parametrize("raw,expected", [
    ("Остап: та норм", ["та норм"]), ('"йо"', ["йо"]), ("a\n\nb\nc\nd", ["a", "b", "c"]), ("", []), ("   \n ", []),
    ("ostap: «ок»", ["ок"]), ("а: та", ["та"]), ("а що", ["а що"])])
def test_split_reply(raw, expected):
    assert split_reply(raw) == expected
