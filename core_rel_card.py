"""Генератор 3D/HD открыток пары (Pillow) и таблица Парной Империи (rel_empire)."""
from __future__ import annotations

import asyncio
import io
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from aiogram import Bot

import db

log = logging.getLogger("moxxibot.rel_card")

MSK_TZ = timezone(timedelta(hours=3))

BG_THEMES = [
    {
        "id": 0,
        "name": "❄️ Ледяной Дворец",
        "c1": (12, 23, 52),
        "c2": (29, 78, 216),
        "c3": (14, 165, 233),
        "accent": (125, 211, 252),
        "gold": (253, 224, 71),
        "heart": (244, 63, 94),
    },
    {
        "id": 1,
        "name": "⚡ Неон Киберпанк",
        "c1": (24, 10, 48),
        "c2": (109, 40, 217),
        "c3": (219, 39, 119),
        "accent": (56, 189, 248),
        "gold": (250, 204, 21),
        "heart": (236, 72, 153),
    },
    {
        "id": 2,
        "name": "🌸 Романтический Сад",
        "c1": (39, 14, 30),
        "c2": (159, 18, 57),
        "c3": (244, 63, 94),
        "accent": (254, 205, 211),
        "gold": (253, 230, 138),
        "heart": (251, 113, 133),
    },
    {
        "id": 3,
        "name": "👑 Золотая Империя",
        "c1": (28, 20, 8),
        "c2": (120, 53, 15),
        "c3": (202, 138, 4),
        "accent": (254, 240, 138),
        "gold": (250, 204, 21),
        "heart": (239, 68, 68),
    },
]

# Парный бизнес «Неоновый Отель-Казино» (уровни 1..10)
COUPLE_BIZ_LEVELS = {
    1: {"cost": 250_000, "income": 60_000, "cap": 720_000},
    2: {"cost": 600_000, "income": 150_000, "cap": 1_800_000},
    3: {"cost": 1_500_000, "income": 360_000, "cap": 4_320_000},
    4: {"cost": 4_000_000, "income": 850_000, "cap": 10_200_000},
    5: {"cost": 10_000_000, "income": 2_000_000, "cap": 24_000_000},
    6: {"cost": 25_000_000, "income": 4_500_000, "cap": 54_000_000},
    7: {"cost": 60_000_000, "income": 9_500_000, "cap": 114_000_000},
    8: {"cost": 150_000_000, "income": 20_000_000, "cap": 240_000_000},
    9: {"cost": 350_000_000, "income": 42_000_000, "cap": 504_000_000},
    10: {"cost": 800_000_000, "income": 90_000_000, "cap": 1_080_000_000},
}

SHIELD_24H_PRICE = 50_000
_AVATAR_CACHE: dict[int, tuple[bytes | None, float]] = {}
_AVATAR_TTL = 3600.0
_EMPIRE_READY = False


async def ensure_rel_empire_table() -> None:
    global _EMPIRE_READY
    if _EMPIRE_READY:
        return
    await db.execute("""
        CREATE TABLE IF NOT EXISTS rel_empire (
            rel_id INTEGER PRIMARY KEY,
            bg_style INTEGER NOT NULL DEFAULT 0,
            biz_level INTEGER NOT NULL DEFAULT 0,
            biz_last_collect INTEGER NOT NULL DEFAULT 0,
            shield_until INTEGER NOT NULL DEFAULT 0,
            streak INTEGER NOT NULL DEFAULT 1,
            streak_day TEXT NOT NULL DEFAULT '',
            kids_last_collect INTEGER NOT NULL DEFAULT 0
        )
    """)
    _EMPIRE_READY = True


async def get_rel_empire(rel_id: int) -> dict:
    await ensure_rel_empire_table()
    row = await db.fetchone("SELECT * FROM rel_empire WHERE rel_id=?", (rel_id,))
    if not row:
        now = int(time.time())
        today = datetime.now(MSK_TZ).strftime("%Y-%m-%d")
        await db.execute(
            "INSERT OR IGNORE INTO rel_empire (rel_id, bg_style, biz_level, biz_last_collect, shield_until, streak, streak_day, kids_last_collect) "
            "VALUES (?, 0, 0, ?, 0, 1, ?, ?)",
            (rel_id, now, today, now),
        )
        row = await db.fetchone("SELECT * FROM rel_empire WHERE rel_id=?", (rel_id,))
    return dict(row) if row else {
        "rel_id": rel_id, "bg_style": 0, "biz_level": 0,
        "biz_last_collect": int(time.time()), "shield_until": 0,
        "streak": 1, "streak_day": "", "kids_last_collect": int(time.time()),
    }


async def get_user_rel_biz_bonus(user_id: int) -> tuple[float, int]:
    """Возвращает (множитель_дохода_бизнесов, лучший_уровень_пары) для игрока."""
    try:
        rels = await db.get_user_relationships(user_id)
        if not rels:
            return 1.0, 0
        best_lvl = max(int(r.get("level", 1) or 1) for r in rels)
        return round(1.0 + 0.03 * best_lvl, 2), best_lvl
    except Exception:
        return 1.0, 0


