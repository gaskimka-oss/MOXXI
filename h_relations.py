"""Модуль отношений и браков (ОТН): 1 в 1 в системе MOXXI.

Включает:
- Создание отношений, брак, развод
- Прокачка отношений по уровням (1-8) с 15 уникальными действиями и таймерами
- VIP и VIP+ бонусы к очкам любви (+25% и +50%)
- Механика «Обида» и «Задобрить» (1-15 баллов каждые 5 мин до 100)
- Совместное имущество и покупка за монеты
- Дети (рождение, уход)
- Интерактивное Inline-меню («отн меню»)
"""
from __future__ import annotations

from datetime import datetime
import html
import random
import re
import time
from typing import Optional

from aiogram import Bot, F, Router
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, InputMediaPhoto, Message)

import db
from core_rel_card import (BG_THEMES, COUPLE_BIZ_LEVELS, MSK_TZ, SHIELD_24H_PRICE,
                           calc_couple_biz_accumulated, get_rel_empire,
                           render_couple_card_png)
from core_rel_world import (DAILY_BASE_UPKEEP, RP_STAT_LABELS, UNION_TITLES,
                            add_history, add_sparks_warmth, advance_quest,
                            generate_union_certificate, get_house, get_rel_pets,
                            get_user_gender, get_world_state)
from rel_world_handlers import world_router
from core_registry import Cmd
from core_resolve import human_period, resolve_target
from utils import hms, mention, mention_id, parse_amount

router = Router(name="relations")
S_REL = 20

# --- Каталог действий прокачки отношений ---
# key: (название, эмодзи, xp, цена_монет, кд_секунд, мин_уровень, глагол)
REL_ACTIONS = {
    "комплимент": ("Сделать комплимент", "💬", 5, 3, 600, 1, "делает нежный комплимент для"),
    "анекдот": ("Рассказать анекдот", "😄", 10, 5, 900, 1, "рассказывает смешной анекдот для"),
    "еда": ("Поделиться едой", "🍟", 20, 10, 1200, 2, "делится вкусной едой с"),
    "мем": ("Кинуть мем", "🖼", 20, 10, 1200, 2, "присылает отборный мем для"),
    "поговорить": ("Поговорить", "💭", 30, 15, 1200, 3, "мило беседует с"),
    "обнимать": ("Обнимать", "🤗", 30, 15, 1200, 3, "крепко обнимает"),
    "шоколад": ("Подарить шоколадку", "🍫", 50, 25, 1800, 4, "дарит вкусную шоколадку для"),
    "погулять": ("Пригласить погулять", "🚶", 70, 35, 2700, 4, "идёт на прогулку с"),
    "завтрак": ("Сделать завтрак", "🍳", 100, 50, 3600, 5, "готовит потрясающий завтрак для"),
    "конфеты": ("Подарить конфеты", "🍬", 100, 50, 3600, 5, "дарит коробку сладких конфет для"),
    "цветы": ("Подарить цветы", "💐", 150, 75, 5400, 5, "дарит роскошный букет цветов для"),
    "кино": ("Сходить в кино", "🎬", 200, 100, 7200, 6, "идёт на киносеанс с"),
    "душа": ("Поговорить по душам", "💞", 300, 150, 10800, 6, "говорит по душам под звёздами с"),
    "клуб": ("Пригласить в клуб", "🎶", 500, 238, 18000, 7, "зажигает в ночном клубе с"),
    "сюрприз": ("Устроить сюрприз", "🎊", 750, 356, 28800, 7, "устраивает грандиозный сюрприз для"),
    "подарок": ("Сделать большой подарок", "🎁", 3000, 1350, 86400, 8, "вручает роскошный подарок для"),
}

# --- Ювелирный салон: Обручальные кольца и перманентные эффекты ---
RINGS = {
    "1": {
        "id": "1",
        "key": "copper",
        "name": "🥉 Медное кольцо верности",
        "price": 15_000,
        "bonus_desc": "+10% к очкам любви за все действия",
        "love_mult": 1.10,
        "bank_bonus": 0.0,
        "badge": "🥉",
    },
    "2": {
        "id": "2",
        "key": "silver",
        "name": "🥈 Серебряное кольцо страсти",
        "price": 75_000,
        "bonus_desc": "+25% к очкам любви, +0.2% к банку семьи",
        "love_mult": 1.25,
        "bank_bonus": 0.2,
        "badge": "🥈",
    },
    "3": {
        "id": "3",
        "key": "gold",
        "name": "🥇 Золотое кольцо вечности",
        "price": 350_000,
        "bonus_desc": "+40% к очкам любви, +0.5% к банку семьи",
        "love_mult": 1.40,
        "bank_bonus": 0.5,
        "badge": "🥇",
    },
    "4": {
        "id": "4",
        "key": "sapphire",
        "name": "💎 Платиновое кольцо с сапфиром",
        "price": 1_500_000,
        "bonus_desc": "+60% к очкам любви, +1.0% к банку семьи",
        "love_mult": 1.60,
        "bank_bonus": 1.0,
        "badge": "💎",
    },
    "5": {
        "id": "5",
        "key": "diamond",
        "name": "👑 Бриллиантовое кольцо истинной любви",
        "price": 7_500_000,
        "bonus_desc": "+90% к очкам любви, +1.5% к банку семьи",
        "love_mult": 1.90,
        "bank_bonus": 1.5,
        "badge": "👑",
    },
    "6": {
        "id": "6",
        "key": "infinity",
        "name": "🌌 Кольцо Всевластия и Звёзд",
        "price": 30_000_000,
        "bonus_desc": "+150% к любви, +2.5% к банку, титул «Вечная Любовь 🌌»",
        "love_mult": 2.50,
        "bank_bonus": 2.5,
        "badge": "🌌",
    },
}

# Синонимы действий
ACTION_ALIASES = {
    "сделать комплимент": "комплимент",
    "комплимент": "комплимент",
    "похвалить": "комплимент",
    "отн комплимент": "комплимент",
    "рассказать анекдот": "анекдот",
    "анекдот": "анекдот",
    "шутка": "анекдот",
    "пошутить": "анекдот",
    "отн анекдот": "анекдот",
    "поделиться едой": "еда",
    "еда": "еда",
    "покормить": "еда",
    "угостить": "еда",
    "отн еда": "еда",
    "кинуть мем": "мем",
    "мем": "мем",
    "мемы": "мем",
    "мемчик": "мем",
    "скинуть мем": "мем",
    "отн мем": "мем",
    "поговорить": "поговорить",
    "поболтать": "поговорить",
    "беседа": "поговорить",
    "отн поговорить": "поговорить",
    "обнимашки": "обнимать",
    "обнимать": "обнимать",
    "обнять": "обнимать",
    "крепко обнять": "обнимать",
    "отн обнять": "обнимать",
    "шоколадка": "шоколад",
    "шоколад": "шоколад",
    "подарить шоколадку": "шоколад",
    "подарить шоколад": "шоколад",
    "отн шоколад": "шоколад",
    "гулять": "погулять",
    "погулять": "погулять",
    "прогулка": "погулять",
    "пригласить погулять": "погулять",
    "пойдем гулять": "погулять",
    "пойти гулять": "погулять",
    "отн погулять": "погулять",
    "отн гулять": "погулять",
    "сделать завтрак": "завтрак",
    "завтрак": "завтрак",
    "приготовить завтрак": "завтрак",
    "отн завтрак": "завтрак",
    "подарить конфеты": "конфеты",
    "конфеты": "конфеты",
    "конфетка": "конфеты",
    "отн конфеты": "конфеты",
    "подарить цветы": "цветы",
    "цветы": "цветы",
    "букет": "цветы",
    "подарить букет": "цветы",
    "розы": "цветы",
    "отн цветы": "цветы",
    "сходить в кино": "кино",
    "кино": "кино",
    "в кино": "кино",
    "фильм": "кино",
    "посмотреть кино": "кино",
    "посмотреть фильм": "кино",
    "отн кино": "кино",
    "по душам": "душа",
    "душа": "душа",
    "поговорить по душам": "душа",
    "отн душа": "душа",
    "отн по душам": "душа",
    "пригласить в клуб": "клуб",
    "клуб": "клуб",
    "в клуб": "клуб",
    "тусовка": "клуб",
    "пати": "клуб",
    "отн клуб": "клуб",
    "устроить сюрприз": "сюрприз",
    "сюрприз": "сюрприз",
    "романтический сюрприз": "сюрприз",
    "отн сюрприз": "сюрприз",
    "большой подарок": "подарок",
    "сделать подарок": "подарок",
    "подарок": "подарок",
    "сделать большой подарок": "подарок",
    "вручить подарок": "подарок",
    "отн подарок": "подарок",
}

# --- Каталог совместного имущества ---
PROPERTY_CATALOG = {
    "flat": ("Квартира-студия", "🏢", 5000, 1),
    "apartment": ("Элитные апартаменты", "🏙", 15000, 2),
    "house": ("Загородный коттедж", "🏡", 50000, 3),
    "villa": ("Вилла у океана", "🏰", 150000, 4),
    "sportcar": ("Спорткар Porsche", "🏎", 300000, 5),
    "yacht": ("Белоснежная яхта", "🛥", 600000, 6),
    "factory": ("Завод сладостей", "🏭", 1500000, 7),
    "island": ("Тропический остров", "🏝", 5000000, 8),
}


def progress_bar(current: int, total: int, length: int = 10) -> str:
    if total <= 0:
        return "░" * length
    filled = min(length, max(0, int((current / total) * length)))
    return "█" * filled + "░" * (length - filled)


def get_other_id(rel: dict, uid: int) -> int:
    return rel["user2_id"] if rel["user1_id"] == uid else rel["user1_id"]


async def _kids_summary_line(children: list[dict]) -> str:
    if not children:
        return "👶 <b>Дети:</b> Нет (<code>родить [Имя]</code> с 3 ур.)"
    from h_children import get_child_current_stats
    parts = []
    for ch in children[:2]:
        st = get_child_current_stats(ch)
        parts.append(f"{html.escape(ch['name'])} ({st['age_text']})")
    more = f" +{len(children) - 2}" if len(children) > 2 else ""
    return f"👶 <b>Дети ({len(children)}):</b> " + ", ".join(parts) + more


async def _get_rel_ring_info(rel_id: int) -> dict | None:
    try:
        r_row = await db.get_rel_ring(rel_id)
        if not r_row:
            return None
        r_key = r_row.get("ring_key") or r_row.get("key") or ""
        return next((x for x in RINGS.values() if x["key"] == r_key or x["id"] == str(r_key)), None)
    except Exception:
        return None


