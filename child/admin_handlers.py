import logging
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete, update
from database import async_session
from models import Application, Role, SurveyQuestion, BotAdmin, ChildBot, ChildRegion, ChildFandom, MotherConfig
from keyboards import (
    child_admin_menu_kb, admin_sections_kb, admin_roles_in_section_kb, admin_fandoms_kb,
    admin_manage_fandoms_kb, admin_fandom_edit_kb,
    application_kb, accepted_app_kb, accepted_cancel_kb, question_added_kb, paid_services_kb
)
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


async def safe_edit(call: CallbackQuery, text: str, kb=None):
    try:
        await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            logging.warning(f"Не удалось изменить сообщение: {e}")
            try:
                await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
            except:
                pass


def get_cancel_kb(back_data="admin:menu"):
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data=f"admin:cancel:{back_data}")
    return kb.as_markup()


@router.callback_query(F.data.startswith("admin:cancel:"))
async def cancel_state(call: CallbackQuery, state: FSMContext, child, bot_admin):
    await state.clear()
    back_to = call.data.split(":")[2]
    if back_to == "admin:roles":
        await list_fandoms(call, child, bot_admin)
    elif back_to == "admin:admins":
        await admins_menu(call, child, bot_admin)
    elif back_to == "admin:apps":
        await list_apps(call, child, bot_admin)
    elif back_to == "admin:fandoms_manage":
        await manage_fandoms(call, child, bot_admin)
    else:
        await back_to_admin_menu(call, child, bot_admin)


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


# --- ПЛАТНЫЕ УСЛУГИ ---
@router.callback_query(F.data == "admin:paid_services")
async def paid_services(call: CallbackQuery, child, bot_admin):
    if not bot_admin.is_main: return await call.answer("Только главный админ", show_alert=True)
    await safe_edit(call, "💳 <b>Платные услуги</b>\n\nВыбери, что хочешь приобрести:", paid_services_kb(child))
    await call.answer()


@router.callback_query(F.data == "admin:buy_ads")
async def buy_ads(call: CallbackQuery, child):
    url = f"https://t.me/{MOTHER_BOT_USERNAME}?start=pay_ad_{child.id}"
    kb = InlineKeyboardBuilder().button(text="💳 Перейти к оплате", url=url).as_markup()
    await call.message.answer("Перейди в материнский бот для оплаты отключения рекламы:", reply_markup=kb)
    await call.answer()


@router.callback_query(F.data == "admin:buy_auto_status")
async def buy_auto_status(call: CallbackQuery, child):
    if not child.can_buy_auto_status: return await call.answer("Услуга недоступна для вашего бота.", show_alert=True)
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()

    text = (
        f"🤖 <b>Авто-статус ролей</b>\n\n"
        f"⚠️ <b>ВАЖНО:</b> Функция работает, только если ваши игроки получают роли через бота (а не просто пишут анкету).\n"
        f"Добавьте бота в группу с правами администратора. Когда игрок выйдет из группы, его роль автоматически станет свободной.\n\n"
        f"Стоимость: {cfg.auto_status_price_stars} ⭐"
    )
    url = f"https://t.me/{MOTHER_BOT_USERNAME}?start=pay_auto_{child.id}"
    kb = InlineKeyboardBuilder().button(text=f"Оплатить {cfg.auto_status_price_stars} ⭐", url=url).as_markup()
    await safe_edit(call, text, kb)
    await call.answer()


