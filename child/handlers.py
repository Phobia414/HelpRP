import json
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, ChatMemberUpdated
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart, ChatMemberUpdatedFilter, IS_NOT_MEMBER, IS_MEMBER
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import select
from database import async_session
from models import Role, SurveyQuestion, Application, BotAdmin, MotherConfig, ChildFandom, ChildRegion
from keyboards import user_fandoms_kb, user_sections_kb, user_roles_in_section_kb, application_kb
from child.states import SurveyStates

router = Router()


async def get_ad_text(child, point) -> str:
    if child.ad_disabled: return ""
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
        if not cfg: return ""
        show = (point == "start" and cfg.ad_show_start) or (point == "survey" and cfg.ad_show_survey) or (
                    point == "accept" and cfg.ad_show_accept)
        if show: return f"\n\n──────────────\n{cfg.ad_text}"
    return ""


async def safe_edit(call: CallbackQuery, text: str, kb=None):
    try:
        await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            try:
                await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
            except:
                pass


@router.message(CommandStart())
async def child_start(message: Message, child, state: FSMContext):
    await state.clear()
    text = (child.welcome_text or "Добро пожаловать!") + await get_ad_text(child, "start")
    await message.answer(text)

    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.is_hidden == False))).scalars().all()
        questions = (
            await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id))).scalars().all()
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()

    if fandoms:
        await message.answer("Выбери фандом (или посмотри все роли):",
                             reply_markup=user_fandoms_kb([f.name for f in fandoms], child.show_direct_survey_btn))
        return

    if not roles:
        has_survey = bool(questions) or (child.survey_mode == "template" and child.survey_template)
        if has_survey:
            if child.survey_mode == "template":
                await state.set_state(SurveyStates.waiting_for_template_survey)
                template = child.survey_template or "Имя:\nОпыт:\nО себе:"
                await message.answer(f"Заполни анкету по шаблону и отправь одним сообщением:\n\n{template}")
            else:
                await state.update_data(role_id=None, role_name="Без роли", questions=[q.id for q in questions],
                                        q_index=0, answers={})
                await state.set_state(SurveyStates.waiting_for_question_answer)
                await message.answer(f"Вопрос 1/{len(questions)}: {questions[0].text}")
        elif child.link_url:
            from aiogram.utils.keyboard import InlineKeyboardBuilder
            kb = InlineKeyboardBuilder().button(text="🚀 Перейти", url=child.link_url).as_markup()
            await message.answer(f"🔗 <b>Ссылка для входа:</b>\n{child.link_url}", reply_markup=kb)
        else:
            await message.answer("Пока нет доступных ролей или анкет.")
        return

    regions = sorted(list(set(r.region for r in roles)))
    if len(regions) > 1 or regions[0] != "Без раздела":
        await message.answer("Выбери раздел (или посмотри все роли):",
                             reply_markup=user_sections_kb("Без фандома", regions, child.show_direct_survey_btn))
    else:
        await message.answer("Выбери роль:",
                             reply_markup=user_roles_in_section_kb("Без раздела", roles, child.show_direct_survey_btn))


# --- НОВЫЙ ОБРАБОТЧИК ВСЕХ РОЛЕЙ ---
@router.callback_query(F.data == "child:all_roles")
async def show_all_roles(call: CallbackQuery, child):
    async with async_session() as session:
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.is_hidden == False))).scalars().all()

    if not roles:
        return await call.answer("В боте пока нет ролей.", show_alert=True)

    # Передаем пустой раздел, чтобы в кнопках были только названия ролей
    await safe_edit(call, "🔥 <b>Все доступные роли:</b>",
                    user_roles_in_section_kb("Все роли", roles, child.show_direct_survey_btn))
    await call.answer()


@router.callback_query(F.data == "child:direct_survey")
async def direct_survey_start(call: CallbackQuery, state: FSMContext, child):
    async with async_session() as session:
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()

    await state.update_data(role_id=None, role_name="Без роли")

    if child.survey_mode == "template":
        await state.set_state(SurveyStates.waiting_for_template_survey)
        template = child.survey_template or "Имя:\nОпыт:\nО себе:"
        await safe_edit(call, f"Заполни анкету по шаблону и отправь одним сообщением:\n\n{template}")
    else:
        if not questions:
            return await call.answer("Админ еще не добавил вопросы для анкеты.", show_alert=True)
        await state.update_data(questions=[q.id for q in questions], q_index=0, answers={})
        await state.set_state(SurveyStates.waiting_for_question_answer)
        await _ask_question(call, questions[0], 0, len(questions))
    await call.answer()


