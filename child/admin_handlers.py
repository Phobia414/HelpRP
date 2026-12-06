import json
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, delete
from database import async_session
from models import Application, ChildBot, Role, SurveyQuestion
from keyboards import child_admin_menu_kb, application_kb
from child.states import AdminEditStates
from aiogram.utils.keyboard import InlineKeyboardBuilder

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

    kb = InlineKeyboardBuilder()
    if not apps:
        kb.button(text="⬅️ Назад", callback_data="child:menu")
        return await call.message.edit_text("📥 Новых заявок нет.", reply_markup=kb.as_markup())

    for a in apps:
        kb.button(text=f"Заявка #{a.id} | {a.role_name}", callback_data=f"child:view_app:{a.id}")
    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(1)
    await call.message.edit_text("📥 **Новые заявки:**", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("child:view_app:"))
async def view_app(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        a = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not a: return await call.answer("Не найдено", show_alert=True)

    text = f"📝 **Заявка #{a.id}**\n👤 @{a.player_username}\n🎭 Роль: {a.role_name}\n\n"
    try:
        ans = json.loads(a.survey_data)
        for k, v in ans.items():
            text += f"• {k}: {v}\n"
    except:
        text += str(a.survey_data)

    await call.message.edit_text(text, reply_markup=application_kb(a.id, bot_admin))
    await call.answer()


@router.callback_query(F.data.startswith("child:accept:"))
async def accept_app(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        a = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not a or a.status != "pending": return await call.answer("Уже обработано", show_alert=True)
        a.status = "accepted"
        if a.role_id:
            r = (await session.execute(select(Role).where(Role.id == a.role_id))).scalar_one_or_none()
            if r: r.is_taken = True
        await session.commit()

    await call.message.edit_text(f"✅ Заявка #{app_id} принята.")
    await call.answer()
    if child.link_mode == "auto" and child.link_url:
        try:
            await call.bot.send_message(a.player_id, f"🎉 Принято!\nРоль: {a.role_name}\nСсылка: {child.link_url}")
        except:
            pass


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_app(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        a = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not a or a.status != "pending": return await call.answer("Уже обработано", show_alert=True)
        a.status = "declined"
        await session.commit()

    await call.message.edit_text(f"❌ Заявка #{app_id} отклонена.")
    await call.answer()
    try:
        await call.bot.send_message(a.player_id, "❌ Ваша заявка отклонена.")
    except:
        pass


# --- ПРИВЕТСТВИЕ ---
@router.callback_query(F.data == "child:welcome")
async def edit_welcome(call: CallbackQuery, state: FSMContext, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    await state.set_state(AdminEditStates.waiting_for_welcome_text)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:menu")
    await call.message.edit_text(f"Текущий текст:\n\n`{child.welcome_text}`\n\nОтправь новый текст:",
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


# --- РОЛИ ---
@router.callback_query(F.data == "child:roles")
async def menu_roles(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id))).scalars().all()

    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить роль", callback_data="child:add_role")
    for r in roles:
        st = " (занята)" if r.is_taken else ""
        kb.button(text=f"❌ {r.name}{st}", callback_data=f"child:del_role:{r.id}")
    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(1)
    await call.message.edit_text("🎭 **Роли флуда**\nНажми на роль, чтобы удалить:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "child:add_role")
async def add_role_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_role_name)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:roles")
    await call.message.edit_text("Отправь название новой роли:", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_role_name)
async def save_role(message: Message, state: FSMContext, child, bot_admin):
    if not bot_admin: return
    async with async_session() as session:
        session.add(Role(bot_id=child.id, name=message.text))
        await session.commit()
    await state.clear()
    await message.answer("✅ Роль добавлена!")
    await menu_roles(message, child, bot_admin)


@router.callback_query(F.data.startswith("child:del_role:"))
async def del_role(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    r_id = int(call.data.split(":")[2])
    async with async_session() as session:
        await session.execute(delete(Role).where(Role.id == r_id))
        await session.commit()
    await call.answer("Роль удалена!")
    await menu_roles(call, child, bot_admin)


# --- АНКЕТА ---
@router.callback_query(F.data == "child:survey")
async def menu_survey(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)

    kb = InlineKeyboardBuilder()
    mode_txt = "Шаблон" if child.survey_mode == "template" else "Вопросы"
    kb.button(text=f"Режим: {mode_txt}", callback_data="child:toggle_survey_mode")

    if child.survey_mode == "template":
        kb.button(text="✏️ Изменить шаблон", callback_data="child:edit_template")
    else:
        async with async_session() as session:
            qs = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
                SurveyQuestion.order))).scalars().all()
        for i, q in enumerate(qs):
            kb.button(text=f"❌ {i + 1}. {q.text[:20]}", callback_data=f"child:del_question:{q.id}")
        kb.button(text="➕ Добавить вопрос", callback_data="child:add_question")

    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(1)
    await call.message.edit_text("📝 **Настройка анкеты**", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "child:toggle_survey_mode")
async def toggle_survey(call: CallbackQuery, child, bot_admin):
    async with async_session() as session:
        c = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        c.survey_mode = "questions" if c.survey_mode == "template" else "template"
        await session.commit()
    await menu_survey(call, c, bot_admin)
    await call.answer("Режим изменен!")


@router.callback_query(F.data == "child:edit_template")
async def edit_template(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_template_text)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:survey")
    await call.message.edit_text("Отправь новый шаблон анкеты одним сообщением:", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_template_text)
async def save_template(message: Message, state: FSMContext, child, bot_admin):
    if not bot_admin: return
    async with async_session() as session:
        c = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        c.survey_template = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Шаблон обновлен!")
    await menu_survey(message, child, bot_admin)


@router.callback_query(F.data == "child:add_question")
async def add_q_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_question_text)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:survey")
    await call.message.edit_text("Отправь текст вопроса:", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_question_text)
async def save_q(message: Message, state: FSMContext, child, bot_admin):
    if not bot_admin: return
    async with async_session() as session:
        qs = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id))).scalars().all()
        session.add(SurveyQuestion(bot_id=child.id, text=message.text, order=len(qs) + 1))
        await session.commit()
    await state.clear()
    await message.answer("✅ Вопрос добавлен!")
    await menu_survey(message, child, bot_admin)


@router.callback_query(F.data.startswith("child:del_question:"))
async def del_q(call: CallbackQuery, child, bot_admin):
    q_id = int(call.data.split(":")[2])
    async with async_session() as session:
        await session.execute(delete(SurveyQuestion).where(SurveyQuestion.id == q_id))
        await session.commit()
    await call.answer("Вопрос удален!")
    await menu_survey(call, child, bot_admin)