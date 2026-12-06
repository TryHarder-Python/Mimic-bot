# MimicBot

A Telegram bot that lives in our group and talks like **Ostap** while he is away (he agreed to it).
It answers when someone mentions him by name, @mentions the bot or replies to it, and now and
then joins a conversation on its own. Replies are short Ukrainian messages in Ostap's style.

How it works, in one paragraph: a one-time offline step (`mimicbot-prepare`) reads the Telegram
export and builds a SQLite database with Ostap's real messages (plus the message each one
answered, embedded locally for similarity search), an LLM-written profile of his style, short
notes about the most important group members, and the latest chat history. The bot stores
every new group message, and when it decides to reply it sends the LLM the profile, the
guardrails, the facts file, notes about the people in the conversation, the 8 most similar
real Ostap replies and the last 60 messages.

Design: `docs/superpowers/specs/2026-11-12-mimicbot-design.md` · plan: `docs/superpowers/plans/2026-11-18-mimicbot.md`.

> **Private data.** `result.json` (the export) and everything in `data/` contain other people's
> messages. They are git-ignored and excluded from the Docker image — keep it that way.

## Requirements

- [uv](https://docs.astral.sh/uv/) and Python 3.14 (uv installs it from `.python-version`)
- Docker with Compose, to run the bot
- macOS 14+ on the host if you run `mimicbot-prepare` there (onnxruntime for local embeddings)

## 1. Create the bot in Telegram

1. In [@BotFather](https://t.me/BotFather): `/newbot`, choose a name (e.g. "Остап") and copy the token.
2. **Disable privacy mode**: `/setprivacy` → choose the bot → **Disable**. Without this the bot
   only sees commands and replies to itself, not the group's messages. If the bot was already
   in the group, remove it and add it again after changing this.
3. Add the bot to the group.

## 2. Get an LLM key

Default provider is Google Gemini on the free tier: create a key at
<https://aistudio.google.com/apikey>. Check your model's free requests-per-day at
<https://aistudio.google.com/rate-limit> and set `DAILY_REQUEST_BUDGET` to about 80% of it.
Free-tier prompts may be used by Google to improve their products.

## 3. Configure

```bash
cp .env.example .env
```

Fill in `BOT_TOKEN`, `OWNER_USER_ID` (your own id — ask [@userinfobot](https://t.me/userinfobot))
and `LLM_API_KEY`. `GROUP_CHAT_ID` is prefilled with `-1001234567890` (`-100` + the export id).
If it's wrong, the bot logs `ignoring chat <id> (<title>)` for the real group: put that id in `.env`.

## 4. Prepare the data (once, on the host)

```bash
uv sync
uv run mimicbot-prepare --export result.json
```

It prints each step: Ostap corpus, embeddings, profile, people notes,
seed history (last 200 messages), facts template. Good to know:

- The first run downloads the embedding model (~1 GB) into `data/models`; embedding takes ~1 min.
- Notes are throttled to `PREPARE_RPM` requests/minute (default 5).
- It is safe to re-run: existing corpus entries, vectors, the profile and notes are kept, so an
  interrupted or rate-limited run just continues. `--force` regenerates profile and notes.
- Run it on a different day than the bot's busy days, or with another API key, so it doesn't
  eat the bot's daily quota.
- Options: `--skip-profile`, `--skip-notes`, `--seed N` (history messages to load).
- The first run also creates the database (`DATABASE_URL`, default `data/mimicbot.db`).

## 5. Review the persona files

- `data/profile.md` — the generated style profile. Edit freely; this file overrides the
  copy in the database.
- `data/facts.md` — true facts about Ostap (where he is, when he's back, things friends
  ask about) and topics to dodge. Empty means the bot stays vague and never invents events
  about his health, family, relationships, work, location or money. Read on every reply, no
  restart needed.

## 6. Run the bot

```bash
docker compose up -d --build
docker compose logs -f bot
```

Test it first in a private chat with the bot from the `OWNER_USER_ID` account: there it answers
every message. Then in the group: "остап, як справи?".

Without Docker: `uv run mimicbot`.

### Admin commands

Available to group admins and the owner:

| Command | What it does |
|---|---|
| `/mimic_on`, `/mimic_off` | enable / silence all replies |
| `/mimic_status` | on/off, model, random-reply chance, today's LLM requests, stored messages, context replies on/off |

The chance of unprompted replies is `RANDOM_REPLY_CHANCE` in `.env` (restart to apply).

### Context replies (off by default)

People often answer or insult Ostap right after he spoke without replying to him, tagging him
or using his name. With `CONTEXT_REPLIES=true` in `.env` (restart to apply), a message that comes
within `CONTEXT_WINDOW_MINUTES` (3) after the bot's last message is a candidate, unless it is a
reply to another person. The bot waits until that person has been quiet for
`CONTEXT_BURST_SECONDS` (5), then asks the model "is this aimed at Ostap?" and, on yes, answers
the last message of the burst once. A burst sent while he was already answering that person is
not answered again. Each check is one LLM request; checks and these replies stop at
`RANDOM_REPLY_BUDGET`, like random replies. Every decision is logged as
`context check on message … from …: yes/no` in `docker compose logs bot`.

### When it stays silent

On purpose: the daily budget is used up (random replies stop at `RANDOM_REPLY_BUDGET`, 140 by default), the LLM failed or hit
a rate limit (429), the model returned nothing, or the bot is switched off. It never posts
errors in the group — check `docker compose logs bot`.

## Switching the LLM provider

Any OpenAI-compatible API works; change only these variables in `.env` and restart:

```bash
# DeepSeek
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-...
LLM_MODEL=deepseek-chat
LLM_REASONING_EFFORT=

# OpenAI
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
LLM_MODEL=<a current chat model from https://platform.openai.com/docs/models>
LLM_REASONING_EFFORT=        # set to low/medium only for reasoning models
```

## Adding more Ostap messages

Export another chat where Ostap writes (Telegram Desktop → Export chat history → JSON) and run:

```bash
uv run mimicbot-prepare --export result.json --extra-export path/to/other_export.json
```

Only Ostap's messages (user id `PERSONA_USER_ID`) are taken; they are added to the corpus and
embedded. Add `--force` to regenerate the profile from all of them. Restart the bot afterwards.

## Development

```bash
uv run pytest                                          # all tests
uv run pytest tests/services/test_triggers.py::test_name_forms -v
```

Layout of `src/mimicbot/` (tests in `tests/` mirror it):

- `config.py` — settings from `.env`.
- `dto/` — plain data passed between layers: `ChatMessage`, `CorpusEntry`, `Media`, `BotStatus`.
- `db/` — storage: `models/` (SQLAlchemy ORM, one file per table), `repositories/` (an
  interface per table in `interfaces/`, its SQLAlchemy implementation in `sqlalchemy/`, shared
  logic in `sqlalchemy/mixins.py`), `unit_of_work/` (one transaction over all repositories),
  `migrations/` (Alembic), `engine.py`, `migrate.py`.
- `services/` — what the bot does: `chat_service.py` (messages and commands), `reply_service.py`
  (prompt + LLM), `address_check.py` (is a message aimed at Ostap?), `reply_coordinator.py`,
  `triggers.py`, `budget.py`, `retriever.py`.
- `llm/` — `client.py` (the only provider-aware module), `prompt.py`, `persona.py`, `embeddings.py`.
- `bot/` — aiogram: `handlers/`, `filters.py`, `delivery.py`, `app.py`.
- `prepare/` — the offline CLI and the Telegram export parser.

### Database migrations

Tables come only from Alembic migrations in `src/mimicbot/db/migrations/`; `mimicbot` and
`mimicbot-prepare` apply them automatically on start. To change the schema: edit or add a model in
`src/mimicbot/db/models/`, run `uv run alembic revision --autogenerate -m "what changed"`, review
the generated file in `migrations/versions/`, commit it.
