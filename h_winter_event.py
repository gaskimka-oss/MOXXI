"""Модуль зимнего сезона «Новый Год 2027»: Новогодняя Ёлка в группах, квесты со звёздами Stars, Битва за Буст 10 LVL и снежки."""
from __future__ import annotations

import asyncio
import html
import random
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path
from secrets import token_urlsafe
from typing import Optional

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, InputMediaPhoto, LabeledPrice,
                           Message)

import config
import db
from core_registry import Cmd
from core_resolve import real_reply
from utils import mention, mention_id
from h_buff_market import get_user_buff_multiplier
from h_grams import topic_ok

router = Router(name="winter_event")

# Временные метки (Europe/Moscow, UTC+3)
# 1 декабря 2026, 00:00:00 MSK
WINTER_START_TS = 1796072400
# 2 января 2027, 00:00:00 MSK
WINTER_END_TS   = 1798837200

# Кулдаун на украшение/полив ёлки (3 часа)
TREE_DECORATE_CD = 3 * 3600

# Тестовый режим для владельца бота (Гасима)
_winter_test_mode: bool = True

# Кулдаун на броски снежками (user_id -> timestamp)
_snowball_cooldowns: dict[int, float] = {}


async def _init_tree_decor_table() -> None:
    await db.execute("""
        CREATE TABLE IF NOT EXISTS tree_decorations (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            last_ts INTEGER NOT NULL DEFAULT 0,
            total_count INTEGER NOT NULL DEFAULT 0,
            last_name TEXT DEFAULT '',
            PRIMARY KEY (chat_id, user_id)
        )
    """)


def is_winter_active() -> bool:
    """Проверяет, активен ли новогодний сезон (наступило 1 декабря 00:00 или включен тест владельца)."""
    if _winter_test_mode:
        return True
    return time.time() >= WINTER_START_TS


def time_until_str(target_ts: int) -> str:
    """Форматирует оставшееся время в днях, часах и минутах."""
    diff = int(target_ts - time.time())
    if diff <= 0:
        return "0 дн. 0 ч. 0 мин."
    days = diff // 86400
    hours = (diff % 86400) // 3600
    minutes = (diff % 3600) // 60
    return f"{days} дн. {hours} ч. {minutes} мин."


_TREE_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_TREE_PHOTO_FILE_IDS: dict[int, str] = {}


def _tree_stage_num(level: int) -> int:
    lvl = max(1, min(10, int(level or 1)))
    if lvl <= 3:
        return 1
    if lvl <= 7:
        return 2
    return 3


def _get_tree_photo_input(level: int) -> FSInputFile | str | None:
    stage = _tree_stage_num(level)
    cached = _TREE_PHOTO_FILE_IDS.get(stage)
    if cached:
        return cached
    p = _TREE_ASSETS_DIR / f"tree_stage_{stage}.jpg"
    if p.exists():
        return FSInputFile(p)
    return None


def _get_tree_stage_name(level: int) -> str:
    """Название стадии роста новогодней ёлки (1..10)."""
    stages = {
        1: "🌱 Лесная Малышка",
        2: "❄️ Снежный Росток",
        3: "🔔 Звонкая Ель",
        4: "🎀 Нарядная Красавица",
        5: "✨ Сияющая Ёлка",
        6: "💎 Кристальная Ель",
        7: "🕯 Магическая Пирамида",
        8: "🛷 Ель Северного Сияния",
        9: "👑 Королевская Царь-Ёлка",
        10: "🏆 ЛЕГЕНДАРНАЯ ЁЛКА 2027",
    }
    return stages.get(max(1, min(10, level)), "🎄 Новогодняя Ёлка")


def _render_progress_bar(current: int, total: int, length: int = 10) -> str:
    filled = int(round(length * min(current, total) / total)) if total > 0 else 0
    return "█" * filled + "░" * (length - filled)


# ═══════════════════════════════════════════════════════════════════════════
# УПРАВЛЕНИЕ ТЕСТОВЫМ РЕЖИМОМ (ДЛЯ ВЛАДЕЛЬЦА)
# ═══════════════════════════════════════════════════════════════════════════

@router.message(Cmd("нг тест вкл", "нг тест 1", "winter test on", section=32,
                    usage="нг тест вкл", desc="Включить тест зимнего сезона (для овнера)"))
async def cmd_winter_test_on(message: Message, **kw):
    if message.from_user.id != config.OWNER_ID and message.from_user.id not in getattr(config, "ADMINS", []):
        return
    global _winter_test_mode
    _winter_test_mode = True
    await message.reply(
        "🎄 <b>Зимний ивент ПРИНУДИТЕЛЬНО ВКЛЮЧЕН в тестовом режиме!</b>\n"
        "Теперь все новогодние команды (<code>елка</code>, <code>битва за буст</code>, <code>квесты</code>, <code>снежок</code>) активны для проверки."
    )


@router.message(Cmd("нг тест выкл", "нг тест 0", "winter test off", section=32,
                    usage="нг тест выкл", desc="Выключить тест зимнего сезона (для овнера)"))
async def cmd_winter_test_off(message: Message, **kw):
    if message.from_user.id != config.OWNER_ID and message.from_user.id not in getattr(config, "ADMINS", []):
        return
    global _winter_test_mode
    _winter_test_mode = False
    await message.reply(
        "🔒 <b>Тестовый режим выключен.</b>\n"
        f"Ивент вернётся в режим ожидания 1 декабря 00:00 по МСК (осталось: {time_until_str(WINTER_START_TS)})."
    )


# ═══════════════════════════════════════════════════════════════════════════
# НОВОГОДНЯЯ ЁЛКА В ГРУППАХ
# ═══════════════════════════════════════════════════════════════════════════

