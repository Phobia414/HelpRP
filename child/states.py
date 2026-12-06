from aiogram.fsm.state import State, StatesGroup

class SurveyStates(StatesGroup):
    """Состояния для игрока при заполнении анкеты"""
    waiting_for_role = State()
    waiting_for_template_survey = State()
    waiting_for_question_answer = State()
    waiting_for_confirm = State()

class AdminStates(StatesGroup):
    """Состояния для админа при настройке бота"""
    waiting_role_name = State()
    waiting_welcome_text = State()
    waiting_link_url = State()
    waiting_survey_template = State()
    waiting_question_text = State()
    waiting_admin_id = State()