async def format_rel_card(rel: dict, bot: Bot, viewer_id: int | None = None) -> str:
    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    name1 = (u1["first_name"] or str(rel["user1_id"]))[:20]
    name2 = (u2["first_name"] or str(rel["user2_id"]))[:20]

    now_ts = int(time.time())
    elapsed = max(60, now_ts - int(rel["created_at"] or now_ts))
    days = elapsed // 86400
    hours = (elapsed % 86400) // 3600
    mins = (elapsed % 3600) // 60
    together_s = f"{days} дн. {hours} ч." if days > 0 else f"{max(1, hours)} ч. {mins} мин."

    lvl = int(rel["level"] or 1)
    xp = int(rel["xp"] or 0)
    next_xp = db.REL_LEVELS.get(lvl + 1)
    prev_xp = db.REL_LEVELS.get(lvl, 0)
    lvl_title = UNION_TITLES.get(lvl, "Союз")

    empire = await get_rel_empire(rel["id"])
    st = await get_world_state(rel["id"])
    house = await get_house(rel["id"])
    pets = await get_rel_pets(rel["id"])
    ring_info = await _get_rel_ring_info(rel["id"])
    ring_txt = ring_info["name"] if ring_info else "Нет"

    if next_xp:
        warm_line = f"{st['warmth']:,} ☀️ (Любовь {xp:,}/{next_xp:,})"
    else:
        warm_line = f"{st['warmth']:,} ☀️ (Любовь {xp:,} MAX)"

    if rel["offended_by"]:
        off_u = await db.get_user(rel["offended_by"])
        off_name = ((off_u["first_name"] if off_u else None) or str(rel["offended_by"]))[:16]
        act_status = f"💔 Обида ({html.escape(off_name)} · {rel['soothe_points']}/100)"
    else:
        cd_left = await db.get_rel_cooldown_left(rel["id"], viewer_id or rel["user1_id"], "q_kiss", 900)
        act_status = f"⏳ через {human_period(cd_left)}" if cd_left > 0 else "🟢 доступно"

    tree_txt = f"Ур. {st['tree_lvl']}/10 (❄️ {st['tree_snow']})" if int(st.get("tree_bought") or 0) else "ещё не поставили"
    house_txt = f"{house['meta']['emoji']} {house['meta']['name']}" if house else "пока нет"

    bank_bal, _ = await db.get_rel_bank_with_interest(rel["id"])
    biz_acc, biz_inc, _ = calc_couple_biz_accumulated(empire)
    biz_lvl = int(empire.get("biz_level", 0) or 0)
    biz_txt = f"Ур.{biz_lvl}/10 (+{biz_inc:,}/ч)" if biz_lvl else "не открыт"
    shield_until = int(empire.get("shield_until", 0) or 0)
    shield_txt = f"🛡️ {hms(shield_until - now_ts)}" if shield_until > now_ts else "выкл"
    children = await db.get_rel_children(rel["id"])
    kids_short = f"{len(children)} мал." if children else "нет"

    header_title = "💞 <b>СОЮЗ MOXXI</b>"
    if viewer_id:
        user_rels = await db.get_user_relationships(viewer_id)
        if len(user_rels) > 1:
            rel_idx = next((i + 1 for i, r in enumerate(user_rels) if r["id"] == rel["id"]), 1)
            main_tag = " · Основа" if rel_idx == 1 else ""
            header_title = f"💞 <b>СОЮЗ MOXXI [#{rel_idx}{main_tag} из {len(user_rels)}]</b>"

    rp_c = st.get("rp_counts") or {}
    rp_lines = [f"{lbl}: <b>{int(rp_c.get(k, 0))}</b>" for k, lbl in RP_STAT_LABELS]
    from core_rel_world import get_pregnancy
    preg = await get_pregnancy(rel["id"])
    preg_line = f"🤰 Беременность: <b>{preg['weeks']}/40 нед.</b>\n" if preg else ""
    duo_tag = "💠 <b>Duo Pass</b>" if st.get("duo_active") else "Нет"
    upkeep = int(st.get("daily_upkeep") or DAILY_BASE_UPKEEP)
    s_claimed = int(st.get("season_claimed") or 0)

    text = (
        f"{header_title}\n"
        f"💗 <b>Половинки:</b> {mention_id(rel['user1_id'], name1)} ❤️ {mention_id(rel['user2_id'], name2)}\n"
        f"🌈 <b>Уровень:</b> {lvl} · {lvl_title}\n"
        f"🌸 <b>Гармония:</b> {st['warmth']:,} ({xp:,}/{next_xp or 'MAX'})\n"
        f"💓 <b>Пульс:</b> <b>{st['sparks']:,}</b>\n"
        f"✨ <b>Действие:</b> {act_status}\n"
        f"{preg_line}"
        f"🎄 <b>Ёлка:</b> {tree_txt}\n"
        f"❄️ <b>Снежинки:</b> {st['tree_snow']}\n"
        f"<blockquote expandable>📝 <b>Подробнее</b>\n"
        f"📋 Номер союза: <code>#{6000000 + rel['id']}</code>\n"
        f"📉 Расход Пульса: <b>{upkeep} в сутки</b>\n"
        f"🕒 Вместе: <b>{together_s}</b>\n"
        f"💠 Duo Pass: {duo_tag}\n"
        f"🏆 Сезон: <b>{s_claimed}/10</b> (очк: {st.get('season_pts', 0)})\n"
        f"🏠 Дом: <b>{house_txt}</b> · 🐾 Питомцы: <b>{len(pets)}/3</b> · 👶 Дети: <b>{kids_short}</b>\n"
        f"💍 Кольцо: <b>{ring_txt}</b> · Огонёк: <b>{empire.get('streak', 1)} дн.</b>\n"
        f"🏦 Общак: <b>{bank_bal:,} 🪙</b> · 🏭 Отель: {biz_txt} (+{lvl * 3}% к бизам) · Щит: {shield_txt}"
        f"</blockquote>\n"
        f"<blockquote expandable>💞 <b>Обнимашки, поцелуи и остальное</b>\n"
        + "\n".join(rp_lines)
        + "</blockquote>"
    ).replace(",", " ")
    return text


def rel_main_keyboard(
    rel_id: int,
    viewer_id: int | None = None,
    total_rels: int = 1,
    cur_idx: int = 1,
    *,
    menu_open: bool = False,
    season_lvl: int = 0,
) -> InlineKeyboardMarkup:
    rows = []
    if viewer_id and total_rels > 1:
        prev_idx = total_rels if cur_idx <= 1 else cur_idx - 1
        next_idx = 1 if cur_idx >= total_rels else cur_idx + 1
        rows.append([
            InlineKeyboardButton(text="◀️ Пред.", callback_data=f"rel_nav:{viewer_id}:{prev_idx}"),
            InlineKeyboardButton(text=f"Пара {cur_idx}/{total_rels}", callback_data=f"rel_nav_list:{viewer_id}"),
            InlineKeyboardButton(text="След. ▶️", callback_data=f"rel_nav:{viewer_id}:{next_idx}"),
        ])

    rows.append([
        InlineKeyboardButton(text="✨ Действия", callback_data=f"rel_w:acts:{rel_id}"),
        InlineKeyboardButton(text="📝 Задания", callback_data=f"rel_w:quests:{rel_id}"),
    ])
    if not menu_open:
        rows.append([
            InlineKeyboardButton(text="🎄 Ёлка", callback_data=f"rel_w:tree:{rel_id}"),
            InlineKeyboardButton(text="🧭 Меню ▾", callback_data=f"rel_w:menu_open:{rel_id}"),
        ])
    else:
        rows.append([
            InlineKeyboardButton(text="🎄 Ёлка", callback_data=f"rel_w:tree:{rel_id}"),
            InlineKeyboardButton(text="🔼 Свернуть меню", callback_data=f"rel_w:menu_close:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text="🏠 Дом", callback_data=f"rel_w:home:{rel_id}"),
            InlineKeyboardButton(text="🐾 Питомцы", callback_data=f"rel_w:pets:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text="👶 Дети (рб)", callback_data=f"rel_ui:kids:{rel_id}"),
            InlineKeyboardButton(text="🎁 Подарки", callback_data=f"rel_w:gifts:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text=f"🏆 Сезон: {season_lvl} из 10", callback_data=f"rel_w:season:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text="💓 Пульс", callback_data=f"rel_w:sparks:{rel_id}"),
            InlineKeyboardButton(text="💠 Duo Pass", callback_data=f"rel_w:duo:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text="🥂 Медовый месяц", callback_data=f"rel_w:sbuy:{rel_id}:starter"),
            InlineKeyboardButton(text="🎁 Бонус +50💓", callback_data=f"rel_w:bonus50:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text="📜 Сертификат", callback_data=f"rel_w:cert:{rel_id}"),
            InlineKeyboardButton(text="📖 История", callback_data=f"rel_w:history:{rel_id}"),
        ])
        rows.append([
            InlineKeyboardButton(text="⚙️ Ещё", callback_data=f"rel_w:more:{rel_id}"),
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _show_text_panel(msg: Message, text: str, kb: InlineKeyboardMarkup | None = None) -> Message:
    """Показывает текстовое подменю: если текущее сообщение с фото — шлёт новое и удаляет фото."""
    if getattr(msg, "photo", None):
        sent = await msg.answer(text, reply_markup=kb, disable_web_page_preview=True)
        try:
            await msg.delete()
        except Exception:
            pass
        return sent
    return await msg.edit_text(text, reply_markup=kb, disable_web_page_preview=True)


async def _send_or_edit_rel_card(
    target_msg: Message,
    rel: dict,
    bot: Bot,
    viewer_id: int,
    *,
    edit: bool = False,
    prefix: str = "",
) -> Message | None:
    user_rels = await db.get_user_relationships(viewer_id)
    cur_idx = next((i + 1 for i, r in enumerate(user_rels) if r["id"] == rel["id"]), 1)
    caption = await format_rel_card(rel, bot, viewer_id)
    if prefix:
        caption = f"{prefix}\n\n{caption}"
    if len(re.sub(r"<[^>]+>", "", caption)) > 990:
        caption = caption[:985] + "..."
    st = await get_world_state(rel["id"])
    kb = rel_main_keyboard(
        rel["id"], viewer_id, len(user_rels), cur_idx,
        season_lvl=int(st.get("season_claimed") or 0),
    )

    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = (u1["first_name"] if u1 else "") or str(rel["user1_id"])
    n2 = (u2["first_name"] if u2 else "") or str(rel["user2_id"])
    days = max(1, int((time.time() - rel["created_at"]) // 86400))
    empire = await get_rel_empire(rel["id"])
    ring_info = await _get_rel_ring_info(rel["id"])
    ring_label = f"{ring_info['badge']} {ring_info['name'].split(' ', 1)[-1][:18]}" if ring_info else ""

    png_bytes = await render_couple_card_png(
        bot, rel["user1_id"], n1, rel["user2_id"], n2, rel, ring_label, empire, days
    )
    if png_bytes:
        photo = BufferedInputFile(png_bytes, filename=f"couple_{rel['id']}.jpg")
        try:
            if edit:
                if getattr(target_msg, "photo", None):
                    await target_msg.edit_media(
                        media=InputMediaPhoto(media=photo, caption=caption, parse_mode="HTML"),
                        reply_markup=kb,
                    )
                    return target_msg
                sent = await target_msg.answer_photo(photo=photo, caption=caption, reply_markup=kb)
                try:
                    await target_msg.delete()
                except Exception:
                    pass
                return sent
            return await target_msg.reply_photo(photo=photo, caption=caption, reply_markup=kb)
        except Exception:
            pass

    if edit:
        return await _show_text_panel(target_msg, caption, kb)
    return await target_msg.reply(caption, reply_markup=kb, disable_web_page_preview=True)


# ================== КОМАНДЫ ОТНОШЕНИЙ ==================

@router.message(Cmd("отн", "отн профиль", "мой отн", "мои отн", "наши отн", "брак", "мой брак", "наш брак",
                    "отношения", "мои отношения", "пара", "моя пара", "наша пара", "love",
                    section=S_REL, usage="отн [@юзер] / мой отн [номер]", desc="Отношения / карточка союза / переключение"))
async def cmd_rel_main(message: Message, bot: Bot, args: str = "", **kw):
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}
    me_id = message.from_user.id
    raw_arg = (args or "").strip().lower()

    # Поддержка «отн запрос @ник» и «отн запрос»
    target_args = (args or "").strip()
    if raw_arg.startswith("запрос ") or raw_arg.startswith("предложить "):
        target_args = target_args.split(None, 1)[1] if len(target_args.split(None, 1)) > 1 else ""
        raw_arg = target_args.lower()

    # Если в группе без префикса переданы случайные разговорные слова (например «пара слов», «пара минут») — игнорируем!
    if in_group and not had_prefix and raw_arg:
        if raw_arg not in ("запрос", "запросы", "предложение", "предложения", "основа", "основной") and not raw_arg.isdigit():
            uid, name, _ = await resolve_target(message, target_args, bot)
            if not uid:
                return

    # Запросы в отношения
    if raw_arg in ("запрос", "запросы", "предложение", "предложения") and not message.reply_to_message:
        incoming = await db.fetchall("SELECT from_id, ts FROM marry_requests WHERE to_id=?", (me_id,))
        outgoing = await db.fetchall("SELECT to_id, ts FROM marry_requests WHERE from_id=?", (me_id,))
        if not incoming and not outgoing:
            return await message.reply("💌 У вас нет активных предложений вступить в отношения.\n"
                                       "Чтобы сделать предложение: <code>отн @юзер</code>")
        lines = ["💌 <b>Запросы в отношения:</b>\n"]
        if incoming:
            lines.append("📥 <b>Входящие:</b>")
            for r in incoming:
                u = await db.get_user(r["from_id"])
                uname = u["first_name"] or str(r["from_id"])
                lines.append(f"• От {mention_id(r['from_id'], uname)}")
        if outgoing:
            lines.append("\n📤 <b>Исходящие:</b>")
            for r in outgoing:
                u = await db.get_user(r["to_id"])
                uname = u["first_name"] or str(r["to_id"])
                lines.append(f"• Для {mention_id(r['to_id'], uname)}")
        return await message.reply("\n".join(lines))

    # Переключение между парами: "мой отн основа", "мой отн 1", "отн 2", и т.д.
    if raw_arg in ("основа", "основной") or raw_arg.isdigit():
        idx = 1 if raw_arg in ("основа", "основной") else int(raw_arg)
        rels = await db.get_user_relationships(me_id)
        if not rels:
            return await message.reply(
                "❌ <b>У вас нет отношений.</b>\nВступите в отношения командой: <code>отн @юзер</code>")
        if idx < 1 or idx > len(rels):
            return await message.reply(
                f"⚠️ У вас зарегистрировано <b>{len(rels)}</b> союзов. Укажите номер от 1 до {len(rels)}: <code>мой отн 1</code>")
        await db.set_active_rel_idx(me_id, idx)
        rel = rels[idx - 1]
        tag = " (Основа)" if idx == 1 else ""
        return await _send_or_edit_rel_card(
            message, rel, bot, me_id, edit=False,
            prefix=f"🔄 <b>Вы переключились на пару #{idx}{tag}!</b>"
        )

    # Если указан пользователь (или реплай) — делаем предложение
    uid, name, _ = await resolve_target(message, target_args, bot)
    if uid:
        if uid == me_id:
            return await message.reply("Нельзя вступить в отношения с самим собой 🙂")
        if await db.are_in_relationship(me_id, uid):
            return await message.reply(f"💍 Вы уже состоите в отношениях с {mention_id(uid, name)}!")

        if not await get_user_gender(me_id):
            gen_kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="🚹 Мужской", callback_data=f"rel_w:setgen:m:{uid}:{me_id}"),
                InlineKeyboardButton(text="🚺 Женский", callback_data=f"rel_w:setgen:f:{uid}:{me_id}"),
            ]])
            return await message.reply(
                f"{mention(message.from_user)},\n\n"
                f"💞 <b>Сначала выбери пол</b>\n"
                f"От него зависят формулировки действий и то, что доступно паре.\n"
                f"Поменять можно в любой момент командой <code>мойпол</code>.",
                reply_markup=gen_kb,
            )

        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="💍 Да", callback_data=f"rel_prop:yes:{me_id}:{uid}"),
            InlineKeyboardButton(text="💔 Нет", callback_data=f"rel_prop:no:{me_id}:{uid}")
        ]])
        return await message.reply(
            f"💖 {mention_id(uid, name)}, минуточку внимания! {mention(message.from_user)} предлагает тебе вступить в отношения.\n\n"
            f"🕒 На ответ две минуты.",
            reply_markup=kb)

    # Если аргументов нет — выводим активную пару
    rels = await db.get_user_relationships(me_id)
    if not rels:
        empty_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👩‍❤️‍👨 Пары беседы", callback_data="rel_w:pairs_chat:0")],
            [
                InlineKeyboardButton(text="🏆 Топ", callback_data="rel_top:chat:1:0"),
                InlineKeyboardButton(text="❓ Справка", callback_data="rel_w:help:0"),
            ],
        ])
        return await message.reply(
            f"{mention(message.from_user)},\n\n"
            f"💞 <b>Отношения</b>\n\n"
            f"У тебя пока нет пары в этой беседе.\n"
            f"Позови человека: ответь на его сообщение командой <code>отн запрос</code> "
            f"или напиши <code>отн запрос @ник</code>. На ответ две минуты.",
            reply_markup=empty_kb,
            disable_web_page_preview=True)

    cur_idx = await db.get_active_rel_idx(me_id)
    if cur_idx > len(rels):
        cur_idx = 1
        await db.set_active_rel_idx(me_id, 1)

    rel = rels[cur_idx - 1]
    await _send_or_edit_rel_card(message, rel, bot, me_id, edit=False)


