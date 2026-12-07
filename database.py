import os
import logging
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from config import DATABASE_URL

# Настройка папки
if DATABASE_URL.startswith("sqlite+aiosqlite:///"):
    db_path = DATABASE_URL.replace("sqlite+aiosqlite:///", "")
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def init_db():
    logging.info("=== [DB] НАЧАЛО СОЗДАНИЯ ТАБЛИЦ ===")
    try:
        async with engine.begin() as conn:
            # Создаем все таблицы
            await conn.run_sync(Base.metadata.create_all)
        logging.info("=== [DB] ТАБЛИЦЫ УСПЕШНО СОЗДАНЫ ===")
    except Exception as e:
        logging.error(f"=== [DB] ОШИБКА: {e} ===")
        raise e # Пробрасываем ошибку, чтобы хостинг видел её

async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session