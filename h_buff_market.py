"""
⚡️ МОДУЛЬ «РЫНОК БУСТОВ И УСИЛИТЕЛЕЙ» (Hourly Buff Market)
Позволяет игрокам тратить граммы/монеты на мощные временные бусты:
• ⚡️ Бусты прибыли предприятий (x1.1, x1.2, x1.5, x2.0)
• 🎲 Бусты выигрышей в играх и казино (x1.1, x1.2, x1.5, x2.0)
• 🎯 Буст игрового опыта: от 1 до 10 XP за каждую игру вместо 1 XP!
• ❄️ Бусты фарма снежинок (x1.1, x1.5, x2.0)

Особенности:
1. Часы работы рынка: с 10:00 до 22:00 по МСК (ночью закрыт до 10:00).
2. Ограниченное количество каждого буста в час: от 1 до 10 шт. на лот.
3. Ротация каждый час со взвешенными шансами (топовые бусты x2.0 выпадают реже).
4. Персональная защита инлайн-кнопок по owner_id.
"""
from __future__ import annotations

import html
import random
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
from core_registry import Cmd
from utils import mention, mention_id, money

router = Router(name="buff_market")
S = 33  # Раздел: Монеты, бизнесы и игры

# Полный каталог бустов с весами выпадения (чем выше weight, тем чаще выпадает)
BUFF_POOL: list[dict[str, Any]] = [
    # ⚡️ Бизнес-бусты
    {
        "id": "biz_boost_11",
        "name": "Энергетик для бизнеса",
        "emoji": "⚡️",
        "type": "biz_mult",
        "multiplier": 1.1,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 60_000,
        "weight": 50,
        "desc": "+10% (x1.1) к доходу со всех ваших предприятий!"
    },
    {
        "id": "biz_boost_12",
        "name": "Турбо-прибыль бизнеса",
        "emoji": "⚡️",
        "type": "biz_mult",
        "multiplier": 1.2,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 140_000,
        "weight": 30,
        "desc": "+20% (x1.2) к доходу со всех ваших предприятий!"
    },
    {
        "id": "biz_boost_15",
        "name": "Корпоративный Буст",
        "emoji": "🏭",
        "type": "biz_mult",
        "multiplier": 1.5,
        "duration_sec": 3600,  # 1 час
        "dur_text": "1 час",
        "price": 350_000,
        "weight": 15,
        "desc": "Сверхприбыль: +50% (x1.5) к доходу со всех предприятий!"
    },
    {
        "id": "biz_boost_20",
        "name": "Золотой Олигарх",
        "emoji": "👑",
        "type": "biz_mult",
        "multiplier": 2.0,
        "duration_sec": 1800,  # 30 минут
        "dur_text": "30 минут",
        "price": 800_000,
        "weight": 5,
        "desc": "Удвоение прибыли (x2.0) со всей империи на полчаса!"
    },

    # 🎲 Игровые бусты на куш
    {
        "id": "game_luck_11",
        "name": "Подкова Удачи",
        "emoji": "🍀",
        "type": "game_mult",
        "multiplier": 1.1,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 80_000,
        "weight": 50,
        "desc": "+10% (x1.1) к сумме выигрыша во всех играх и казино!"
    },
    {
        "id": "game_luck_12",
        "name": "Фартовый Кубик",
        "emoji": "🎲",
        "type": "game_mult",
        "multiplier": 1.2,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 190_000,
        "weight": 30,
        "desc": "+20% (x1.2) к сумме куша во всех азартных играх!"
    },
    {
        "id": "game_luck_15",
        "name": "Золотой Джокер",
        "emoji": "🃏",
        "type": "game_mult",
        "multiplier": 1.5,
        "duration_sec": 3600,  # 1 час
        "dur_text": "1 час",
        "price": 450_000,
        "weight": 15,
        "desc": "+50% (x1.5) к сумме выигрыша в казино и костях!"
    },
    {
        "id": "game_luck_20",
        "name": "Алмазный Джекпот",
        "emoji": "💎",
        "type": "game_mult",
        "multiplier": 2.0,
        "duration_sec": 1800,  # 30 минут
        "dur_text": "30 минут",
        "price": 950_000,
        "weight": 5,
        "desc": "Удвоение куша (x2.0) в играх и рулетках на полчаса!"
    },

    # 🎯 Бусты опыта за игры (рандом 1..10 XP)
    {
        "id": "game_xp_amulet",
        "name": "Амулет Мастера Игр",
        "emoji": "🎯",
        "type": "game_xp",
        "multiplier": 1.0,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 120_000,
        "weight": 35,
        "desc": "За каждую игру даёт случайный опыт от 1 до 10 XP вместо обычного 1 XP!"
    },
    {
        "id": "game_xp_elixir",
        "name": "Эликсир Легенды XP",
        "emoji": "🧪",
        "type": "game_xp",
        "multiplier": 1.0,
        "duration_sec": 14400,  # 4 часа
        "dur_text": "4 часа",
        "price": 220_000,
        "weight": 15,
        "desc": "Усиленный амулет: от 1 до 10 XP за игру на целых 4 часа!"
    },

    # ❄️ Бусты на снежинки
    {
        "id": "snow_spark_11",
        "name": "Ледяная Искра",
        "emoji": "❄️",
        "type": "snow_mult",
        "multiplier": 1.1,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 70_000,
        "weight": 50,
        "desc": "+10% (x1.1) к выпадению ❄️ Снежинок во всех активностях!"
    },
    {
        "id": "snow_magnet_15",
        "name": "Морозный Магнит",
        "emoji": "❄️",
        "type": "snow_mult",
        "multiplier": 1.5,
        "duration_sec": 7200,  # 2 часа
        "dur_text": "2 часа",
        "price": 180_000,
        "weight": 35,
        "desc": "+50% (x1.5) к фарму ❄️ Снежинок в чате и играх!"
    },
    {
        "id": "snow_avalanche_20",
        "name": "Снежная Лавина",
        "emoji": "🌨",
        "type": "snow_mult",
        "multiplier": 2.0,
        "duration_sec": 3600,  # 1 час
        "dur_text": "1 час",
        "price": 400_000,
        "weight": 15,
        "desc": "Удвоение фарма ❄️ Снежинок (x2.0) на 1 час!"
    }
]