# --- ФАНДОМЫ ---
@router.callback_query(F.data == "admin:roles")
async def list_fandoms(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()

    has_text = bool(child.all_fandoms_text)
    await safe_edit(call, "🌐 Выбери фандом или настрой общий список:", admin_fandoms_kb(fandoms, has_text))
    await call.answer()


@router.callback_query(F.data == "admin:set_all_fandoms")
async def set_all_fandoms_start(call: CallbackQuery, state: FSMContext, child):
    await state.set_state(AdminStates.waiting_all_fandoms_text)
    text = (
        "📝 <b>Список всех ролей</b>\n\n"
        "Пришли текст, который будут видеть пользователи при нажатии кнопки «Все фандомы».\n"
        "Например:\n"
        "<i>Genshin: Сяо, Ху Тао\nHSR: Блэйд, Кафка</i>"
    )
    if child.all_fandoms_text:
        text += f"\n\nТекущий текст:\n<code>{child.all_fandoms_text}</code>"

    await safe_edit(call, text, get_cancel_kb("admin:roles"))
    await call.answer()


@router.message(AdminStates.waiting_all_fandoms_text)
async def save_all_fandoms_text(message: Message, state: FSMContext, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.all_fandoms_text = message.text
        await session.commit()
        child = bot

    await state.clear()
    await message.answer("✅ Список сохранен! Теперь пользователи увидят его в меню.")

    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()
    await message.answer("🌐 Выбери фандом:", reply_markup=admin_fandoms_kb(fandoms, True))


@router.callback_query(F.data == "admin:fandoms_manage")
async def manage_fandoms(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()
    await safe_edit(call, "⚙️ Выбери фандом для изменения или удаления:", admin_manage_fandoms_kb(fandoms))
    await call.answer()


@router.callback_query(F.data.startswith("admin:fandom_edit:"))
async def edit_fandom_menu(call: CallbackQuery, child):
    fandom_id = int(call.data.split(":")[2])
    async with async_session() as session:
        fandom = (await session.execute(select(ChildFandom).where(ChildFandom.id == fandom_id))).scalar_one_or_none()
    if not fandom: return await call.answer("Фандом не найден", show_alert=True)
    await safe_edit(call, f"🌐 Фандом: <b>{fandom.name}</b>\nЧто хочешь сделать?", admin_fandom_edit_kb(fandom.id))
    await call.answer()


@router.callback_query(F.data.startswith("admin:fandom_rename:"))
async def rename_fandom_start(call: CallbackQuery, state: FSMContext, child):
    fandom_id = int(call.data.split(":")[2])
    await state.update_data(edit_fandom_id=fandom_id)
    await state.set_state(AdminStates.waiting_fandom_rename)
    await safe_edit(call, "Пришли новое название для этого фандома:", get_cancel_kb("admin:fandoms_manage"))
    await call.answer()


@router.message(AdminStates.waiting_fandom_rename)
async def rename_fandom_save(message: Message, state: FSMContext, child):
    data = await state.get_data()
    fandom_id = data["edit_fandom_id"]
    new_name = message.text.strip()

    async with async_session() as session:
        fandom = (await session.execute(select(ChildFandom).where(ChildFandom.id == fandom_id))).scalar_one_or_none()
        if fandom:
            old_name = fandom.name
            fandom.name = new_name
            await session.execute(
                update(ChildRegion).where(ChildRegion.bot_id == child.id, ChildRegion.fandom_name == old_name).values(
                    fandom_name=new_name))
            await session.commit()

    await state.clear()
    await message.answer(f"✅ Фандом переименован в <b>{new_name}</b>!")
    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()
    await message.answer("⚙️ Выбери фандом:", reply_markup=admin_manage_fandoms_kb(fandoms))


@router.callback_query(F.data.startswith("admin:fandom_del:"))
async def del_fandom(call: CallbackQuery, child):
    fandom_id = int(call.data.split(":")[2])
    async with async_session() as session:
        fandom = (await session.execute(select(ChildFandom).where(ChildFandom.id == fandom_id))).scalar_one_or_none()
        if fandom:
            old_name = fandom.name
            await session.execute(
                update(ChildRegion).where(ChildRegion.bot_id == child.id, ChildRegion.fandom_name == old_name).values(
                    fandom_name="Без фандома"))
            await session.execute(delete(ChildFandom).where(ChildFandom.id == fandom_id))
            await session.commit()
            await call.answer(f"Фандом {old_name} удален. Разделы перенесены.", show_alert=True)
    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()
    await safe_edit(call, "⚙️ Выбери фандом:", admin_manage_fandoms_kb(fandoms))


@router.callback_query(F.data == "admin:fandom_add")
async def add_fandom_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_fandom_name)
    await safe_edit(call, "Пришли название нового фандома:", get_cancel_kb("admin:roles"))
    await call.answer()


@router.message(AdminStates.waiting_fandom_name)
async def save_fandom_name(message: Message, state: FSMContext, child):
    async with async_session() as session:
        session.add(ChildFandom(bot_id=child.id, name=message.text))
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Фандом <b>{message.text}</b> создан!")
    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()
    await message.answer("🌐 Выбери фандом:", reply_markup=admin_fandoms_kb(fandoms, bool(child.all_fandoms_text)))


@router.callback_query(F.data.startswith("admin:fandom:"))
async def list_sections(call: CallbackQuery, child):
    fandom_name = call.data.split(":", 2)[2]
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id,
                                                                    ChildRegion.fandom_name == fandom_name))).scalars().all()
    await safe_edit(call, f"📍 Разделы в фандоме <b>{fandom_name}</b>:", admin_sections_kb(fandom_name, sections))
    await call.answer()


