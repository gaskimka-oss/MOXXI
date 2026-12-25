"""Мир отношений MOXXI: пол, Пульс (💓) и Гармония (🌸), Duo Pass (💠),
Дом с комнатами и копилкой, Питомцы, Подарки, Задания, Сезон 1-10,
Беременность (.отн секс / .отн бер), Живая семья (.отн родить / .отн побег),
Новогодняя ёлка пары и Свидетельство о союзе.
"""
from __future__ import annotations

import html
import io
import json
import math
import random
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from PIL import Image, ImageDraw, ImageFont

import db

MSK_TZ = timezone(timedelta(hours=3))

# Уровни и титулы союза MOXXI (1..10)
UNION_TITLES = {
    1: "Первая вспышка",
    2: "Лунное притяжение",
    3: "Тёплый ритм",
    4: "Неразлучные",
    5: "Общий пульс",
    6: "Сердце к сердцу",
    7: "Лунная клятва",
    8: "Бесконечный свет",
    9: "Галактика вдвоём",
    10: "Вечная легенда MOXXI",
}

DAILY_BASE_UPKEEP = 15       # Базовый расход Пульса в сутки (с Duo Pass = 5)
DAILY_DUO_UPKEEP = 5
DUO_PASS_COINS = 350_000     # 7 дней Duo Pass за монеты
DUO_PASS_PULSE = 900         # или за Пульс

PREGNANCY_EVENTS = [
    "🦋 Лёгкое головокружение с утра — первые признаки новой жизни.",
    "🍓 Неожиданно захотелось клубники со сливками в 3 часа ночи.",
    "💓 На приёме услышали уверенное сердцебиение малыша!",
    "👶 Первый заметный толчок в животике — оба улыбнулись.",
    "🧸 Заказали уютную кроватку и первые мягкие комбинезоны.",
    "📸 Сделали тёплую семейную фотосессию на память.",
    "🚗 Всё собрано в роддом — пара на финишной прямой!",
]

# Награды Сезона пары (уровни 1..10)
SEASON_REWARDS: dict[int, dict[str, Any]] = {
    1: {"pts": 5, "pulse": 80, "coins": 25_000, "harmony": 20, "label": "+80 💓 · +25k 🌑"},
    2: {"pts": 12, "pulse": 140, "coins": 40_000, "harmony": 35, "label": "+140 💓 · +40k 🌑"},
    3: {"pts": 20, "pulse": 220, "coins": 65_000, "harmony": 50, "label": "+220 💓 · +65k 🌑"},
    4: {"pts": 30, "pulse": 320, "coins": 100_000, "harmony": 80, "label": "+320 💓 · +100k 🌑"},
    5: {"pts": 45, "pulse": 450, "coins": 150_000, "harmony": 120, "duo_days": 3, "label": "+450 💓 · +150k 🌑 · 3 дн. Duo Pass"},
    6: {"pts": 65, "pulse": 600, "coins": 220_000, "harmony": 160, "label": "+600 💓 · +220k 🌑"},
    7: {"pts": 90, "pulse": 850, "coins": 320_000, "harmony": 210, "label": "+850 💓 · +320k 🌑"},
    8: {"pts": 120, "pulse": 1150, "coins": 450_000, "harmony": 280, "label": "+1 150 💓 · +450k 🌑"},
    9: {"pts": 155, "pulse": 1500, "coins": 650_000, "harmony": 360, "label": "+1 500 💓 · +650k 🌑"},
    10: {"pts": 200, "pulse": 2500, "coins": 1_200_000, "harmony": 600, "duo_days": 7, "label": "+2 500 💓 · +1.2M 🌑 · 7 дн. Duo Pass"},
}

# Дома пары
HOUSE_CATALOG: dict[str, dict[str, Any]] = {
    "studio": {
        "name": "Уютная студия",
        "emoji": "🛋",
        "sparks": 220,
        "coins": 40_000,
        "base_sparks_hr": 3,
        "bill_sparks": 45,
        "max_rooms": 2,
        "warmth": 30,
        "desc": "Стартовое гнёздышко на двоих с видом на неоновый горизонт.",
    },
    "loft": {
        "name": "Неоновый лофт",
        "emoji": "🏙",
        "sparks": 550,
        "coins": 140_000,
        "base_sparks_hr": 5,
        "bill_sparks": 90,
        "max_rooms": 3,
        "warmth": 75,
        "desc": "Панорамные окна, мягкий лунный свет и просторная гостиная.",
    },
    "cottage": {
        "name": "Загородный коттедж",
        "emoji": "🏡",
        "sparks": 1_200,
        "coins": 380_000,
        "base_sparks_hr": 8,
        "bill_sparks": 160,
        "max_rooms": 4,
        "warmth": 150,
        "desc": "Свой дворик, живой камин и уединение вдвоём.",
    },
    "villa": {
        "name": "Лунная вилла",
        "emoji": "🏛",
        "sparks": 2_800,
        "coins": 950_000,
        "base_sparks_hr": 14,
        "bill_sparks": 290,
        "max_rooms": 5,
        "warmth": 320,
        "desc": "Мраморные террасы, бассейн с подсветкой и звёздный купол.",
    },
    "citadel": {
        "name": "Звёздная резиденция",
        "emoji": "🏰",
        "sparks": 6_500,
        "coins": 2_500_000,
        "base_sparks_hr": 24,
        "bill_sparks": 520,
        "max_rooms": 6,
        "warmth": 700,
        "desc": "Резиденция высшего ранга для самых легендарных союзов.",
    },
}

