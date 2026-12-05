from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from sqlalchemy import select
from database import async_session
from models import Application
from keyboards import child_admin_menu_kb

router = Router()

@router.message(Command("admin"))
async def admin_menu(message: Message, child, bot_admin):
    if not bot_admin: return await message.answer("⛔ Нет прав.")
    await message.answer(f"⚙️ Админ-панель @{child.username}", reply_markup=child_admin_menu_kb(bot_admin.is_main, {}))

@router.callback_query(F.data.startswith("child:accept:"))
async def accept_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app or app.status != "pending": return await call.answer("Уже обработано", show_alert=True)
        app.status = "accepted"
        await session.commit()
    await call.message.edit_text(f"✅ Заявка #{app_id} принята.")
    await call.answer("Принято")

@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app or app.status != "pending": return await call.answer("Уже обработано", show_alert=True)
        app.status = "declined"
        await session.commit()
    await call.message.edit_text(f"❌ Заявка #{app_id} отклонена.")
    await call.answer("Отклонено")