import logging
import copy
import asyncio
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from fastapi import Request
from middlewares import ChildContextMiddleware
from child.handlers import router as child_user_router
from child.admin_handlers import router as child_admin_router
from child.fallback import router as child_fallback_router


class BotManager:
    def __init__(self):
        self.bots = {}
        self.dispatchers = {}

    async def add_bot(self, token: str, bot_id: int):
        if bot_id in self.bots:
            await self.remove_bot(bot_id)

        try:
            bot = Bot(token=token, default=DefaultBotProperties(parse_mode="HTML"))
            dp = Dispatcher(storage=MemoryStorage())

            dp.message.middleware(ChildContextMiddleware())
            dp.callback_query.middleware(ChildContextMiddleware())
            dp.chat_member.middleware(ChildContextMiddleware())

            dp.include_routers(
                copy.deepcopy(child_admin_router),
                copy.deepcopy(child_user_router),
                copy.deepcopy(child_fallback_router)
            )

            self.bots[bot_id] = bot
            self.dispatchers[bot_id] = dp
            logging.info(f"Бот {bot_id} добавлен в менеджер.")
        except Exception as e:
            logging.error(f"Ошибка при инициализации бота {bot_id}: {e}")

    async def remove_bot(self, bot_id: int):
        if bot_id in self.bots:
            bot = self.bots.pop(bot_id)
            self.dispatchers.pop(bot_id)
            try:
                await bot.delete_webhook(drop_pending_updates=True)
                await bot.session.close()
            except Exception:
                pass

    async def _process_update_bg(self, bot, dp, update):
        """Фоновая обработка, чтобы не задерживать ответ Telegram"""
        try:
            await dp.feed_webhook_update(bot, update)
        except Exception as e:
            logging.error(f"Ошибка обработки вебхука: {e}")

    async def process_update(self, bot_id: int, request: Request):
        bot = self.bots.get(bot_id)
        dp = self.dispatchers.get(bot_id)
        if not bot or not dp: return {"status": "bot_not_running"}

        from aiogram.types import Update
        update_data = await request.json()
        update = Update(**update_data)

        # Мгновенно отвечаем "ok", а сообщение обрабатываем в фоне
        asyncio.create_task(self._process_update_bg(bot, dp, update))
        return {"status": "ok"}


bot_manager = BotManager()