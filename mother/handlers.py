from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete
import asyncio

from database import async_session
from models import ChildBot, BotAdmin, MotherConfig
from keyboards import mother_menu_kb
from bot_manager import bot_manager
from config import WEBHOOK_BASE_URL
from child.states import MotherStates

router = Router()


async def get_config():
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
        if not cfg:
            cfg = MotherConfig(id=1)
            session.add(cfg)
            await session.commit()
            await session.refresh(cfg)
        return cfg


async def render_mother_menu(message: Message, is_mother_admin: bool):
    text = "👑 <b>Материнский бот платформы</b>\n\nПодключи дочернего бота, настрой рекламу и цену отключения." if is_mother_admin else "🤖 <b>Привет!</b>\n\nЯ бот-платформа для создания ролевых ботов. Если ты владелец бота и хочешь отключить рекламу, перейди по ссылке из своего бота."
    await message.answer(text, reply_markup=mother_menu_kb(is_mother_admin))


@router.message(CommandStart())
async def mother_start(message: Message, is_mother_admin: bool, state: FSMContext, command: CommandStart):
    await state.clear()
    if command.args and command.args.startswith("pay_ad_"):
        child_id = int(command.args.replace("pay_ad_", ""))
        await send_ad_invoice(message.bot, message.chat.id, child_id)
        return
    await render_mother_menu(message, is_mother_admin)


@router.callback_query(F.data == "mother:info")
async def mother_info(call: CallbackQuery):
    await call.message.edit_text(
        "Этот бот управляет дочерними ботами. Чтобы отключить рекламу, нажмите кнопку в вашем боте.")
    await call.answer()


@router.callback_query(F.data == "mother:back")
async def mother_back(call: CallbackQuery, is_mother_admin: bool, state: FSMContext):
    await state.clear()
    text = "👑 <b>Материнский бот платформы</b>\n\nПодключи дочернего бота, настрой рекламу и цену отключения." if is_mother_admin else "🤖 <b>Привет!</b>"
    await call.message.edit_text(text, reply_markup=mother_menu_kb(is_mother_admin))
    await call.answer()


