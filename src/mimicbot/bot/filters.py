"""aiogram filters. Like handlers, they get dependencies by parameter name: `settings` from
the Dispatcher's workflow data, `bot` from aiogram itself."""

import logging

from aiogram import Bot
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Filter
from aiogram.types import Message

from mimicbot.config import Settings

log = logging.getLogger(__name__)

_ADMIN_STATUSES = {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


class AllowedChat(Filter):
    """Only GROUP_CHAT_ID and the owner's private chat. Other chats are logged once each."""

    def __init__(self) -> None:
        self._ignored: set[int] = set()

    async def __call__(self, message: Message, settings: Settings) -> bool:
        chat = message.chat
        if chat.id == settings.group_chat_id:
            return True
        if chat.type == ChatType.PRIVATE and chat.id == settings.owner_user_id:
            return True
        if chat.id not in self._ignored:
            self._ignored.add(chat.id)
            log.info(
                "ignoring chat %s (%s): not GROUP_CHAT_ID / owner's private chat",
                chat.id, chat.title or chat.type
            )
        return False


class IsAdmin(Filter):
    """The owner, an anonymous admin of this group, or the group's administrator/creator."""

    async def __call__(self, message: Message, bot: Bot, settings: Settings) -> bool:
        if message.sender_chat is not None:
            return message.sender_chat.id == message.chat.id  # anonymous admin of this group
        user = message.from_user
        if user is None:
            return False
        if user.id == settings.owner_user_id:
            return True
        if message.chat.type == ChatType.PRIVATE:
            return False

        try:
            member = await bot.get_chat_member(message.chat.id, user.id)
        except TelegramAPIError:
            log.exception("could not check admin status of %s", user.id)
            return False

        return member.status in _ADMIN_STATUSES
