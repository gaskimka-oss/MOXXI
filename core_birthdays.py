"""Chat-scoped opt-in birthdays, delivered at midnight Moscow time."""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime, time, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
from utils import mention_id

MSK = timezone(timedelta(hours=3), "MSK")
GROUPS = {"group", "supergroup"}
PAGE = 20
_LOG = logging.getLogger(__name__)
_CHEER_LOCK = asyncio.Lock()


def _now() -> datetime:
    return datetime.now(MSK)


def _date_parts(value: str) -> tuple[int, int, int | None] | None:
    match = re.fullmatch(r"([0-9]{1,2})\s*([./-])\s*([0-9]{1,2})(?:\s*\2\s*([0-9]{4}))?", value.strip())
    if not match:
        return None
    day, _, month, year_text = match.groups()
    day_i, month_i = int(day), int(month)
    year = int(year_text) if year_text else None
    try:
        # Without a birth year, allow Feb 29 for annual reminders.
        entered = date(year if year is not None else 2000, month_i, day_i)
    except ValueError:
        return None
    if year is not None and entered > _now().date():
        return None
    return day_i, month_i, year


def _next_birthday(today: date, day: int, month: int) -> date | None:
    for year in range(today.year, min(today.year + 9, 10000)):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if candidate >= today:
            return candidate
    return None


def _actor(message: Message):
    user = message.from_user
    return user if user and not user.is_bot and message.sender_chat is None else None


async def forget_birthday(chat_id: int, user_id: int) -> bool:
    cursor = await db.execute("DELETE FROM chat_birthdays WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    return bool(cursor.rowcount > 0)


async def _member(bot: Bot, chat_id: int, user_id: int):
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError:
        # Missing rights, Telegram errors and network outages are not proof of departure.
        return None
    if member.status in {"left", "kicked"} or (member.status == "restricted" and not member.is_member):
        return False
    return member


async def set_birthday(message: Message, args: str = "", **kw):
    if message.chat.type not in GROUPS:
        return await message.reply("🎂 Напиши <code>+др ДД.ММ</code> именно в той беседе, где хочешь поздравления.")
    user = _actor(message)
    if not user:
        return
    chat_id = message.chat.id
    if kw.get("cmd_name") != "+др":
        row = await db.fetchone("SELECT day, month FROM chat_birthdays WHERE chat_id=? AND user_id=?", (chat_id, user.id))
        if row:
            return await message.reply(f"🎂 Твой день рождения в этой беседе: <b>{row['day']:02d}.{row['month']:02d}</b>. Изменить: <code>+др ДД.ММ</code>.")
    elif parsed := _date_parts(args):
        day, month, year = parsed
        await db.execute(
            "INSERT INTO chat_birthdays (chat_id,user_id,day,month,birth_year) VALUES (?,?,?,?,?) "
            "ON CONFLICT(chat_id,user_id) DO UPDATE SET day=excluded.day, month=excluded.month, "
            "birth_year=excluded.birth_year",
            (chat_id, user.id, day, month, year),
        )
        return await message.reply(
            f"🎂 Записал <b>{day:02d}.{month:02d}</b> только для этой беседы. "
            + ("Год тоже сохранён, но бот не выводит его. " if year is not None else "")
            + "Поздравление появится в 00:00 по Москве. Убрать дату: <code>-др</code>."
        )
    return await message.reply(
        "🎂 Напиши <code>+др 15.08</code> или <code>+др 15.08.2005</code>. "
        "Год необязателен: бот не показывает его в списке и поздравлении. "
        "29 февраля поздравляем только в високосные годы."
    )


async def remove_birthday(message: Message, args: str = "", **kw):
    if message.chat.type not in GROUPS or not (user := _actor(message)):
        return
    if args.strip():
        return await message.reply("🎂 Команда <code>-др</code> без аргументов убирает только твою дату в этой беседе.")
    removed = await forget_birthday(message.chat.id, user.id)
    return await message.reply("🎂 Убрал твою дату в этой беседе." if removed else "Твоей даты в этой беседе нет.")


async def list_birthdays(message: Message, bot: Bot, args: str = "", **kw):
    if message.chat.type not in GROUPS:
        return await message.reply("🎂 Команда <code>др лист</code> работает внутри беседы.")
    if args and not re.fullmatch(r"[1-9][0-9]{0,3}", args.strip()):
        return await message.reply("🎂 Используй <code>др лист</code> или <code>др лист 2</code>.")
    page = int(args) if args else 1
    chat_id = message.chat.id
    rows = await db.fetchall("SELECT user_id,day,month FROM chat_birthdays WHERE chat_id=?", (chat_id,))
    today = _now().date()
    ordered = []
    for row in rows:
        day, month = row["day"], row["month"]
        if next_day := _next_birthday(today, day, month):
            ordered.append((next_day, row["user_id"], day, month))
    ordered.sort()
    candidates = ordered[(page - 1) * PAGE:page * PAGE]
    lines = []
    uncertain = False
    for _, uid, day, month in candidates:
        member = await _member(bot, chat_id, uid)
        if member is False:
            await forget_birthday(chat_id, uid)
        elif member is None:
            uncertain = True
        else:
            lines.append(f"• <b>{day:02d}.{month:02d}</b> · {mention_id(uid, member.user.full_name)}")
    if not lines:
        lines.append("Здесь нет подтверждённых записей. Добавить свою: <code>+др ДД.ММ</code>.")
    if len(ordered) > page * PAGE:
        lines.append(f"Дальше: <code>др лист {page+1}</code>")
    if uncertain:
        lines.append("<i>Не удалось проверить часть участников; их даты временно не видны.</i>")
    return await message.reply("🎂 <b>Дни рождения этой беседы</b>\n\n" + "\n".join(lines))




def _cheer_keyboard(year: int, uid: int, count: int = 0) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=f"🎉 Поздравить · {count}" if count else "🎉 Поздравить",
            callback_data=f"chat_birthday:{year}:{uid}",
        )
    ]])