@router.callback_query(F.data.startswith("admin:section_add:"))
async def add_section_start(call: CallbackQuery, state: FSMContext):
    fandom_name = call.data.split(":", 2)[2]
    await state.update_data(target_fandom=fandom_name)
    await state.set_state(AdminStates.waiting_region_name)
    await safe_edit(call, "Пришли название нового раздела:", get_cancel_kb(f"admin:fandom:{fandom_name}"))
    await call.answer()


@router.message(AdminStates.waiting_region_name)
async def save_section_name(message: Message, state: FSMContext, child):
    data = await state.get_data()
    fandom = data.get("target_fandom", "Без фандома")
    async with async_session() as session:
        session.add(ChildRegion(bot_id=child.id, name=message.text, fandom_name=fandom))
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Раздел <b>{message.text}</b> создан!")
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id,
                                                                    ChildRegion.fandom_name == fandom))).scalars().all()
    await message.answer(f"📍 Разделы в фандоме <b>{fandom}</b>:", reply_markup=admin_sections_kb(fandom, sections))


@router.callback_query(F.data.startswith("admin:section:"))
async def list_roles_in_section(call: CallbackQuery, child, bot_admin):
    section_name = call.data.split(":", 2)[2]
    async with async_session() as session:
        roles = (await session.execute(
            select(Role).where(Role.bot_id == child.id, Role.region == section_name))).scalars().all()
    text = f"🎭 Роли в разделе <b>{section_name}</b>\n🟢 - свободна, 🔴 - занята\nНажми на роль для редактирования:"
    await safe_edit(call, text, admin_roles_in_section_kb(section_name, roles))
    await call.answer()


@router.callback_query(F.data.startswith("admin:role_add:"))
async def role_add_start(call: CallbackQuery, state: FSMContext):
    section = call.data.split(":", 2)[2]
    await state.update_data(new_role_region=section)
    await state.set_state(AdminStates.waiting_role_name)
    await safe_edit(call, f"Пришли название новой роли для раздела <b>{section}</b>:",
                    get_cancel_kb(f"admin:section:{section}"))
    await call.answer()


@router.message(AdminStates.waiting_role_name)
async def save_role_name(message: Message, state: FSMContext, child):
    data = await state.get_data()
    section = data.get("new_role_region", "Без раздела")
    async with async_session() as session:
        session.add(Role(bot_id=child.id, name=message.text, region=section))
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Роль <b>{message.text}</b> добавлена!")
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == section))).scalars().all()
    await message.answer(f"🎭 Роли в разделе <b>{section}</b>:", reply_markup=admin_roles_in_section_kb(section, roles))


@router.callback_query(F.data.startswith("admin:role_bulk:"))
async def bulk_add_roles_start(call: CallbackQuery, state: FSMContext):
    section = call.data.split(":", 2)[2]
    await state.update_data(bulk_region=section)
    await state.set_state(AdminStates.waiting_bulk_roles)
    await safe_edit(call, f"Пришли список ролей для раздела <b>{section}</b> через запятую:",
                    get_cancel_kb(f"admin:section:{section}"))
    await call.answer()


