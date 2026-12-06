import logging
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete, update
from database import async_session
from models import Application, Role, SurveyQuestion, BotAdmin, ChildBot, ChildRegion, MotherConfig
from keyboards import (
    child_admin_menu_kb, admin_sections_kb, admin_roles_in_section_kb,
    application_kb, accepted_app_kb, admin_manage_sections_kb, admin_section_edit_kb,
    accepted_cancel_kb, question_added_kb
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
        await list_sections(call, child, bot_admin)
    elif back_to == "admin:admins":
        await admins_menu(call, child, bot_admin)
    elif back_to == "admin:apps":
        await list_apps(call, child, bot_admin)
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


# --- УПРАВЛЕНИЕ РАЗДЕЛАМИ И РОЛЯМИ ---
@router.callback_query(F.data == "admin:roles")
async def list_sections(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await safe_edit(call, "📍 Выбери раздел для управления ролями:", admin_sections_kb(sections))
    await call.answer()


@router.callback_query(F.data == "admin:sections_manage")
async def manage_sections(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await safe_edit(call, "⚙️ Выбери раздел для изменения или удаления:", admin_manage_sections_kb(sections))
    await call.answer()


@router.callback_query(F.data.startswith("admin:sec_edit:"))
async def edit_section_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    sec_id = int(call.data.split(":")[2])
    async with async_session() as session:
        sec = (await session.execute(select(ChildRegion).where(ChildRegion.id == sec_id))).scalar_one_or_none()
    if not sec: return await call.answer("Раздел не найден", show_alert=True)
    await safe_edit(call, f"📍 Раздел: <b>{sec.name}</b>\nЧто хочешь сделать?", admin_section_edit_kb(sec.id))
    await call.answer()


@router.callback_query(F.data.startswith("admin:sec_rename:"))
async def rename_section_start(call: CallbackQuery, state: FSMContext, child):
    sec_id = int(call.data.split(":")[2])
    await state.update_data(edit_sec_id=sec_id)
    await state.set_state(AdminStates.waiting_section_rename)
    await safe_edit(call, "Пришли новое название для этого раздела:", get_cancel_kb("admin:sections_manage"))
    await call.answer()


@router.message(AdminStates.waiting_section_rename)
async def rename_section_save(message: Message, state: FSMContext, child):
    data = await state.get_data()
    sec_id = data["edit_sec_id"]
    new_name = message.text.strip()

    async with async_session() as session:
        sec = (await session.execute(select(ChildRegion).where(ChildRegion.id == sec_id))).scalar_one_or_none()
        if sec:
            old_name = sec.name
            sec.name = new_name
            await session.execute(
                update(Role).where(Role.bot_id == child.id, Role.region == old_name).values(region=new_name))
            await session.commit()

    await state.clear()
    await message.answer(f"✅ Раздел переименован в <b>{new_name}</b>!")
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await message.answer("⚙️ Выбери раздел:", reply_markup=admin_manage_sections_kb(sections))


@router.callback_query(F.data.startswith("admin:sec_del:"))
async def del_section(call: CallbackQuery, child):
    sec_id = int(call.data.split(":")[2])
    async with async_session() as session:
        sec = (await session.execute(select(ChildRegion).where(ChildRegion.id == sec_id))).scalar_one_or_none()
        if sec:
            old_name = sec.name
            await session.execute(
                update(Role).where(Role.bot_id == child.id, Role.region == old_name).values(region="Без раздела"))
            await session.execute(delete(ChildRegion).where(ChildRegion.id == sec_id))
            await session.commit()
            await call.answer(f"Раздел {old_name} удален. Роли перенесены.", show_alert=True)
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await safe_edit(call, "⚙️ Выбери раздел:", admin_manage_sections_kb(sections))


@router.callback_query(F.data == "admin:section_add")
async def add_section_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
    await state.set_state(AdminStates.waiting_region_name)
    await safe_edit(call, "Пришли название нового раздела:", get_cancel_kb("admin:roles"))
    await call.answer()


@router.message(AdminStates.waiting_region_name)
async def save_section_name(message: Message, state: FSMContext, child):
    async with async_session() as session:
        section = ChildRegion(bot_id=child.id, name=message.text)
        session.add(section)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Раздел <b>{message.text}</b> создан!")
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id))).scalars().all()
    await message.answer("📍 Выбери раздел:", reply_markup=admin_sections_kb(sections))