def _tree_keyboard(quests: list[dict]) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="✨ Нарядить ёлку (+❄️ и 🪙)", callback_data="tree_decorate")]
    ]
    # Кнопки скипа для активных (незавершенных) квестов
    for q in quests:
        if not q.get("completed"):
            qid = q["quest_id"]
            q_meta = next((x for x in db.DEFAULT_TREE_QUESTS if x["id"] == qid), None)
            stars = q_meta["stars"] if q_meta else 15
            buttons.append([InlineKeyboardButton(
                text=f"⭐️ Скип задания #{qid} ({stars} Stars)",
                callback_data=f"tree_skip:{qid}"
            )])
    buttons.append([
        InlineKeyboardButton(text="🏆 Битва за Буст 10 LVL", callback_data="tree_top"),
        InlineKeyboardButton(text="🔄 Обновить Ёлку", callback_data="tree_refresh")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def _render_tree_card(chat_id: int, chat_title: str) -> tuple[str, InlineKeyboardMarkup, int]:
    await _init_tree_decor_table()
    tree_info = await db.get_chat_tree_info(chat_id)
    tree_lvl = tree_info["tree_level"]
    flakes = tree_info["snowflakes"]
    rank, _ = await db.get_winter_chat_rank(chat_id)
    quests = await db.init_chat_quests_if_empty(chat_id)
    stage_name = _get_tree_stage_name(tree_lvl)
    time_left = time_until_str(WINTER_END_TS)

    last_decor = await db.fetchone(
        "SELECT user_id, last_name, last_ts FROM tree_decorations WHERE chat_id=? ORDER BY last_ts DESC LIMIT 1",
        (chat_id,)
    )
    decor_stats = await db.fetchone(
        "SELECT COALESCE(SUM(total_count), 0) AS cnt FROM tree_decorations WHERE chat_id=?",
        (chat_id,)
    )
    total_decors = int(decor_stats["cnt"] or 0) if decor_stats else 0
    last_decor_line = ""
    if last_decor and last_decor["last_name"]:
        last_decor_line = f"✨ <b>Украшал(а):</b> {mention_id(last_decor['user_id'], html.escape(last_decor['last_name'][:24]))} <i>(всего: {total_decors})</i>\n"

    quest_lines = []
    for q in quests:
        qid = q["quest_id"]
        q_meta = next((x for x in db.DEFAULT_TREE_QUESTS if x["id"] == qid), None)
        desc = q_meta["desc"] if q_meta else f"Задание #{qid}"
        stars = q_meta["stars"] if q_meta else 15
        reward = q_meta["reward_flakes"] if q_meta else 50

        if q["completed"]:
            quest_lines.append(f"  🔴 <b>{desc}</b> — <b>ЗАКРЫТО</b> (+{reward} ❄️)")
        else:
            bar = _render_progress_bar(q['progress'], q['goal'], length=6)
            quest_lines.append(f"  🟢 <b>{desc}</b>\n      [{bar}] <code>{q['progress']}/{q['goal']}</code> (+{reward} ❄️ | скип: {stars} ⭐️)")

    tree_bar = _render_progress_bar(tree_lvl, 10, length=10)
    tree_buff_pct = tree_lvl * 5
    safe_title = html.escape((chat_title or "Беседа")[:40])

    text = (
        f"🎄 <b>НОВОГОДНЯЯ ЁЛКА БЕСЕДЫ</b> «<b>{safe_title}</b>»\n"
        f"🏷 <b>Стадия:</b> {stage_name}\n"
        f"✦ ══════════════════════════════ ✦\n"
        f"⭐ <b>Уровень:</b> {tree_lvl}/10 [{tree_bar}]\n"
        f"❄️ <b>Снежинки:</b> <b>{flakes:,} ❄️</b> · ✨ <b>Бонус:</b> <b>+{tree_buff_pct}% к ❄️</b>\n"
        f"{last_decor_line}"
        f"🏆 <b>Битва за Буст:</b> <b>#{rank}</b>\n"
        f"⏳ <b>До финала:</b> <b>{time_left}</b> <i>(2 янв 00:00 МСК)</i>\n\n"
        f"📜 <b>ЗАДАНИЯ КРУГА</b> <i>(🟢 активны · 🔴 закрыты)</i>:\n"
        + "\n".join(quest_lines) + "\n\n"
        f"🎁 <b>Награда за круг:</b> +250 ❄️ и +1 Уровень Ёлки!\n"
        f"💡 <i>Жми «✨ Нарядить ёлку» раз в 3 ч или пиши</i> <code>нарядить елку</code>"
    )
    return text, _tree_keyboard(quests), tree_lvl


async def _send_or_update_tree_msg(
    target_msg: Message,
    chat_id: int,
    chat_title: str,
    *,
    edit: bool = False,
    prefix: str = "",
) -> Message | None:
    caption, kb, tree_lvl = await _render_tree_card(chat_id, chat_title)
    full_text = f"{prefix}\n\n{caption}" if prefix else caption
    photo = _get_tree_photo_input(tree_lvl)
    stage = _tree_stage_num(tree_lvl)

    if photo is not None:
        try:
            if edit:
                if getattr(target_msg, "photo", None):
                    edited = await target_msg.edit_media(
                        media=InputMediaPhoto(media=photo, caption=full_text, parse_mode="HTML"),
                        reply_markup=kb,
                    )
                    if isinstance(edited, Message) and getattr(edited, "photo", None):
                        _TREE_PHOTO_FILE_IDS[stage] = edited.photo[-1].file_id
                    return edited if isinstance(edited, Message) else target_msg
                sent = await target_msg.answer_photo(photo=photo, caption=full_text, reply_markup=kb)
                if getattr(sent, "photo", None):
                    _TREE_PHOTO_FILE_IDS[stage] = sent.photo[-1].file_id
                try:
                    await target_msg.delete()
                except Exception:
                    pass
                return sent

            sent = await target_msg.reply_photo(photo=photo, caption=full_text, reply_markup=kb)
            if getattr(sent, "photo", None):
                _TREE_PHOTO_FILE_IDS[stage] = sent.photo[-1].file_id
            return sent
        except TelegramAPIError as e:
            if "message is not modified" in str(e).lower():
                raise
            # Сбрасываем кэш file_id если протух и пробуем fallback на текст
            _TREE_PHOTO_FILE_IDS.pop(stage, None)

    if edit:
        if getattr(target_msg, "photo", None):
            sent = await target_msg.answer(full_text, reply_markup=kb)
            try:
                await target_msg.delete()
            except Exception:
                pass
            return sent
        return await target_msg.edit_text(full_text, reply_markup=kb)
    return await target_msg.reply(full_text, reply_markup=kb)


@router.message(Cmd("елка", "ёлка", "tree", "нг елка", section=32,
                    usage="елка", desc="Новогодняя ёлка беседы и задания"))
async def cmd_tree(message: Message, **kw):
    if message.chat.type == "private":
        return await message.reply(
            "🎄 Команда <code>елка</code> работает только в беседах (группах)!\n"
            "👉 В личке с ботом используй команду <code>реф</code>, чтобы получать награды за приглашенных друзей!"
        )

    if not await topic_ok(message):
        return

    if not is_winter_active():
        time_left = time_until_str(WINTER_START_TS)
        return await message.reply(
            f"❄️ <b>ЗИМНИЙ СЕЗОН MOXXI 2026-2027</b> ❄️\n"
            f"✦ ══════════════════════════════ ✦\n"
            f"🎄 <b>Новогодняя Ёлка и Битва за Буст 10 LVL</b>\n"
            f"стартуют <b>1 декабря в 00:00 по МСК</b>!\n\n"
            f"⏳ <b>До открытия сезона:</b> <b>{time_left}</b>\n\n"
            f"🎁 <b>Что откроется 1 декабря:</b>\n"
            f"├ 🎄 Командная Новогодняя Ёлка в вашей группе\n"
            f"├ 📜 Групповые новогодние квесты и задания\n"
            f"├ ⭐️ Пропуск заданий за официальные Telegram Stars\n"
            f"├ ❄️ Фарм Снежинок и снежные битвы\n"
            f"└ 🏆 <b>Буст Telegram 10 LVL</b> для победившей группы!\n"
            f"✦ ══════════════════════════════ ✦\n"
            f"🔔 <i>Собирайте активных участников в чат — 1 декабря начнется грандиозная битва!</i>"
        )

    await _send_or_update_tree_msg(message, message.chat.id, message.chat.title or "Беседа", edit=False)


async def _decorate_tree_action(chat_id: int, uid: int, user_name: str) -> tuple[bool, str]:
    """Украсить/полить ёлку беседы (раз в 3 часа). Возвращает (ok, сообщение)."""
    await _init_tree_decor_table()
    now = int(time.time())
    row = await db.fetchone(
        "SELECT last_ts, total_count FROM tree_decorations WHERE chat_id=? AND user_id=?",
        (chat_id, uid)
    )
    last_ts = int(row["last_ts"] or 0) if row else 0
    if now - last_ts < TREE_DECORATE_CD:
        remain = TREE_DECORATE_CD - (now - last_ts)
        h = remain // 3600
        m = (remain % 3600) // 60
        return False, f"⏳ Ты уже наряжал(а) ёлку! Следующий раз через {h} ч. {m} мин."

    tree_info = await db.get_chat_tree_info(chat_id)
    tree_lvl = tree_info["tree_level"]
    lvl_mult = 1.0 + 0.05 * tree_lvl

    base_chat_flakes = random.randint(6, 15)
    golden_toy = random.random() < 0.15
    if golden_toy:
        base_chat_flakes += 25

    chat_flakes = max(1, int(round(base_chat_flakes * lvl_mult)))
    user_flakes_base = random.randint(3, 8)
    s_buff = await get_user_buff_multiplier(uid, "snow_mult")
    user_flakes = max(1, int(round(user_flakes_base * s_buff)))
    coins_bonus = random.randint(2000, 6000)

    await db.add_chat_snowflakes(chat_id, chat_flakes)
    await db.add_user_snowflakes(uid, user_flakes)
    await db.add_coins(uid, coins_bonus, "tree_decorate")
    await db.execute(
        "INSERT INTO tree_decorations (chat_id, user_id, last_ts, total_count, last_name) "
        "VALUES (?, ?, ?, 1, ?) "
        "ON CONFLICT(chat_id, user_id) DO UPDATE SET last_ts=?, total_count=total_count+1, last_name=?",
        (chat_id, uid, now, user_name[:64], now, user_name[:64])
    )
    try:
        await db.advance_chat_quest(chat_id, "games", 1)
    except Exception:
        pass

    toy_note = " 🌟 Выпала ЗОЛОТАЯ ИГРУШКА (+25 ❄️)!" if golden_toy else ""
    msg = (
        f"🎄 {user_name} нарядил(а) ёлку!{toy_note}\n"
        f"❄️ Беседе: +{chat_flakes} ❄️ | Тебе: +{user_flakes} ❄️ и +{coins_bonus:,} 🪙".replace(",", " ")
    )
    return True, msg


@router.message(Cmd("нарядить елку", "нарядить ёлку", "полить елку", "полить ёлку",
                    "украсить елку", "украсить ёлку", section=32,
                    usage="нарядить елку", desc="Полить и нарядить Новогоднюю Ёлку беседы (+❄️ и монеты)"))
async def cmd_tree_decorate(message: Message, **kw):
    if message.chat.type == "private":
        return await message.reply("🎄 Нарядить ёлку можно только в беседе!")
    if not await topic_ok(message):
        return
    if not is_winter_active():
        return await message.reply("❄️ Сезон стартует 1 декабря в 00:00 по МСК!")
    uid = message.from_user.id
    uname = message.from_user.first_name or f"Игрок {uid}"
    ok, info_text = await _decorate_tree_action(message.chat.id, uid, uname)
    if not ok:
        return await message.reply(info_text)
    await _send_or_update_tree_msg(
        message, message.chat.id, message.chat.title or "Беседа",
        edit=False, prefix=f"✨ <b>{html.escape(info_text)}</b>"
    )


@router.callback_query(F.data == "tree_decorate")
async def cb_tree_decorate(call: CallbackQuery):
    if not is_winter_active():
        return await call.answer("❄️ Сезон стартует 1 декабря в 00:00 по МСК!", show_alert=True)
    if not call.message or call.message.chat.type == "private":
        return await call.answer("Доступно только в беседе!", show_alert=True)
    uid = call.from_user.id
    uname = call.from_user.first_name or f"Игрок {uid}"
    ok, info_text = await _decorate_tree_action(call.message.chat.id, uid, uname)
    if not ok:
        return await call.answer(info_text, show_alert=True)
    try:
        await _send_or_update_tree_msg(
            call.message, call.message.chat.id, call.message.chat.title or "Беседа", edit=True
        )
    except Exception:
        pass
    await call.answer(info_text[:195], show_alert=True)


@router.callback_query(F.data == "tree_refresh")
async def cb_tree_refresh(call: CallbackQuery):
    if not is_winter_active():
        return await call.answer("❄️ Сезон стартует 1 декабря в 00:00 по МСК!", show_alert=True)
    try:
        await _send_or_update_tree_msg(
            call.message, call.message.chat.id, call.message.chat.title or "Беседа", edit=True
        )
        await call.answer("✅ Ёлка обновлена!")
    except Exception:
        await call.answer("Ёлка уже актуальна!")


@router.callback_query(F.data.startswith("tree_skip:"))
async def cb_tree_skip(call: CallbackQuery, bot: Bot):
    if not is_winter_active():
        return await call.answer("❄️ Сезон стартует 1 декабря!", show_alert=True)
    qid = int(call.data.split(":")[1])
    q_meta = next((x for x in db.DEFAULT_TREE_QUESTS if x["id"] == qid), None)
    if not q_meta:
        return await call.answer("Задание не найдено", show_alert=True)

    stars = q_meta["stars"]
    reward = q_meta["reward_flakes"]
    chat_id = call.message.chat.id
    title = f"⭐️ Скип квеста #{qid} Ёлки"
    desc = f"Завершает «{q_meta['desc']}» и начисляет чату +{reward} ❄️ Снежинок!"

    try:
        await bot.send_invoice(
            chat_id=chat_id,
            title=title,
            description=desc,
            payload=f"skip_quest:{chat_id}:{qid}",
            currency="XTR",
            prices=[LabeledPrice(label=title, amount=stars)],
            reply_to_message_id=call.message.message_id
        )
        await call.answer("⭐️ Окно оплаты Telegram Stars отправлено в чат!")
    except Exception as e:
        await call.answer(f"Ошибка открытия оплаты: {str(e)[:100]}", show_alert=True)


# ═══════════════════════════════════════════════════════════════════════════
# БИТВА ЗА БУСТ TELEGRAM 10 LVL (ТОП ЧАТОВ ПО СНЕЖИНКАМ)
# ═══════════════════════════════════════════════════════════════════════════

async def _render_top_card(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    top_chats = await db.get_winter_top_chats(limit=10)
    current_rank, current_flakes = await db.get_winter_chat_rank(chat_id)
    time_left = time_until_str(WINTER_END_TS)

    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    rows = []
    if not top_chats:
        rows.append("<i>Пока ни одна беседа не набрала снежинки. Будьте первыми!</i>")
    else:
        for idx, c in enumerate(top_chats):
            m = medals[idx] if idx < len(medals) else f"#{idx+1}"
            title = html.escape(c.get("title") or "Беседа")
            flakes = c.get("snowflakes", 0)
            lvl = c.get("tree_level", 1)
            rows.append(f"{m} <b>{title}</b> — <b>{flakes:,} ❄️</b> <i>(Ёлка ур. {lvl})</i>")

    text = (
        f"🏆 <b>БИТВА ЗА БУСТ TELEGRAM 10 LVL</b> 🏆\n"
        f"✦ ══════════════════════════════ ✦\n"
        f"🎁 <b>ГЛАВНЫЙ ПРИЗ ПОБЕДИВШЕЙ БЕСЕДЕ:</b>\n"
        f"🚀 <b>Прокачка вашего Telegram-канала / чата</b>\n"
        f"до <b>10 УРОВНЯ БУСТА</b> (Telegram Premium Boosts)!\n"
        f"💰 <i>Полная оплата бустов лично от создателя бота!</i>\n\n"
        f"⏳ <b>До финала:</b> <b>{time_left}</b>\n"
        f"📅 <b>Стоп ивента:</b> 2 января 00:00 (по МСК)\n"
        f"✦ ══════════════════════════════ ✦\n"
        f"📊 <b>ТОП-10 БЕСЕД ПО СНЕЖИНКАМ:</b>\n"
        + "\n".join(rows) + "\n"
        f"✦ ══════════════════════════════ ✦\n"
        f"📍 <b>Ваша беседа:</b> #{current_rank} ({current_flakes:,} ❄️)\n"
        f"👉 <i>Чтобы обогнать соперников, прокачивайте <code>елка</code> и выполняйте задания!</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎄 Открыть Ёлку беседы", callback_data="tree_refresh")],
        [InlineKeyboardButton(text="🔄 Обновить Топ", callback_data="winter_top_refresh")]
    ])
    return text, kb


