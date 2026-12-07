import asyncio
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
import uvicorn

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select

from config import MOTHER_BOT_TOKEN, WEBHOOK_BASE_URL
from database import init_db, async_session
from models import ChildBot
from mother.handlers import router as mother_router
from middlewares import MotherAdminMiddleware
from bot_manager import bot_manager

logging.basicConfig(level=logging.INFO)


async def start_mother_bot():
    mother_bot = Bot(token=MOTHER_BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    mother_dp = Dispatcher(storage=MemoryStorage())
    mother_dp.message.middleware(MotherAdminMiddleware())
    mother_dp.callback_query.middleware(MotherAdminMiddleware())
    mother_dp.include_routers(mother_router)

    # Удаляем вебхук материнского бота на всякий случай, если стоял
    await mother_bot.delete_webhook(drop_pending_updates=True)
    await mother_dp.start_polling(mother_bot)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()

    # Асинхронная функция для настройки одного бота
    async def setup_child_bot(child):
        try:
            await bot_manager.add_bot(child.token, child.bot_id)
            if WEBHOOK_BASE_URL:
                await bot_manager.bots[child.bot_id].set_webhook(
                    f"{WEBHOOK_BASE_URL}/webhook/{child.bot_id}",
                    drop_pending_updates=True
                )
        except Exception as e:
            logging.error(f"Ошибка запуска бота {child.bot_id}: {e}")

    async with async_session() as session:
        children = (await session.execute(select(ChildBot).where(ChildBot.is_active == True))).scalars().all()

        # Запускаем всех ботов ПАРАЛЛЕЛЬНО для мгновенного старта
        if children:
            await asyncio.gather(*(setup_child_bot(child) for child in children))

    # Запускаем материнского бота в фоне
    asyncio.create_task(start_mother_bot())

    yield

    for bot in bot_manager.bots.values():
        await bot.session.close()


app = FastAPI(lifespan=lifespan)


@app.post("/webhook/{bot_id}")
async def telegram_webhook(bot_id: int, request: Request):
    return await bot_manager.process_update(bot_id, request)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)