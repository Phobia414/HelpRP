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
    try:
        mother_bot = Bot(token=MOTHER_BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
        mother_dp = Dispatcher(storage=MemoryStorage())
        mother_dp.message.middleware(MotherAdminMiddleware())
        mother_dp.callback_query.middleware(MotherAdminMiddleware())
        mother_dp.include_routers(mother_router)

        # Сносим вебхуки при старте, чтобы избежать конфликтов
        await mother_bot.delete_webhook(drop_pending_updates=True)
        logging.info("=== МАТЕРИНСКИЙ БОТ ЗАПУЩЕН ===")
        await mother_dp.start_polling(mother_bot)
    except Exception as e:
        logging.critical(f"!!! ОШИБКА МАТЕРИНСКОГО БОТА: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("=== ЗАПУСК ПРИЛОЖЕНИЯ ===")

    # 1. СНАЧАЛА ЖДЕМ СОЗДАНИЯ БАЗЫ (строго синхронно)
    await init_db()

    # 2. Запускаем дочерних ботов
    async def setup_child_bot(child):
        try:
            await bot_manager.add_bot(child.token, child.bot_id)
            if WEBHOOK_BASE_URL:
                await bot_manager.bots[child.bot_id].set_webhook(
                    f"{WEBHOOK_BASE_URL}/webhook/{child.bot_id}",
                    drop_pending_updates=True
                )
            logging.info(f"=== ДОЧЕРНИЙ БОТ {child.bot_id} ЗАПУЩЕН ===")
        except Exception as e:
            logging.error(f"Ошибка запуска дочернего бота {child.bot_id}: {e}")

    try:
        async with async_session() as session:
            children = (await session.execute(select(ChildBot).where(ChildBot.is_active == True))).scalars().all()
            if children:
                await asyncio.gather(*(setup_child_bot(child) for child in children))
    except Exception as e:
        logging.error(f"Ошибка при загрузке дочерних ботов: {e}")

    # 3. Запускаем материнского бота в фоне
    asyncio.create_task(start_mother_bot())

    logging.info("=== СЕРВЕР ГОТОВ К РАБОТЕ ===")
    yield

    for bot in bot_manager.bots.values():
        await bot.session.close()


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def healthcheck():
    return {"status": "ok"}


@app.post("/webhook/{bot_id}")
async def telegram_webhook(bot_id: int, request: Request):
    return await bot_manager.process_update(bot_id, request)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)