from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command
from sqlalchemy import select, delete
import logging
from database import async_session
from models import ChildBot, BotAdmin, MotherConfig
from keyboards import main_menu_kb
from bot_manager import bot_manager
from config import WEBHOOK_BASE_URL

router = Router()


@router.message(Command("start"))
async def mother_start(message: Message):
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()
    await message.answer("👑 **Материнский бот платформы.**\n\nПодключи дочернего бота:",
                         reply_markup=main_menu_kb(bool(children)))


@router.callback_query(F.data == "mother:back")
async def mother_back(call: CallbackQuery):
    await call.message.delete()
    await mother_start(call.message)
    await call.answer()


@router.callback_query(F.data == "mother:my_bots")
async def my_bots(call: CallbackQuery):
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()
    if not children:
        return await call.message.edit_text("Нет ботов.", reply_markup=main_menu_kb(False))
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    text = "📋 **Ваши боты:**\n\n"
    for c in children:
        text += f"🤖 @{c.username} — {'✅' if c.is_active else '❌'}\n"
        kb.button(text=f"⚙️ {c.username}", callback_data=f"mother:manage:{c.id}")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(1)
    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:manage:"))
async def manage_bot(call: CallbackQuery):
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    if child.is_active:
        kb.button(text="🛑 Отключить", callback_data=f"mother:off:{child.id}")
    else:
        kb.button(text="▶️ Включить", callback_data=f"mother:on:{child.id}")
    kb.button(text="🗑 Удалить", callback_data=f"mother:del:{child.id}")
    kb.button(text="⬅️ Назад", callback_data="mother:my_bots")
    kb.adjust(1)
    await call.message.edit_text(f"Бот: @{child.username}\nСтатус: {'Активен' if child.is_active else 'Отключен'}",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:off:"))
async def bot_off(call: CallbackQuery):
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        child.is_active = False
        await session.commit()
        await bot_manager.remove_bot(child.bot_id)
    await call.answer("Отключен", show_alert=True)
    await manage_bot(call)


@router.callback_query(F.data.startswith("mother:on:"))
async def bot_on(call: CallbackQuery):
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        child.is_active = True
        await session.commit()
        await bot_manager.add_bot(child.token, child.bot_id)
        if WEBHOOK_BASE_URL:
            await bot_manager.bots[child.bot_id].set_webhook(f"{WEBHOOK_BASE_URL}/webhook/{child.bot_id}",
                                                             drop_pending_updates=True)
    await call.answer("Включен", show_alert=True)
    await manage_bot(call)


@router.callback_query(F.data.startswith("mother:del:"))
async def bot_del(call: CallbackQuery):
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        await bot_manager.remove_bot(child.bot_id)
        await session.execute(delete(BotAdmin).where(BotAdmin.bot_id == bot_db_id))
        await session.execute(delete(ChildBot).where(ChildBot.id == bot_db_id))
        await session.commit()
    await call.answer("Удален", show_alert=True)
    await my_bots(call)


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
        return await message.answer(f"❌ Ошибка токена: {e}")

    async with async_session() as session:
        existing = (await session.execute(select(ChildBot).where(ChildBot.bot_id == me.id))).scalar_one_or_none()
        if existing:
            return await message.answer("Этот бот уже подключён.")

        # Создаем запись
        child = ChildBot(token=token, bot_id=me.id, username=me.username, title=me.full_name, is_active=True)
        session.add(child)
        await session.commit()
        await session.refresh(child)

        session.add(BotAdmin(bot_id=child.id, user_id=message.from_user.id, is_main=True))
        await session.commit()

        # Мгновенный запуск с защитой
        try:
            await bot_manager.add_bot(token, me.id)

            if not WEBHOOK_BASE_URL:
                raise ValueError("Переменная WEBHOOK_BASE_URL пуста или не задана в настройках хостинга (.env)!")

            url = f"{WEBHOOK_BASE_URL}/webhook/{me.id}"
            await bot_manager.bots[me.id].set_webhook(url, drop_pending_updates=True)

            await message.answer(f"✅ Бот @{me.username} подключён и **уже работает**!\nЗайди в него и напиши `/admin`.")
        except Exception as e:
            logging.error(f"Ошибка при запуске {me.username}: {e}")
            # Откатываем БД, если запуск не удался
            await session.delete(child)
            await session.commit()
            await message.answer(f"❌ Ошибка при запуске бота:\n`{e}`")

    await state.clear()


@router.callback_query(F.data == "mother:ads")
async def ads_menu(call: CallbackQuery):
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one_or_none()
        if not cfg:
            cfg = MotherConfig(id=1)
            session.add(cfg)
            await session.commit()
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Текст", callback_data="mother:ads_text")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    await call.message.edit_text(f"📢 Реклама:\n{cfg.ad_text}", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "mother:ads_text")
async def ads_text(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Пришли текст рекламы:")
    await state.set_state("mother:waiting_ad_text")
    await call.answer()


@router.message(F.text, lambda m: m.text and not m.text.startswith('/'))
async def save_ad_text(message: Message, state: FSMContext):
    if await state.get_state() == "mother:waiting_ad_text":
        async with async_session() as session:
            cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
            cfg.ad_text = message.text
            await session.commit()
        await message.answer("✅ Текст обновлен!")
        await state.clear()