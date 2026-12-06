# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## How to work here

The owner is writing this project **by hand to learn how to build LLM-powered Telegram bots**. Default to explaining, reviewing, answering questions and pointing at the relevant part of the spec/plan. Do not write or scaffold implementation code unless the owner explicitly asks for it in that request.

## Project

MimicBot is a Telegram group bot (aiogram 3) that talks like a real group member, Ostap, while he's away (he consented). Status: all 10 plan tasks implemented (2026-11-27), bot layer refactored into handlers/ + ChatService (2026-11-29), storage refactored to SQLAlchemy + repositories + Unit of Work and modules grouped into folders (merged to main 2026-12-05; 165 tests pass); the manual end-to-end run in the real group (plan Task 10 Step 9) is still pending. Source of truth for intent:

- Spec: `docs/superpowers/specs/2026-11-12-mimicbot-design.md`
- Plan (10 tasks, interfaces + tests per task): `docs/superpowers/plans/2026-11-18-mimicbot.md`
- Storage refactor: spec `docs/superpowers/specs/2026-12-04-repositories-uow-design.md`, plan `docs/superpowers/plans/2026-12-04-repositories-uow.md`
- Setup/usage for humans: `README.md`; every env var with comments: `.env.example`

## Commands

uv-managed, Python 3.14 (`.python-version`). No git remote configured.

```bash
uv sync                                   # install deps (incl. dev group: pytest, pytest-asyncio)
uv run pytest                             # all tests (testpaths=tests, asyncio_mode=auto)
uv run pytest tests/services/test_triggers.py::test_name_forms -v   # single test
uv run mimicbot                            # run the bot locally (entry: mimicbot:main → bot/app.run)
uv run mimicbot-prepare --export result.json               # offline prep, host only; safe to re-run
#   --skip-profile --skip-notes  (no LLM calls)  --force  (regenerate)  --extra-export F  --seed N
docker compose up -d --build && docker compose logs -f bot   # bot in Docker, ./data mounted at /app/data
uv run alembic revision --autogenerate -m "what changed"     # new migration after editing db/models/ (alembic.ini post-write hooks run ruff check --fix + format on it)
ruff check --fix src tests                # lint + import order (ruff installed globally; config in pyproject.toml)
ruff format src tests                     # format (line-length 120); `--check` to only report
```

## Architecture

Package `src/mimicbot/`, folders by kind (tests in `tests/` mirror them): `dto/`, `db/`, `services/`, `llm/`, `bot/`, `prepare/`. Two entry points; both build the engine, run Alembic `upgrade head` (creates the DB on first run) and pass services a Unit of Work factory:

