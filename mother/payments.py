"""
Платежи материнского бота (Telegram Stars).
Хендлеры buy_disable_ad / pre_checkout / successful_payment
уже есть в mother/handlers.py, поэтому здесь пусто.
Если решишь разнести — переноси сюда, не забудь поменять импорт в main.py.
"""
from aiogram import Router

router = Router()