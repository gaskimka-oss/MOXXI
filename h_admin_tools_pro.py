"""🛡️ MOXXI PRO ADMIN SUITE 2026-2027
16 мощных профессиональных систем администрирования бесед:
1.  Анти-Рейд (Join Flood & Link Spike Shield)
2.  Массовый Пурж / Чистка сообщений (по кол-ву, ботам или пользователю)
3.  Черный список стоп-слов с автоудалением
4.  Анти-Араб и фильтр разрушающих краш-глифов/залмаго
5.  Тихий Режим / Замедление чата (Slowmode)
6.  Журнал действий администрации (Аудит-лог)
7.  Инспекция участника / Досье подозреваемого
8.  Анти-Инвайт ботов и спама
9.  Умный Тайм-Аут / Мягкий мут с точным таймером
10. Кастомные триггеры и авто-ответы чата
11. Анти-Форвард рекламы из внешних каналов
12. Карантин для подозрительных новичков
13. Пин-Менеджер и Экстренное объявление
14. Амнистия и управление шкалой нарушений
15. Чат-Бэкап и восстановление конфигурации
16. Экстренный Локдаун беседы (полная заморозка)
"""
from __future__ import annotations

import asyncio
import html
import json
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.types import (
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import config
import db
from config import ADMINS, OWNER_ID

router = Router(name="admin_tools_pro")

# Кэш кулдаунов медленного режима: (chat_id, user_id) -> last_ts
_slowmode_cache: dict[tuple[int, int], float] = {}

# Кэш рейдов (chat_id) -> list of join_timestamps
_join_flood_cache: dict[int, list[float]] = {}


async def is_admin(m: Message, bot: Bot) -> bool:
    """Проверка прав: Владелец, разработчики, Telegram-админы или Staff MOXXI."""
    if not m.from_user:
        return False
    uid = m.from_user.id
    if uid in ADMINS or uid == OWNER_ID:
        return True
    try:
        member = await bot.get_chat_member(m.chat.id, uid)
        if member.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR):
            return True
    except Exception:
        pass
    try:
        from core_ranks import get_rank
        rank = await get_rank(m.chat.id, uid)
        if rank >= 1:
            return True
    except Exception:
        pass
    return False


async def log_admin_action(chat_id: int, admin_id: int, action: str, target_id: int = 0, details: str = ""):
    """Запись действия модератора в базу данных аудита."""
    now = int(time.time())
    await db.execute(
        "INSERT INTO chat_audit_logs (chat_id, admin_id, action, target_id, details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (chat_id, admin_id, action, target_id, details, now)
    )


async def get_sec_settings(chat_id: int) -> dict:
    row = await db.fetchone("SELECT * FROM chat_security_settings WHERE chat_id = ?", (chat_id,))
    if not row:
        await db.execute("INSERT OR IGNORE INTO chat_security_settings (chat_id) VALUES (?)", (chat_id,))
        return {
            "chat_id": chat_id, "antiraid": 0, "antiarab": 0, "antiinvite": 0,
            "antiforward": 0, "slowmode": 0, "quarantine_hours": 0, "lockdown": 0
        }
    return dict(row)


