import json
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from database import async_session
from models import Application, ChildBot, Role
from keyboards import child_admin_menu_kb, application_kb
from child.states import AdminEditStates

router = Router()


@router.message(Command("admin"))
async def admin_menu(message: Message, child, bot_admin):
    if not bot_admin:
        return await message.answer("⛔ У вас нет прав администратора в этом боте.")
    await message.answer(f"⚙️ **Админ-панель** @{child.username}", reply_markup=child_admin_menu_kb(bot_admin))


@router.callback_query(F.data == "child:menu")
async def back_to_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    await call.message.edit_text(f"⚙️ **Админ-панель** @{child.username}", reply_markup=child_admin_menu_kb(bot_admin))
    await call.answer()


# --- ЗАЯВКИ ---
@router.callback_query(F.data == "child:apps")
async def show_apps(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        apps = (await session.execute(
            select(Application).where(Application.bot_id == child.id, Application.status == "pending"))).scalars().all()

    if not apps:
        return await call.answer("Новых заявок нет.", show_alert=True)

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    for app in apps:
        kb.button(text=f"Заявка #{app.id} | {app.role_name}", callback_data=f"child:view_app:{app.id}")
    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(1)
    await call.message.edit_text("📥 **Новые заявки:**\nНажми на заявку, чтобы просмотреть анкету.",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("child:view_app:"))
async def view_app(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app: return await call.answer("Заявка не найдена", show_alert=True)

    text = f"📝 **Заявка #{app.id}**\n👤 Игрок: @{app.player_username}\n🎭 Роль: {app.role_name}\n\n**Ответы:**\n"
    try:
        answers = json.loads(app.survey_data)
        for k, v in answers.items():
            text += f"• {k}: {v}\n"
    except:
        text += f"{app.survey_data}"

    await call.message.edit_text(text, reply_markup=application_kb(app.id, bot_admin))
    await call.answer()


@router.callback_query(F.data.startswith("child:accept:"))
async def accept_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin or (not bot_admin.is_main and not bot_admin.can_accept):
        return await call.answer("⛔ Нет прав", show_alert=True)

    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app or app.status != "pending": return await call.answer("Уже обработано", show_alert=True)

        app.status = "accepted"
        if app.role_id:
            role = (await session.execute(select(Role).where(Role.id == app.role_id))).scalar_one_or_none()
            if role: role.is_taken = True
        await session.commit()

    await call.message.edit_text(f"✅ Заявка #{app_id} принята.")
    await call.answer("Принято")

    # Если включена авто-выдача ссылки
    if child.link_mode == "auto" and child.link_url:
        try:
            await call.bot.send_message(app.player_id,
                                        f"🎉 Твоя заявка принята!\n\nРоль: {app.role_name}\nСсылка: {child.link_url}")
        except:
            pass


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin or (not bot_admin.is_main and not bot_admin.can_decline):
        return await call.answer("⛔ Нет прав", show_alert=True)

    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app or app.status != "pending": return await call.answer("Уже обработано", show_alert=True)

        app.status = "declined"
        await session.commit()

    await call.message.edit_text(f"❌ Заявка #{app_id} отклонена.")
    await call.answer("Отклонено")
    try:
        await call.bot.send_message(app.player_id, f"Заявка #{app_id} отклонена админом.")
    except:
        pass


# --- ПРИВЕТСТВИЕ ---
@router.callback_query(F.data == "child:welcome")
async def edit_welcome(call: CallbackQuery, state: FSMContext, child, bot_admin):
    if not bot_admin or (not bot_admin.is_main and not bot_admin.can_edit_welcome):
        return await call.answer("Нет прав", show_alert=True)
    await state.set_state(AdminEditStates.waiting_for_welcome_text)
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:menu")
    await call.message.edit_text(f"Текущий текст:\n\n`{child.welcome_text}`\n\nПришли новый текст для приветствия:",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_welcome_text)
async def save_welcome(message: Message, state: FSMContext, child, bot_admin):
    if not bot_admin: return
    async with async_session() as session:
        c = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        c.welcome_text = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Приветствие обновлено!")
    await admin_menu(message, child, bot_admin)