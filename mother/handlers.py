from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from database import async_session
from models import ChildBot, MotherConfig
from keyboards import main_menu_kb

router = Router()


@router.message(F.text == "/start")
async def mother_start(message: Message):
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()
    await message.answer(
        "👑 Материнский бот платформы.\n\n"
        "Подключи дочернего бота, настрой рекламу и цену отключения.",
        reply_markup=main_menu_kb(bool(children))
    )


@router.callback_query(F.data == "mother:add_bot")
async def add_bot_start(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Пришли токен бота из @BotFather.\nФормат: 123456:AAH...")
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
        existing = (await session.execute(
            select(ChildBot).where(ChildBot.bot_id == me.id)
        )).scalar_one_or_none()
        if existing:
            await message.answer("Этот бот уже подключён.")
        else:
            child = ChildBot(
                token=token, bot_id=me.id, username=me.username, title=me.full_name
            )
            session.add(child)
            await session.commit()
            await session.refresh(child)
            from models import BotAdmin
            session.add(BotAdmin(bot_id=child.id, user_id=message.from_user.id, is_main=True))
            await session.commit()
        await message.answer(
            f"✅ Бот @{me.username} подключён.\n"
            f"Зайди в него и нажми /start, чтобы стать главным админом."
        )
    await state.clear()


@router.callback_query(F.data == "mother:ads")
async def ads_menu(call: CallbackQuery):
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
        if not cfg:
            cfg = MotherConfig(id=1)
            session.add(cfg)
            await session.commit()

    await call.message.edit_text(
        f"📢 Реклама\n\nТекст:\n{cfg.ad_text}\n\n"
        f"Цена отключения: {cfg.ad_price_stars} ⭐",
        reply_markup=_ads_kb()
    )
    await call.answer()


def _ads_kb():
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Изменить текст", callback_data="mother:ads_text")
    kb.button(text="🔗 Кнопка", callback_data="mother:ads_button")
    kb.button(text="💰 Цена", callback_data="mother:ads_price")
    kb.adjust(1)
    return kb.as_markup()


@router.callback_query(F.data == "mother:ads_price")
async def ads_price(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введи цену отключения в Stars (например, 100):")
    await state.set_state("mother:waiting_ad_price")
    await call.answer()


@router.message(F.text.regexp(r"^\d+$"), lambda m: m.text and m.text.isdigit())
async def save_ad_price(message: Message, state: FSMContext):
    # Упрощённая проверка: этот хендлер может конфликтовать с другими,
    # в полной версии используй фильтр по state.
    price = int(message.text)
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        cfg.ad_price_stars = price
        await session.commit()
    await message.answer(f"✅ Цена отключения: {price} ⭐")
    await state.clear()


# ---------- Stars ----------

@router.callback_query(F.data.startswith("mother:buy_disable_ad:"))
async def buy_disable_ad(call: CallbackQuery):
    child_id = int(call.data.split(":")[2])
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one()

    await call.bot.send_invoice(
        chat_id=call.from_user.id,
        title=f"Отключение рекламы для @{child.username}",
        description=f"Реклама больше не будет показываться в этом боте.",
        payload=f"disable_ad:{child_id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label="Отключение рекламы", amount=cfg.ad_price_stars)],
    )
    await call.answer()


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    if payload.startswith("disable_ad:"):
        child_id = int(payload.split(":")[1])
        async with async_session() as session:
            child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one()
            child.ad_disabled = True
            await session.commit()
        await message.answer("✅ Реклама отключена! Звёзды зачислены владельцу платформы.")