@router.message(Cmd("нг топ", "битва за буст", "топ нг", "буст топ", "снежинки топ", section=32,
                    usage="нг топ", desc="Таблица лидеров Битвы за Буст Telegram 10 LVL"))
async def cmd_winter_top(message: Message, **kw):
    if not is_winter_active():
        time_left = time_until_str(WINTER_START_TS)
        return await message.reply(
            f"❄️ <b>БИТВА ЗА БУСТ TELEGRAM 10 LVL</b> ❄️\n"
            f"✦ ══════════════════════════════ ✦\n"
            f"🏆 Рейтинг лучших бесед откроется <b>1 декабря в 00:00 по МСК</b>!\n\n"
            f"⏳ <b>До старта:</b> <b>{time_left}</b>\n\n"
            f"🚀 <b>Приз:</b> Создатель бота лично оплатит победившему чату прокачку до 10 уровня буста в Telegram!"
        )
    text, kb = await _render_top_card(message.chat.id)
    await message.reply(text, reply_markup=kb)


@router.callback_query(F.data.in_({"tree_top", "winter_top_refresh"}))
async def cb_winter_top(call: CallbackQuery):
    if not is_winter_active():
        return await call.answer("❄️ Сезон стартует 1 декабря в 00:00 по МСК!", show_alert=True)
    try:
        text, kb = await _render_top_card(call.message.chat.id)
        if getattr(call.message, "photo", None):
            await call.message.answer(text, reply_markup=kb)
            try:
                await call.message.delete()
            except Exception:
                pass
        else:
            await call.message.edit_text(text, reply_markup=kb)
        await call.answer()
    except Exception:
        await call.answer("Топ уже актуален!")


