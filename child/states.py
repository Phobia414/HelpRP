from aiogram.fsm.state import State, StatesGroup

class SurveyStates(StatesGroup):
    waiting_for_role = State()
    waiting_for_template_survey = State()
    waiting_for_question_answer = State()
    waiting_for_confirm = State()

class AdminStates(StatesGroup):
    waiting_role_name = State()
    waiting_role_region = State()

class AdminEditStates(StatesGroup):
    waiting_for_welcome_text = State()
    waiting_for_template_text = State()
    waiting_for_role_name = State()
    waiting_for_role_bulk = State()
    waiting_for_question_text = State()
    waiting_for_link_url = State()
    waiting_for_admin_id = State()
    waiting_for_player_message = State()
    waiting_for_player_reply = State()