@router.message(AdminStates.waiting_bulk_roles)
async def bulk_add_roles_save(message: Message, state: FSMContext, child):
    data = await state.get_data()
    section = data.get("bulk_region", "Без раздела")
    names = [n.strip() for n in message.text.replace("\n", ",").split(",") if n.strip()]
    async with async_session() as session:
        for name in names: session.add(Role(bot_id=child.id, name=name, region=section))
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Добавлено {len(names)} ролей в раздел {section}!")
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == section))).scalars().all()
    await message.answer(f"🎭 Роли в разделе <b>{section}</b>:", reply_markup=admin_roles_in_section_kb(section, roles))


@router.callback_query(F.data.startswith("admin:role_edit:"))
async def edit_role_menu(call: CallbackQuery, child, bot_admin):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one_or_none()
        if not role: return await call.answer("Не найдена", show_alert=True)

    kb = InlineKeyboardBuilder()
    status_text = "Сделать свободной" if role.is_taken else "Сделать занятой"
    kb.button(text=f"🔄 {status_text}", callback_data=f"admin:role_toggle_taken:{role.id}")
    kb.button(text=f"👁 Скрыть/Показать", callback_data=f"admin:role_toggle_hidden:{role.id}")
    kb.button(text="🗑 Удалить роль", callback_data=f"admin:role_del:{role.id}")
    kb.button(text="⬅️ Назад", callback_data=f"admin:section:{role.region}")
    kb.adjust(2, 1, 1)
    await safe_edit(call,
                    f"⚙️ Управление ролью <b>{role.name}</b>\nРаздел: {role.region}\nЗанята: {'Да' if role.is_taken else 'Нет'}\nСкрыта: {'Да' if role.is_hidden else 'Нет'}",
                    kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("admin:role_toggle_taken:"))
async def toggle_role_taken(call: CallbackQuery, child, bot_admin):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one()
        role.is_taken = not role.is_taken
        await session.commit()
    await edit_role_menu(call, child, bot_admin)


@router.callback_query(F.data.startswith("admin:role_toggle_hidden:"))
async def toggle_role_hidden(call: CallbackQuery, child, bot_admin):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one()
        role.is_hidden = not role.is_hidden
        await session.commit()
    await edit_role_menu(call, child, bot_admin)


@router.callback_query(F.data.startswith("admin:role_del:"))
async def del_role(call: CallbackQuery, child, bot_admin):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(select(Role).where(Role.id == role_id))).scalar_one()
        section = role.region
        await session.execute(delete(Role).where(Role.id == role_id))
        await session.commit()
    await call.answer("Роль удалена", show_alert=True)
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == section))).scalars().all()
    await safe_edit(call, f"🎭 Роли в разделе <b>{section}</b>:", admin_roles_in_section_kb(section, roles))


