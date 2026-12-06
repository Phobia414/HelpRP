from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup

def mother_menu_kb(is_admin: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if is_admin:
        kb.button(text="➕ Подключить бота", callback_data="mother:add_bot")
        kb.button(text="⚙️ Мои боты", callback_data="mother:my_bots")
        kb.button(text="📢 Реклама", callback_data="mother:ads")
        kb.button(text="📣 Рассылка", callback_data="mother:broadcast")
    else:
        kb.button(text="ℹ️ Информация", callback_data="mother:info")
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

# --- АДМИНСКИЕ РЕГИОНЫ ---
def admin_regions_kb(regions: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    # Добавляем кнопку для ролей без региона, если они есть или для создания
    kb.button(text="📍 Без региона", callback_data="admin:region:Без региона")
    for r in regions:
        if r.name != "Без региона":
            kb.button(text=f"📍 {r.name}", callback_data=f"admin:region:{r.name}")
    kb.button(text="➕ Создать регион", callback_data="admin:region_add")
    kb.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    kb.adjust(1)
    return kb.as_markup()

def admin_roles_in_region_kb(region: str, roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in roles:
        status = "🔴" if r.is_taken else "🟢"
        hidden = "👁" if r.is_hidden else ""
        kb.button(text=f"{status} {r.name} {hidden}", callback_data=f"admin:role_edit:{r.id}")
    kb.button(text="➕ Добавить роль", callback_data=f"admin:role_add:{region}")
    kb.button(text="➕ Массовое добавление", callback_data=f"admin:role_bulk:{region}")
    kb.button(text="⬅️ Назад к регионам", callback_data="admin:roles")
    kb.adjust(1)
    return kb.as_markup()

# --- ПОЛЬЗОВАТЕЛЬСКИЕ РЕГИОНЫ ---
def user_regions_kb(regions: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in regions:
        kb.button(text=f"📍 {r}", callback_data=f"child:user_region:{r}")
    kb.adjust(1)
    return kb.as_markup()

def user_roles_in_region_kb(region: str, roles: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        suffix = " (занята)" if role.is_taken else ""
        kb.button(text=f"{role.name}{suffix}", callback_data=f"child:select_role:{role.id}")
    kb.button(text="⬅️ Назад к регионам", callback_data="child:back_to_menu")
    kb.adjust(1)
    return kb.as_markup()

def application_kb(app_id: int, perms: dict) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if perms.get("can_accept", True):
        kb.button(text="✅ Принять", callback_data=f"child:accept:{app_id}")
    if perms.get("can_decline", True):
        kb.button(text="❌ Отклонить", callback_data=f"child:decline:{app_id}")
    kb.adjust(2)
    return kb.as_markup()