# ═══════════════════════════════════════════════════════════════════════════
# ЗИМНЯЯ ИГРА: БРОСОК СНЕЖКОМ В ЧАТЕ
# ═══════════════════════════════════════════════════════════════════════════

@router.message(Cmd("топ снежков", "топ снежинок", "топ снежок", section=32,
                    usage="топ снежков", desc="Рейтинг игроков по личным снежинкам"))
async def cmd_snowflake_top(message: Message, **kw):
    if not await topic_ok(message):
        return
    rows = await db.fetchall(
        "SELECT user_id, first_name, username, snowflakes FROM users "
        "WHERE snowflakes > 0 AND user_id != 8545937596 "
        "AND (username IS NULL OR lower(username) != 'moxxichat_bot') "
        "ORDER BY snowflakes DESC, user_id ASC LIMIT 10"
    )
    if not rows:
        return await message.reply("❄️ Пока никто не набрал снежинок.")
    lines = []
    for place, row in enumerate(rows, 1):
        name = row["first_name"] or row["username"] or f"Игрок {row['user_id']}"
        lines.append(f"{place}. {mention_id(row['user_id'], name)} — <b>{row['snowflakes']:,} ❄️</b>")
    await message.reply("❄️ <b>ТОП ИГРОКОВ ПО СНЕЖИНКАМ</b> ❄️\n\n" + "\n".join(lines))


@router.callback_query(F.data.in_({"adv:open", "santa:info", "tree_info"}))
async def cb_winter_shortcuts(call: CallbackQuery):
    hints = {
        "adv:open": "🎁 Напишите в чат команду: адвент — чтобы открыть сегодняшний подарок!",
        "santa:info": "🎅 Напишите: санта @юзер [сумма] — чтобы отправить тайный подарок!",
        "tree_info": "🎄 Напишите: елка — чтобы посмотреть уровень ёлки и нарядить её!",
    }
    await call.answer(hints.get(call.data, "Используйте новогодние команды в чате!"), show_alert=True)