async def _render_rel_top_view(
    chat_id: int,
    viewer_id: int,
    scope: str = "global",
    page: int = 1,
    back_rel_id: int = 0,
) -> tuple[str, InlineKeyboardMarkup]:
    all_rels = await db.fetchall(
        "SELECT * FROM relationships ORDER BY level DESC, xp DESC, created_at ASC, id ASC"
    )
    if not all_rels:
        return (
            "💔 <b>В базе пока нет зарегистрированных пар!</b>\n\n"
            "Чтобы создать пару, напишите: <code>отн @юзер</code> или ответьте на его сообщение командой <code>отн</code>.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Закрыть", callback_data="rel_ui:close")]]),
        )

    rels = all_rels
    scope_label = "🌍 По всему боту"
    if scope == "chat" and chat_id < 0:
        rows_m = await db.fetchall(
            "SELECT user_id FROM chat_members WHERE chat_id=? AND is_member=1 "
            "UNION SELECT user_id FROM chat_stats WHERE chat_id=?",
            (chat_id, chat_id),
        )
        members = {int(r["user_id"]) for r in rows_m}
        chat_rels = [r for r in all_rels if r["user1_id"] in members or r["user2_id"] in members]
        if chat_rels:
            rels = chat_rels
            scope_label = "💬 В этой беседе"
        else:
            scope_label = "🌍 По всему боту (в беседе пока нет пар)"

    per_page = 8
    total_pages = max(1, (len(rels) + per_page - 1) // per_page)
    page = max(1, min(total_pages, page))
    start = (page - 1) * per_page
    chunk = rels[start:start + per_page]

    medals = ["🥇", "🥈", "🥉"]
    now = int(time.time())
    lines = [
        f"🏆 <b>ТОП ОТНОШЕНИЙ (ОТН)</b> · <i>{scope_label}</i>",
        f"📊 Всего союзов: <b>{len(rels)}</b> | Стр. <b>{page}/{total_pages}</b>",
        "✦ ══════════════════════════════ ✦\n",
    ]

    for i, r in enumerate(chunk, start + 1):
        u1 = await db.get_user(r["user1_id"])
        u2 = await db.get_user(r["user2_id"])
        n1 = ((u1["first_name"] if u1 else "") or f"ID:{r['user1_id']}")[:16]
        n2 = ((u2["first_name"] if u2 else "") or f"ID:{r['user2_id']}")[:16]
        days = max(1, (now - r["created_at"]) // 86400)
        emp = await get_rel_empire(r["id"])
        ring_info = await _get_rel_ring_info(r["id"])
        ring_badge = f" {ring_info['badge']}" if ring_info else ""
        bank_bal = await db.get_rel_bank(r["id"])
        place = medals[i - 1] if i <= 3 else f"<b>#{i}</b>"
        st_icon = "💔" if r["offended_by"] else "❤️"
        lines.append(
            f"{place} {mention_id(r['user1_id'], n1)} {st_icon} {mention_id(r['user2_id'], n2)}{ring_badge}\n"
            f"   ⭐ Ур. <b>{r['level']}/10</b> ({r['xp']:,} ❤️) · 🔥 {emp.get('streak', 1)}д · 📅 {days} дн. · 🏦 {bank_bal:,} 🪙".replace(",", " ")
        )

    my_pos = next((idx for idx, r in enumerate(rels, 1) if viewer_id in (r["user1_id"], r["user2_id"])), None)
    lines.append("\n✦ ══════════════════════════════ ✦")
    if my_pos:
        my_rel = rels[my_pos - 1]
        lines.append(f"📍 <b>Ваша пара в топе:</b> <b>#{my_pos} место</b> из {len(rels)} (Ур. {my_rel['level']} · {my_rel['xp']:,} ❤️)".replace(",", " "))
    else:
        lines.append("💡 <i>Вы пока не в топе — создайте пару командой</i> <code>отн @юзер</code>!")

    kb_rows = []
    if total_pages > 1:
        nav = []
        if page > 1:
            nav.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"rel_top:{scope}:{page - 1}:{back_rel_id}"))
        nav.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data=f"rel_top:{scope}:{page}:{back_rel_id}"))
        if page < total_pages:
            nav.append(InlineKeyboardButton(text="Далее ▶️", callback_data=f"rel_top:{scope}:{page + 1}:{back_rel_id}"))
        kb_rows.append(nav)

    if chat_id < 0:
        next_scope = "chat" if scope != "chat" else "global"
        toggle_txt = "💬 Только эта беседа" if next_scope == "chat" else "🌍 Весь бот"
        kb_rows.append([InlineKeyboardButton(text=toggle_txt, callback_data=f"rel_top:{next_scope}:1:{back_rel_id}")])

    foot = []
    if back_rel_id:
        foot.append(InlineKeyboardButton(text="💖 Моя пара", callback_data=f"rel_ui:main:{back_rel_id}"))
    foot.append(InlineKeyboardButton(text="❌ Закрыть", callback_data="rel_ui:close"))
    kb_rows.append(foot)

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb_rows)


@router.message(Cmd("топ отн", "отн топ", "топ пар", "топ браков", "лучшие пары",
                    "отн список", "список отн", "отношения список", "список отношений",
                    "пары", "все отн", "пары чата", section=S_REL,
                    usage="топ отн", desc="🏆 Рейтинг всех пар: кто на 1 месте по уровню и очкам любви"))
async def cmd_relations_list(message: Message, bot: Bot, **kw):
    default_scope = "chat" if message.chat.type in {"group", "supergroup"} else "global"
    rels = await db.get_user_relationships(message.from_user.id)
    back_rel_id = rels[0]["id"] if rels else 0
    text, kb = await _render_rel_top_view(message.chat.id, message.from_user.id, scope=default_scope, page=1, back_rel_id=back_rel_id)
    await message.reply(text, reply_markup=kb, disable_web_page_preview=True)


@router.callback_query(F.data.startswith("rel_top:"))
async def cb_rel_top(call: CallbackQuery):
    parts = call.data.split(":")
    scope = parts[1] if len(parts) > 1 else "global"
    page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
    back_rel_id = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
    text, kb = await _render_rel_top_view(call.message.chat.id, call.from_user.id, scope=scope, page=page, back_rel_id=back_rel_id)
    try:
        await _show_text_panel(call.message, text, kb)
    except Exception:
        pass
    await call.answer()


@router.message(Cmd("отн меню", "меню отн", "меню пары", section=S_REL,
                    usage="отн меню", desc="Интерактивное меню отношений"))
async def cmd_rel_menu(message: Message, bot: Bot, **kw):
    me_id = message.from_user.id
    rels = await db.get_user_relationships(me_id)
    if not rels:
        return await message.reply(
            "❌ <b>У вас нет отношений.</b>\nВступите в отношения командой: <code>отн @юзер</code>")
    cur_idx = await db.get_active_rel_idx(me_id)
    if cur_idx > len(rels):
        cur_idx = 1
        await db.set_active_rel_idx(me_id, 1)
    rel = rels[cur_idx - 1]
    await _send_or_edit_rel_card(message, rel, bot, me_id, edit=False)


