from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


# ==========================================
# МАТЕРИНСКИЙ БОТ (Главное меню)
# ==========================================
def user_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📖 Каталог проектов", callback_data="catalog:main")
    kb.button(text="➕ Добавить проект", callback_data="catalog:add")
    kb.button(text="⚙️ Мои проекты", callback_data="catalog:my")
    kb.button(text="🤖 Подключить бота", callback_data="mother:add_bot")
    kb.adjust(2, 2)
    return kb.as_markup()


def admin_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⚙️ Все боты", callback_data="mother:all_bots")
    kb.button(text="📢 Реклама", callback_data="mother:ads")
    kb.button(text="📣 Рассылка", callback_data="mother:broadcast")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(2, 1, 1)
    return kb.as_markup()


# ==========================================
# ДОЧЕРНИЙ БОТ (Админ-панель)
# ==========================================
def child_admin_menu_kb(is_main: bool, perms: dict, ad_disabled: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if is_main or perms.get("can_edit_roles"):
        kb.button(text="🎭 Роли", callback_data="admin:roles")
    if is_main or perms.get("can_edit_survey"):
        kb.button(text="📝 Анкета", callback_data="admin:survey")
    if is_main or perms.get("can_edit_welcome"):
        kb.button(text="✏️ Приветствие", callback_data="admin:welcome")
    if is_main or perms.get("can_edit_link"):
        kb.button(text="🔗 Ссылка", callback_data="admin:link_mode")
    if is_main or perms.get("can_manage_admins"):
        kb.button(text="👥 Админы", callback_data="admin:admins")

    kb.button(text="📥 Заявки", callback_data="admin:apps")
    if is_main:
        kb.button(text="💳 Платные услуги", callback_data="admin:paid_services")

    kb.adjust(2)
    return kb.as_markup()


def paid_services_kb(child) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if not child.ad_disabled:
        kb.button(text="📢 Отключить рекламу", callback_data="admin:buy_ads")
    else:
        kb.button(text="✅ Реклама отключена", callback_data="ignore")

    if child.can_buy_auto_status:
        if not child.auto_status_enabled:
            kb.button(text="🤖 Купить Авто-статус", callback_data="admin:buy_auto_status")
        else:
            kb.button(text="✅ Авто-статус активен", callback_data="ignore")
    else:
        kb.button(text="🔒 Авто-статус недоступен", callback_data="ignore")

    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(2)
    return kb.as_markup()


# ==========================================
# УПРАВЛЕНИЕ ФАНДОМАМИ И РАЗДЕЛАМИ (Админ)
# ==========================================
def admin_fandoms_kb(fandoms: list, has_all_text: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🌐 Без фандома", callback_data="admin:fandom:Без фандома")
    for f in fandoms:
        if f.name != "Без фандома":
            kb.button(text=f"🌐 {f.name}", callback_data=f"admin:fandom:{f.name}")

    text_btn = "📝 Изменить список всех ролей" if has_all_text else "📝 Задать список всех ролей"
    kb.button(text=text_btn, callback_data="admin:set_all_fandoms")

    kb.button(text="➕ Добавить фандом", callback_data="admin:fandom_add")
    kb.button(text="⚙️ Управление", callback_data="admin:fandoms_manage")
    kb.button(text="⬅️ Назад", callback_data="admin:menu")
    kb.adjust(2, 1, 2)
    return kb.as_markup()


def admin_manage_fandoms_kb(fandoms: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for f in fandoms:
        if f.name != "Без фандома":
            kb.button(text=f"🌐 {f.name}", callback_data=f"admin:fandom_edit:{f.id}")
    kb.button(text="⬅️ Назад", callback_data="admin:roles")
    kb.adjust(2)
    return kb.as_markup()


def admin_fandom_edit_kb(fandom_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Переименовать", callback_data=f"admin:fandom_rename:{fandom_id}")
    kb.button(text="🗑 Удалить фандом", callback_data=f"admin:fandom_del:{fandom_id}")
    kb.button(text="⬅️ Назад", callback_data="admin:fandoms_manage")
    kb.adjust(2, 1)
    return kb.as_markup()


def admin_sections_kb(fandom_name: str, sections: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📍 Без раздела", callback_data="admin:section:Без раздела")
    for s in sections:
        if s.name != "Без раздела":
            kb.button(text=f"📍 {s.name}", callback_data=f"admin:section:{s.name}")

    kb.button(text="➕ Создать раздел", callback_data=f"admin:section_add:{fandom_name}")
    kb.button(text="⬅️ Назад", callback_data="admin:roles")
    kb.adjust(2)
    return kb.as_markup()


def admin_roles_in_section_kb(section: str, roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in roles:
        status = "🔴" if r.is_taken else "🟢"
        hidden = "👁" if r.is_hidden else ""
        kb.button(text=f"{status} {r.name} {hidden}", callback_data=f"admin:role_edit:{r.id}")

    kb.button(text="➕ Добавить роль", callback_data=f"admin:role_add:{section}")
    kb.button(text="➕ Массово", callback_data=f"admin:role_bulk:{section}")
    kb.button(text="⬅️ Назад", callback_data="admin:roles")

    kb.adjust(2)
    return kb.as_markup()


# ==========================================
# ПОЛЬЗОВАТЕЛЬСКИЕ ФАНДОМЫ И РАЗДЕЛЫ
# ==========================================
def user_fandoms_kb(fandoms: list, has_all_text: bool = False, show_direct_btn: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for f in fandoms:
        kb.button(text=f"🌐 {f}", callback_data=f"child:user_fandom:{f}")

    if has_all_text:
        kb.button(text="📋 Все фандомы (Списком)", callback_data="child:show_all_fandoms")

    if show_direct_btn:
        kb.button(text="📝 Заполнить анкету", callback_data="child:direct_survey")
    kb.adjust(2)
    return kb.as_markup()


def user_all_fandoms_kb(show_direct_btn: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if show_direct_btn:
        kb.button(text="📝 Заполнить анкету", callback_data="child:direct_survey")
    kb.button(text="⬅️ Назад", callback_data="child:back_to_menu")
    kb.adjust(1)
    return kb.as_markup()


def user_sections_kb(fandom: str, sections: list, show_direct_btn: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for s in sections:
        kb.button(text=f"📍 {s}", callback_data=f"child:user_section:{s}")

    if show_direct_btn:
        kb.button(text="📝 Заполнить анкету", callback_data="child:direct_survey")
    kb.button(text="⬅️ Назад", callback_data="child:back_to_menu")
    kb.adjust(2)
    return kb.as_markup()


def user_roles_in_section_kb(section: str, roles: list, show_direct_btn: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        suffix = " (занята)" if role.is_taken else ""
        kb.button(text=f"{role.name}{suffix}", callback_data=f"child:select_role:{role.id}")
    if show_direct_btn:
        kb.button(text="📝 Заполнить анкету", callback_data="child:direct_survey")
    kb.button(text="⬅️ Назад", callback_data="child:back_to_menu")
    kb.adjust(2)
    return kb.as_markup()


# ==========================================
# ЗАЯВКИ
# ==========================================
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
        kb.button(text="💬 Написать", callback_data=f"admin:msg_player:{app_id}")
    kb.button(text="⬅️ В меню", callback_data="admin:menu")
    kb.adjust(2)
    return kb.as_markup()


def accepted_cancel_kb(app_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data=f"admin:back_to_accepted:{app_id}")
    return kb.as_markup()


def question_added_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Еще вопрос", callback_data="admin:q_add")
    kb.button(text="⬅️ К списку", callback_data="admin:survey_questions")
    kb.adjust(2)
    return kb.as_markup()


# ==========================================
# КАТАЛОГ (МАТЕРИНСКИЙ БОТ)
# ==========================================
def catalog_filters_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🎲 Случайный проект", callback_data="catalog:random")
    kb.button(text="🔥 Все проекты", callback_data="catalog:view_all:0")
    kb.button(text="🔍 По типу", callback_data="catalog:filter_type")
    kb.button(text="🌐 По фандому", callback_data="catalog:filter_fandom")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(2)
    return kb.as_markup()


def catalog_types_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🌊 Флуд", callback_data="catalog:type:Флуд")
    kb.button(text="🎭 Ролевая", callback_data="catalog:type:Ролевая")
    kb.button(text="👑 Ищу админа", callback_data="catalog:type:Ищу админа")
    kb.button(text="⬅️ Назад", callback_data="catalog:main")
    kb.adjust(2, 1, 1)
    return kb.as_markup()


def catalog_view_kb(index: int, total: int, link: str, is_owner: bool = False,
                    project_id: int = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 Перейти в инфоканал", url=link)

    nav_row = []
    if index > 0: nav_row.append(InlineKeyboardButton(text="◀️", callback_data=f"catalog:page:{index - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="ignore"))
    if index < total - 1: nav_row.append(InlineKeyboardButton(text="▶️", callback_data=f"catalog:page:{index + 1}"))
    kb.row(*nav_row)

    if is_owner:
        kb.button(text="🗑 Удалить проект", callback_data=f"catalog:del:{project_id}")

    kb.button(text="⬅️ В меню каталога", callback_data="catalog:main")
    return kb.as_markup()