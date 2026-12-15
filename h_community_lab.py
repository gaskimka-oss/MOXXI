"""Lightweight, chat-local player utilities for MOXXI."""
from __future__ import annotations

import html
import re
import time

from aiogram import Router
from aiogram.types import Message

import db
from core_registry import Cmd

router = Router(name="community_lab")
S_SOCIAL = 45
S_TELEGRAM = 32
_TTL = 3600
_REPOST_AFTER = 60
_TOPICS = {
    "любое": "Любое занятие",
    "квесты": "Квесты",
    "рыбалка": "Рыбалка",
    "клан": "Клан",
    "рейд": "Рейд",
    "дуэли": "Дуэли",
}
_GROUP_TYPES = ("group", "supergroup")


def _message_url(chat, message_id: int) -> str | None:
    if chat.type not in _GROUP_TYPES or not isinstance(message_id, int) or message_id < 1:
        return None
    username = getattr(chat, "username", None)
    if username and re.fullmatch(r"[A-Za-z0-9_]{3,32}", username):
        return f"https://t.me/{username}/{message_id}"
    uid = str(chat.id)
    if chat.type == "supergroup" and uid.startswith("-100") and uid[4:].isdigit():
        return f"https://t.me/c/{uid[4:]}/{message_id}"
    return None