@router.callback_query(F.data == "child:back_to_menu")
async def back_to_menu(call: CallbackQuery, state: FSMContext, child):
    await state.clear()
    async with async_session() as session:
        fandoms = (await session.execute(select(ChildFandom).where(ChildFandom.bot_id == child.id))).scalars().all()
        roles = (
            await session.execute(select(Role).where(Role.bot_id == child.id, Role.is_hidden == False))).scalars().all()

    if fandoms:
        await safe_edit(call, "Выбери фандом (или посмотри все роли):",
                        user_fandoms_kb([f.name for f in fandoms], child.show_direct_survey_btn))
    else:
        regions = sorted(list(set(r.region for r in roles)))
        await safe_edit(call, "Выбери раздел:", user_sections_kb("Без фандома", regions, child.show_direct_survey_btn))
    await call.answer()


@router.callback_query(F.data.startswith("child:user_fandom:"))
async def show_fandom_sections(call: CallbackQuery, child):
    fandom = call.data.split(":", 2)[2]
    async with async_session() as session:
        sections = (await session.execute(select(ChildRegion).where(ChildRegion.bot_id == child.id,
                                                                    ChildRegion.fandom_name == fandom))).scalars().all()

    if not sections:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == "Без раздела",
                                                          Role.is_hidden == False))).scalars().all()
        if not roles:
            return await safe_edit(call, f"В фандоме <b>{fandom}</b> пока нет ролей.",
                                   user_sections_kb(fandom, [], child.show_direct_survey_btn))
        await safe_edit(call, f"📍 Роли в фандоме <b>{fandom}</b>:",
                        user_roles_in_section_kb("Без раздела", roles, child.show_direct_survey_btn))
    else:
        await safe_edit(call, f"📍 Разделы в фандоме <b>{fandom}</b>:",
                        user_sections_kb(fandom, [s.name for s in sections], child.show_direct_survey_btn))
    await call.answer()


@router.callback_query(F.data.startswith("child:user_section:"))
async def show_section_roles(call: CallbackQuery, child):
    section = call.data.split(":", 2)[2]
    async with async_session() as session:
        roles = (await session.execute(select(Role).where(Role.bot_id == child.id, Role.region == section,
                                                          Role.is_hidden == False))).scalars().all()

    if not roles:
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        kb = InlineKeyboardBuilder().button(text="⬅️ Назад", callback_data="child:back_to_menu").as_markup()
        return await safe_edit(call, f"В разделе <b>{section}</b> пока нет ролей.", kb)

    await safe_edit(call, f"📍 Роли в разделе <b>{section}</b>:",
                    user_roles_in_section_kb(section, roles, child.show_direct_survey_btn))
    await call.answer()


@router.callback_query(F.data.startswith("child:select_role:"))
async def select_role(call: CallbackQuery, state: FSMContext, child):
    role_id = int(call.data.split(":")[2])
    async with async_session() as session:
        role = (
            await session.execute(select(Role).where(Role.id == role_id, Role.bot_id == child.id))).scalar_one_or_none()
    if not role or role.is_taken: return await call.answer("Недоступно", show_alert=True)

    await state.update_data(role_id=role.id, role_name=role.name)

    if child.survey_mode == "template":
        await state.set_state(SurveyStates.waiting_for_template_survey)
        template = child.survey_template or "Имя:\nОпыт:\nО себе:"
        await safe_edit(call, f"Заполни анкету по шаблону и отправь одним сообщением:\n\n{template}")
    else:
        async with async_session() as session:
            questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
                SurveyQuestion.order))).scalars().all()
        if not questions: return await safe_edit(call, "Анкета пока не настроена админом.")
        await state.update_data(questions=[q.id for q in questions], q_index=0, answers={})
        await state.set_state(SurveyStates.waiting_for_question_answer)
        await _ask_question(call, questions[0], 0, len(questions))
    await call.answer()


