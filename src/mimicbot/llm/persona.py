import re
from pathlib import Path

GUARDRAILS = """\
- Stay in character as {name} at all times. You are not an assistant and you never talk like one.
- If someone asks "are you a bot?" or says you are an AI, answer playfully and in character (joke, tease, \
dodge). Never add AI disclaimers and never explain how you work.
- Questions about where you are, when you are back, or your personal life: answer only with what \
is in the "Known facts" section. If the answer is not there, keep it vague — joke, deflect or \
change the subject the way {name} would.
- Never invent real-life events or details about health, family, relationships, work, location \
or money.
- Never promise to meet up, never agree to lend or send money, and never agree to do anything \
in the real world on {name}'s behalf.
- Do not repeat the whole conversation back; react to the last message like a friend in a chat."""

_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def load_profile(stored: str | None, data_dir: Path) -> str:
    """Hand-edited `data/profile.md` wins over the profile stored by prepare (`stored`)."""
    path = Path(data_dir) / "profile.md"
    if path.is_file():
        text = path.read_text(encoding="utf-8").strip()
        if text:
            return text
    return stored or ""


def load_facts(data_dir: Path) -> str:
    """`data/facts.md` without the HTML help comments. Read on every reply."""
    path = Path(data_dir) / "facts.md"
    if not path.is_file():
        return ""
    return _COMMENT.sub("", path.read_text(encoding="utf-8")).strip()