async def _ensure_board() -> None:
    await db.execute("""
        CREATE TABLE IF NOT EXISTS community_partner_posts (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            label TEXT NOT NULL,
            goal TEXT NOT NULL,
            message_id INTEGER NOT NULL,
            posted_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            PRIMARY KEY (chat_id, user_id)
        )
    """)
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_partner_expiry
        ON community_partner_posts (expires_at)
    """)


def _signed_in_player(message: Message):
    user = message.from_user
    return user if user and not user.is_bot and not message.sender_chat else None


def _goal_hint(command: str) -> str:
    allowed = ", ".join(_TOPICS)
    return f"Варианты цели: {allowed}.\nНапример: <code>{command} квесты</code>."


@router.message(Cmd("ищу напарника", section=S_SOCIAL, group_only=True,
                    usage="ищу напарника [цель]", desc="Объявление о поиске напарника в этом чате на 1 час"))
async def cmd_seek_partner(message: Message, args: str = "", **kw):
    if message.chat.type not in _GROUP_TYPES:
        return
    user = _signed_in_player(message)
    if not user:
        return await message.reply("Объявление можно создать только со своего аккаунта.")
    goal = args.strip().casefold() or "любое"
    if goal not in _TOPICS:
        return await message.reply(_goal_hint("ищу напарника"))

    await _ensure_board()
    now = int(time.time())
    await db.execute("DELETE FROM community_partner_posts WHERE expires_at<=? AND posted_at<=?",
                     (now, now - _REPOST_AFTER))
    label = " ".join(user.full_name.split())[:64] or str(user.id)
    cursor = await db.execute(
        "INSERT INTO community_partner_posts "
        "(chat_id,user_id,label,goal,message_id,posted_at,expires_at) VALUES (?,?,?,?,?,?,?) "
        "ON CONFLICT(chat_id,user_id) DO UPDATE SET label=excluded.label,goal=excluded.goal,"
        "message_id=excluded.message_id,posted_at=excluded.posted_at,expires_at=excluded.expires_at "
        "WHERE community_partner_posts.posted_at<=?",
        (message.chat.id, user.id, label, goal, message.message_id, now, now + _TTL, now - _REPOST_AFTER),
    )
    if cursor.rowcount == 0:
        return await message.reply("Твоё объявление уже на доске. Обновить его можно через минуту.")
    await message.reply(
        f"🤝 <b>{html.escape(label)} ищет напарника</b>\n"
        f"Цель: <b>{_TOPICS[goal]}</b>. Объявление видно в этом чате 1 час.\n"
        f"Список: <code>напарники</code> · Снять: <code>не ищу напарника</code>."
    )


@router.message(Cmd("напарники", section=S_SOCIAL, group_only=True,
                    usage="напарники [цель]", desc="Активные объявления напарников только из этой беседы"))
async def cmd_partner_board(message: Message, args: str = "", **kw):
    if message.chat.type not in _GROUP_TYPES:
        return
    goal = args.strip().casefold()
    if goal and goal not in _TOPICS:
        return await message.reply(_goal_hint("напарники"))
    await _ensure_board()
    now = int(time.time())
    rows = await db.fetchall(
        "SELECT label,goal,message_id,expires_at FROM community_partner_posts "
        "WHERE chat_id=? AND expires_at>? AND (?='' OR goal=? OR goal='любое') "
        "ORDER BY posted_at DESC,user_id ASC LIMIT 12",
        (message.chat.id, now, goal, goal),
    )
    if not rows:
        return await message.reply("Пока никто не ищет напарника по этому запросу. Начни с <code>ищу напарника</code>.")
    lines = ["🤝 <b>Кто ищет напарника в этой беседе</b>"]
    for row in rows:
        label = html.escape(row["label"])
        category = _TOPICS.get(row["goal"], "Другое")
        url = _message_url(message.chat, row["message_id"])
        linked = f'<a href="{url}">{label}</a>' if url else label
        minutes = (row["expires_at"] - now + 59) // 60
        lines.append(f"• {linked} — {category} · ещё {minutes} мин.")
    await message.reply("\n".join(lines), disable_web_page_preview=True)


@router.message(Cmd("не ищу напарника", section=S_SOCIAL, group_only=True,
                    usage="не ищу напарника", desc="Убрать своё объявление из доски текущей беседы"))
async def cmd_remove_partner(message: Message, args: str = "", **kw):
    if message.chat.type not in _GROUP_TYPES:
        return
    user = _signed_in_player(message)
    if not user:
        return await message.reply("Объявление можно снять только со своего аккаунта.")
    if args.strip():
        return await message.reply("Чтобы снять своё объявление, напиши <code>не ищу напарника</code> без аргументов.")
    await _ensure_board()
    now = int(time.time())
    cursor = await db.execute(
        "UPDATE community_partner_posts SET expires_at=? WHERE chat_id=? AND user_id=? AND expires_at>?",
        (now, message.chat.id, user.id, now),
    )
    if cursor.rowcount:
        return await message.reply("✅ Твоё объявление снято с доски этой беседы.")
    await message.reply("У тебя нет активного объявления в этой беседе.")


def _quoted_id(message: Message) -> int | None:
    reply = message.reply_to_message
    if not reply or reply.chat.id != message.chat.id or reply.message_id <= 1:
        return None
    if reply.message_id == message.message_thread_id or any(
        getattr(reply, field, None) is not None
        for field in ("forum_topic_created", "forum_topic_edited", "forum_topic_closed", "forum_topic_reopened")
    ):
        return None
    return reply.message_id


@router.message(Cmd("ссылка сообщения", section=S_TELEGRAM, group_only=True,
                    usage="ссылка сообщения (ответом)", desc="Ссылка на сообщение из текущей беседы"))
async def cmd_link_message(message: Message, args: str = "", **kw):
    source_id = None if args.strip() else _quoted_id(message)
    if not source_id:
        return await message.reply("Напиши <code>ссылка сообщения</code> ответом на сообщение в этой беседе.")
    url = _message_url(message.chat, source_id)
    if not url:
        return await message.reply("В этой группе нет прямых ссылок на отдельные сообщения.")
    await message.reply(f'🔗 <a href="{url}">Открыть сообщение</a>\n<code>{url}</code>',
                        disable_web_page_preview=True)


@router.message(Cmd("ссылка темы", section=S_TELEGRAM, group_only=True,
                    usage="ссылка темы", desc="Ссылка на текущую тему Telegram-форума"))
async def cmd_link_topic(message: Message, args: str = "", **kw):
    if args.strip():
        return await message.reply("Напиши <code>ссылка темы</code> без аргументов в нужной теме.")
    if not getattr(message.chat, "is_forum", False):
        return await message.reply("Эта команда работает в беседах с темами.")
    topic_id = message.message_thread_id or 1
    url = _message_url(message.chat, topic_id)
    if not url:
        return await message.reply("В этой беседе не удалось построить ссылку на тему.")
    await message.reply(f'🧵 <a href="{url}">Открыть тему</a>\n<code>{url}</code>',
                        disable_web_page_preview=True)