@router.callback_query(F.data.startswith("rel_nav:"))
async def cb_rel_nav(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    viewer_id = int(parts[1])
    target_idx = int(parts[2])

    if call.from_user.id != viewer_id:
        return await call.answer("Это меню принадлежит другому пользователю 🔒", show_alert=True)

    rels = await db.get_user_relationships(viewer_id)
    if not rels:
        return await call.answer("У вас нет отношений.", show_alert=True)

    if target_idx < 1 or target_idx > len(rels):
        target_idx = 1

    await db.set_active_rel_idx(viewer_id, target_idx)
    rel = rels[target_idx - 1]
    try:
        await _send_or_edit_rel_card(call.message, rel, bot, viewer_id, edit=True)
    except Exception:
        pass
    await call.answer(f"Пара #{target_idx}")


@router.callback_query(F.data.startswith("rel_nav_list:"))
async def cb_rel_nav_list(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    viewer_id = int(parts[1])

    if call.from_user.id != viewer_id:
        return await call.answer("Это меню принадлежит другому пользователю 🔒", show_alert=True)

    rels = await db.get_user_relationships(viewer_id)
    if not rels:
        return await call.answer("У вас нет отношений.", show_alert=True)

    cur_idx = await db.get_active_rel_idx(viewer_id)
    lines = ["💍 <b>Ваши союзы и отношения:</b>\n"]
    kb_rows = []

    for i, r in enumerate(rels, 1):
        other_id = get_other_id(r, viewer_id)
        other_user = await db.get_user(other_id)
        other_name = other_user["first_name"] or str(other_id)
        is_active = " 🌟 [АКТИВНА]" if i == cur_idx else ""
        is_main = " (Основа)" if i == 1 else ""
        lines.append(f"<b>{i}.</b> 👩‍❤️‍👨 {mention_id(other_id, other_name)}{is_main}{is_active} — Ур. {r['level']} ({r['xp']} ❤️)")
        kb_rows.append([InlineKeyboardButton(text=f"Пара #{i}: {other_name[:15]}{is_main}", callback_data=f"rel_nav:{viewer_id}:{i}")])

    kb_rows.append([InlineKeyboardButton(text="🔙 Назад к активной паре", callback_data=f"rel_nav:{viewer_id}:{cur_idx}")])

    try:
        await _show_text_panel(call.message, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb_rows))
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("rel_prop:"))
async def cb_proposal(call: CallbackQuery, bot: Bot):
    _, act, from_id_s, to_id_s = call.data.split(":")
    from_id, to_id = int(from_id_s), int(to_id_s)

    if call.from_user.id != to_id:
        return await call.answer("Это предложение адресовано не вам! 🤫", show_alert=True)

    if act == "no":
        await call.message.edit_text("💔 Предложение отклонено. Сердце разбито...")
        return await call.answer()

    if await db.are_in_relationship(from_id, to_id):
        await call.message.edit_text("⚠️ Вы уже находитесь в отношениях друг с другом.")
        return await call.answer()

    rel_id = await db.create_relationship(from_id, to_id)
    await get_world_state(rel_id, call.message.chat.id)
    await add_history(rel_id, from_id, "💍 Союз зарегистрирован (+100 💓 Пульса)")
    u1 = await db.get_user(from_id)
    u2 = await db.get_user(to_id)
    n1 = (u1["first_name"] if u1 else None) or str(from_id)
    n2 = (u2["first_name"] if u2 else None) or str(to_id)

    gifts_sum, gifts_cnt = await db.get_wedding_gifts_stats(rel_id)
    wedding_kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💖 Меню союза", callback_data=f"rel_ui:main:{rel_id}"),
            InlineKeyboardButton(text="🏠 Дом пары", callback_data=f"rel_w:home:{rel_id}"),
        ],
        [InlineKeyboardButton(text="🎁 Поздравить (1 000 🌑)", callback_data=f"rel_gift:{rel_id}:1000")],
    ])

    caption = (
        f"💍 {mention_id(from_id, n1)} и {mention_id(to_id, n2)} теперь пара!\n\n"
        f"💓 <b>У вас 100 Пульса.</b> Его приносят действия (<code>отн действия</code>), близость и дом, "
        f"а раз в сутки часть уходит на поддержку связи ({DAILY_BASE_UPKEEP} 💓).\n"
        f"🌸 <b>Всё, что вы делаете вместе, даёт Гармонию</b> — от неё растёт уровень союза и бонус к бизнесам!\n"
        f"🎁 <i>Поздравлений в сейф: {gifts_sum:,} 🌑 ({gifts_cnt})</i>"
    ).replace(",", " ")

    try:
        jpg = await generate_union_certificate(bot, rel_id, from_id, n1, to_id, n2, int(time.time()))
        await call.message.answer_photo(
            BufferedInputFile(jpg, filename="moxxi_union_cert.jpg"),
            caption=caption,
            reply_markup=wedding_kb,
        )
        try:
            await call.message.delete()
        except Exception:
            pass
    except Exception:
        await call.message.edit_text(caption, reply_markup=wedding_kb, disable_web_page_preview=True)
    await call.answer("Поздравляем с новым союзом! 💍", show_alert=True)


@router.message(Cmd("развод", "отн развод", "расторгнуть", "расстаться", section=S_REL,
                    usage="развод [номер/@юзер]", desc="Расторгнуть отношения"))
