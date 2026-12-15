"""Read-only MOXXI tools for players. No writes or economy actions."""
from __future__ import annotations

import html
import time
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from aiogram import Router
from aiogram.types import Message

import db
from business_catalog import BUSINESS_TYPES, find_business_by_alias
from core_registry import Cmd
from h_grams import get_market_price, topic_ok
from utils import parse_money

router = Router(name="player_lab")
_ECONOMY = 33
_STATS = 9
_MSK = timezone(timedelta(hours=3))
_RANK_ELIGIBLE = "user_id > 0 AND user_id != 8545937596 AND COALESCE(lower(username), '') != 'moxxichat_bot'"
_GRAMS_LOG = "COALESCE(action, '') NOT LIKE 'crystal:%' AND COALESCE(amount, 0) != 0"
_LOG_NOTE = "Это данные журнала, а не полная сверка баланса: часть изменений могла не записаться."
_ACTION_NAMES = {
    "biz_buy": "Покупка бизнеса",
    "biz_sell": "Продажа бизнеса",
    "biz_income": "Доход предприятия",
    "upgrade_biz": "Улучшение бизнеса",
    "owner_rollback": "Корректировка баланса",
    "owner_zero_balance": "Сброс баланса",
    "exchange_buy_crystals": "Покупка кристаллов за граммы",
    "exchange_sell_crystals": "Продажа кристаллов за граммы",
    "buy_vip_coins": "Покупка VIP за граммы",
    "transfer_out": "Исходящий перевод",
    "transfer_in": "Входящий перевод",
}


