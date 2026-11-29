"""/mimic_on, /mimic_off, /mimic_status for the owner and group admins.

`IsAdmin` sits on each handler after `Command`, not on the router: a router filter runs for
every message, and the admin check may call the Bot API."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from mimicbot.bot.filters import IsAdmin
from mimicbot.chat_service import BotStatus, ChatService

router = Router(name="admin")


@router.message(Command("mimic_on"), IsAdmin())
async def cmd_on(message: Message, chat_service: ChatService) -> None:
    chat_service.set_enabled(True)
    await message.reply("Остап знову на зв'язку ✅")


@router.message(Command("mimic_off"), IsAdmin())
async def cmd_off(message: Message, chat_service: ChatService) -> None:
    chat_service.set_enabled(False)
    await message.reply("Остап мовчить ⛔")


@router.message(Command("mimic_status"), IsAdmin())
async def cmd_status(message: Message, chat_service: ChatService) -> None:
    await message.reply(status_text(chat_service.status()))


@router.message(Command("mimic_on", "mimic_off", "mimic_status"))
async def not_admin(message: Message) -> None:
    """Someone else tried an admin command: ignore it. Without this handler it would reach
    the chat router, be stored and answered as Ostap ("/mimic_off" contains his name)."""


def status_text(status: BotStatus) -> str:
    return "\n".join([
        f"MimicBot: {'увімкнено ✅' if status.enabled else 'вимкнено ⛔'}",
        f"Модель: {status.model}",
        f"Випадкові відповіді: {status.chance * 100:g}%",
        f"Запити до LLM сьогодні: {status.used}/{status.limit}",
        f"Повідомлень збережено: {status.stored}",
    ])