async def cmd_divorce(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rels = await db.get_user_relationships(me_id)
    if not rels:
        return await message.reply("Вы не состоите в отношениях.")

    target_rel = None
    target_arg = (args or "").strip()

    if target_arg.isdigit():
        t_idx = int(target_arg)
        if 1 <= t_idx <= len(rels):
            target_rel = rels[t_idx - 1]
    elif target_arg.lower() in ("основа", "основной"):
        target_rel = rels[0]
    else:
        uid, _, _ = await resolve_target(message, args, bot)
        if uid:
            for r in rels:
                if get_other_id(r, me_id) == uid:
                    target_rel = r
                    break

    if not target_rel:
        cur_idx = await db.get_active_rel_idx(me_id)
        if cur_idx <= len(rels):
            target_rel = rels[cur_idx - 1]
        else:
            target_rel = rels[0]

    other_id = get_other_id(target_rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    try:
        from core_rel_world import ensure_rel_world_tables, get_world_state
        await ensure_rel_world_tables()
        st = await get_world_state(target_rel["id"])
        await db.execute(
            "INSERT INTO rel_archive(user1_id, user2_id, level, warmth, created_ts, ended_ts) VALUES (?,?,?,?,?,?)",
            (target_rel["user1_id"], target_rel["user2_id"], int(target_rel.get("level") or 1),
             int(st.get("warmth") or 0), int(target_rel.get("created_at") or 0), int(time.time())),
        )
    except Exception:
        pass

    await db.delete_relationship(target_rel["id"])
    await db.set_active_rel_idx(me_id, 1)

    rem_rels = await db.get_user_relationships(me_id)
    rem_text = f"\n\nУ вас осталось ещё <b>{len(rem_rels)}</b> союзов." if rem_rels else "\n\nУ вас больше нет активных отношений."

    await message.reply(
        f"💔 <b>Отношения расторгнуты.</b>\n\n"
        f"{mention(message.from_user)} и {mention_id(other_id, pname)} больше не вместе. "
        f"Совместное имущество и достижения этой пары аннулированы.{rem_text}")


ACTION_DETAILS = {
    "комплимент": {
        "phrases": [
            "«Твоя улыбка способна осветить даже самый пасмурный день! ☀️»",
            "«Ты невероятно добрый, отзывчивый и светлый человек! ✨»",
            "«С тобой любое общение становится тёплым и уютным! ☕️»",
            "«Твоё чувство юмора — просто высший пилотаж! 😄»",
            "«Ты потрясающе выглядишь и заряжаешь всех уверенностью! 💫»",
            "«Рядом с тобой всегда легко, спокойно и радостно! 🌸»",
            "«Твоей мудрости, терпению и рассудительности можно только позавидовать! 🧠»",
            "«Ты делаешь этот чат и весь мир намного прекраснее! 🌺»",
            "«Твои глаза полны искренности, глубины и тепла! 👁️✨»",
            "«У тебя потрясающий вкус, грация и стиль! 👗👔»",
            "«Ты самый дорогой и замечательный человек на свете! 💖»",
            "«Твоя энергия и позитив вдохновляют меня каждый день! ⚡️»",
            "«Ты умеешь выслушать и поддержать в самый нужный момент! 💕»",
            "«Ты настоящий лучик солнца и счастье в моей жизни! 🌟»",
        ]
    },
    "анекдот": {
        "phrases": [
            "— Ты веришь в любовь с первого взгляда или мне пройти мимо ещё раз? 😉",
            "— Доктор, я кажется безнадёжно влюблён!\n— Это неизлечимо, рецепт: обниматься трижды в день! ❤️",
            "— Знаешь, почему звёзды падают? Чтобы уступить место твоей красоте! ✨",
            "— Что общего между тобой и чашкой горячего шоколада? Вы оба согреваете моё сердечко! ☕️",
            "— Дорогая, я подарю тебе луну с неба!\n— Лучше пиццу с сырными бортиками! 🍕",
            "— С тобой даже в очереди стоять романтично! 🥰",
            "— Если бы красота была преступлением, ты бы сидел(а) пожизненно! 🚨",
            "— Ты случайно не Wi-Fi? Просто я чувствую мощную связь между нами! 📶",
        ]
    },
    "еда": {
        "phrases": [
            "горячую хрустящую пиццу с тянущимся сыром 🍕",
            "роскошный сет свежих роллов «Филадельфия» 🍣",
            "ароматные свежеиспеченные круассаны и горячий капучино 🥐☕️",
            "спелую клубнику в нежном бельгийском шоколаде 🍓🍫",
            "домашнюю пасту карбонара с пармезаном 🍝",
            "нежнейшие чизкейки с лесными ягодами 🍰",
            "сочные фирменные бургеры с золотистой картошечкой фри 🍔🍟",
        ]
    },
    "мем": {
        "phrases": [
            "самый угарный мем с котиками про искреннюю любовь 🐱❤️",
            "отборный жизненный рофл из ленты, от которого сводит скулы от смеха 😂",
            "милый мемчик с капибарами в тёплой ванне 🛁🫧",
            "постироничный шедевр, понятный только им двоим 🎭",
            "мем про то, как сильно они скучают друг по другу 🥺",
            "смешную гифку с танцующими пингвинами 🐧🎶",
        ]
    },
    "поговорить": {
        "phrases": [
            "мило обсуждает планы на будущее и совместные мечты 💭",
            "делится самыми сокровенными мыслями и тайнами 🤫",
            "вспоминает самые смешные и яркие моменты знакомства ✨",
            "делится впечатлениями о прошедшем дне и дарит поддержку 🌟",
            "строит грандиозные планы на совместное путешествие ✈️",
        ]
    },
    "обнимать": {
        "phrases": [
            "крепко и нежно обнимает, согревая своим теплом 🤗",
            "укутывает в мягкие объятия под тёплым пледом 🧸",
            "прижимает к сердцу и шепчет самые нежные слова 💕",
            "дарит самые тёплые и искренние обнимашки на свете 🫂",
        ]
    },
    "шоколад": {
        "phrases": [
            "плитку элитного молочного шоколада 🍫",
            "коробочку нежнейших трюфелей ручной работы 🍬",
            "плитку тёмного шоколада с цельным фундуком 🌰",
            "белый шоколад с кусочками сублимированной малины 🍓",
            "горячий шоколад с пышным маршмеллоу ☕️",
        ]
    },
    "погулять": {
        "phrases": [
            "под звёздным небом по тихой ночной набережной 🌌",
            "по живописному осеннему парку, шурша золотыми листьями 🍂",
            "по уютным мощёным улочкам старого города с горячим кофе ☕️",
            "на крышу высотки с панорамным видом на огни ночного города 🌃",
            "по цветущей аллее сакуры в лучах заходящего солнца 🌸🌇",
        ]
    },
    "завтрак": {
        "phrases": [
            "пышные панкейки со свежей черникой и кленовым сиропом в постель 🥞🍓",
            "нежный омлет с хрустящими тостами, авокадо и свежим соком 🥑🍳",
            "ароматный свежесваренный кофе и теплые круассаны с шоколадом 🥐☕️",
            "хрустящие венские вафли с шариком сливочного мороженого 🧇🍨",
        ]
    },
    "конфеты": {
        "phrases": [
            "коробку изысканных конфет Ferrero Rocher и Raffaello 🍬✨",
            "набор авторских пралине с начинкой из лесных орехов 🌰",
            "огромный бокс сладких мармеладок всех вкусов 🍭",
            "французские макаруны всех цветов радуги 🍡",
        ]
    },
    "цветы": {
        "phrases": [
            "роскошный пышный букет из 101 алой розы 🌹",
            "нежнейшую композицию из свежих розовых пионов 🌸",
            "огромную охапку весенних ярких тюльпанов 🌷",
            "волшебную корзину белых гортензий и эустом 💐",
        ]
    },
    "кино": {
        "phrases": [
            "на романтическую комедию на самых уютных задних рядах 🎬🍿",
            "на захватывающий блокбастер в IMAX с огромным ведром попкорна 🥤",
            "на трогательную драму под открытым небом в автокинотеатре 🚗🎥",
            "на уютный ночной киномарафон любимых фильмов 🍿✨",
        ]
    },
    "душа": {
        "phrases": [
            "до самого рассвета обсуждает тайны вселенной и сокровенные чувства под звёздами 🌌💫",
            "делится самыми глубокими переживаниями в атмосфере абсолютного доверия 🕯💖",
            "раскрывает душу, чувствуя невероятное душевное единение и тепло 🌙✨",
        ]
    },
    "клуб": {
        "phrases": [
            "зажигает в VIP-ложе лучшего клуба города под любимые треки 🎶💃",
            "танцует до самого утра под неоновыми огнями и мощный бит 🕺🍸",
            "устраивает сумасшедшую вечеринку, где они — главные звёзды танцпола 🌟🔥",
        ]
    },
    "сюрприз": {
        "phrases": [
            "невероятный полет на воздушном шаре на рассвете 🎈🌅",
            "спонтанный уикенд в шикарном отеле с видом на горы 🏔🍾",
            "праздничный салют прямо под окнами любимого человека 🎆✨",
            "романтический ужин при свечах на приватной яхте 🕯⛵️",
        ]
    },
    "подарок": {
        "phrases": [
            "роскошную коробочку с эксклюзивным ювелирным украшением с бриллиантом 💎✨",
            "ключи от новенького спорткара, перевязанного огромным красным бантом 🏎🎀",
            "заветную путёвку на тропические острова в пятизвездочный отель 🏝✈️",
            "исполнение самой заветной мечты, от которой на глазах наворачиваются слёзы счастья 🎁🥹",
        ]
    }
}


# ================== ПРОКАЧКА ОТНОШЕНИЙ ==================

async def process_rel_action(message: Message, bot: Bot, action_key: str, **kw):
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}
    me_id = message.from_user.id
    rels = await db.get_user_relationships(me_id)
    if not rels:
        return await message.reply(
            "❌ <b>У вас нет отношений.</b>\nВступите в отношения командой: <code>отн @юзер</code>")

    # Выбираем активную пару
    cur_idx = await db.get_active_rel_idx(me_id)
    if 1 <= cur_idx <= len(rels):
        rel = rels[cur_idx - 1]
    else:
        rel = rels[0]

    other_id = get_other_id(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    # Проверка обиды
    if rel["offended_by"] == other_id:
        return await message.reply(
            f"💔 <b>Ваш партнер обижен на вас!</b>\n\n"
            f"{mention_id(other_id, pname)} обижается, поэтому романтические действия заблокированы.\n"
            f"Вам нужно задобрить свою вторую половинку: <code>отн задобрить</code> (раз в 5 мин)!")

    action_info = REL_ACTIONS.get(action_key)
    if not action_info:
        return

    name, emoji, xp, cost, cd, min_lvl, verb = action_info

    # Проверка уровня
    if rel["level"] < min_lvl:
        return await message.reply(
            f"🔒 <b>Действие недоступно</b>\n\n"
            f"{emoji} «{name}» открывается с <b>{min_lvl} уровня</b> отношений.\n"
            f"Ваш текущий уровень: <b>{rel['level']}</b>. Прокачивайте пару другими действиями!")

    # Проверка кулдауна
    left = await db.get_rel_cooldown_left(rel["id"], me_id, action_key, cd)
    if left > 0:
        return await message.reply(
            f"⏳ {emoji} <b>{name}</b> уже было недавно.\n"
            f"Подождите ещё <b>{human_period(left)}</b> перед повтором.")

    # Проверка баланса
    user = await db.get_user(me_id)
    if user["balance"] < cost:
        return await message.reply(
            f"🌑 Не хватает монет для действия «{name}»!\n"
            f"Требуется: <b>{cost} 🌑</b>, у вас: <b>{user['balance']} 🌑</b>.\n"
            f"Заработайте монеты командой <code>работа</code>!")

    # Списываем баланс и ставим кулдаун
    await db.add_balance(me_id, -cost, f"rel_{action_key}")
    await db.set_rel_cooldown(rel["id"], me_id, action_key)

    # Рассчитываем XP с учетом VIP бонусов
    vip_lvl, _, vip_active = await db.get_vip_info(me_id)
    bonus_xp = 0
    vip_badge = ""
    if vip_active:
        if vip_lvl >= 2:
            bonus_xp = int(xp * 0.50)  # +50% для VIP+
            vip_badge = " <i>(+50% VIP+ бонус)</i>"
        elif vip_lvl >= 1:
            bonus_xp = int(xp * 0.25)  # +25% для VIP
            vip_badge = " <i>(+25% VIP бонус)</i>"

    earned_xp = xp + bonus_xp
    new_xp, new_lvl, lvl_up = await db.add_rel_xp(rel["id"], earned_xp)
    sparks_gain = max(12, earned_xp + 10)
    warmth_gain = max(8, earned_xp)
    await add_sparks_warmth(rel["id"], sparks_delta=sparks_gain, warmth_delta=warmth_gain, season_delta=1, chat_id=message.chat.id)
    done_q = await advance_quest(rel["id"], ["daily_pair", "weekly_love"], 1)

    details = ACTION_DETAILS.get(action_key, {})
    phrases = details.get("phrases", [])
    custom_desc = random.choice(phrases) if phrases else ""

    if action_key == "анекдот":
        main_action_line = f"{emoji} {mention(message.from_user)} рассказывает смешной анекдот для {mention_id(other_id, pname)}:\n\n{custom_desc}"
    elif action_key == "комплимент":
        main_action_line = f"{emoji} {mention(message.from_user)} делает нежный комплимент {mention_id(other_id, pname)}:\n\n{custom_desc}"
    elif custom_desc:
        if action_key in ("еда", "шоколад", "конфеты", "цветы", "подарок"):
            main_action_line = f"{emoji} {mention(message.from_user)} дарит {custom_desc} для {mention_id(other_id, pname)}!"
        elif action_key == "погулять":
            main_action_line = f"{emoji} {mention(message.from_user)} идёт на прогулку {custom_desc} с {mention_id(other_id, pname)}!"
        elif action_key == "завтрак":
            main_action_line = f"{emoji} {mention(message.from_user)} готовит {custom_desc} для {mention_id(other_id, pname)}!"
        elif action_key == "кино":
            main_action_line = f"{emoji} {mention(message.from_user)} идёт {custom_desc} с {mention_id(other_id, pname)}!"
        elif action_key == "мем":
            main_action_line = f"{emoji} {mention(message.from_user)} присылает {custom_desc} для {mention_id(other_id, pname)}!"
        else:
            main_action_line = f"{emoji} {mention(message.from_user)} {custom_desc} с {mention_id(other_id, pname)}!"
    else:
        main_action_line = f"{emoji} {mention(message.from_user)} {verb} {mention_id(other_id, pname)}!"

    reply_text = (
        f"{main_action_line}\n\n"
        f"☀️ Тепло: <b>+{warmth_gain}</b> · 🔥 Искры: <b>+{sparks_gain}</b>{vip_badge}\n"
        f"💖 Любовь: <b>+{earned_xp}</b> (Всего {new_xp}, Ур. {new_lvl}) · 🌑 -{cost} 🌑"
    )
    for _qk, qrew in done_q:
        reply_text += f"\n🎯 <b>Задание пары выполнено!</b> +{qrew} 🔥"

    if lvl_up:
        reply_text += (
            f"\n\n🎊 <b>УРОВЕНЬ ОТНОШЕНИЙ ПОВЫШЕН ДО {new_lvl}!</b> 🎊\n"
            f"Вам открылись новые романтические действия и возможности в <code>отн меню</code>! 💖"
        )

    await message.reply(reply_text)


COMPLIMENTS = ACTION_DETAILS["комплимент"]["phrases"]


# Регистрация команд действий
@router.message(Cmd("сделать комплимент", "комплимент", "похвалить", "отн комплимент", "сделать комплименты",
                    section=S_REL, usage="сделать комплимент",
                    desc="Сделать комплимент второй половинке (+5 любви)"))
async def cmd_act_compliment(message: Message, bot: Bot, args: str = "", **kw):
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}
    me_id = message.from_user.id
    rels = await db.get_user_relationships(me_id)

    # Если пользователь явно указал другого пользователя (@юзер или ответ)
    uid, name, _ = await resolve_target(message, args, bot)
    if uid and uid != me_id:
        partner_rel = next((r for r in rels if get_other_id(r, me_id) == uid), None)
        if not partner_rel:
            # Обычный дружеский комплимент пользователю без отношений
            phrase = random.choice(COMPLIMENTS)
            return await message.reply(
                f"💬 {mention(message.from_user)} делает комплимент {mention_id(uid, name)}:\n\n"
                f"✨ {phrase} ✨")

    if not rels:
        return await message.reply(
            "💬 <b>Сделать комплимент</b>\n\n"
            "У вас пока нет отношений. Чтобы радовать свою вторую половинку и прокачивать любовь, "
            "вступите в отношения: <code>отн @юзер</code>!\n\n"
            "💡 <i>Вы также можете сделать обычный комплимент любому участнику: <code>комплимент @юзер</code></i>",
            disable_web_page_preview=True)

    await process_rel_action(message, bot, "комплимент", **kw)


@router.message(Cmd("рассказать анекдот", "травить анекдоты", "отн анекдот", "смешной анекдот",
                    section=S_REL, usage="рассказать анекдот", desc="Рассказать анекдот (+10 любви)"))
async def cmd_act_joke(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "анекдот", **kw)


@router.message(Cmd("поделиться едой", "отн еда", "угостить пару", "покормить пару", "поделиться вкусняшкой",
                    section=S_REL, usage="поделиться едой", desc="Поделиться едой (+20 любви)"))
async def cmd_act_food(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "еда", **kw)


@router.message(Cmd("кинуть мем", "скинуть мем", "отправить мем", "отн мем", "отн мемы",
                    section=S_REL, usage="кинуть мем", desc="Кинуть мем (+20 любви)"))
async def cmd_act_meme(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "мем", **kw)


@router.message(Cmd("мило поговорить", "беседа с парой", "поболтать с парой", "отн поговорить",
                    section=S_REL, usage="поговорить", desc="Поговорить (+30 любви)"))
async def cmd_act_talk(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "поговорить", **kw)


@router.message(Cmd("обнимать", "обнять пару", "крепко обнять", "отн обнять", "отн обнимашки",
                    section=S_REL, usage="обнять", desc="Крепко обнять (+30 любви)"))
async def cmd_act_hug(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "обнимать", **kw)


@router.message(Cmd("подарить шоколадку", "подарить шоколад", "отн шоколад", "отн шоколадка",
                    section=S_REL, usage="подарить шоколадку", desc="Подарить шоколадку (+50 любви)"))
async def cmd_act_choco(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "шоколад", **kw)


@router.message(Cmd("пригласить погулять", "пойдем гулять", "пойти гулять", "отн погулять", "отн гулять",
                    section=S_REL, usage="пригласить погулять", desc="Пригласить погулять (+70 любви)"))
async def cmd_act_walk(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "погулять", **kw)


@router.message(Cmd("сделать завтрак", "приготовить завтрак", "завтрак в постель", "отн завтрак",
                    section=S_REL, usage="сделать завтрак", desc="Сделать завтрак (+100 любви)"))
async def cmd_act_breakfast(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "завтрак", **kw)


@router.message(Cmd("подарить конфеты", "коробка конфет", "отн конфеты",
                    section=S_REL, usage="подарить конфеты", desc="Подарить конфеты (+100 любви)"))
async def cmd_act_sweets(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "конфеты", **kw)


@router.message(Cmd("подарить цветы", "подарить букет", "отн цветы", "отн букет",
                    section=S_REL, usage="подарить цветы", desc="Подарить цветы (+150 любви)"))
async def cmd_act_flowers(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "цветы", **kw)


@router.message(Cmd("сходить в кино", "посмотреть кино", "посмотреть фильм", "отн кино",
                    section=S_REL, usage="сходить в кино", desc="Сходить в кино (+200 любви)"))
async def cmd_act_cinema(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "кино", **kw)


@router.message(Cmd("поговорить по душам", "душевный разговор", "отн душа", "отн по душам",
                    section=S_REL, usage="поговорить по душам", desc="Поговорить по душам (+300 любви)"))
async def cmd_act_soul(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "душа", **kw)


@router.message(Cmd("пригласить в клуб", "пойти в клуб", "отн клуб",
                    section=S_REL, usage="пригласить в клуб", desc="Пригласить в клуб (+500 любви)"))
async def cmd_act_club(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "клуб", **kw)


@router.message(Cmd("устроить сюрприз", "романтический сюрприз", "отн сюрприз",
                    section=S_REL, usage="устроить сюрприз", desc="Устроить сюрприз (+750 любви)"))
async def cmd_act_surprise(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "сюрприз", **kw)


@router.message(Cmd("сделать большой подарок", "сделать подарок", "вручить подарок", "отн подарок", "большой подарок",
                    section=S_REL, usage="сделать подарок", desc="Сделать большой подарок (+3000 любви)"))
async def cmd_act_gift(message: Message, bot: Bot, **kw):
    await process_rel_action(message, bot, "подарок", **kw)


# ================== ОБИДА И ЗАДОБРИТЬ ==================

@router.message(Cmd("отн обида", "обида", "обидеться", section=S_REL,
                    usage="отн обида", desc="Объявить обиду на партнера"))
async def cmd_offense(message: Message, bot: Bot, **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")

    other_id = get_other_id(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    if rel["offended_by"] == me_id:
        return await message.reply("Вы уже обижены на партнёра. Пусть он вас задобрит: <code>отн задобрить</code>!")

    await db.set_rel_offended(rel["id"], me_id)
    await message.reply(
        f"💔 <b>Обида объявлена!</b>\n\n"
        f"{mention(message.from_user)} обиделся(лась) на {mention_id(other_id, pname)}.\n"
        f"Все романтические действия и ласки приостановлены, пока партнер не наберет "
        f"<b>100 баллов</b> через команду <code>отн задобрить</code> (раз в 5 минут) "
        f"или пока вы не напишете <code>отн простить</code>!")


@router.message(Cmd("отн задобрить", "задобрить", section=S_REL,
                    usage="отн задобрить", desc="Задобрить обиженного партнера (раз в 5 мин)"))
async def cmd_soothe(message: Message, bot: Bot, **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")

    other_id = get_other_id(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    if not rel["offended_by"]:
        return await message.reply("🕊 На вас никто не обижен! Всё прекрасно.")

    if rel["offended_by"] == me_id:
        return await message.reply("Вы сами обижены на партнёра. Задабривать должен он 🙂")

    # Кулдаун 5 минут (300 секунд)
    now = int(time.time())
    last_soothe = rel["soothe_last_ts"] or 0
    passed = now - last_soothe
    if passed < 300:
        rem = 300 - passed
        return await message.reply(f"⏳ Задабривать можно раз в 5 минут! Подождите ещё <b>{human_period(rem)}</b>.")

    gained = random.randint(1, 15)
    total, cleared = await db.soothe_rel(rel["id"], gained)

    if cleared:
        # Бонус за примирение
        await db.add_rel_xp(rel["id"], 50)
        return await message.reply(
            f"🎉 <b>УРА! ВЫ ПОМИРИЛИСЬ!</b> 🎉\n\n"
            f"💖 {mention(message.from_user)} успешно задобрил(а) {mention_id(other_id, pname)}, "
            f"набрав 100/100 баллов!\n"
            f"✨ Обида снята, романтические действия снова доступны (+50 любви бонусом)!")

    bar = progress_bar(total, 100, 10)
    methods = [
        "принёс любимый кофе с круассаном",
        "сказал самые искренние и тёплые слова",
        "подарил милую открытку с извинениями",
        "сделал массаж плеч и налил горячий чай",
        "включил любимый плейлист",
        "признался во всех ошибках и обнял",
    ]
    method = random.choice(methods)

    await message.reply(
        f"🕊 {mention(message.from_user)} {method} для {mention_id(other_id, pname)}!\n\n"
        f"➕ Получено: <b>+{gained} баллов</b>\n"
        f"📊 Прогресс примирения: [{bar}] <b>{total}/100</b>\n"
        f"⏱ Следующая попытка через 5 минут.")


@router.message(Cmd("отн простить", "простить", section=S_REL,
                    usage="отн простить", desc="Простить партнера и снять обиду"))
async def cmd_forgive(message: Message, bot: Bot, **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")

    other_id = get_other_id(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    if rel["offended_by"] != me_id:
        return await message.reply("Вы не объявляли обиду.")

    await db.set_rel_offended(rel["id"], None)
    await message.reply(
        f"❤️ <b>Мир и любовь!</b>\n\n"
        f"{mention(message.from_user)} простил(а) {mention_id(other_id, pname)}! "
        f"Обида снята, романтические действия разблокированы.")


# ================== ИМУЩЕСТВО И ДЕТИ ==================

@router.message(Cmd("отн купить", "купить имущество", section=S_REL,
                    usage="отн купить {название}", desc="Купить совместное имущество"))
async def cmd_buy_property(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")

    target = (args or "").strip().lower()
    found_key = None
    for k, (name, _, _, _) in PROPERTY_CATALOG.items():
        if target == k or target in name.lower() or name.lower() in target:
            found_key = k
            break

    if not found_key:
        lines = [f"• <code>отн купить {k}</code> — {e} {n} (<b>{p:,} 🌑</b>, Ур. {l})"
                 for k, (n, e, p, l) in PROPERTY_CATALOG.items()]
        return await message.reply(
            "🛍 <b>Каталог совместного имущества:</b>\n\n" + "\n".join(lines))

    name, emoji, price, req_lvl = PROPERTY_CATALOG[found_key]
    if rel["level"] < req_lvl:
        return await message.reply(f"🔒 «{name}» доступно только с <b>{req_lvl} уровня</b> пары (у вас {rel['level']}).")

    props = await db.get_rel_properties(rel["id"])
    if any(p["item_key"] == found_key for p in props):
        return await message.reply(f"У вашей пары уже есть {emoji} <b>{name}</b>!")

    user = await db.get_user(me_id)
    if user["balance"] < price:
        return await message.reply(f"🌑 Не хватает монет: нужно <b>{price:,} 🌑</b>, у вас <b>{user['balance']:,} 🌑</b>.")

    await db.add_balance(me_id, -price, f"buy_{found_key}")
    await db.add_rel_property(rel["id"], found_key, f"{emoji} {name}", price)
    await db.add_rel_xp(rel["id"], price // 20)

    other_id = get_other_id(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    await message.reply(
        f"🎉 <b>Поздравляем с покупкой!</b> 🎉\n\n"
        f"{mention(message.from_user)} приобрёл(а) {emoji} <b>{name}</b> в совместное владение "
        f"с {mention_id(other_id, pname)} за <b>{price:,} 🌑</b>!\n"
        f"💖 Получено <b>+{price // 20} любви</b> за крупное приобретение!")


# Обработчики детей вынесены в специализированный модуль h_children.py


# ================== ОБРАБОТЧИКИ INLINE UI ==================

@router.callback_query(F.data.startswith("rel_ui:"))
async def cb_rel_ui(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    action = parts[1]

    if action == "close":
        try:
            await call.message.delete()
        except Exception:
            pass
        return await call.answer()

    rel_id = int(parts[2])
    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)

    if call.from_user.id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Это меню чужой пары! 🔒", show_alert=True)

    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к открытке", callback_data=f"rel_ui:main:{rel_id}")]
    ])

    if action == "main":
        await _send_or_edit_rel_card(call.message, rel, bot, call.from_user.id, edit=True)
        return await call.answer()

    elif action == "bg":
        empire = await get_rel_empire(rel_id)
        new_bg = (int(empire.get("bg_style", 0) or 0) + 1) % len(BG_THEMES)
        await db.execute("UPDATE rel_empire SET bg_style=? WHERE rel_id=?", (new_bg, rel_id))
        await _send_or_edit_rel_card(call.message, rel, bot, call.from_user.id, edit=True)
        return await call.answer(f"🎨 Фон изменён: {BG_THEMES[new_bg]['name']}", show_alert=True)

    elif action == "streak":
        empire = await get_rel_empire(rel_id)
        today = datetime.now(MSK_TZ).strftime("%Y-%m-%d")
        if empire.get("streak_day") == today:
            return await call.answer(f"🔥 Огонёк уже продлён сегодня! ({empire.get('streak', 1)} дн. подряд)", show_alert=True)
        new_streak = int(empire.get("streak", 1) or 1) + 1
        await db.execute("UPDATE rel_empire SET streak=?, streak_day=? WHERE rel_id=?", (new_streak, today, rel_id))
        await db.add_rel_xp(rel_id, 35)
        try:
            from h_winter_event import is_winter_active
            if is_winter_active():
                await db.add_user_snowflakes(rel["user1_id"], 5)
                await db.add_user_snowflakes(rel["user2_id"], 5)
                snow_note = " и +5 ❄️ обоим!"
            else:
                snow_note = "!"
        except Exception:
            snow_note = "!"
        rel = await db.get_rel_by_id(rel_id) or rel
        await _send_or_edit_rel_card(call.message, rel, bot, call.from_user.id, edit=True)
        return await call.answer(f"🔥 Огонёк продлён до {new_streak} дн.! +35 ❤️{snow_note}", show_alert=True)

    elif action == "top":
        scope = "chat" if call.message.chat.type in {"group", "supergroup"} else "global"
        text, kb = await _render_rel_top_view(call.message.chat.id, call.from_user.id, scope=scope, page=1, back_rel_id=rel_id)
        await _show_text_panel(call.message, text, kb)
        return await call.answer()

    elif action == "acts":
        lines = [f"📜 <b>Доступные действия пары (Ваш Ур. {rel['level']}):</b>\n"]
        for k, (name, emoji, xp, cost, cd, lvl, _) in REL_ACTIONS.items():
            status = "✅" if rel["level"] >= lvl else f"🔒 (с {lvl} ур.)"
            left = await db.get_rel_cooldown_left(rel_id, call.from_user.id, k, cd)
            cd_s = f"⏳ {human_period(left)}" if left > 0 else "🟢 Готово"
            lines.append(f"{status} {emoji} <b>{name}</b> (+{xp} ❤️)\n   🪙 {cost} 🪙 · {human_period(cd)} · {cd_s}")
        await _show_text_panel(call.message, "\n".join(lines), back_kb)
        return await call.answer()

    elif action == "prop":
        props = await db.get_rel_properties(rel_id)
        if not props:
            text = ("🏠 <b>Совместное имущество пары</b>\n\n"
                    "У вас пока нет купленного имущества.\n"
                    "Загляните в 💍 <b>Кольца/Шоп</b>, чтобы приобрести недвижимость или транспорт!")
        else:
            lines = ["🏠 <b>Совместное имущество пары:</b>\n"]
            for p in props:
                d = time.strftime('%d.%m.%Y', time.localtime(p['bought_at']))
                lines.append(f"• {p['item_name']} — куплено {d} за {p['price']:,} 🪙".replace(",", " "))
            text = "\n".join(lines)
        await _show_text_panel(call.message, text, back_kb)
        return await call.answer()

    elif action == "kids":
        from h_children import get_child_current_stats, get_child_life
        kids = await db.get_rel_children(rel_id)
        if not kids:
            text = ("👶 <b>Дети 2.0 — Воспитание и Жизнь</b>\n\n"
                    "У вашей пары пока нет детей.\n"
                    "С 3-го уровня отношений заведите малыша (время идёт x3: 1 мин = 3 мин, "
                    "покупайте молоко/кашу и ведите в садик/школу!):\n"
                    "• <code>родить мальчика [Имя]</code>\n"
                    "• <code>родить девочку [Имя]</code>")
            await _show_text_panel(call.message, text, back_kb)
            return await call.answer()
        kids_lines = []
        for ch in kids:
            st = get_child_current_stats(ch)
            lf = await get_child_life(ch["id"])
            place = "🎓 Взрослый/Работа" if lf.get("adult_job") else ("🎒 Школа" if lf.get("school") else ("🏫 Детсад" if lf.get("kindergarten") else "🏠 Дома"))
            kids_lines.append(
                f"• 👶 <b>{html.escape(ch['name'])}</b> ({ch['gender']})\n"
                f"   🎂 Срок: <b>{st['age_text']}</b> · {place} · 🍼 Сытость: <b>{st['satiety']}%</b>"
            )
        first_kid = kids[0]
        text = (
            f"👶 <b>ДЕТИ 2.0 — СЕМЬЯ И ВОСПИТАНИЕ</b>\n"
            f"⏱ <i>Скорость жизни ребёнка: 1 реальная мин = 3 мин у малыша</i>\n\n"
            + "\n".join(kids_lines) + "\n\n"
            f"🍼 Покупайте молоко, смесь и кашу, следите за сытостью и ведите малыша в садик (с 3 лет) и школу (с 7 лет)!"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🥛 Купить молоко / Покормить", callback_data=f"kid_cat:feed:{first_kid['id']}:{rel_id}:0")],
            [InlineKeyboardButton(text="🏫 Профиль / Садик / Школа", callback_data=f"rel_emp:kids_care:{rel_id}")],
            [InlineKeyboardButton(text="🔙 Назад к открытке", callback_data=f"rel_ui:main:{rel_id}")],
        ])
        await _show_text_panel(call.message, text, kb)
        return await call.answer()

    elif action == "bank":
        empire = await get_rel_empire(rel_id)
        bank_bal, interest = await db.get_rel_bank_with_interest(rel_id)
        gifts_sum, gifts_cnt = await db.get_wedding_gifts_stats(rel_id)
        ring_info = await _get_rel_ring_info(rel_id)
        rate = 1.0 + (ring_info["bank_bonus"] if ring_info else 0.0)
        now = int(time.time())
        sh_left = max(0, int(empire.get("shield_until", 0) or 0) - now)
        sh_txt = f"🟢 Активен ещё <b>{hms(sh_left)}</b>" if sh_left > 0 else f"⚪️ Выкл (цена 24ч: {SHIELD_24H_PRICE:,} 🪙)".replace(",", " ")
        text = (
            f"🏦 <b>ОБЩАК ПАРЫ И ЗАЩИТА</b> 💰\n\n"
            f"💵 В сейфе пары: <b>{bank_bal:,} 🪙</b> (+{rate:.1f}%/день)\n"
            f"🎁 Свадебных подарков: <b>{gifts_sum:,} 🪙</b> (гостей: {gifts_cnt})\n"
            f"🛡️ Общий щит от краж: {sh_txt}\n\n"
            f"💡 <i>Команды:</i> <code>семейный банк положить/снять [сумма]</code>"
        ).replace(",", " ")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Внести 100k", callback_data=f"rel_emp:dep:{rel_id}:100000"),
                InlineKeyboardButton(text="➕ Внести 1M", callback_data=f"rel_emp:dep:{rel_id}:1000000"),
            ],
            [InlineKeyboardButton(text=f"🛡️ Включить Щит 24ч ({SHIELD_24H_PRICE:,} 🪙)".replace(",", " "), callback_data=f"rel_emp:shield:{rel_id}")],
            [InlineKeyboardButton(text="🔙 Назад к открытке", callback_data=f"rel_ui:main:{rel_id}")],
        ])
        await _show_text_panel(call.message, text, kb)
        return await call.answer()

    elif action == "biz":
        empire = await get_rel_empire(rel_id)
        biz_lvl = int(empire.get("biz_level", 0) or 0)
        if biz_lvl <= 0:
            meta1 = COUPLE_BIZ_LEVELS[1]
            text = (
                f"🏭 <b>СОВМЕСТНЫЙ БИЗНЕС ПАРЫ</b>\n\n"
                f"🎰 <b>Неоновый Отель-Казино Пары</b>\n"
                f"Доход на 1 уровне: <b>+{meta1['income']:,} 🪙/час</b> (делится 50/50 обоим супругам!)\n"
                f"Склад: <b>{meta1['cap']:,} 🪙</b>\n"
                f"💰 Цена открытия: <b>{meta1['cost']:,} 🪙</b> (с личного баланса или общака)"
            ).replace(",", " ")
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=f"🛒 Открыть Отель ({meta1['cost']:,} 🪙)".replace(",", " "), callback_data=f"rel_emp:biz_upg:{rel_id}")],
                [InlineKeyboardButton(text="🔙 Назад к открытке", callback_data=f"rel_ui:main:{rel_id}")],
            ])
        else:
            acc, inc, cap = calc_couple_biz_accumulated(empire)
            next_meta = COUPLE_BIZ_LEVELS.get(biz_lvl + 1)
            upg_txt = (
                f"⬆️ След. ур. {biz_lvl+1}/10: <b>+{next_meta['income']:,} 🪙/ч</b> за <b>{next_meta['cost']:,} 🪙</b>".replace(",", " ")
                if next_meta else "👑 <b>Максимальный 10/10 уровень!</b>"
            )
            text = (
                f"🏭 <b>НЕОНОВЫЙ ОТЕЛЬ-КАЗИНО ПАРЫ</b>\n\n"
                f"⭐ Уровень: <b>{biz_lvl}/10</b>\n"
                f"💵 Доход: <b>+{inc:,} 🪙/час</b> (при сборе по 50% каждому)\n"
                f"📦 Накоплено: <b>{acc:,} / {cap:,} 🪙</b>\n\n"
                f"{upg_txt}"
            ).replace(",", " ")
            kb_rows = [[InlineKeyboardButton(text=f"💰 Собрать (+{acc:,} 🪙)".replace(",", " "), callback_data=f"rel_emp:biz_col:{rel_id}")]]
            if next_meta:
                kb_rows.append([InlineKeyboardButton(text=f"⬆️ Улучшить ({next_meta['cost']:,} 🪙)".replace(",", " "), callback_data=f"rel_emp:biz_upg:{rel_id}")])
            kb_rows.append([InlineKeyboardButton(text="🔙 Назад к открытке", callback_data=f"rel_ui:main:{rel_id}")])
            kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
        await _show_text_panel(call.message, text, kb)
        return await call.answer()

    elif action == "shop":
        cur_ring = await _get_rel_ring_info(rel_id)
        lines = [f"💍 <b>ЮВЕЛИРНЫЙ САЛОН И ИМУЩЕСТВО</b>\nТекущее кольцо: <b>{cur_ring['name'] if cur_ring else 'Не надето'}</b>\n"]
        kb_rows = []
        for rid, rinfo in RINGS.items():
            owned = cur_ring and cur_ring["key"] == rinfo["key"]
            tag = " ✅" if owned else ""
            lines.append(f"• {rinfo['name']}{tag} — <b>{rinfo['price']:,} 🪙</b>\n  <i>{rinfo['bonus_desc']}</i>".replace(",", " "))
            if not owned:
                kb_rows.append([InlineKeyboardButton(text=f"{rinfo['badge']} Купить за {rinfo['price']:,} 🪙".replace(",", " "), callback_data=f"rel_emp:ring:{rel_id}:{rid}")])
        lines.append("\n🛍 <b>Имущество:</b> <code>отн купить [ключ]</code>")
        for k, (n, e, p, l) in PROPERTY_CATALOG.items():
            avail = "✅" if rel["level"] >= l else f"🔒 Ур.{l}"
            lines.append(f"  {e} <b>{n}</b> — {p:,} 🪙 ({avail}) [<code>{k}</code>]".replace(",", " "))
        kb_rows.append([InlineKeyboardButton(text="🔙 Назад к открытке", callback_data=f"rel_ui:main:{rel_id}")])
        await _show_text_panel(call.message, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb_rows))
        return await call.answer()

    await call.answer()


