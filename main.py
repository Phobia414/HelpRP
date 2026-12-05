import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select

from config import MOTHER_BOT_TOKEN
from database import init_db, async_session
from models import ChildBot
from mother.handlers import router as mother_router
from mother.payments import router as mother_payments_router  # если вынесены
from child.handlers import router as child_user_router
from child.admin_handlers import router as child_admin_router
from middlewares import MotherAdminMiddleware, ChildContextMiddleware

logging.basicConfig(level=logging.INFO)


async def start_child_bot(token: str):
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(ChildContextMiddleware())
    dp.callback_query.middleware(ChildContextMiddleware())
    dp.include_routers(child_admin_router, child_user_router)
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


async def main():
    await init_db()

    # Материнский бот
    mother_bot = Bot(
        token=MOTHER_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode="HTML"),
    )
    mother_dp = Dispatcher(storage=MemoryStorage())
    mother_dp.message.middleware(MotherAdminMiddleware())
    mother_dp.callback_query.middleware(MotherAdminMiddleware())
    mother_dp.include_routers(mother_payments_router, mother_router)

    # Загружаем всех дочерних ботов
    async with async_session() as session:
        children = (await session.execute(
            select(ChildBot).where(ChildBot.is_active == True)
        )).scalars().all()

    tasks = [asyncio.create_task(mother_dp.start_polling(mother_bot))]
    for child in children:
        tasks.append(asyncio.create_task(start_child_bot(child.token)))

    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())