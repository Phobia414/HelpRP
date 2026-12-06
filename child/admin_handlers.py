import logging
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete
from database import async_session
from models import Application, Role, SurveyQuestion, BotAdmin, ChildBot, ChildRegion
from keyboards import child_admin_menu_kb, admin_regions_kb, admin_roles_in_region_kb, application_kb
from child.states import AdminStates
from config import MOTHER_BOT_USERNAME

router = Router()


def perms(bot_admin) -> dict:
    if not bot_admin: return {}
    return {
        "can_accept": getattr(bot_admin, "can_accept", True),
        "can_decline": getattr(bot_admin, "can_decline", True),
        "can_message_players": getattr(bot_admin, "can_message_players", True),
        "can_edit_roles": getattr(bot_admin, "can_edit_roles", False),
        "can_edit_survey": getattr(bot_admin, "can_edit_survey", False),
        "can_edit_welcome": getattr(bot_admin, "can_edit_welcome", False),
        "can_edit_link": getattr(bot_admin, "can_edit_link_mode", False),
        "can_manage_admins": getattr(bot_admin, "can_manage_admins", False),
    }


# Защищенная функция редактирования (не падает, если сообщение старое)
async def safe_edit(call: CallbackQuery, text: str, kb=None):
    try:
        await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            logging.warning(f"Не удалось изменить сообщение: {e}")
            try:
                # Если сообщение слишком старое, шлем новое
                await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
            except:
                pass


@router.message(Command("admin"))
async def admin_menu(message: Message, child, bot_admin):
    if not bot_admin: return await message.answer("⛔ Нет прав.")
    await message.answer(f"⚙️ Админ-панель @{child.username}",
                         reply_markup=child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))


@router.callback_query(F.data == "admin:menu")
async def back_to_admin_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    await safe_edit(call, f"⚙️ Админ-панель @{child.username}",
                    child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))
    await call.answer()


# --- РОЛИ (Кастомные регионы) ---
@router.callback_query(F.data == "admin:roles")
async def list_regions(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    async with async_session() as session:
        regions = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await safe_edit(call, "📍 Выбери регион для управления ролями (или добавь роли без региона):",
                    admin_regions_kb(regions))
    await call.answer()


@router.callback_query(F.data == "admin:region_add")
async def add_region_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    await state.set_state(AdminStates.waiting_region_name)
    await safe_edit(call, "Пришли название нового региона (например: Мондштадт):")
    await call.answer()


@router.message(AdminStates.waiting_region_name)
async def save_region_name(message: Message, state: FSMContext, child):
    async with async_session() as session:
        region = ChildRegion(bot_id=child.id, name=message.text)
        session.add(region)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Регион <b>{message.text}</b> создан!")
    async with async_session() as session:
        regions = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await message.answer("📍 Выбери регион:", reply_markup=admin_regions_kb(regions))


@router.callback_query(F.data.startswith("admin:region:"))
async def list_roles_in_region(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    region_name = call.data.split(":", 2)[2]
    async with async_session() as session:
        roles = (await session.execute(
            select(Role).where(Role.bot_id == child.id, Role.region == region_name))).scalars().all()
    text = f"🎭 Роли в регионе <b>{region_name}</b>\n🟢 - свободна, 🔴 - занята\nНажми на роль для редактирования:"
    await safe_edit(call, text, admin_roles_in_region_kb(region_name, roles))
    await call.answer()


@router.callback_query(F.data.startswith("admin:role_add:"))
async def role_add_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    region = call.data.split(":", 2)[2]
    await state.update_data(new_role_region=region)
    await state.set_state(AdminStates.waiting_role_name)
    await safe_edit(call, f"Пришли название новой роли для региона <b>{region}</b>:")
    await call.answer()


@router.message(AdminStates.waiting_role_name)
async def save_role_name(message: Message, state: FSMContext, child):
    data = await state.get_data()
    region = data.get("new_role_region", "Без региона")
    async with async_session() as session:
        role = Role(bot_id=child.id, name=message.text, region=region)
        session.add(role)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Роль <b>{message.text}</b> добавлена в регион {region}!")
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == region))).scalars().all()
    await message.answer(f"🎭 Роли в регионе <b>{region}</b>:", reply_markup=admin_roles_in_region_kb(region, roles))


@router.callback_query(F.data.startswith("admin:role_bulk:"))
async def bulk_add_roles_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    region = call.data.split(":", 2)[2]
    await state.update_data(bulk_region=region)
    await state.set_state(AdminStates.waiting_bulk_roles)
    await safe_edit(call, f"Пришли список ролей для региона <b>{region}</b> через запятую или с новой строки:")
    await call.answer()


