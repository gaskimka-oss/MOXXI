"""
⚡️ МОДУЛЬ «ЧАСОВОЙ РЫНОК БАФФОВ И УСИЛИТЕЛЕЙ» (Hourly Buff Market)
Позволяет игрокам тратить граммы на мощные временные баффы:
• x к доходу с предприятий и бизнесов (x1.2, x1.5)
• x к выигрышам в казино и играх (x1.25, x1.5)
• x к фарму снежинок (x2.0)
• x к опыту XP за общение (x2.0)
• Налоговые каникулы и защита бизнеса

Ассортимент магазина автоматически обновляется каждый ровный час!
"""
from __future__ import annotations

import html
import random
import time
from typing import Any

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
from core_registry import Cmd
from utils import mention, mention_id, money

router = Router(name="buff_market")
S = 33  # Раздел: Монеты, бизнесы и игры

# Полный каталог всевозможных усилителей
BUFF_CATALOG: dict[str, dict[str, Any]] = {
    "biz_energy": {
        "id": "biz_energy",
        "name": "Энергетик для бизнеса",
        "emoji": "⚡️",
        "type": "biz_mult",
        "multiplier": 1.2,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 120_000,
        "desc": "Увеличивает доход со всех ваших бизнесов на +20% (x1.2)!"
    },
    "biz_turbo": {
        "id": "biz_turbo",
        "name": "Турбо-прибыль заводов",
        "emoji": "🏭",
        "type": "biz_mult",
        "multiplier": 1.5,
        "duration_sec": 3600,  # 1 час
        "dur_text": "1 час",
        "price": 350_000,
        "desc": "Сверхприбыль: +50% (x1.5) к доходу предприятий на 1 час!"
    },
    "biz_monopoly": {
        "id": "biz_monopoly",
        "name": "Золотой Олигарх",
        "emoji": "👑",
        "type": "biz_mult",
        "multiplier": 2.0,
        "duration_sec": 1800,  # 30 минут
        "dur_text": "30 минут",
        "price": 750_000,
        "desc": "Удвоение прибыли (x2.0) со всей империи на полчаса!"
    },
    "luck_horseshoe": {
        "id": "luck_horseshoe",
        "name": "Подкова Фортуны",
        "emoji": "🍀",
        "type": "game_mult",
        "multiplier": 1.25,
        "duration_sec": 3600,  # 1 час
        "dur_text": "1 час",
        "price": 200_000,
        "desc": "+25% (x1.25) к сумме выигрыша во всех играх и рулетках!"
    },
    "casino_joker": {
        "id": "casino_joker",
        "name": "Золотой Джокер",
        "emoji": "🃏",
        "type": "game_mult",
        "multiplier": 1.5,
        "duration_sec": 1800,  # 30 минут
        "dur_text": "30 минут",
        "price": 500_000,
        "desc": "+50% (x1.5) к сумме куша в казино и костях!"
    },
    "snow_magnet": {
        "id": "snow_magnet",
        "name": "Морозный Магнит",
        "emoji": "❄️",
        "type": "snow_mult",
        "multiplier": 2.0,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 150_000,
        "desc": "Удвоение выпадения ❄️ Снежинок в квестах, чате и играх!"
    },
    "xp_quantum": {
        "id": "xp_quantum",
        "name": "Квантовый Ускоритель XP",
        "emoji": "🚀",
        "type": "xp_mult",
        "multiplier": 2.0,
        "duration_sec": 10800,  # 3 часа
        "dur_text": "3 часа",
        "price": 90_000,
        "desc": "Двойной опыт (x2 XP) за общение и команды для быстрой прокачки уровня!"
    },
    "tax_holiday": {
        "id": "tax_holiday",
        "name": "Налоговые каникулы",
        "emoji": "💼",
        "type": "biz_mult",
        "multiplier": 1.3,
        "duration_sec": 14400,  # 4 часа
        "dur_text": "4 часа",
        "price": 280_000,
        "desc": "Оффшорный режим: +30% к прибыли со всех предприятий!"
    }
}


