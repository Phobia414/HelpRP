from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message
from sqlalchemy import select
import logging
from database import async_session
from models import BotAdmin, ChildBot
from config import MOTHER_ADMIN_ID


class MotherAdminMiddleware(BaseMiddleware):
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
            # Ищем дочернего бота по ID
            child = (await session.execute(
                select(ChildBot).where(ChildBot.bot_id == bot.id)
            )).scalar_one_or_none()

            if not child:
                logging.warning(f"Бот {bot.id} не найден в БД.")
                return  # Если бота нет в БД, дальше не идем

            # Ищем админа
            admin = (await session.execute(
                select(BotAdmin).where(BotAdmin.bot_id == child.id, BotAdmin.user_id == user.id)
            )).scalar_one_or_none()

            # Передаем в хендлеры
            data["child"] = child
            data["bot_admin"] = admin

        return await handler(event, data)