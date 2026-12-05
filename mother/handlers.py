from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command
from sqlalchemy import select
from database import async_session
from models import ChildBot, MotherConfig, BotAdmin
from keyboards import main_menu_kb

router = Router()


@router.message(Command("start"))
async def mother_start(message: Message):
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()
    await message.answer(
        "👑 **Материнский бот платформы.**\n\n"
        "Подключи дочернего бота, настрой рекламу и цену отключения.\n"
        "⚠️ *После добавления нового бота перезапусти проект на хостинге!*",
        reply_markup=main_menu_kb(bool(children))
    )


@router.callback_query(F.data == "mother:my_bots")
async def my_bots(call: CallbackQuery):
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()

    if not children:
        await call.message.edit_text("У вас пока нет подключенных ботов.", reply_markup=main_menu_kb(False))
        return

    text = "📋 **Ваши подключенные боты:**\n\n"
    for c in children:
        text += f"🤖 @{c.username} (ID: `{c.bot_id}`)\n"

    await call.message.edit_text(text, reply_markup=main_menu_kb(True))
    await call.answer()


@router.callback_query(F.data == "mother:add_bot")
async def add_bot_start(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Пришли токен бота из @BotFather.\nФормат: `123456:AAH...`")
    await state.set_state("mother:waiting_token")
    await call.answer()


@router.message(F.text.regexp(r"^\d{6,}:[A-Za-z0-9_-]{20,}$"))
async def add_bot_token(message: Message, state: FSMContext):
    token = message.text.strip()
    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties
    try:
        test_bot = Bot(token=token, default=DefaultBotProperties(parse_mode="HTML"))
        me = await test_bot.get_me()
        await test_bot.session.close()
    except Exception as e:
        await message.answer(f"❌ Токен не подошёл: {e}")
        return

    async with async_session() as session:
        existing = (await session.execute(select(ChildBot).where(ChildBot.bot_id == me.id))).scalar_one_or_none()
        if existing:
            await message.answer("Этот бот уже подключён.")
        else:
            child = ChildBot(token=token, bot_id=me.id, username=me.username, title=me.full_name)
            session.add(child)
            await session.commit()
            await session.refresh(child)

            session.add(BotAdmin(bot_id=child.id, user_id=message.from_user.id, is_main=True))
            await session.commit()

            await message.answer(
                f"✅ Бот @{me.username} подключён.\nПерезапусти бота на хостинге, затем зайди в @{me.username} и напиши `/admin` для настройки.")
    await state.clear()


# --- РЕКЛАМА ---

@router.callback_query(F.data == "mother:ads")
async def ads_menu(call: CallbackQuery):
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
        if not cfg:
            cfg = MotherConfig(id=1)
            session.add(cfg)
            await session.commit()

    await call.message.edit_text(
        f"📢 **Реклама**\n\nТекст:\n{cfg.ad_text}\n\nЦена отключения: {cfg.ad_price_stars} ⭐",
        reply_markup=_ads_kb()
    )
    await call.answer()


def _ads_kb():
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Изменить текст", callback_data="mother:ads_text")
    kb.button(text="💰 Цена", callback_data="mother:ads_price")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(1)
    return kb.as_markup()


@router.callback_query(F.data == "mother:back")
async def mother_back(call: CallbackQuery):
    await mother_start(call.message)
    await call.answer()


@router.callback_query(F.data == "mother:ads_text")
async def ads_text(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Пришли новый текст рекламы:")
    await state.set_state("mother:waiting_ad_text")
    await call.answer()


@router.message(F.text, lambda m: m.text and not m.text.startswith('/'))
async def save_ad_text(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state == "mother:waiting_ad_text":
        async with async_session() as session:
            cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
            cfg.ad_text = message.text
            await session.commit()
        await message.answer("✅ Текст рекламы обновлен!")
        await state.clear()
    elif current_state == "mother:waiting_ad_price":
        if not message.text.isdigit():
            await message.answer("Введи число!")
            return
        async with async_session() as session:
            cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
            cfg.ad_price_stars = int(message.text)
            await session.commit()
        await message.answer(f"✅ Цена обновлена: {message.text} ⭐")
        await state.clear()


@router.callback_query(F.data == "mother:ads_price")
async def ads_price(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введи цену отключения в Stars (например, 100):")
    await state.set_state("mother:waiting_ad_price")
    await call.answer()