BUFF_BY_ID: dict[str, dict[str, Any]] = {b["id"]: b for b in BUFF_POOL}


async def init_buffs_db() -> None:
    """Инициализация таблиц активных баффов и складских запасов часа."""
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
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS hourly_buff_stock (
            hour_seed INTEGER NOT NULL,
            buff_id TEXT NOT NULL,
            stock_left INTEGER NOT NULL,
            max_stock INTEGER NOT NULL,
            PRIMARY KEY (hour_seed, buff_id)
        );
        """
    )


init_buff_market = init_buffs_db


def is_market_open() -> bool:
    """Проверяет, открыт ли рынок бустов (с 10:00 до 22:00 по МСК)."""
    msk_now = datetime.now(timezone(timedelta(hours=3)))
    return 10 <= msk_now.hour < 22


def get_current_hourly_lots() -> list[dict[str, Any]]:
    """Детерминированно выбирает 3 разных лота на текущий час с учётом весов вероятностей."""
    current_hour_seed = int(time.time()) // 3600
    rng = random.Random(current_hour_seed)

    # Разделяем по типам, чтобы в одном часе был ассортимент: бизнес, игры, снежинки/XP
    groups = {
        "biz": [b for b in BUFF_POOL if b["type"] == "biz_mult"],
        "game": [b for b in BUFF_POOL if b["type"] in ("game_mult", "game_xp")],
        "snow": [b for b in BUFF_POOL if b["type"] == "snow_mult"]
    }

    chosen = []
    for g_key in ("biz", "game", "snow"):
        g_list = groups[g_key]
        weights = [b["weight"] for b in g_list]
        pick = rng.choices(g_list, weights=weights, k=1)[0]
        chosen.append(pick)

    return chosen


async def get_lot_stock(hour_seed: int, buff_id: str) -> tuple[int, int]:
    """Возвращает (остаток, максимум) для конкретного лота текущего часа."""
    await init_buffs_db()
    row = await db.fetchone(
        "SELECT stock_left, max_stock FROM hourly_buff_stock WHERE hour_seed=? AND buff_id=?",
        (hour_seed, buff_id)
    )
    if row:
        return int(row["stock_left"]), int(row["max_stock"])

    # Если ещё не создан — генерируем случайный лимит от 1 до 10 штук
    rng = random.Random(hour_seed * 10007 + hash(buff_id))
    initial_stock = rng.randint(1, 10)
    await db.execute(
        "INSERT INTO hourly_buff_stock (hour_seed, buff_id, stock_left, max_stock) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(hour_seed, buff_id) DO NOTHING",
        (hour_seed, buff_id, initial_stock, initial_stock)
    )
    return initial_stock, initial_stock


async def decrement_lot_stock(hour_seed: int, buff_id: str) -> bool:
    """Уменьшает количество доступного товара на 1 шт."""
    stock_left, _ = await get_lot_stock(hour_seed, buff_id)
    if stock_left <= 0:
        return False
    await db.execute(
        "UPDATE hourly_buff_stock SET stock_left = MAX(0, stock_left - 1) WHERE hour_seed=? AND buff_id=?",
        (hour_seed, buff_id)
    )
    return True


async def get_user_buff_multiplier(user_id: int, buff_type: str) -> float:
    """Возвращает максимальный действующий множитель игрока для указанного типа буста."""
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
    """Возвращает список всех активных бустов игрока с таймером окончания."""
    now_ts = int(time.time())
    try:
        await init_buffs_db()
        rows = await db.fetchall(
            "SELECT buff_id, buff_type, multiplier, expires_at FROM user_active_buffs WHERE user_id=? AND expires_at > ? ORDER BY expires_at ASC",
            (user_id, now_ts)
        )
        res = []
        for r in rows:
            bid = r["buff_id"]
            meta = BUFF_BY_ID.get(bid, {})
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

            is_xp = r["buff_type"] == "game_xp"
            tag = "рандом 1-10 XP" if is_xp else f"x{r['multiplier']}"

            res.append({
                "id": bid,
                "name": meta.get("name", bid),
                "emoji": meta.get("emoji", "⚡️"),
                "tag": tag,
                "multiplier": r["multiplier"],
                "left_str": t_str
            })
        return res
    except Exception:
        return []


async def _format_buff_market_card(uid: int, u_name: str, active_buffs: list[dict[str, Any]]) -> tuple[str, InlineKeyboardMarkup]:
    now = int(time.time())
    hour_seed = now // 3600
    sec_into_hour = now % 3600
    left_sec = 3600 - sec_into_hour
    mins = left_sec // 60
    secs = left_sec % 60

    open_market = is_market_open()
    hourly_items = get_current_hourly_lots()

    # Активные бусты игрока
    if active_buffs:
        act_lines = []
        for b in active_buffs:
            act_lines.append(f"• {b['emoji']} <b>{b['name']}</b> ({b['tag']}): осталось <b>{b['left_str']}</b>")
        active_block = "⚡️ <b>ВАШИ АКТИВНЫЕ БУСТЫ:</b>\n" + "\n".join(act_lines) + "\n\n"
    else:
        active_block = "⚡️ <b>ВАШИ АКТИВНЫЕ БУСТЫ:</b>\n<i>У вас пока нет активных бустов. Выберите усилитель ниже!</i>\n\n"

    # Витрина этого часа
    shop_lines = []
    kb_rows = []

    if open_market:
        for item in hourly_items:
            stock_left, max_stock = await get_lot_stock(hour_seed, item["id"])
            tag = "🎲 1-10 XP" if item["type"] == "game_xp" else f"x{item['multiplier']}"
            stock_text = f"📦 В наличии: <b>{stock_left}/{max_stock} шт.</b>" if stock_left > 0 else "❌ <b>Раскуплено! (0 шт.)</b>"
            
            shop_lines.append(
                f"{item['emoji']} <b>{item['name']}</b> ({tag})\n"
                f"├ 📖 <i>{item['desc']}</i>\n"
                f"├ ⏳ Длительность: <b>{item['dur_text']}</b>\n"
                f"├ {stock_text}\n"
                f"└ 💰 Цена: <b>{item['price']:,} 🌑 Грамм</b>\n".replace(",", " ")
            )

            btn_text = f"{item['emoji']} {item['name']} ({stock_left} шт.)" if stock_left > 0 else f"❌ {item['name']} (0 шт.)"
            kb_rows.append([
                InlineKeyboardButton(
                    text=btn_text,
                    callback_data=f"buff:info:{item['id']}:{uid}"
                )
            ])
    else:
        shop_lines.append(
            "🌙 <b>МАГАЗИН БУСТОВ ЗАКРЫТ НА НОЧЬ</b> 🌙\n"
            "⏰ <i>Часы работы рынка: с 10:00 до 22:00 по МСК.</i>\n"
            "🚪 <i>Витрина откроется ровно в 10:00 утра по МСК!</i>\n"
            "💡 <i>Действующие бусты продолжают работать в играх и бизнесах.</i>"
        )

    kb_rows.append([
        InlineKeyboardButton(text="🔄 Обновить витрину", callback_data=f"buff:refresh:{uid}")
    ])

    clock_status = f"🟢 Открыт (до смены: {mins}м {secs:02d}с)" if open_market else "🔴 Закрыт до 10:00 МСК"
    text = (
        "🏪 ══ ⚡️ ══ 🧪 <b>РЫНОК БУСТОВ И УСИЛИТЕЛЕЙ</b> 🧪 ══ ⚡️ ══ 🏪\n\n"
        f"👤 <b>Покупатель:</b> {mention_id(uid, u_name)}\n"
        f"⏰ <b>Статус рынка:</b> <b>{clock_status}</b>\n"
        "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n\n"
        f"{active_block}"
        "🛒 <b>ВИТРИНА ТЕКУЩЕГО ЧАСА:</b>\n\n"
        + "\n".join(shop_lines) + "\n"
        "💡 <i>Нажмите на буст, чтобы открыть его карточку и подтвердить покупку!</i>"
    )
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


def _format_single_buff_card(item: dict[str, Any], stock_left: int, max_stock: int, uid: int) -> tuple[str, InlineKeyboardMarkup]:
    """Карточка отдельного буста перед покупкой."""
    tag = "🎲 Случайный опыт (1-10 XP за игру)" if item["type"] == "game_xp" else f"Множитель x{item['multiplier']}"
    stock_text = f"<b>{stock_left} из {max_stock} шт.</b>" if stock_left > 0 else "<b>0 шт. (Раскуплено)</b>"

    text = (
        f"{item['emoji']} <b>БУСТ: {item['name'].upper()}</b>\n\n"
        f"⚡️ <b>Эффект:</b> <code>{tag}</code>\n"
        f"📖 <b>Описание:</b> <i>{item['desc']}</i>\n"
        f"⏳ <b>Длительность действия:</b> <b>{item['dur_text']}</b>\n"
        f"📦 <b>Остаток в этом часе:</b> {stock_text}\n"
        f"💰 <b>Стоимость:</b> <b>{item['price']:,} 🌑 Грамм</b>\n\n"
        f"⏰ <i>Часы работы рынка: 10:00 – 22:00 по МСК</i>"
    ).replace(",", " ")

    rows = []
    if is_market_open() and stock_left > 0:
        rows.append([
            InlineKeyboardButton(text=f"⚡️ Купить за {item['price']:,} 🌑".replace(",", " "), callback_data=f"buff:buy:{item['id']}:{uid}")
        ])
    rows.append([
        InlineKeyboardButton(text="◀️ Назад на витрину", callback_data=f"buff:refresh:{uid}")
    ])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Cmd("бусты", "буст", "баффы", "рынок бустов", "магазин бустов", "шоп бустов", section=S,
                    usage="бусты", desc="🏪 Часовой рынок бустов (x к бизнесам, 1-10 XP в играх, снежинки)"))
async def cmd_buff_market(message: Message, **kw):
    await init_buffs_db()
    uid = message.from_user.id
    uname = message.from_user.first_name or f"Игрок {uid}"
    active = await get_user_active_buffs(uid)
    text, kb = await _format_buff_market_card(uid, uname, active)
    await message.reply(text, reply_markup=kb)


@router.message(Cmd("мои бусты", "мои баффы", "активные бусты", section=S,
                    usage="мои бусты", desc="⚡️ Просмотр действующих бустов игрока"))
async def cmd_my_buffs(message: Message, **kw):
    await init_buffs_db()
    uid = message.from_user.id
    active = await get_user_active_buffs(uid)
    if not active:
        return await message.reply(
            "⚡️ <b>У вас нет активных бустов!</b>\n\n"
            "Приобретите временные усилители (x1.1 – x2.0 к бизнесам, 1-10 XP в играх и снежинки) в магазине: <code>бусты</code>"
        )
    lines = [f"• {b['emoji']} <b>{b['name']}</b> ({b['tag']}) — осталось <b>{b['left_str']}</b>" for b in active]
    await message.reply("⚡️ <b>ВАШИ ДЕЙСТВУЮЩИЕ БУСТЫ:</b>\n\n" + "\n".join(lines) + "\n\n💡 <i>Купить новые бусты: <code>бусты</code></i>")


async def apply_buff(user_id: int, buff_id: str) -> bool:
    """Активирует или продлевает буст для игрока."""
    if buff_id not in BUFF_BY_ID:
        return False
    item = BUFF_BY_ID[buff_id]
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


@router.callback_query(F.data.startswith("buff:"))
async def cb_buff_router(call: CallbackQuery):
    await init_buffs_db()
    parts = call.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    # Проверка владельца меню
    owner_id = int(parts[-1]) if len(parts) >= 3 and parts[-1].isdigit() else None
    if owner_id and call.from_user.id != owner_id:
        return await call.answer("⛔️ Это не ваше меню бустов! Откройте своё командой «бусты».", show_alert=True)

    uid = call.from_user.id
    uname = call.from_user.first_name or f"Игрок {uid}"
    now = int(time.time())
    hour_seed = now // 3600

    if action == "refresh":
        active = await get_user_active_buffs(uid)
        text, kb = await _format_buff_market_card(uid, uname, active)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return await call.answer("🔄 Витрина обновлена")

    if action == "info":
        buff_id = parts[2] if len(parts) > 2 else ""
        if buff_id not in BUFF_BY_ID:
            return await call.answer("❌ Буст не найден!", show_alert=True)
        item = BUFF_BY_ID[buff_id]
        stock_left, max_stock = await get_lot_stock(hour_seed, buff_id)
        text, kb = _format_single_buff_card(item, stock_left, max_stock, uid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return await call.answer()

    if action == "buy":
        buff_id = parts[2] if len(parts) > 2 else ""
        if not is_market_open():
            return await call.answer("🌙 Рынок бустов закрыт на ночь! Откроется в 10:00 утра по МСК.", show_alert=True)

        if buff_id not in BUFF_BY_ID:
            return await call.answer("❌ Буст не найден!", show_alert=True)

        item = BUFF_BY_ID[buff_id]
        stock_left, max_stock = await get_lot_stock(hour_seed, buff_id)
        if stock_left <= 0:
            return await call.answer("❌ Этот буст уже раскупили в текущем часе! Ждите следующего часа.", show_alert=True)

        bal = await db.get_balance(uid)
        if bal < item["price"]:
            return await call.answer(
                f"❌ Недостаточно грамм!\nНужно: {item['price']:,} 🌑\nУ вас: {bal:,} 🌑".replace(",", " "),
                show_alert=True
            )

        # Списываем баланс и забираем 1 шт. из стока
        ok_stock = await decrement_lot_stock(hour_seed, buff_id)
        if not ok_stock:
            return await call.answer("❌ Буст только что раскупили! Попробуйте другой.", show_alert=True)

        await db.add_balance(uid, -item["price"], "buy_buff", buff_id)
        await apply_buff(uid, buff_id)

        eff_note = "🎲 1-10 XP за игру" if item["type"] == "game_xp" else f"x{item['multiplier']}"
        await call.answer(
            f"🎉 Успешно куплен буст: {item['name']} ({eff_note})!\nДлительность: {item['dur_text']}",
            show_alert=True
        )

        active = await get_user_active_buffs(uid)
        text, kb = await _format_buff_market_card(uid, uname, active)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return
