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


def child_admin_menu_kb(is_main: bool, perms: dict) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if is_main or perms.get("can_edit_roles"):
        kb.button(text="🎭 Роли", callback_data="child:roles")
    if is_main or perms.get("can_edit_survey"):
        kb.button(text="📝 Анкета", callback_data="child:survey")
    if is_main or perms.get("can_edit_welcome"):
        kb.button(text="✏️ Приветствие", callback_data="child:welcome")
    if is_main or perms.get("can_edit_link_mode"):
        kb.button(text="🔗 Выдача ссылки", callback_data="child:link_mode")
    if is_main or perms.get("can_manage_admins"):
        kb.button(text="👥 Админы", callback_data="child:admins")
    kb.button(text="📥 Заявки", callback_data="child:apps")
    kb.button(text="💬 Переписка", callback_data="child:convs")
    kb.adjust(1)
    return kb.as_markup()


def role_select_kb(roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        if role.is_hidden:
            continue
        suffix = " (занята)" if role.is_taken else ""
        kb.button(text=f"{role.name}{suffix}", callback_data=f"child:select_role:{role.id}")
    kb.button(text="⬅️ Назад", callback_data="child:back_to_menu")
    kb.adjust(1)
    return kb.as_markup()


def application_kb(app_id: int, perms: dict) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if perms.get("can_accept", True):
        kb.button(text="✅ Принять", callback_data=f"child:accept:{app_id}")
    if perms.get("can_decline", True):
        kb.button(text="❌ Отклонить", callback_data=f"child:decline:{app_id}")
    if perms.get("can_message_players", True):
        kb.button(text="💬 Написать игроку", callback_data=f"child:message:{app_id}")
    kb.button(text="👀 Только просмотр", callback_data=f"child:view:{app_id}")
    kb.adjust(2)
    return kb.as_markup()