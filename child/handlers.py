import json
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart
from sqlalchemy import select
from database import async_session
from models import Role, SurveyQuestion, Application, BotAdmin, ChildBot
from keyboards import role_select_kb, category_select_kb, reply_to_admin_kb
from child.states import SurveyStates, AdminEditStates
from aiogram.utils.keyboard import InlineKeyboardBuilder

router = Router()


def ad_block(child) -> str:
    return "" if child.ad_disabled else "\n\n──────────────\n📢 *Реклама платформы*"


@router.message(CommandStart())
async def child_start(message: Message, child, state: FSMContext):
    await state.clear()
    text = (child.welcome_text or "Добро пожаловать!") + ad_block(child)
    await message.answer(text)

    async with async_session() as session:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id, Role.is_hidden == False,
                                                          Role.is_taken == False))).scalars().all()

    if not roles:
        return await message.answer("Пока нет доступных ролей.")

    # Проверяем, есть ли категории
    categories = list(set([r.category for r in roles if r.category]))

    if categories:
        await message.answer("Выбери раздел:", reply_markup=category_select_kb(categories))
    else:
        await message.answer("Выбери роль:", reply_markup=role_select_kb(roles))


@router.callback_query(F.data == "child:back_to_menu")
async def back_to_menu(call: CallbackQuery, child, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id, Role.is_hidden == False,
                                                          Role.is_taken == False))).scalars().all()
    categories = list(set([r.category for r in roles if r.category]))

    if categories:
        await call.message.edit_text("Выбери раздел:", reply_markup=category_select_kb(categories))
    else:
        await call.message.edit_text("Выбери роль:", reply_markup=role_select_kb(roles))
    await call.answer()


@router.callback_query(F.data.startswith("child:cat:"))
async def select_category(call: CallbackQuery, child):
    cat = call.data.split(":", 2)[2]
    async with async_session() as session:
        roles = (await session.execute(
            select(Role).where(Role.bot_id == child.id, Role.category == cat, Role.is_hidden == False,
                               Role.is_taken == False))).scalars().all()

    if not roles:
        return await call.answer("В этой категории нет свободных ролей.", show_alert=True)

    await call.message.edit_text(f"Роли в разделе **{cat}**:", reply_markup=role_select_kb(roles))
    await call.answer()


@router.callback_query(F.data.startswith("child:select_role:"))
async def select_role(call: CallbackQuery, state: FSMContext, child):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (
            await session.execute(select(Role).where(Role.id == role_id, Role.bot_id == child.id))).scalar_one_or_none()
        if not role or role.is_taken:
            return await call.answer("Недоступно", show_alert=True)

        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()

        if child.survey_mode == "template":
            await state.set_state(SurveyStates.waiting_for_template_survey)
            await state.update_data(role_id=role.id, role_name=role.name)
            template = child.survey_template or "Имя:\nОпыт:\nО себе:"
            await call.message.edit_text(f"Заполни анкету по шаблону и отправь одним сообщением:\n\n{template}")
        else:
            if not questions:
                return await call.message.edit_text("Анкета пока не настроена админом.")

            await state.set_state(SurveyStates.waiting_for_question_answer)
            await state.update_data(role_id=role.id, role_name=role.name, questions=[q.id for q in questions],
                                    q_index=0, answers={})
            await call.message.edit_text(f"Вопрос 1/{len(questions)}: {questions[0].text}")
        await call.answer()


# --- ОТВЕТ ИГРОКА АДМИНУ ---
@router.callback_query(F.data == "child:reply_to_admin")
async def start_reply(call: CallbackQuery, state: FSMContext, child, bot_admin):
    if bot_admin: return  # Если это админ нажал, игнорируем
    await state.set_state(AdminEditStates.waiting_for_player_reply)
    await call.message.answer("Напиши свой ответ одним сообщением:")
    await call.answer()


@router.message(AdminEditStates.waiting_for_player_reply)
async def send_reply_to_admin(message: Message, state: FSMContext, child):
    await state.clear()
    async with async_session() as session:
        admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()

    for admin in admins:
        try:
            await message.bot.send_message(admin.user_id,
                                           f"💬 **Ответ от игрока @{message.from_user.username}:**\n\n{message.text}")
        except:
            pass
    await message.answer("✅ Ответ отправлен администрации.")


# ... (ОСТАЛЬНОЙ КОД ШАБЛОНОВ И ВОПРОСОВ ОСТАЕТСЯ КАК БЫЛ) ...
@router.message(SurveyStates.waiting_for_template_survey)
async def template_answer(message: Message, state: FSMContext):
    await state.update_data(template_text=message.text)
    await state.set_state(SurveyStates.waiting_for_confirm)
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Отправить", callback_data="child:submit_app")
    await message.answer(f"Твоя анкета:\n\n{message.text}\n\nОтправить админу?", reply_markup=kb.as_markup())


@router.message(SurveyStates.waiting_for_question_answer)
async def question_answer(message: Message, state: FSMContext, child):
    data = await state.get_data()
    q_index = data["q_index"]
    async with async_session() as session:
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()

    answers = data.get("answers", {})
    answers[questions[q_index].text] = message.text
    await state.update_data(answers=answers)

    next_index = q_index + 1
    if next_index >= len(questions):
        await state.set_state(SurveyStates.waiting_for_confirm)
        kb = InlineKeyboardBuilder()
        kb.button(text="✅ Отправить", callback_data="child:submit_app")
        await message.answer("Анкета заполнена! Отправить?", reply_markup=kb.as_markup())
    else:
        await state.update_data(q_index=next_index)
        await message.answer(f"Вопрос {next_index + 1}/{len(questions)}: {questions[next_index].text}")


@router.callback_query(F.data == "child:submit_app", SurveyStates.waiting_for_confirm)
async def submit_application(call: CallbackQuery, state: FSMContext, child):
    data = await state.get_data()
    survey_data = json.dumps(data.get("answers", {"Ответ": data.get("template_text")}), ensure_ascii=False)

    async with async_session() as session:
        app = Application(bot_id=child.id, player_id=call.from_user.id, player_username=call.from_user.username,
                          role_id=data.get("role_id"), role_name=data.get("role_name"), survey_data=survey_data)
        session.add(app)
        await session.commit()
        admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()

    await state.clear()
    await call.message.edit_text("✅ Заявка отправлена админам!")
    await call.answer()
    for admin in admins:
        try:
            await call.bot.send_message(admin.user_id,
                                        f"🔔 Новая заявка!\nРоль: {data.get('role_name')}\nПроверь панель /admin")
        except:
            pass