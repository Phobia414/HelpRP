import json
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, delete
from database import async_session
from models import Application, ChildBot, Role, SurveyQuestion, BotAdmin
from keyboards import child_admin_menu_kb, application_kb
from child.states import AdminEditStates
from aiogram.utils.keyboard import InlineKeyboardBuilder

router = Router()


def get_admin_menu_text(child):
    return f"⚙️ **Админ-панель** @{child.username}"


@router.message(Command("admin"))
async def admin_menu(message: Message, child, bot_admin):
    if not bot_admin:
        return await message.answer("⛔ У вас нет прав администратора в этом боте.")
    await message.answer(get_admin_menu_text(child), reply_markup=child_admin_menu_kb(bot_admin))


@router.callback_query(F.data == "child:menu")
async def back_to_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    await call.message.edit_text(get_admin_menu_text(child), reply_markup=child_admin_menu_kb(bot_admin))
    await call.answer()


# --- СВЯЗЬ С ИГРОКОМ ---
@router.callback_query(F.data.startswith("child:msg_player:"))
async def msg_player(call: CallbackQuery, state: FSMContext):
    app_id = int(call.data.split(":")[2])
    await state.set_state(AdminEditStates.waiting_for_player_message)
    await state.update_data(target_app_id=app_id)

    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:menu")
    await call.message.edit_text("Отправь текст, который хочешь передать игроку:", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_player_message)
async def send_msg_to_player(message: Message, state: FSMContext):
    data = await state.get_data()
    app_id = data.get("target_app_id")
    await state.clear()

    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()

    if not app: return await message.answer("Заявка не найдена.")

    try:
        from keyboards import reply_to_admin_kb
        await message.bot.send_message(app.player_id, f"💬 **Сообщение от админа:**\n\n{message.text}",
                                       reply_markup=reply_to_admin_kb())
        await message.answer("✅ Сообщение отправлено игроку!")
    except:
        await message.answer("❌ Не удалось отправить (возможно, игрок заблокировал бота).")


# --- НАСТРОЙКА ССЫЛКИ ---
@router.callback_query(F.data == "child:link_settings")
async def link_settings(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)

    kb = InlineKeyboardBuilder()
    mode = "Авто" if child.link_mode == "auto" else "Вручную"
    kb.button(text=f"Режим: {mode}", callback_data="child:link_toggle")
    kb.button(text="✏️ Изменить ссылку", callback_data="child:link_edit")
    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(1)

    link = child.link_url or "Не задана"
    await call.message.edit_text(f"🔗 **Настройка ссылки**\n\nСсылка: `{link}`\nРежим: {mode}",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "child:link_toggle")
async def link_toggle(call: CallbackQuery, child, bot_admin):
    async with async_session() as session:
        c = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        c.link_mode = "manual" if c.link_mode == "auto" else "auto"
        await session.commit()
    await link_settings(call, c, bot_admin)
    await call.answer("Режим изменен!")


@router.callback_query(F.data == "child:link_edit")
async def link_edit(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_link_url)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:link_settings")
    await call.message.edit_text("Отправь ссылку (начинается с https://t.me/...):", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_link_url)
async def save_link(message: Message, state: FSMContext, child, bot_admin):
    async with async_session() as session:
        c = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        c.link_url = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Ссылка обновлена!")
    await admin_menu(message, child, bot_admin)


# --- АДМИНЫ ---
@router.callback_query(F.data == "child:admins")
async def menu_admins(call: CallbackQuery, child, bot_admin):
    if not bot_admin.is_main: return await call.answer("Только главный админ", show_alert=True)
    async with async_session() as session:
        admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()

    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить админа по ID", callback_data="child:add_admin")
    for a in admins:
        role = "👑 Главный" if a.is_main else "🛡 Админ"
        if not a.is_main:
            kb.button(text=f"❌ Удалить {a.user_id} ({role})", callback_data=f"child:del_admin:{a.id}")
    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(1)
    await call.message.edit_text("👥 **Список админов:**", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "child:add_admin")
async def add_admin_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_admin_id)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:admins")
    await call.message.edit_text("Отправь Telegram ID нового админа (узнать можно в @userinfobot):",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_admin_id)
async def save_admin(message: Message, state: FSMContext, child, bot_admin):
    if not message.text.isdigit(): return await message.answer("ID должен состоять только из цифр!")
    uid = int(message.text)
    async with async_session() as session:
        existing = (await session.execute(
            select(BotAdmin).where(BotAdmin.bot_id == child.id, BotAdmin.user_id == uid))).scalar_one_or_none()
        if existing: return await message.answer("Этот человек уже админ.")
        session.add(BotAdmin(bot_id=child.id, user_id=uid))
        await session.commit()
    await state.clear()
    await message.answer("✅ Админ добавлен!")
    await menu_admins(message, child, bot_admin)


@router.callback_query(F.data.startswith("child:del_admin:"))
async def del_admin(call: CallbackQuery, child, bot_admin):
    adm_id = int(call.data.split(":")[2])
    async with async_session() as session:
        await session.execute(delete(BotAdmin).where(BotAdmin.id == adm_id, BotAdmin.is_main == False))
        await session.commit()
    await call.answer("Удален!")
    await menu_admins(call, child, bot_admin)