# --- ПОДКЛЮЧЕНИЕ И УПРАВЛЕНИЕ БОТАМИ ---
@router.callback_query(F.data == "mother:add_bot")
async def add_bot_start(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    await call.message.edit_text("Пришли токен бота из @BotFather.\nФормат: `123456:AAH...`")
    await state.set_state(MotherStates.waiting_token)
    await call.answer()


@router.message(MotherStates.waiting_token)
async def add_bot_token(message: Message, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    token = message.text.strip()
    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties
    try:
        test_bot = Bot(token=token, default=DefaultBotProperties(parse_mode="HTML"))
        me = await test_bot.get_me()
        await test_bot.session.close()
    except Exception as e:
        return await message.answer(f"❌ Токен не подошёл: {e}")

    async with async_session() as session:
        existing = (await session.execute(select(ChildBot).where(ChildBot.bot_id == me.id))).scalar_one_or_none()
        if existing:
            return await message.answer("Этот бот уже подключён.")

        child = ChildBot(token=token, bot_id=me.id, username=me.username, title=me.full_name, is_active=True)
        session.add(child)
        await session.commit()
        await session.refresh(child)

        session.add(BotAdmin(bot_id=child.id, user_id=message.from_user.id, is_main=True))
        await session.commit()

        await bot_manager.add_bot(token, me.id)
        if WEBHOOK_BASE_URL:
            await bot_manager.bots[me.id].set_webhook(f"{WEBHOOK_BASE_URL}/webhook/{me.id}", drop_pending_updates=True)

        await message.answer(f"✅ Бот @{me.username} подключён!\nЗайди в него и напиши `/admin`.")
    await state.clear()


@router.callback_query(F.data == "mother:my_bots")
async def my_bots(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()
    if not children:
        return await call.message.edit_text("Нет ботов.", reply_markup=mother_menu_kb(is_mother_admin))

    kb = InlineKeyboardBuilder()
    text = "📋 <b>Ваши боты:</b>\n\n"
    for c in children:
        status = "✅" if c.is_active else "❌"
        ad = "Без рекламы" if c.ad_disabled else "С рекламой"
        text += f"{status} @{c.username} ({ad})\n"
        kb.button(text=f"⚙️ {c.username}", callback_data=f"mother:manage:{c.id}")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(1)
    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:manage:"))
async def manage_bot(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()

    kb = InlineKeyboardBuilder()
    if child.is_active:
        kb.button(text="🛑 Отключить бота", callback_data=f"mother:off:{child.id}")
    else:
        kb.button(text="▶️ Включить бота", callback_data=f"mother:on:{child.id}")

    # Кнопка ручного управления рекламой
    ad_btn = "📢 Включить рекламу" if child.ad_disabled else "📢 Отключить рекламу"
    kb.button(text=ad_btn, callback_data=f"mother:toggle_ad:{child.id}")

    kb.button(text="🗑 Удалить бота", callback_data=f"mother:del:{child.id}")
    kb.button(text="⬅️ Назад", callback_data="mother:my_bots")
    kb.adjust(1)

    ad_status = "Отключена 💳" if child.ad_disabled else "Включена 📢"
    await call.message.edit_text(
        f"Бот: @{child.username}\nСтатус: {'Активен' if child.is_active else 'Отключен'}\nРеклама: {ad_status}",
        reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:toggle_ad:"))
async def toggle_ad(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        child.ad_disabled = not child.ad_disabled
        await session.commit()
    await call.answer("Статус рекламы изменен", show_alert=True)
    await manage_bot(call, is_mother_admin)


@router.callback_query(F.data.startswith("mother:off:"))
async def bot_off(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        child.is_active = False
        await session.commit()
        await bot_manager.remove_bot(child.bot_id)
    await call.answer("Бот отключен", show_alert=True)
    await manage_bot(call, is_mother_admin)


@router.callback_query(F.data.startswith("mother:on:"))
async def bot_on(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        child.is_active = True
        await session.commit()
        await bot_manager.add_bot(child.token, child.bot_id)
        if WEBHOOK_BASE_URL:
            await bot_manager.bots[child.bot_id].set_webhook(f"{WEBHOOK_BASE_URL}/webhook/{child.bot_id}",
                                                             drop_pending_updates=True)
    await call.answer("Бот включен", show_alert=True)
    await manage_bot(call, is_mother_admin)


@router.callback_query(F.data.startswith("mother:del:"))
async def bot_del(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        await bot_manager.remove_bot(child.bot_id)
        await session.execute(delete(BotAdmin).where(BotAdmin.bot_id == bot_db_id))
        await session.execute(delete(ChildBot).where(ChildBot.id == bot_db_id))
        await session.commit()
    await call.answer("Удален", show_alert=True)
    await my_bots(call, is_mother_admin)


# --- ОПЛАТА STARS ---
async def send_ad_invoice(bot: Bot, chat_id: int, child_id: int):
    cfg = await get_config()
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one_or_none()

    if not child: return await bot.send_message(chat_id, "Бот не найден.")
    if child.ad_disabled: return await bot.send_message(chat_id, "✅ Реклама уже отключена в этом боте.")

    await bot.send_invoice(
        chat_id=chat_id,
        title=f"Отключение рекламы @{child.username}",
        description="Реклама платформы больше не будет показываться в вашем боте.",
        payload=f"disable_ad:{child_id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label="Отключение", amount=cfg.ad_price_stars)],
    )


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
        await message.answer("✅ Оплата прошла успешно! Реклама отключена в вашем боте.")


# --- НАСТРОЙКИ РЕКЛАМЫ ---
@router.callback_query(F.data == "mother:ads")
async def ads_menu(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    cfg = await get_config()
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Текст", callback_data="mother:ads_text")
    kb.button(text="💰 Цена в Stars", callback_data="mother:ads_price")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(1)
    await call.message.edit_text(f"📢 Текущая реклама:\n{cfg.ad_text}\n\nЦена отключения: {cfg.ad_price_stars} ⭐",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "mother:ads_text")
async def ads_text(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.set_state(MotherStates.waiting_ad_text)
    await call.message.edit_text("Пришли текст рекламы:")
    await call.answer()


@router.message(MotherStates.waiting_ad_text)
async def save_ad_text(message: Message, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        cfg.ad_text = message.text
        await session.commit()
    await state.clear()
    await message.answer("✅ Текст обновлен!")


@router.callback_query(F.data == "mother:ads_price")
async def ads_price(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.set_state(MotherStates.waiting_ad_price)
    await call.message.edit_text("Введи цену в Stars (число):")
    await call.answer()


@router.message(MotherStates.waiting_ad_price)
async def save_ad_price(message: Message, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin or not message.text.isdigit(): return
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        cfg.ad_price_stars = int(message.text)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Цена обновлена: {message.text} ⭐")


# --- РАССЫЛКА ---
@router.callback_query(F.data == "mother:broadcast")
async def broadcast_start(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.set_state(MotherStates.waiting_broadcast)
    await call.message.edit_text("Пришли текст для рассылки всем админам дочерних ботов:")
    await call.answer()


@router.message(MotherStates.waiting_broadcast)
async def do_broadcast(message: Message, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.clear()

    async with async_session() as session:
        admins = (await session.execute(select(BotAdmin))).scalars().all()
        user_ids = set(a.user_id for a in admins)

    success, fail = 0, 0
    for uid in user_ids:
        try:
            await message.bot.send_message(uid, f"📢 <b>Объявление от платформы:</b>\n\n{message.text}")
            success += 1
            await asyncio.sleep(0.05)
        except Exception:
            fail += 1

    await message.answer(f"✅ Рассылка завершена.\nУспешно: {success}\nОшибок: {fail}")
    await render_mother_menu(message, is_mother_admin)


@router.callback_query()
async def fallback_mother_callback(call: CallbackQuery):
    await call.answer("⚠️ Эта кнопка устарела. Пожалуйста, отправь /start заново.", show_alert=True)