ROOM_CATALOG: dict[str, dict[str, Any]] = {
    "bedroom": {"name": "Уютная спальня", "emoji": "🛏", "sparks": 140, "sparks_hr": 3, "coins_hr": 2500, "warmth": 25},
    "kitchen": {"name": "Кухня-бар", "emoji": "🍳", "sparks": 180, "sparks_hr": 4, "coins_hr": 3200, "warmth": 30},
    "lounge": {"name": "Гостиная с камином", "emoji": "🛋", "sparks": 240, "sparks_hr": 5, "coins_hr": 4500, "warmth": 40},
    "cinema": {"name": "Домашний кинозал", "emoji": "🎬", "sparks": 340, "sparks_hr": 7, "coins_hr": 6500, "warmth": 55},
    "garden": {"name": "Зимний сад", "emoji": "🌿", "sparks": 480, "sparks_hr": 10, "coins_hr": 9000, "warmth": 80},
    "spa": {"name": "СПА и терраса", "emoji": "🛁", "sparks": 720, "sparks_hr": 15, "coins_hr": 14000, "warmth": 120},
}

PET_CATALOG: dict[str, dict[str, Any]] = {
    "cat": {"name": "Шёлковый котик", "emoji": "🐱", "sparks": 150, "sparks_hr": 2, "warmth_act": 8},
    "corgi": {"name": "Верный корги", "emoji": "🐶", "sparks": 260, "sparks_hr": 3, "warmth_act": 12},
    "fox": {"name": "Полярный лисёнок", "emoji": "🦊", "sparks": 420, "sparks_hr": 5, "warmth_act": 18},
    "panda": {"name": "Бамбуковая панда", "emoji": "🐼", "sparks": 680, "sparks_hr": 7, "warmth_act": 26},
    "dragon": {"name": "Мини-дракончик", "emoji": "🐉", "sparks": 1250, "sparks_hr": 12, "warmth_act": 40},
}

GIFT_CATALOG: dict[str, dict[str, Any]] = {
    "coffee": {"name": "Утренний латте", "emoji": "☕️", "sparks": 35, "warmth": 12, "xp": 15},
    "bouquet": {"name": "Букет лунных роз", "emoji": "💐", "sparks": 90, "warmth": 32, "xp": 40},
    "plush": {"name": "Плюшевый мишка", "emoji": "🧸", "sparks": 160, "warmth": 60, "xp": 75},
    "jewelry": {"name": "Подвеска из лунита", "emoji": "💎", "sparks": 340, "warmth": 135, "xp": 160},
    "watch": {"name": "Парные хронографы", "emoji": "⌚️", "sparks": 650, "warmth": 280, "xp": 340},
    "star": {"name": "Именная звезда", "emoji": "🌠", "sparks": 1200, "warmth": 600, "xp": 750},
}

# Пакеты пополнения Пульса за Монеты (🌑)
SPARK_PACKS: dict[str, dict[str, Any]] = {
    "starter": {"label": "🥂 Медовый месяц", "sparks": 5000, "coins": 250_000, "bonus_warmth": 120, "duo_days": 7, "once": True},
    "p5k": {"label": "5 000 Пульса", "sparks": 5000, "coins": 400_000, "bonus_warmth": 40, "once": False},
    "p10k": {"label": "10 000 Пульса", "sparks": 10000, "coins": 750_000, "bonus_warmth": 90, "once": False},
    "p20k": {"label": "20 000 Пульса", "sparks": 20000, "coins": 1_400_000, "bonus_warmth": 200, "once": False},
    "p50k": {"label": "50 000 Пульса", "sparks": 50000, "coins": 3_200_000, "bonus_warmth": 550, "once": False},
}