# --- АНКЕТА ---
@router.callback_query(F.data == "admin:survey")
async def survey_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin or not (bot_admin.is_main or perms(bot_admin).get("can_edit_survey")):
        return await call.answer("Нет прав", show_alert=True)

    kb = InlineKeyboardBuilder()
    kb.button(text="📝 Шаблон", callback_data="admin:survey_template")
    kb.button(text="❓ Вопросы", callback_data="admin:survey_questions")
    direct_btn_text = "🔴 Скрыть кнопку 'Заполнить анкету'" if child.show_direct_survey_btn else "🟢 Показать кнопку 'Заполнить анкету'"
    kb.button(text=direct_btn_text, callback_data="admin:toggle_direct_survey")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(2, 1, 1)
    mode_name = "Шаблон" if child.survey_mode == "template" else "Вопросы"
    desc = "\n\n💡 <i>Кнопка 'Заполнить анкету' позволяет пользователям отправить заявку, даже если они не выбрали роль.</i>"
    await safe_edit(call, f"📝 <b>Настройка анкеты</b>\nРежим: <b>{mode_name}</b>\n{desc}", kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:toggle_direct_survey")
async def toggle_direct_survey(call: CallbackQuery, child, bot_admin):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.show_direct_survey_btn = not bot.show_direct_survey_btn
        await session.commit()
        child = bot
    await call.answer("Настройка изменена", show_alert=True)
    await survey_menu(call, child, bot_admin)


@router.callback_query(F.data == "admin:survey_template")
async def survey_template_menu(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_survey_template)
    await safe_edit(call, "Пришли текст шаблона:", get_cancel_kb("admin:survey"))
    await call.answer()


@router.message(AdminStates.waiting_survey_template)
async def save_survey_template(message: Message, state: FSMContext, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.survey_mode = "template"
        bot.survey_template = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Шаблон сохранен.")


@router.callback_query(F.data == "admin:survey_questions")
async def survey_questions_menu(call: CallbackQuery, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.survey_mode = "questions"
        await session.commit()
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()
    kb = InlineKeyboardBuilder()
    for q in questions: kb.button(text=f"❌ {q.text}", callback_data=f"admin:q_del:{q.id}")
    kb.button(text="➕ Добавить вопрос", callback_data="admin:q_add")
    kb.button(text="⬅️ Назад", callback_data="admin:survey")
    kb.adjust(1)
    await safe_edit(call, f"❓ Вопросы ({len(questions)} шт):", kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:q_add")
async def add_question_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_question_text)
    await safe_edit(call, "Пришли текст вопроса:", get_cancel_kb("admin:survey_questions"))
    await call.answer()


@router.message(AdminStates.waiting_question_text)
async def save_question(message: Message, state: FSMContext, child):
    async with async_session() as session:
        q_count = len(
            (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id))).scalars().all())
        session.add(SurveyQuestion(bot_id=child.id, text=message.text, order=q_count, answer_type="text"))
        await session.commit()
    await state.clear()
    await message.answer("✅ Вопрос добавлен! Что дальше?", reply_markup=question_added_kb())


# --- ОСТАЛЬНЫЕ НАСТРОЙКИ ---
@router.callback_query(F.data == "admin:welcome")
async def welcome_menu(call: CallbackQuery, bot_admin, state: FSMContext):
    await state.set_state(AdminStates.waiting_welcome_text)
    await safe_edit(call, "Пришли новый текст приветствия:", get_cancel_kb("admin:menu"))
    await call.answer()


@router.message(AdminStates.waiting_welcome_text)
async def save_welcome(message: Message, state: FSMContext, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.welcome_text = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Приветствие обновлено!")


@router.callback_query(F.data == "admin:link_mode")
async def link_menu(call: CallbackQuery, child, bot_admin):
    mode_text = "Авто" if child.link_mode == "auto" else "Вручную"
    kb = InlineKeyboardBuilder()
    kb.button(text=f"⚙️ Режим: {mode_text}", callback_data="admin:link_toggle_mode")
    kb.button(text="🔗 Изменить ссылку", callback_data="admin:link_url")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(2, 1)
    await safe_edit(call, f"🔗 <b>Ссылка</b>\n<code>{child.link_url or 'Не задана'}</code>\nРежим: {mode_text}",
                    kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:link_toggle_mode")
async def link_toggle_mode(call: CallbackQuery, child):
    async with async_session() as session:
        bot = (await session.execute(select(ChildBot).where(ChildBot.id == child.id))).scalar_one()
        bot.link_mode = "manual" if bot.link_mode == "auto" else "auto"
        await session.commit()
        child = bot
    await link_menu(call, child, None)


@router.callback_query(F.data == "admin:link_url")
async def link_url_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_link_url)
    await safe_edit(call, "Пришли новую ссылку (или 'нет'):", get_cancel_kb("admin:link_mode"))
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


@router.callback_query(F.data == "admin:admins")
async def admins_menu(call: CallbackQuery, child, bot_admin):
    if not (bot_admin.is_main or perms(bot_admin).get("can_manage_admins")): return await call.answer("Нет прав",
                                                                                                      show_alert=True)
    async with async_session() as session:
        admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()
    kb = InlineKeyboardBuilder()
    text = "👥 <b>Админы:</b>\n\n"
    for a in admins:
        role = "👑" if a.is_main else "🛡"
        text += f"{role} ID <code>{a.user_id}</code>\n"
        if not a.is_main: kb.button(text=f"⚙️ {a.user_id}", callback_data=f"admin:admin_perms:{a.id}")
    kb.button(text="➕ Добавить", callback_data="admin:admin_add")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(2, 1)
    await safe_edit(call, text, kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:admin_add")
async def admin_add_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_admin_id)
    await safe_edit(call, "Пришли ID нового админа:", get_cancel_kb("admin:admins"))
    await call.answer()


@router.message(AdminStates.waiting_admin_id)
async def save_admin_id(message: Message, state: FSMContext, child):
    if not message.text.isdigit(): return await message.answer("Нужен ID!")
    async with async_session() as session:
        if (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id,
                                                         BotAdmin.user_id == int(message.text)))).scalar_one_or_none():
            return await message.answer("Уже есть.")
        session.add(BotAdmin(bot_id=child.id, user_id=int(message.text), is_main=False, can_edit_roles=False,
                             can_edit_survey=False, can_edit_welcome=False))
        await session.commit()
    await state.clear()
    await message.answer("✅ Админ добавлен!")


