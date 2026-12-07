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
    waiting_welcome_text = State()
    waiting_link_url = State()
    waiting_survey_template = State()
    waiting_question_text = State()
    waiting_admin_id = State()
    waiting_fandom_name = State()
    waiting_fandom_rename = State()

    # Новые состояния
    waiting_section_rename = State()
    waiting_manual_link = State()
    waiting_player_message = State()


class MotherStates(StatesGroup):
    waiting_token = State()
    waiting_ad_text = State()
    waiting_ad_price = State()
    waiting_broadcast = State()
    waiting_auto_price = State()