RP_STAT_LABELS = [
    ("hug", "🤗 Обнимашки"),
    ("kiss", "😘 Поцелуи"),
    ("bite", "🫦 Укусы"),
    ("slap", "🍑 Шлёпы"),
    ("caress", "💋 Ласки"),
    ("oral", "👄 Минеты / Куни"),
    ("intimate", "🔞 Близость"),
    ("tease", "⚡️ Подколы"),
]

_TABLES_READY = False


async def ensure_rel_world_tables() -> None:
    global _TABLES_READY
    if _TABLES_READY:
        return
    await db.execute(
        """CREATE TABLE IF NOT EXISTS user_gender (
            user_id INTEGER PRIMARY KEY,
            gender TEXT NOT NULL,
            updated_at INTEGER DEFAULT 0
        )"""
    )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_world_state (
            rel_id INTEGER PRIMARY KEY,
            chat_id INTEGER DEFAULT 0,
            sparks INTEGER DEFAULT 100,
            warmth INTEGER DEFAULT 0,
            last_action_ts INTEGER DEFAULT 0,
            last_upkeep_ts INTEGER DEFAULT 0,
            starter_bought INTEGER DEFAULT 0,
            tree_bought INTEGER DEFAULT 0,
            tree_lvl INTEGER DEFAULT 0,
            tree_snow INTEGER DEFAULT 0,
            season_pts INTEGER DEFAULT 0,
            season_claimed INTEGER DEFAULT 0,
            duo_pass_until INTEGER DEFAULT 0,
            daily_bonus_ts INTEGER DEFAULT 0,
            rp_counts_json TEXT DEFAULT '{}',
            quarrel INTEGER DEFAULT 0,
            condom_off INTEGER DEFAULT 0
        )"""
    )
    for col_ddl in (
        "ALTER TABLE rel_world_state ADD COLUMN season_claimed INTEGER DEFAULT 0",
        "ALTER TABLE rel_world_state ADD COLUMN duo_pass_until INTEGER DEFAULT 0",
        "ALTER TABLE rel_world_state ADD COLUMN daily_bonus_ts INTEGER DEFAULT 0",
        "ALTER TABLE rel_world_state ADD COLUMN condom_off INTEGER DEFAULT 0",
    ):
        try:
            await db.execute(col_ddl)
        except Exception:
            pass

    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_quests (
            rel_id INTEGER NOT NULL,
            q_key TEXT NOT NULL,
            q_type TEXT NOT NULL,
            progress INTEGER DEFAULT 0,
            target INTEGER DEFAULT 4,
            reward_sparks INTEGER DEFAULT 45,
            done INTEGER DEFAULT 0,
            period_tag TEXT DEFAULT '',
            PRIMARY KEY(rel_id, q_key)
        )"""
    )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_house (
            rel_id INTEGER PRIMARY KEY,
            chat_id INTEGER DEFAULT 0,
            house_key TEXT NOT NULL,
            rooms_json TEXT DEFAULT '[]',
            vault_sparks INTEGER DEFAULT 0,
            vault_coins INTEGER DEFAULT 0,
            last_collect_ts INTEGER DEFAULT 0,
            debt_sparks INTEGER DEFAULT 0,
            next_bill_ts INTEGER DEFAULT 0,
            debt_since_ts INTEGER DEFAULT 0,
            bought_ts INTEGER DEFAULT 0
        )"""
    )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rel_id INTEGER NOT NULL,
            pet_key TEXT NOT NULL,
            name TEXT NOT NULL,
            satiety INTEGER DEFAULT 100,
            mood INTEGER DEFAULT 100,
            level INTEGER DEFAULT 1,
            xp INTEGER DEFAULT 0,
            last_tick_ts INTEGER DEFAULT 0,
            created_at INTEGER DEFAULT 0
        )"""
    )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rel_id INTEGER NOT NULL,
            actor_id INTEGER DEFAULT 0,
            event_text TEXT NOT NULL,
            ts INTEGER DEFAULT 0
        )"""
    )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_pregnancy (
            rel_id INTEGER PRIMARY KEY,
            carrier_id INTEGER NOT NULL,
            baby_name TEXT DEFAULT 'Малыш',
            baby_gender TEXT DEFAULT 'Мальчик',
            weeks INTEGER DEFAULT 1,
            started_ts INTEGER DEFAULT 0,
            last_tick_ts INTEGER DEFAULT 0,
            last_care_ts INTEGER DEFAULT 0,
            event_note TEXT DEFAULT '',
            palata INTEGER DEFAULT 0,
            prep_pts INTEGER DEFAULT 0
        )"""
    )
    for p_col in (
        "ALTER TABLE rel_pregnancy ADD COLUMN palata INTEGER DEFAULT 0",
        "ALTER TABLE rel_pregnancy ADD COLUMN prep_pts INTEGER DEFAULT 0",
    ):
        try:
            await db.execute(p_col)
        except Exception:
            pass
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_archive (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user1_id INTEGER NOT NULL,
            user2_id INTEGER NOT NULL,
            level INTEGER DEFAULT 1,
            warmth INTEGER DEFAULT 0,
            created_ts INTEGER DEFAULT 0,
            ended_ts INTEGER DEFAULT 0
        )"""
    )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS rel_family_players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rel_id INTEGER NOT NULL,
            child_user_id INTEGER NOT NULL UNIQUE,
            chat_id INTEGER DEFAULT 0,
            joined_ts INTEGER DEFAULT 0
        )"""
    )
    _TABLES_READY = True


