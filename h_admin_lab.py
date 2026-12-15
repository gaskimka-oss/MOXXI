"""Read-only, private moderation dashboards for the current Telegram group."""
from __future__ import annotations

import html
import time
from datetime import datetime, timezone

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

import db
from core_registry import Cmd

router = Router(name="admin_lab")
SECTION = 34
DAY = 86400
KINDS = {"warn": "Варн", "mute": "Мут", "ban": "Бан", "kick": "Кик"}


def _safe(value, limit=120):
    raw = " ".join(str(value or "").split())
    return html.escape(raw[:limit] + ("…" if len(raw) > limit else ""))


def _kind(value):
    return KINDS.get(value) or _safe(value, 28) or "Другая мера"


def _when(ts):
    if not ts:
        return "время не записано"
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%d.%m %H:%M UTC")


def _person(uid, name=None):
    if not uid or int(uid) <= 0:
        return "автомодерация"
    return f'<a href="tg://user?id={int(uid)}">{_safe(name, 70) or f"ID {int(uid)}"}</a>'


async def _scope(message: Message, bot: Bot):
    actor = message.from_user
    if message.chat.type not in {"group", "supergroup"} or message.sender_chat or not actor or actor.is_bot:
        # Anonymous, channel and private updates cannot select a moderation scope.
        return None
    cid = message.chat.id
    try:
        live = await bot.get_chat_member(cid, actor.id)
    except TelegramAPIError:
        await message.reply("🔒 Не удалось проверить права в этой беседе.")
        return None
    if live.status not in {"administrator", "creator"}:
        is_member = live.status == "member" or (live.status == "restricted" and getattr(live, "is_member", False))
        if not is_member:
            await message.reply("🔒 Команда доступна действующим модераторам этой беседы (ранг 2+).")
            return None
        rank = await db.fetchone(
            "SELECT MAX(rank) AS rank FROM ("
            "SELECT rank FROM ranks WHERE chat_id=? AND user_id=? UNION ALL "
            "SELECT rank FROM staff WHERE chat_id=? AND user_id=? AND left_chat=0)",
            (cid, actor.id, cid, actor.id),
        )
        if not rank or int(rank["rank"] or 0) < 2:
            await message.reply("🔒 Команда доступна действующим модераторам этой беседы (ранг 2+).")
            return None
    return cid, actor.id


async def _send(message: Message, bot: Bot, actor_id: int, title: str, items):
    header = f"<b>{title}</b>\nЧат: {_safe(message.chat.title or message.chat.id, 100)}\n\n"
    text = header + "\n".join(items)
    try:
        await bot.send_message(actor_id, text, parse_mode="HTML", protect_content=True,
                               disable_web_page_preview=True)
    except TelegramAPIError:
        await message.reply("📩 Не удалось отправить отчёт. Откройте личку с ботом, нажмите /start и повторите команду.")
        return
    await message.reply("📩 Отчёт отправлен вам в личку.")


def _windows(now=None):
    now = int(time.time()) if now is None else now
    return now - 14 * DAY, now - 7 * DAY, now


@router.message(Cmd("сроки модерации", section=SECTION, rank=2, group_only=True,
                    desc="Истекающие в следующие 72 часа муты и баны"))
