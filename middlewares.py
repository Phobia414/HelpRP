from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from sqlalchemy import select
from database import async_session
from models import BotAdmin, ChildBot
from config import MOTHER_ADMIN_ID


class MotherAdminMiddleware(BaseMiddleware):
    """Пускает в материнского бота только MOTHER_ADMIN_ID."""
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user and user.id != MOTHER_ADMIN_ID:
            if isinstance(event, Message):
                await event.answer("⛔ Это бот платформы. Тебе нужен свой дочерний бот.")
            return
        return await handler(event, data)


class ChildContextMiddleware(BaseMiddleware):
    """Для дочерних ботов: подгружает ChildBot и BotAdmin."""
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        bot = data["bot"]
        user = data.get("event_from_user")
        if not user:
            return await handler(event, data)

        async with async_session() as session:
            child = (await session.execute(
                select(ChildBot).where(ChildBot.bot_id == bot.id, ChildBot.is_active == True)
            )).scalar_one_or_none()
            if not child:
                return

            admin = (await session.execute(
                select(BotAdmin).where(BotAdmin.bot_id == child.id, BotAdmin.user_id == user.id)
            )).scalar_one_or_none()

            data["child"] = child
            data["bot_admin"] = admin

        return await handler(event, data)