@router.callback_query(F.data.startswith("rel_emp:"))
async def cb_rel_empire(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    act = parts[1]
    rel_id = int(parts[2])
    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)
    uid = call.from_user.id
    if uid not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Это меню чужой пары! 🔒", show_alert=True)

    if act == "dep":
        amt = int(parts[3])
        bal = await db.get_coins(uid)
        if bal < amt:
            return await call.answer(f"❌ Не хватает монет! Нужно {amt:,} 🪙".replace(",", " "), show_alert=True)
        await db.add_coins(uid, -amt, "family_bank_dep", str(rel_id))
        await db.add_rel_bank(rel_id, amt)
        await call.answer(f"✅ Внесено +{amt:,} 🪙 в общак!".replace(",", " "), show_alert=True)
        call.data = f"rel_ui:bank:{rel_id}"
        return await cb_rel_ui(call, bot)

    if act == "shield":
        empire = await get_rel_empire(rel_id)
        now = int(time.time())
        if int(empire.get("shield_until", 0) or 0) > now:
            return await call.answer("🛡️ Щит пары уже активен!", show_alert=True)
        bank_bal = await db.get_rel_bank(rel_id)
        if bank_bal >= SHIELD_24H_PRICE:
            await db.add_rel_bank(rel_id, -SHIELD_24H_PRICE)
        else:
            bal = await db.get_coins(uid)
            if bal < SHIELD_24H_PRICE:
                return await call.answer(f"❌ Нужно {SHIELD_24H_PRICE:,} 🪙 (в общаке или на руках)!".replace(",", " "), show_alert=True)
            await db.add_coins(uid, -SHIELD_24H_PRICE, "rel_shield")
        await db.execute("UPDATE rel_empire SET shield_until=? WHERE rel_id=?", (now + 86400, rel_id))
        await call.answer("🛡️ Общий щит пары активирован на 24 часа для обоих!", show_alert=True)
        call.data = f"rel_ui:bank:{rel_id}"
        return await cb_rel_ui(call, bot)

    if act == "biz_upg":
        empire = await get_rel_empire(rel_id)
        cur_lvl = int(empire.get("biz_level", 0) or 0)
        nxt = COUPLE_BIZ_LEVELS.get(cur_lvl + 1)
        if not nxt:
            return await call.answer("👑 Уже максимальный 10 уровень!", show_alert=True)
        cost = nxt["cost"]
        bank_bal = await db.get_rel_bank(rel_id)
        if bank_bal >= cost:
            await db.add_rel_bank(rel_id, -cost)
        else:
            bal = await db.get_coins(uid)
            if bal < cost:
                return await call.answer(f"❌ Нужно {cost:,} 🪙 (в общаке или на балансе)!".replace(",", " "), show_alert=True)
            await db.add_coins(uid, -cost, "rel_biz_upg")
        now = int(time.time())
        if cur_lvl == 0:
            await db.execute("UPDATE rel_empire SET biz_level=1, biz_last_collect=? WHERE rel_id=?", (now, rel_id))
        else:
            await db.execute("UPDATE rel_empire SET biz_level=? WHERE rel_id=?", (cur_lvl + 1, rel_id))
        await call.answer(f"🏭 Отель пары улучшен до {cur_lvl + 1}/10 уровня!", show_alert=True)
        call.data = f"rel_ui:biz:{rel_id}"
        return await cb_rel_ui(call, bot)

    if act == "biz_col":
        empire = await get_rel_empire(rel_id)
        acc, _, _ = calc_couple_biz_accumulated(empire)
        if acc <= 0:
            return await call.answer("⏳ Прибыль ещё не накопилась!", show_alert=True)
        half = acc // 2
        other = acc - half
        await db.execute("UPDATE rel_empire SET biz_last_collect=? WHERE rel_id=?", (int(time.time()), rel_id))
        await db.add_coins(rel["user1_id"], half, "rel_biz_income")
        await db.add_coins(rel["user2_id"], other, "rel_biz_income")
        await call.answer(f"💰 Собрано {acc:,} 🪙 (по {half:,} 🪙 каждому)!".replace(",", " "), show_alert=True)
        call.data = f"rel_ui:biz:{rel_id}"
        return await cb_rel_ui(call, bot)

    if act == "kids_care":
        from h_children import child_main_keyboard, format_child_card, get_child_life
        kids = await db.get_rel_children(rel_id)
        if not kids:
            return await call.answer("Нет детей!", show_alert=True)
        u1 = await db.get_user(rel["user1_id"])
        u2 = await db.get_user(rel["user2_id"])
        n1 = (u1["first_name"] if u1 else "") or str(rel["user1_id"])
        n2 = (u2["first_name"] if u2 else "") or str(rel["user2_id"])
        parent_names = f"{mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"
        child = kids[0]
        life = await get_child_life(child["id"])
        await _show_text_panel(call.message, format_child_card(child, parent_names, life), child_main_keyboard(child["id"], rel_id, 0, len(kids), life))
        return await call.answer()

    if act == "ring":
        rid = parts[3]
        rinfo = RINGS.get(rid)
        if not rinfo:
            return await call.answer("Кольцо не найдено", show_alert=True)
        bal = await db.get_coins(uid)
        if bal < rinfo["price"]:
            return await call.answer(f"❌ Не хватает монет! Нужно {rinfo['price']:,} 🪙".replace(",", " "), show_alert=True)
        await db.add_coins(uid, -rinfo["price"], "buy_ring", rinfo["key"])
        await db.set_rel_ring(rel_id, rinfo["key"], uid)
        await db.add_rel_xp(rel_id, max(50, rinfo["price"] // 500))
        await call.answer(f"💍 Куплено и надето: {rinfo['name']}!", show_alert=True)
        call.data = f"rel_ui:shop:{rel_id}"
        return await cb_rel_ui(call, bot)


# ================== СВАДЕБНЫЕ ПОДАРКИ, БЫСТРЫЕ ДЕЙСТВИЯ И СЕМЕЙНЫЙ БАНК ==================

@router.callback_query(F.data.startswith("rel_gift:"))
async def cb_wedding_gift(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    rel_id = int(parts[1])
    amount = int(parts[2]) if len(parts) > 2 else 1000

    giver_id = call.from_user.id
    bal = await db.get_balance(giver_id)
    if bal < amount:
        return await call.answer(f"Недостаточно монет для подарка! Нужно {amount:,} 🌑, у вас {bal:,} 🌑.", show_alert=True)

    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)

    await db.add_balance(giver_id, -amount, "wedding_gift", str(rel_id))
    total_gifts, count_givers = await db.add_wedding_gift(rel_id, giver_id, call.from_user.first_name, amount)

    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = u1["first_name"] or str(rel["user1_id"])
    n2 = u2["first_name"] or str(rel["user2_id"])

    wedding_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Поздравить ещё (1 000 🪙)", callback_data=f"rel_gift:{rel_id}:1000")],
        [InlineKeyboardButton(text="💖 Открыть меню пары", callback_data=f"rel_ui:main:{rel_id}")]
    ])

    try:
        await call.message.edit_text(
            f"🎉 <b>Горько! Свадьба в чате!</b> 💍 🎊\n\n"
            f"👰🤵 <b>{mention_id(rel['user1_id'], n1)}</b> и <b>{mention_id(rel['user2_id'], n2)}</b> "
            f"теперь официально муж и жена!\n\n"
            f"Вам открыт <b>1-й уровень пары</b>! Используйте <code>отн меню</code>, "
            f"делайте комплименты и копите средства в <code>семейный банк</code>! ❤️\n\n"
            f"🎁 <b>Подарков молодым:</b> <code>{total_gifts:,} 🌑</code> <i>(поздравили: {count_givers} гостей)</i>\n"
            f"✨ <i>Последний подарок от: {mention(call.from_user)} (+{amount:,} 🌑)!</i>",
            reply_markup=wedding_kb,
            disable_web_page_preview=True
        )
    except Exception:
        pass

    await call.answer(f"🎉 Вы подарили {amount:,} 🌑 молодожёнам! Средства зачислены в их семейный банк.", show_alert=True)