# --- РОЛИ ---
@router.callback_query(F.data == "child:roles")
async def menu_roles(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id))).scalars().all()

    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить 1 роль", callback_data="child:add_role")
    kb.button(text="📦 Автодобавление (списком)", callback_data="child:bulk_add_roles")  # Добавлено
    for r in roles:
        st = "🔴" if r.is_taken else "🟢"
        cat = f"[{r.category}] " if r.category else ""
        kb.button(text=f"{st} {cat}{r.name}", callback_data=f"child:manage_role:{r.id}")
    kb.button(text="⬅️ Назад", callback_data="child:menu")
    kb.adjust(2, 1)
    await call.message.edit_text("🎭 **Роли флуда**\n🟢 - Свободна, 🔴 - Занята:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "child:bulk_add_roles")
async def bulk_add_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_role_bulk)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:roles")
    await call.message.edit_text(
        "Отправь роли одним сообщением, разделяя их запятой или с новой строки.\n"
        "**Пример:**\nАяка, Дилюк, Кэцин\n\n"
        "Для категорий используй формат:\n"
        "**Мондштадт:** Дилюк, Джинн, Кли\n"
        "**Ли Юэ:** Чжун Ли, Ху Тао",
        reply_markup=kb.as_markup()
    )
    await call.answer()


@router.message(AdminEditStates.waiting_for_role_bulk)
async def bulk_add_save(message: Message, state: FSMContext, child, bot_admin):
    text = message.text.strip()
    lines = text.split('\n')
    added_count = 0

    async with async_session() as session:
        for line in lines:
            if not line.strip(): continue
            category = None
            roles_str = line

            if ':' in line:
                parts = line.split(':', 1)
                category = parts[0].strip()
                roles_str = parts[1]

            roles_list = [r.strip() for r in roles_str.split(',') if r.strip()]
            for r_name in roles_list:
                session.add(Role(bot_id=child.id, name=r_name, category=category))
                added_count += 1
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Добавлено ролей: {added_count}")
    await menu_admins(message, child, bot_admin)  # Возврат в меню (роли)


@router.callback_query(F.data.startswith("child:manage_role:"))
async def manage_role(call: CallbackQuery, child, bot_admin):
    r_id = int(call.data.split(":")[2])
    async with async_session() as session:
        r = (await session.execute(select(Role).where(Role.id == r_id))).scalar_one_or_none()

    kb = InlineKeyboardBuilder()
    stat = "Сделать Свободной" if r.is_taken else "Сделать Занятой"
    kb.button(text=stat, callback_data=f"child:role_stat:{r.id}")
    kb.button(text="🗑 Удалить", callback_data=f"child:del_role:{r.id}")
    kb.button(text="⬅️ Назад", callback_data="child:roles")
    kb.adjust(1)

    cat = r.category or "Без раздела"
    await call.message.edit_text(f"Роль: **{r.name}**\nРаздел: {cat}\nСтатус: {'Занята' if r.is_taken else 'Свободна'}",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("child:role_stat:"))
async def change_role_stat(call: CallbackQuery, child, bot_admin):
    r_id = int(call.data.split(":")[2])
    async with async_session() as session:
        r = (await session.execute(select(Role).where(Role.id == r_id))).scalar_one()
        r.is_taken = not r.is_taken
        await session.commit()
    await manage_role(call, child, bot_admin)
    await call.answer("Статус изменен!")


@router.callback_query(F.data == "child:add_role")
async def add_role_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminEditStates.waiting_for_role_name)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:roles")
    await call.message.edit_text("Отправь название новой роли (или 'Категория: Имя'):", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_role_name)
async def save_role(message: Message, state: FSMContext, child, bot_admin):
    text = message.text
    cat = None
    name = text
    if ':' in text:
        parts = text.split(':', 1)
        cat = parts[0].strip()
        name = parts[1].strip()

    async with async_session() as session:
        session.add(Role(bot_id=child.id, name=name, category=cat))
        await session.commit()
    await state.clear()
    await message.answer("✅ Роль добавлена!")
    await menu_roles(message, child, bot_admin)


@router.callback_query(F.data.startswith("child:del_role:"))
async def del_role(call: CallbackQuery, child, bot_admin):
    r_id = int(call.data.split(":")[2])
    async with async_session() as session:
        await session.execute(delete(Role).where(Role.id == r_id))
        await session.commit()
    await call.answer("Роль удалена!")
    await menu_roles(call, child, bot_admin)


# --- ОСТАЛЬНОЕ (ПРИВЕТСТВИЕ, АНКЕТА, ЗАЯВКИ) ---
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

    await call.message.edit_text(f"✅ Заявка #{app_id} принята. Роль занята.")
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


# (Приветствие и Анкета оставляем как было в предыдущем сообщении)
@router.callback_query(F.data == "child:welcome")
async def edit_welcome(call: CallbackQuery, state: FSMContext, child, bot_admin):
    await state.set_state(AdminEditStates.waiting_for_welcome_text)
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data="child:menu")
    await call.message.edit_text(f"Текущий текст:\n\n`{child.welcome_text}`\n\nОтправь новый текст:",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_welcome_text)
async def save_welcome(message: Message, state: FSMContext, child, bot_admin):
    async with async_session() as session:
        c = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        c.welcome_text = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Приветствие обновлено!")
    await admin_menu(message, child, bot_admin)


@router.callback_query(F.data == "child:survey")
async def menu_survey(call: CallbackQuery, child, bot_admin):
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
    await call.message.edit_text("Отправь новый шаблон анкеты:", reply_markup=kb.as_markup())
    await call.answer()


@router.message(AdminEditStates.waiting_for_template_text)
async def save_template(message: Message, state: FSMContext, child, bot_admin):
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