def _announcement(uid: int, name: str, count: int = 0) -> str:
    text = (
        f"🎂 <b>Сегодня день рождения у {mention_id(uid, name)}!</b>\n\n"
        "Нажми «Поздравить», чтобы добавить своё поздравление. 🎉"
    )
    if count:
        text += f"\n\n💛 <b>Поздравления от беседы:</b> {count}"
    return text


async def _is_registered_today(chat_id: int, uid: int, today: date) -> bool:
    row = await db.fetchone(
        "SELECT 1 FROM chat_birthdays WHERE chat_id=? AND user_id=? AND day=? AND month=?",
        (chat_id, uid, today.day, today.month),
    )
    return row is not None


async def cheer_birthday(call: CallbackQuery, bot: Bot):
    message = call.message
    fields = (call.data or "").split(":")
    if (
        len(fields) != 3 or not isinstance(message, Message)
        or message.chat.type not in GROUPS or call.from_user.is_bot
        or not re.fullmatch(r"[0-9]{4}", fields[1])
        or not re.fullmatch(r"[1-9][0-9]{0,18}", fields[2])
    ):
        return await call.answer()
    year, uid = int(fields[1]), int(fields[2])
    if uid > 2**63 - 1:
        return await call.answer()
    today = _now().date()
    chat_id = message.chat.id
    if year != today.year or not await _is_registered_today(chat_id, uid, today):
        return await call.answer("Это поздравление уже закрыто.", show_alert=True)
    row = await db.fetchone(
        "SELECT message_id FROM chat_birthday_posts WHERE chat_id=? AND user_id=? AND year=?",
        (chat_id, uid, year),
    )
    if not row or row["message_id"] != message.message_id:
        return await call.answer("Поздравить можно только в исходном сообщении.")
    if call.from_user.id == uid:
        return await call.answer("Сегодня поздравляют тебя! 🎂")
    target = await _member(bot, chat_id, uid)
    if target is False:
        await forget_birthday(chat_id, uid)
        return await call.answer("Именинника больше нет в этой беседе.")
    if not target or not await _member(bot, chat_id, call.from_user.id):
        return await call.answer("Сейчас не удалось подтвердить участников.", show_alert=True)

    async with _CHEER_LOCK:
        cursor = await db.execute(
            "INSERT OR IGNORE INTO chat_birthday_cheers (chat_id,user_id,year,by_id) "
            "SELECT ?,?,?,? WHERE EXISTS (SELECT 1 FROM chat_birthdays "
            "WHERE chat_id=? AND user_id=? AND day=? AND month=?)",
            (chat_id, uid, year, call.from_user.id, chat_id, uid, today.day, today.month),
        )
        count = await db.fetchone(
            "SELECT COUNT(*) AS n FROM chat_birthday_cheers WHERE chat_id=? AND user_id=? AND year=?",
            (chat_id, uid, year),
        )
        try:
            await message.edit_text(
                _announcement(uid, target.user.full_name, count["n"]),
                parse_mode="HTML",
                reply_markup=_cheer_keyboard(year, uid, count["n"]),
            )
        except TelegramAPIError:
            # The cheer is already durable. A later button press can refresh the count.
            pass
    return await call.answer("Поздравление добавлено! 🎉" if cursor.rowcount > 0 else "Ты уже поздравил или поздравление закрыто.")


