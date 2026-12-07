from aiogram import Router, F
from aiogram.types import PreCheckoutQuery, Message
from sqlalchemy import select
from database import async_session
from models import ChildBot

router = Router()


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

    elif payload.startswith("enable_auto:"):
        child_id = int(payload.split(":")[1])
        async with async_session() as session:
            child = (await session.execute(select(ChildBot).where(ChildBot.id == child_id))).scalar_one()
            child.auto_status_enabled = True
            await session.commit()
        await message.answer(
            "✅ Оплата прошла успешно! Авто-статус ролей включен в вашем боте.\n\nНе забудь добавить бота в чат и дать ему права администратора!")