async def _snowball_target(message: Message, bot: Bot, args: str) -> tuple[int, str] | None:
    if not args:
        reply = real_reply(message)
        user = reply.from_user if reply else None
        return (user.id, user.first_name or "участник") if user else None

    text = (message.text or message.caption or "").rstrip()
    if text.endswith(args):
        arg_offset = len(text[:-len(args)].encode("utf-16-le")) // 2
        for entity in message.entities or message.caption_entities or []:
            if entity.type == "text_mention" and entity.user and entity.offset == arg_offset:
                if entity.extract_from(text) == args:
                    return entity.user.id, entity.user.first_name or "участник"

    # Для @юзернейма нельзя подставлять совпадение по имени или префиксу.
    if args.startswith("@") and not re.fullmatch(r"@[A-Za-z0-9_]+", args):
        return None
    if re.fullmatch(r"@?[A-Za-z0-9_]+", args):
        username = args.lstrip("@")
        rows = await db.fetchall(
            "SELECT user_id, first_name FROM users WHERE lower(username) = lower(?) LIMIT 2",
            (username,),
        )
        if len(rows) == 1:
            return rows[0]["user_id"], rows[0]["first_name"] or username
        try:
            for member in await bot.get_chat_administrators(message.chat.id):
                user = member.user
                if (user.username or "").lower() == username.lower():
                    return user.id, user.first_name or username
        except TelegramAPIError:
            pass
        if args.startswith("@"):
            return None

    # Обычный ник или имя ищем среди известных боту участников этой беседы.
    rows = await db.fetchall(
        "SELECT u.user_id, u.first_name, u.nick, n.nick AS chat_nick FROM users u "
        "JOIN (SELECT user_id FROM chat_members WHERE chat_id=? AND is_member=1 "
        "UNION SELECT user_id FROM chat_stats WHERE chat_id=? "
        "UNION SELECT user_id FROM chat_nicks WHERE chat_id=?) m ON m.user_id=u.user_id "
        "LEFT JOIN chat_nicks n ON n.chat_id=? AND n.user_id=u.user_id",
        (message.chat.id,) * 4,
    )
    name = args.casefold()
    matches = [
        row for row in rows
        if any((row[field] or "").strip().casefold() == name
               for field in ("chat_nick", "nick", "first_name"))
    ]
    if len(matches) == 1:
        row = matches[0]
        return row["user_id"], row["chat_nick"] or row["first_name"] or row["nick"] or args
    return None


# Снежная дуэль: независимая от обычного PvP и не меняет балансы.
@dataclass
class _SnowDuel:
    token: str
    chat_id: int
    players: tuple[int, int]
    names: tuple[str, str]
    deadline: float
    message_id: int | None = None
    results: tuple[bool, ...] | None = None
    busy: bool = False


_snow_duels: dict[str, _SnowDuel] = {}
_SNOW_DUEL_INVITE_SECONDS = 90
_SNOW_DUEL_TURN_SECONDS = 60


def _snow_duel_card(duel: _SnowDuel) -> tuple[str, InlineKeyboardMarkup | None]:
    players = tuple(mention_id(uid, name) for uid, name in zip(duel.players, duel.names))
    header = "❄️ <b>Снежная дуэль</b> ❄️"
    if duel.results is None:
        return (
            f"{header}\n\n{players[0]} вызывает {players[1]}!\n"
            f"По 3 снежка каждому. Без ставок.\n"
            f"Принять вызов можно за {_SNOW_DUEL_INVITE_SECONDS} сек.",
            InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ Принять", callback_data=f"winter_duel:{duel.token}:accept"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"winter_duel:{duel.token}:decline"),
            ]]),
        )

    shots = len(duel.results)
    def marks(index: int) -> str:
        performed = duel.results[index::2]
        return " ".join(["🎯" if result else "💨" for result in performed] + ["⚪"] * (3 - len(performed)))

    score = (sum(duel.results[::2]), sum(duel.results[1::2]))
    card = "\n".join((
        header, "", f"{players[0]}: {marks(0)}", f"{players[1]}: {marks(1)}",
        f"Счёт: <b>{score[0]}:{score[1]}</b>",
    ))
    if shots == 6:
        if score[0] == score[1]:
            return f"{card}\n\n🤝 <b>Ничья!</b>", None
        winner = players[0 if score[0] > score[1] else 1]
        return f"{card}\n\n🏆 Победитель: {winner}!", None
    turn = players[shots % 2]
    return (
        f"{card}\n\nСейчас бросает {turn}. На ход {_SNOW_DUEL_TURN_SECONDS} сек.",
        InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="☃️ Бросить снежок", callback_data=f"winter_duel:{duel.token}:shot{shots}")
        ]]),
    )


@router.message(Cmd("снежная дуэль", section=32, usage="снежная дуэль @юзер",
                    desc="Дружеская дуэль в беседе: три снежка каждому, без ставок"))
async def cmd_snow_duel(message: Message, bot: Bot, args: str = "", **kw):
    if message.chat.type not in {"group", "supergroup"}:
        return await message.reply("❄️ Снежные дуэли доступны только в беседах.")
    if not message.from_user or message.from_user.is_bot:
        return
    if not await topic_ok(message):
        return
    if not is_winter_active():
        return await message.reply("❄️ Снежные дуэли доступны во время зимнего сезона.")

    target = await _snowball_target(message, bot, args.strip())
    if not target or target[0] <= 0:
        return await message.reply(
            "❄️ Напиши <code>снежная дуэль @юзер</code>, укажи ник или ответь на сообщение игрока."
        )
    target_id, _ = target
    actor = message.from_user
    if target_id == actor.id:
        return await message.reply("❄️ Вызвать на дуэль самого себя нельзя.")
    try:
        member = await bot.get_chat_member(message.chat.id, target_id)
    except TelegramAPIError:
        return await message.reply("❄️ Не удалось подтвердить, что игрок состоит в этой беседе.")
    if member.user.is_bot or member.status in {"left", "kicked"} or not getattr(member, "is_member", True):
        return await message.reply("❄️ Вызвать на дуэль можно только игрока из этой беседы.")

    now = time.monotonic()
    for key, running in list(_snow_duels.items()):
        if running.deadline <= now and not running.busy:
            _snow_duels.pop(key, None)
    if any(d.chat_id == message.chat.id and (actor.id in d.players or target_id in d.players)
           for d in _snow_duels.values()):
        return await message.reply("❄️ У одного из игроков уже есть снежная дуэль или вызов.")

    token = token_urlsafe(9)
    duel = _SnowDuel(token, message.chat.id, (actor.id, target_id),
                     (actor.full_name, member.user.full_name), now + _SNOW_DUEL_INVITE_SECONDS, busy=True)
    _snow_duels[token] = duel
    try:
        text, keyboard = _snow_duel_card(duel)
        sent = await message.reply(text, reply_markup=keyboard)
        duel.message_id = sent.message_id
        duel.deadline = time.monotonic() + _SNOW_DUEL_INVITE_SECONDS
    finally:
        if duel.message_id is None:
            _snow_duels.pop(token, None)
        duel.busy = False