@router.callback_query(F.data.startswith("rel_qact:"))
async def cb_rel_quick_act(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    action_key = parts[1]
    rel_id = int(parts[2])

    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)

    if call.from_user.id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Это романтические действия только для влюблённых этой пары! 💕", show_alert=True)

    me_id = call.from_user.id
    other_id = get_other_id(rel, me_id)
    other_user = await db.get_user(other_id)
    other_name = other_user["first_name"] or str(other_id)

    if rel["offended_by"] == me_id:
        return await call.answer("💔 Ваша половинка обижена на вас! Сначала задобрите её.", show_alert=True)

    cd = 900
    left = await db.get_rel_cooldown_left(rel_id, me_id, f"q_{action_key}", cd)
    if left > 0:
        return await call.answer(f"⏳ Подождите ещё {human_period(left)} перед следующим жестом!", show_alert=True)

    await db.set_rel_cooldown(rel_id, me_id, f"q_{action_key}")
    ring_info = await _get_rel_ring_info(rel_id)
    base_xp = {"kiss": 20, "hug": 25, "flowers": 35, "date": 45}.get(action_key, 20)
    earned_xp = int(round(base_xp * (ring_info["love_mult"] if ring_info else 1.0)))
    new_xp, new_lvl, lvl_up = await db.add_rel_xp(rel_id, earned_xp)
    sparks_gain = max(15, earned_xp)
    await add_sparks_warmth(rel_id, sparks_delta=sparks_gain, warmth_delta=earned_xp, season_delta=1, chat_id=call.message.chat.id)
    done_q = await advance_quest(rel_id, ["daily_pair", "weekly_love"], 1)

    act_text = {
        "kiss": f"💋 {mention(call.from_user)} нежно целует в щёчку {mention_id(other_id, other_name)}! (+{earned_xp} ☀️, +{sparks_gain} 🔥)",
        "hug": f"🤗 {mention(call.from_user)} крепко и тепло обнимает {mention_id(other_id, other_name)}! (+{earned_xp} ☀️, +{sparks_gain} 🔥)",
        "flowers": f"💐 {mention(call.from_user)} дарит ароматные цветы для {mention_id(other_id, other_name)}! (+{earned_xp} ☀️, +{sparks_gain} 🔥)",
        "date": f"☕️ {mention(call.from_user)} приглашает {mention_id(other_id, other_name)} на романтическое свидание! (+{earned_xp} ☀️, +{sparks_gain} 🔥)",
    }.get(action_key, f"❤️ {mention(call.from_user)} радует {mention_id(other_id, other_name)}! (+{earned_xp} ☀️, +{sparks_gain} 🔥)")
    for _qk, qrew in done_q:
        act_text += f"\n🎯 <b>Задание пары выполнено!</b> +{qrew} 🔥"

    if lvl_up:
        act_text += f"\n🎉 <b>Уровень пары вырос до {new_lvl}/10!</b>"

    await call.message.reply(act_text)
    await call.answer(f"Любовь взаимна! +{earned_xp} ❤️")


