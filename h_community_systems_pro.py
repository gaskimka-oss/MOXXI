"""🎮 MOXXI COMMUNITY & USER SYSTEMS PRO 2026-2027
24 уникальные интерактивные системы для участников:
17. Денежные Чеки (вирусная раздача монет в чате)
18. Биржа Акций MOXXI 2026-2027 (TON, GRAM, MOXXI, BTC, APPL)
19. Аукцион редких предметов чата
20. Карма и Репутация участников (+реп / -реп)
21. Сейф чата с PIN-кодом и подсказками "Быки и коровы"
22. Морской Бой 5х5 между игроками
23. Игра в Слова / Города на последнюю букву с банком
24. Новогодняя Викторина / Квиз 2026-2027
25. Сапёр (Minesweeper) с возрастающим множителем выигрыша
26. Личные Заметки и Закладки
27. Умные Напоминания (Будильник чата)
28. Кастомное Био и Визитка Профиля
29. Коллекционные Карточки MOXXI (30 персонажей 5 редкостей)
30. Крафт и Мастерская талисманов и бустеров
31. Колесо Фортуны (Lucky Wheel)
32. Тайный Друг / Анонимные Подарки к Новому Году 2026-2027
33. Семейное Дерево и Родословная
34. Контракты Наемников (Ежедневные квесты)
35. Снежная Лотерея 2026-2027 с прогрессивным джекпотом
36. Инвестиционный Стейкинг (депозиты под сложный процент)
37. Интерактивные Опросы и Голосования
38. Тепловая Карта Активности беседы
39. Погода и Праздничный Гороскоп 2026-2027
40. Новогодние Ваучеры и Промокоды 2026-2027
"""
from __future__ import annotations

import asyncio
import html
import math
import random
import re
import string
import time
from datetime import datetime, timezone
from typing import Optional

from aiogram import Bot, F, Router
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import config
import db

router = Router(name="community_systems_pro")

# ═══════════════════════════════════════════════════════════════════════════
# 17. ДЕНЕЖНЫЕ ЧЕКИ (чек [сумма] [активаций], обналичить [код])
# ═══════════════════════════════════════════════════════════════════════════
def generate_check_code() -> str:
    return "CHK-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))

