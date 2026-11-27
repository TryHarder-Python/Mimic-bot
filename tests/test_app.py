import pytest

import mimicbot
from mimicbot.bot import app
from mimicbot.config import Settings


def test_main_exits_cleanly_when_config_missing(monkeypatch):
    monkeypatch.setattr(app, "Settings", lambda: Settings(_env_file=None))
    with pytest.raises(SystemExit) as exc:
        mimicbot.main()
    assert "bot_token" in str(exc.value.code) and "group_chat_id" in str(exc.value.code)