async def get_user_rel_shield_left(user_id: int) -> int:
    """Возвращает секунды до окончания общего щита пары (0 если не активен)."""
    try:
        await ensure_rel_empire_table()
        rels = await db.get_user_relationships(user_id)
        if not rels:
            return 0
        now = int(time.time())
        best = 0
        for r in rels:
            row = await db.fetchone("SELECT shield_until FROM rel_empire WHERE rel_id=?", (r["id"],))
            if row and int(row["shield_until"] or 0) > now:
                best = max(best, int(row["shield_until"]) - now)
        return best
    except Exception:
        return 0


def calc_couple_biz_accumulated(empire: dict, now: int | None = None) -> tuple[int, int, int]:
    """Возвращает (накоплено, доход_в_час, лимит_склада) парного бизнеса."""
    lvl = int(empire.get("biz_level", 0) or 0)
    if lvl <= 0:
        return 0, 0, 0
    meta = COUPLE_BIZ_LEVELS.get(min(10, lvl), COUPLE_BIZ_LEVELS[10])
    inc = meta["income"]
    cap = meta["cap"]
    now_ts = now or int(time.time())
    last = int(empire.get("biz_last_collect") or now_ts)
    elapsed = max(0, now_ts - last)
    acc = min(cap, int(inc * (elapsed / 3600.0)))
    return acc, inc, cap


async def _fetch_avatar_bytes(bot: Bot, user_id: int) -> bytes | None:
    now = time.time()
    cached = _AVATAR_CACHE.get(user_id)
    if cached and (now - cached[1]) < _AVATAR_TTL:
        return cached[0]
    try:
        photos = await asyncio.wait_for(bot.get_user_profile_photos(user_id, limit=1), timeout=2.0)
        if not photos or not photos.photos:
            _AVATAR_CACHE[user_id] = (None, now)
            return None
        file_id = photos.photos[0][-1].file_id
        tg_file = await asyncio.wait_for(bot.get_file(file_id), timeout=2.0)
        buf = io.BytesIO()
        await asyncio.wait_for(bot.download_file(tg_file.file_path, destination=buf), timeout=3.0)
        data = buf.getvalue()
        _AVATAR_CACHE[user_id] = (data, now)
        return data
    except Exception:
        _AVATAR_CACHE[user_id] = (None, now)
        return None


def _load_font(size: int, bold: bool = True):
    from PIL import ImageFont

    base = Path(__file__).resolve().parent
    candidates = [
        str(base / "assets" / ("font_bold.ttf" if bold else "font_regular.ttf")),
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _draw_heart(draw, cx: int, cy: int, scale: float, fill: tuple[int, int, int]) -> None:
    import math
    pts = []
    for deg in range(0, 360, 5):
        t = math.radians(deg)
        x = 16 * (math.sin(t) ** 3)
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * scale, cy + y * scale))
    draw.polygon(pts, fill=fill)


def _clean_text_for_ttf(s: str) -> str:
    """Убирает эмодзи вне BMP (чтобы TTF не рисовал квадратики-тофу)."""
    return "".join(ch for ch in (s or "") if ord(ch) < 0x2600).strip()


