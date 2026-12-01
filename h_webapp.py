"""📱 Модуль Telegram Mini App (Web App интерфейс Казино и Игр).

Предоставляет:
- Полноэкранный WebApp с Колесом Фортуны, Слотами, Минами, Крашем, Инвентарем и Терминалом Команд;
- Двустороннюю связь: отправку команд и действий из WebApp прямо в Telegram чат.
"""
from __future__ import annotations

import html
import os
import urllib.parse
from aiogram import Bot, F, Router
from aiogram.types import (CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message, Update, WebAppInfo)

import db
from core_ranks import require
from core_registry import Cmd
from utils import mention, money

router = Router(name="webapp")
S = 32  # Раздел 32: Инфо, справка и Mini App

# URL для Telegram WebApp (постоянный GitHub Pages хостинг с поддержкой HTTPS)
DEFAULT_WEBAPP_URL = os.getenv("WEBAPP_URL", "https://gaskimka-oss.github.io/MOXXI/").strip()


def _get_webapp_kb(url: str | None = None, is_group: bool = True, bot_username: str = "moxxichat_bot") -> InlineKeyboardMarkup:
    target_url = url or DEFAULT_WEBAPP_URL
    if not target_url.startswith("https://"):
        target_url = "https://gaskimka-oss.github.io/MOXXI/"

    # В группах Telegram Bot API запрещает inline web_app (BUTTON_TYPE_INVALID),
    # а ?startapp= без настроенного в BotFather Main App выдаёт BOT_INVALID.
    # ?start=webapp открывает ЛС с ботом, где сразу подаётся нативная WebApp-кнопка.
    if is_group:
        uname = (bot_username or "moxxichat_bot").lstrip("@")
        link = target_url if "t.me/" in target_url else f"https://t.me/{uname}?start=webapp"
        top_btn = InlineKeyboardButton(text="📱 🎮 ОТКРЫТЬ КАТАЛОГ ИГР В WEB APP", url=link)
    else:
        top_btn = InlineKeyboardButton(text="📱 🎮 ОТКРЫТЬ КАТАЛОГ ИГР В WEB APP", web_app=WebAppInfo(url=target_url))

    return InlineKeyboardMarkup(inline_keyboard=[
        [top_btn],
        [
            InlineKeyboardButton(text="🎰 Слоты 777", callback_data="jp:play_slots"),
            InlineKeyboardButton(text="💎 Джекпот чата", callback_data="jp:refresh:0"),
        ],
        [
            InlineKeyboardButton(text="🏢 Все бизнесы", callback_data="biz:page:1"),
            InlineKeyboardButton(text="🎁 Забрать бонус", callback_data="gram:daily_claim"),
        ]
    ])


@router.message(Cmd("апп", "app", "webapp", "miniapp", "mini app", "казик апп", "игры апп", "приложение", "мини апп", "хаб", "меню апп", section=S, rank=0,
                    usage="апп", desc="📱 Открыть интерактивный Telegram Mini App (Казино и Игры)"))
async def cmd_open_webapp(message: Message, bot: Bot, **kw):
    u = await db.get_user(message.from_user.id) or {}
    bal = int(u.get("balance", 1000) or 1000)
    uname = message.from_user.first_name or "Игрок"
    safe_name = urllib.parse.quote(uname)
    user_url = f"https://gaskimka-oss.github.io/MOXXI/?user={safe_name}&balance={bal}&platform=telegram&uid={message.from_user.id}"

    bot_uname = "moxxichat_bot"
    try:
        me = await bot.me()
        if getattr(me, "username", None):
            bot_uname = me.username
    except Exception:
        pass

    text = (
        "📱 ✨ <b>ИНТЕРАКТИВНЫЙ TELEGRAM MINI APP</b> ✨ 📱\n"
        "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
        "Добро пожаловать в визуальный игровой хаб Мокси!\n\n"
        "🎮 <b>Что доступно внутри приложения:</b>\n"
        "• 🎡 <b>Колесо Фортуны</b> — крутите пальцем с плавной физикой и выигрывайте джекпот!\n"
        "• 🎰 <b>Неоновые Слоты 777</b> — анимированные барабаны с виброоткликом;\n"
        "• 💣 <b>Игра «Мины»</b> — интерактивная сетка кристаллов и бомб;\n"
        "• 🚀 <b>Краш Ракета</b> — живой график роста множителя до x50.0;\n"
        "• 🎒 <b>Визуальный Инвентарь</b> — карточки оружия, брони и ресурсов;\n"
        "• ⌨️ <b>Терминал Команд</b> — быстрый запуск любых действий в чате в 1 клик!\n\n"
        "👇 <i>Нажмите кнопку ниже, чтобы запустить приложение:</i>"
    )
    is_grp = (message.chat.type != "private")
    await message.reply(text, reply_markup=_get_webapp_kb(user_url, is_group=is_grp, bot_username=bot_uname))


@router.message(F.web_app_data)
async def on_webapp_data_received(message: Message, bot: Bot, **kw):
    """Обрабатывает команды и действия, отправленные из WebApp."""
    if not getattr(message, "web_app_data", None) or not getattr(message.web_app_data, "data", None):
        return
    raw_data = message.web_app_data.data.strip()
    if not raw_data:
        return

    await message.reply(
        f"📱 <b>[Moxxi WebApp] Получено действие:</b> <code>{html.escape(raw_data)}</code>\n"
        f"⚡️ <i>Выполняю команду...</i>"
    )

    dp = kw.get("dispatcher") or getattr(bot, "_dp", None)
    if dp is not None:
        copy_msg = message.model_copy(update={"text": raw_data, "web_app_data": None}).as_(bot)
        await dp.feed_update(bot, Update(update_id=0, message=copy_msg))