@router.callback_query(F.data.startswith("admin:section:"))
async def list_roles_in_section(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    section_name = call.data.split(":", 2)[2]
    async with async_session() as session:
        roles = (await session.execute(
            select(Role).where(Role.bot_id == child.id, Role.region == section_name))).scalars().all()
    text = f"🎭 Роли в разделе <b>{section_name}</b>\n🟢 - свободна, 🔴 - занята\nНажми на роль для редактирования:"
    await safe_edit(call, text, admin_roles_in_section_kb(section_name, roles))
    await call.answer()


@router.callback_query(F.data.startswith("admin:role_add:"))
async def role_add_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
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
        role = Role(bot_id=child.id, name=message.text, region=section)
        session.add(role)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Роль <b>{message.text}</b> добавлена!")
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == section))).scalars().all()
    await message.answer(f"🎭 Роли в разделе <b>{section}</b>:", reply_markup=admin_roles_in_section_kb(section, roles))


@router.callback_query(F.data.startswith("admin:role_bulk:"))
async def bulk_add_roles_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
    if not (bot_admin.is_main or perms(bot_admin).get("can_edit_roles")): return await call.answer("Нет прав",
                                                                                                   show_alert=True)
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
        for name in names:
            session.add(Role(bot_id=child.id, name=name, region=section))
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Добавлено {len(names)} ролей в раздел {section}!")
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == section))).scalars().all()
    await message.answer(f"🎭 Роли в разделе <b>{section}</b>:", reply_markup=admin_roles_in_section_kb(section, roles))


@router.callback_query(F.data.startswith("admin:role_edit:"))
async def edit_role_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав", show_alert=True)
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
    kb.adjust(1)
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


