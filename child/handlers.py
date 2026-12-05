import json
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart
from sqlalchemy import select
from database import async_session
from models import Role, SurveyQuestion, Application
from keyboards import role_select_kb
from child.states import SurveyStates

router = Router()


def ad_block(child) -> str:
    return "" if child.ad_disabled else "\n\n──────────────\n📢 *Реклама платформы*"


@router.message(CommandStart())
async def child_start(message: Message, child, state: FSMContext):
    await state.clear()
    text = (child.welcome_text or "Добро пожаловать!") + ad_block(child)
    await message.answer(text)

    async with async_session() as session:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id))).scalars().all()
    if not roles:
        return await message.answer("Пока нет доступных ролей.")
    await message.answer("Выбери роль:", reply_markup=role_select_kb(roles))


@router.callback_query(F.data.startswith("child:select_role:"))
async def select_role(call: CallbackQuery, state: FSMContext, child):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (
            await session.execute(select(Role).where(Role.id == role_id, Role.bot_id == child.id))).scalar_one_or_none()
    if not role or role.is_taken:
        return await call.answer("Недоступно", show_alert=True)

    await state.update_data(role_id=role.id, role_name=role.name)
    await state.set_state(SurveyStates.waiting_for_question_answer)

    async with async_session() as session:
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()

    if not questions:
        return await call.message.edit_text("Анкета пока не настроена админом.")

    await state.update_data(questions=[q.id for q in questions], q_index=0, answers={})
    await call.message.edit_text(f"Вопрос 1/{len(questions)}: {questions[0].text}")
    await call.answer()


@router.message(SurveyStates.waiting_for_question_answer)
async def question_answer(message: Message, state: FSMContext, child):
    data = await state.get_data()
    q_index = data["q_index"]
    async with async_session() as session:
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()

    answers = data.get("answers", {})
    answers[str(questions[q_index].id)] = message.text
    await state.update_data(answers=answers)

    next_index = q_index + 1
    if next_index >= len(questions):
        await state.set_state(SurveyStates.waiting_for_confirm)
        await message.answer("Анкета заполнена! Отправить?", reply_markup=_confirm_kb())
    else:
        await state.update_data(q_index=next_index)
        await message.answer(f"Вопрос {next_index + 1}/{len(questions)}: {questions[next_index].text}")


def _confirm_kb():
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Отправить", callback_data="child:submit_app")
    return kb.as_markup()


@router.callback_query(F.data == "child:submit_app", SurveyStates.waiting_for_confirm)
async def submit_application(call: CallbackQuery, state: FSMContext, child):
    data = await state.get_data()
    async with async_session() as session:
        app = Application(
            bot_id=child.id, player_id=call.from_user.id, player_username=call.from_user.username,
            role_id=data.get("role_id"), role_name=data.get("role_name"),
            survey_data=json.dumps(data.get("answers", {}), ensure_ascii=False)
        )
        session.add(app)
        await session.commit()
    await state.clear()
    await call.message.edit_text("✅ Заявка отправлена админам!")
    await call.answer()