async def _ask_question(call: CallbackQuery, question: SurveyQuestion, index: int, total: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    if question.answer_type == "buttons" and question.buttons_json:
        buttons = json.loads(question.buttons_json)
        for b in buttons: kb.button(text=b, callback_data=f"child:answer:{b}")
    kb.button(text="⬅️ Отмена", callback_data="child:back_to_menu")
    kb.adjust(2)
    await safe_edit(call, f"Вопрос {index + 1}/{total}: {question.text}", kb.as_markup())


@router.message(SurveyStates.waiting_for_template_survey)
async def template_survey_answer(message: Message, state: FSMContext):
    await state.update_data(template_text=message.text)
    await state.set_state(SurveyStates.waiting_for_confirm)
    await message.answer(f"Твоя анкета:\n\n{message.text}\n\nВсё верно?", reply_markup=_confirm_kb())


@router.message(SurveyStates.waiting_for_question_answer)
async def question_text_answer(message: Message, state: FSMContext, child):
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
        await _show_survey_summary(message, data, questions)
    else:
        await state.update_data(q_index=next_index)
        await message.answer(f"Вопрос {next_index + 1}/{len(questions)}: {questions[next_index].text}")


@router.callback_query(F.data.startswith("child:answer:"), SurveyStates.waiting_for_question_answer)
async def question_button_answer(call: CallbackQuery, state: FSMContext, child):
    answer = call.data.split(":", 2)[2]
    data = await state.get_data()
    async with async_session() as session:
        questions = (await session.execute(select(SurveyQuestion).where(SurveyQuestion.bot_id == child.id).order_by(
            SurveyQuestion.order))).scalars().all()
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
        await _ask_question(call, questions[next_index], next_index, len(questions))
    await call.answer()


def _confirm_kb():
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Отправить", callback_data="child:submit_app")
    kb.button(text="⬅️ Отмена", callback_data="child:back_to_menu")
    kb.adjust(2)
    return kb.as_markup()


async def _show_survey_summary(message: Message, data, questions):
    lines = [f"Роль: {data.get('role_name', 'Без роли')}"]
    answers = data.get("answers", {})
    for q in questions:
        lines.append(f"{q.text}: {answers.get(str(q.id), '—')}")
    await message.answer("Проверь заявку:\n\n" + "\n".join(lines), reply_markup=_confirm_kb())


@router.callback_query(F.data == "child:submit_app", SurveyStates.waiting_for_confirm)
async def submit_application(call: CallbackQuery, state: FSMContext, child):
    data = await state.get_data()
    async with async_session() as session:
        app = Application(
            bot_id=child.id, player_id=call.from_user.id, player_username=call.from_user.username,
            role_id=data.get("role_id"), role_name=data.get("role_name"),
            survey_data=json.dumps(
                {"template": data.get("template_text")} if child.survey_mode == "template" else data.get("answers", {}),
                ensure_ascii=False)
        )
        session.add(app)
        await session.commit()
        await session.refresh(app)

        admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()
        for admin in admins:
            try:
                text = f"🔔 <b>Новая заявка #{app.id}</b>\n\n👤 Игрок: @{call.from_user.username or call.from_user.id}\n🎭 Роль: {app.role_name or 'Без роли'}\n\n📝 Ответы:\n"
                if child.survey_mode == "template":
                    text += f"{data.get('template_text')}"
                else:
                    for q_id, ans in data.get("answers", {}).items(): text += f"• {ans}\n"
                await call.bot.send_message(admin.user_id, text, reply_markup=application_kb(app.id, {
                    "can_accept": admin.can_accept, "can_decline": admin.can_decline}))
            except Exception:
                pass

    ad_text = await get_ad_text(child, "survey")
    await state.clear()
    await safe_edit(call, f"✅ Заявка отправлена админам! Ожидай ответа.{ad_text}")
    await call.answer("Отправлено")


@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=IS_MEMBER >> IS_NOT_MEMBER))
async def on_user_leave(event: ChatMemberUpdated, child):
    if not child.auto_status_enabled: return

    user_id = event.old_chat_member.user.id
    async with async_session() as session:
        app = (await session.execute(
            select(Application).where(Application.bot_id == child.id, Application.player_id == user_id,
                                      Application.status == "accepted"))).scalar_one_or_none()

        if app and app.role_id:
            role = (await session.execute(select(Role).where(Role.id == app.role_id))).scalar_one_or_none()
            if role:
                role.is_taken = False
                app.status = "left"
                await session.commit()

                admins = (await session.execute(select(BotAdmin).where(BotAdmin.bot_id == child.id))).scalars().all()
                for a in admins:
                    try:
                        await event.bot.send_message(a.user_id,
                                                     f"🤖 <b>Авто-статус:</b> Игрок @{event.old_chat_member.user.username} вышел из чата. Роль <b>{role.name}</b> освобождена.")
                    except:
                        pass