@router.message(AdminStates.waiting_bulk_roles)
async def bulk_add_roles_save(message: Message, state: FSMContext, child):
    data = await state.get_data()
    region = data.get("bulk_region", "Без региона")
    names = [n.strip() for n in message.text.replace("\n", ",").split(",") if n.strip()]

    async with async_session() as session:
        for name in names:
            session.add(Role(bot_id=child.id, name=name, region=region))
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Добавлено {len(names)} ролей в регион {region}!")

    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == region))).scalars().all()
    await message.answer(f"🎭 Роли в регионе <b>{region}</b>:", reply_markup=admin_roles_in_region_kb(region, roles))


@router.callback_query(F.data.startswith("admin:role_edit:"))
async def edit_role_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one_or_none()
        if not role: return await call.answer("Не найдена", show_alert=True)

    kb = InlineKeyboardBuilder()
    status_text = "Сделать свободной" if role.is_taken else "Сделать занятой"
    kb.button(text=f"🔄 {status_text}", callback_data=f"admin:role_toggle_taken:{role.id}")
    kb.button(text=f"👁 Скрыть/Показать", callback_data=f"admin:role_toggle_hidden:{role.id}")
    kb.button(text="🗑 Удалить роль", callback_data=f"admin:role_del:{role.id}")
    kb.button(text="⬅️ Назад", callback_data=f"admin:region:{role.region}")
    kb.adjust(1)

    await safe_edit(call,
                    f"⚙️ Управление ролью <b>{role.name}</b>\nРегион: {role.region}\nЗанята: {'Да' if role.is_taken else 'Нет'}\nСкрыта: {'Да' if role.is_hidden else 'Нет'}",
                    kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("admin:role_toggle_taken:"))
async def toggle_role_taken(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one()
        role.is_taken = not role.is_taken
        await session.commit()
    await edit_role_menu(call, child, bot_admin)


@router.callback_query(F.data.startswith("admin:role_toggle_hidden:"))
async def toggle_role_hidden(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one()
        role.is_hidden = not role.is_hidden
        await session.commit()
    await edit_role_menu(call, child, bot_admin)


@router.callback_query(F.data.startswith("admin:role_del:"))
async def del_role(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one()
        region = role.region
        await session.execute(delete(Role).where(Role.id == role_id))
        await session.commit()
    await call.answer("Роль удалена", show_alert=True)
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == region))).scalars().all()
    await safe_edit(call, f"🎭 Роли в регионе <b>{region}</b>:", admin_roles_in_region_kb(region, roles))


# --- АНКЕТА ---
@router.callback_query(F.data == "admin:survey")
async def survey_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_survey")): return await call.answer("Нет прав",
                                                                                                    show_alert=True)
    kb = InlineKeyboardBuilder()
    kb.button(text="📝 Шаблон (текстом)", callback_data="admin:survey_template")
    kb.button(text="❓ Вопросы (пошагово)", callback_data="admin:survey_questions")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(1)
    mode_name = "Шаблон" if child.survey_mode == "template" else "Вопросы"
    await safe_edit(call, f"📝 Настройка анкеты\nТекущий режим: <b>{mode_name}</b>", kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:survey_template")
async def survey_template_menu(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_survey")): return await call.answer("Нет прав",
                                                                                                    show_alert=True)
    await state.set_state(AdminStates.waiting_survey_template)
    await safe_edit(call, "Пришли текст шаблона (например: Имя:\nОпыт:\nО себе:).\nОн будет показываться игроку.")
    await call.answer()


@router.message(AdminStates.waiting_survey_template)
async def save_survey_template(message: Message, state: FSMContext, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.survey_mode = "template"
        bot.survey_template = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Шаблон сохранен и режим переключен на Шаблон.")


@router.callback_query(F.data == "admin:survey_questions")
async def survey_questions_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_survey")): return await call.answer("Нет прав",
                                                                                                    show_alert=True)
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.survey_mode = "questions"
        await session.commit()
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()
    kb = InlineKeyboardBuilder()
    for q in questions:
        kb.button(text=f"❌ {q.text}", callback_data=f"admin:q_del:{q.id}")
    kb.button(text="➕ Добавить вопрос", callback_data="admin:q_add")
    kb.button(text="⬅️ Назад", callback_data="admin:survey")
    kb.adjust(1)
    await safe_edit(call, f"❓ Вопросы анкеты ({len(questions)} шт)\nНажми на вопрос, чтобы удалить:", kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:q_add")
async def add_question_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    await state.set_state(AdminStates.waiting_question_text)
    await safe_edit(call, "Пришли текст вопроса (например: 'Твой опыт в ролевых?'):")
    await call.answer()


@router.message(AdminStates.waiting_question_text)
async def save_question(message: Message, state: FSMContext, child):
    async with async_session() as session:
        q_count = len(
            (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id))).scalars().all())
        q = SurveyQuestion(bot_id=child.id, text=message.text, order=q_count, answer_type="text")
        session.add(q)
        await session.commit()
    await state.clear()
    await message.answer("✅ Вопрос добавлен!")