async def get_user_gender(user_id: int) -> str | None:
    await ensure_rel_world_tables()
    row = await db.fetchone("SELECT gender FROM user_gender WHERE user_id=?", (user_id,))
    return row["gender"] if row else None


async def set_user_gender(user_id: int, gender: str) -> None:
    await ensure_rel_world_tables()
    g = "f" if str(gender).lower().startswith(("f", "ж")) else "m"
    await db.execute(
        "INSERT INTO user_gender(user_id, gender, updated_at) VALUES (?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET gender=excluded.gender, updated_at=excluded.updated_at",
        (user_id, g, int(time.time())),
    )


async def add_history(rel_id: int, actor_id: int, event_text: str) -> None:
    await ensure_rel_world_tables()
    await db.execute(
        "INSERT INTO rel_history(rel_id, actor_id, event_text, ts) VALUES (?,?,?,?)",
        (rel_id, actor_id, event_text[:300], int(time.time())),
    )


async def get_history(rel_id: int, limit: int = 15) -> list[dict]:
    await ensure_rel_world_tables()
    return await db.fetchall(
        "SELECT * FROM rel_history WHERE rel_id=? ORDER BY id DESC LIMIT ?",
        (rel_id, limit),
    )


def has_duo_pass(st: dict) -> bool:
    return int(st.get("duo_pass_until") or 0) > int(time.time())


async def grant_duo_pass(rel_id: int, days: int) -> int:
    st = await get_world_state(rel_id)
    now = int(time.time())
    cur = int(st.get("duo_pass_until") or 0)
    new_until = max(cur, now) + days * 86400
    await db.execute("UPDATE rel_world_state SET duo_pass_until=? WHERE rel_id=?", (new_until, rel_id))
    return new_until


async def get_world_state(rel_id: int, chat_id: int = 0) -> dict:
    await ensure_rel_world_tables()
    now = int(time.time())
    row = await db.fetchone("SELECT * FROM rel_world_state WHERE rel_id=?", (rel_id,))
    if not row:
        await db.execute(
            "INSERT OR IGNORE INTO rel_world_state(rel_id, chat_id, sparks, warmth, last_upkeep_ts) "
            "VALUES (?,?,?,?,?)",
            (rel_id, chat_id, 100, 0, now),
        )
        row = await db.fetchone("SELECT * FROM rel_world_state WHERE rel_id=?", (rel_id,))
    elif chat_id and int(row.get("chat_id") or 0) == 0:
        await db.execute("UPDATE rel_world_state SET chat_id=? WHERE rel_id=?", (chat_id, rel_id))
        row["chat_id"] = chat_id

    duo_active = int(row.get("duo_pass_until") or 0) > now
    daily_cost = DAILY_DUO_UPKEEP if duo_active else DAILY_BASE_UPKEEP
    row["daily_upkeep"] = daily_cost
    row["duo_active"] = duo_active

    # Суточное списание Пульса
    last_upkeep = int(row.get("last_upkeep_ts") or now)
    days_passed = (now - last_upkeep) // 86400
    if days_passed > 0:
        sparks = int(row.get("sparks") or 0)
        warmth = int(row.get("warmth") or 0)
        cost_total = days_passed * daily_cost
        quarrel = 0
        if sparks >= cost_total:
            sparks -= cost_total
        else:
            sparks = 0
            warmth = max(0, warmth - days_passed * 10)
            quarrel = 1
        new_ts = last_upkeep + days_passed * 86400
        await db.execute(
            "UPDATE rel_world_state SET sparks=?, warmth=?, last_upkeep_ts=?, quarrel=? WHERE rel_id=?",
            (sparks, warmth, new_ts, quarrel, rel_id),
        )
        row["sparks"] = sparks
        row["warmth"] = warmth
        row["last_upkeep_ts"] = new_ts
        row["quarrel"] = quarrel

    try:
        row["rp_counts"] = json.loads(row.get("rp_counts_json") or "{}")
    except Exception:
        row["rp_counts"] = {}
    return row


