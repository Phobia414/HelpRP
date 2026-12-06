from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup


def main_menu_kb(has_children: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Подключить бота", callback_data="mother:add_bot")
    if has_children:
        kb.button(text="⚙️ Мои боты", callback_data="mother:my_bots")
    kb.button(text="📢 Реклама", callback_data="mother:ads")
    kb.adjust(1)
    return kb.as_markup()


def child_admin_menu_kb(bot_admin) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📥 Заявки", callback_data="child:apps")

    if bot_admin.is_main or bot_admin.can_edit_welcome:
        kb.button(text="✏️ Приветствие", callback_data="child:welcome")
    if bot_admin.is_main or bot_admin.can_edit_roles:
        kb.button(text="🎭 Роли", callback_data="child:roles")
    if bot_admin.is_main or bot_admin.can_edit_survey:
        kb.button(text="📝 Анкета", callback_data="child:survey")
    if bot_admin.is_main or bot_admin.can_manage_admins:
        kb.button(text="👥 Админы", callback_data="child:admins")

    kb.adjust(1)
    return kb.as_markup()


def role_select_kb(roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        if role.is_hidden:
            continue
        suffix = " (занята)" if role.is_taken else ""
        kb.button(text=f"{role.name}{suffix}", callback_data=f"child:select_role:{role.id}")
    kb.adjust(1)
    return kb.as_markup()


def application_kb(app_id: int, bot_admin) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if bot_admin.is_main or bot_admin.can_accept:
        kb.button(text="✅ Принять", callback_data=f"child:accept:{app_id}")
    if bot_admin.is_main or bot_admin.can_decline:
        kb.button(text="❌ Отклонить", callback_data=f"child:decline:{app_id}")
    kb.button(text="⬅️ Назад", callback_data="child:apps")
    kb.adjust(2, 1)
    return kb.as_markup()