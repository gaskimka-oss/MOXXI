"""👶 Модуль Детей в Отношениях и Система Воспитания (в системе MOXXI).

Включает:
1. Заведение ребёнка с явным выбором пола (мальчик / девочка) текстом или инлайн-кнопками;
2. Профиль малыша со стадиями взросления (Младенец -> Малыш -> Дошкольник -> Школьник -> Подросток -> Взрослый);
3. Динамические шкалы сытости, настроения, здоровья и уровня развития;
4. Детский магазин за валюту бота (🌑):
   • 🍼 Питание: молочная смесь, фруктовая каша, семейный обед;
   • 🧸 Игрушки: погремушка, плюшевый мишка, конструктор LEGO, игровая консоль;
   • 👕 Гардероб: мягкий бодик, стильный костюмчик, брендовая тёплая куртка;
   • 💊 Здоровье: полезные витаминки, вызов семейного врача;
   • 📚 Обучение: азбука и сказки, творческие кружки, элитная академия.
5. Интерактивные инлайн-карточки и быстрые команды ухода.
"""
from __future__ import annotations

import html
import logging
import time

from aiogram import Bot, F, Router
from aiogram.types import (CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

import db
from core_registry import Cmd
from utils import mention, mention_id

log = logging.getLogger("moxxibot.children")
router = Router(name="children")
S_REL = 20  # Раздел браков и отношений

GROWTH_STAGES = [
    (1, "🍼 Младенец", 0, 0),
    (2, "🧸 Ясли / Малыш", 12, 150),
    (3, "🏫 Детсадовец", 36, 450),
    (4, "🎒 Школьник", 84, 1100),
    (5, "🎮 Подросток", 156, 2200),
    (6, "🎓 Взрослый", 216, 3600),
]

KINDERGARTEN_COST = 50_000
SCHOOL_COST = 150_000
ADULT_JOB_COST = 400_000
_CHILD_LIFE_READY = False


async def ensure_child_life_table() -> None:
    global _CHILD_LIFE_READY
    if _CHILD_LIFE_READY:
        return
    await db.execute("""
        CREATE TABLE IF NOT EXISTS child_life (
            child_id INTEGER PRIMARY KEY,
            kindergarten INTEGER NOT NULL DEFAULT 0,
            school INTEGER NOT NULL DEFAULT 0,
            adult_job INTEGER NOT NULL DEFAULT 0,
            last_salary_ts INTEGER NOT NULL DEFAULT 0
        )
    """)
    _CHILD_LIFE_READY = True


async def get_child_life(child_id: int) -> dict:
    await ensure_child_life_table()
    row = await db.fetchone("SELECT * FROM child_life WHERE child_id=?", (child_id,))
    if not row:
        await db.execute("INSERT OR IGNORE INTO child_life (child_id) VALUES (?)", (child_id,))
        return {"child_id": child_id, "kindergarten": 0, "school": 0, "adult_job": 0, "last_salary_ts": 0}
    return dict(row)


CHILD_CARE_ITEMS = {
    # 🍼 ЕДА И МОЛОКО (Покормить)
    "feed_milk": {
        "cat": "feed", "name": "Тёплое детское молоко", "emoji": "🥛",
        "price": 1500, "sat": 25, "hap": 10, "hp": 5, "xp": 20, "rel_xp": 10,
        "desc": "Свежее тёплое молочко для быстрого роста"
    },
    "feed_1": {
        "cat": "feed", "name": "Молочная смесь премиум", "emoji": "🍼",
        "price": 4000, "sat": 40, "hap": 15, "hp": 10, "xp": 40, "rel_xp": 20,
        "desc": "Питательная смесь с витаминами для грудничка"
    },
    "feed_puree": {
        "cat": "feed", "name": "Фруктовое пюре и сок", "emoji": "🍎",
        "price": 8000, "sat": 50, "hap": 25, "hp": 15, "xp": 60, "rel_xp": 30,
        "desc": "Вкусный детский перекус на полдник"
    },
    "feed_2": {
        "cat": "feed", "name": "Молочная каша с ягодами", "emoji": "🥣",
        "price": 15000, "sat": 70, "hap": 30, "hp": 20, "xp": 95, "rel_xp": 45,
        "desc": "Сытная горячая каша с лесными ягодами"
    },
    "feed_3": {
        "cat": "feed", "name": "Полноценный семейный обед", "emoji": "🍲",
        "price": 30000, "sat": 100, "hap": 45, "hp": 30, "xp": 160, "rel_xp": 80,
        "desc": "Суп, пюре с котлеткой и фруктовый десерт"
    },

    # 🧸 ИГРУШКИ (Поиграть / Порадовать)
    "toy_1": {
        "cat": "toy", "name": "Звенящая погремушка", "emoji": "🪇",
        "price": 2500, "sat": 0, "hap": 25, "hp": 0, "xp": 30, "rel_xp": 15,
        "desc": "Яркая звонкая погремушка"
    },
    "toy_2": {
        "cat": "toy", "name": "Плюшевый мишка", "emoji": "🧸",
        "price": 7500, "sat": 0, "hap": 50, "hp": 0, "xp": 75, "rel_xp": 35,
        "desc": "Мягкий и пушистый верный друг"
    },
    "toy_3": {
        "cat": "toy", "name": "Большой набор LEGO", "emoji": "🧱",
        "price": 20000, "sat": 0, "hap": 80, "hp": 0, "xp": 180, "rel_xp": 90,
        "desc": "Развивающий конструктор для постройки замка"
    },
    "toy_4": {
        "cat": "toy", "name": "Игровая приставка / Планшет", "emoji": "🎮",
        "price": 50000, "sat": 0, "hap": 100, "hp": 0, "xp": 380, "rel_xp": 190,
        "desc": "Топовый интерактивный гаджет для видеоигр"
    },

    # 👕 ОДЕЖДА (Одеть)
    "cloth_1": {
        "cat": "cloth", "name": "Подгузники и бодик", "emoji": "🧷",
        "price": 5000, "sat": 0, "hap": 25, "hp": 15, "xp": 45, "rel_xp": 25,
        "desc": "Чистота, комфорт и мягкий домашний наряд"
    },
    "cloth_2": {
        "cat": "cloth", "name": "Школьный портфель и форма", "emoji": "🎒",
        "price": 18000, "sat": 0, "hap": 50, "hp": 15, "xp": 130, "rel_xp": 70,
        "desc": "Стильный рюкзак и форма для садика/школы"
    },
    "cloth_3": {
        "cat": "cloth", "name": "Брендовая тёплая куртка", "emoji": "🧥",
        "price": 40000, "sat": 0, "hap": 90, "hp": 30, "xp": 260, "rel_xp": 140,
        "desc": "Шикарная непродуваемая зимняя куртка"
    },

    # 💊 ЗДОРОВЬЕ (Полечить)
    "med_1": {
        "cat": "med", "name": "Вкусные детские витамины", "emoji": "🍊",
        "price": 2000, "sat": 10, "hap": 15, "hp": 40, "xp": 20, "rel_xp": 15,
        "desc": "Крепкий иммунитет и защита от вирусов"
    },
    "med_2": {
        "cat": "med", "name": "Осмотр у семейного врача", "emoji": "🩺",
        "price": 5000, "sat": 0, "hap": 25, "hp": 100, "xp": 50, "rel_xp": 40,
        "desc": "Полное восстановление детского здоровья"
    },

    # 📚 ОБРАЗОВАНИЕ (Учить)
    "edu_1": {
        "cat": "edu", "name": "Яркая азбука и сказки", "emoji": "📖",
        "price": 3000, "sat": 0, "hap": 20, "hp": 0, "xp": 60, "rel_xp": 25,
        "desc": "Чтение добрых сказок на ночь"
    },
    "edu_2": {
        "cat": "edu", "name": "Секция творчества и музыки", "emoji": "🎨",
        "price": 10000, "sat": 0, "hap": 50, "hp": 0, "xp": 150, "rel_xp": 80,
        "desc": "Уроки рисования, гитары и вокала"
    },
    "edu_3": {
        "cat": "edu", "name": "Элитная академия развития", "emoji": "🏫",
        "price": 35000, "sat": 0, "hap": 80, "hp": 0, "xp": 450, "rel_xp": 250,
        "desc": "Лучшие репетиторы и олимпийская подготовка"
    },
}


def stat_bar(val: int, max_val: int = 100, length: int = 8) -> str:
    filled = int(round((val / max_val) * length))
    filled = max(0, min(length, filled))
    return "█" * filled + "░" * (length - filled)


def format_child_age_months(months: int) -> str:
    if months < 1:
        return "Новорождённый (< 1 мес.)"
    if months < 12:
        return f"{months} мес."
    years = months // 12
    rem_m = months % 12
    y_word = "год" if years % 10 == 1 and years % 100 != 11 else ("года" if 2 <= years % 10 <= 4 and not (12 <= years % 100 <= 14) else "лет")
    if rem_m == 0:
        return f"{years} {y_word}"
    return f"{years} {y_word} {rem_m} мес."


def get_child_current_stats(child: dict) -> dict:
    now = int(time.time())
    born_at = int(child.get("born_at") or now)
    care_ts = int(child.get("care_last_ts") or born_at)

    # Время ребёнка идёт в 3 раза быстрее: 1 реальная мин = 3 мин у ребёнка
    kid_elapsed_sec = max(0, (now - born_at) * 3)
    kid_care_hours = max(0, ((now - care_ts) * 3) // 3600)

    raw_satiety = int(child.get("satiety", 80) or 80)
    decay_sat = min(70, (kid_care_hours // 2) * 4)
    cur_satiety = max(10, raw_satiety - decay_sat)

    raw_happy = int(child.get("happiness", 80) or 80)
    decay_happy = min(70, (kid_care_hours // 3) * 3)
    cur_happy = max(10, raw_happy - decay_happy)

    raw_health = int(child.get("health", 100) or 100)
    decay_health = 0
    if cur_satiety < 30 or cur_happy < 30:
        decay_health = min(55, (kid_care_hours // 4) * 5)
    cur_health = max(15, raw_health - decay_health)

    # Срок жизни: каждые 24 игровых часа x3 (= 8 реальных часов) дают +1 мес., плюс забота/еда ускоряют рост (15 XP = +1 мес.)
    kid_days = kid_elapsed_sec // 86400
    kid_hours = (kid_elapsed_sec % 86400) // 3600
    kid_mins = (kid_elapsed_sec % 3600) // 60

    xp = int(child.get("xp", 0) or 0)
    age_months = int(kid_days + (xp // 15))
    current_stage = 1
    stage_name = "🍼 Младенец"
    for s_idx, s_title, req_m, req_xp in GROWTH_STAGES:
        if age_months >= req_m or xp >= req_xp:
            current_stage = s_idx
            stage_name = s_title

    return {
        "satiety": cur_satiety,
        "happiness": cur_happy,
        "health": cur_health,
        "days": max(0, kid_days),
        "kid_days": kid_days,
        "kid_hours": kid_hours,
        "kid_mins": kid_mins,
        "age_months": age_months,
        "age_text": format_child_age_months(age_months),
        "stage_num": current_stage,
        "stage_title": stage_name,
        "xp": xp,
    }


def format_child_card(child: dict, parent_names: str, life: dict | None = None) -> str:
    stats = get_child_current_stats(child)
    c_name = html.escape(child["name"])
    c_gender = child["gender"]

    toys = child.get("toys_count", 0)
    clothes = child.get("clothes_count", 0)
    food = child.get("food_count", 0)

    life = life or {}
    if life.get("adult_job"):
        edu_status = "🎓 Взрослый · Работает (приносит доход!)"
    elif life.get("school"):
        edu_status = "🎒 Ходит в Школу (до выпуска в 18 лет)"
    elif life.get("kindergarten"):
        edu_status = "🏫 Ходит в Детский сад (в школу с 7 лет)"
    elif stats["age_months"] >= 84:
        edu_status = "🎒 Пора в школу! (нажми «🎒 Повести в школу»)"
    elif stats["age_months"] >= 36:
        edu_status = "🏫 Пора в садик! (нажми «🏫 Повести в садик»)"
    else:
        edu_status = f"🏠 Дома с родителями (в садик с 3 лет / 36 мес.)"

    hungry_warn = "\n⚠️ <i>Малыш проголодался! Купите молочко или кашу!</i>" if stats["satiety"] < 40 else ""

    return (
        f"👶 ✨ <b>ПРОФИЛЬ РЕБЁНКА: {c_name}</b> ✨\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🏷 <b>Пол:</b> {c_gender}\n"
        f"🎂 <b>Срок / Возраст:</b> <b>{stats['age_text']}</b> ({stats['stage_title']})\n"
        f"⏱ <b>Время малыша (1 мин = 3 мин):</b> <code>{stats['kid_days']}д {stats['kid_hours']}ч {stats['kid_mins']}м</code>\n"
        f"🎓 <b>Жизненный этап:</b> {edu_status}\n"
        f"💖 <b>Родители:</b> {parent_names}\n"
        f"⭐ <b>Опыт развития:</b> <b>{stats['xp']} XP</b>\n\n"
        f"📊 <b>Состояние малыша:</b>\n"
        f"🍼 Сытость:    <code>[{stat_bar(stats['satiety'])}]</code> <b>{stats['satiety']}%</b>\n"
        f"😊 Настроение: <code>[{stat_bar(stats['happiness'])}]</code> <b>{stats['happiness']}%</b>\n"
        f"❤️ Здоровье:   <code>[{stat_bar(stats['health'])}]</code> <b>{stats['health']}%</b>{hungry_warn}\n\n"
        f"📦 <b>Уход:</b> 🥣 Кормлений: <b>{food}</b> · 🧸 Игрушек: <b>{toys}</b> · 👕 Вещей: <b>{clothes}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💡 <i>Кормите молочком/кашей и отправляйте в садик/школу за 🪙!</i>"
    )


def child_main_keyboard(child_id: int, rel_id: int, current_idx: int = 0, total_children: int = 1, life: dict | None = None) -> InlineKeyboardMarkup:
    life = life or {}
    rows = [
        [
            InlineKeyboardButton(text="🥛 Покормить (Молоко/Еда)", callback_data=f"kid_cat:feed:{child_id}:{rel_id}:{current_idx}"),
            InlineKeyboardButton(text="🧸 Купить игрушку", callback_data=f"kid_cat:toy:{child_id}:{rel_id}:{current_idx}")
        ],
        [
            InlineKeyboardButton(text="👕 Одеть / Подгузники", callback_data=f"kid_cat:cloth:{child_id}:{rel_id}:{current_idx}"),
            InlineKeyboardButton(text="💊 Витамины / Врач", callback_data=f"kid_cat:med:{child_id}:{rel_id}:{current_idx}")
        ],
        [
            InlineKeyboardButton(text="📚 Обучение", callback_data=f"kid_cat:edu:{child_id}:{rel_id}:{current_idx}"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data=f"kid_view:{child_id}:{rel_id}:{current_idx}")
        ],
    ]

    life_row = []
    if not life.get("kindergarten"):
        life_row.append(InlineKeyboardButton(text="🏫 Повести в садик (3г)", callback_data=f"kid_go:kg:{child_id}:{rel_id}:{current_idx}"))
    if not life.get("school"):
        life_row.append(InlineKeyboardButton(text="🎒 Повести в школу (7л)", callback_data=f"kid_go:sch:{child_id}:{rel_id}:{current_idx}"))
    elif not life.get("adult_job"):
        life_row.append(InlineKeyboardButton(text="🎓 На работу (18л)", callback_data=f"kid_go:job:{child_id}:{rel_id}:{current_idx}"))
    else:
        life_row.append(InlineKeyboardButton(text="💼 Помощь родителям (18л+)", callback_data=f"kid_go:salary:{child_id}:{rel_id}:{current_idx}"))
    if life_row:
        rows.append(life_row)

    rows.append([
        InlineKeyboardButton(text="👦/👧 Сменить пол малыша", callback_data=f"kid_ch_gender:{child_id}:{rel_id}:{current_idx}")
    ])
    if total_children > 1:
        prev_idx = (current_idx - 1) % total_children
        next_idx = (current_idx + 1) % total_children
        rows.append([
            InlineKeyboardButton(text="◀️ Пред. ребёнок", callback_data=f"kid_nav:{prev_idx}:{rel_id}"),
            InlineKeyboardButton(text=f"👶 #{current_idx + 1} из {total_children}", callback_data="noop"),
            InlineKeyboardButton(text="След. ребёнок ▶️", callback_data=f"kid_nav:{next_idx}:{rel_id}"),
        ])
    rows.append([
        InlineKeyboardButton(text="💖 Меню пары", callback_data=f"rel_ui:main:{rel_id}"),
        InlineKeyboardButton(text="❌ Закрыть", callback_data="rel_ui:close")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def child_cat_keyboard(category: str, child_id: int, rel_id: int, current_idx: int = 0) -> InlineKeyboardMarkup:
    rows = []
    for k, item in CHILD_CARE_ITEMS.items():
        if item["cat"] == category:
            btn_txt = f"{item['emoji']} {item['name']} ({item['price']:,} 🪙)".replace(",", " ")
            rows.append([InlineKeyboardButton(text=btn_txt, callback_data=f"kid_buy:{k}:{child_id}:{rel_id}:{current_idx}")])
    rows.append([
        InlineKeyboardButton(text="🔙 Назад к ребёнку", callback_data=f"kid_view:{child_id}:{rel_id}:{current_idx}")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def parse_child_name_and_gender(args: str, cmd_name: str = "") -> tuple[str | None, str]:
    text = (args or "").strip()
    full = f"{cmd_name} {text}".strip().lower()

    gender = None
    if any(k in full for k in ["девочк", "дочь", "дочк", "дочурк", "девчонк", "удочерить"]):
        gender = "👧 Девочка"
    elif any(k in full for k in ["мальчик", "сын", "сынок", "сыночек", "парен", "усыновить"]):
        gender = "👦 Мальчик"

    words = text.split()
    name_words = []
    for w in words:
        wl = w.lower()
        if any(g in wl for g in ["мальчик", "девочк", "сын", "сынок", "сыночек", "дочь", "дочк", "дочурк", "девчонк", "ребенок", "ребёнок", "усыновить", "удочерить", "малыш"]):
            continue
        name_words.append(w)

    child_name = " ".join(name_words).strip()
    return gender, child_name


def _get_other_partner(rel: dict, me_id: int) -> int:
    return rel["user2_id"] if rel["user1_id"] == me_id else rel["user1_id"]


@router.message(Cmd("отн ребенок", "завести ребенка", "родить ребенка", "родить мальчика",
                    "родить девочку", "завести мальчика", "завести девочку", "родить",
                    "родить сына", "родить дочь", "завести сына", "завести дочь",
                    "усыновить", "удочерить", "отн родить", "новый ребенок", "создать ребенка",
                    section=S_REL, usage="родить [мальчик/девочка] [имя]",
                    desc="Завести совместного ребёнка в паре с выбором пола"))
async def cmd_have_child(message: Message, bot: Bot, args: str = "", cmd_name: str = "родить", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")

    if rel["level"] < 3:
        return await message.reply("🔒 Завести ребёнка можно только с <b>3 уровня отношений</b>!")

    gender, child_name = parse_child_name_and_gender(args, cmd_name)

    if not child_name:
        return await message.reply(
            "👶 <b>Как завести ребёнка в отношениях:</b>\n\n"
            "• <code>родить мальчика [Имя]</code> (или: <code>усыновить [Имя]</code>)\n"
            "• <code>родить девочку [Имя]</code> (или: <code>удочерить [Имя]</code>)\n"
            "• Или просто: <code>родить [Имя]</code> — и выберите пол кнопками!\n\n"
            "💖 <i>За рождение малыша даётся +150 любви к отношениям пары!</i>"
        )

    # Если пол не указан текстом — предлагаем выбрать интерактивными кнопками (без рандома!)
    if not gender:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="👦 Мальчик", callback_data=f"rel_kid_gender:{rel['id']}:boy:{child_name[:24]}"),
                InlineKeyboardButton(text="👧 Девочка", callback_data=f"rel_kid_gender:{rel['id']}:girl:{child_name[:24]}")
            ],
            [
                InlineKeyboardButton(text="❌ Отмена", callback_data="rel_ui:close")
            ]
        ])
        return await message.reply(
            f"🍼 <b>В семье пополнение! Выберите пол для вашего малыша:</b>\n\n"
            f"👶 Имя ребёнка: <b>{html.escape(child_name)}</b>\n\n"
            f"👇 <i>Кто у вас родится? Нажмите нужную кнопку:</i>",
            reply_markup=kb
        )

    await db.add_rel_child(rel["id"], child_name[:32], gender)
    await db.add_rel_xp(rel["id"], 150)

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    await message.reply(
        f"🍼 🎉 <b>В семье пополнение!</b> 🎉 🍼\n\n"
        f"У {mention(message.from_user)} и {mention_id(other_id, pname)} родился {gender} "
        f"по имени <b>{html.escape(child_name)}</b>!\n"
        f"💖 <b>+150 очков любви</b> к отношениям пары!\n\n"
        f"👶 <i>Чтобы посмотреть профиль и заботиться о ребёнке, напишите: <code>ребенок</code></i>"
    )


@router.callback_query(F.data.startswith("rel_kid_gender:"))
async def cb_rel_kid_gender(call: CallbackQuery, bot: Bot):
    try:
        await call.answer()
    except Exception:
        pass
    parts = call.data.split(":", 3)
    rel_id = int(parts[1])
    g_code = parts[2]
    child_name = parts[3] if len(parts) > 3 else "Малыш"

    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)

    if call.from_user.id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Это выбор для родителей пары! 🔒", show_alert=True)

    gender = "👦 Мальчик" if g_code == "boy" else "👧 Девочка"
    await db.add_rel_child(rel_id, child_name[:32], gender)
    await db.add_rel_xp(rel_id, 150)

    other_id = _get_other_partner(rel, call.from_user.id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)

    try:
        await call.message.edit_text(
            f"🍼 🎉 <b>В семье пополнение!</b> 🎉 🍼\n\n"
            f"У {mention(call.from_user)} и {mention_id(other_id, pname)} родился {gender} "
            f"по имени <b>{html.escape(child_name)}</b>!\n"
            f"💖 <b>+150 очков любви</b> к отношениям пары!\n\n"
            f"👶 <i>Чтобы посмотреть профиль и заботиться о ребёнке, напишите: <code>ребенок</code></i>"
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("kid_ch_gender:"))
async def cb_kid_change_gender_menu(call: CallbackQuery):
    try:
        await call.answer()
    except Exception:
        pass
    parts = call.data.split(":")
    child_id = int(parts[1])
    rel_id = int(parts[2])
    idx = int(parts[3]) if len(parts) > 3 else 0

    rel = await db.get_rel_by_id(rel_id)
    if not rel or call.from_user.id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("🔒 Меню доступно только родителям малыша!", show_alert=True)

    child = await db.get_child_by_id(child_id)
    if not child:
        return await call.answer("Ребёнок не найден.", show_alert=True)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👦 Сделать мальчиком", callback_data=f"kid_set_g:boy:{child_id}:{rel_id}:{idx}"),
            InlineKeyboardButton(text="👧 Сделать девочкой", callback_data=f"kid_set_g:girl:{child_id}:{rel_id}:{idx}")
        ],
        [
            InlineKeyboardButton(text="🔙 Назад в профиль", callback_data=f"kid_view:{child_id}:{rel_id}:{idx}")
        ]
    ])

    try:
        await call.message.edit_text(
            f"👶 <b>СМЕНА ПОЛА РЕБЁНКА: {html.escape(child['name'])}</b>\n\n"
            f"🏷 Текущий пол: <b>{child['gender']}</b>\n\n"
            f"👇 <i>Выберите нужный пол для вашего малыша:</i>",
            reply_markup=kb
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("kid_set_g:"))
async def cb_kid_set_gender(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    g_code = parts[1]
    child_id = int(parts[2])
    rel_id = int(parts[3])
    idx = int(parts[4]) if len(parts) > 4 else 0

    rel = await db.get_rel_by_id(rel_id)
    if not rel or call.from_user.id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("🔒 Сменить пол могут только родители!", show_alert=True)

    child = await db.get_child_by_id(child_id)
    if not child:
        return await call.answer("Ребёнок не найден.", show_alert=True)

    new_gender = "👦 Мальчик" if g_code == "boy" else "👧 Девочка"
    await db.execute("UPDATE relationship_children SET gender=? WHERE id=?", (new_gender, child_id))
    await call.answer(f"✅ Пол малыша изменён на {new_gender}!", show_alert=True)

    kids = await db.get_rel_children(rel_id)
    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = u1["first_name"] or str(rel["user1_id"])
    n2 = u2["first_name"] or str(rel["user2_id"])
    parent_names = f"{mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"

    updated_child = await db.get_child_by_id(child_id)
    text = format_child_card(updated_child, parent_names)
    kb = child_main_keyboard(child_id, rel_id, idx, len(kids))
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass


@router.message(Cmd("сменить пол ребенка", "пол ребенка", "изменить пол ребенка", "отн пол ребенка",
                    section=S_REL, usage="пол ребенка [мальчик/девочка]", desc="Сменить пол ребёнка пары"))
async def cmd_change_child_gender(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")

    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    arg_low = (args or "").strip().lower()
    if not arg_low or not any(k in arg_low for k in ["мал", "дев", "сын", "доч"]):
        return await message.reply(
            "👶 <b>Как изменить пол ребёнка:</b>\n\n"
            "• <code>пол ребенка мальчик</code>\n"
            "• <code>пол ребенка девочка</code>\n"
            "• Если несколько детей: <code>пол ребенка 1 мальчик</code> (или укажите имя)"
        )

    new_gender = "👦 Мальчик" if any(k in arg_low for k in ["мал", "сын", "парен"]) else "👧 Девочка"

    target_child = kids[0]
    parts = arg_low.split()
    for p in parts:
        if p.isdigit():
            c_idx = int(p) - 1
            if 0 <= c_idx < len(kids):
                target_child = kids[c_idx]
                break
        else:
            for c in kids:
                if c["name"].lower() in p or p in c["name"].lower():
                    target_child = c
                    break

    await db.execute("UPDATE relationship_children SET gender=? WHERE id=?", (new_gender, target_child["id"]))
    await message.reply(f"✅ 👶 Пол ребёнка <b>{html.escape(target_child['name'])}</b> успешно изменён на <b>{new_gender}</b>!")


@router.callback_query(F.data == "noop")
async def cb_noop_children(call: CallbackQuery):
    try:
        await call.answer()
    except Exception:
        pass


@router.message(Cmd("рб", "ребенок", "ребёнок", "мой ребенок", "мой ребёнок", "дети", "отн дети", "отн ребенок инфо",
                    section=S_REL, usage="рб / дети", desc="Профиль детей, воспитание, живые дети в семье"))
async def cmd_my_child(message: Message, bot: Bot, args: str = "", had_prefix: bool = False, **kw):
    args_clean = (args or "").strip()
    # Если в группе без префикса передан нечисловой текст (например «ребенок с бабушкой», «дети играют») — это разговорная речь!
    if not had_prefix and args_clean and not args_clean.isdigit():
        return
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        from core_rel_world import get_user_parent_family
        fam = await get_user_parent_family(me_id)
        if fam:
            p_rel = await db.get_rel_by_id(fam["rel_id"])
            if p_rel:
                u1 = await db.get_user(p_rel["user1_id"])
                u2 = await db.get_user(p_rel["user2_id"])
                n1 = (u1["first_name"] if u1 else None) or str(p_rel["user1_id"])
                n2 = (u2["first_name"] if u2 else None) or str(p_rel["user2_id"])
                return await message.reply(
                    f"👶 <b>Ваша семья в MOXXI:</b>\n\n"
                    f"👨‍👩‍👧 Родители: {mention_id(p_rel['user1_id'], n1)} & {mention_id(p_rel['user2_id'], n2)}\n"
                    f"💡 Уйти из семьи можно командой: <code>отн побег</code>"
                )
        return await message.reply("❌ У вас нет отношений.")

    kids = await db.get_rel_children(rel["id"])
    from core_rel_world import get_family_players
    fam_players = await get_family_players(rel["id"])
    if not kids and not fam_players:
        return await message.reply(
            "🍼 <b>У вашей пары пока нет детей!</b>\n\n"
            "Как завести малыша или собрать семью:\n"
            "• <code>отн секс</code> — близость (если снята защита командой <code>отн презик</code>, возможна беременность → <code>отн бер</code>)\n"
            "• <code>отн родить @ник</code> — позвать участника чата стать ребёнком\n"
            "• или с 3 ур.: <code>отн ребенок мальчик/девочка Имя</code>"
        )
    if not kids and fam_players:
        lines = ["👶 <b>Живые дети в вашей семье (рб):</b>\n"]
        for fp in fam_players:
            fu = await db.get_user(fp["child_user_id"])
            fn = (fu["first_name"] if fu else None) or str(fp["child_user_id"])
            lines.append(f"• {mention_id(fp['child_user_id'], fn)}")
        lines.append("\n💡 Завести своего малыша: <code>отн секс</code> → <code>отн бер</code>")
        return await message.reply("\n".join(lines))

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)
    parent_names = f"{mention(message.from_user)} & {mention_id(other_id, pname)}"

    child = kids[0]
    life = await get_child_life(child["id"])
    text = format_child_card(child, parent_names, life)
    kb = child_main_keyboard(child["id"], rel["id"], 0, len(kids), life)
    await message.reply(text, reply_markup=kb)


@router.callback_query(F.data.startswith("kid_view:"))
async def cb_kid_view(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    child_id = int(parts[1])
    rel_id = int(parts[2])
    idx = int(parts[3]) if len(parts) > 3 else 0

    child = await db.get_child_by_id(child_id)
    rel = await db.get_rel_by_id(rel_id)
    if not child or not rel:
        return await call.answer("Данные не найдены.", show_alert=True)

    kids = await db.get_rel_children(rel_id)
    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = u1["first_name"] or str(rel["user1_id"])
    n2 = u2["first_name"] or str(rel["user2_id"])
    parent_names = f"{mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"

    life = await get_child_life(child_id)
    text = format_child_card(child, parent_names, life)
    kb = child_main_keyboard(child_id, rel_id, idx, len(kids), life)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("kid_nav:"))
async def cb_kid_nav(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    target_idx = int(parts[1])
    rel_id = int(parts[2])

    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)

    kids = await db.get_rel_children(rel_id)
    if not kids:
        return await call.answer("У пары нет детей.", show_alert=True)

    target_idx = target_idx % len(kids)
    child = kids[target_idx]

    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = u1["first_name"] or str(rel["user1_id"])
    n2 = u2["first_name"] or str(rel["user2_id"])
    parent_names = f"{mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"

    life = await get_child_life(child["id"])
    text = format_child_card(child, parent_names, life)
    kb = child_main_keyboard(child["id"], rel_id, target_idx, len(kids), life)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("kid_go:"))
async def cb_kid_milestone(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    step = parts[1]
    child_id = int(parts[2])
    rel_id = int(parts[3])
    idx = int(parts[4]) if len(parts) > 4 else 0

    rel = await db.get_rel_by_id(rel_id)
    if not rel or call.from_user.id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Доступно только родителям малыша! 🔒", show_alert=True)

    child = await db.get_child_by_id(child_id)
    if not child:
        return await call.answer("Ребёнок не найден.", show_alert=True)

    stats = get_child_current_stats(child)
    life = await get_child_life(child_id)
    uid = call.from_user.id

    async def _pay(cost: int) -> bool:
        bal = await db.get_balance(uid)
        bank = await db.get_rel_bank(rel_id)
        if bal >= cost:
            await db.add_balance(uid, -cost, "child_life", step)
            return True
        if bank >= cost:
            await db.add_rel_bank(rel_id, -cost)
            return True
        await call.answer(f"❌ Недостаточно средств! Нужно {cost:,} 🪙".replace(",", " "), show_alert=True)
        return False

    if step == "kg":
        if life.get("kindergarten"):
            return await call.answer("🏫 Ребёнок уже ходит в детский сад!", show_alert=True)
        if stats["age_months"] < 36:
            return await call.answer(
                f"⏳ Сейчас малышу {stats['age_text']}. В садик берут с 3 лет (36 мес.)!\n"
                f"Покупай молочко, смесь и кашу — время идёт в 3 раза быстрее!",
                show_alert=True,
            )
        if not await _pay(KINDERGARTEN_COST):
            return
        await db.execute("UPDATE child_life SET kindergarten=1 WHERE child_id=?", (child_id,))
        await db.update_child_stats(child_id, stats["satiety"], min(100, stats["happiness"] + 25), stats["health"], max(3, stats["stage_num"]), stats["xp"] + 300, child.get("toys_count", 0), child.get("clothes_count", 0), child.get("food_count", 0))
        await db.add_rel_xp(rel_id, 150)
        await call.answer(f"🏫 {child['name']} пошёл(ла) в детский садик! +300 XP ребёнку и +150 ❤️ паре!", show_alert=True)

    elif step == "sch":
        if life.get("school"):
            return await call.answer("🎒 Ребёнок уже учится в школе!", show_alert=True)
        if stats["age_months"] < 84:
            return await call.answer(
                f"⏳ Сейчас возраст {stats['age_text']}. В школу принимают с 7 лет (84 мес.)!",
                show_alert=True,
            )
        if not await _pay(SCHOOL_COST):
            return
        await db.execute("UPDATE child_life SET kindergarten=1, school=1 WHERE child_id=?", (child_id,))
        await db.update_child_stats(child_id, stats["satiety"], min(100, stats["happiness"] + 30), stats["health"], max(4, stats["stage_num"]), stats["xp"] + 800, child.get("toys_count", 0), child.get("clothes_count", 0), child.get("food_count", 0))
        await db.add_rel_xp(rel_id, 400)
        await call.answer(f"🎒 {child['name']} пошёл(ла) в первый класс! +800 XP и +400 ❤️ паре!", show_alert=True)

    elif step == "job":
        if life.get("adult_job"):
            return await call.answer("🎓 Ребёнок уже взрослый и работает!", show_alert=True)
        if stats["age_months"] < 216:
            return await call.answer(
                f"⏳ Сейчас возраст {stats['age_text']}. Во взрослую жизнь и работу — с 18 лет (216 мес.)!",
                show_alert=True,
            )
        if not await _pay(ADULT_JOB_COST):
            return
        await db.execute("UPDATE child_life SET kindergarten=1, school=1, adult_job=1, last_salary_ts=? WHERE child_id=?", (int(time.time()), child_id))
        await db.add_rel_xp(rel_id, 1000)
        await call.answer(f"🎓 {child['name']} вырос(ла) и вышел(ла) на работу! Теперь раз в 6ч помогает родителям!", show_alert=True)

    elif step == "salary":
        if not life.get("adult_job"):
            return await call.answer("💼 Сначала ребёнок должен вырасти до 18 лет и устроиться на работу!", show_alert=True)
        now = int(time.time())
        last_s = int(life.get("last_salary_ts") or 0)
        if now - last_s < 6 * 3600:
            rem = 6 * 3600 - (now - last_s)
            return await call.answer(f"⏳ Зарплата будет через {rem // 3600}ч {(rem % 3600) // 60}м!", show_alert=True)
        await db.execute("UPDATE child_life SET last_salary_ts=? WHERE child_id=?", (now, child_id))
        gift = 35_000
        await db.add_balance(rel["user1_id"], gift // 2, "child_adult_gift")
        await db.add_balance(rel["user2_id"], gift - gift // 2, "child_adult_gift")
        await call.answer(f"💼 {child['name']} перевёл(а) родителям {gift:,} 🪙 благодарности!".replace(",", " "), show_alert=True)

    updated_child = await db.get_child_by_id(child_id)
    new_life = await get_child_life(child_id)
    kids = await db.get_rel_children(rel_id)
    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = u1["first_name"] or str(rel["user1_id"])
    n2 = u2["first_name"] or str(rel["user2_id"])
    parent_names = f"{mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"
    try:
        await call.message.edit_text(
            format_child_card(updated_child, parent_names, new_life),
            reply_markup=child_main_keyboard(child_id, rel_id, idx, len(kids), new_life),
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("kid_cat:"))
async def cb_kid_cat(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    category = parts[1]
    child_id = int(parts[2])
    rel_id = int(parts[3])
    idx = int(parts[4]) if len(parts) > 4 else 0

    child = await db.get_child_by_id(child_id)
    if not child:
        return await call.answer("Ребёнок не найден.", show_alert=True)

    cat_titles = {
        "feed": "🍼 ПИТАНИЕ ДЛЯ МАЛЫША",
        "toy": "🧸 МАГАЗИН ИГРУШЕК",
        "cloth": "👕 ДЕТСКИЙ ГАРДЕРОБ",
        "med": "💊 ЗДОРОВЬЕ И ВИТАМИНЫ",
        "edu": "📚 ОБУЧЕНИЕ И РАЗВИТИЕ"
    }
    title = cat_titles.get(category, "🛍 МАГАЗИН УХОДА ЗА РЕБЁНКОМ")
    lines = [f"<b>{title}</b> (для: {html.escape(child['name'])})\n"]

    for k, item in CHILD_CARE_ITEMS.items():
        if item["cat"] == category:
            lines.append(
                f"• {item['emoji']} <b>{item['name']}</b> — <b>{item['price']:,} 🌑</b>\n"
                f"  <i>{item['desc']}</i> (+{item['rel_xp']} любви к паре)"
            )

    lines.append("\n💡 <i>Оплата списывается с личного баланса или семейного банка пары!</i>")
    kb = child_cat_keyboard(category, child_id, rel_id, idx)
    try:
        await call.message.edit_text("\n".join(lines), reply_markup=kb)
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("kid_buy:"))
async def cb_kid_buy(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    item_key = parts[1]
    child_id = int(parts[2])
    rel_id = int(parts[3])
    idx = int(parts[4]) if len(parts) > 4 else 0

    item = CHILD_CARE_ITEMS.get(item_key)
    if not item:
        return await call.answer("Товар не найден.", show_alert=True)

    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)

    caller_id = call.from_user.id
    if caller_id not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Заботиться о ребёнке могут только его родители! 🔒", show_alert=True)

    price = item["price"]
    user_bal = await db.get_balance(caller_id)
    bank_bal = await db.get_rel_bank(rel_id)

    paid_from = "баланса"
    if user_bal >= price:
        await db.add_balance(caller_id, -price, "child_care", item_key)
    elif bank_bal >= price:
        await db.add_rel_bank(rel_id, -price)
        paid_from = "семейного банка"
    else:
        needed = price - user_bal
        return await call.answer(
            f"❌ Недостаточно средств! Нужно {price:,} 🌑 (не хватает {needed:,} 🌑).\n"
            f"Пополните баланс или семейный банк пары!",
            show_alert=True
        )

    child = await db.get_child_by_id(child_id)
    if not child:
        return await call.answer("Ребёнок не найден.", show_alert=True)

    cur_stats = get_child_current_stats(child)
    new_sat = min(100, cur_stats["satiety"] + item["sat"])
    new_hap = min(100, cur_stats["happiness"] + item["hap"])
    new_hp = min(100, cur_stats["health"] + item["hp"])
    new_xp = cur_stats["xp"] + item["xp"]

    new_food = int(child.get("food_count") or 0) + (1 if item["cat"] == "feed" else 0)
    new_toys = int(child.get("toys_count") or 0) + (1 if item["cat"] == "toy" else 0)
    new_cloth = int(child.get("clothes_count") or 0) + (1 if item["cat"] == "cloth" else 0)

    # Пересчёт стадии по сроку и опыту
    current_stage = 1
    age_months = int((max(0, (time.time() - child["born_at"]) * 3) // 86400) + (new_xp // 15))
    for s_idx, _, req_m, req_xp in GROWTH_STAGES:
        if age_months >= req_m or new_xp >= req_xp:
            current_stage = s_idx

    await db.update_child_stats(
        child_id, new_sat, new_hap, new_hp, current_stage, new_xp,
        new_toys, new_cloth, new_food
    )
    await db.add_rel_xp(rel_id, item["rel_xp"])

    alert_txt = f"🎉 Приобретено: {item['emoji']} {item['name']} за {price:,} 🪙 (с {paid_from})!\n💖 +{item['rel_xp']} любви к паре!".replace(",", " ")
    await call.answer(alert_txt, show_alert=True)

    # Возвращаемся в профиль ребёнка
    kids = await db.get_rel_children(rel_id)
    u1 = await db.get_user(rel["user1_id"])
    u2 = await db.get_user(rel["user2_id"])
    n1 = u1["first_name"] or str(rel["user1_id"])
    n2 = u2["first_name"] or str(rel["user2_id"])
    parent_names = f"{mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"

    updated_child = await db.get_child_by_id(child_id)
    life = await get_child_life(child_id)
    text = format_child_card(updated_child, parent_names, life)
    kb = child_main_keyboard(child_id, rel_id, idx, len(kids), life)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass


# Быстрые текстовые команды заботы о ребёнке
@router.message(Cmd("покормить ребенка", "покормить ребёнка", "кормить ребенка", "кормить ребёнка",
                    section=S_REL, usage="покормить ребенка [1-3]", desc="Покормить ребёнка"))
async def cmd_quick_feed_child(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")
    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    child = kids[0]
    num = (args or "").strip()
    key_map = {"1": "feed_milk", "2": "feed_1", "3": "feed_puree", "4": "feed_2", "5": "feed_3", "молоко": "feed_milk"}
    if num.lower() in key_map:
        item = CHILD_CARE_ITEMS[key_map[num.lower()]]
        price = item["price"]
        bal = await db.get_balance(me_id)
        bank_bal = await db.get_rel_bank(rel["id"])
        if bal >= price:
            await db.add_balance(me_id, -price, "child_care", key_map[num])
        elif bank_bal >= price:
            await db.add_rel_bank(rel["id"], -price)
        else:
            return await message.reply(f"❌ Недостаточно средств: нужно {price:,} 🌑.")

        cur = get_child_current_stats(child)
        new_sat = min(100, cur["satiety"] + item["sat"])
        new_hap = min(100, cur["happiness"] + item["hap"])
        new_hp = min(100, cur["health"] + item["hp"])
        new_xp = cur["xp"] + item["xp"]
        new_food = int(child.get("food_count") or 0) + 1
        await db.update_child_stats(child["id"], new_sat, new_hap, new_hp, cur["stage_num"], new_xp,
                                    child.get("toys_count", 0), child.get("clothes_count", 0), new_food)
        await db.add_rel_xp(rel["id"], item["rel_xp"])
        return await message.reply(
            f"🍼 {mention(message.from_user)} покормил(а) <b>{html.escape(child['name'])}</b>: {item['emoji']} <b>{item['name']}</b>!\n"
            f"Сытость: <b>{new_sat}%</b> | 💖 <b>+{item['rel_xp']} любви</b>"
        )

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)
    parent_names = f"{mention(message.from_user)} & {mention_id(other_id, pname)}"
    text = format_child_card(child, parent_names)
    kb = child_cat_keyboard("feed", child["id"], rel["id"], 0)
    await message.reply(f"🍼 <b>Выберите еду для малыша:</b>\n\n" + text, reply_markup=kb)


@router.message(Cmd("купить игрушку", "купить игрушки", "поиграть с ребенком", "поиграть с ребёнком",
                    section=S_REL, usage="купить игрушку [1-4]", desc="Купить игрушку для ребёнка"))
async def cmd_quick_toy_child(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")
    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    child = kids[0]
    num = (args or "").strip()
    key_map = {"1": "toy_1", "2": "toy_2", "3": "toy_3", "4": "toy_4"}
    if num in key_map:
        item = CHILD_CARE_ITEMS[key_map[num]]
        price = item["price"]
        bal = await db.get_balance(me_id)
        bank_bal = await db.get_rel_bank(rel["id"])
        if bal >= price:
            await db.add_balance(me_id, -price, "child_care", key_map[num])
        elif bank_bal >= price:
            await db.add_rel_bank(rel["id"], -price)
        else:
            return await message.reply(f"❌ Недостаточно средств: нужно {price:,} 🌑.")

        cur = get_child_current_stats(child)
        new_sat = min(100, cur["satiety"] + item["sat"])
        new_hap = min(100, cur["happiness"] + item["hap"])
        new_hp = min(100, cur["health"] + item["hp"])
        new_xp = cur["xp"] + item["xp"]
        new_toys = int(child.get("toys_count") or 0) + 1
        await db.update_child_stats(child["id"], new_sat, new_hap, new_hp, cur["stage_num"], new_xp,
                                    new_toys, child.get("clothes_count", 0), child.get("food_count", 0))
        await db.add_rel_xp(rel["id"], item["rel_xp"])
        return await message.reply(
            f"🧸 {mention(message.from_user)} купил(а) для <b>{html.escape(child['name'])}</b>: {item['emoji']} <b>{item['name']}</b>!\n"
            f"Настроение: <b>{new_hap}%</b> | Опыт: <b>{new_xp} XP</b> | 💖 <b>+{item['rel_xp']} любви</b>"
        )

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)
    parent_names = f"{mention(message.from_user)} & {mention_id(other_id, pname)}"
    text = format_child_card(child, parent_names)
    kb = child_cat_keyboard("toy", child["id"], rel["id"], 0)
    await message.reply(f"🧸 <b>Выберите игрушку для малыша:</b>\n\n" + text, reply_markup=kb)


@router.message(Cmd("одеть ребенка", "одеть ребёнка", "купить одежду ребенку",
                    section=S_REL, usage="одеть ребенка [1-3]", desc="Купить одежду для ребёнка"))
async def cmd_quick_cloth_child(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")
    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    child = kids[0]
    num = (args or "").strip()
    key_map = {"1": "cloth_1", "2": "cloth_2", "3": "cloth_3"}
    if num in key_map:
        item = CHILD_CARE_ITEMS[key_map[num]]
        price = item["price"]
        bal = await db.get_balance(me_id)
        bank_bal = await db.get_rel_bank(rel["id"])
        if bal >= price:
            await db.add_balance(me_id, -price, "child_care", key_map[num])
        elif bank_bal >= price:
            await db.add_rel_bank(rel["id"], -price)
        else:
            return await message.reply(f"❌ Недостаточно средств: нужно {price:,} 🌑.")

        cur = get_child_current_stats(child)
        new_sat = min(100, cur["satiety"] + item["sat"])
        new_hap = min(100, cur["happiness"] + item["hap"])
        new_hp = min(100, cur["health"] + item["hp"])
        new_xp = cur["xp"] + item["xp"]
        new_cloth = int(child.get("clothes_count") or 0) + 1
        await db.update_child_stats(child["id"], new_sat, new_hap, new_hp, cur["stage_num"], new_xp,
                                    child.get("toys_count", 0), new_cloth, child.get("food_count", 0))
        await db.add_rel_xp(rel["id"], item["rel_xp"])
        return await message.reply(
            f"👕 {mention(message.from_user)} одел(а) <b>{html.escape(child['name'])}</b>: {item['emoji']} <b>{item['name']}</b>!\n"
            f"Настроение: <b>{new_hap}%</b> | Нарядов: <b>{new_cloth}</b> | 💖 <b>+{item['rel_xp']} любви</b>"
        )

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)
    parent_names = f"{mention(message.from_user)} & {mention_id(other_id, pname)}"
    text = format_child_card(child, parent_names)
    kb = child_cat_keyboard("cloth", child["id"], rel["id"], 0)
    await message.reply(f"👕 <b>Выберите одежду для малыша:</b>\n\n" + text, reply_markup=kb)


@router.message(Cmd("полечить ребенка", "полечить ребёнка", "витамины ребенку", "витамины ребёнку",
                    section=S_REL, usage="полечить ребенка [1-2]", desc="Полечить ребёнка или дать витамины"))
async def cmd_quick_med_child(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")
    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    child = kids[0]
    num = (args or "").strip()
    key_map = {"1": "med_1", "2": "med_2"}
    if num in key_map:
        item = CHILD_CARE_ITEMS[key_map[num]]
        price = item["price"]
        bal = await db.get_balance(me_id)
        bank_bal = await db.get_rel_bank(rel["id"])
        if bal >= price:
            await db.add_balance(me_id, -price, "child_care", key_map[num])
        elif bank_bal >= price:
            await db.add_rel_bank(rel["id"], -price)
        else:
            return await message.reply(f"❌ Недостаточно средств: нужно {price:,} 🌑.")

        cur = get_child_current_stats(child)
        new_sat = min(100, cur["satiety"] + item["sat"])
        new_hap = min(100, cur["happiness"] + item["hap"])
        new_hp = min(100, cur["health"] + item["hp"])
        new_xp = cur["xp"] + item["xp"]
        await db.update_child_stats(child["id"], new_sat, new_hap, new_hp, cur["stage_num"], new_xp,
                                    child.get("toys_count", 0), child.get("clothes_count", 0), child.get("food_count", 0))
        await db.add_rel_xp(rel["id"], item["rel_xp"])
        return await message.reply(
            f"💊 {mention(message.from_user)} позаботился(ась) о здоровье <b>{html.escape(child['name'])}</b>: {item['emoji']} <b>{item['name']}</b>!\n"
            f"Здоровье: <b>{new_hp}%</b> | 💖 <b>+{item['rel_xp']} любви</b>"
        )

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)
    parent_names = f"{mention(message.from_user)} & {mention_id(other_id, pname)}"
    text = format_child_card(child, parent_names)
    kb = child_cat_keyboard("med", child["id"], rel["id"], 0)
    await message.reply(f"💊 <b>Забота о здоровье малыша:</b>\n\n" + text, reply_markup=kb)


@router.message(Cmd("учить ребенка", "учить ребёнка", "развивать ребенка", "развивать ребёнка",
                    section=S_REL, usage="учить ребенка [1-3]", desc="Развивать интеллект и обучать ребёнка"))
async def cmd_quick_edu_child(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")
    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    child = kids[0]
    num = (args or "").strip()
    key_map = {"1": "edu_1", "2": "edu_2", "3": "edu_3"}
    if num in key_map:
        item = CHILD_CARE_ITEMS[key_map[num]]
        price = item["price"]
        bal = await db.get_balance(me_id)
        bank_bal = await db.get_rel_bank(rel["id"])
        if bal >= price:
            await db.add_balance(me_id, -price, "child_care", key_map[num])
        elif bank_bal >= price:
            await db.add_rel_bank(rel["id"], -price)
        else:
            return await message.reply(f"❌ Недостаточно средств: нужно {price:,} 🌑.")

        cur = get_child_current_stats(child)
        new_sat = min(100, cur["satiety"] + item["sat"])
        new_hap = min(100, cur["happiness"] + item["hap"])
        new_hp = min(100, cur["health"] + item["hp"])
        new_xp = cur["xp"] + item["xp"]
        age_months = int((max(0, (time.time() - child["born_at"]) * 3) // 86400) + (new_xp // 15))
        current_stage = 1
        for s_idx, _, req_m, req_xp in GROWTH_STAGES:
            if age_months >= req_m or new_xp >= req_xp:
                current_stage = s_idx
        await db.update_child_stats(child["id"], new_sat, new_hap, new_hp, current_stage, new_xp,
                                    child.get("toys_count", 0), child.get("clothes_count", 0), child.get("food_count", 0))
        await db.add_rel_xp(rel["id"], item["rel_xp"])
        return await message.reply(
            f"📚 {mention(message.from_user)} вложился(ась) в обучение <b>{html.escape(child['name'])}</b>: {item['emoji']} <b>{item['name']}</b>!\n"
            f"Опыт развития: <b>{new_xp} XP</b> | 💖 <b>+{item['rel_xp']} любви</b>"
        )

    other_id = _get_other_partner(rel, me_id)
    partner = await db.get_user(other_id)
    pname = partner["first_name"] or str(other_id)
    parent_names = f"{mention(message.from_user)} & {mention_id(other_id, pname)}"
    life = await get_child_life(child["id"])
    text = format_child_card(child, parent_names, life)
    kb = child_cat_keyboard("edu", child["id"], rel["id"], 0)
    await message.reply(f"📚 <b>Обучение и развитие малыша:</b>\n\n" + text, reply_markup=kb)


@router.message(Cmd("повести в садик", "в садик", "детсад", "садик ребенку", "садик ребёнку",
                    "повести в школу", "в школу", "школа ребенку", "школа ребёнку",
                    section=S_REL, usage="повести в садик / повести в школу",
                    desc="Отправить ребёнка в детский сад (с 3 лет) или школу (с 7 лет)"))
async def cmd_send_child_school_kg(message: Message, bot: Bot, cmd_name: str = "", **kw):
    me_id = message.from_user.id
    rel = await db.get_relationship(me_id)
    if not rel:
        return await message.reply("❌ У вас нет отношений.")
    kids = await db.get_rel_children(rel["id"])
    if not kids:
        return await message.reply("🍼 У вашей пары пока нет детей.")

    child = kids[0]
    life = await get_child_life(child["id"])
    stats = get_child_current_stats(child)
    is_school = "школ" in (message.text or cmd_name).lower()

    if is_school:
        if life.get("school"):
            return await message.reply(f"🎒 <b>{html.escape(child['name'])}</b> уже учится в школе!")
        if stats["age_months"] < 84:
            return await message.reply(f"⏳ Сейчас возраст: <b>{stats['age_text']}</b>. В школу принимают с <b>7 лет (84 мес.)</b>!")
        bal = await db.get_balance(me_id)
        bank = await db.get_rel_bank(rel["id"])
        if bal >= SCHOOL_COST:
            await db.add_balance(me_id, -SCHOOL_COST, "child_life", "school")
        elif bank >= SCHOOL_COST:
            await db.add_rel_bank(rel["id"], -SCHOOL_COST)
        else:
            return await message.reply(f"❌ Нужно <b>{SCHOOL_COST:,} 🪙</b> для сборов в школу!".replace(",", " "))
        await db.execute("UPDATE child_life SET kindergarten=1, school=1 WHERE child_id=?", (child["id"],))
        await db.add_rel_xp(rel["id"], 400)
        return await message.reply(f"🎒🎉 <b>{html.escape(child['name'])}</b> пошёл(ла) в 1 класс! Потрачено {SCHOOL_COST:,} 🪙 · 💖 +400 любви!".replace(",", " "))

    if life.get("kindergarten"):
        return await message.reply(f"🏫 <b>{html.escape(child['name'])}</b> уже ходит в детский сад!")
    if stats["age_months"] < 36:
        return await message.reply(f"⏳ Сейчас возраст: <b>{stats['age_text']}</b>. В садик принимают с <b>3 лет (36 мес.)</b>!")
    bal = await db.get_balance(me_id)
    bank = await db.get_rel_bank(rel["id"])
    if bal >= KINDERGARTEN_COST:
        await db.add_balance(me_id, -KINDERGARTEN_COST, "child_life", "kg")
    elif bank >= KINDERGARTEN_COST:
        await db.add_rel_bank(rel["id"], -KINDERGARTEN_COST)
    else:
        return await message.reply(f"❌ Нужно <b>{KINDERGARTEN_COST:,} 🪙</b> для оформления в садик!".replace(",", " "))
    await db.execute("UPDATE child_life SET kindergarten=1 WHERE child_id=?", (child["id"],))
    await db.add_rel_xp(rel["id"], 150)
    await message.reply(f"🏫🎉 <b>{html.escape(child['name'])}</b> пошёл(ла) в детский садик! Потрачено {KINDERGARTEN_COST:,} 🪙 · 💖 +150 любви!".replace(",", " "))
