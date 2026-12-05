import os
from dotenv import load_dotenv

load_dotenv()

MOTHER_BOT_TOKEN = os.getenv("MOTHER_BOT_TOKEN")
MOTHER_ADMIN_ID = int(os.getenv("MOTHER_ADMIN_ID", 0))
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///bot.db")