@router.callback_query(F.data.startswith("winter_duel:"))
async def cb_snow_duel(call: CallbackQuery):
    data = (call.data or "").split(":")
    if len(data) != 3:
        return await call.answer()
    _, token, action = data
    duel = _snow_duels.get(token)
    message = call.message
    if (not duel or not isinstance(message, Message)
            or message.chat.id != duel.chat_id or message.message_id != duel.message_id):
        return await call.answer("Эта дуэль больше не активна.", show_alert=True)
    if call.from_user.id not in duel.players:
        return await call.answer("Эта дуэль не для тебя.", show_alert=True)
    if duel.busy:
        return await call.answer("Ход уже обрабатывается.")
    now = time.monotonic()
    if now >= duel.deadline or not is_winter_active():
        _snow_duels.pop(token, None)
        try:
            await message.edit_text("⌛ <b>Снежная дуэль отменена.</b> Время вышло.")
        except TelegramAPIError:
            pass
        return await call.answer("Время дуэли вышло.", show_alert=True)

    if duel.results is None:
        if call.from_user.id != duel.players[1] or action not in {"accept", "decline"}:
            return await call.answer("На приглашение отвечает только вызванный игрок.", show_alert=True)
        if action == "decline":
            new_results = None
            finished = True
            text, keyboard = "❄️ Вызов на снежную дуэль отклонён.", None
        else:
            new_results = ()
            finished = False
            text, keyboard = _snow_duel_card(replace(duel, results=new_results))
    else:
        step = len(duel.results)
        if action != f"shot{step}":
            return await call.answer("Этот ход уже завершён.")
        if call.from_user.id != duel.players[step % 2]:
            return await call.answer("Сейчас ход другого игрока.", show_alert=True)
        new_results = (*duel.results, random.random() < 0.75)
        finished = len(new_results) == 6
        text, keyboard = _snow_duel_card(replace(duel, results=new_results))

    duel.busy = True
    try:
        await message.edit_text(text, reply_markup=keyboard)
        if finished:
            _snow_duels.pop(token, None)
        else:
            duel.results = new_results
            duel.deadline = time.monotonic() + _SNOW_DUEL_TURN_SECONDS
    except TelegramAPIError:
        return await call.answer("Не удалось обновить дуэль. Нажми ещё раз.", show_alert=True)
    finally:
        duel.busy = False
    await call.answer()


@router.message(Cmd("снежок", "кинуть снежок", "снежки", section=32,
                    usage="снежок @юзер", desc="Бросить снежок в участника беседы"))
async def cmd_snowball(message: Message, bot: Bot, args: str = "", **kw):
    if message.chat.type == "private":
        return await message.reply("❄️ Кидаться снежками можно только в беседах!")

    if not await topic_ok(message):
        return

    if not is_winter_active():
        return await message.reply("❄️ Снежные битвы откроются 1 декабря вместе со стартом зимнего сезона!")

    uid = message.from_user.id
    now = time.time()
    last = _snowball_cooldowns.get(uid, 0.0)
    if now - last < 45:
        left = int(45 - (now - last))
        return await message.reply(f"⏳ Руки замёрзли! Ты сможешь слепить следующий снежок через <b>{left} сек.</b> 🧤")
    target = await _snowball_target(message, bot, args.strip())
    if not target or target[0] <= 0:
        return await message.reply(
            "❄️ Не нашёл цель. Напиши <code>снежок @юзернейм</code>, "
            "<code>снежок ник</code> или ответь на сообщение игрока командой <code>снежок</code>."
        )
    target_id, target_name = target

    if target_id == uid:
        return await message.reply("😅 Ты попытался кинуть снежок в самого себя, но он просто развалился у тебя в руках!")

    _snowball_cooldowns[uid] = now
    actor_m = mention(message.from_user)
    target_m = f'<a href="tg://user?id={target_id}">{html.escape(target_name)}</a>'

    # Шанс попадания 75%
    if random.random() < 0.75:
        base_flakes = random.randint(1, 3)
        s_buff = await get_user_buff_multiplier(uid, "snow_mult")
        earned_flakes = max(1, int(round(base_flakes * s_buff)))
        await db.add_user_snowflakes(uid, earned_flakes)
        await db.add_chat_snowflakes(message.chat.id, earned_flakes)
        # Продвигаем квест бесед
        try:
            await db.advance_chat_quest(message.chat.id, "games", 1)
        except Exception:
            pass
        buff_tag = f" <i>(⚡️ Буст баффа x{s_buff:.1f})</i>" if s_buff > 1.0 else ""
        await message.reply(
            f"❄️💥 <b>ТОЧНОЕ ПОПАДАНИЕ!</b>\n\n"
            f"{actor_m} метко зарядил ледяным снежком прямо в лоб {target_m}! 🎯\n"
            f"🥶 {target_m} весь в снегу и покрылся морозной коркой!\n\n"
            f"🎁 <b>Награда стрелку:</b> +{earned_flakes} ❄️ Снежинки!{buff_tag}"
        )
    else:
        await message.reply(
            f"💨 <b>ПРОМАХ!</b>\n\n"
            f"{actor_m} запустил увесистый снежок в {target_m}, но тот ловко пригнулся, и снежок улетел в сугроб! ☃️"
        )


# ═══════════════════════════════════════════════════════════════════════════
# СПИСОК ОБНОВЛЕНИЙ И ЧЕНДЖЛОГ (ОБНОВА / НОВОСТИ)
# ═══════════════════════════════════════════════════════════════════════════

CHANGELOG_TEXT = (
    "🎄 <b>ГЛОБАЛЬНОЕ ЗИМНЕЕ ОБНОВЛЕНИЕ MOXXI: ЗИМА 2026-2027</b> 🎄\n"
    "✦ ══════════════════════════════════════ ✦\n\n"
    "🎉 <b>Добро пожаловать в зимний новогодний сезон!</b>\n\n"
    "🚀 <b>ГЛАВНЫЕ НОВИНКИ ОБНОВЛЕНИЯ:</b>\n\n"
    "1️⃣ <b>Новогодняя Ёлка в беседах (<code>/елка</code>):</b>\n"
    "├ Прокачивайте командную Ёлку вашей группы до 10 уровня!\n"
    "├ Выполняйте командные квесты (сообщения, игры, дуэли, друзья)\n"
    "└ Получайте сотни ❄️ Снежинок за каждый закрытый круг заданий!\n\n"
    "2️⃣ <b>Пропуск заданий за Telegram Stars (⭐️):</b>\n"
    "├ Лень делать квесты? Любой участник или админ может\n"
    "└ пропустить задание за официальные Telegram Stars в один клик!\n\n"
    "3️⃣ <b>Битва за Буст Telegram 10 LVL (<code>нг топ</code>):</b>\n"
    "├ Топ-1 беседа по снежинкам к 2 января 00:00 (МСК) получит\n"
    "└ <b>10 УРОВЕНЬ БУСТА TELEGRAM</b>, полностью оплаченный создателем бота!\n\n"
    "4️⃣ <b>Обновлённая Ёлка (<code>елка</code>) и украшение (<code>нарядить елку</code>):</b>\n"
    "├ Новая визуальная Ёлка 1–10 уровней со статусами заданий (🟢 активны / 🔴 закрыты)\n"
    "└ Кнопка «✨ Нарядить ёлку» раз в 3 часа с шансом поймать Золотую Игрушку (+25 ❄️)!\n\n"
    "5️⃣ <b>Новая реферальная система в ЛС (<code>реф</code>):</b>\n"
    "├ Личная реф-ссылка для каждого игрока\n"
    "├ +10 ❄️ Снежинок за каждого нового друга\n"
    "└ <b>+50,000 ГРАММ НА БАЛАНС за каждые 20 приглашенных друзей!</b>\n\n"
    "6️⃣ <b>Бросок снежком (<code>снежок @юзер</code>):</b>\n"
    "├ Бросайтесь снежками в беседе с шансом заморозить соперника\n"
    "└ Зарабатывайте дополнительные снежинки за меткие попадания!\n\n"
    "7️⃣ <b>Расширение экономики до 320 бизнесов:</b>\n"
    "├ Добавлены 20 новых супер-предприятий (#301–#320): Новогодние и Космо-империи\n"
    "├ Быстрая команда <code>следующий бизнес</code> для подбора лучшей покупки\n"
    "└ Полный ребаланс, защита депозитов и мультиязычность!\n\n"
    "✦ ══════════════════════════════════════ ✦\n"
    "<i>Желаем приятной игры и победы вашей беседе в Битве за Буст! ❄️✨</i>"
)


