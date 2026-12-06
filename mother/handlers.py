from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart, Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete
from database import async_session
from models import ChildBot, BotAdmin, MotherConfig
from keyboards import mother_menu_kb
from bot_manager import bot_manager
from config import WEBHOOK_BASE_URL, MOTHER_ADMIN_ID
from child.states import MotherStates

router = Router()


async def get_config():
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
        if not cfg:
            cfg = MotherConfig(id=1)
            session.add(cfg)
            await session.commit()
        return cfg


@router.message(CommandStart())
async def mother_start(message: Message, is_mother_admin: bool, state: FSMContext, command: CommandStart):
    await state.clear()
    if command.args and command.args.startswith("pay_ad_"):
        child_id = int(command.args.replace("pay_ad_", ""))
        await send_ad_invoice(message.chat.id, child_id)
        return

    text = "👑 <b>Материнский бот платформы</b>\n\nПодключи дочернего бота, настрой рекламу и цену отключения." if is_mother_admin else "🤖 <b>Привет!</b>\n\nЯ бот-платформа для создания ролевых ботов. Если ты владелец бота и хочешь отключить рекламу, перейди по ссылке из своего бота."
    await message.answer(text, reply_markup=mother_menu_kb(is_mother_admin))


@router.callback_query(F.data == "mother:info")
async def mother_info(call: CallbackQuery):
    await call.message.edit_text(
        "Этот бот управляет дочерними ботами. Чтобы отключить рекламу, нажмите кнопку в вашем боте.")
    await call.answer()


# --- ОПЛАТА ---
async def send_ad_invoice(chat_id: int, child_id: int):
    cfg = await get_config()
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one_or_none()

    if not child: return
    if child.ad_disabled:
        await bot.send_message(chat_id, "✅ Реклама уже отключена в этом боте.")
        return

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
        await message.answer("✅ Оплата прошла успешно! Реклама отключена.")


# --- НАСТРОЙКИ РЕКЛАМЫ И РАССЫЛКА ---
@router.callback_query(F.data == "mother:ads")
async def ads_menu(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    cfg = await get_config()
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Текст", callback_data="mother:ads_text")
    kb.button(text="💰 Цена в Stars", callback_data="mother:ads_price")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    await call.message.edit_text(f"📢 Реклама:\n{cfg.ad_text}\n\nЦена: {cfg.ad_price_stars} ⭐",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "mother:back")
async def mother_back(call: CallbackQuery, is_mother_admin: bool):
    await mother_start(call.message, is_mother_admin, None, None)


@router.callback_query(F.data == "mother:ads_text")
async def ads_text(call: CallbackQuery, state: FSMContext):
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
    await mother_start(message, is_mother_admin, None, None)


@router.callback_query(F.data == "mother:ads_price")
async def ads_price(call: CallbackQuery, state: FSMContext):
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
    await mother_start(message, is_mother_admin, None, None)


# --- РАССЫЛКА ---
@router.callback_query(F.data == "mother:broadcast")
async def broadcast_start(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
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
            import asyncio
            await asyncio.sleep(0.05)  # Защита от FloodWait
        except Exception:
            fail += 1

    await message.answer(f"✅ Рассылка завершена.\nУспешно: {success}\nОшибок: {fail}")
    await mother_start(message, is_mother_admin, None, None)