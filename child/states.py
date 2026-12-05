from aiogram.fsm.state import State, StatesGroup
class SurveyStates(StatesGroup):
    waiting_for_role = State()
    waiting_for_template_survey = State()
    waiting_for_question_answer = State()
    waiting_for_confirm = State()