# --- ПРИВЕТСТВИЕ ---
@router.callback_query(F.data == "admin:welcome")
async def welcome_menu(call: CallbackQuery, bot_admin, state: FSMContext):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_welcome")): return await call.answer("Нет прав",
                                                                                                     show_alert=True)
    await state.set_state(AdminStates.waiting_welcome_text)
    await safe_edit(call, "Пришли новый текст приветствия (что видит игрок при /start):")
    await call.answer()


@router.message(AdminStates.waiting_welcome_text)
async def save_welcome(message: Message, state: FSMContext, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.welcome_text = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Приветствие обновлено!")


# --- ССЫЛКА ---
@router.callback_query(F.data == "admin:link_mode")
async def link_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_link")): return await call.answer("Нет прав",
                                                                                                  show_alert=True)

    mode_text = "Автоматически (после принятия)" if child.link_mode == "auto" else "Вручную (админ отправляет сам)"
    kb = InlineKeyboardBuilder()
    kb.button(text=f"⚙️ Режим: {mode_text}", callback_data="admin:link_toggle_mode")
    kb.button(text="🔗 Изменить ссылку", callback_data="admin:link_url")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(1)
    await safe_edit(call,
                    f"🔗 <b>Настройка ссылки</b>\n\nТекущая ссылка:\n<code>{child.link_url or 'Не задана'}</code>\n\nРежим: {mode_text}",
                    kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:link_toggle_mode")
async def link_toggle_mode(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.link_mode = "manual" if bot.link_mode == "auto" else "auto"
        await session.commit()
        child = bot
    await link_menu(call, child, bot_admin)


@router.callback_query(F.data == "admin:link_url")
async def link_url_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_link_url)
    await safe_edit(call, "Пришли новую ссылку (или 'нет', чтобы удалить):")
    await call.answer()


@router.message(AdminStates.waiting_link_url)
async def save_link_url(message: Message, state: FSMContext, child):
    new_url = None if message.text.lower() == "нет" else message.text
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.link_url = new_url
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Ссылка обновлена: {new_url or 'Удалена'}")


# --- АДМИНЫ ---
@router.callback_query(F.data == "admin:admins")
async def admins_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_manage_admins")): return await call.answer("Нет прав",
                                                                                                      show_alert=True)
    async with async_session() as session:
        admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()
    kb = InlineKeyboardBuilder()
    text = "👥 <b>Админы бота:</b>\n\n"
    for a in admins:
        role = "👑 Главный" if a.is_main else "🛡 Админ"
        text += f"{role} — ID <code>{a.user_id}</code>\n"
        if not a.is_main:
            kb.button(text=f"⚙️ Права ID {a.user_id}", callback_data=f"admin:admin_perms:{a.id}")
    kb.button(text="➕ Добавить админа", callback_data="admin:admin_add")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(1)
    await safe_edit(call, text, kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:admin_add")
async def admin_add_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_admin_id)
    await safe_edit(call, "Пришли Telegram ID нового админа (узнать можно у @userinfobot):")
    await call.answer()


@router.message(AdminStates.waiting_admin_id)
async def save_admin_id(message: Message, state: FSMContext, child):
    if not message.text.isdigit(): return await message.answer("Нужен числовой ID!")
    async with async_session() as session:
        existing = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id, BotAdmin.user_id == int(
            message.text)))).scalar_one_or_none()
        if existing: return await message.answer("Этот админ уже есть.")
        admin = BotAdmin(bot_id=child.id, user_id=int(message.text), is_main=False, can_edit_roles=False,
                         can_edit_survey=False, can_edit_welcome=False)
        session.add(admin)
        await session.commit()
    await state.clear()
    await message.answer("✅ Админ добавлен!")


@router.callback_query(F.data.startswith("admin:admin_perms:"))
async def admin_perms_menu(call: CallbackQuery, child):
    admin_id = int(call.data.split(":")[2])
    async with async_session() as session:
        admin = (await session.execute(select(BotAdmin).where(BotAdmin.id == admin_id))).scalar_one()
    kb = InlineKeyboardBuilder()

    def btn(name, key, val):
        icon = "✅" if val else "❌"
        kb.button(text=f"{icon} {name}", callback_data=f"admin:perm_toggle:{admin.id}:{key}")

    btn("Принимать", "can_accept", admin.can_accept)
    btn("Отклонять", "can_decline", admin.can_decline)
    btn("Менять роли", "can_edit_roles", admin.can_edit_roles)
    btn("Менять анкету", "can_edit_survey", admin.can_edit_survey)
    btn("Менять приветствие", "can_edit_welcome", admin.can_edit_welcome)
    kb.button(text="🗑 Удалить админа", callback_data=f"admin:admin_del:{admin.id}")
    kb.button(text="⬅️ Назад", callback_data="admin:admins")
    kb.adjust(2)
    await safe_edit(call, f"⚙️ Права админа <code>{admin.user_id}</code>", kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("admin:perm_toggle:"))