async def add_sparks_warmth(
    rel_id: int,
    sparks_delta: int = 0,
    warmth_delta: int = 0,
    season_delta: int = 0,
    chat_id: int = 0,
) -> dict:
    st = await get_world_state(rel_id, chat_id)
    if warmth_delta > 0 and st.get("duo_active"):
        warmth_delta = int(round(warmth_delta * 1.35))
    new_sparks = max(0, int(st.get("sparks") or 0) + sparks_delta)
    new_warmth = max(0, int(st.get("warmth") or 0) + warmth_delta)
    new_season = max(0, int(st.get("season_pts") or 0) + season_delta)
    quarrel = 0 if new_sparks >= int(st.get("daily_upkeep") or DAILY_BASE_UPKEEP) else int(st.get("quarrel") or 0)
    await db.execute(
        "UPDATE rel_world_state SET sparks=?, warmth=?, season_pts=?, quarrel=? WHERE rel_id=?",
        (new_sparks, new_warmth, new_season, quarrel, rel_id),
    )
    if warmth_delta > 0:
        await db.add_rel_xp(rel_id, max(1, warmth_delta))
    st["sparks"] = new_sparks
    st["warmth"] = new_warmth
    st["season_pts"] = new_season
    st["quarrel"] = quarrel
    return st


def _period_tags() -> tuple[str, str]:
    now_msk = datetime.now(MSK_TZ)
    day_tag = now_msk.strftime("%Y-%m-%d")
    iso_year, iso_week, _ = now_msk.isocalendar()
    week_tag = f"{iso_year}-W{iso_week:02d}"
    return day_tag, week_tag


async def get_or_reset_quests(rel_id: int) -> list[dict]:
    await ensure_rel_world_tables()
    day_tag, week_tag = _period_tags()
    defs = [
        ("daily_pair", "daily", 4, 45, day_tag),
        ("daily_rp", "daily", 10, 30, day_tag),
        ("weekly_love", "weekly", 40, 180, week_tag),
    ]
    for q_key, q_type, target, rew, ptag in defs:
        row = await db.fetchone("SELECT * FROM rel_quests WHERE rel_id=? AND q_key=?", (rel_id, q_key))
        if not row:
            await db.execute(
                "INSERT INTO rel_quests(rel_id, q_key, q_type, progress, target, reward_sparks, done, period_tag) "
                "VALUES (?,?,?,?,?,?,0,?)",
                (rel_id, q_key, q_type, 0, target, rew, ptag),
            )
        elif row.get("period_tag") != ptag:
            await db.execute(
                "UPDATE rel_quests SET progress=0, done=0, period_tag=? WHERE rel_id=? AND q_key=?",
                (ptag, rel_id, q_key),
            )
    return await db.fetchall("SELECT * FROM rel_quests WHERE rel_id=? ORDER BY q_type, q_key", (rel_id,))


async def advance_quest(rel_id: int, q_keys: list[str], inc: int = 1) -> list[tuple[str, int]]:
    await get_or_reset_quests(rel_id)
    completed: list[tuple[str, int]] = []
    for qk in q_keys:
        row = await db.fetchone("SELECT * FROM rel_quests WHERE rel_id=? AND q_key=?", (rel_id, qk))
        if not row or int(row.get("done") or 0):
            continue
        prog = min(int(row["target"]), int(row.get("progress") or 0) + inc)
        done = 1 if prog >= int(row["target"]) else 0
        await db.execute(
            "UPDATE rel_quests SET progress=?, done=? WHERE rel_id=? AND q_key=?",
            (prog, done, rel_id, qk),
        )
        if done:
            rew = int(row["reward_sparks"])
            await add_sparks_warmth(rel_id, sparks_delta=rew, warmth_delta=15, season_delta=3)
            completed.append((qk, rew))
    return completed


def _classify_rp(rp_name: str) -> str:
    low = rp_name.lower()
    if any(w in low for w in ("обнять", "прижать")):
        return "hug"
    if any(w in low for w in ("поцелов", "чмок", "засос")):
        return "kiss"
    if any(w in low for w in ("укус", "куснуть", "кусь")):
        return "bite"
    if any(w in low for w in ("шлёп", "шлеп", "потереться")):
        return "slap"
    if any(w in low for w in ("минет", "отсос", "куни")):
        return "oral"
    if any(w in low for w in ("выеб", "изнас", "связать", "кроват", "секс", "кекс")):
        return "intimate"
    if any(w in low for w in ("удар", "урыть", "ударить", "пнуть", "застрел")):
        return "tease"
    return "caress"


