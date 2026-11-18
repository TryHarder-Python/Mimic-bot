# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## How to work here

The owner is writing this project **by hand to learn how to build LLM-powered Telegram bots**. Default to explaining, reviewing, answering questions and pointing at the relevant part of the spec/plan. Do not write or scaffold implementation code unless the owner explicitly asks for it in that request.

## Project

MimicBot is a Telegram group bot (aiogram 3) that talks like a real group member, Ostap, while he's away (he consented). Status: scaffold only. The design and the task-by-task plan are the source of truth:

- Spec: `docs/superpowers/specs/2026-11-12-mimicbot-design.md`
- Plan (10 tasks, interfaces + tests per task): `docs/superpowers/plans/2026-11-18-mimicbot.md`

## Commands

uv-managed, Python 3.14 (`.python-version`).

```bash
uv sync                                   # install deps
uv run mimicbot                            # run the bot (entry: mimicbot:main)
uv run pytest                             # all tests (pytest config per plan Task 1)
uv run pytest tests/test_triggers.py::test_name_forms -v   # single test
uv run mimicbot-prepare --export result.json               # planned: one-time offline prep (host only)
docker compose up -d --build              # planned: run bot in Docker with ./data volume
```

## Architecture (planned)

Two entry points share one package `src/mimicbot/`:

- **`mimicbot-prepare` (offline, runs on host):** streams the Telegram export once and fills one SQLite DB: Ostap's example corpus (each Ostap message + the message he replied to) with local embeddings, an LLM-written Ostap profile, per-person notes for ~80 key members keyed by Telegram `user_id`, and seed recent history. Resumable/idempotent; throttled for the free LLM tier.
- **`mimicbot` (bot, runs in Docker):** stores every group message, decides whether to reply (reply-to-bot > @mention > name match > 1% random with 10-min cooldown), checks a daily request budget (random replies stop at 70%), assembles a prompt (profile + guardrails + facts file + people notes + top-k similar Ostap examples + last ~60 messages), calls the LLM, sends ≤3 short Ukrainian messages as a Telegram reply. One reply in flight at a time; errors/429 → silent.

Key cross-cutting choices:
- LLM via the `openai` SDK against an OpenAI-compatible endpoint (default Gemini free tier). Switching provider = `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` only; keep provider specifics inside `llm.py`.
- Embeddings are local (fastembed, `paraphrase-multilingual-mpnet-base-v2`); onnxruntime needs macOS 14+ on the host.
- Hand-editable files in `data/`: `profile.md` overrides the DB profile; `facts.md` holds true facts/topics to dodge and is read on every reply.
- Telegram privacy mode must be disabled in BotFather or the bot won't see group messages.

## Data gotchas

- `result.json` (Telegram Desktop export, private) and `data/` are git-ignored and must never be committed or copied into the Docker image. It was once accidentally staged by the IDE — check `git status` before committing.
- **Ostap is `user1000001`** (display name "S"). `user1000002` "Ostap 2" is a different person; name mentions in replies to him must not trigger the bot.
- Export quirks: `text` is a string or a list of strings/entity dicts; media/sticker messages may have no `text` key; `from_id` can be `channel…`; non-`"message"` types are service events; use `date_unixtime`; no usernames in the export. Live Bot API group id = `-100` + export `id` → `-1001234567890`.