async def init_buffs_db() -> None:
    """Инициализация таблицы активных баффов игроков."""
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS user_active_buffs (
            user_id INTEGER NOT NULL,
            buff_id TEXT NOT NULL,
            buff_type TEXT NOT NULL,
            multiplier REAL NOT NULL,
            expires_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, buff_id)
        );
        """
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_buffs_exp ON user_active_buffs(user_id, expires_at);"
    )


init_buff_market = init_buffs_db


def get_current_hourly_buffs() -> list[dict[str, Any]]:
    """Детерминированно возвращает 3 случайных баффа для текущего часа."""
    current_hour_seed = int(time.time()) // 3600
    rng = random.Random(current_hour_seed)
    keys = list(BUFF_CATALOG.keys())
    chosen_keys = rng.sample(keys, min(3, len(keys)))
    return [BUFF_CATALOG[k] for k in chosen_keys]


async def get_user_buff_multiplier(user_id: int, buff_type: str) -> float:
    """Возвращает максимальный действующий множитель игрока для указанного типа баффа."""
    now_ts = int(time.time())
    try:
        await init_buffs_db()
        rows = await db.fetchall(
            "SELECT multiplier FROM user_active_buffs WHERE user_id=? AND buff_type=? AND expires_at > ?",
            (user_id, buff_type, now_ts)
        )
        if not rows:
            return 1.0
        return max(r["multiplier"] for r in rows)
    except Exception:
        return 1.0


async def get_user_active_buffs(user_id: int) -> list[dict[str, Any]]:
    """Возвращает список всех активных баффов игрока с оставшимся временем."""
    now_ts = int(time.time())
    try:
        await init_buffs_db()
        rows = await db.fetchall(
            "SELECT buff_id, multiplier, expires_at FROM user_active_buffs WHERE user_id=? AND expires_at > ? ORDER BY expires_at ASC",
            (user_id, now_ts)
        )
        res = []
        for r in rows:
            bid = r["buff_id"]
            meta = BUFF_CATALOG.get(bid, {})
            left_sec = max(0, r["expires_at"] - now_ts)
            hrs = left_sec // 3600
            mins = (left_sec % 3600) // 60
            secs = left_sec % 60
            if hrs > 0:
                t_str = f"{hrs} ч. {mins} мин."
            elif mins > 0:
                t_str = f"{mins} мин. {secs} сек."
            else:
                t_str = f"{secs} сек."

            res.append({
                "id": bid,
                "name": meta.get("name", bid),
                "emoji": meta.get("emoji", "⚡️"),
                "multiplier": r["multiplier"],
                "left_str": t_str
            })
        return res
    except Exception:
        return []


def _format_buff_market_card(uid: int, u_name: str, active_buffs: list[dict[str, Any]]) -> tuple[str, InlineKeyboardMarkup]:
    now = int(time.time())
    sec_into_hour = now % 3600
    left_sec = 3600 - sec_into_hour
    mins = left_sec // 60
    secs = left_sec % 60

    hourly_items = get_current_hourly_buffs()

    # Активные баффы
    if active_buffs:
        act_lines = []
        for b in active_buffs:
            act_lines.append(f"• {b['emoji']} <b>{b['name']}</b> (x{b['multiplier']}): осталось <b>{b['left_str']}</b>")
        active_block = "⚡️ <b>ВАШИ АКТИВНЫЕ УСИЛИТЕЛИ:</b>\n" + "\n".join(act_lines) + "\n\n"
    else:
        active_block = "⚡️ <b>ВАШИ АКТИВНЫЕ УСИЛИТЕЛИ:</b>\n<i>У вас пока нет активных баффов. Приобретите усиление ниже!</i>\n\n"

    # Витрина этого часа
    shop_lines = []
    kb_rows = []
    for item in hourly_items:
        shop_lines.append(
            f"{item['emoji']} <b>{item['name']}</b> (x{item['multiplier']})\n"
            f"├ 📖 <i>{item['desc']}</i>\n"
            f"├ ⏳ Длительность: <b>{item['dur_text']}</b>\n"
            f"└ 💰 Цена: <b>{item['price']:,} 🌑 Грамм</b>\n"
        )
        kb_rows.append([
            InlineKeyboardButton(
                text=f"{item['emoji']} Купить {item['name']} ({item['price']:,} 🌑)",
                callback_data=f"buy_buff:{item['id']}"
            )
        ])

    kb_rows.append([
        InlineKeyboardButton(text="🔄 Обновить витрину", callback_data="buff:refresh")
    ])

    text = (
        "🏪 ══ ⚡️ ══ 🧪 <b>ЧАСОВОЙ РЫНОК БАФФОВ И УСИЛИТЕЛЕЙ</b> 🧪 ══ ⚡️ ══ 🏪\n\n"
        f"👤 <b>Покупатель:</b> {mention_id(uid, u_name)}\n"
        f"⏳ <b>До смены витрины:</b> <b>{mins} мин. {secs:02d} сек.</b>\n"
        "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n\n"
        f"{active_block}"
        "🛒 <b>ВИТРИНА ТЕКУЩЕГО ЧАСА:</b>\n\n"
        + "\n".join(shop_lines) +
        "💡 <i>Баффы активируются моментально после покупки и приносят x-прибыль!</i>"
    )
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


@router.message(Cmd("баффы", "магазин баффов", "бусты", "усилители", "рынок баффов", "шоп баффов", section=S,
                    usage="баффы", desc="🏪 Часовой рынок баффов и усилителей (x к бизнесам и играм)"))
async def cmd_buff_market(message: Message, **kw):
    await init_buffs_db()
    uid = message.from_user.id
    uname = message.from_user.first_name or f"Игрок {uid}"
    active = await get_user_active_buffs(uid)
    text, kb = _format_buff_market_card(uid, uname, active)
    await message.reply(text, reply_markup=kb)


@router.message(Cmd("мои баффы", "активные баффы", section=S,
                    usage="мои баффы", desc="⚡️ Просмотр действующих усилителей игрока"))
async def cmd_my_buffs(message: Message, **kw):
    await init_buffs_db()
    uid = message.from_user.id
    active = await get_user_active_buffs(uid)
    if not active:
        return await message.reply(
            "⚡️ <b>У вас нет активных баффов!</b>\n\n"
            "Приобретите временные усилители x1.2 – x2.0 к бизнесам и победам в магазине: <code>баффы</code>"
        )
    lines = [f"• {b['emoji']} <b>{b['name']}</b> (x{b['multiplier']}) — осталось <b>{b['left_str']}</b>" for b in active]
    await message.reply("⚡️ <b>ВАШИ ДЕЙСТВУЮЩИЕ УСИЛИТЕЛИ:</b>\n\n" + "\n".join(lines) + "\n\n💡 <i>Купить новые баффы: <code>баффы</code></i>")


async def apply_buff(user_id: int, buff_id: str) -> bool:
    """Активирует или продлевает бафф для игрока."""
    if buff_id not in BUFF_CATALOG:
        return False
    item = BUFF_CATALOG[buff_id]
    await init_buffs_db()
    now_ts = int(time.time())
    existing = await db.fetchone(
        "SELECT expires_at FROM user_active_buffs WHERE user_id=? AND buff_id=?",
        (user_id, buff_id)
    )
    if existing and existing["expires_at"] > now_ts:
        new_exp = existing["expires_at"] + item["duration_sec"]
    else:
        new_exp = now_ts + item["duration_sec"]

    await db.execute(
        """
        INSERT INTO user_active_buffs (user_id, buff_id, buff_type, multiplier, expires_at)
        VALUES (?,?,?,?,?)
        ON CONFLICT(user_id, buff_id) DO UPDATE SET
            multiplier=excluded.multiplier,
            expires_at=excluded.expires_at
        """,
        (user_id, buff_id, item["type"], item["multiplier"], new_exp)
    )
    return True


@router.callback_query(F.data.startswith("buy_buff:"))
async def cb_buy_buff(call: CallbackQuery):
    await init_buffs_db()
    uid = call.from_user.id
    buff_id = call.data.split(":")[1]

    if buff_id not in BUFF_CATALOG:
        return await call.answer("❌ Бафф не найден!", show_alert=True)

    item = BUFF_CATALOG[buff_id]
    price = item["price"]

    # Проверка баланса
    bal = await db.get_coins(uid)
    if bal < price:
        return await call.answer(f"❌ Недостаточно грамм! Нужно: {price:,} 🌑, у вас: {bal:,} 🌑", show_alert=True)

    # Списываем граммы
    await db.add_coins(uid, -price, "buy_buff", buff_id)

    # Сохраняем и активируем бафф
    await apply_buff(uid, buff_id)

    await call.answer(f"🎉 Вы успешно активировали {item['emoji']} {item['name']} на {item['dur_text']}!", show_alert=True)

    # Обновляем сообщение карточки
    uname = call.from_user.first_name or f"Игрок {uid}"
    active = await get_user_active_buffs(uid)
    text, kb = _format_buff_market_card(uid, uname, active)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass


@router.callback_query(F.data == "buff:refresh")
async def cb_buff_refresh(call: CallbackQuery):
    await init_buffs_db()
    uid = call.from_user.id
    uname = call.from_user.first_name or f"Игрок {uid}"
    active = await get_user_active_buffs(uid)
    text, kb = _format_buff_market_card(uid, uname, active)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await call.answer("Витрина обновлена!")