# --- ЗАЯВКИ И СВЯЗЬ С ИГРОКОМ ---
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
        if not app: return await call.answer("Не найдена", show_alert=True)
        if app.status != "pending":
            return await call.answer(f"Заявка уже обработана", show_alert=True)

        app.status = "accepted"
        await session.commit()

        ad_text = ""
        if not child.ad_disabled:
            cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
            if cfg and cfg.ad_show_accept:
                ad_text = f"\n\n──────────────\n{cfg.ad_text}"

        player_msg = f"🎉 Твоя заявка принята!\nРоль: {app.role_name}\n"
        kb = None
        if child.link_mode == "auto" and child.link_url:
            player_msg += f"\n🔗 <b>Ссылка для входа:</b>\n{child.link_url}{ad_text}"
            kb = InlineKeyboardBuilder().button(text="🚀 Перейти", url=child.link_url).as_markup()
            await call.bot.send_message(app.player_id, player_msg, reply_markup=kb)
            await call.answer("Принято (ссылка отправлена)")
            await safe_edit(call, f"✅ Заявка #{app_id} принята (ссылка выдана автоматически).")
        else:
            player_msg += f"\nОжидайте, администратор свяжется с вами и отправит ссылку.{ad_text}"
            await call.bot.send_message(app.player_id, player_msg)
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
        if not app:
            await message.answer("Игрок не найден.")
            return await state.clear()

    kb = InlineKeyboardBuilder().button(text="🚀 Перейти", url=link).as_markup()
    try:
        await message.bot.send_message(app.player_id, f"🔗 <b>Вот ваша ссылка для входа:</b>\n{link}", reply_markup=kb)
        await message.answer("✅ Ссылка отправлена игроку!")
    except Exception:
        await message.answer("❌ Не удалось отправить (игрок заблокировал бота).")

    await state.clear()
    # Вместо FakeCall просто показываем следующую заявку или меню
    async with async_session() as session:
        apps = (await session.execute(
            select(Application).where(Application.bot_id == child.id, Application.status == "pending"))).scalars().all()
    if apps:
        next_app = apps[0]
        await message.answer(
            f"📥 <b>Следующая заявка #{next_app.id}</b>\nРоль: {next_app.role_name}\n@ {next_app.player_username}\n\nОсталось заявок: {len(apps)}",
            reply_markup=application_kb(next_app.id, perms(bot_admin)))
    else:
        await message.answer("📥 Больше новых заявок нет.",
                             reply_markup=child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))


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
        if not app:
            await message.answer("Игрок не найден.")
            return await state.clear()

    try:
        await message.bot.send_message(app.player_id, f"💬 <b>Сообщение от администратора:</b>\n\n{message.text}")
        await message.answer("✅ Сообщение отправлено игроку!")
    except Exception:
        await message.answer("❌ Не удалось отправить (игрок заблокировал бота).")

    await state.clear()
    async with async_session() as session:
        apps = (await session.execute(
            select(Application).where(Application.bot_id == child.id, Application.status == "pending"))).scalars().all()
    if apps:
        next_app = apps[0]
        await message.answer(
            f"📥 <b>Следующая заявка #{next_app.id}</b>\nРоль: {next_app.role_name}\n@ {next_app.player_username}\n\nОсталось заявок: {len(apps)}",
            reply_markup=application_kb(next_app.id, perms(bot_admin)))
    else:
        await message.answer("📥 Больше новых заявок нет.",
                             reply_markup=child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    if not (bot_admin.is_main or perms(bot_admin).get("can_decline")): return await call.answer("Нет прав",
                                                                                                show_alert=True)

    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if not app: return await call.answer("Не найдена", show_alert=True)
        if app.status != "pending":
            return await call.answer(f"Заявка уже обработана", show_alert=True)

        app.status = "declined"
        await session.commit()

        await call.answer("Отклонено")
        try:
            await call.bot.send_message(app.player_id, f"❌ Заявка #{app_id} отклонена.")
        except Exception:
            pass

    await safe_edit(call, f"❌ Заявка #{app_id} отклонена.",
                    child_admin_menu_kb(bot_admin.is_main, perms(bot_admin), child.ad_disabled))


# --- ОСТАЛЬНЫЕ НАСТРОЙКИ ---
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
    await state.set_state(AdminStates.waiting_survey_template)
    await safe_edit(call, "Пришли текст шаблона (например: Имя:\nОпыт:\nО себе:).", get_cancel_kb("admin:survey"))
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
async def survey_questions_menu(call: CallbackQuery, child, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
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
    await safe_edit(call, f"❓ Вопросы анкеты ({len(questions)} шт):", kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin:q_add")
async def add_question_start(call: CallbackQuery, state: FSMContext, bot_admin):
    if not bot_admin: return await call.answer("Нет прав")
    await state.set_state(AdminStates.waiting_question_text)
    await safe_edit(call, "Пришли текст вопроса:", get_cancel_kb("admin:survey_questions"))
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
    # Выводим кнопки для добавления еще одного или выхода
    await message.answer("✅ Вопрос добавлен! Что дальше?", reply_markup=question_added_kb())


@router.callback_query(F.data == "admin:welcome")
async def welcome_menu(call: CallbackQuery, bot_admin, state: FSMContext):
    if not bot_admin: return await call.answer("Нет прав")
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
    if not bot_admin: return await call.answer("Нет прав")
    mode_text = "Автоматически" if child.link_mode == "auto" else "Вручную"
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
    await safe_edit(call, "Пришли новую ссылку (или 'нет', чтобы удалить):", get_cancel_kb("admin:link_mode"))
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
    await safe_edit(call, "Пришли Telegram ID нового админа:", get_cancel_kb("admin:admins"))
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