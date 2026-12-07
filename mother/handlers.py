from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, LabeledPrice
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart, Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete
import asyncio

from database import async_session
from models import ChildBot, BotAdmin, MotherConfig
from keyboards import user_menu_kb, admin_menu_kb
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


@router.message(CommandStart())
async def mother_start(message: Message, is_mother_admin: bool, state: FSMContext, command: CommandStart):
    await state.clear()
    if command.args:
        if command.args.startswith("pay_ad_"):
            child_id = int(command.args.replace("pay_ad_", ""))
            await send_ad_invoice(message.bot, message.chat.id, child_id, message.from_user.id)
            return
        elif command.args.startswith("pay_auto_"):
            child_id = int(command.args.replace("pay_auto_", ""))
            await send_auto_invoice(message.bot, message.chat.id, child_id, message.from_user.id)
            return

    text = "👋 <b>Привет!</b>\n\nЗдесь ты можешь подключить своего ролевого бота." if not is_mother_admin else "👋 <b>Привет, Админ!</b>\n\nДля управления платформой используй команду /admin"
    await message.answer(text, reply_markup=user_menu_kb())


@router.message(Command("admin"))
async def mother_admin_cmd(message: Message, is_mother_admin: bool):
    if not is_mother_admin: return await message.answer("⛔ У вас нет доступа.")
    await message.answer("👑 <b>Панель управления платформой</b>", reply_markup=admin_menu_kb())


@router.callback_query(F.data == "mother:back")
async def mother_back(call: CallbackQuery, is_mother_admin: bool, state: FSMContext):
    await state.clear()
    if is_mother_admin:
        await call.message.edit_text("👑 <b>Панель управления платформой</b>", reply_markup=admin_menu_kb())
    else:
        await call.message.edit_text("👋 <b>Главное меню</b>", reply_markup=user_menu_kb())
    await call.answer()


def get_cancel_kb(back_data="mother:back"):
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Отмена", callback_data=back_data)
    return kb.as_markup()