async def record_couple_rp(rel_id: int, actor_id: int, rp_name: str, chat_id: int = 0) -> list[tuple[str, int]]:
    st = await get_world_state(rel_id, chat_id)
    counts = dict(st.get("rp_counts") or {})
    cat = _classify_rp(rp_name)
    counts[cat] = int(counts.get(cat, 0)) + 1
    await db.execute(
        "UPDATE rel_world_state SET rp_counts_json=?, tree_snow=tree_snow+? WHERE rel_id=?",
        (json.dumps(counts, ensure_ascii=False), 1 if int(st.get("tree_bought") or 0) else 0, rel_id),
    )
    return await advance_quest(rel_id, ["daily_rp", "weekly_love"], 1)


# ---------------- БЕРЕМЕННОСТЬ (.отн секс / .отн бер) ----------------

async def get_pregnancy(rel_id: int) -> dict | None:
    await ensure_rel_world_tables()
    p = await db.fetchone("SELECT * FROM rel_pregnancy WHERE rel_id=?", (rel_id,))
    if not p:
        return None
    now = int(time.time())
    last_t = int(p.get("last_tick_ts") or now)
    # 1 реальные 20 минут = +1 неделя беременности (ускоренный чат-ритм!)
    weeks_passed = (now - last_t) // 1200
    weeks = int(p.get("weeks") or 1)
    if weeks_passed > 0 and weeks < 40:
        weeks = min(40, weeks + weeks_passed)
        ev = random.choice(PREGNANCY_EVENTS)
        await db.execute(
            "UPDATE rel_pregnancy SET weeks=?, last_tick_ts=?, event_note=? WHERE rel_id=?",
            (weeks, last_t + weeks_passed * 1200, ev, rel_id),
        )
        p["weeks"] = weeks
        p["event_note"] = ev
    return p


async def start_pregnancy(rel_id: int, carrier_id: int) -> dict:
    await ensure_rel_world_tables()
    now = int(time.time())
    gender = random.choice(["Мальчик", "Девочка"])
    default_name = random.choice(["Макс", "Лев", "Марк"] if gender == "Мальчик" else ["Алиса", "Мия", "Ева"])
    ev = PREGNANCY_EVENTS[0]
    await db.execute(
        "INSERT OR REPLACE INTO rel_pregnancy "
        "(rel_id, carrier_id, baby_name, baby_gender, weeks, started_ts, last_tick_ts, last_care_ts, event_note) "
        "VALUES (?,?,?,?,1,?,?,0,?)",
        (rel_id, carrier_id, default_name, gender, now, now, ev),
    )
    await add_history(rel_id, carrier_id, f"🤰 Наступила беременность! Ожидается {gender.lower()} ({default_name})")
    return await get_pregnancy(rel_id)


# ---------------- ЖИВЫЕ ИГРОКИ-ДЕТИ В СЕМЬЕ (.отн родить / .отн побег) ----------------

async def get_family_players(rel_id: int) -> list[dict]:
    await ensure_rel_world_tables()
    return await db.fetchall("SELECT * FROM rel_family_players WHERE rel_id=? ORDER BY id ASC", (rel_id,))


async def get_user_parent_family(child_user_id: int) -> dict | None:
    await ensure_rel_world_tables()
    return await db.fetchone("SELECT * FROM rel_family_players WHERE child_user_id=?", (child_user_id,))


# ---------------- ДОМ ПАРЫ ----------------

def _calc_house_income(house: dict, duo_active: bool = False) -> tuple[int, int, list[str]]:
    meta = HOUSE_CATALOG.get(house["house_key"], HOUSE_CATALOG["studio"])
    try:
        rooms = json.loads(house.get("rooms_json") or "[]")
    except Exception:
        rooms = []
    sparks_hr = int(meta["base_sparks_hr"])
    coins_hr = 2000
    for rk in rooms:
        rm = ROOM_CATALOG.get(rk)
        if rm:
            sparks_hr += int(rm["sparks_hr"])
            coins_hr += int(rm["coins_hr"])
    if duo_active:
        sparks_hr = int(round(sparks_hr * 1.2))
        coins_hr = int(round(coins_hr * 1.2))
    return sparks_hr, coins_hr, rooms