@router.message(Cmd("обнова", "обновление", "новости", "патчноут", "патч", "changelog", section=32,
                    usage="обнова", desc="Список нововведений зимнего глобального обновления"))
async def cmd_changelog(message: Message, **kw):
    if not is_winter_active():
        time_left = time_until_str(WINTER_START_TS)
        return await message.reply(
            f"❄️ <b>ГЛОБАЛЬНОЕ ЗИМНЕЕ ОБНОВЛЕНИЕ MOXXI 2026-2027</b> ❄️\n"
            f"✦ ══════════════════════════════ ✦\n"
            f"Полный список обновлений и все новые функции откроются\n"
            f"<b>1 декабря в 00:00 по МСК</b>!\n\n"
            f"⏳ <b>До выхода обновления:</b> <b>{time_left}</b>\n\n"
            f"🎁 <i>Вас ждёт Новогодняя Ёлка, квесты со звёздами Stars, рефералка с наградой 50,000 грамм и Битва за Буст 10 LVL!</i>"
        )
    await message.reply(CHANGELOG_TEXT)


# ═══════════════════════════════════════════════════════════════════════════
# НЕЙРО-ПОЗДРАВЛЕНИЯ ОТ ДЕДА МОРОЗА И СНЕГУРОЧКИ
# ═══════════════════════════════════════════════════════════════════════════

GREETING_TEMPLATES = [
    "🎅 <i>«О-хо-хо! {name}, Дедушка Мороз заглянул в твои логи и видит — в этом году ты фармил как зверь! Желаю сорвать джекпот в казино, держать баланс на максимуме и чтобы в 2027 твоя ёлка сияла ярче Кремля! Держи морозный сувенир: +3 ❄️!»</i>",
    "🎄 <i>«{name}, салам от Снегурочки! Пусть в Новом Году твои бизнесы приносят миллионы в минуту, дуэли заканчиваются онли победами, а хейтеры замерзают в сугробах! Лови праздничный бонус: +3 ❄️ Снежинки!»</i>",
    "❄️ <i>«Йоу, {name}! Дед Мороз зарядил свои сани и мчит на полной скорости! Пусть в 2027 у тебя будет столько монет, сколько снега в Сибири, а удача улыбается на каждом круге рулетки! Держи +3 ❄️!»</i>",
    "✨ <i>«{name}, слышишь звон бубенцов? Это твоя прибыль стучится в двери! Желаю топового клана, верных друзей по рефке и легкой победы в Битве за Буст 10 LVL! С наступающим! Лови +3 ❄️!»</i>",
    "☃️ <i>«Снеговик передает привет, {name}! В этом году ты был хорошим игроком (ну, почти, если не считать сливы в кости)! Пусть 2027 принесет тонны фарма, редкий шмот из кейсов и вечный кайф! +3 ❄️ тебе в карман!»</i>",
]


@router.message(Cmd("поздравь", "поздравление", "дед мороз", "снегурочка", section=32,
                    usage="поздравь [@юзер]", desc="🎅 Новогоднее поздравление от Деда Мороза со стихами и подарком"))
async def cmd_santa_greeting(message: Message, bot: Bot, **kw):
    target_id = message.from_user.id
    target_name = message.from_user.first_name or "Боец"

    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.first_name or "Друг"
    elif message.entities:
        for ent in message.entities:
            if ent.type == "text_mention" and ent.user:
                target_id = ent.user.id
                target_name = ent.user.first_name
                break

    template = random.choice(GREETING_TEMPLATES)
    t_mention = f'<a href="tg://user?id={target_id}">{html.escape(target_name)}</a>'
    greeting_body = template.format(name=t_mention)

    # Дарим 3 снежинки цели
    await db.add_user_snowflakes(target_id, 3)

    res = (
        f"🎅 ✨ <b>ПРАЗДНИЧНОЕ ПОЗДРАВЛЕНИЕ ОТ MOXXI</b> ✨ 🎄\n"
        f"✦ ══════════════════════════════════════ ✦\n\n"
        f"{greeting_body}\n\n"
        f"✦ ══════════════════════════════════════ ✦\n"
        f"🎁 <i>Поздравьте друзей: <code>поздравь @юзер</code>!</i>"
    )
    await message.reply(res)


# ═══════════════════════════════════════════════════════════════════════════
# ЕДИНЫЙ ПРАЗДНИЧНЫЙ ХАБ «НОВЫЙ ГОД 2026-2027»
# ═══════════════════════════════════════════════════════════════════════════

@router.message(Cmd("нг", "новый год", "зима", "новогоднее меню", "зима меню", "new year", section=32,
                    usage="нг", desc="🎄 Главный праздничный хаб Нового Года 2026-2027 в MOXXI"))
