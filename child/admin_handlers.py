from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from database import async_session
from models import Application, Conversation
from keyboards import child_admin_menu_kb, application_kb

router = Router()


def perms(bot_admin) -> dict:
    return {
        "can_accept": getattr(bot_admin, "can_accept", True),
        "can_decline": getattr(bot_admin, "can_decline", True),
        "can_message_players": getattr(bot_admin, "can_message_players", True),
        "can_send_link": getattr(bot_admin, "can_send_link", False),
        "can_edit_roles": getattr(bot_admin, "can_edit_roles", False),
        "can_edit_survey": getattr(bot_admin, "can_edit_survey", False),
        "can_edit_welcome": getattr(bot_admin, "can_edit_welcome", False),
        "can_edit_link_mode": getattr(bot_admin, "can_edit_link_mode", False),
        "can_manage_admins": getattr(bot_admin, "can_manage_admins", False),
    }


@router.message(F.text == "/admin")
async def admin_menu(message: Message, child, bot_admin):
    if not bot_admin:
        await message.answer("⛔ Ты не админ этого бота.")
        return
    is_main = bot_admin.is_main
    p = perms(bot_admin)
    await message.answer(
        f"Админ-панель @{child.username}\n"
        f"{'👑 Главный админ' if is_main else '🛡 Админ'}",
        reply_markup=child_admin_menu_kb(is_main, p)
    )


@router.callback_query(F.data.startswith("child:accept:"))
async def accept_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin or not perms(bot_admin)["can_accept"]:
        await call.answer("⛔ Нет прав на принятие.", show_alert=True)
        return
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(
            select(Application).where(Application.id == app_id, Application.bot_id == child.id)
        )).scalar_one_or_none()
        if not app:
            await call.answer("Заявка не найдена.", show_alert=True)
            return
        if app.status != "pending":
            await call.answer("Заявка уже обработана.", show_alert=True)
            return
        app.status = "accepted"
        await session.commit()

    await call.message.edit_text(f"✅ Заявка #{app_id} принята.")
    await call.answer("Принято")

    # Логика выдачи ссылки
    if child.link_mode == "auto" and child.link_url:
        await call.bot.send_message(
            app.player_id,
            f"🎉 Твоя заявка принята!\n\nРоль: {app.role_name}\nСсылка: {child.link_url}"
        )
    elif child.link_mode == "manual":
        # Уведомление админам с правом can_send_link — в полной версии
        pass


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin or not perms(bot_admin)["can_decline"]:
        await call.answer("⛔ Нет прав на отклонение.", show_alert=True)
        return
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(
            select(Application).where(Application.id == app_id, Application.bot_id == child.id)
        )).scalar_one_or_none()
        if not app or app.status != "pending":
            await call.answer("Заявка уже обработана.", show_alert=True)
            return
        app.status = "declined"
        app.decline_reason = "Не указана"
        await session.commit()

    await call.message.edit_text(f"❌ Заявка #{app_id} отклонена.")
    await call.answer("Отклонено")
    await call.bot.send_message(
        app.player_id,
        f"Заявка #{app_id} отклонена.\n\n[Выбрать другую роль]"
    )