async def toggle_perm(call: CallbackQuery):
    _, _, admin_id, key = call.data.split(":")
    async with async_session() as session:
        admin = (await session.execute(select(BotAdmin).where(BotAdmin.id == int(admin_id)))).scalar_one()
        setattr(admin, key, not getattr(admin, key))
        await session.commit()
    await admin_perms_menu(call, None)


@router.callback_query(F.data.startswith("admin:admin_del:"))
async def del_admin(call: CallbackQuery):
    admin_id = int(call.data.split(":")[2])
    async with async_session() as session:
        await session.execute(delete(BotAdmin).where(BotAdmin.id == admin_id))
        await session.commit()
    await admins_menu(call, None, None)


# --- ЗАЯВКИ ---
@router.callback_query(F.data == "admin:apps")
async def list_apps(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    async with async_session() as session:
        apps = (await session.execute(
            select(Application).where(Application.bot_id == child.id, Application.status == "pending"))).scalars().all()
    if not apps:
        return await safe_edit(call, "📥 Нет новых заявок.",
                               child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))
    app = apps[0]
    await safe_edit(call,
                    f"📥 <b>Заявка #{app.id}</b>\nРоль: {app.role_name}\n@ {app.player_username}\n\nОсталось заявок: {len(apps)}",
                    application_kb(app.id, perms(bot_admin)))


@router.callback_query(F.data.startswith("child:accept:"))
async def accept_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_accept")): return await call.answer("Нет прав",
                                                                                               show_alert=True)

    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app:
            return await call.answer("Заявка не найдена", show_alert=True)
        if app.status != "pending":
            # Понятное сообщение об ошибке
            status_ru = "принята" if app.status == "accepted" else "отклонена"
            return await call.answer(f"Заявка уже {status_ru}", show_alert=True)

        app.status = "accepted"
        await session.commit()

        player_msg = f"🎉 Твоя заявка принята!\nРоль: {app.role_name}\n"
        kb = None
        if child.link_mode == "auto" and child.link_url:
            player_msg += f"\n🔗 <b>Ссылка для входа:</b>\n{child.link_url}"
            kb = InlineKeyboardBuilder().button(text="🚀 Перейти", url=child.link_url).as_markup()
        else:
            player_msg += "\nОжидайте, администратор свяжется с вами и отправит ссылку."

        # Сразу отвечаем на кнопку, чтобы она не висела
        await call.answer("Принято")

        # Пытаемся отправить сообщение игроку (если он не заблокировал бота)
        try:
            await call.bot.send_message(app.player_id, player_msg, reply_markup=kb)
        except Exception as e:
            logging.error(f"Не удалось отправить сообщение игроку {app.player_id}: {e}")

    await safe_edit(call, f"✅ Заявка #{app_id} принята.")


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_decline")): return await call.answer("Нет прав",
                                                                                                show_alert=True)

    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app:
            return await call.answer("Заявка не найдена", show_alert=True)
        if app.status != "pending":
            status_ru = "принята" if app.status == "accepted" else "отклонена"
            return await call.answer(f"Заявка уже {status_ru}", show_alert=True)

        app.status = "declined"
        await session.commit()

        await call.answer("Отклонено")

        try:
            await call.bot.send_message(app.player_id, f"❌ Заявка #{app_id} отклонена.")
        except Exception as e:
            logging.error(f"Не удалось отправить сообщение игроку {app.player_id}: {e}")

    await safe_edit(call, f"❌ Заявка #{app_id} отклонена.")


# --- ОТКЛЮЧЕНИЕ РЕКЛАМЫ ---
@router.callback_query(F.data == "admin:remove_ads")
async def remove_ads(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not bot_admin.is_main: return await call.answer("Только главный админ", show_alert=True)

    url = f"https://t.me/{MOTHER_BOT_USERNAME}?start=pay_ad_{child.id}"

    kb = InlineKeyboardBuilder()
    kb.button(text="💳 Перейти к оплате", url=url)
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(1)

    await safe_edit(call,
                    "💳 <b>Отключение рекламы</b>\n\nНажми на кнопку ниже, чтобы перейти в материнский бот и оплатить отключение рекламы через Telegram Stars.",
                    kb.as_markup())
    await call.answer()