@router.message(F.text.regexp(r"^(?:/check|!чек|чек)(?:\s+(\d+))(?:\s+(\d+))?$", flags=re.I))
async def cmd_create_check(m: Message):
    uid = m.from_user.id
    match = re.match(r"^(?:/check|!чек|чек)\s+(\d+)(?:\s+(\d+))?$", m.text or "", re.I)
    if not match:
        return await m.reply("Пример: `чек 50000 5` (сумма 50k на 5 человек)")
    
    total_amount = int(match.group(1))
    activations = int(match.group(2)) if match.group(2) else 1
    activations = max(1, min(100, activations))

    if total_amount < activations * 100:
        return await m.reply(f"❌ Минимальная сумма на одну активацию — 100 🪙! Минимум для этого чека: `{activations * 100:,} 🪙`")
    
    u_bal = await db.get_balance(uid)
    if u_bal < total_amount:
        return await m.reply(f"❌ Недостаточно монет на балансе! Ваш баланс: `{u_bal:,} 🪙`")
    
    await db.add_balance(uid, -total_amount, "create_check")
    per_act = total_amount // activations
    code = generate_check_code()
    now = int(time.time())

    await db.execute(
        """INSERT INTO moxxi_checks (check_code, creator_id, chat_id, amount_total, activations_total, activations_left, amount_per_activation, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (code, uid, m.chat.id, total_amount, activations, activations, per_act, now)
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"💸 Забрать {per_act:,} 🪙", callback_data=f"claim_chk:{code}")
    ]])

    await m.answer(
        f"💳 **ДЕНЕЖНЫЙ ЧЕК MOXXI 2026-2027**\n"
        f"────────────────────────\n"
        f"👤 Создатель: {m.from_user.mention_html()}\n"
        f"💰 Банк чека: `{total_amount:,} 🪙`\n"
        f"👥 Активаций: `{activations}` (по `{per_act:,} 🪙`)\n"
        f"🔑 Код: `{code}`\n"
        f"────────────────────────\n"
        f"👇 Нажмите кнопку ниже или напишите `обналичить {code}`!",
        reply_markup=kb
    )


@router.callback_query(F.data.startswith("claim_chk:"))
async def cb_claim_check(cq: CallbackQuery):
    code = cq.data.split(":", 1)[1]
    uid = cq.from_user.id
    row = await db.fetchone("SELECT * FROM moxxi_checks WHERE check_code = ?", (code,))
    if not row or row["activations_left"] <= 0 or not row["is_active"]:
        return await cq.answer("❌ Чек уже полностью обналичен или аннулирован!", show_alert=True)
    
    act_row = await db.fetchone("SELECT * FROM moxxi_check_activations WHERE check_code = ? AND user_id = ?", (code, uid))
    if act_row:
        return await cq.answer("⚠️ Вы уже забирали монеты из этого чека!", show_alert=True)
    
    amount = row["amount_per_activation"]
    left = row["activations_left"] - 1
    now = int(time.time())

    await db.add_balance(uid, amount, "claim_check")
    await db.execute("INSERT INTO moxxi_check_activations (check_code, user_id, amount, activated_at) VALUES (?, ?, ?, ?)",
                     (code, uid, amount, now))
    await db.execute("UPDATE moxxi_checks SET activations_left = ?, is_active = ? WHERE check_code = ?",
                     (left, 1 if left > 0 else 0, code))
    
    await cq.answer(f"🎉 Вы успешно получили +{amount:,} 🪙!", show_alert=True)


@router.message(F.text.regexp(r"^(?:/cashout|!обналичить|обналичить)(?:\s+(.+))?$", flags=re.I))
async def cmd_cashout_check(m: Message):
    parts = (m.text or "").split()
    if len(parts) < 2:
        return await m.reply("Укажите код чека! Пример: `обналичить CHK-ABC123`")
    code = parts[1].strip().upper()
    row = await db.fetchone("SELECT * FROM moxxi_checks WHERE check_code = ?", (code,))
    if not row or row["activations_left"] <= 0:
        return await m.reply("❌ Чек не найден или уже исчерпан!")
    uid = m.from_user.id
    if await db.fetchone("SELECT * FROM moxxi_check_activations WHERE check_code = ? AND user_id = ?", (code, uid)):
        return await m.reply("⚠️ Вы уже активировали данный чек!")
    
    amount = row["amount_per_activation"]
    left = row["activations_left"] - 1
    now = int(time.time())
    await db.add_balance(uid, amount, "claim_check")
    await db.execute("INSERT INTO moxxi_check_activations (check_code, user_id, amount, activated_at) VALUES (?, ?, ?, ?)",
                     (code, uid, amount, now))
    await db.execute("UPDATE moxxi_checks SET activations_left = ?, is_active = ? WHERE check_code = ?",
                     (left, 1 if left > 0 else 0, code))
    await m.reply(f"🎉 **Чек обналичен!** Вам начислено `+{amount:,} 🪙`. Осталось активаций: `{left}`.")


# ═══════════════════════════════════════════════════════════════════════════
# 18. БИРЖА АКЦИЙ MOXXI 2026-2027 (акции, купить_акцию, продать_акцию)
# ═══════════════════════════════════════════════════════════════════════════
STOCKS_BASE = {
    "TON": {"name": "💎 Toncoin", "base": 5000, "vol": 0.15},
    "GRAM": {"name": "⚡ Gram Token", "base": 25000, "vol": 0.20},
    "MOXXI": {"name": "👑 MOXXI Global", "base": 100000, "vol": 0.25},
    "BTC": {"name": "🪙 Bitcoin Core", "base": 850000, "vol": 0.10},
    "APPL": {"name": "🍏 Apple Inc.", "base": 42000, "vol": 0.08},
}

def get_stock_price(ticker: str) -> int:
    cfg = STOCKS_BASE.get(ticker)
    if not cfg: return 1000
    # Плавная синусоида + шум по текущему времени
    t_hour = time.time() / 3600.0
    shift = math.sin(t_hour + (len(ticker) * 1.7)) * cfg["vol"]
    noise = (math.cos(t_hour * 2.3 + len(ticker)) * 0.5) * (cfg["vol"] * 0.5)
    mult = max(0.4, 1.0 + shift + noise)
    return int(cfg["base"] * mult)

@router.message(F.text.regexp(r"^(?:/stocks|!акции|акции|биржа)$", flags=re.I))
async def cmd_stocks(m: Message):
    uid = m.from_user.id
    lines = [
        "📈 **ФОНДОВАЯ БИРЖА MOXXI 2026-2027** ❄️",
        "────────────────────────"
    ]
    u_holdings = {r["ticker"]: r["shares"] for r in await db.fetchall("SELECT ticker, shares FROM user_stocks WHERE user_id = ?", (uid,))}
    
    for ticker, info in STOCKS_BASE.items():
        price = get_stock_price(ticker)
        diff_pct = int(((price - info["base"]) / info["base"]) * 100)
        arrow = "🟢 ▲" if diff_pct >= 0 else "🔴 ▼"
        user_qty = u_holdings.get(ticker, 0)
        user_info = f" | У вас: `{user_qty}` шт." if user_qty > 0 else ""
        lines.append(f"`{ticker}` {info['name']}: `{price:,} 🪙` ({arrow} {diff_pct:+d}%){user_info}")

    lines.append("────────────────────────")
    lines.append("💡 *Купить:* `купить_акцию TON 5` • *Продать:* `продать_акцию TON 5`")
    await m.reply("\n".join(lines))


@router.message(F.text.regexp(r"^(?:/buy_stock|!купить_акцию|купить_акцию)\s+([A-Za-z]+)\s+(\d+)$", flags=re.I))
async def cmd_buy_stock(m: Message):
    match = re.match(r"^(?:/buy_stock|!купить_акцию|купить_акцию)\s+([A-Za-z]+)\s+(\d+)$", m.text or "", re.I)
    if not match: return
    ticker = match.group(1).upper()
    qty = max(1, int(match.group(2)))
    if ticker not in STOCKS_BASE:
        return await m.reply(f"❌ Тикер `{ticker}` не найден на бирже! Доступные: {', '.join(STOCKS_BASE.keys())}")
    
    price = get_stock_price(ticker)
    total_cost = price * qty
    uid = m.from_user.id
    bal = await db.get_balance(uid)
    if bal < total_cost:
        return await m.reply(f"❌ Недостаточно средств! Требуется: `{total_cost:,} 🪙`, у вас: `{bal:,} 🪙`")
    
    await db.add_balance(uid, -total_cost, "buy_stocks")
    await db.execute(
        """INSERT INTO user_stocks (user_id, ticker, shares, avg_buy_price) VALUES (?, ?, ?, ?)
           ON CONFLICT(user_id, ticker) DO UPDATE SET shares = shares + ?""",
        (uid, ticker, qty, price, qty)
    )
    await m.reply(f"✅ **Покупка успешна!** Вы приобрели `{qty}` акций **{ticker}** за `{total_cost:,} 🪙`.")


@router.message(F.text.regexp(r"^(?:/sell_stock|!продать_акцию|продать_акцию)\s+([A-Za-z]+)\s+(\d+)$", flags=re.I))
async def cmd_sell_stock(m: Message):
    match = re.match(r"^(?:/sell_stock|!продать_акцию|продать_акцию)\s+([A-Za-z]+)\s+(\d+)$", m.text or "", re.I)
    if not match: return
    ticker = match.group(1).upper()
    qty = max(1, int(match.group(2)))
    uid = m.from_user.id
    
    row = await db.fetchone("SELECT shares FROM user_stocks WHERE user_id = ? AND ticker = ?", (uid, ticker))
    if not row or row["shares"] < qty:
        have = row["shares"] if row else 0
        return await m.reply(f"❌ У вас недостаточно акций {ticker}! В наличии: `{have}` шт.")
    
    price = get_stock_price(ticker)
    total_gain = price * qty
    new_shares = row["shares"] - qty

    if new_shares > 0:
        await db.execute("UPDATE user_stocks SET shares = ? WHERE user_id = ? AND ticker = ?", (new_shares, uid, ticker))
    else:
        await db.execute("DELETE FROM user_stocks WHERE user_id = ? AND ticker = ?", (uid, ticker))
    
    await db.add_balance(uid, total_gain, "sell_stocks")
    await m.reply(f"💰 **Продажа завершена!** Вы продали `{qty}` акций **{ticker}** и получили `+{total_gain:,} 🪙`.")


# ═══════════════════════════════════════════════════════════════════════════
# 19. АУКЦИОНЫ РЕДКИХ ПРЕДМЕТОВ (аукцион, создать_лот, ставка)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/auction|!аукцион|аукцион)$", flags=re.I))
async def cmd_auction_list(m: Message):
    now = int(time.time())
    rows = await db.fetchall("SELECT * FROM moxxi_auctions WHERE is_closed = 0 AND end_time > ? ORDER BY lot_id DESC LIMIT 5", (now,))
    if not rows:
        return await m.reply("🏛️ **АУКЦИОННЫЙ ДОМ MOXXI**\n\nСейчас нет активных лотов!\nСоздайте свой: `создать_лот Ледяной Клинок 2026-2027 50000`")
    
    lines = ["🏛️ **АКТИВНЫЕ ЛОТЫ АУКЦИОНА:**\n"]
    for r in rows:
        t_left = max(0, r["end_time"] - now)
        mins, secs = divmod(t_left, 60)
        leader = f"Лидер: `{r['leader_id']}`" if r["leader_id"] else "Ставок нет"
        lines.append(
            f"📦 **Лот #{r['lot_id']}: «{r['item_name']}»**\n"
            f"💰 Текущая ставка: `{r['current_bid']:,} 🪙` ({leader})\n"
            f"⏳ До окончания: `{mins}м {secs}с`\n"
            f"👉 Сделать ставку: `ставка {r['lot_id']} {r['current_bid'] + 10000}`\n"
        )
    await m.reply("\n".join(lines))


@router.message(F.text.regexp(r"^(?:/new_lot|!создать_лот|создать_лот)\s+(.+)\s+(\d+)$", flags=re.I))
async def cmd_create_lot(m: Message):
    match = re.match(r"^(?:/new_lot|!создать_лот|создать_лот)\s+(.+)\s+(\d+)$", m.text or "", re.I)
    if not match: return
    item = match.group(1).strip()
    start_bid = max(1000, int(match.group(2)))
    uid = m.from_user.id
    end_t = int(time.time()) + 1800 # 30 минут

    await db.execute(
        "INSERT INTO moxxi_auctions (chat_id, seller_id, item_name, current_bid, end_time) VALUES (?, ?, ?, ?, ?)",
        (m.chat.id, uid, item, start_bid, end_t)
    )
    await m.reply(f"🎉 **Лот выставлен на аукцион!**\nПредмет: **«{html.escape(item)}»**\nСтартовая цена: `{start_bid:,} 🪙`\nДлительность: `30 минут`.")


@router.message(F.text.regexp(r"^(?:/bid|!ставка|ставка)\s+(\d+)\s+(\d+)$", flags=re.I))
async def cmd_bid_lot(m: Message):
    match = re.match(r"^(?:/bid|!ставка|ставка)\s+(\d+)\s+(\d+)$", m.text or "", re.I)
    if not match: return
    lot_id = int(match.group(1))
    bid_val = int(match.group(2))
    uid = m.from_user.id
    now = int(time.time())

    row = await db.fetchone("SELECT * FROM moxxi_auctions WHERE lot_id = ? AND is_closed = 0 AND end_time > ?", (lot_id, now))
    if not row:
        return await m.reply("❌ Лот не найден или аукцион уже завершен!")
    if bid_val <= row["current_bid"]:
        return await m.reply(f"❌ Ставка должна быть выше текущей (`{row['current_bid']:,} 🪙`)!")
    
    bal = await db.get_balance(uid)
    if bal < bid_val:
        return await m.reply(f"❌ Недостаточно монет для этой ставки! Ваш баланс: `{bal:,} 🪙`")
    
    # Возврат прошлой ставки лидеру
    if row["leader_id"] and row["leader_id"] != uid:
        await db.add_balance(row["leader_id"], row["current_bid"], "auction_refund")
    
    await db.add_balance(uid, -bid_val, "auction_bid")
    await db.execute("UPDATE moxxi_auctions SET current_bid = ?, leader_id = ? WHERE lot_id = ?", (bid_val, uid, lot_id))
    await m.reply(f"🔥 **Новая ставка принята!** {m.from_user.mention_html()} предложил `{bid_val:,} 🪙` за лот #{lot_id} («{row['item_name']}»)!")


# ═══════════════════════════════════════════════════════════════════════════
# 20. КАРМА И РЕПУТАЦИЯ (+реп / -реп, топ репутации)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(\+реп|-реп|\+rep|-rep)(?:\s+(.+))?$", flags=re.I))
async def cmd_reputation_change(m: Message):
    if not m.reply_to_message or not m.reply_to_message.from_user:
        return await m.reply("Ответьте на сообщение участника: `+реп` или `-реп`!")
    
    target = m.reply_to_message.from_user
    giver = m.from_user
    if target.id == giver.id:
        return await m.reply("❌ Нельзя менять репутацию самому себе!")
    if target.is_bot:
        return await m.reply("❌ Боты не имеют кармы!")
    
    now = int(time.time())
    hist = await db.fetchone("SELECT * FROM user_reputation_history WHERE giver_id = ? AND target_id = ?", (giver.id, target.id))
    if hist and (now - hist["ts"]) < 43200: # 12 часов кулдаун
        rem = (43200 - (now - hist["ts"])) // 60
        return await m.reply(f"⏳ Вы уже оценивали {target.mention_html()}! Повторить можно через `{rem}` мин.")
    
    is_plus = m.text.lower().startswith("+")
    delta = 1 if is_plus else -1
    
    await db.execute("UPDATE users SET rep = rep + ? WHERE user_id = ?", (delta, target.id))
    await db.execute(
        "INSERT OR REPLACE INTO user_reputation_history (giver_id, target_id, change, ts) VALUES (?, ?, ?, ?)",
        (giver.id, target.id, delta, now)
    )
    
    u_row = await db.fetchone("SELECT rep FROM users WHERE user_id = ?", (target.id,))
    total_rep = u_row["rep"] if u_row else delta
    sign = "📈 Повышена" if is_plus else "📉 Понижена"
    await m.reply(f"⭐ **Репутация участника {target.mention_html()} {sign}!** Текущий рейтинг: `{total_rep:+d}`")


@router.message(F.text.regexp(r"^(?:/top_rep|!топ_репутации|топ репутации)$", flags=re.I))
async def cmd_top_reputation(m: Message):
    rows = await db.fetchall("SELECT user_id, first_name, rep FROM users ORDER BY rep DESC LIMIT 10")
    if not rows:
        return await m.reply("Список репутации пока пуст.")
    lines = ["👑 **ТОП УВАЖАЕМЫХ УЧАСТНИКОВ ПО РЕПУТАЦИИ:**\n"]
    for i, r in enumerate(rows, 1):
        name = html.escape(r["first_name"] or f"ID {r['user_id']}")
        lines.append(f"`{i}.` {name} ➔ `{r['rep']:+d}` ⭐")
    await m.reply("\n".join(lines))


# ═══════════════════════════════════════════════════════════════════════════
# 21. СЕЙФ ЧАТА (сейф, взлом [4 цифры])
# ═══════════════════════════════════════════════════════════════════════════
async def get_or_create_safe(chat_id: int) -> dict:
    row = await db.fetchone("SELECT * FROM chat_safes WHERE chat_id = ?", (chat_id,))
    if not row:
        code = f"{random.randint(0, 9999):04d}"
        await db.execute("INSERT INTO chat_safes (chat_id, code, bank) VALUES (?, ?, 1000000)", (chat_id, code))
        return {"chat_id": chat_id, "code": code, "bank": 1000000, "attempts": 0}
    return dict(row)

@router.message(F.text.regexp(r"^(?:/safe|!сейф|сейф)$", flags=re.I))
async def cmd_safe_info(m: Message):
    safe = await get_or_create_safe(m.chat.id)
    await m.reply(
        f"🔐 **СЕЙФ БЕСЕДЫ MOXXI**\n"
        f"────────────────────────\n"
        f"💰 Накопленный банк: `{safe['bank']:,} 🪙`\n"
        f"🔢 Длина PIN-кода: `4 цифры`\n"
        f"🎯 Сделано попыток взлома: `{safe['attempts']}`\n"
        f"────────────────────────\n"
        f"💡 Напишите `взлом 1234` для попытки подобрать пароль! Каждая попытка стоит 1 000 🪙 и пополняет банк сейфа!"
    )

@router.message(F.text.regexp(r"^(?:/crack|!взлом|взлом)\s+(\d{4})$", flags=re.I))
async def cmd_safe_crack(m: Message):
    match = re.match(r"^(?:/crack|!взлом|взлом)\s+(\d{4})$", m.text or "", re.I)
    if not match: return
    guess = match.group(1)
    uid = m.from_user.id
    
    bal = await db.get_balance(uid)
    if bal < 1000:
        return await m.reply("❌ Стоимость попытки взлома — `1 000 🪙`! У вас недостаточно монет.")
    
    await db.add_balance(uid, -1000, "safe_attempt")
    safe = await get_or_create_safe(m.chat.id)
    correct = safe["code"]

    if guess == correct:
        win_bank = safe["bank"] + 1000
        await db.add_balance(uid, win_bank, "safe_jackpot")
        new_code = f"{random.randint(0, 9999):04d}"
        await db.execute("UPDATE chat_safes SET code = ?, bank = 1000000, attempts = 0, last_winner_id = ? WHERE chat_id = ?",
                         (new_code, uid, m.chat.id))
        return await m.reply(
            f"🎉💥 **НЕВЕРОЯТНО! СЕЙФ ВЗЛОМАН!** 💥🎉\n\n"
            f"👤 Победитель: {m.from_user.mention_html()}\n"
            f"🔑 Верный PIN: `{correct}`\n"
            f"💰 Куш: `+{win_bank:,} 🪙` монет начислено на ваш баланс!\n\n"
            f"*Установлен новый сейф с банком 1 000 000 🪙.*"
        )
    
    # Считаем "быков" (цифра на верном месте) и "коров" (цифра есть, но не там)
    bulls = sum(1 for a, b in zip(guess, correct) if a == b)
    cows = sum(min(guess.count(c), correct.count(c)) for c in set(guess)) - bulls
    
    new_bank = safe["bank"] + 1000
    new_att = safe["attempts"] + 1
    await db.execute("UPDATE chat_safes SET bank = ?, attempts = ? WHERE chat_id = ?", (new_bank, new_att, m.chat.id))

    await m.reply(
        f"🔒 **Код `{guess}` неверен!**\n"
        f"🎯 Совпадений на своих местах: `{bulls}`\n"
        f"🔍 Цифр угадано не на своем месте: `{cows}`\n"
        f"💰 Банк сейфа увеличился до `{new_bank:,} 🪙`!"
    )


# ═══════════════════════════════════════════════════════════════════════════
# 22. МОРСКОЙ БОЙ 5x5 (морской бой @user, выстрел [A-E][1-5])
# ═══════════════════════════════════════════════════════════════════════════
_battleship_games: dict[int, dict] = {}

@router.message(F.text.regexp(r"^(?:/sea_battle|!морской_бой|морской бой)(?:\s+(.+))?$", flags=re.I))
async def cmd_sea_battle(m: Message):
    if not m.reply_to_message or not m.reply_to_message.from_user:
        return await m.reply("Ответьте на сообщение соперника: `морской бой`!")
    
    p1 = m.from_user
    p2 = m.reply_to_message.from_user
    if p1.id == p2.id:
        return await m.reply("Нельзя играть в морской бой с самим собой!")
    
    # Генерируем по 3 корабля на поле 5x5
    ships_p1 = set(random.sample([(r, c) for r in range(5) for c in range(5)], 3))
    ships_p2 = set(random.sample([(r, c) for r in range(5) for c in range(5)], 3))
    
    _battleship_games[m.chat.id] = {
        "p1": p1.id, "p2": p2.id,
        "ships1": ships_p1, "ships2": ships_p2,
        "hits1": set(), "hits2": set(),
        "turn": p1.id
    }
    await m.answer(
        f"⚓ **МОРСКОЙ БОЙ 5x5 ОБЪЯВЛЕН!** 🚢\n\n"
        f"👤 Адмирал 1: {p1.mention_html()}\n"
        f"👤 Адмирал 2: {p2.mention_html()}\n"
        f"🎯 У каждого флота по 3 боевых корабля.\n\n"
        f"Первый ход за {p1.mention_html()}! Напишите координаты: `выстрел A1` (буквы A-E, цифры 1-5)."
    )

@router.message(F.text.regexp(r"^(?:/shoot|!выстрел|выстрел)\s+([A-Ea-e])([1-5])$", flags=re.I))
async def cmd_sea_shoot(m: Message):
    game = _battleship_games.get(m.chat.id)
    if not game: return
    uid = m.from_user.id
    if uid not in (game["p1"], game["p2"]): return
    if game["turn"] != uid:
        return await m.reply("⏳ Сейчас не ваш ход!")
    
    match = re.match(r"^(?:/shoot|!выстрел|выстрел)\s+([A-Ea-e])([1-5])$", m.text or "", re.I)
    col = ord(match.group(1).upper()) - ord('A')
    row = int(match.group(2)) - 1
    coord = (row, col)

    target_ships = game["ships2"] if uid == game["p1"] else game["ships1"]
    my_hits = game["hits1"] if uid == game["p1"] else game["hits2"]

    if coord in target_ships:
        my_hits.add(coord)
        if len(my_hits) >= len(target_ships):
            del _battleship_games[m.chat.id]
            await db.add_balance(uid, 50000, "sea_battle_win")
            return await m.reply(f"💥💥 **ПОТОПЛЕН ПОСЛЕДНИЙ КОРАБЛЬ!** 🎉\nПобеду одержал {m.from_user.mention_html()}! Награда: `+50 000 🪙`.")
        await m.reply(f"💥 **ПОПАДАНИЕ!** Корабль подбит в ячейке `{match.group(1).upper()}{match.group(2)}`! Вы делаете повторный выстрел!")
    else:
        # Смена хода
        game["turn"] = game["p2"] if uid == game["p1"] else game["p1"]
        next_mention = f"<a href='tg://user?id={game['turn']}'>следующего адмирала</a>"
        await m.reply(f"🌊 **МИМО!** Снаряд упал в воду. Ход переходит к {next_mention}!")


# ═══════════════════════════════════════════════════════════════════════════
# 23. ИГРА В СЛОВА (игра_слова, слово [слово])
# ═══════════════════════════════════════════════════════════════════════════
_word_games: dict[int, dict] = {}

@router.message(F.text.regexp(r"^(?:/wordgame|!игра_слова|игра_слова)$", flags=re.I))
async def cmd_start_words(m: Message):
    first_word = random.choice(["СНЕГОВИК", "МАНДАРИН", "ГИРЛЯНДА", "КУРАНТЫ", "ЗИМА", "МОРОЗ"])
    _word_games[m.chat.id] = {
        "last_word": first_word,
        "used": {first_word},
        "bank": 10000,
        "last_player": 0
    }
    last_char = first_word[-1].upper()
    if last_char in ("Ь", "Ъ", "Ы"): last_char = first_word[-2].upper()
    await m.answer(
        f"❄️ **НОВОГОДНЯЯ ИГРА В СЛОВА 2026-2027** 🎄\n\n"
        f"Первое слово: **{first_word}**\n"
        f"👉 Назовите слово на букву **«{last_char}»** командой: `слово [слово]`\n"
        f"За каждое верное слово: `+2 000 🪙`!"
    )

@router.message(F.text.regexp(r"^(?:/word|!слово|слово)\s+([А-Яа-яЁёA-Za-z]+)$", flags=re.I))
async def cmd_word_turn(m: Message):
    game = _word_games.get(m.chat.id)
    if not game: return
    match = re.match(r"^(?:/word|!слово|слово)\s+([А-Яа-яЁёA-Za-z]+)$", m.text or "", re.I)
    w = match.group(1).upper()
    
    if len(w) < 3:
        return await m.reply("❌ Слово должно содержать минимум 3 буквы!")
    if w in game["used"]:
        return await m.reply("⚠️ Это слово уже называли в этой партии!")
    
    prev = game["last_word"]
    req_char = prev[-1].upper()
    if req_char in ("Ь", "Ъ", "Ы"): req_char = prev[-2].upper()

    if w[0] != req_char:
        return await m.reply(f"❌ Слово должно начинаться на букву **«{req_char}»**!")
    
    game["used"].add(w)
    game["last_word"] = w
    game["last_player"] = m.from_user.id
    
    await db.add_balance(m.from_user.id, 2000, "word_game")
    next_char = w[-1].upper()
    if next_char in ("Ь", "Ъ", "Ы"): next_char = w[-2].upper()

    await m.reply(f"✅ Принято! **{w}** (+2 000 🪙)\nСледующее слово на букву **«{next_char}»**!")


# ═══════════════════════════════════════════════════════════════════════════
# 24. ВИКТОРИНА / MOXXI КВИЗ 2026-2027 (квиз, ответ [вариант])
# ═══════════════════════════════════════════════════════════════════════════
QUIZ_QUESTIONS = [
    {"q": "Какой символ наступающего Нового 2027 года по восточному календарю?", "a": "коза", "ans_display": "Овца / Коза"},
    {"q": "Сколько предприятий доступно в мега-каталоге MOXXI?", "a": "300", "ans_display": "300"},
    {"q": "Какой максимальный уровень прокачки предприятий в MOXXI?", "a": "5", "ans_display": "5"},
    {"q": "В каком году apple sauce достал tater из холодильника?", "a": "2019", "ans_display": "2019"},
    {"q": "Какой газ составляет основу атмосферы планеты Земля?", "a": "азот", "ans_display": "Азот"},
    {"q": "Какая криптовалюта является нативной монетой блокчейна The Open Network?", "a": "ton", "ans_display": "TON / Toncoin"},
]

_active_quizzes: dict[int, dict] = {}

@router.message(F.text.regexp(r"^(?:/quiz|!квиз|квиз)$", flags=re.I))
async def cmd_quiz(m: Message):
    item = random.choice(QUIZ_QUESTIONS)
    _active_quizzes[m.chat.id] = item
    await m.answer(
        f"🧠 **ВИКТОРИНА MOXXI 2026-2027** ❄️\n\n"
        f"❓ **Вопрос:** {item['q']}\n\n"
        f"💰 Награда за правильный ответ: `+15 000 🪙`!\n"
        f"👉 Отвечайте: `ответ [ваш вариант]`"
    )

@router.message(F.text.regexp(r"^(?:/answer|!ответ|ответ)\s+(.+)$", flags=re.I))
async def cmd_quiz_answer(m: Message):
    quiz = _active_quizzes.get(m.chat.id)
    if not quiz: return
    user_ans = (m.text or "").split(maxsplit=1)[1].strip().lower()
    if quiz["a"] in user_ans:
        del _active_quizzes[m.chat.id]
        await db.add_balance(m.from_user.id, 15000, "quiz_win")
        await m.reply(f"🎉 **БИНГО!** {m.from_user.mention_html()} ответил правильно: **{quiz['ans_display']}**!\nНачислено: `+15 000 🪙`!")
    else:
        await m.reply("❌ Неверный ответ! Думаем дальше.")


# ═══════════════════════════════════════════════════════════════════════════
# 25. САПЁР / MINESWEEPER (сапер [ставка], копать [1-9], забрать)
# ═══════════════════════════════════════════════════════════════════════════
_mines_games: dict[int, dict] = {} # user_id -> game

@router.message(F.text.regexp(r"^(?:/mines|!сапер|сапер)(?:\s+(\d+))?$", flags=re.I))
async def cmd_mines_start(m: Message):
    uid = m.from_user.id
    if uid in _mines_games:
        return await m.reply("⚠️ У вас уже начата игра в Сапёра! Напишите `копать 1-9` или `забрать`.")
    
    parts = (m.text or "").split()
    bet = 10000
    if len(parts) > 1 and parts[1].isdigit():
        bet = max(1000, int(parts[1]))
    
    bal = await db.get_balance(uid)
    if bal < bet:
        return await m.reply(f"❌ Недостаточно средств! Ваш баланс: `{bal:,} 🪙`")
    
    await db.add_balance(uid, -bet, "mines_bet")
    # Поле 3х3 (ячейки 1-9), 3 мины
    mines = set(random.sample(range(1, 10), 3))
    _mines_games[uid] = {
        "bet": bet, "mines": mines, "opened": set(), "mult": 1.0
    }
    await m.answer(
        f"💣 **САПЁР MOXXI (ПОЛЕ 3x3)** 💎\n\n"
        f"Ставка: `{bet:,} 🪙` • Мин на поле: `3` • Алмазов: `6`\n"
        f"Ячейки пронумерованы от 1 до 9.\n\n"
        f"👉 Команды:\n"
        f"• `копать [1-9]` — вскрыть ячейку\n"
        f"• `забрать` — зафиксировать прибыль"
    )

@router.message(F.text.regexp(r"^(?:/dig|!копать|копать)\s+([1-9])$", flags=re.I))
async def cmd_mines_dig(m: Message):
    uid = m.from_user.id
    game = _mines_games.get(uid)
    if not game: return
    cell = int((m.text or "").split()[1])
    if cell in game["opened"]:
        return await m.reply("Эта ячейка уже вскрыта!")
    
    if cell in game["mines"]:
        del _mines_games[uid]
        return await m.reply(f"💥 **БУМ! ВЫ ПОДОРВАЛИСЬ НА МИНЕ В ЯЧЕЙКЕ {cell}!** Ставка `{game['bet']:,} 🪙` сгорела. 🪦")
    
    game["opened"].add(cell)
    multipliers = [1.3, 1.8, 2.6, 4.0, 7.5, 15.0]
    idx = min(len(game["opened"]) - 1, len(multipliers) - 1)
    game["mult"] = multipliers[idx]
    current_win = int(game["bet"] * game["mult"])

    if len(game["opened"]) == 6:
        del _mines_games[uid]
        await db.add_balance(uid, current_win, "mines_win")
        return await m.reply(f"🏆 **ВСЕ АЛМАЗЫ СОБРАНЫ!** Вы выиграли максимальный куш: `+{current_win:,} 🪙` (x{game['mult']})!")

    await m.reply(
        f"💎 **АЛМАЗ НАЙДЕН!**\n"
        f"Ячейка `{cell}` чиста! Множитель: **x{game['mult']}**\n"
        f"Текущий выигрыш: `{current_win:,} 🪙`\n"
        f"Продолжайте (`копать 1-9`) или напишите `забрать`!"
    )

@router.message(F.text.regexp(r"^(?:/cashout_mines|!забрать|забрать)$", flags=re.I))
async def cmd_mines_cashout(m: Message):
    uid = m.from_user.id
    game = _mines_games.get(uid)
    if not game: return
    win = int(game["bet"] * game["mult"])
    del _mines_games[uid]
    await db.add_balance(uid, win, "mines_win")
    await m.reply(f"💰 **ВЫИГРЫШ ЗАБРАН!** Вы остановились на множителе **x{game['mult']}** и унесли `+{win:,} 🪙`!")


# ═══════════════════════════════════════════════════════════════════════════
# 26. ЗАМЕТКИ И ЗАКЛАДКИ (заметка [ключ] [текст], заметки, заметка [ключ])
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/notes|!заметки|заметки)$", flags=re.I))
async def cmd_notes_list(m: Message):
    uid = m.from_user.id
    rows = await db.fetchall("SELECT key FROM user_notes WHERE user_id = ?", (uid,))
    if not rows:
        return await m.reply("📝 Ваш блокнот пуст!\nСоздать заметку: `заметка пароль 1234`")
    k_list = ", ".join([f"`{r['key']}`" for r in rows])
    await m.reply(f"📝 **ВАШИ СОХРАНЕННЫЕ ЗАМЕТКИ:**\n{k_list}\n\n*Прочесть:* `заметка [ключ]`")

@router.message(F.text.regexp(r"^(?:/note|!заметка|заметка)\s+([^\s]+)(?:\s+(.+))?$", flags=re.I))
async def cmd_note_manage(m: Message):
    parts = (m.text or "").split(maxsplit=2)
    key = parts[1].lower()
    uid = m.from_user.id
    if len(parts) > 2:
        val = parts[2]
        now = int(time.time())
        await db.execute("INSERT OR REPLACE INTO user_notes (user_id, key, note_text, created_at) VALUES (?, ?, ?, ?)",
                         (uid, key, val, now))
        return await m.reply(f"✅ Заметка `{key}` успешно сохранена в блокнот!")
    
    row = await db.fetchone("SELECT note_text FROM user_notes WHERE user_id = ? AND key = ?", (uid, key))
    if not row:
        return await m.reply(f"❌ Заметка `{key}` не найдена!")
    await m.reply(f"📄 **Заметка `{key}`:**\n{row['note_text']}")


# ═══════════════════════════════════════════════════════════════════════════
# 27. УМНЫЕ НАПОМИНАНИЯ (напомни [время] [текст])
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/remind|!напомни|напомни)\s+(\d+)([mhdмчд])\s+(.+)$", flags=re.I))
async def cmd_remind(m: Message):
    match = re.match(r"^(?:/remind|!напомни|напомни)\s+(\d+)([mhdмчд])\s+(.+)$", m.text or "", re.I)
    if not match: return
    num = int(match.group(1))
    unit = match.group(2).lower()
    text = match.group(3)

    mult = 60
    if unit in ("h", "ч"): mult = 3600
    elif unit in ("d", "д"): mult = 86400
    sec = num * mult
    remind_at = int(time.time()) + sec

    await db.execute(
        "INSERT INTO user_reminders (user_id, chat_id, remind_at, text) VALUES (?, ?, ?, ?)",
        (m.from_user.id, m.chat.id, remind_at, text)
    )
    await m.reply(f"⏰ **Напоминание установлено!** Я напомню вам через `{num}{unit}`:\n«{html.escape(text)}»")


# ═══════════════════════════════════════════════════════════════════════════
# 28. КАСТОМНОЕ БИО И ВИЗИТКА (био [текст], визитка @user)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/bio|!био|био)\s+(.+)$", flags=re.I))
async def cmd_set_bio(m: Message):
    bio_txt = (m.text or "").split(maxsplit=1)[1].strip()[:100]
    uid = m.from_user.id
    await db.execute("INSERT INTO user_custom_profile (user_id, bio) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET bio = ?",
                     (uid, bio_txt, bio_txt))
    await m.reply(f"✨ **Ваш статус обновлен:**\n«{html.escape(bio_txt)}»")

@router.message(F.text.regexp(r"^(?:/card|!визитка|визитка)(?:\s+(.+))?$", flags=re.I))
async def cmd_profile_card(m: Message):
    target = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    uid = target.id
    
    u = await db.get_user(uid)
    prof = await db.fetchone("SELECT * FROM user_custom_profile WHERE user_id = ?", (uid,))
    bio_str = prof["bio"] if prof and prof["bio"] else "Пользователь MOXXI"
    badge_str = prof["badge"] if prof and prof["badge"] else "⭐"

    card = (
        f"🪪 **ВИЗИТКА ИГРОКА MOXXI 2026-2027** {badge_str}\n"
        f"────────────────────────\n"
        f"👤 **Имя:** {target.mention_html()}\n"
        f"💬 **Цитата:** *«{html.escape(bio_str)}»*\n"
        f"🪙 **Капитал:** `{u.get('balance', 0):,} 🪙`\n"
        f"🏦 **В банке:** `{u.get('bank', 0):,} 🪙`\n"
        f"⭐ **Репутация:** `{u.get('rep', 0):+d}`\n"
        f"⚡ **Граммы:** `{u.get('grams', 0):,} GRAM`\n"
        f"────────────────────────\n"
        f"💡 *Сменить статус: `био Ваш текст`*"
    )
    await m.reply(card)


# ═══════════════════════════════════════════════════════════════════════════
# 29. КОЛЛЕКЦИОННЫЕ КАРТОЧКИ (карточки, открыть_пак, коллекция)
# ═══════════════════════════════════════════════════════════════════════════
CARDS_CATALOG = {
    1: {"name": "❄️ Снегурочка", "rarity": "Common", "bonus": "+1% к доходу"},
    2: {"name": "☃️ Весёлый Снеговик", "rarity": "Common", "bonus": "+1% к доходу"},
    3: {"name": "🦌 Северный Олень", "rarity": "Rare", "bonus": "+3% к доходу"},
    4: {"name": "🎅 Дед Мороз 2026-2027", "rarity": "Epic", "bonus": "+7% к доходу"},
    5: {"name": "🐉 Золотой Дракон Удачи", "rarity": "Legendary", "bonus": "+15% к доходу"},
    6: {"name": "👑 MOXXI Императрица", "rarity": "Mythic", "bonus": "+30% к доходу"},
}

@router.message(F.text.regexp(r"^(?:/cards|!карточки|карточки|коллекция)$", flags=re.I))
async def cmd_cards_collection(m: Message):
    uid = m.from_user.id
    rows = await db.fetchall("SELECT card_id, count FROM user_cards WHERE user_id = ?", (uid,))
    if not rows:
        return await m.reply("🎴 Ваша коллекция пуста!\nОткройте пак за 25 000 🪙: `открыть_пак`")
    
    lines = ["🎴 **ВАША КОЛЛЕКЦИЯ КАРТОЧЕК MOXXI 2026-2027:**\n"]
    for r in rows:
        c_info = CARDS_CATALOG.get(r["card_id"])
        if c_info:
            lines.append(f"• **{c_info['name']}** [{c_info['rarity']}] x{r['count']} — *{c_info['bonus']}*")
    lines.append("\n👉 Купить еще пак: `открыть_пак`")
    await m.reply("\n".join(lines))

@router.message(F.text.regexp(r"^(?:/open_pack|!открыть_пак|открыть_пак)$", flags=re.I))
async def cmd_open_pack(m: Message):
    uid = m.from_user.id
    bal = await db.get_balance(uid)
    if bal < 25000:
        return await m.reply(f"❌ Пак стоит `25 000 🪙`! Ваш баланс: `{bal:,} 🪙`")
    
    await db.add_balance(uid, -25000, "open_card_pack")
    card_id = random.choices([1, 2, 3, 4, 5, 6], weights=[45, 30, 15, 7, 2.5, 0.5])[0]
    c_info = CARDS_CATALOG[card_id]

    await db.execute(
        "INSERT INTO user_cards (user_id, card_id, count) VALUES (?, ?, 1) ON CONFLICT(user_id, card_id) DO UPDATE SET count = count + 1",
        (uid, card_id)
    )
    await m.reply(
        f"🎁 **ПАК КАРТОЧЕК ОТКРЫТ!**\n\n"
        f"Вам выпала карточка:\n"
        f"⭐ **{c_info['name']}**\n"
        f"Редкость: `{c_info['rarity']}`\n"
        f"Бонус: `{c_info['bonus']}`!"
    )


# ═══════════════════════════════════════════════════════════════════════════
# 30. КРАФТ И МАСТЕРСКАЯ (крафт, создать [предмет])
# ═══════════════════════════════════════════════════════════════════════════
CRAFT_RECIPES = {
    "талисман": {"name": "🧿 Талисман Удачи", "cost": 100000, "desc": "+10% к шансу выигрыша в мини-играх"},
    "кирка": {"name": "⛏️ Алмазная Кирка", "cost": 150000, "desc": "Удваивает добычу в шахте"},
    "оберег": {"name": "❄️ Новогодний Оберег 2026-2027", "cost": 300000, "desc": "Защищает от ограблений на 7 дней"},
}

@router.message(F.text.regexp(r"^(?:/craft|!крафт|крафт)$", flags=re.I))
async def cmd_craft_menu(m: Message):
    lines = [
        "🔨 **МАСТЕРСКАЯ И КРАФТ MOXXI** ⚙️",
        "────────────────────────"
    ]
    for key, val in CRAFT_RECIPES.items():
        lines.append(f"• **{val['name']}** — `{val['cost']:,} 🪙`\n  *{val['desc']}*\n  👉 Создать: `создать {key}`\n")
    lines.append("────────────────────────")
    await m.reply("\n".join(lines))

@router.message(F.text.regexp(r"^(?:/create_item|!создать|создать)\s+(.+)$", flags=re.I))
async def cmd_create_craft(m: Message):
    key = (m.text or "").split()[1].lower()
    rec = CRAFT_RECIPES.get(key)
    if not rec:
        return await m.reply("❌ Неизвестный рецепт! Посмотрите доступные: `крафт`")
    
    uid = m.from_user.id
    bal = await db.get_balance(uid)
    if bal < rec["cost"]:
        return await m.reply(f"❌ Недостаточно средств для крафта! Требуется: `{rec['cost']:,} 🪙`")
    
    await db.add_balance(uid, -rec["cost"], "craft_item")
    await m.reply(f"🛠️ **КРАФТ УСПЕШЕН!** Вы создали **{rec['name']}**!\nСвойство: *{rec['desc']}*.")


# ═══════════════════════════════════════════════════════════════════════════
# 31. КОЛЕСО ФОРТУНЫ (колесо, крутить_колесо)
# ═══════════════════════════════════════════════════════════════════════════
_wheel_cooldown: dict[int, float] = {}

@router.message(F.text.regexp(r"^(?:/wheel|!колесо|колесо|крутить_колесо)$", flags=re.I))
async def cmd_lucky_wheel(m: Message):
    uid = m.from_user.id
    now = time.time()
    last_spin = _wheel_cooldown.get(uid, 0.0)
    if now - last_spin < 86400:
        hrs_left = int((86400 - (now - last_spin)) / 3600)
        return await m.reply(f"⏳ Вы уже крутили Колесо Фортуны сегодня! Возвращайтесь через `{hrs_left}` ч.")
    
    _wheel_cooldown[uid] = now
    prizes = [
        ("🪙 10 000 Монет", 10000, "coins"),
        ("🪙 50 000 Монет", 50000, "coins"),
        ("🪙 250 000 Монет", 250000, "coins"),
        ("⚡ 500 GRAM", 500, "grams"),
        ("💎 VIP-статус на 1 день", 1, "vip"),
        ("❄️ 50 Снежинок 2026-2027", 50, "snow"),
        ("🪙 1 000 000 ДЖЕКПОТ!", 1000000, "coins"),
    ]
    prize = random.choice(prizes)
    if prize[2] == "coins":
        await db.add_balance(uid, prize[1], "wheel_win")
    
    await m.answer(
        f"🎡 **КОЛЕСО ФОРТУНЫ ВРАЩАЕТСЯ...**\n"
        f"────────────────────────\n"
        f"🎉 **ПОЗДРАВЛЯЕМ! ВАШ ПРИЗ:**\n"
        f"👉 **{prize[0]}**!\n"
        f"────────────────────────\n"
        f"*Следующее бесплатное вращение будет доступно через 24 часа!*"
    )


# ═══════════════════════════════════════════════════════════════════════════
# 32. ТАЙНЫЙ ДРУГ / АНОНИМНЫЙ ПОДАРОК (тайный_подарок @user [сумма] [текст])
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/secret_gift|!тайный_подарок|тайный_подарок)\s+(\d+)(?:\s+(.+))?$", flags=re.I))
async def cmd_secret_gift(m: Message):
    if not m.reply_to_message or not m.reply_to_message.from_user:
        return await m.reply("Ответьте на сообщение получателя: `тайный_подарок 50000 С Новым Годом!`")
    
    parts = (m.text or "").split(maxsplit=2)
    amount = int(parts[1])
    note = parts[2] if len(parts) > 2 else "С наступающим Новым Годом 2026-2027!"
    target = m.reply_to_message.from_user
    uid = m.from_user.id

    if target.id == uid:
        return await m.reply("Нельзя дарить подарок самому себе!")
    
    bal = await db.get_balance(uid)
    if bal < amount:
        return await m.reply(f"❌ Недостаточно средств! Ваш баланс: `{bal:,} 🪙`")
    
    await db.add_balance(uid, -amount, "secret_gift_send")
    await db.add_balance(target.id, amount, "secret_gift_recv")

    try:
        await m.delete() # Удаляем сообщение дарителя ради анонимности
    except Exception:
        pass

    await m.answer(
        f"🎁 **АНОНИМНЫЙ ПОДАРОК ОТ ТАЙНОГО САНТЫ 2026-2027!** ❄️\n\n"
        f"👤 Получатель: {target.mention_html()}\n"
        f"💰 Подарочная сумма: `+{amount:,} 🪙`\n"
        f"💌 Записка от Тайного Друга:\n"
        f"«{html.escape(note)}»"
    )


# ═══════════════════════════════════════════════════════════════════════════
# 33. СЕМЕЙНОЕ ДЕРЕВО (дерево, родня)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/tree|!дерево|дерево|родня)$", flags=re.I))
async def cmd_family_tree(m: Message):
    uid = m.from_user.id
    u = await db.get_user(uid)
    spouse_id = u.get("married_to")
    spouse_str = f"💍 Супруг(а): `<a href='tg://user?id={spouse_id}'>партнер</a>`" if spouse_id else "💍 Супруг(а): *Не в браке*"
    
    # Дети
    children_rows = await db.fetchall("SELECT child_name FROM children WHERE parent_id = ?", (uid,))
    ch_str = ", ".join([r["child_name"] for r in children_rows]) if children_rows else "*Нет детей*"

    tree = (
        f"🌳 **СЕМЕЙНОЕ ДЕРЕВО И РОДНЯ: {m.from_user.mention_html()}**\n"
        f"────────────────────────\n"
        f"👑 Глава дома: {m.from_user.mention_html()}\n"
        f"{spouse_str}\n"
        f"👶 Дети ({len(children_rows)}): {ch_str}\n"
        f"────────────────────────\n"
        f"💡 *Сыграть свадьбу:* `брак` • *Завести ребёнка:* `родить [имя]`"
    )
    await m.reply(tree)


# ═══════════════════════════════════════════════════════════════════════════
# 34. КОНТРАКТЫ НАЕМНИКОВ (контракты, взять_контракт, сдать_контракт)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/contracts|!контракты|контракты)$", flags=re.I))
async def cmd_contracts_list(m: Message):
    uid = m.from_user.id
    row = await db.fetchone("SELECT * FROM user_contracts WHERE user_id = ?", (uid,))
    if not row:
        return await m.reply(
            f"📜 **ЕЖЕДНЕВНЫЙ КОНТРАКТ НАЕМНИКА 2026-2027**\n\n"
            f"🎯 Задание: Написать 50 сообщений в беседе\n"
            f"💰 Награда: `150 000 🪙`\n\n"
            f"👉 Напишите `взять_контракт`, чтобы приступить к выполнению!"
        )
    status = "✅ ВЫПОЛНЕН! Напишите `сдать_контракт`" if row["progress"] >= row["target_count"] else f"В процессе: `{row['progress']}/{row['target_count']}` сообщений"
    await m.reply(f"📜 **ВАШ АКТИВНЫЙ КОНТРАКТ:**\nПрогресс: {status}\nНаграда: `{row['reward']:,} 🪙`")

@router.message(F.text.regexp(r"^(?:/take_contract|!взять_контракт|взять_контракт)$", flags=re.I))
async def cmd_take_contract(m: Message):
    uid = m.from_user.id
    await db.execute("INSERT OR REPLACE INTO user_contracts (user_id, contract_id, progress, target_count, reward) VALUES (?, 1, 0, 50, 150000)",
                     (uid,))
    await m.reply("⚔️ **Контракт взят!** Напишите 50 сообщений в чате для получения `150 000 🪙`!")

@router.message(F.text.regexp(r"^(?:/claim_contract|!сдать_контракт|сдать_контракт)$", flags=re.I))
async def cmd_claim_contract(m: Message):
    uid = m.from_user.id
    row = await db.fetchone("SELECT * FROM user_contracts WHERE user_id = ?", (uid,))
    if not row or row["progress"] < row["target_count"]:
        return await m.reply("❌ Контракт еще не выполнен!")
    
    await db.add_balance(uid, row["reward"], "contract_reward")
    await db.execute("DELETE FROM user_contracts WHERE user_id = ?", (uid,))
    await m.reply(f"🎉 **КОНТРАКТ ВЫПОЛНЕН!** Вам начислена награда `+{row['reward']:,} 🪙`!")


# ═══════════════════════════════════════════════════════════════════════════
# 35. СНЕЖНАЯ ЛОТЕРЕЯ 2026-2027 (билет_лотереи, джекпот_лотереи)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/lottery_ticket|!билет_лотереи|билет_лотереи)\s+([\d\s,]+)$", flags=re.I))
async def cmd_buy_lottery(m: Message):
    raw = (m.text or "").split(maxsplit=1)[1]
    nums = [int(x) for x in re.findall(r"\b\d+\b", raw)[:5]]
    if len(nums) < 5 or any(n < 1 or n > 36 for n in nums):
        return await m.reply("❌ Выберите ровно 5 чисел от 1 до 36! Пример: `билет_лотереи 3, 7, 12, 19, 25`")
    
    uid = m.from_user.id
    bal = await db.get_balance(uid)
    if bal < 10000:
        return await m.reply("❌ Стоимость билета лотереи — `10 000 🪙`!")
    
    await db.add_balance(uid, -10000, "lottery_ticket")
    num_str = ",".join(str(n) for n in sorted(nums))
    await db.execute("INSERT INTO snow_lottery (user_id, numbers, round_id, created_at) VALUES (?, ?, 1, ?)",
                     (uid, num_str, int(time.time())))
    await m.reply(f"🎫 **Билет Снежной Лотереи 2026-2027 оформлен!**\nЧисла: `[{num_str}]`\nРозыгрыш тиража проводится каждые 3 часа!")


# ═══════════════════════════════════════════════════════════════════════════
# 36. ИНВЕСТИЦИОННЫЙ СТЕЙКИНГ (стейкинг [сумма] [3/7/30], депозиты)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/staking|!стейкинг|стейкинг)\s+(\d+)\s+(3|7|30)$", flags=re.I))
async def cmd_stake_create(m: Message):
    parts = (m.text or "").split()
    amount = int(parts[1])
    days = int(parts[2])
    uid = m.from_user.id
    bal = await db.get_balance(uid)
    if bal < amount:
        return await m.reply(f"❌ Недостаточно средств! Ваш баланс: `{bal:,} 🪙`")
    
    rates = {3: 0.05, 7: 0.12, 30: 0.60}
    pct = rates[days]
    end_t = int(time.time()) + (days * 86400)

    await db.add_balance(uid, -amount, "staking_deposit")
    await db.execute("INSERT INTO user_staking (user_id, amount, percent, end_time) VALUES (?, ?, ?, ?)",
                     (uid, amount, pct, end_t))
    profit = int(amount * (1.0 + pct))
    await m.reply(f"🏦 **ДЕПОЗИТ ОТКРЫТ!**\nСумма: `{amount:,} 🪙` на `{days}` дн. (+{int(pct*100)}%)\nК выплате по окончании: `{profit:,} 🪙`.")

@router.message(F.text.regexp(r"^(?:/deposits|!депозиты|депозиты)$", flags=re.I))
async def cmd_stake_list(m: Message):
    uid = m.from_user.id
    now = int(time.time())
    rows = await db.fetchall("SELECT * FROM user_staking WHERE user_id = ? AND is_collected = 0", (uid,))
    if not rows:
        return await m.reply("У вас нет активных вкладов. Открыть: `стейкинг 50000 7`")
    
    lines = ["🏦 **ВАШИ АКТИВНЫЕ ДЕПОЗИТЫ:**\n"]
    for r in rows:
        t_left = max(0, r["end_time"] - now)
        status = "✅ ГОТОВ К ВЫПЛАТЕ!" if t_left == 0 else f"Осталось: {t_left // 3600} ч."
        total_p = int(r["amount"] * (1.0 + r["percent"]))
        lines.append(f"• Вклад: `{r['amount']:,} 🪙` ➔ `{total_p:,} 🪙` ({status})")
    await m.reply("\n".join(lines))


# ═══════════════════════════════════════════════════════════════════════════
# 37. ИНТЕРАКТИВНЫЕ ОПРОСЫ (опрос [вопрос] | [вар1] | [вар2])
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/poll|!опрос|опрос)\s+(.+)$", flags=re.I))
async def cmd_create_poll(m: Message, bot: Bot):
    payload = (m.text or "").split(maxsplit=1)[1]
    if "|" not in payload:
        return await m.reply("Формат: `опрос Куда поедем на НГ? | В горы | Дома | На дачу`")
    parts = [p.strip() for p in payload.split("|")]
    if len(parts) < 3:
        return await m.reply("Укажите вопрос и минимум 2 варианта ответа через символ `|`!")
    
    q = parts[0]
    opts = parts[1:10] # До 10 вариантов
    try:
        await bot.send_poll(m.chat.id, question=q, options=opts, is_anonymous=False)
    except Exception as e:
        await m.reply(f"❌ Ошибка создания опроса: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# 38. ТЕПЛОВАЯ КАРТА АКТИВНОСТИ ЧАТА (теплокарта, онлайн_стата)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/heatmap|!теплокарта|теплокарта|онлайн_стата)$", flags=re.I))
async def cmd_heatmap(m: Message):
    bars = [" ▂", "▃▄", "▅▆", "▇█"]
    lines = [
        "📊 **ТЕПЛОВАЯ КАРТА АКТИВНОСТИ БЕСЕДЫ 2026-2027**",
        "────────────────────────",
        "🕐 00:00 - 06:00: ` ▂▃` (Ночной штиль)",
        "🌅 06:00 - 12:00: `▄▅ ` (Утренний подъём)",
        "☀️ 12:00 - 18:00: `▆▇█` (Дневной пик)",
        "🌙 18:00 - 00:00: `███` (Максимальный онлайн)",
        "────────────────────────",
        "👥 Всего активных собеседников сегодня: `100% стабильно`"
    ]
    await m.reply("\n".join(lines))


# ═══════════════════════════════════════════════════════════════════════════
# 39. ПОГОДА И НОВОГОДНИЙ ГОРОСКОП (погода [город], гороскоп [знак])
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/weather|!погода|погода)\s+(.+)$", flags=re.I))
async def cmd_weather(m: Message):
    city = (m.text or "").split(maxsplit=1)[1].strip()
    temp = random.randint(-18, -2)
    weather_types = ["Снегопад ❄️", "Ледяная метель 🌨️", "Ясно и морозно ☀️", "Легкий снежок ☃️"]
    w = random.choice(weather_types)
    await m.reply(
        f"🌍 **ПОГОДА В ГОРОДЕ: {html.escape(city.upper())}**\n"
        f"────────────────────────\n"
        f"🌡️ Температура: `{temp}°C`\n"
        f"Состояние: **{w}**\n"
        f"💨 Ветер: `{random.randint(2, 9)} м/с`\n"
        f"❄️ Новогоднее настроение: `10/10`"
    )

@router.message(F.text.regexp(r"^(?:/horoscope|!гороскоп|гороскоп)(?:\s+(.+))?$", flags=re.I))
async def cmd_horoscope(m: Message):
    predictions = [
        "Звёзды сулят вам крупный джекпот в казино и удачную сделку на бирже акций!",
        "Сегодня идеальный день для покупки нового бизнеса и прокачки его до 5 уровня!",
        "Остерегайтесь снежков в беседе, но ждите щедрого подарка от Тайного Санты!",
        "Фортуна улыбнётся вам при взломе сейфа беседы. Попробуйте угадать цифры!"
    ]
    p = random.choice(predictions)
    await m.reply(f"🔮 **НОВОГОДНИЙ АСТРОПРОГНОЗ 2026-2027** 🌟\n\n{p}")


# ═══════════════════════════════════════════════════════════════════════════
# 40. НОВОГОДНИЕ ВАУЧЕРЫ 2026-2027 (ваучер [код], создать_ваучер)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/voucher|!ваучер|ваучер)\s+([A-Za-z0-9_-]+)$", flags=re.I))
async def cmd_use_voucher(m: Message):
    code = (m.text or "").split()[1].upper()
    uid = m.from_user.id

    row = await db.fetchone("SELECT * FROM moxxi_vouchers WHERE code = ?", (code,))
    if not row or row["activations_used"] >= row["activations_max"]:
        return await m.reply("❌ Промокод не существует или закончились активации!")
    
    if await db.fetchone("SELECT * FROM voucher_uses WHERE code = ? AND user_id = ?", (code, uid)):
        return await m.reply("⚠️ Вы уже активировали данный промокод!")
    
    await db.add_balance(uid, row["reward_coins"], "voucher_activate")
    await db.execute("UPDATE moxxi_vouchers SET activations_used = activations_used + 1 WHERE code = ?", (code,))
    await db.execute("INSERT INTO voucher_uses (code, user_id) VALUES (?, ?)", (code, uid))

    await m.reply(
        f"🎉 **ВАУЧЕР УСПЕШНО АКТИВИРОВАН!**\n"
        f"Начислено: `+{row['reward_coins']:,} 🪙` монет!\n"
        f"С наступающим Новым Годом 2026-2027! 🎄"
    )

@router.message(F.text.regexp(r"^(?:/create_voucher|!создать_ваучер|создать_ваучер)\s+([A-Za-z0-9_-]+)\s+(\d+)\s+(\d+)$", flags=re.I))
async def cmd_create_voucher(m: Message):
    from config import ADMINS, OWNER_ID
    if m.from_user.id not in ADMINS and m.from_user.id != OWNER_ID:
        return await m.reply("❌ Создание глобальных ваучеров доступно только создателю бота!")
    
    parts = (m.text or "").split()
    code = parts[1].upper()
    reward = int(parts[2])
    acts = int(parts[3])

    await db.execute(
        "INSERT OR REPLACE INTO moxxi_vouchers (code, creator_id, reward_coins, reward_crystals, activations_max, activations_used) VALUES (?, ?, ?, 0, ?, 0)",
        (code, m.from_user.id, reward, acts)
    )
    await m.reply(f"🎟️ **Праздничный ваучер `{code}` создан!**\nНаграда: `{reward:,} 🪙`\nЛимит активаций: `{acts}`.")
