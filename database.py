import os
import logging
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text, inspect
from config import DATABASE_URL

if DATABASE_URL.startswith("sqlite+aiosqlite:///"):
    db_path = DATABASE_URL.replace("sqlite+aiosqlite:///", "")
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def _auto_migrate(connection):
    """Проверяет базу и автоматически добавляет недостающие колонки"""
    inspector = inspect(connection)
    existing_tables = inspector.get_table_names()

    for table_name, table in Base.metadata.tables.items():
        if table_name in existing_tables:
            existing_cols = [c["name"] for c in inspector.get_columns(table_name)]

            for col in table.columns:
                if col.name not in existing_cols:
                    col_type = col.type.compile(connection.dialect)
                    default = ""
                    if col.default is not None:
                        if col.default.is_scalar:
                            val = col.default.arg
                            if isinstance(val, str):
                                val = f"'{val}'"
                            elif isinstance(val, bool):
                                val = "1" if val else "0"
                            default = f"DEFAULT {val}"

                    stmt = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type} {default}"
                    try:
                        connection.execute(text(stmt))
                        logging.info(f"✅ [Миграция] Добавлена колонка '{col.name}' в '{table_name}'")
                    except Exception as e:
                        logging.error(f"❌ [Миграция] Ошибка '{col.name}': {e}")


async def init_db():
    logging.info("=== Проверка структуры базы данных ===")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(_auto_migrate)
        logging.info("=== База данных готова ===")
    except Exception as e:
        logging.critical(f"Критическая ошибка БД: {e}")
        raise e


async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session