async def cmd_moderation_deadlines(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    now = int(time.time())
    rows = await db.fetchall(
        "SELECT s.kind,s.user_id,s.until,u.first_name FROM ("
        "SELECT 'mute' AS kind,user_id,until FROM mutes WHERE chat_id=? AND until>? AND until<=? "
        "UNION ALL SELECT 'ban',user_id,until FROM bans WHERE chat_id=? AND until>? AND until<=?"
        ") s LEFT JOIN users u ON u.user_id=s.user_id ORDER BY s.until,s.kind,s.user_id LIMIT 10",
        (cid, now, now + 3 * DAY, cid, now, now + 3 * DAY),
    )
    items = ["Следующие 72 часа, максимум 10 записей:"]
    items += [f"• {_kind(r['kind'])}: {_person(r['user_id'], r['first_name'])} — {_when(r['until'])}"
              for r in rows] or ["Нет истекающих ограничений."]
    await _send(message, bot, actor, "⏳ Сроки модерации", items)


@router.message(Cmd("пробелы доказательств", section=SECTION, rank=2, group_only=True,
                    desc="Недавние модерационные записи без сохранённого исходного сообщения"))
async def cmd_evidence_gaps(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    _, since, now = _windows()
    rows = await db.fetchall(
        "SELECT p.id,p.kind,p.reason,p.user_id,p.ts,u.first_name FROM punishments p "
        "LEFT JOIN users u ON u.user_id=p.user_id WHERE p.chat_id=? AND p.ts>=? AND p.ts<=? "
        "AND COALESCE(p.evidence_msg_id,0)<=0 AND TRIM(COALESCE(p.evidence_text,''))='' "
        "ORDER BY p.ts DESC,p.id DESC LIMIT 8",
        (cid, since, now),
    )
    items = ["За 7 дней, максимум 8 записей. Причина в журнале не считается доказательством."]
    items += [f"• #{r['id']} {_kind(r['kind'])}, {_person(r['user_id'], r['first_name'])}, "
              f"{_when(r['ts'])}\n  Причина: {_safe(r['reason'], 95) or 'не указана'}" for r in rows] or [
        "Нет недавних записей без сохранённого исходного сообщения.",
    ]
    await _send(message, bot, actor, "🔎 Пробелы доказательств", items)


@router.message(Cmd("снятые наказания", section=SECTION, rank=2, group_only=True,
                    desc="Кто и когда снял наказания за последние семь дней"))
async def cmd_lifted_punishments(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    _, since, now = _windows()
    rows = await db.fetchall(
        "SELECT s.punish_id,s.target_id,s.lifted_by,s.kind,s.ts,"
        "COALESCE(s.target_name,u.first_name) AS target_name,"
        "COALESCE(s.lifted_name,a.first_name) AS lifted_name FROM ("
        "SELECT l.punish_id,l.target_id,l.lifted_by,l.kind,l.ts,l.target_name,l.lifted_name "
        "FROM lift_log l WHERE l.chat_id=? AND l.ts>=? AND l.ts<=? "
        "UNION ALL SELECT p.id,p.user_id,p.lifted_by,p.kind,p.lifted_ts,NULL,NULL "
        "FROM punishments p WHERE p.chat_id=? AND p.lifted_ts>=? AND p.lifted_ts<=? "
        "AND NOT EXISTS(SELECT 1 FROM lift_log l WHERE l.chat_id=p.chat_id AND l.punish_id=p.id)"
        ") s LEFT JOIN users u ON u.user_id=s.target_id LEFT JOIN users a ON a.user_id=s.lifted_by "
        "ORDER BY s.ts DESC,s.punish_id DESC LIMIT 8",
        (cid, since, now, cid, since, now),
    )
    items = ["За 7 дней, максимум 8 записей:"]
    items += [f"• {_kind(r['kind'])}: {_person(r['target_id'], r['target_name'])} — {_when(r['ts'])}\n"
              f"  Снял: {_person(r['lifted_by'], r['lifted_name'])}" for r in rows] or [
        "Нет записей о снятии наказаний.",
    ]
    await _send(message, bot, actor, "↩️ Снятые наказания", items)


@router.message(Cmd("пульс модерации", section=SECTION, rank=2, group_only=True,
                    desc="Число записанных мер за семь дней против предыдущих семи"))
async def cmd_moderation_pulse(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    before, since, now = _windows()
    rows = await db.fetchall(
        "SELECT kind,SUM(CASE WHEN ts>=? THEN 1 ELSE 0 END) AS recent,"
        "SUM(CASE WHEN ts<? THEN 1 ELSE 0 END) AS prior FROM punishments "
        "WHERE chat_id=? AND ts>=? AND ts<=? GROUP BY kind ORDER BY kind LIMIT 16",
        (since, since, cid, before, now),
    )
    items = ["Записи журнала: последние 7 дней → предыдущие 7 дней."]
    items += [f"• {_kind(r['kind'])}: <b>{r['recent']}</b> сейчас / {r['prior']} раньше "
              f"({r['recent'] - r['prior']:+d})" for r in rows] or ["За 14 дней записей нет."]
    await _send(message, bot, actor, "📈 Пульс модерации", items)


@router.message(Cmd("источники мер", section=SECTION, rank=2, group_only=True,
                    desc="Разбивка на ручные и автоматические меры по типам за 7 дней"))
async def cmd_moderation_sources(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    _, since, now = _windows()
    rows = await db.fetchall(
        "SELECT kind,SUM(CASE WHEN by_id>0 THEN 1 ELSE 0 END) AS manual,"
        "SUM(CASE WHEN by_id=0 THEN 1 ELSE 0 END) AS automatic,"
        "SUM(CASE WHEN by_id IS NULL OR by_id<0 THEN 1 ELSE 0 END) AS unknown "
        "FROM punishments WHERE chat_id=? AND ts>=? AND ts<=? GROUP BY kind ORDER BY kind LIMIT 16",
        (cid, since, now),
    )
    items = ["За 7 дней: модератор / автомод / не указан источник."]
    items += [f"• {_kind(r['kind'])}: <b>{r['manual']}</b> / {r['automatic']} / {r['unknown']}"
              for r in rows] or ["Записей нет."]
    await _send(message, bot, actor, "🧭 Источники мер", items)


@router.message(Cmd("очередь офлайн", section=SECTION, rank=2, group_only=True,
                    desc="Ожидающие наказания, для которых пока не найден ID участника"))
async def cmd_offline_queue(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    rows = await db.fetchall(
        "SELECT username,kind,reason,ts FROM pending_punishments "
        "WHERE chat_id=? ORDER BY ts,id LIMIT 8", (cid,),
    )
    items = ["Ожидают сопоставления имени с ID. Не применены. Показано не больше 8 самых старых."]
    items += [f"• @{_safe(r['username'], 32)} — {_kind(r['kind'])}, {_when(r['ts'])}\n"
              f"  Причина: {_safe(r['reason'], 95) or 'не указана'}" for r in rows] or ["Очередь пуста."]
    await _send(message, bot, actor, "🕓 Очередь офлайн", items)


@router.message(Cmd("часы модерации", section=SECTION, rank=2, group_only=True,
                    desc="В какие часы чаще всего фиксировались меры за последние 7 дней"))
async def cmd_moderation_hours(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    _, since, now = _windows()
    rows = await db.fetchall(
        "SELECT CAST(strftime('%H',ts,'unixepoch') AS INTEGER)/4 AS block,COUNT(*) AS total "
        "FROM punishments WHERE chat_id=? AND ts>=? AND ts<=? GROUP BY block",
        (cid, since, now),
    )
    blocks = {r["block"]: r["total"] for r in rows}
    items = ["Распределение записанных мер за 7 дней, UTC. Это не рейтинг модераторов."]
    items.extend(f"• {i * 4:02d}:00–{i * 4 + 3:02d}:59 — <b>{blocks.get(i, 0)}</b>" for i in range(6))
    await _send(message, bot, actor, "🕒 Часы модерации", items)


@router.message(Cmd("сверка санкций", section=SECTION, rank=2, group_only=True,
                    desc="Совпадают ли активные муты и баны в базе с Telegram"))
async def cmd_sanction_check(message: Message, bot: Bot, **kw):
    scope = await _scope(message, bot)
    if scope is None:
        return
    cid, actor = scope
    now = int(time.time())
    rows = await db.fetchall(
        "SELECT s.kind,s.user_id,u.first_name FROM ("
        "SELECT 'mute' AS kind,user_id,ts FROM mutes WHERE chat_id=? AND (COALESCE(until,0)=0 OR until>?) "
        "UNION ALL SELECT 'ban',user_id,ts FROM bans WHERE chat_id=? AND (COALESCE(until,0)=0 OR until>?)"
        ") s LEFT JOIN users u ON u.user_id=s.user_id ORDER BY s.ts DESC,s.kind,s.user_id LIMIT 6",
        (cid, now, cid, now),
    )
    items = ["Статус шести последних активных записей из базы. Ничего не меняет."]
    if not rows:
        items.append("Активных ограничений в базе нет.")
    for row in rows:
        try:
            live = await bot.get_chat_member(cid, int(row["user_id"]))
            if row["kind"] == "ban":
                status = "✅ Подтверждён" if live.status == "kicked" else "⚠️ Не подтверждён"
            elif live.status in {"left", "kicked"} or (live.status == "restricted" and not getattr(live, "is_member", False)):
                status = "❔ Участника сейчас нет в чате"
            elif live.status == "restricted" and getattr(live, "can_send_messages", None) is False:
                status = "✅ Подтверждён"
            else:
                status = "⚠️ Не подтверждён"
        except TelegramAPIError:
            status = "❔ Не удалось проверить в Telegram"
        items.append(f"• {_kind(row['kind'])}: {_person(row['user_id'], row['first_name'])} — {status}")
    await _send(message, bot, actor, "🔍 Сверка санкций", items)