def _num(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _signed(value: int) -> str:
    return ("+" if value > 0 else "") + _num(value)


async def _private_user(message: Message, command: str) -> int | None:
    user = message.from_user
    if not user or user.is_bot:
        return None
    if message.chat.type != "private" or message.chat.id != user.id:
        await message.reply(f"🔒 Открой личку с ботом и напиши <code>{command}</code>. Личные цифры в группу не отправляются.")
        return None
    return user.id


async def _rank(user_id: int, column: str) -> tuple[int, int] | None:
    # SQL identifiers are fixed by the caller and checked here before interpolation.
    if column not in {"balance", "snowflakes"}:
        raise ValueError("unsupported leaderboard")
    row = await db.fetchone(
        f"SELECT p.{column} AS amount, 1 + (SELECT COUNT(*) FROM users WHERE "
        f"{_RANK_ELIGIBLE} AND ({column} > p.{column} OR "
        f"({column} = p.{column} AND user_id < p.user_id))) AS position "
        f"FROM (SELECT user_id, {column} FROM users WHERE user_id = ? "
        f"AND {column} > 0 AND {_RANK_ELIGIBLE}) p",
        (user_id,),
    )
    return (int(row["position"]), int(row["amount"])) if row else None


@router.message(Cmd("мой рейтинг", section=_ECONOMY, usage="мой рейтинг",
                    desc="Личные позиции по граммам и снежинкам"))
async def cmd_my_rating(message: Message, **kw):
    uid = await _private_user(message, "мой рейтинг")
    if uid is None:
        return
    grams = await _rank(uid, "balance")
    snow = await _rank(uid, "snowflakes")

    def place(item: tuple[int, int] | None) -> str:
        if not item:
            return "не в рейтинге"
        pos, count = item
        return f"<b>#{pos}</b> · {_num(count)}"

    await message.reply(
        f"🏆 <b>Твои места в глобальном рейтинге</b>\n\n"
        f"🪙 Граммы: {place(grams)}\n❄️ Снежинки: {place(snow)}\n\n"
        f"<i>При равном балансе первым идёт меньший ID.</i>"
    )


@router.message(Cmd("моя выписка", section=_ECONOMY, usage="моя выписка",
                    desc="Последние 10 записанных операций с граммами, только в личке"))
async def cmd_my_statement(message: Message, **kw):
    uid = await _private_user(message, "моя выписка")
    if uid is None:
        return
    rows = await db.fetchall(
        "SELECT action, amount, ts FROM log WHERE user_id = ? AND "
        f"{_GRAMS_LOG} ORDER BY id DESC LIMIT 10",
        (uid,),
    )
    if not rows:
        return await message.reply("🧾 В журнале пока нет записанных операций с граммами.")
    lines = []
    for row in rows:
        key = str(row["action"] or "Операция")
        action = html.escape(_ACTION_NAMES.get(key, key.replace("_", " ")[:60]))
        stamp = datetime.fromtimestamp(row["ts"], _MSK).strftime("%d.%m %H:%M") if row["ts"] else "время не записано"
        lines.append(f"{stamp} · {action} · <b>{_signed(int(row['amount']))}</b>")
    await message.reply("🧾 <b>Твоя выписка по граммам</b> (МСК)\n\n" + "\n".join(lines) + f"\n\n<i>{_LOG_NOTE}</i>")


@router.message(Cmd("оборот граммов", section=_ECONOMY, usage="оборот граммов [7 или 30]",
                    desc="Приход, расход и итог по журналу за 7 или 30 дней"))
async def cmd_grams_turnover(message: Message, args: str = "", **kw):
    uid = await _private_user(message, "оборот граммов")
    if uid is None:
        return
    period = args.strip() or "7"
    if period not in {"7", "30"}:
        return await message.reply("Период: <code>оборот граммов 7</code> или <code>оборот граммов 30</code>.")
    now = int(time.time())
    cutoff = now - int(period) * 86400
    income = expense = entries = 0
    # SQLite's SUM can overflow on several legitimate large transactions.
    async with db.conn().execute(
        f"SELECT amount FROM log WHERE user_id = ? AND ts >= ? AND ts <= ? AND {_GRAMS_LOG}",
        (uid, cutoff, now),
    ) as cursor:
        async for record in cursor:
            amount = int(record["amount"])
            income += max(0, amount)
            expense += max(0, -amount)
            entries += 1
    await message.reply(
        f"📊 <b>Оборот граммов за {period} дн.</b>\n\n"
        f"Приход: <b>+{_num(income)}</b>\nРасход: <b>−{_num(expense)}</b>\n"
        f"Итог по журналу: <b>{_signed(income-expense)}</b>\nЗаписей: {_num(entries)}\n\n<i>{_LOG_NOTE}</i>"
    )


def _card_biz(row: dict, price: int) -> str:
    name = html.escape(row["name"])
    return f"<b>{name}</b> · {_num(price)} 🪙 · {_num(row['income_per_hour'])} 🪙/ч до налогов"


@router.message(Cmd("бизнес бюджет", section=_ECONOMY, usage="бизнес бюджет [сумма]",
                    desc="Подобрать новые предприятия по уровню и бюджету"))
async def cmd_business_budget(message: Message, args: str = "", **kw):
    uid = await _private_user(message, "бизнес бюджет")
    if uid is None:
        return
    wallet = await db.fetchone("SELECT balance FROM users WHERE user_id = ?", (uid,))
    balance = max(0, int(wallet["balance"] or 0)) if wallet else 0
    args = args.strip()
    budget = (parse_money(args, balance=balance) if len(args) <= 24 else None) if args else balance
    if budget is None or budget < 0:
        return await message.reply("Укажи сумму, например <code>бизнес бюджет 50000</code>, или оставь пустой для подбора по балансу.")
    # Do not call get_game_profile(): it may provision a user as a side effect.
    player = await db.fetchone("SELECT xp FROM game_stats WHERE user_id = ?", (uid,))
    level, _, _ = db._calc_game_lvl(int(player["xp"] or 0) if player else 0)
    owned_rows = await db.fetchall("SELECT biz_key FROM user_businesses WHERE user_id = ? AND count > 0", (uid,))
    owned = {row["biz_key"] for row in owned_rows}
    eligible = []
    for key, row in BUSINESS_TYPES.items():
        if key in owned or row["req_lvl"] > level or row["income_per_hour"] <= 0:
            continue
        price, _ = get_market_price(key, is_sell=False)
        if 0 < price <= budget:
            eligible.append((Fraction(price, row["income_per_hour"]), price, row["id"], row))
    eligible.sort(key=lambda pick: pick[:3])
    header = f"🏢 <b>Бизнес по бюджету</b>\nЛимит: {_num(budget)} 🪙 · Уровень: {level}"
    if not eligible:
        return await message.reply(header + "\n\nПо этому бюджету и уровню нет новых доступных предприятий.")
    picks = "\n".join(f"{i}. {_card_biz(row, price)}" for i, (_, price, _, row) in enumerate(eligible[:5], 1))
    await message.reply(
        f"{header}\nДоступно вариантов: {len(eligible)}\n\n{picks}\n\n"
        f"<i>Сортировка по цене относительно базового дохода. Налоги, сбор выручки и бонусы не учтены.</i>"
    )


@router.message(Cmd("сравнение предприятий", section=_ECONOMY, usage="сравнение предприятий [название] | [название]",
                    desc="Сравнить цены, доход, вместимость, налог и уровень двух предприятий"))
async def cmd_business_compare(message: Message, args: str = "", **kw):
    if not await topic_ok(message):
        return
    selected = args.split("|") if len(args) <= 120 else ()
    if len(selected) != 2 or not all(item.strip() for item in selected):
        return await message.reply("Пример: <code>сравнение предприятий ферма | кофейня</code>.")
    businesses = [find_business_by_alias(item.strip()) for item in selected]
    if any(not key or not row for key, row in businesses):
        return await message.reply("Одно из предприятий не найдено. Проверь названия в команде <code>бизнесы</code>.")
    if businesses[0][0] == businesses[1][0]:
        return await message.reply("Укажи два разных предприятия.")
    lines = []
    for key, row in businesses:
        price, _ = get_market_price(key, is_sell=False)
        lines.append(
            f"{_card_biz(row, price)}\n"
            f"Лимит накопления: {_num(row['capacity_limit'])} 🪙 · Налог: {row['tax_rate']:.2%} · Уровень: {row['req_lvl']}"
        )
    await message.reply("⚖️ <b>Сравнение предприятий</b>\n\n" + "\n\n".join(lines) + "\n\n<i>Цены на момент запроса, характеристики без улучшений.</i>")


@router.message(Cmd("активность по дням", section=_STATS, usage="активность по дням",
                    desc="Успешные команды за семь календарных дней, только в личке"))
async def cmd_daily_activity(message: Message, **kw):
    uid = await _private_user(message, "активность по дням")
    if uid is None:
        return
    start = datetime.now(_MSK).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)
    rows = await db.fetchall(
        "SELECT substr(dt,1,10) AS day, COUNT(*) AS cnt FROM bot_diagnostics "
        "WHERE user_id = ? AND ts >= ? AND ts < ? AND event_type = 'cmd' AND status = 'ok' "
        "GROUP BY substr(dt,1,10)",
        (uid, int(start.timestamp()), int((start + timedelta(days=7)).timestamp())),
    )
    counts = {row["day"]: row["cnt"] for row in rows}
    lines = []
    for index in range(7):
        day = (start + timedelta(days=index)).date()
        lines.append(f"{day:%d.%m} · <b>{_num(counts.get(day.isoformat(), 0))}</b>")
    await message.reply(
        "📅 <b>Успешные команды по дням</b> (МСК)\n\n"
        + "\n".join(lines) + "\n\n<i>По записям диагностики. Обычные сообщения и ошибки не учитываются.</i>"
    )
