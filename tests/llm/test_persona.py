from mimicbot.llm.persona import GUARDRAILS, load_facts, load_profile


def test_load_facts_strips_comments(tmp_path):
    (tmp_path / "facts.md").write_text("<!-- help\nmore help -->\nвін у Львові\n", encoding="utf-8")
    assert load_facts(tmp_path) == "він у Львові"


def test_load_facts_missing(tmp_path):
    assert load_facts(tmp_path) == ""


def test_load_profile_file_overrides_db(tmp_path, db):
    db.set_setting("persona_profile", "db")
    (tmp_path / "profile.md").write_text("file", encoding="utf-8")
    assert load_profile(db, tmp_path) == "file"
    (tmp_path / "profile.md").write_text("  \n", encoding="utf-8")
    assert load_profile(db, tmp_path) == "db"
    (tmp_path / "profile.md").unlink()
    assert load_profile(db, tmp_path) == "db"


def test_load_profile_nothing(tmp_path, db):
    assert load_profile(db, tmp_path) == ""


def test_guardrails_cover_spec_rules():
    text = GUARDRAILS.lower()
    for word in ("ти бот", "health", "family", "money", "lend", "meet"):
        assert word in text