- **`mimicbot-prepare`** (`prepare/cli.py`, runs on host): streams the export (several ijson passes, ~6 s each; parser in `prepare/export_parser.py`) → `prepare/corpus.py` (Ostap message + replied-to or 3 previous messages as context), embeddings, `prepare/generate.py` (profile, people notes; throttled by `PREPARE_RPM`, skips existing, stops after 5 consecutive LLM failures), seeds last 200 messages, copies `data_templates/facts.md`. Each step commits on its own.
- **`mimicbot`** (`bot/`): `bot/handlers/` (root router with `AllowedChat` filter → `admin.py` router: commands guarded by `IsAdmin` from `bot/filters.py`, then `chat.py` router: catch-all) → `services/chat_service.py` (`ChatService`: stores each message, on/off switch, status; `services/triggers.py` reply-to-bot > @mention > name > context > random+cooldown; context (off unless `CONTEXT_REPLIES=true`) = bot spoke ≤ `CONTEXT_WINDOW_MINUTES` ago and not a reply to another person → wait for the sender's burst to end → skip if the bot already answered them since → `services/address_check.py` yes/no LLM call; `services/reply_coordinator.py` = one reply in flight, one pending slot for direct triggers and one for context jobs (the older pending job runs first), random dropped) → `services/reply_service.py` (`ReplyService.generate`: budget, prompt via `llm/prompt.py`/`llm/persona.py`, LLM, ≤3 parts) → `bot/delivery.py` (`TelegramSender`: typing delay, send; first part as reply).
- **Storage (`db/`)**: `models/` (SQLAlchemy ORM, one file per table; `Base` gives every table an `id` primary key, each model's `natural_key` is a unique constraint), `repositories/interfaces/` (one `abc.ABC` per table: messages, users, notes, corpus, state) + `repositories/sqlalchemy/` (implementations named `<Entity>SqlAlchemyRepository`, e.g. `MessageSqlAlchemyRepository`; `mixins.py`: `GetByMixin`, `UpsertMixin`), `unit_of_work/` (`UnitOfWork` interface + `SqlAlchemyUnitOfWork`), `migrations/` (Alembic, `0001_initial`), `engine.py` (SQLite: WAL + busy_timeout), `migrate.py`.
- Shared: `config.py` (`Settings`), `dto/` (`ChatMessage` + `from_aiogram`, `Media`, `CorpusEntry`, `BotStatus`), `llm/client.py`, `llm/embeddings.py` + `services/retriever.py`, `services/budget.py`.

Conventions:
- `llm/client.py` is the only provider-aware module; switching provider = `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` (+ optional `LLM_REASONING_EFFORT`). Any LLM error/429/empty output → `[]` → bot stays silent.
- Handlers are thin: aiogram `Message` → `ChatMessage.from_aiogram` → `ChatService`. Business logic lives in `services/`, which has no aiogram code (sending goes through the `Sender` protocol; only `dto/chat_message.py` imports aiogram's `ContentType` for `from_aiogram`).
- Services get a `UnitOfWorkFactory` and depend only on interfaces (`mimicbot.db.unit_of_work`, `mimicbot.db.repositories`); only `bot/app.py`, `prepare/cli.py` and tests import SQLAlchemy implementations. Repositories return DTOs, never ORM objects, and never commit.
- One short Unit of Work per step (`async with uow() as u: …; await u.commit()`). Never await an LLM call, a Telegram send or embedding work inside a UoW that has written: SQLite has one writer, others would hit `database is locked`.
- Dialect-specific SQL only in `db/repositories/sqlalchemy/mixins.py`; mixins only for logic used by 2+ repositories. Schema only via Alembic migrations (no `create_all`).
- Handler and filter dependencies come from `Dispatcher(settings=..., chat_service=...)` workflow data in `bot/app.py`, injected by parameter name.
- Non-text content is a `Media` enum member (`dto/media.py`); each adapter (export parser, aiogram) maps its own names to it.
- Runtime config comes from `Settings` only (no DB overrides). The `settings` table holds state, read and written only through `StateRepository` (keys in its `StateKey` enum): `enabled` (global kill switch), `last_bot_reply_at:<chat_id>` (cooldown, per chat), `budget:<day>`, `persona_profile`.
- Budget: `DAILY_REQUEST_BUDGET` for all LLM calls; random replies, context checks and context replies stop once the day's total reaches `RANDOM_REPLY_BUDGET` (140).
- The bot's own past messages are shown to the model as "Ostap"; Ostap's export lines ("S") are relabelled "Ostap" in corpus/samples too.
- Hand-editable `data/profile.md` overrides the DB profile; `data/facts.md` is read on every reply.

## Testing

- Tests live in repo-root `tests/` (a package, subfolders mirror `src/mimicbot/`): `conftest.py` has the DB fixtures — `engine` (temp SQLite file migrated to head, `busy_timeout_ms=200` so a lock held by mistake fails fast), `session_factory`, `session` (for repository tests), `uow` (the `SqlAlchemyUnitOfWork` factory services get); shared doubles in `tests/fakes.py` (`FakeEmbedder`, `FakeLLM`, `FakeRetriever`, `FakeBot` with async `me()` like the real Bot, `FakeReplyService`, `FakeSender`), imported as `from tests.fakes import ...`; fixture export `tests/fixtures/mini_export.json` (invented text).
- Build settings in tests with `Settings(_env_file=None, ...)` — the default reads the real repo-root `.env`.
- `tests/bot/test_handlers.py` feeds real `Update`s through one module-level `Dispatcher` (routers attach only once) with a fake `ChatService`; `ChatService` logic is tested with `FakeReplyService` + `FakeSender` on the real `uow`.
- `prepare/cli.py` imports `FastEmbedder`/`LLMClient` as module names so tests can monkeypatch `cli.FastEmbedder` / `cli.LLMClient`.

## Gotchas

- `Settings`: `extra="ignore"`, empty env values = unset; `DATABASE_URL` (SQLAlchemy URL, default `sqlite+aiosqlite:///data/mimicbot.db`) replaced `DB_PATH`; `TELEGRAM_BOT_TOKEN` is accepted for `BOT_TOKEN` (owner's `.env` uses it); `require_bot()` raises `ConfigError` → `main()` exits with a one-line message.
- openai SDK 3.x depends on `httpx2`, not `httpx` (e.g. `openai.APIConnectionError(request=httpx2.Request(...))`).
- Gemini (checked 2026-11-27): docs moved to `aistudio.google.com/docs/…`; `gemini-2.5-flash` is deprecated (re-routed from 2026-12-01), default is `gemini-3.8-flash`; Gemini 3 always "thinks" and thinking counts toward `max_tokens` (default 4096); free-tier RPD only visible in AI Studio.
- `Bot` is created without `parse_mode` (LLM text may contain `<`). Live messages with `sender_chat` (anonymous admins, channel posts) use the chat as sender, since `from_user` is a placeholder there.
- Embedding model (~1 GB) is cached in `data/models`, shared with the container through the volume; onnxruntime needs macOS 14+ on the host.
- Telegram privacy mode must be disabled in BotFather or the bot won't see group messages.

## Data gotchas

- `result.json` (Telegram Desktop export, private) and `data/` are git-ignored and excluded by `.dockerignore`; never commit them or copy them into the image. It was once accidentally staged by the IDE — check `git status` before committing.
- **Ostap is `user1000001`** (display name "S"). `user1000002` "Ostap 2" is a different person; name mentions in replies to him must not trigger the bot.
- Export quirks: `text` is a string or a list of strings/entity dicts; media/sticker messages may have no `text` key; documents have `file` but no `media_type`; `from_id` can be `channel…`; non-`"message"` types are service events; use `date_unixtime`; no usernames in the export. Live Bot API group id = `-100` + export `id` → `-1001234567890`.