@router.callback_query(F.data.startswith("admin:admin_perms:"))
async def admin_perms_menu(call: CallbackQuery, child):
    admin_id = int(call.data.split(":")[2])
    async with async_session() as session:
        admin = (await session.execute(select(BotAdmin).where(BotAdmin.id == admin_id))).scalar_one()
    kb = InlineKeyboardBuilder()

    def btn(name, key, val): kb.button(text=f"{'✅' if val else '❌'} {name}",
                                       callback_data=f"admin:perm_toggle:{admin.id}:{key}")

    btn("Принимать", "can_accept", admin.can_accept)
    btn("Отклонять", "can_decline", admin.can_decline)
    btn("Роли", "can_edit_roles", admin.can_edit_roles)
    btn("Анкета", "can_edit_survey", admin.can_edit_survey)
    btn("Приветствие", "can_edit_welcome", admin.can_edit_welcome)
    kb.button(text="🗑 Удалить", callback_data=f"admin:admin_del:{admin.id}")
    kb.button(text="⬅️ Назад", callback_data="admin:admins")
    kb.adjust(2, 2, 1, 1)
    await safe_edit(call, f"⚙️ Права <code>{admin.user_id}</code>", kb.as_markup())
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
    async with async_session() as session:
        apps = (await session.execute(
            select(Application).where(Application.bot_id == child.id, Application.status == "pending"))).scalars().all()
    if not apps: return await safe_edit(call, "📥 Нет новых заявок.",
                                        child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))
    app = apps[0]
    await safe_edit(call,
                    f"📥 <b>Заявка #{app.id}</b>\nРоль: {app.role_name or 'Без роли'}\n@ {app.player_username}\n\nОсталось заявок: {len(apps)}",
                    application_kb(app.id, perms(bot_admin)))