async def announce_birthdays(bot: Bot, today: date) -> None:
    birthdays = await db.fetchall(
        "SELECT b.chat_id,b.user_id FROM chat_birthdays b "
        "WHERE b.day=? AND b.month=? AND NOT EXISTS ("
        "SELECT 1 FROM chat_birthday_posts p WHERE p.chat_id=b.chat_id AND p.user_id=b.user_id AND p.year=?)",
        (today.day, today.month, today.year),
    )
    for row in birthdays:
        chat_id, uid = row["chat_id"], row["user_id"]
        member = await _member(bot, chat_id, uid)
        if member is False:
            await forget_birthday(chat_id, uid)
        if not member:
            continue
        claim = await db.execute(
            "INSERT OR IGNORE INTO chat_birthday_posts (chat_id,user_id,year) "
            "SELECT ?,?,? WHERE EXISTS (SELECT 1 FROM chat_birthdays "
            "WHERE chat_id=? AND user_id=? AND day=? AND month=?)",
            (chat_id, uid, today.year, chat_id, uid, today.day, today.month),
        )
        if claim.rowcount != 1:
            continue
        try:
            sent = await bot.send_message(
                chat_id,
                _announcement(uid, member.user.full_name),
                parse_mode="HTML",
                reply_markup=_cheer_keyboard(today.year, uid),
            )
        except TelegramRetryAfter as exc:
            # Telegram explicitly rejected this request, so it is safe to retry.
            await db.execute(
                "DELETE FROM chat_birthday_posts WHERE chat_id=? AND user_id=? AND year=? AND message_id IS NULL",
                (chat_id, uid, today.year),
            )
            await asyncio.sleep(min(exc.retry_after, 60))
            continue
        except (TelegramForbiddenError, TelegramBadRequest):
            # Leave the claim in place; don't retry publishing in a blocked chat.
            _LOG.info("Telegram refused one birthday post.")
            continue
        except TelegramAPIError:
            # Ambiguous transport result: keep the claim to avoid a duplicate post.
            _LOG.warning("Birthday send was not confirmed; no blind retry.")
            continue
        await db.execute(
            "UPDATE chat_birthday_posts SET message_id=? WHERE chat_id=? AND user_id=? AND year=?",
            (sent.message_id, chat_id, uid, today.year),
        )


async def birthday_worker(bot: Bot) -> None:
    """Sleep to 00:00 Moscow time; retry known-safe temporary failures for five minutes."""
    while True:
        now = _now()
        if now.hour == 0 and now.minute < 5:
            try:
                await announce_birthdays(bot, now.date())
            except Exception:
                _LOG.exception("Birthday worker could not complete its pass.")
            await asyncio.sleep(10)
        else:
            tomorrow = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=MSK)
            await asyncio.sleep(max(1, (tomorrow - now).total_seconds()))