@router.message(Cmd("семейный банк", "семья банк", "отн банк", "банк пары", "банк семьи",
                    section=S_REL, usage="семейный банк [положить/снять] [сумма]",
                    desc="Семейный банк и общая казна пары"))
async def cmd_family_bank(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply(
            "❌ <b>У вас нет отношений!</b>\n\n"
            "Семейный банк доступен парам для совместных накоплений на имущество и детей.\n"
            "Создать союз: <code>отн @юзер</code>")

    p = (args or "").strip().split()
    bank_bal, interest = await db.get_rel_bank_with_interest(rel["id"])

    if not p or p[0].lower() in ("инфо", "баланс", "счёт", "счет"):
        gifts_sum, gifts_cnt = await db.get_wedding_gifts_stats(rel["id"])
        int_tag = f"\n📈 <i>Начислены ежедневные проценты (+1% в день): <b>+{interest:,} 🌑</b>!</i>" if interest > 0 else ""
        return await message.reply(
            f"🏦 <b>СЕМЕЙНЫЙ БАНК ПАРЫ</b> 💰\n\n"
            f"💵 Баланс совместной казны: <b>{bank_bal:,} 🌑</b> (+1% в день){int_tag}\n"
            f"🎁 Свадебных подарков от гостей: <b>{gifts_sum:,} 🌑</b> (гостей: {gifts_cnt})\n\n"
            f"💡 <b>Команды управления казной:</b>\n"
            f"• <code>семейный банк положить 5000</code> — пополнить казну\n"
            f"• <code>семейный банк снять 2500</code> — снять на личный баланс"
        )

    act = p[0].lower()
    raw_amt = " ".join(p[1:]) if len(p) > 1 else ""

    if act in ("положить", "внести", "депозит", "+"):
        u = await db.get_user(me_id)
        amt = parse_amount(raw_amt, u["balance"], 1)
        if not amt or amt <= 0:
            return await message.reply("Укажите сумму: <code>семейный банк положить 1000</code> или <code>семейный банк положить все</code>")
        if amt > u["balance"]:
            return await message.reply(f"Недостаточно монет на личном балансе ({u['balance']:,} 🌑).")
        await db.add_balance(me_id, -amt, "family_bank_dep", str(rel["id"]))
        new_bank = await db.add_rel_bank(rel["id"], amt)
        return await message.reply(
            f"🏦 <b>Семейный банк пополнен!</b>\n\n"
            f"{mention(message.from_user)} внёс в казну: <b>+{amt:,} 🌑</b>\n"
            f"Текущий баланс семьи: <b>{new_bank:,} 🌑</b>"
        )

    elif act in ("снять", "вывести", "забрать", "-"):
        amt = parse_amount(raw_amt, bank_bal, 1)
        if not amt or amt <= 0:
            return await message.reply("Укажите сумму: <code>семейный банк снять 1000</code> или <code>семейный банк снять все</code>")
        if amt > bank_bal:
            return await message.reply(f"В семейном банке недостаточно монет! В наличии: <b>{bank_bal:,} 🌑</b>.")
        new_bank = await db.add_rel_bank(rel["id"], -amt)
        new_user_bal = await db.add_balance(me_id, amt, "family_bank_withdraw", str(rel["id"]))
        return await message.reply(
            f"🏦 <b>Средства сняты из семейного банка!</b>\n\n"
            f"{mention(message.from_user)} снял: <b>−{amt:,} 🌑</b>\n"
            f"Остаток в семейном банке: <b>{new_bank:,} 🌑</b>\n"
            f"Ваш личный баланс: <b>{new_user_bal:,} 🌑</b>"
        )
    else:
        return await message.reply(
            "Формат: <code>семейный банк положить 5000</code> или <code>семейный банк снять 2000</code>"
        )


# ================== ДРУЗЬЯ (ДРУЖЕСКИЕ ОТНОШЕНИЯ) ==================

@router.message(Cmd("друг", "дружить", "добавить в друзья", "предложить дружбу",
                    "+друг", "+друзья", "дружба",
                    section=S_REL, usage="друг @юзер",
                    desc="Предложить дружбу пользователю (можно дружить со многими)"))
async def cmd_friend_add(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    uid, name, _ = await resolve_target(message, args, bot)
    if not uid:
        return await message.reply(
            "🤝 <b>Добавление в друзья</b>\n\n"
            "Формат: <code>друг @username</code> или ответьте на сообщение пользователя командой <code>друг</code>.\n\n"
            "💡 <i>В отличие от брака, дружить можно с любым количеством участников!</i>")

    if uid == me_id:
        return await message.reply("Нельзя предложить дружбу самому себе 🙂")

    if await db.are_friends(me_id, uid):
        return await message.reply(f"🤝 Вы и {mention_id(uid, name)} уже являетесь друзьями!")

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🤝 Принять дружбу", callback_data=f"frnd_prop:yes:{me_id}:{uid}"),
        InlineKeyboardButton(text="🚫 Отклонить", callback_data=f"frnd_prop:no:{me_id}:{uid}")
    ]])

    await message.reply(
        f"🤝 {mention(message.from_user)} предлагает крепкую дружбу {mention_id(uid, name)}!\n\n"
        f"Что ответит будущий друг?",
        reply_markup=kb)


@router.callback_query(F.data.startswith("frnd_prop:"))
async def cb_friend_proposal(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    act, from_id_s, to_id_s = parts[1], parts[2], parts[3]
    from_id, to_id = int(from_id_s), int(to_id_s)

    if call.from_user.id != to_id:
        return await call.answer("Это предложение адресовано не вам! 🔒", show_alert=True)

    if act == "no":
        await call.message.edit_text("🚫 Предложение дружбы отклонено.")
        return await call.answer()

    await db.add_friend(from_id, to_id)
    u1 = await db.get_user(from_id)
    u2 = await db.get_user(to_id)
    n1 = u1["first_name"] or str(from_id)
    n2 = u2["first_name"] or str(to_id)

    await call.message.edit_text(
        f"🎉 <b>У вас новый друг!</b> 🎉\n\n"
        f"🤝 <b>{mention_id(from_id, n1)}</b> и <b>{mention_id(to_id, n2)}</b> теперь официально друзья!\n\n"
        f"Посмотреть всех друзей: <code>друзья</code>")
    await call.answer("Вы стали друзьями! 🤝", show_alert=True)


@router.message(Cmd("друзья", "список друзей", "мои друзья", "друзья список", "кто друзья",
                    section=S_REL, usage="друзья [@юзер]",
                    desc="Посмотреть список друзей"))
async def cmd_friends_list(message: Message, bot: Bot, args: str = "", **kw):
    target_uid, name, _ = await resolve_target(message, args, bot)
    if not target_uid:
        target_uid = message.from_user.id
        name = message.from_user.first_name

    friends = await db.get_friends(target_uid)
    if not friends:
        if target_uid == message.from_user.id:
            return await message.reply(
                "🤝 <b>У вас пока нет друзей.</b>\n\n"
                "Чтобы завести друзей, напишите: <code>друг @юзер</code> или ответьте на его сообщение командой <code>друг</code>!",
                disable_web_page_preview=True)
        else:
            return await message.reply(f"🤝 У {mention_id(target_uid, name)} пока нет друзей.")

    lines = [f"🤝 <b>Список друзей {mention_id(target_uid, name)}</b> (всего: <b>{len(friends)}</b>):\n"]
    now = int(time.time())
    for idx, f in enumerate(friends, 1):
        fid = f["friend_id"]
        fu = await db.get_user(fid)
        fname = fu["first_name"] or str(fid)
        days = max(1, (now - f["created_at"]) // 86400)
        lines.append(f"<b>{idx}.</b> 👤 {mention_id(fid, fname)} — дружат <b>{days} дн.</b>")
        if idx >= 30:
            lines.append("<i>... и другие друзья</i>")
            break

    lines.append("\n💡 <i>Добавить друга: <code>друг @юзер</code> · Удалить: <code>удалить из друзей @юзер</code></i>")
    await message.reply("\n".join(lines), disable_web_page_preview=True)


@router.message(Cmd("удалить из друзей", "разорвать дружбу", "удалить друга", "-друг", "-друзья",
                    section=S_REL, usage="удалить из друзей {ссылка}",
                    desc="Удалить пользователя из списка друзей"))
async def cmd_friend_remove(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    uid, name, _ = await resolve_target(message, args, bot)
    if not uid:
        return await message.reply("Укажите друга: <code>удалить из друзей @юзер</code>")

    if not await db.are_friends(me_id, uid):
        return await message.reply(f"Вы не состоите в друзьях с {mention_id(uid, name)}.")

    await db.remove_friend(me_id, uid)
    await message.reply(f"💔 Дружба между вами и {mention_id(uid, name)} прекращена.")


router.include_router(world_router)

