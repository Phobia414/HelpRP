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
    kb.button(text="✏️ Приветствие", callback_data="child:welcome")
    kb.button(text="🎭 Роли", callback_data="child:roles")
    kb.button(text="📝 Анкета", callback_data="child:survey")
    kb.button(text="🔗 Настройка ссылки", callback_data="child:link_settings") # Добавлено
    kb.button(text="👥 Админы", callback_data="child:admins") # Добавлено
    kb.adjust(2)
    return kb.as_markup()

def category_select_kb(categories: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for cat in categories:
        kb.button(text=cat, callback_data=f"child:cat:{cat}")
    kb.button(text="⬅️ Назад", callback_data="child:back_to_menu")
    kb.adjust(1)
    return kb.as_markup()

def role_select_kb(roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        if role.is_hidden or role.is_taken:
            continue
        kb.button(text=role.name, callback_data=f"child:select_role:{role.id}")
    kb.button(text="⬅️ Назад", callback_data="child:back_to_menu")
    kb.adjust(2)
    return kb.as_markup()

def application_kb(app_id: int, bot_admin) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Принять", callback_data=f"child:accept:{app_id}")
    kb.button(text="❌ Отклонить", callback_data=f"child:decline:{app_id}")
    if bot_admin.is_main or bot_admin.can_message_players:
        kb.button(text="💬 Написать игроку", callback_data=f"child:msg_player:{app_id}") # Добавлено
    kb.button(text="⬅️ Назад", callback_data="child:apps")
    kb.adjust(2, 1, 1)
    return kb.as_markup()

def reply_to_admin_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="💬 Ответить админу", callback_data="child:reply_to_admin")
    return kb.as_markup()