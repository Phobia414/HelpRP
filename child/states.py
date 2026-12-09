from aiogram.fsm.state import State, StatesGroup

class SurveyStates(StatesGroup):
    waiting_for_role = State()
    waiting_for_template_survey = State()
    waiting_for_question_answer = State()
    waiting_for_confirm = State()

class AdminStates(StatesGroup):
    waiting_role_name = State()
    waiting_bulk_roles = State()
    waiting_region_name = State()
    waiting_fandom_name = State()
    waiting_fandom_rename = State()
    waiting_welcome_text = State()
    waiting_link_url = State()
    waiting_survey_template = State()
    waiting_question_text = State()
    waiting_admin_id = State()
    waiting_section_rename = State()
    waiting_manual_link = State()
    waiting_player_message = State()
    waiting_all_fandoms_text = State()

class MotherStates(StatesGroup):
    waiting_token = State()
    waiting_ad_text = State()
    waiting_ad_price = State()
    waiting_auto_price = State()
    waiting_broadcast = State()

class CatalogStates(StatesGroup):
    waiting_title = State()
    waiting_type = State()
    waiting_fandom = State()
    waiting_desc = State()
    waiting_link = State()
    waiting_cover = State()