@router.callback_query(F.data.startswith("child:accept:"))
async def accept_application(call: CallbackQuery, child, bot_admin):
    if not (bot_admin.is_main or perms(bot_admin).get("can_accept")): return await call.answer("Нет прав",
                                                                                               show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app or app.status != "pending": return await call.answer(f"Заявка уже обработана", show_alert=True)
        app.status = "accepted"
        await session.commit()

        ad_text = ""
        if not child.ad_disabled:
            cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
            if cfg and cfg.ad_show_accept: ad_text = f"\n\n──────────────\n{cfg.ad_text}"

        player_msg = f"🎉 Твоя заявка принята!\nРоль: {app.role_name or 'Без роли'}\n"
        if child.link_mode == "auto" and child.link_url:
            player_msg += f"\n🔗 <b>Ссылка для входа:</b>\n{child.link_url}{ad_text}"
            kb = InlineKeyboardBuilder().button(text="🚀 Перейти", url=child.link_url).as_markup()
            try:
                await call.bot.send_message(app.player_id, player_msg, reply_markup=kb)
            except:
                pass
            await call.answer("Принято (ссылка отправлена)")
            await safe_edit(call, f"✅ Заявка #{app_id} принята (ссылка выдана автоматически).")
        else:
            player_msg += f"\nОжидайте, администратор свяжется с вами и отправит ссылку.{ad_text}"
            try:
                await call.bot.send_message(app.player_id, player_msg)
            except:
                pass
            await call.answer("Принято (нужно выдать ссылку)")
            await safe_edit(call, f"✅ Заявка #{app_id} принята.\n\nТеперь отправь игроку ссылку или напиши ему.",
                            accepted_app_kb(app_id, perms(bot_admin)))


@router.callback_query(F.data.startswith("admin:back_to_accepted:"))
async def back_to_accepted(call: CallbackQuery, state: FSMContext, child, bot_admin):
    await state.clear()
    app_id = int(call.data.split(":")[2])
    await safe_edit(call, f"✅ Заявка #{app_id} принята.\n\nВыбери действие:", accepted_app_kb(app_id, perms(bot_admin)))
    await call.answer()


@router.callback_query(F.data.startswith("admin:send_link:"))
async def send_link_start(call: CallbackQuery, state: FSMContext):
    app_id = int(call.data.split(":")[2])
    await state.update_data(target_app=app_id)
    await state.set_state(AdminStates.waiting_manual_link)
    await safe_edit(call, "Пришли ссылку для этого игрока:", accepted_cancel_kb(app_id))
    await call.answer()


@router.message(AdminStates.waiting_manual_link)
async def send_link_save(message: Message, state: FSMContext, child, bot_admin):
    data = await state.get_data()
    app_id = data["target_app"]
    link = message.text.strip()
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app: return await state.clear()
    kb = InlineKeyboardBuilder().button(text="🚀 Перейти", url=link).as_markup()
    try:
        await message.bot.send_message(app.player_id, f"🔗 <b>Вот ваша ссылка для входа:</b>\n{link}", reply_markup=kb)
    except Exception:
        pass
    await state.clear()
    await message.answer("✅ Ссылка отправлена!")
    await list_apps(message, child, bot_admin)


@router.callback_query(F.data.startswith("admin:msg_player:"))
async def msg_player_start(call: CallbackQuery, state: FSMContext):
    app_id = int(call.data.split(":")[2])
    await state.update_data(target_app=app_id)
    await state.set_state(AdminStates.waiting_player_message)
    await safe_edit(call, "Пришли текст сообщения для игрока:", accepted_cancel_kb(app_id))
    await call.answer()


@router.message(AdminStates.waiting_player_message)
async def msg_player_save(message: Message, state: FSMContext, child, bot_admin):
    data = await state.get_data()
    app_id = data["target_app"]
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app: return await state.clear()
    try:
        await message.bot.send_message(app.player_id, f"💬 <b>Сообщение от администратора:</b>\n\n{message.text}")
    except Exception:
        pass
    await state.clear()
    await message.answer("✅ Сообщение отправлено!")
    await list_apps(message, child, bot_admin)


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not (bot_admin.is_main or perms(bot_admin).get("can_decline")): return await call.answer("Нет прав",
                                                                                                show_alert=True)
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app or app.status != "pending": return await call.answer("Заявка уже обработана", show_alert=True)
        app.status = "declined"
        await session.commit()
        try:
            await call.bot.send_message(app.player_id, f"❌ Заявка #{app_id} отклонена.")
        except Exception:
            pass
    await call.answer("Отклонено")
    await safe_edit(call, f"❌ Заявка #{app_id} отклонена.",
                    child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))