import logging
from aiogram import BaseMiddleware
from aiogram.types import Message
from sqlalchemy import select
from database import async_session
from models import BotAdmin, ChildBot
from config import MOTHER_ADMIN_ID

class MotherAdminMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user and user.id != MOTHER_ADMIN_ID:
            if isinstance(event, Message):
                await event.answer("⛔ Это бот платформы.")
            return
        return await handler(event, data)

class ChildContextMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        bot = data["bot"]
        user = data.get("event_from_user")
        if not user: return await handler(event, data)

        async with async_session() as session:
            child = (await session.execute(select(ChildBot).where(ChildBot.bot_id == bot.id))).scalar_one_or_none()
            if not child:
                logging.warning(f"Child {bot.id} not found in DB")
                return

            admin = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id, BotAdmin.user_id == user.id))).scalar_one_or_none()
            data["child"] = child
            data["bot_admin"] = admin
        return await handler(event, data)