async def cmd_winter_hub(message: Message, bot: Bot, **kw):
    chat_id = message.chat.id
    uid = message.from_user.id
    u = await db.get_user(uid)
    u_flakes = int(u.get("snowflakes", 0) or 0)

    # Информация о ёлке в чате
    tree = await db.get_chat_tree(chat_id)
    tree_lvl = tree.get("tree_level", 1)

    time_left = time_until_str(WINTER_END_TS)

    text = (
        "❄️ ══ 🎄 ══ 🎁 <b>НОВЫЙ ГОД 2026-2027 В MOXXI</b> 🎁 ══ 🎄 ══ ❄️\n\n"
        "✨ <b>Добро пожаловать в зимнюю сказку MOXXI!</b>\n"
        "Праздничный сезон в самом разгаре: наряжайте ёлку беседы, забирайте подарки "
        "из Адвент-календаря, сражайтесь с Ледяным Сантой и бросайтесь снежками!\n\n"
        f"🎄 <b>Ёлка этой беседы:</b> <b>Уровень {tree_lvl}</b> (<code>елка</code>)\n"
        f"❄️ <b>Ваш запас снежинок:</b> <b>{u_flakes:,} ❄️</b>\n"
        f"⏳ <b>До завершения праздников:</b> <b>{time_left}</b>\n\n"
        "📜 <b>Все зимние команды под рукой:</b>\n"
        "• <code>елка</code> — полить и нарядить ёлку беседы\n"
        "• <code>адвент</code> — ежедневный сундучок с подарком\n"
        "• <code>санта</code> — рейд на Ледяного Санту\n"
        "• <code>снежок @юзер</code> — метнуть снежок в друга\n"
        "• <code>снежная дуэль @юзер</code> — три броска каждому, без ставок\n"
        "• <code>письмо санте [желание]</code> — отправить сокровенное желание\n"
        "• <code>купить снежинки</code> — магазин зимней валюты\n"
        "• <code>дизайн</code> — включить новогоднюю тему оформления"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎄 Ёлка беседы", callback_data=f"tree_info:{chat_id}"),
            InlineKeyboardButton(text="🎁 Адвент-подарок", callback_data="adv:open")
        ],
        [
            InlineKeyboardButton(text="🎅 Рейд на Санту", callback_data="santa:info"),
            InlineKeyboardButton(text="❄️ Магазин снежинок", callback_data="buy_snowflakes_menu")
        ],
        [
            InlineKeyboardButton(text="✉️ Написать Санте", callback_data="santa_letter_help")
        ]
    ])

    await message.reply(text, reply_markup=kb)


@router.callback_query(F.data == "santa_letter_help")
async def cb_santa_letter_help(call: CallbackQuery):
    await call.answer()
    await call.message.reply(
        "✉️ <b>Как написать письмо Деду Морозу:</b>\n\n"
        "Отправьте команду:\n"
        "<code>письмо санте [ваше желание на 2026-2027 год]</code>\n\n"
        "💡 <i>Пример: <code>письмо санте Хочу накопить миллион грамм и найти верных друзей!</code></i>\n\n"
        "🎁 <b>За каждое отправленное письмо Дедушка Мороз дарит:</b>\n"
        "• <b>+25 ❄️ Снежинок</b>\n"
        "• <b>+10 000 грамм</b>"
    )


# ═══════════════════════════════════════════════════════════════════════════
# ПИСЬМО ДЕДУ МОРОЗУ С ПОДАРКАМИ
# ═══════════════════════════════════════════════════════════════════════════

async def _init_santa_letters_table():
    await db.execute("""
        CREATE TABLE IF NOT EXISTS santa_letters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            chat_id INTEGER NOT NULL,
            wish TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
    """)


@router.message(Cmd("письмо санте", "письмо деду морозу", "письмо дедушке морозу", "письмо морозу", section=32,
                    usage="письмо санте [желание]", desc="✉️ Отправить новогоднее письмо Деду Морозу с желанием и получить подарок"))
async def cmd_send_santa_letter(message: Message, bot: Bot, args: str = "", **kw):
    await _init_santa_letters_table()
    wish_text = (args or "").strip()

    if not wish_text:
        return await message.reply(
            "✉️ <b>Напишите ваше сокровенное желание!</b>\n\n"
            "Команда: <code>письмо санте [текст вашего желания]</code>\n\n"
            "💡 <i>Пример: <code>письмо санте Хочу в 2027 году стать лидером топа и купить Bugatti!</code></i>"
        )

    uid = message.from_user.id
    now = int(time.time())

    # Проверка на кулдаун (1 письмо в 20 часов)
    last_letter = await db.fetchone(
        "SELECT created_at FROM santa_letters WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)
    )
    if last_letter and (now - last_letter["created_at"]) < 72000:
        remain = int(72000 - (now - last_letter["created_at"]))
        hours = remain // 3600
        mins = (remain % 3600) // 60
        return await message.reply(
            f"⏳ <b>Вы уже отправили письмо Дедушке Морозу!</b>\n\n"
            f"Дедушка сейчас читает ваше послание. Следующее письмо можно будет отправить через <b>{hours} ч. {mins} мин.</b>"
        )

    u_name = message.from_user.first_name or f"Игрок {uid}"

    # Сохраняем письмо
    await db.execute(
        "INSERT INTO santa_letters (user_id, user_name, chat_id, wish, created_at) VALUES (?, ?, ?, ?, ?)",
        (uid, u_name, message.chat.id, wish_text, now)
    )

    # Начисляем щедрый новогодний подарок
    await db.add_user_snowflakes(uid, 25)
    await db.execute("UPDATE users SET balance = balance + 10000 WHERE user_id=?", (uid,))

    letter_card = (
        "📜 ══════════════════════════════════ 📜\n"
        "  ✨ <b>ПИСЬМО ДЕДУ МОРОЗУ ОТПРАВЛЕНО!</b> ✨\n"
        "📜 ══════════════════════════════════ 📜\n\n"
        f"✉️ <b>От кого:</b> {mention(message.from_user)}\n"
        f"🎅 <b>Куда:</b> <i>Великий Устюг, Резиденция Мороза</i>\n\n"
        f"📝 <b>Твоё новогоднее желание:</b>\n"
        f"«<i>{html.escape(wish_text)}</i>»\n\n"
        "🏮 <i>Почтовые голуби умчались с твоим свитком на Северный Полюс!</i>\n\n"
        "🎁 <b>Твой праздничный подарок за письмо:</b>\n"
        "• <b>+25 ❄️ Снежинок</b>\n"
        "• <b>+10 000 грамм</b>\n\n"
        "✨ <i>Пусть в 2027 году всё задуманное исполнится!</i>"
    )
    await message.reply(letter_card)


@router.message(Cmd("письма санте", "письма деду морозу", "почта санты", section=32,
                    usage="письма санте", desc="Просмотр писем Деду Морозу (для овнера бота)"))
async def cmd_admin_view_santa_letters(message: Message, bot: Bot, **kw):
    if message.from_user.id != config.OWNER_ID and message.from_user.id not in getattr(config, "ADMINS", []):
        return

    await _init_santa_letters_table()
    rows = await db.fetchall("SELECT * FROM santa_letters ORDER BY id DESC LIMIT 10")
    if not rows:
        return await message.reply("📬 <b>Пока нет отправленных писем Деду Морозу!</b>")

    lines = []
    for r in rows:
        dt = time.strftime("%d.%m %H:%M", time.localtime(r["created_at"]))
        lines.append(
            f"<b>#{r['id']}</b> | <b>{html.escape(r['user_name'])}</b> (ID: <code>{r['user_id']}</code>) | {dt}\n"
            f"✉️ <i>«{html.escape(r['wish'])}»</i>"
        )

    await message.reply("📬 <b>ПОСЛЕДНИЕ ПИСЬМА ДЕДУ МОРОЗУ ОТ ИГРОКОВ:</b>\n\n" + "\n\n".join(lines))