@router.callback_query(F.data.startswith("mother:cancel"))
async def mother_cancel(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    await state.clear()
    await mother_back(call, is_mother_admin, state)


# --- ПОДКЛЮЧЕНИЕ И УПРАВЛЕНИЕ ---
@router.callback_query(F.data == "mother:add_bot")
async def add_bot_start(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("Пришли токен бота из @BotFather.\nФормат: `123456:AAH...`",
                                 reply_markup=get_cancel_kb())
    await state.set_state(MotherStates.waiting_token)
    await call.answer()


@router.message(MotherStates.waiting_token)
async def add_bot_token(message: Message, state: FSMContext):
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
        if existing: return await message.answer("Этот бот уже подключён.")

        child = ChildBot(token=token, bot_id=me.id, username=me.username, title=me.full_name, is_active=True)
        session.add(child)
        await session.commit()
        await session.refresh(child)

        session.add(BotAdmin(bot_id=child.id, user_id=message.from_user.id, is_main=True))
        await session.commit()

        await bot_manager.add_bot(token, me.id)
        if WEBHOOK_BASE_URL:
            await bot_manager.bots[me.id].set_webhook(f"{WEBHOOK_BASE_URL}/webhook/{me.id}", drop_pending_updates=True)

        await message.answer(f"✅ Бот @{me.username} подключён!\nЗайди в него и напиши `/admin` для настройки.")
    await state.clear()


@router.callback_query(F.data == "mother:my_bots")
async def my_bots(call: CallbackQuery):
    async with async_session() as session:
        bots = (await session.execute(
            select(ChildBot).join(BotAdmin).where(BotAdmin.user_id == call.from_user.id, BotAdmin.is_main == True)
        )).scalars().all()
    if not bots: return await call.message.edit_text("У вас пока нет подключенных ботов.", reply_markup=user_menu_kb())

    kb = InlineKeyboardBuilder()
    text = "📋 <b>Ваши боты:</b>\n\n"
    for c in bots:
        status = "✅" if c.is_active else "❌"
        text += f"{status} @{c.username}\n"
        kb.button(text=f"⚙️ {c.username}", callback_data=f"mother:manage:{c.id}")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(2, 1)
    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "mother:all_bots")
async def all_bots(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    async with async_session() as session:
        children = (await session.execute(select(ChildBot))).scalars().all()
    if not children: return await call.message.edit_text("Нет ботов на платформе.", reply_markup=admin_menu_kb())

    kb = InlineKeyboardBuilder()
    text = "📋 <b>Все боты платформы:</b>\n\n"
    for c in children:
        status = "✅" if c.is_active else "❌"
        text += f"{status} @{c.username}\n"
        kb.button(text=f"⚙️ {c.username}", callback_data=f"mother:manage:{c.id}")
    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(2, 1)
    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:manage:"))
async def manage_bot(call: CallbackQuery, is_mother_admin: bool):
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        is_owner = (await session.execute(
            select(BotAdmin).where(BotAdmin.bot_id == bot_db_id, BotAdmin.user_id == call.from_user.id,
                                   BotAdmin.is_main == True))).scalar_one_or_none()

    if not is_mother_admin and not is_owner: return await call.answer("У вас нет доступа к этому боту.",
                                                                      show_alert=True)

    kb = InlineKeyboardBuilder()
    if is_mother_admin:
        if child.is_active:
            kb.button(text="🛑 Отключить", callback_data=f"mother:off:{child.id}")
        else:
            kb.button(text="▶️ Включить", callback_data=f"mother:on:{child.id}")

        ad_btn = "📢 Вкл. рекламу" if child.ad_disabled else "📢 Откл. рекламу"
        kb.button(text=ad_btn, callback_data=f"mother:toggle_ad:{child.id}")

        auto_btn = "🔒 Запретить авто-статус" if child.can_buy_auto_status else "🔓 Разрешить авто-статус"
        kb.button(text=auto_btn, callback_data=f"mother:toggle_auto:{child.id}")

    kb.button(text="🗑 Удалить", callback_data=f"mother:del:{child.id}")
    back_data = "mother:all_bots" if is_mother_admin else "mother:my_bots"
    kb.button(text="⬅️ Назад", callback_data=back_data)
    kb.adjust(2, 2, 1)

    ad_status = "Отключена 💳" if child.ad_disabled else "Включена 📢"
    auto_status = "Включен 🤖" if child.auto_status_enabled else "Отключен"
    await call.message.edit_text(f"Бот: @{child.username}\nРеклама: {ad_status}\nАвто-статус: {auto_status}",
                                 reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:toggle_auto:"))
async def toggle_auto(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        child.can_buy_auto_status = not child.can_buy_auto_status
        await session.commit()
    await call.answer("Разрешение изменено", show_alert=True)
    await manage_bot(call, is_mother_admin)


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
    bot_db_id = int(call.data.split(":")[2])
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == bot_db_id))).scalar_one()
        is_owner = (await session.execute(
            select(BotAdmin).where(BotAdmin.bot_id == bot_db_id, BotAdmin.user_id == call.from_user.id,
                                   BotAdmin.is_main == True))).scalar_one_or_none()
        if not is_mother_admin and not is_owner: return await call.answer("Нет прав", show_alert=True)

        await bot_manager.remove_bot(child.bot_id)
        await session.execute(delete(BotAdmin).where(BotAdmin.bot_id == bot_db_id))
        await session.execute(delete(ChildBot).where(ChildBot.id == bot_db_id))
        await session.commit()
    await call.answer("Удален", show_alert=True)
    if is_mother_admin:
        await all_bots(call, is_mother_admin)
    else:
        await my_bots(call)


# --- ИНВОЙСЫ ---
async def send_ad_invoice(bot: Bot, chat_id: int, child_id: int, user_id: int):
    cfg = await get_config()
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one_or_none()
    if not child or child.ad_disabled: return await bot.send_message(chat_id, "Реклама уже отключена.")
    await bot.send_invoice(chat_id=chat_id, title=f"Отключение рекламы @{child.username}",
                           description="Реклама больше не будет показываться.", payload=f"disable_ad:{child_id}",
                           provider_token="", currency="XTR",
                           prices=[LabeledPrice(label="Отключение", amount=cfg.ad_price_stars)])


async def send_auto_invoice(bot: Bot, chat_id: int, child_id: int, user_id: int):
    cfg = await get_config()
    async with async_session() as session:
        child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one_or_none()
    if not child or child.auto_status_enabled: return await bot.send_message(chat_id, "Авто-статус уже включен.")
    await bot.send_invoice(chat_id=chat_id, title=f"Авто-статус @{child.username}",
                           description="Роли будут освобождаться при выходе игроков.",
                           payload=f"enable_auto:{child_id}", provider_token="", currency="XTR",
                           prices=[LabeledPrice(label="Авто-статус", amount=cfg.auto_status_price_stars)])


# --- РЕКЛАМА ---
@router.callback_query(F.data == "mother:ads")
async def ads_menu(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав", show_alert=True)
    cfg = await get_config()
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ Текст", callback_data="mother:ads_text")
    kb.button(text="💰 Цена рекламы", callback_data="mother:ads_price")
    kb.button(text="🤖 Цена авто-статуса", callback_data="mother:ads_price_auto")

    def btn(name, key, val): kb.button(text=f"{'✅' if val else '❌'} {name}", callback_data=f"mother:ads_toggle:{key}")

    btn("Показ в /start", "start", cfg.ad_show_start)
    btn("Показ после анкеты", "survey", cfg.ad_show_survey)
    btn("Показ при принятии", "accept", cfg.ad_show_accept)

    kb.button(text="⬅️ Назад", callback_data="mother:back")
    kb.adjust(2, 1, 2, 1)
    await call.message.edit_text(
        f"📢 <b>Реклама и Цены</b>\n\nТекст:\n{cfg.ad_text}\n\nРеклама: {cfg.ad_price_stars} ⭐\nАвто-статус: {cfg.auto_status_price_stars} ⭐",
        reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("mother:ads_toggle:"))
async def toggle_ad_point(call: CallbackQuery, is_mother_admin: bool):
    if not is_mother_admin: return await call.answer("Нет прав")
    point = call.data.split(":")[2]
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        if point == "start":
            cfg.ad_show_start = not cfg.ad_show_start
        elif point == "survey":
            cfg.ad_show_survey = not cfg.ad_show_survey
        elif point == "accept":
            cfg.ad_show_accept = not cfg.ad_show_accept
        await session.commit()
    await ads_menu(call, is_mother_admin)


@router.callback_query(F.data == "mother:ads_text")
async def ads_text(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.set_state(MotherStates.waiting_ad_text)
    await call.message.edit_text("Пришли текст рекламы:", reply_markup=get_cancel_kb("mother:ads"))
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
    await call.message.edit_text("Введи цену рекламы в Stars:", reply_markup=get_cancel_kb("mother:ads"))
    await call.answer()


@router.message(MotherStates.waiting_ad_price)
async def save_ad_price(message: Message, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin or not message.text.isdigit(): return
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        cfg.ad_price_stars = int(message.text)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Цена рекламы обновлена: {message.text} ⭐")


@router.callback_query(F.data == "mother:ads_price_auto")
async def ads_price_auto(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.set_state(MotherStates.waiting_auto_price)
    await call.message.edit_text("Введи цену авто-статуса в Stars:", reply_markup=get_cancel_kb("mother:ads"))
    await call.answer()


@router.message(MotherStates.waiting_auto_price)
async def save_auto_price(message: Message, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin or not message.text.isdigit(): return
    async with async_session() as session:
        cfg = (await session.execute(select(MotherConfig).where(MotherConfig.id == 1))).scalar_one()
        cfg.auto_status_price_stars = int(message.text)
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Цена авто-статуса обновлена: {message.text} ⭐")


# --- РАССЫЛКА ---
@router.callback_query(F.data == "mother:broadcast")
async def broadcast_start(call: CallbackQuery, state: FSMContext, is_mother_admin: bool):
    if not is_mother_admin: return
    await state.set_state(MotherStates.waiting_broadcast)
    await call.message.edit_text("Пришли текст для рассылки всем админам дочерних ботов:", reply_markup=get_cancel_kb())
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
    await message.answer("👑 <b>Панель управления платформой</b>", reply_markup=admin_menu_kb())


@router.callback_query()
async def fallback_mother_callback(call: CallbackQuery):
    await call.answer("⚠️ Эта кнопка устарела. Пожалуйста, отправь /start заново.", show_alert=True)