def _render_sync(
    u1_name: str,
    u2_name: str,
    av1: bytes | None,
    av2: bytes | None,
    lvl: int,
    xp: int,
    prev_xp: int,
    next_xp: int | None,
    days: int,
    streak: int,
    bg_style: int,
    ring_label: str,
) -> bytes | None:
    try:
        from PIL import Image, ImageDraw, ImageOps
    except ImportError:
        return None

    W, H = 760, 320
    th = BG_THEMES[bg_style % len(BG_THEMES)]

    # Вертикальный градиент фона
    strip = Image.new("RGBA", (1, H))
    s_px = strip.load()
    for y in range(H):
        t = y / (H - 1)
        if t < 0.5:
            k = t * 2
            c = tuple(int(th["c1"][i] + (th["c2"][i] - th["c1"][i]) * k) for i in range(3))
        else:
            k = (t - 0.5) * 2
            c = tuple(int(th["c2"][i] + (th["c3"][i] - th["c2"][i]) * k) for i in range(3))
        s_px[0, y] = (*c, 255)
    img = strip.resize((W, H), Image.Resampling.BILINEAR)

    # Отдельный слой для мягкого альфа-композитинга (без белых пятен!)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(overlay)

    # Мягкие боке-блики на фоне
    for i in range(20):
        bx = (i * 137 + 45) % W
        by = (i * 89 + 25) % H
        br = 8 + (i % 4) * 7
        ov_draw.ellipse((bx - br, by - br, bx + br, by + br), fill=(255, 255, 255, 18 + (i % 3) * 10))

    # Стеклянная внутренняя карточка
    ov_draw.rounded_rectangle((18, 18, W - 18, H - 18), radius=24, fill=(8, 12, 26, 175), outline=(255, 255, 255, 70), width=2)
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_name = _load_font(23, bold=True)
    f_sub = _load_font(16, bold=False)
    f_init = _load_font(44, bold=True)
    f_badge = _load_font(16, bold=True)

    # Шапка
    draw.text((W // 2, 42), f"MOXXI EMPIRE  •  СОЮЗ УР. {lvl}/10", font=f_title, fill=th["gold"], anchor="mm")

    # Два аватара
    clean_n1 = _clean_text_for_ttf(u1_name) or "Игрок 1"
    clean_n2 = _clean_text_for_ttf(u2_name) or "Игрок 2"
    av_centers = [(175, 134, clean_n1, av1), (W - 175, 134, clean_n2, av2)]
    R = 52
    for cx, cy, uname, av_bytes in av_centers:
        draw.ellipse((cx - R - 4, cy - R - 4, cx + R + 4, cy + R + 4), fill=(*th["accent"], 240))
        placed = False
        if av_bytes:
            try:
                with Image.open(io.BytesIO(av_bytes)) as raw_av:
                    raw_av = ImageOps.fit(raw_av.convert("RGBA"), (R * 2, R * 2), Image.Resampling.LANCZOS)
                    mask = Image.new("L", (R * 2, R * 2), 0)
                    ImageDraw.Draw(mask).ellipse((0, 0, R * 2 - 1, R * 2 - 1), fill=255)
                    img.paste(raw_av, (cx - R, cy - R), mask)
                    placed = True
            except Exception:
                placed = False
        if not placed:
            draw.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(*th["c2"], 255))
            letter = (uname[:1] or "?").upper()
            draw.text((cx, cy), letter, font=f_init, fill=(255, 255, 255, 255), anchor="mm")

        draw.text((cx, 206), uname[:15], font=f_name, fill=(255, 255, 255, 255), anchor="mm")

    # Соединяющая линия + сердце в центре
    draw.line((240, 134, 330, 134), fill=(255, 255, 255, 135), width=3)
    draw.line((W - 330, 134, W - 240, 134), fill=(255, 255, 255, 135), width=3)
    _draw_heart(draw, W // 2, 132, 2.0, th["heart"])

    clean_ring = _clean_text_for_ttf(ring_label)
    if clean_ring:
        draw.text((W // 2, 180), f"Кольцо: {clean_ring}", font=f_badge, fill=th["gold"], anchor="mm")

    # Прогресс-бар любви внизу (альфа-слой на тёмном треке)
    bar_x1, bar_y1, bar_x2, bar_y2 = 64, 240, W - 64, 256
    bar_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    b_draw = ImageDraw.Draw(bar_layer)
    b_draw.rounded_rectangle((bar_x1, bar_y1, bar_x2, bar_y2), radius=8, fill=(255, 255, 255, 42))
    if next_xp and next_xp > prev_xp:
        ratio = max(0.04, min(1.0, (xp - prev_xp) / (next_xp - prev_xp)))
        prog_txt = f"{xp:,} / {next_xp:,} XP".replace(",", " ")
    else:
        ratio = 1.0
        prog_txt = f"{xp:,} XP (MAX)".replace(",", " ")
    fill_x2 = int(bar_x1 + (bar_x2 - bar_x1) * ratio)
    b_draw.rounded_rectangle((bar_x1, bar_y1, fill_x2, bar_y2), radius=8, fill=(*th["gold"], 245))
    img = Image.alpha_composite(img, bar_layer)
    draw = ImageDraw.Draw(img)

    footer = f"Вместе: {days} дн.   •   Огонёк: {streak} дн.   •   {prog_txt}"
    draw.text((W // 2, 280), footer, font=f_sub, fill=(235, 242, 255, 240), anchor="mm")

    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=92, optimize=True)
    return out.getvalue()


async def render_couple_card_png(
    bot: Bot,
    u1_id: int,
    u1_name: str,
    u2_id: int,
    u2_name: str,
    rel: dict,
    ring_label: str,
    empire: dict,
    days: int,
) -> bytes | None:
    av1, av2 = await asyncio.gather(
        _fetch_avatar_bytes(bot, u1_id),
        _fetch_avatar_bytes(bot, u2_id),
    )
    lvl = int(rel.get("level", 1) or 1)
    xp = int(rel.get("xp", 0) or 0)
    prev_xp = db.REL_LEVELS.get(lvl, 0)
    next_xp = db.REL_LEVELS.get(lvl + 1)
    streak = int(empire.get("streak", 1) or 1)
    bg_style = int(empire.get("bg_style", 0) or 0)
    return await asyncio.to_thread(
        _render_sync,
        u1_name, u2_name, av1, av2,
        lvl, xp, prev_xp, next_xp,
        days, streak, bg_style, ring_label,
    )
