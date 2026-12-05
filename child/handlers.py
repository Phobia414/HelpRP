import json
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from database import async_session
from models import Role, SurveyQuestion, Application, Conversation
from keyboards import role_select_kb
from child.states import SurveyStates

router = Router()


def ad_block(child) -> str:
    """Возвращает блок рекламы или пустую строку."""
    if child.ad_disabled:
        return ""
    return "\n\n──────────────\n📢 Реклама\nСоздай своего ролевого бота — @your_platform_bot"


@router.message(F.text == "/start")
async def child_start(message: Message, child, state: FSMContext):
    await state.clear()
    text = (child.welcome_text or "Добро пожаловать!") + ad_block(child)
    await message.answer(text)
    await message.answer("Выбери действие:", reply_markup=role_select_kb(
        (await _get_roles(child.id))
    ))


@router.callback_query(F.data == "child:back_to_menu")
async def back_to_menu(call: CallbackQuery, state: FSMContext, child):
    await state.clear()
    await call.message.edit_text("Выбери действие:", reply_markup=role_select_kb(
        (await _get_roles(child.id))
    ))
    await call.answer()


async def _get_roles(bot_id: int):
    async with async_session() as session:
        return (await session.execute(
            select(Role).where(Role.bot_id == bot_id)
        )).scalars().all()


@router.callback_query(F.data.startswith("child:select_role:"))
async def select_role(call: CallbackQuery, state: FSMContext, child):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (await session.execute(
            select(Role).where(Role.id == role_id, Role.bot_id == child.id)
        )).scalar_one_or_none()

    if not role or role.is_hidden:
        await call.answer("Этой роли нет в списке.", show_alert=True)
        return
    if role.is_taken:
        await call.answer("Эта роль уже занята. Выбери другую.", show_alert=True)
        return

    await state.update_data(role_id=role.id, role_name=role.name)
    await state.set_state(SurveyStates.waiting_for_template_survey
                          if child.survey_mode == "template"
                          else SurveyStates.waiting_for_question_answer)

    if child.survey_mode == "template":
        template = child.survey_template or "Имя:\nОпыт:\nО себе:"
        await call.message.edit_text(
            f"Заполни анкету по шаблону и отправь одним сообщением:\n\n{template}"
        )
    else:
        questions = await _get_questions(child.id)
        if not questions:
            await call.message.edit_text("В этом флуде пока нет вопросов анкеты.")
            return
        await state.update_data(questions=[q.id for q in questions], q_index=0, answers={})
        first = questions[0]
        await _ask_question(call.message, first, 0, len(questions))

    await call.answer()


async def _get_questions(bot_id: int):
    async with async_session() as session:
        return (await session.execute(
            select(SurveyQuestion).where(SurveyQuestion.bot_id == bot_id).order_by(SurveyQuestion.order)
        )).scalars().all()


async def _ask_question(message: Message, question: SurveyQuestion, index: int, total: int):
    if question.answer_type == "buttons" and question.buttons_json:
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        buttons = json.loads(question.buttons_json)
        kb = InlineKeyboardBuilder()
        for b in buttons:
            kb.button(text=b, callback_data=f"child:answer:{b}")
        kb.adjust(2)
        await message.answer(f"Вопрос {index + 1}/{total}: {question.text}", reply_markup=kb.as_markup())
    else:
        await message.answer(f"Вопрос {index + 1}/{total}: {question.text}")


@router.message(SurveyStates.waiting_for_template_survey)
async def template_survey_answer(message: Message, state: FSMContext, child):
    data = await state.get_data()
    await state.update_data(template_text=message.text)
    await state.set_state(SurveyStates.waiting_for_confirm)
    await message.answer(
        f"Твоя анкета:\n\n{message.text}\n\nВсё верно?",
        reply_markup=_confirm_kb()
    )


@router.message(SurveyStates.waiting_for_question_answer)
async def question_text_answer(message: Message, state: FSMContext, child):
    data = await state.get_data()
    q_index = data["q_index"]
    questions = await _get_questions(child.id)
    question = questions[q_index]

    answers = data.get("answers", {})
    answers[str(question.id)] = message.text
    await state.update_data(answers=answers)

    next_index = q_index + 1
    if next_index >= len(questions):
        await state.set_state(SurveyStates.waiting_for_confirm)
        await _show_survey_summary(message, data, questions)
    else:
        await state.update_data(q_index=next_index)
        await _ask_question(message, questions[next_index], next_index, len(questions))


@router.callback_query(F.data.startswith("child:answer:"), SurveyStates.waiting_for_question_answer)
async def question_button_answer(call: CallbackQuery, state: FSMContext, child):
    answer = call.data.split(":", 2)[2]
    data = await state.get_data()
    questions = await _get_questions(child.id)
    q_index = data["q_index"]
    question = questions[q_index]

    answers = data.get("answers", {})
    answers[str(question.id)] = answer
    await state.update_data(answers=answers)

    next_index = q_index + 1
    if next_index >= len(questions):
        await state.set_state(SurveyStates.waiting_for_confirm)
        await _show_survey_summary(call.message, data, questions)
    else:
        await state.update_data(q_index=next_index)
        await _ask_question(call.message, questions[next_index], next_index, len(questions))
    await call.answer()


def _confirm_kb():
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Отправить", callback_data="child:submit_app")
    kb.button(text="✏️ Изменить", callback_data="child:back_to_menu")
    kb.adjust(2)
    return kb.as_markup()


async def _show_survey_summary(message, data, questions):
    lines = [f"Роль: {data['role_name']}"]
    answers = data.get("answers", {})
    for q in questions:
        lines.append(f"{q.text}: {answers.get(str(q.id), '—')}")
    await message.answer(
        "Проверь заявку:\n\n" + "\n".join(lines),
        reply_markup=_confirm_kb()
    )


@router.callback_query(F.data == "child:submit_app", SurveyStates.waiting_for_confirm)
async def submit_application(call: CallbackQuery, state: FSMContext, child, bot_admin):
    data = await state.get_data()
    async with async_session() as session:
        app = Application(
            bot_id=child.id,
            player_id=call.from_user.id,
            player_username=call.from_user.username,
            role_id=data.get("role_id"),
            role_name=data.get("role_name"),
            survey_data=json.dumps(
                {"template": data.get("template_text")} if child.survey_mode == "template"
                else data.get("answers", {}),
                ensure_ascii=False
            ),
        )
        session.add(app)
        await session.commit()
        await session.refresh(app)

    await state.clear()
    await call.message.edit_text("✅ Заявка отправлена. Админ получит её и примет решение.")
    # Уведомление админам — в admin_handlers.py
    await call.answer("Отправлено")