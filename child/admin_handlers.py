from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from sqlalchemy import select
from database import async_session
from models import Application
from keyboards import child_admin_menu_kb

router = Router()


def perms(bot_admin) -> dict:
    if not bot_admin: return {}
    return {
        "can_accept": bot_admin.can_accept,
        "can_decline": bot_admin.can_decline,
        "can_message_players": bot_admin.can_message_players,
        "can_edit_roles": bot_admin.can_edit_roles,
        "can_edit_survey": bot_admin.can_edit_survey,
        "can_edit_welcome": bot_admin.can_edit_welcome,
        "can_manage_admins": bot_admin.can_manage_admins,
    }


@router.message(Command("admin"))
async def admin_menu(message: Message, child, bot_admin):
    if not bot_admin:
        await message.answer("⛔ У вас нет прав администратора в этом боте.")
        return
    is_main = bot_admin.is_main
    p = perms(bot_admin)

    await message.answer(
        f"⚙️ **Админ-панель** @{child.username}\n"
        f"Статус: {'👑 Главный админ' if is_main else '🛡 Админ'}",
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
            select(Application).where(Application.id == app_id, Application.bot_id == child.id))).scalar_one_or_none()
        if not app or app.status != "pending":
            await call.answer("Заявка не найдена или уже обработана.", show_alert=True)
            return
        app.status = "accepted"
        await session.commit()

    await call.message.edit_text(f"✅ Заявка #{app_id} принята.")
    await call.answer("Принято")

    if child.link_mode == "auto" and child.link_url:
        await call.bot.send_message(app.player_id,
                                    f"🎉 Твоя заявка принята!\n\nРоль: {app.role_name}\nСсылка: {child.link_url}")


@router.callback_query(F.data.startswith("child:decline:"))
async def decline_application(call: CallbackQuery, child, bot_admin):
    if not bot_admin or not perms(bot_admin)["can_decline"]:
        await call.answer("⛔ Нет прав на отклонение.", show_alert=True)
        return
    app_id = int(call.data.split(":")[2])
    async with async_session() as session:
        app = (await session.execute(
            select(Application).where(Application.id == app_id, Application.bot_id == child.id))).scalar_one_or_none()
        if not app or app.status != "pending":
            await call.answer("Заявка уже обработана.", show_alert=True)
            return
        app.status = "declined"
        await session.commit()

    await call.message.edit_text(f"❌ Заявка #{app_id} отклонена.")
    await call.answer("Отклонено")
    await call.bot.send_message(app.player_id, f"Заявка #{app_id} отклонена.\n\n[Выбрать другую роль]")