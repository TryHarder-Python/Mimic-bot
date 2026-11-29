"""All bot routers. Every message first passes `AllowedChat`; admin commands are tried
before the catch-all chat handler. Handler and filter dependencies (`chat_service`,
`settings`) come from the Dispatcher's workflow data, see `bot/app.py`."""

from aiogram import Router

from mimicbot.bot.filters import AllowedChat
from mimicbot.bot.handlers import admin, chat

router = Router(name="mimicbot")
router.message.filter(AllowedChat())
router.include_routers(admin.router, chat.router)
