from aiogram import Router
from aiogram.types import CallbackQuery

router = Router()

@router.callback_query()
async def global_fallback_callback(call: CallbackQuery):
    await call.answer("⚠️ Эта кнопка устарела. Пожалуйста, отправь /start заново.", show_alert=True)