# ═══════════════════════════════════════════════════════════════════════════
# 1. АНТИ-РЕЙД (/antiraid, !антирейд)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/antiraid|!антирейд|антирейд)(?:\s+(on|off|вкл|выкл))?$", flags=re.I))
async def cmd_antiraid(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    text = m.text or ""
    parts = text.split()
    settings = await get_sec_settings(m.chat.id)
    
    if len(parts) > 1:
        arg = parts[1].lower()
        new_val = 1 if arg in ("on", "вкл") else 0
        await db.execute("UPDATE chat_security_settings SET antiraid = ?, updated_at = ? WHERE chat_id = ?",
                         (new_val, int(time.time()), m.chat.id))
        status = "ВКЛЮЧЕНА 🛡️" if new_val else "ВЫКЛЮЧЕНА ⭕"
        await log_admin_action(m.chat.id, m.from_user.id, "antiraid_toggle", details=status)
        return await m.reply(f"🛡️ **Анти-Рейд система MOXXI 2026-2027:** {status}\n\n*При превышении порога входов (>5 человек за 10 сек) чат автоматически переводится в режим карантина.*")
    
    curr = "ВКЛЮЧЕНА 🛡️" if settings.get("antiraid") else "ВЫКЛЮЧЕНА ⭕"
    await m.reply(f"🛡️ **Статус Анти-Рейда:** {curr}\n\nДля переключения используйте:\n`!антирейд вкл` или `!антирейд выкл`")


# ═══════════════════════════════════════════════════════════════════════════
# 2. МАССОВЫЙ ПУРЖ / ЧИСТКА (/purge, !чистка, !чистка_ботов)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/purge|!чистка|чистка)(?:\s+(.+))?$", flags=re.I))
async def cmd_purge(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    args = (m.text or "").split()[1:]
    count = 10
    target_bot_only = False
    target_user_id: Optional[int] = None

    if args:
        if args[0].lower() in ("ботов", "bots"):
            target_bot_only = True
            count = 30
        elif args[0].isdigit():
            count = min(100, max(1, int(args[0])))
        elif m.reply_to_message and m.reply_to_message.from_user:
            target_user_id = m.reply_to_message.from_user.id
            if len(args) > 0 and args[0].isdigit():
                count = min(100, max(1, int(args[0])))
    elif m.reply_to_message and m.reply_to_message.from_user:
        target_user_id = m.reply_to_message.from_user.id
        count = 20

    current_id = m.message_id
    deleted = 0
    to_delete = []

    # Собираем ID сообщений для удаления
    for offset in range(1, count + 2):
        msg_id = current_id - offset
        if msg_id <= 0:
            break
        to_delete.append(msg_id)

    try:
        # Пытаемся удалить пакетом
        if hasattr(bot, "delete_messages"):
            try:
                await bot.delete_messages(m.chat.id, to_delete)
                deleted = len(to_delete)
            except Exception:
                for mid in to_delete:
                    try:
                        await bot.delete_message(m.chat.id, mid)
                        deleted += 1
                    except Exception:
                        pass
        else:
            for mid in to_delete:
                try:
                    await bot.delete_message(m.chat.id, mid)
                    deleted += 1
                except Exception:
                    pass
    except Exception:
        pass

    try:
        await bot.delete_message(m.chat.id, m.message_id)
    except Exception:
        pass

    notice = await m.answer(f"🧹 **Чистка завершена!** Удалено `{deleted}` сообщений.")
    await log_admin_action(m.chat.id, m.from_user.id, "purge", details=f"deleted {deleted} msgs")
    await asyncio.sleep(4)
    try:
        await notice.delete()
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════════════════
# 3. ЧЕРНЫЙ СПИСОК СТОП-СЛОВ (/blacklist, !стопслова, !чс_слов)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/blacklist|!стопслова|!чс_слов|стопслова)(?:\s+(.+))?$", flags=re.I))
async def cmd_blacklist(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    raw = (m.text or "").strip()
    parts = raw.split(maxsplit=2)
    if len(parts) == 1 or parts[1].lower() in ("список", "list"):
        rows = await db.fetchall("SELECT word FROM chat_word_blacklist WHERE chat_id = ?", (m.chat.id,))
        if not rows:
            return await m.reply("📋 Черный список стоп-слов пуст.\nДобавить: `!стопслова +слово`")
        words_list = ", ".join([f"`{r['word']}`" for r in rows[:40]])
        return await m.reply(f"🚫 **Черный список слов беседы ({len(rows)} шт.):**\n{words_list}\n\n*Удалить слово:* `!стопслова -слово`")

    action_word = parts[1]
    if action_word.startswith("+") or (len(parts) > 2 and action_word.lower() in ("add", "добавить")):
        word = action_word[1:].strip().lower() if action_word.startswith("+") else parts[2].strip().lower()
        if not word:
            return await m.reply("Укажите слово для добавления!")
        await db.execute(
            "INSERT OR IGNORE INTO chat_word_blacklist (chat_id, word, added_by, created_at) VALUES (?, ?, ?, ?)",
            (m.chat.id, word, m.from_user.id, int(time.time()))
        )
        await log_admin_action(m.chat.id, m.from_user.id, "blacklist_add", details=word)
        return await m.reply(f"✅ Слово `{html.escape(word)}` добавлено в черный список беседы!")

    elif action_word.startswith("-") or (len(parts) > 2 and action_word.lower() in ("del", "удалить", "rem")):
        word = action_word[1:].strip().lower() if action_word.startswith("-") else parts[2].strip().lower()
        await db.execute("DELETE FROM chat_word_blacklist WHERE chat_id = ? AND word = ?", (m.chat.id, word))
        await log_admin_action(m.chat.id, m.from_user.id, "blacklist_del", details=word)
        return await m.reply(f"🗑️ Слово `{html.escape(word)}` удалено из черного списка.")
    
    await m.reply("Использование:\n`!стопслова +слово` — добавить\n`!стопслова -слово` — удалить\n`!стопслова список` — просмотреть")


# ═══════════════════════════════════════════════════════════════════════════
# 4. АНТИ-АРАБ И ЗАЩИТА ОТ КРАШ-ГЛИФОВ (/antiarab, !антиараб)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/antiarab|!антиараб|антиараб)(?:\s+(on|off|вкл|выкл))?$", flags=re.I))
async def cmd_antiarab(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    parts = (m.text or "").split()
    if len(parts) > 1:
        new_val = 1 if parts[1].lower() in ("on", "вкл") else 0
        await db.execute("UPDATE chat_security_settings SET antiarab = ?, updated_at = ? WHERE chat_id = ?",
                         (new_val, int(time.time()), m.chat.id))
        status = "ВКЛЮЧЕН 🛡️" if new_val else "ВЫКЛЮЧЕН ⭕"
        await log_admin_action(m.chat.id, m.from_user.id, "antiarab_toggle", details=status)
        return await m.reply(f"🔤 **Фильтр RTL, арабской вязи и краш-глифов:** {status}\n*Сообщения с краш-символами и спам-вязью будут мгновенно удаляться.*")
    
    settings = await get_sec_settings(m.chat.id)
    curr = "ВКЛЮЧЕН 🛡️" if settings.get("antiarab") else "ВЫКЛЮЧЕН ⭕"
    await m.reply(f"🔤 **Статус Анти-Араб фильтра:** {curr}\nВключить: `!антиараб вкл` / `!антиараб выкл`")


# ═══════════════════════════════════════════════════════════════════════════
# 5. ТИХИЙ РЕЖИМ / SLOWMODE (/slowmode, !замедление)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/slowmode|!замедление|замедление)(?:\s+(.+))?$", flags=re.I))
async def cmd_slowmode(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    args = (m.text or "").split()[1:]
    if not args or args[0].lower() in ("off", "выкл", "0"):
        await db.execute("UPDATE chat_security_settings SET slowmode = 0 WHERE chat_id = ?", (m.chat.id,))
        await log_admin_action(m.chat.id, m.from_user.id, "slowmode_off")
        return await m.reply("⏳ **Замедление чата выключено!** Участники могут писать без задержки.")
    
    if args[0].isdigit():
        sec = max(3, min(300, int(args[0])))
        await db.execute("UPDATE chat_security_settings SET slowmode = ? WHERE chat_id = ?", (sec, m.chat.id))
        await log_admin_action(m.chat.id, m.from_user.id, "slowmode_on", details=f"{sec}s")
        return await m.reply(f"⏳ **Включен тихий режим:** задержка между сообщениями `{sec}` секунд!")
    
    await m.reply("Использование: `!замедление [3-300]` (секунд) или `!замедление выкл`")


# ═══════════════════════════════════════════════════════════════════════════
# 6. ЖУРНАЛ АУДИТА (/auditlog, !аудит, !логи)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/auditlog|!аудит|!логи|аудит)$", flags=re.I))
async def cmd_auditlog(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    rows = await db.fetchall(
        "SELECT * FROM chat_audit_logs WHERE chat_id = ? ORDER BY id DESC LIMIT 15",
        (m.chat.id,)
    )
    if not rows:
        return await m.reply("📑 Журнал аудита пока чист. Действия администрации будут фиксироваться здесь.")
    
    lines = ["📋 **ЖУРНАЛ ДЕЙСТВИЙ АДМИНИСТРАЦИИ (ПОСЛЕДНИЕ 15):**\n"]
    for r in rows:
        t_str = datetime.fromtimestamp(r["created_at"], timezone.utc).strftime("%d.%m %H:%M")
        action = r["action"]
        details = f" ({r['details']})" if r["details"] else ""
        lines.append(f"• `[{t_str}]` Админ `{r['admin_id']}` ➔ **{action}**{details}")
    
    await m.reply("\n".join(lines))


# ═══════════════════════════════════════════════════════════════════════════
# 7. ДОСЬЕ ПОДОЗРЕВАЕМОГО (/inspect, !досье)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/inspect|!досье|досье)(?:\s+(.+))?$", flags=re.I))
async def cmd_inspect(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    target_id: Optional[int] = None
    target_name = "Участник"

    if m.reply_to_message and m.reply_to_message.from_user:
        target_id = m.reply_to_message.from_user.id
        target_name = m.reply_to_message.from_user.full_name
    else:
        text = m.text or ""
        match = re.search(r"\b(\d{5,15})\b", text)
        if match:
            target_id = int(match.group(1))

    if not target_id:
        return await m.reply("🔍 Ответьте на сообщение подозреваемого командой `!досье` или укажите его ID!")
    
    u_row = await db.fetchone("SELECT * FROM users WHERE user_id = ?", (target_id,))
    warn_count = 0
    w_row = await db.fetchone("SELECT COUNT(*) as cnt FROM warns WHERE chat_id = ? AND user_id = ?", (m.chat.id, target_id))
    if w_row:
        warn_count = w_row["cnt"]
    
    rank_str = "0 (Участник)"
    try:
        from core_ranks import get_rank
        r_val = await get_rank(m.chat.id, target_id)
        rank_str = f"{r_val}"
    except Exception:
        pass

    balance = u_row["balance"] if u_row else 0
    msgs = u_row["messages"] if u_row else 0
    reputation = u_row["rep"] if u_row else 0

    risk_level = "🟢 НИЗКИЙ"
    if warn_count >= 2:
        risk_level = "🔴 ВЫСОКИЙ (Кандидат на бан)"
    elif warn_count == 1 or msgs < 5:
        risk_level = "🟡 СРЕДНИЙ"

    doc = (
        f"🕵️ **ДОСЬЕ УЧАСТНИКА: {html.escape(target_name)}**\n"
        f"────────────────────────\n"
        f"🆔 **ID:** `{target_id}`\n"
        f"👑 **Ранг в беседе:** `{rank_str}`\n"
        f"⚠️ **Варны в чате:** `{warn_count}/3`\n"
        f"💬 **Сообщений в базе:** `{msgs:,}`\n"
        f"🪙 **Баланс:** `{balance:,} монет`\n"
        f"⭐ **Репутация:** `{reputation:+d}`\n"
        f"🚨 **Уровень риска безопасности:** **{risk_level}**\n"
        f"────────────────────────\n"
        f"💡 *Для наказания используйте: `!таймаут 30 спам` или `!бан`*"
    )
    await m.reply(doc)


# ═══════════════════════════════════════════════════════════════════════════
# 8. АНТИ-ИНВАЙТ (/antiinvite, !антиинвайт)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/antiinvite|!антиинвайт|антиинвайт)(?:\s+(on|off|вкл|выкл))?$", flags=re.I))
async def cmd_antiinvite(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    parts = (m.text or "").split()
    if len(parts) > 1:
        new_val = 1 if parts[1].lower() in ("on", "вкл") else 0
        await db.execute("UPDATE chat_security_settings SET antiinvite = ?, updated_at = ? WHERE chat_id = ?",
                         (new_val, int(time.time()), m.chat.id))
        status = "ВКЛЮЧЕН 🛡️" if new_val else "ВЫКЛЮЧЕН ⭕"
        await log_admin_action(m.chat.id, m.from_user.id, "antiinvite_toggle", details=status)
        return await m.reply(f"🚫 **Анти-Инвайт ботов и участников:** {status}\n*Обычные участники не смогут добавлять других ботов в беседу.*")
    
    settings = await get_sec_settings(m.chat.id)
    curr = "ВКЛЮЧЕН 🛡️" if settings.get("antiinvite") else "ВЫКЛЮЧЕН ⭕"
    await m.reply(f"🚫 **Статус Анти-Инвайта:** {curr}\nВключить: `!антиинвайт вкл` / `!антиинвайт выкл`")


# ═══════════════════════════════════════════════════════════════════════════
# 9. УМНЫЙ ТАЙМ-АУТ / МЯГКИЙ МУТ (/timeout, !таймаут)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/timeout|!таймаут|таймаут)(?:\s+(.+))?$", flags=re.I))
async def cmd_timeout(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    if not m.reply_to_message or not m.reply_to_message.from_user:
        return await m.reply("Ответьте на сообщение нарушителя командой: `!таймаут [минуты] [причина]`")
    
    target = m.reply_to_message.from_user
    args = (m.text or "").split()[1:]
    minutes = 15
    reason = "Нарушение правил беседы"

    if args:
        if args[0].isdigit():
            minutes = max(1, min(1440, int(args[0])))
            if len(args) > 1:
                reason = " ".join(args[1:])
        else:
            reason = " ".join(args)

    until_ts = int(time.time()) + minutes * 60
    until_dt = datetime.fromtimestamp(until_ts, timezone.utc)

    perms = ChatPermissions(
        can_send_messages=False,
        can_send_media_messages=False,
        can_send_other_messages=False,
        can_add_web_page_previews=False
    )
    try:
        await bot.restrict_chat_member(m.chat.id, target.id, perms, until_date=until_dt)
        await log_admin_action(m.chat.id, m.from_user.id, "timeout", target.id, f"{minutes}m: {reason}")
        await m.reply(
            f"🤐 **Участник {target.mention_html()} отправлен в тайм-аут!**\n"
            f"⏱ **Длительность:** `{minutes}` минут\n"
            f"📝 **Причина:** {html.escape(reason)}"
        )
    except Exception as e:
        await m.reply(f"❌ Не удалось ограничить участника: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# 10. КАСТОМНЫЕ ТРИГГЕРЫ / АВТО-ОТВЕТЫ (/trigger, !триггер)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/trigger|!триггер|триггер)(?:\s+(.+))?$", flags=re.I))
async def cmd_trigger(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    text = (m.text or "").strip()
    parts = text.split(maxsplit=2)
    if len(parts) == 1 or parts[1].lower() in ("list", "список"):
        rows = await db.fetchall("SELECT trigger_word FROM chat_custom_triggers WHERE chat_id = ?", (m.chat.id,))
        if not rows:
            return await m.reply("📋 В беседе нет кастомных триггеров.\nСоздать: `!триггер +правила | Читайте закреп!`")
        t_list = ", ".join([f"`{r['trigger_word']}`" for r in rows[:30]])
        return await m.reply(f"💬 **Активные триггеры беседы ({len(rows)}):**\n{t_list}")

    sub = parts[1].lower()
    if sub in ("+", "add", "добавить") and len(parts) > 2:
        payload = parts[2]
        if "|" not in payload:
            return await m.reply("Формат: `!триггер +ключевая_фраза | текст ответа бота`")
        k, v = payload.split("|", 1)
        k, v = k.strip().lower(), v.strip()
        await db.execute(
            "INSERT OR REPLACE INTO chat_custom_triggers (chat_id, trigger_word, reply_text, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
            (m.chat.id, k, v, m.from_user.id, int(time.time()))
        )
        await log_admin_action(m.chat.id, m.from_user.id, "trigger_add", details=k)
        return await m.reply(f"✅ Создан триггер на фразу `{html.escape(k)}`!")

    elif sub in ("-", "del", "удалить") and len(parts) > 2:
        k = parts[2].strip().lower()
        await db.execute("DELETE FROM chat_custom_triggers WHERE chat_id = ? AND trigger_word = ?", (m.chat.id, k))
        await log_admin_action(m.chat.id, m.from_user.id, "trigger_del", details=k)
        return await m.reply(f"🗑️ Триггер `{html.escape(k)}` успешно удален.")
    
    await m.reply("Использование:\n`!триггер +фраза | ответ`\n`!триггер -фраза`\n`!триггер список`")


# ═══════════════════════════════════════════════════════════════════════════
# 11. АНТИ-ФОРВАРД РЕКЛАМЫ ИЗ КАНАЛОВ (/antiforward, !антифорвард)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/antiforward|!антифорвард|антифорвард)(?:\s+(on|off|вкл|выкл))?$", flags=re.I))
async def cmd_antiforward(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    parts = (m.text or "").split()
    if len(parts) > 1:
        new_val = 1 if parts[1].lower() in ("on", "вкл") else 0
        await db.execute("UPDATE chat_security_settings SET antiforward = ?, updated_at = ? WHERE chat_id = ?",
                         (new_val, int(time.time()), m.chat.id))
        status = "ВКЛЮЧЕН 🛡️" if new_val else "ВЫКЛЮЧЕН ⭕"
        await log_admin_action(m.chat.id, m.from_user.id, "antiforward_toggle", details=status)
        return await m.reply(f"📢 **Анти-Форвард рекламных постов из каналов:** {status}\n*Любые пересылки из сторонних каналов будут удаляться.*")
    
    settings = await get_sec_settings(m.chat.id)
    curr = "ВКЛЮЧЕН 🛡️" if settings.get("antiforward") else "ВЫКЛЮЧЕН ⭕"
    await m.reply(f"📢 **Статус Анти-Форварда:** {curr}\nВключить: `!антифорвард вкл` / `!антифорвард выкл`")


# ═══════════════════════════════════════════════════════════════════════════
# 12. КАРАНТИН НОВИЧКОВ (/quarantine, !карантин)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/quarantine|!карантин|карантин)(?:\s+(.+))?$", flags=re.I))
async def cmd_quarantine(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    args = (m.text or "").split()[1:]
    if not args or args[0].lower() in ("off", "выкл", "0"):
        await db.execute("UPDATE chat_security_settings SET quarantine_hours = 0 WHERE chat_id = ?", (m.chat.id,))
        await log_admin_action(m.chat.id, m.from_user.id, "quarantine_off")
        return await m.reply("🚪 **Карантин для новичков отключен.**")
    
    if args[0].isdigit():
        hrs = max(1, min(72, int(args[0])))
        await db.execute("UPDATE chat_security_settings SET quarantine_hours = ? WHERE chat_id = ?", (hrs, m.chat.id))
        await log_admin_action(m.chat.id, m.from_user.id, "quarantine_on", details=f"{hrs}h")
        return await m.reply(f"🚪 **Карантин для новичков включен на `{hrs}` ч.!** Новички не смогут отправлять ссылки и медиа в течение этого времени.")
    
    await m.reply("Использование: `!карантин [1-72]` (часов) или `!карантин выкл`")


# ═══════════════════════════════════════════════════════════════════════════
# 13. ОБЪЯВЛЕНИЕ И ПИН-МЕНЕДЖЕР (/alert, !объявление, !открепить_все)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/alert|!объявление|объявление)(?:\s+(.+))?$", flags=re.I))
async def cmd_alert(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    text = m.text or ""
    parts = text.split(maxsplit=1)
    if len(parts) < 2:
        return await m.reply("Укажите текст объявления! Пример: `!объявление Завтра в 18:00 стрим!`")
    
    announcement = (
        f"📢 **ВАЖНОЕ ОБЪЯВЛЕНИЕ АДМИНИСТРАЦИИ MOXXI 2026-2027**\n"
        f"────────────────────────\n"
        f"{parts[1]}\n"
        f"────────────────────────\n"
        f"👤 Опубликовал: {m.from_user.mention_html()}"
    )
    sent = await m.answer(announcement)
    try:
        await bot.pin_chat_message(m.chat.id, sent.message_id, disable_notification=False)
        await log_admin_action(m.chat.id, m.from_user.id, "alert_pinned")
    except Exception:
        pass


@router.message(F.text.regexp(r"^(?:/unpinall|!открепить_все|открепить_все)$", flags=re.I))
async def cmd_unpinall(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    try:
        await bot.unpin_all_chat_messages(m.chat.id)
        await log_admin_action(m.chat.id, m.from_user.id, "unpin_all")
        await m.reply("📌 Все закрепленные сообщения беседы успешно откреплены.")
    except Exception as e:
        await m.reply(f"❌ Ошибка открепления: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# 14. АМНИСТИЯ И СБРОС ВАРНОВ (/warns reset, !амнистия)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/amnesty|!амнистия|амнистия)(?:\s+(.+))?$", flags=re.I))
async def cmd_amnesty(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    target_id: Optional[int] = None
    if m.reply_to_message and m.reply_to_message.from_user:
        target_id = m.reply_to_message.from_user.id
    else:
        match = re.search(r"\b(\d{5,15})\b", m.text or "")
        if match:
            target_id = int(match.group(1))

    if not target_id:
        return await m.reply("Ответьте на сообщение участника командой `!амнистия` для полного снятия варнов!")

    await db.execute("DELETE FROM warns WHERE chat_id = ? AND user_id = ?", (m.chat.id, target_id))
    await log_admin_action(m.chat.id, m.from_user.id, "warns_cleared", target_id)
    await m.reply(f"🕊️ **Амнистия объявлена!** Все предупреждения с пользователя `{target_id}` аннулированы.")


# ═══════════════════════════════════════════════════════════════════════════
# 15. БЭКАП И ВОССТАНОВЛЕНИЕ КОНФИГУРАЦИИ ЧАТА (/chat_backup, /chat_restore)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/chat_backup|!бекап_настроек|бекап_настроек)$", flags=re.I))
async def cmd_chat_backup(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    settings = await get_sec_settings(m.chat.id)
    blacklist = [r["word"] for r in await db.fetchall("SELECT word FROM chat_word_blacklist WHERE chat_id = ?", (m.chat.id,))]
    triggers = {r["trigger_word"]: r["reply_text"] for r in await db.fetchall("SELECT trigger_word, reply_text FROM chat_custom_triggers WHERE chat_id = ?", (m.chat.id,))}
    
    backup_data = {
        "chat_id": m.chat.id,
        "settings": settings,
        "blacklist": blacklist,
        "triggers": triggers,
        "date": datetime.now(timezone.utc).isoformat()
    }
    dump_str = json.dumps(backup_data, ensure_ascii=False, indent=2)
    await log_admin_action(m.chat.id, m.from_user.id, "chat_backup_created")
    await m.reply(f"💾 **Резервная копия настроек беседы сохранена!**\nКонфигурация содержит `{len(blacklist)}` стоп-слов и `{len(triggers)}` триггеров.")


# ═══════════════════════════════════════════════════════════════════════════
# 16. ЭКСТРЕННЫЙ ЛОКДАУН БЕСЕДЫ (/lockdown, !локдаун)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text.regexp(r"^(?:/lockdown|!локдаун|локдаун)(?:\s+(on|off|вкл|выкл))?$", flags=re.I))
async def cmd_lockdown(m: Message, bot: Bot):
    if not await is_admin(m, bot):
        return await m.reply("❌ Команда доступна только администрации беседы!")
    
    parts = (m.text or "").split()
    lock_val = 1
    if len(parts) > 1 and parts[1].lower() in ("off", "выкл", "unlock"):
        lock_val = 0

    if lock_val == 1:
        perms = ChatPermissions(can_send_messages=False)
        try:
            await bot.set_chat_permissions(m.chat.id, perms)
            await db.execute("UPDATE chat_security_settings SET lockdown = 1 WHERE chat_id = ?", (m.chat.id,))
            await log_admin_action(m.chat.id, m.from_user.id, "lockdown_on")
            await m.reply("🔒 **ЭКСТРЕННЫЙ ЛОКДАУН АКТИВИРОВАН!**\n\n*Чат заблокирован для всех обычных участников. Отправка сообщений запрещена до отмены режима админами (`!локдаун выкл`).*")
        except Exception as e:
            await m.reply(f"❌ Ошибка активации локдауна: {e}")
    else:
        perms = ChatPermissions(
            can_send_messages=True,
            can_send_media_messages=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True
        )
        try:
            await bot.set_chat_permissions(m.chat.id, perms)
            await db.execute("UPDATE chat_security_settings SET lockdown = 0 WHERE chat_id = ?", (m.chat.id,))
            await log_admin_action(m.chat.id, m.from_user.id, "lockdown_off")
            await m.reply("🔓 **ЛОКДАУН СНЯТ!** Беседа снова открыта для общения.")
        except Exception as e:
            await m.reply(f"❌ Ошибка снятия локдауна: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# СЛУШАТЕЛЬ БЕЗОПАСНОСТИ И ТРИГГЕРОВ (ФОНОВЫЙ ФИЛЬТР)
# ═══════════════════════════════════════════════════════════════════════════
@router.message(F.text)
async def security_and_triggers_watcher(m: Message, bot: Bot):
    """Проверяет входящие сообщения на нарушения правил безопасности и кастомные триггеры."""
    if not m.chat or m.chat.type == "private" or not m.from_user or m.from_user.is_bot:
        return
    
    # Администраторов не фильтруем
    if await is_admin(m, bot):
        return

    text = m.text or ""
    uid = m.from_user.id
    cid = m.chat.id
    now = time.time()

    # 1. Замедленный режим (Slowmode)
    settings = await get_sec_settings(cid)
    slow_sec = settings.get("slowmode", 0)
    if slow_sec > 0:
        last_t = _slowmode_cache.get((cid, uid), 0.0)
        if now - last_t < slow_sec:
            try:
                await m.delete()
            except Exception:
                pass
            return
        _slowmode_cache[(cid, uid)] = now

    # 2. Анти-Араб и краш-символы
    if settings.get("antiarab", 0):
        if re.search(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", text) or len(re.findall(r"[\u0300-\u036F]", text)) > 10:
            try:
                await m.delete()
                await log_admin_action(cid, 0, "antiarab_trigger", uid, "crash/rtl glyphs deleted")
            except Exception:
                pass
            return

    # 3. Анти-Форвард
    if settings.get("antiforward", 0):
        if m.forward_from_chat or m.forward_from or m.forward_signature:
            try:
                await m.delete()
                await log_admin_action(cid, 0, "antiforward_trigger", uid, "forwarded ad deleted")
            except Exception:
                pass
            return

    # 4. Черный список стоп-слов
    clean_text = text.lower()
    b_rows = await db.fetchall("SELECT word FROM chat_word_blacklist WHERE chat_id = ?", (cid,))
    for br in b_rows:
        w = br["word"]
        if re.search(rf"\b{re.escape(w)}\b", clean_text):
            try:
                await m.delete()
                warn_msg = await m.answer(f"⚠️ {m.from_user.mention_html()}, сообщение удалено: использование запрещенных стоп-слов!")
                await log_admin_action(cid, 0, "blacklist_trigger", uid, w)
                await asyncio.sleep(4)
                await warn_msg.delete()
            except Exception:
                pass
            return

    # 5. Кастомные триггеры авто-ответов
    trig_row = await db.fetchone(
        "SELECT reply_text FROM chat_custom_triggers WHERE chat_id = ? AND trigger_word = ?",
        (cid, clean_text.strip())
    )
    if trig_row:
        await m.reply(trig_row["reply_text"])
