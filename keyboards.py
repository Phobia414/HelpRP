from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup

def user_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Подключить бота", callback_data="mother:add_bot")
    kb.button(text="⚙️ Мои боты", callback_data="mother:my_bots")
    kb.adjust(1)
    return kb.as_markup()

def admin_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⚙️ Все боты", callback_data="mother:all_bots")
    kb.button(text="📢 Реклама", callback_data="mother:ads")
    kb.button(text="📣 Рассылка", callback_data="mother:broadcast")
    kb.adjust(1)
    return kb.as_markup()

def child_admin_menu_kb(is_main: bool, perms: dict, ad_disabled: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if is_main or perms.get("can_edit_roles"):
        kb.button(text="🎭 Роли", callback_data="admin:roles")
    if is_main or perms.get("can_edit_survey"):
        kb.button(text="📝 Анкета", callback_data="admin:survey")
    if is_main or perms.get("can_edit_welcome"):
        kb.button(text="✏️ Приветствие", callback_data="admin:welcome")
    if is_main or perms.get("can_edit_link"):
        kb.button(text="🔗 Выдача ссылки", callback_data="admin:link_mode")
    if is_main or perms.get("can_manage_admins"):
        kb.button(text="👥 Админы", callback_data="admin:admins")
    kb.button(text="📥 Заявки", callback_data="admin:apps")
    if is_main and not ad_disabled:
        kb.button(text="💳 Отключить рекламу", callback_data="admin:remove_ads")
    kb.adjust(1)
    return kb.as_markup()

# --- УПРАВЛЕНИЕ РАЗДЕЛАМИ ---
def admin_sections_kb(sections: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📍 Без раздела", callback_data="admin:section:Без раздела")
    for r in sections:
        if r.name != "Без раздела":
            kb.button(text=f"📍 {r.name}", callback_data=f"admin:section:{r.name}")
    kb.button(text="➕ Создать раздел", callback_data="admin:section_add")
    kb.button(text="⚙️ Управление разделами", callback_data="admin:sections_manage")
    kb.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    kb.adjust(1)
    return kb.as_markup()

def admin_manage_sections_kb(sections: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in sections:
        if r.name != "Без раздела":
            kb.button(text=f"📍 {r.name}", callback_data=f"admin:sec_edit:{r.id}")
    kb.button(text="⬅️ Назад", callback_data="admin:roles")
    kb.adjust(1)
    return kb.as_markup()

def admin_section_edit_kb(section_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Переименовать", callback_data=f"admin:sec_rename:{section_id}")
    kb.button(text="🗑 Удалить раздел", callback_data=f"admin:sec_del:{section_id}")
    kb.button(text="⬅️ Назад", callback_data="admin:sections_manage")
    kb.adjust(1)
    return kb.as_markup()

def admin_roles_in_section_kb(section: str, roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in roles:
        status = "🔴" if r.is_taken else "🟢"
        hidden = "👁" if r.is_hidden else ""
        kb.button(text=f"{status} {r.name} {hidden}", callback_data=f"admin:role_edit:{r.id}")
    kb.button(text="➕ Добавить роль", callback_data=f"admin:role_add:{section}")
    kb.button(text="➕ Массовое добавление", callback_data=f"admin:role_bulk:{section}")
    kb.button(text="⬅️ Назад к разделам", callback_data="admin:roles")
    kb.adjust(1)
    return kb.as_markup()

# --- ПОЛЬЗОВАТЕЛЬСКИЕ РАЗДЕЛЫ ---
def user_sections_kb(sections: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in sections:
        kb.button(text=f"📍 {r}", callback_data=f"child:user_section:{r}")
    kb.adjust(1)
    return kb.as_markup()

def user_roles_in_section_kb(section: str, roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        suffix = " (занята)" if role.is_taken else ""
        kb.button(text=f"{role.name}{suffix}", callback_data=f"child:select_role:{role.id}")
    kb.button(text="⬅️ Назад к разделам", callback_data="child:back_to_menu")
    kb.adjust(1)
    return kb.as_markup()

# --- ЗАЯВКИ ---
def application_kb(app_id: int, perms: dict) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if perms.get("can_accept", True):
        kb.button(text="✅ Принять", callback_data=f"child:accept:{app_id}")
    if perms.get("can_decline", True):
        kb.button(text="❌ Отклонить", callback_data=f"child:decline:{app_id}")
    if perms.get("can_message_players", True):
        kb.button(text="💬 Написать", callback_data=f"admin:msg_player:{app_id}")
    kb.adjust(2)
    return kb.as_markup()

def accepted_app_kb(app_id: int, perms: dict) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if perms.get("can_edit_link", True) or perms.get("can_accept", True):
        kb.button(text="🔗 Отправить ссылку", callback_data=f"admin:send_link:{app_id}")
    if perms.get("can_message_players", True):
        kb.button(text="💬 Написать игроку", callback_data=f"admin:msg_player:{app_id}")
    kb.button(text="⬅️ В меню", callback_data="admin:menu")
    kb.adjust(1)
    return kb.as_markup()

def accepted_cancel_kb(app_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data=f"admin:back_to_accepted:{app_id}")
    return kb.as_markup()

# Клавиатура после добавления вопроса
def question_added_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить еще вопрос", callback_data="admin:q_add")
    kb.button(text="⬅️ К списку вопросов", callback_data="admin:survey_questions")
    kb.adjust(1)
    return kb.as_markup()