async def get_house(rel_id: int) -> dict | None:
    await ensure_rel_world_tables()
    h = await db.fetchone("SELECT * FROM rel_house WHERE rel_id=?", (rel_id,))
    if not h:
        return None
    st = await db.fetchone("SELECT duo_pass_until FROM rel_world_state WHERE rel_id=?", (rel_id,))
    now = int(time.time())
    duo_active = bool(st and int(st.get("duo_pass_until") or 0) > now)
    last_col = int(h.get("last_collect_ts") or now)
    elapsed_hr = max(0.0, min(48.0, (now - last_col) / 3600.0))
    sp_hr, co_hr, rooms = _calc_house_income(h, duo_active=duo_active)
    acc_sparks = int(h.get("vault_sparks") or 0) + int(elapsed_hr * sp_hr)
    acc_coins = int(h.get("vault_coins") or 0) + int(elapsed_hr * co_hr)

    next_bill = int(h.get("next_bill_ts") or (now + 7 * 86400))
    debt = int(h.get("debt_sparks") or 0)
    debt_since = int(h.get("debt_since_ts") or 0)
    meta = HOUSE_CATALOG.get(h["house_key"], HOUSE_CATALOG["studio"])
    confiscated = False
    if now >= next_bill:
        weeks_due = max(1, (now - next_bill) // (7 * 86400) + 1)
        debt += weeks_due * int(meta["bill_sparks"])
        if not debt_since:
            debt_since = next_bill
        next_bill = next_bill + weeks_due * 7 * 86400
        if debt_since and (now - debt_since) >= 14 * 86400 and debt > 0:
            await db.execute("DELETE FROM rel_house WHERE rel_id=?", (rel_id,))
            await add_history(rel_id, 0, f"🏚 Дом «{meta['name']}» конфискован за давний долг ({debt} 💓)!")
            confiscated = True
        else:
            await db.execute(
                "UPDATE rel_house SET debt_sparks=?, next_bill_ts=?, debt_since_ts=? WHERE rel_id=?",
                (debt, next_bill, debt_since, rel_id),
            )
    if confiscated:
        return None
    h["sparks_hr"] = sp_hr
    h["coins_hr"] = co_hr
    h["rooms"] = rooms
    h["pending_sparks"] = acc_sparks
    h["pending_coins"] = acc_coins
    h["debt_sparks"] = debt
    h["next_bill_ts"] = next_bill
    h["meta"] = meta
    return h


# ---------------- ПИТОМЦЫ ПАРЫ ----------------

async def get_rel_pets(rel_id: int) -> list[dict]:
    await ensure_rel_world_tables()
    rows = await db.fetchall("SELECT * FROM rel_pets WHERE rel_id=? ORDER BY id ASC", (rel_id,))
    now = int(time.time())
    out = []
    for p in rows:
        last_t = int(p.get("last_tick_ts") or now)
        hrs = max(0, (now - last_t) // 3600)
        sat = int(p.get("satiety") or 100)
        mood = int(p.get("mood") or 100)
        if hrs > 0:
            sat = max(10, sat - hrs * 4)
            mood = max(10, mood - hrs * 3)
            await db.execute(
                "UPDATE rel_pets SET satiety=?, mood=?, last_tick_ts=? WHERE id=?",
                (sat, mood, now, p["id"]),
            )
        p["satiety"] = sat
        p["mood"] = mood
        p["meta"] = PET_CATALOG.get(p["pet_key"], PET_CATALOG["cat"])
        out.append(p)
    return out


# ---------------- СВИДЕТЕЛЬСТВО О СОЮЗЕ (PNG MOXXI) ----------------

def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold else
        ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


async def _fetch_avatar(bot: Any, user_id: int, label: str, size: int = 160) -> Image.Image:
    raw = None
    try:
        photos = await bot.get_user_profile_photos(user_id, limit=1)
        if photos and photos.total_count > 0 and photos.photos:
            f = await bot.get_file(photos.photos[0][-1].file_id)
            buf = io.BytesIO()
            await bot.download_file(f.file_path, buf)
            raw = buf.getvalue()
    except Exception:
        raw = None

    if raw:
        try:
            av = Image.open(io.BytesIO(raw)).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        except Exception:
            av = None
    else:
        av = None

    if av is None:
        av = Image.new("RGBA", (size, size), (28, 22, 58, 255))
        dr = ImageDraw.Draw(av)
        for i in range(size):
            r = int(42 + 45 * (i / size))
            g = int(20 + 25 * (i / size))
            b = int(95 + 65 * (i / size))
            dr.line([(0, i), (size, i)], fill=(r, g, b, 255))
        ch = (label.strip()[:1] or "M").upper()
        fnt = _load_font(int(size * 0.44), bold=True)
        bbox = dr.textbbox((0, 0), ch, font=fnt)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        dr.text(((size - tw) // 2, (size - th) // 2 - 6), ch, fill=(246, 220, 150, 255), font=fnt)

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(av, (0, 0), mask)
    return out


async def generate_union_certificate(
    bot: Any,
    rel_id: int,
    user1_id: int,
    name1: str,
    user2_id: int,
    name2: str,
    created_ts: int,
) -> bytes:
    """Фирменное космическое Свидетельство о союзе MOXXI (JPEG)."""
    W, H = 920, 540
    img = Image.new("RGBA", (W, H), (14, 12, 32, 255))
    draw = ImageDraw.Draw(img)

    for y in range(H):
        t = y / H
        r = int(14 + 34 * t)
        g = int(13 + 12 * math.sin(t * math.pi))
        b = int(38 + 44 * (1 - t * 0.4))
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    for rad in range(260, 20, -15):
        alpha = max(2, int(22 * (1 - rad / 260)))
        gdraw.ellipse((W // 2 - rad, H // 2 - rad - 30, W // 2 + rad, H // 2 + rad - 30), fill=(195, 115, 255, alpha))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    stars = [
        (65, 65, 3), (120, 95, 2), (85, 145, 2), (170, 55, 2),
        (845, 65, 3), (790, 105, 2), (825, 150, 2), (740, 60, 2),
        (70, 470, 2), (135, 445, 3), (855, 465, 2), (785, 440, 3),
        (460, 48, 3), (320, 42, 2), (600, 42, 2),
    ]
    for sx, sy, sr in stars:
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 224, 155, 210))

    gold = (238, 198, 118, 255)
    gold_dim = (165, 128, 70, 200)
    draw.rounded_rectangle((22, 22, W - 22, H - 22), radius=24, outline=gold, width=3)
    draw.rounded_rectangle((34, 34, W - 34, H - 34), radius=18, outline=gold_dim, width=2)

    draw.ellipse((W // 2 - 22, 46, W // 2 + 22, 90), fill=(252, 216, 130, 255))
    draw.ellipse((W // 2 - 12, 42, W // 2 + 30, 84), fill=(20, 17, 45, 255))

    f_title = _load_font(33, bold=True)
    f_sub = _load_font(18, bold=False)
    f_name = _load_font(23, bold=True)
    f_quote = _load_font(15, bold=False)
    f_small = _load_font(14, bold=False)

    def center_text(y: int, txt: str, font: Any, color: tuple) -> None:
        bb = draw.textbbox((0, 0), txt, font=font)
        tw = bb[2] - bb[0]
        draw.text(((W - tw) // 2, y), txt, fill=color, font=font)

    center_text(96, "СВИДЕТЕЛЬСТВО О СОЮЗЕ", f_title, (255, 232, 178, 255))
    center_text(138, "Официальный реестр сердец · Экосистема MOXXI", f_sub, (196, 184, 235, 255))

    av1 = await _fetch_avatar(bot, user1_id, name1, 138)
    av2 = await _fetch_avatar(bot, user2_id, name2, 138)
    cx1, cx2, cy = 270, W - 270, 255

    for cx, av, nm in ((cx1, av1, name1), (cx2, av2, name2)):
        draw.ellipse((cx - 74, cy - 74, cx + 74, cy + 74), outline=gold, width=4)
        img.paste(av, (cx - 69, cy - 69), av)
        draw = ImageDraw.Draw(img)
        clean_nm = nm[:18]
        bb = draw.textbbox((0, 0), clean_nm, font=f_name)
        draw.text((cx - (bb[2] - bb[0]) // 2, cy + 84), clean_nm, fill=(255, 255, 255, 255), font=f_name)

    draw.line([(cx1 + 88, cy), (W // 2 - 42, cy), (W // 2 - 22, cy - 18), (W // 2, cy + 16), (W // 2 + 22, cy - 12), (W // 2 + 42, cy), (cx2 - 88, cy)], fill=(255, 130, 190, 235), width=3)
    draw.ellipse((W // 2 - 14, cy - 14, W // 2 + 14, cy + 14), outline=gold, width=3, fill=(32, 18, 58, 255))

    center_text(376, "«Под светом Луны две орбиты сошлись в один путь — беречь Пульс и Гармонию вместе»", f_quote, (215, 206, 240, 255))

    draw.line([(120, 418), (W - 120, 418)], fill=gold_dim, width=2)
    dt_str = datetime.fromtimestamp(created_ts, MSK_TZ).strftime("%d.%m.%Y · %H:%M МСК")
    pair_num = f"Союз #{6000000 + rel_id}"

    draw.text((130, 434), dt_str, fill=(255, 230, 175, 255), font=f_name)
    draw.text((130, 466), "Дата регистрации", fill=(160, 152, 200, 255), font=f_small)

    center_text(444, pair_num, f_sub, (255, 165, 210, 255))

    draw.text((W - 310, 434), "MOXXI · ARCHIVE", fill=(255, 230, 175, 255), font=f_name)
    draw.text((W - 310, 466), "Подтверждено печатью Луны", fill=(160, 152, 200, 255), font=f_small)

    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=92)
    return out.getvalue()
