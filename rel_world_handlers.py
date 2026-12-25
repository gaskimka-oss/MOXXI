"""Обработчики Мира отношений MOXXI:
Пульс (💓), Гармония (🌸), Duo Pass (💠), Сезон 1-10, Дом с копилкой,
Улица, Питомцы, Подарки, Задания, Ёлка пары, Секс и Контрацепция (отн секс / отн презик),
Беременность и Палата (отн бер), Живая семья (отн родить / отн побег),
Примирение (отн мир), Архив (отн кт), История (отн история), Пол (мойпол),
Команды (отн команды) и Свидетельство.
"""
from __future__ import annotations

import html
import json
import random
import time

from aiogram import Bot, F, Router
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import db
from core_registry import Cmd
from core_resolve import human_period, resolve_target
from core_rel_world import (
    DAILY_BASE_UPKEEP,
    DAILY_DUO_UPKEEP,
    DUO_PASS_COINS,
    DUO_PASS_PULSE,
    GIFT_CATALOG,
    HOUSE_CATALOG,
    PET_CATALOG,
    PREGNANCY_EVENTS,
    ROOM_CATALOG,
    SEASON_REWARDS,
    SPARK_PACKS,
    UNION_TITLES,
    add_history,
    add_sparks_warmth,
    ensure_rel_world_tables,
    generate_union_certificate,
    get_family_players,
    get_history,
    get_house,
    get_or_reset_quests,
    get_pregnancy,
    get_rel_pets,
    get_user_gender,
    get_user_parent_family,
    get_world_state,
    grant_duo_pass,
    record_couple_rp,
    set_user_gender,
    start_pregnancy,
)
from utils import mention, mention_id

world_router = Router(name="rel_world")
S_REL = 20


def _back_kb(rel_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")],
    ])


async def _show_panel(msg: Message, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    if getattr(msg, "photo", None):
        await msg.answer(text, reply_markup=kb, disable_web_page_preview=True)
        return
    try:
        await msg.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except Exception as e:
        if "message is not modified" in str(e).lower():
            return
        await msg.answer(text, reply_markup=kb, disable_web_page_preview=True)


async def _active_rel(user_id: int) -> dict | None:
    rels = await db.get_user_relationships(user_id)
    if not rels:
        return None
    idx = await db.get_active_rel_idx(user_id)
    if 1 <= idx <= len(rels):
        return rels[idx - 1]
    return rels[0]


def _other_id(rel: dict, uid: int) -> int:
    return rel["user2_id"] if rel["user1_id"] == uid else rel["user1_id"]


# ================== ПОЛ (мойпол) ==================

@world_router.message(Cmd("мойпол", "мой пол", "выбрать пол", "пол", section=S_REL,
                         usage="мойпол", desc="Выбрать или сменить свой пол для союза и РП"))
async def cmd_my_gender(message: Message, **kw):
    g = await get_user_gender(message.from_user.id)
    cur = "🚹 Мужской" if g == "m" else ("🚺 Женский" if g == "f" else "Не выбран")
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🚹 Мужской", callback_data=f"rel_w:setgen:m:0:{message.from_user.id}"),
        InlineKeyboardButton(text="🚺 Женский", callback_data=f"rel_w:setgen:f:0:{message.from_user.id}"),
    ]])
    await message.reply(
        f"💞 <b>Выбор пола</b>\n\n"
        f"Текущий выбор: <b>{cur}</b>\n"
        f"От него зависят формулировки действий и оформление вашей пары.",
        reply_markup=kb,
    )


# ================== отн команды / список / действия / история / кт / мир ==================

@world_router.message(Cmd("отн команды", "отн хелп", "отн помощь", "отн справка", section=S_REL,
                         usage="отн команды", desc="Все команды системы отношений MOXXI"))
async def cmd_rel_commands(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    back_id = rel["id"] if rel else 0
    txt, kb = render_help_panel(back_id)
    await message.reply(txt, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн список", "пары беседы", section=S_REL,
                         usage="отн список", desc="Список всех пар в этой беседе"))
async def cmd_rel_chat_list(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    back_id = rel["id"] if rel else 0
    txt, kb = await render_chat_pairs_panel(message.chat.id, back_id)
    await message.reply(txt, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн действия", "действия отн", section=S_REL,
                         usage="отн действия", desc="Романтические действия союза с наградой в Пульсе"))
async def cmd_rel_actions_list(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("✨ Сначала создайте пару: <code>отн запрос @ник</code>")
    txt, kb = await render_actions_panel(rel, message.from_user.id)
    await message.reply(txt, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн история", "история пары", "история отн", section=S_REL,
                         usage="отн история", desc="История событий, покупок и Пульса вашего союза"))
async def cmd_rel_history_cmd(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("📖 Сначала создайте пару: <code>отн запрос @ник</code>")
    rows = await get_history(rel["id"], 20)
    if not rows:
        txt = "📖 <b>История союза</b>\n\nСобытий пока немного — развивайте союз, покупайте дом и дарите подарки!"
    else:
        lines = ["📖 <b>История вашего союза:</b>\n"]
        for r in rows:
            dt = time.strftime("%d.%m %H:%M", time.localtime(int(r["ts"] or 0)))
            lines.append(f"• <code>{dt}</code> — {html.escape(r['event_text'])}")
        txt = "\n".join(lines)
    await message.reply(txt, reply_markup=_back_kb(rel["id"]))


@world_router.message(Cmd("отн кт", "отн архив", "бывшие отн", section=S_REL,
                         usage="отн кт", desc="Архив прошлых союзов и перепривязка беседы"))
async def cmd_rel_kt_archive(message: Message, **kw):
    await ensure_rel_world_tables()
    me_id = message.from_user.id
    cutoff = int(time.time()) - 30 * 86400
    rows = await db.fetchall(
        "SELECT * FROM rel_archive WHERE (user1_id=? OR user2_id=?) AND ended_ts >= ? ORDER BY id DESC LIMIT 10",
        (me_id, me_id, cutoff),
    )
    cur_rel = await _active_rel(me_id)
    if cur_rel:
        await db.execute("UPDATE rel_world_state SET chat_id=? WHERE rel_id=?", (message.chat.id, cur_rel["id"]))

    if not rows:
        return await message.reply(
            "🗂 <b>Архив прошлых союзов (за 30 дней) пуст.</b>\n"
            + ("✅ <i>Текущий союз привязан к этой беседе.</i>" if cur_rel else "")
        )
    lines = ["🗂 <b>Архив расторгнутых союзов (30 дн.):</b>\n"]
    for i, r in enumerate(rows, 1):
        other = r["user2_id"] if r["user1_id"] == me_id else r["user1_id"]
        ou = await db.get_user(other)
        oname = (ou["first_name"] if ou else None) or str(other)
        d_end = time.strftime("%d.%m.%Y", time.localtime(int(r["ended_ts"] or 0)))
        lines.append(f"<b>{i}.</b> 💔 С {mention_id(other, oname)} · Ур.{r['level']} · 🌸 {r['warmth']} (до {d_end})")
    if cur_rel:
        lines.append("\n✅ <i>Текущий союз перепривязан к этой беседе.</i>")
    await message.reply("\n".join(lines), disable_web_page_preview=True)


@world_router.message(Cmd("отн мир", "отн мириться", "отн примирение", "помириться", section=S_REL,
                         usage="отн мир", desc="Помириться в паре и снять ссору"))
async def cmd_rel_peace(message: Message, **kw):
    me_id = message.from_user.id
    rel = await _active_rel(me_id)
    if not rel:
        return await message.reply("🕊 Сначала создайте пару: <code>отн запрос @ник</code>")
    st = await get_world_state(rel["id"], message.chat.id)
    in_quarrel = bool(st.get("quarrel")) or bool(rel.get("offended_by"))
    if not in_quarrel and int(st["sparks"]) >= DAILY_BASE_UPKEEP:
        return await message.reply("💗 В вашей паре и так всё спокойно, ссоры нет!")

    # Снимаем обиду и пополняем минимальный Пульс при ссоре
    if rel.get("offended_by"):
        await db.execute("UPDATE relationships SET offended_by=0, soothe_points=0 WHERE id=?", (rel["id"],))
    add_p = max(0, 30 - int(st["sparks"]))
    await db.execute("UPDATE rel_world_state SET quarrel=0 WHERE rel_id=?", (rel["id"],))
    if add_p > 0:
        await add_sparks_warmth(rel["id"], sparks_delta=add_p, warmth_delta=10, chat_id=message.chat.id)
    await add_history(rel["id"], me_id, "🕊 Пара помирилась (ссор больше нет)")
    other_id = _other_id(rel, me_id)
    ou = await db.get_user(other_id)
    oname = (ou["first_name"] if ou else None) or str(other_id)
    await message.reply(
        f"🕊 <b>Мир восстановлен!</b>\n\n"
        f"{mention(message.from_user)} и {mention_id(other_id, oname)} помирились.\n"
        f"💓 Текущий Пульс: <b>{int(st['sparks']) + add_p}</b> · Не забывайте поддерживать активность парой!"
    )


# ================== отн презик / отн секс / отн бер (БЕРЕМЕННОСТЬ) ==================

@world_router.message(Cmd("отн презик", "отн презерватив", "отн защита", section=S_REL,
                         usage="отн презик", desc="Снять или надеть защиту перед близостью (отн секс)"))
async def cmd_rel_condom(message: Message, **kw):
    me_id = message.from_user.id
    rel = await _active_rel(me_id)
    if not rel:
        return await message.reply("🛡 Сначала создайте пару: <code>отн запрос @ник</code>")
    st = await get_world_state(rel["id"], message.chat.id)
    new_val = 0 if int(st.get("condom_off") or 0) else 1
    await db.execute("UPDATE rel_world_state SET condom_off=? WHERE rel_id=?", (new_val, rel["id"]))
    if new_val == 1:
        await add_history(rel["id"], me_id, "🔥 Контрацепция снята (отн презик)")
        await message.reply(
            "🔥 <b>Защита снята!</b>\n\n"
            "Теперь команда <code>отн секс</code> с вероятностью <b>35–55%</b> может привести к беременности (<code>отн бер</code>).\n"
            "<i>Надеть обратно: снова напишите <code>отн презик</code>.</i>"
        )
    else:
        await add_history(rel["id"], me_id, "🛡 Контрацепция включена (отн презик)")
        await message.reply(
            "🛡 <b>Защита надета!</b>\n\n"
            "Команда <code>отн секс</code> теперь приносит только 💓 Пульс и 🌸 Гармонию без риска беременности."
        )


@world_router.message(Cmd("отн секс", "отн кекс", "отн пошалить", "отн близость", section=S_REL,
                         usage="отн секс", desc="Близость с половинкой (шанс завести ребёнка без защиты)"))
async def cmd_rel_sex(message: Message, bot: Bot, **kw):
    me_id = message.from_user.id
    rel = await _active_rel(me_id)
    if not rel:
        return await message.reply("💞 Сначала вступите в отношения: <code>отн запрос @ник</code>")
    if rel.get("offended_by") == _other_id(rel, me_id):
        return await message.reply("💔 Половинка сейчас обижена на вас! Помиритесь: <code>отн мир</code>.")
    cd_left = await db.get_rel_cooldown_left(rel["id"], me_id, "rel_sex", 1800)
    if cd_left > 0:
        return await message.reply(f"⏳ Восстановите силы! Повторить можно через <b>{human_period(cd_left)}</b>.")

    st = await get_world_state(rel["id"], message.chat.id)
    condom_off = int(st.get("condom_off") or 0) == 1
    other_id = _other_id(rel, me_id)
    ou = await db.get_user(other_id)
    oname = (ou["first_name"] if ou else None) or str(other_id)

    status_hint = (
        "🔥 Защита сейчас <b>СНЯТА</b> (<code>отн презик</code>) — возможна беременность."
        if condom_off else
        "🛡 Защита сейчас <b>ВКЛЮЧЕНА</b> (чтобы снять — напишите <code>отн презик</code> или выберите вариант без защиты ниже)."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 Да (без защиты)", callback_data=f"rel_w:sex_yes_raw:{rel['id']}:{me_id}:{other_id}")],
        [InlineKeyboardButton(text="🛡 Да (с защитой)", callback_data=f"rel_w:sex_yes_safe:{rel['id']}:{me_id}:{other_id}")],
        [InlineKeyboardButton(text="🙅‍♀️ Не сейчас", callback_data=f"rel_w:sex_no:{rel['id']}:{me_id}:{other_id}")],
    ])
    await message.reply(
        f"🫦 {mention_id(other_id, oname)}, {mention(message.from_user)} зовёт тебя уединиться!\n\n"
        f"{status_hint}",
        reply_markup=kb,
    )


@world_router.message(Cmd("отн бер", "отн беременность", "беременность", "отн роды", section=S_REL,
                         usage="отн бер [имя Имя]", desc="Статус беременности, палата, УЗИ, выбор имени и роды"))
async def cmd_rel_pregnancy(message: Message, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await _active_rel(me_id)
    if not rel:
        return await message.reply("🤰 Сначала создайте пару: <code>отн запрос @ник</code>")
    preg = await get_pregnancy(rel["id"])
    clean_args = (args or "").strip()
    if clean_args.lower().startswith("имя "):
        if not preg:
            return await message.reply("🤰 Беременности сейчас нет. Снимите защиту (<code>отн презик</code>) и используйте <code>отн секс</code>!")
        new_name = clean_args[4:].strip()[:24]
        if len(new_name) < 2:
            return await message.reply("⚠️ Укажите имя от 2 символов: <code>отн бер имя Алиса</code>")
        await db.execute("UPDATE rel_pregnancy SET baby_name=? WHERE rel_id=?", (new_name, rel["id"]))
        await message.reply(f"✏️ Имя будущего малыша изменено на <b>{html.escape(new_name)}</b>!")
        preg = await get_pregnancy(rel["id"])

    txt, kb = await render_pregnancy_panel(rel, preg)
    await message.reply(txt, reply_markup=kb, disable_web_page_preview=True)


# ================== отн родить [@ник] / отн побег ==================

@world_router.message(Cmd("отн родить", "усыновить", "пригласить в семью", section=S_REL,
                         usage="отн родить @ник", desc="Пригласить участника чата стать вашим ребёнком в рб"))
async def cmd_rel_adopt_player(message: Message, bot: Bot, args: str = "", **kw):
    me_id = message.from_user.id
    rel = await _active_rel(me_id)
    if not rel:
        return await message.reply("👶 Сначала создайте пару: <code>отн запрос @ник</code>")
    uid, name, _ = await resolve_target(message, args, bot)
    if not uid:
        return await message.reply(
            "👶 <b>Пригласить человека в семью</b>\n\n"
            "Ответьте на сообщение участника командой <code>отн родить</code> или напишите <code>отн родить @ник</code>."
        )
    if uid in (rel["user1_id"], rel["user2_id"]):
        return await message.reply("😅 Нельзя усыновить себя или свою половинку!")
    cur_fam = await get_user_parent_family(uid)
    if cur_fam:
        return await message.reply(f"⚠️ {mention_id(uid, name)} уже состоит ребёнком в другой семье!")

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="👶 Да, вступить в семью!", callback_data=f"rel_w:adopt_yes:{rel['id']}:{uid}"),
        InlineKeyboardButton(text="🚫 Отказаться", callback_data=f"rel_w:adopt_no:{rel['id']}:{uid}"),
    ]])
    await message.reply(
        f"🍼 {mention_id(uid, name)}, {mention(message.from_user)} и его половинка приглашают тебя стать ребёнком их семьи!\n"
        f"<i>Потом можно выйти командой <code>отн побег</code>.</i>",
        reply_markup=kb,
    )


@world_router.message(Cmd("отн побег", "побег из семьи", section=S_REL,
                         usage="отн побег", desc="Уйти из семьи, где вы являетесь ребёнком"))
async def cmd_rel_runaway(message: Message, **kw):
    me_id = message.from_user.id
    fam = await get_user_parent_family(me_id)
    if not fam:
        return await message.reply("🏡 Вы не числитесь ребёнком ни в одной семье.")
    await db.execute("DELETE FROM rel_family_players WHERE child_user_id=?", (me_id,))
    await add_history(fam["rel_id"], me_id, f"🏃 {message.from_user.first_name} сбежал(а) из семьи")
    await message.reply("🏃 Вы сбежали из семьи и снова свободны!")


# ================== ПРЯМОЕ РП ПАРЫ (отн обнять / поцеловать / кусь / шлёп) ==================

@world_router.message(Cmd("отн обнять", "отн поцеловать", "отн кусь", "отн укусить",
                         "отн шлеп", "отн шлёп", "отн погладить", section=S_REL,
                         usage="отн обнять", desc="Быстрое РП-действие со своей половинкой"))
async def cmd_rel_shortcut_rp(message: Message, **kw):
    me_id = message.from_user.id
    rel = await _active_rel(me_id)
    if not rel:
        return await message.reply("💞 Сначала создайте пару: <code>отн запрос @ник</code>")
    raw = (message.text or "").strip().lstrip("!./").lower()
    act = raw.replace("отн", "", 1).strip()
    map_act = {
        "обнять": ("🤗", "нежно обнимает"),
        "поцеловать": ("😘", "сладко целует"),
        "кусь": ("🫦", "игриво кусает"),
        "укусить": ("🫦", "игриво кусает"),
        "шлеп": ("🍑", "шлёпает"),
        "шлёп": ("🍑", "шлёпает"),
        "погладить": ("💆", "ласково гладит по голове"),
    }
    emoji, verb = map_act.get(act, ("💞", "нежно касается"))
    other_id = _other_id(rel, me_id)
    ou = await db.get_user(other_id)
    oname = (ou["first_name"] if ou else None) or str(other_id)
    await add_sparks_warmth(rel["id"], sparks_delta=10, warmth_delta=8, season_delta=1, chat_id=message.chat.id)
    done_q = await record_couple_rp(rel["id"], me_id, act, message.chat.id)
    note = "".join(f"\n🎯 <b>Задание выполнено!</b> +{r} 💓" for _, r in done_q)
    await message.reply(
        f"{emoji} {mention(message.from_user)} {verb} {mention_id(other_id, oname)}!\n"
        f"💓 Пульс: <b>+10</b> · 🌸 Гармония: <b>+8</b>{note}"
    )


# ================== БЫСТРЫЕ КОМАНДЫ РАЗДЕЛОВ ==================

@world_router.message(Cmd("отн дом", "дом пары", "мой дом", "дом", section=S_REL,
                         usage="отн дом", desc="Открыть дом союза и копилку"))
async def cmd_rel_house(message: Message, **kw):
    if (kw.get("args") or "").strip() and not kw.get("had_prefix", False):
        return
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("🏠 Сначала создайте пару: <code>отн запрос @ник</code>")
    text, kb = await render_house_panel(rel["id"], message.chat.id)
    await message.reply(text, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн питомцы", "питомцы пары", "питомец пары", "питомцы", section=S_REL,
                         usage="отн питомцы", desc="Открыть питомцев пары"))
async def cmd_rel_pets(message: Message, **kw):
    if (kw.get("args") or "").strip() and not kw.get("had_prefix", False):
        return
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("🐾 Сначала создайте пару: <code>отн запрос @ник</code>")
    text, kb = await render_pets_panel(rel["id"], message.chat.id)
    await message.reply(text, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн задания", "задания пары", section=S_REL,
                         usage="отн задания", desc="Ежедневные и недельные задания пары"))
async def cmd_rel_quests(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("📝 Сначала создайте пару: <code>отн запрос @ник</code>")
    text, kb = await render_quests_panel(rel["id"], message.chat.id)
    await message.reply(text, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн подарки", "подарки пары", section=S_REL,
                         usage="отн подарки", desc="Подарки для половинки"))
async def cmd_rel_gifts(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("🎁 Сначала создайте пару: <code>отн запрос @ник</code>")
    text, kb = await render_gifts_panel(rel["id"], message.chat.id)
    await message.reply(text, reply_markup=kb, disable_web_page_preview=True)


@world_router.message(Cmd("отн елка", "отн ёлка", "ёлка пары", "елка пары", section=S_REL,
                         usage="отн ёлка", desc="Новогодняя ёлка вашей пары"))
async def cmd_rel_tree(message: Message, **kw):
    rel = await _active_rel(message.from_user.id)
    if not rel:
        return await message.reply("🎄 Сначала создайте пару: <code>отн запрос @ник</code>")
    text, kb = await render_tree_panel(rel["id"], message.chat.id)
    await message.reply(text, reply_markup=kb, disable_web_page_preview=True)


# ================== РЕНДЕР ПАНЕЛЕЙ ==================

async def render_actions_panel(rel: dict, viewer_id: int) -> tuple[str, InlineKeyboardMarkup]:
    from h_relations import REL_ACTIONS
    lines = [f"✨ <b>Действия пары (Уровень союза: {rel['level']}):</b>\n"]
    for k, (name, emoji, xp, cost, cd, lvl, _) in REL_ACTIONS.items():
        status = "✅" if rel["level"] >= lvl else f"🔒 Ур.{lvl}"
        left = await db.get_rel_cooldown_left(rel["id"], viewer_id, k, cd)
        cd_s = f"⏳ {human_period(left)}" if left > 0 else "🟢 готово"
        lines.append(f"{status} {emoji} <b>{name}</b> (+{max(12, xp + 10)} 💓, +{xp} 🌸) — {cd_s}")
    lines.append("\n💡 <i>Также доступны команды:</i> <code>отн секс</code>, <code>отн презик</code>, <code>отн обнять</code>, <code>отн кусь</code>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💋 Ласка (+💓 +🌸)", callback_data=f"rel_qact:kiss:{rel['id']}"),
            InlineKeyboardButton(text="🤗 Обнять (+💓 +🌸)", callback_data=f"rel_qact:hug:{rel['id']}"),
        ],
        [
            InlineKeyboardButton(text="💐 Цветы (+💓 +🌸)", callback_data=f"rel_qact:flowers:{rel['id']}"),
            InlineKeyboardButton(text="☕️ Свидание (+💓 +🌸)", callback_data=f"rel_qact:date:{rel['id']}"),
        ],
        [InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel['id']}")],
    ])
    return "\n".join(lines), kb


async def render_pregnancy_panel(rel: dict, preg: dict | None) -> tuple[str, InlineKeyboardMarkup]:
    rel_id = rel["id"]
    if not preg:
        text = (
            "🤰 <b>Беременность и рождение малыша</b>\n\n"
            "Сейчас беременности нет.\n"
            "Чтобы завести собственного малыша в паре — снимите защиту (<code>отн презик</code>) и напишите <code>отн секс</code>.\n"
            "А чтобы пригласить в семью реального участника чата — <code>отн родить @ник</code>."
        )
        return text, _back_kb(rel_id)

    weeks = int(preg.get("weeks") or 1)
    bar_fill = max(1, round(weeks / 4))
    bar = "🟣" * bar_fill + "⚪️" * (10 - bar_fill)
    note = preg.get("event_note") or PREGNANCY_EVENTS[0]
    palata_s = "✅ Оплачена (автоуход вкл)" if int(preg.get("palata") or 0) else "Не оплачена (350 💓)"
    prep_pts = int(preg.get("prep_pts") or 0)
    text = (
        f"🤰 <b>Ожидание малыша · Неделя {weeks} из 40</b>\n"
        f"[{bar}]\n\n"
        f"👶 <b>Пол (УЗИ):</b> {preg['baby_gender']}\n"
        f"✏️ <b>Выбранное имя:</b> <b>{html.escape(preg['baby_name'])}</b>\n"
        f"🏥 <b>Палата / автоуход:</b> {palata_s}\n"
        f"📚 <b>Подготовка (дар малыша):</b> {prep_pts} очк.\n"
        f"📝 <b>Событие:</b> <i>{html.escape(note)}</i>\n\n"
        f"💡 <i>Сменить имя: <code>отн бер имя Алиса</code></i>"
    )
    kb_rows = [
        [
            InlineKeyboardButton(text="🤲 Погладить (+2 нед.)", callback_data=f"rel_w:preg_pet:{rel_id}"),
            InlineKeyboardButton(text="🍓 Вкусняшка (30💓, +3 нед.)", callback_data=f"rel_w:preg_feed:{rel_id}"),
        ],
        [
            InlineKeyboardButton(text="📚 Занятия (50💓, +дар)", callback_data=f"rel_w:preg_prep:{rel_id}"),
            InlineKeyboardButton(text="🩺 УЗИ (120💓, +5 нед.)", callback_data=f"rel_w:preg_uzi:{rel_id}"),
        ],
    ]
    if not int(preg.get("palata") or 0):
        kb_rows.append([InlineKeyboardButton(text="🏥 Взять палату и автоуход (350💓)", callback_data=f"rel_w:preg_palata:{rel_id}")])
    if weeks >= 40:
        kb_rows.append([InlineKeyboardButton(text="👶 Принять роды! (Создать в рб)", callback_data=f"rel_w:preg_birth:{rel_id}")])
    kb_rows.append([InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")])
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


async def render_season_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    pts = int(st.get("season_pts") or 0)
    claimed = int(st.get("season_claimed") or 0)
    lines = [
        f"🏆 <b>Сезон союза MOXXI</b>",
        f"✨ Ваши очки сезона: <b>{pts}</b> · Забрано наград: <b>{claimed}/10</b>\n",
    ]
    next_lvl = claimed + 1 if claimed < 10 else 0
    for lvl, meta in SEASON_REWARDS.items():
        mark = "✅" if lvl <= claimed else ("🎁" if pts >= meta["pts"] else "🔒")
        lines.append(f"{mark} <b>Ур. {lvl}</b> ({meta['pts']} очк.) — {meta['label']}")

    kb_rows = []
    if next_lvl and pts >= SEASON_REWARDS[next_lvl]["pts"]:
        kb_rows.append([InlineKeyboardButton(text=f"🎁 Забрать награду Ур. {next_lvl}!", callback_data=f"rel_w:season_claim:{rel_id}")])
    kb_rows.append([InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb_rows)


async def render_duo_pass_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    until = int(st.get("duo_pass_until") or 0)
    now = int(time.time())
    status_s = f"🟢 Активен (осталось {human_period(until - now)})" if until > now else "⚪️ Не активирован"
    text = (
        f"💠 <b>MOXXI Duo Pass — Премиум союза</b>\n\n"
        f"Статус: <b>{status_s}</b>\n\n"
        f"<b>Что даёт Duo Pass обоим партнёрам:</b>\n"
        f"• 📉 Расход Пульса снижен в 3 раза (<b>5 💓/сутки</b> вместо 15)\n"
        f"• 🕊 При ссоре <b>3 дня</b> на примирение вместо 24 часов\n"
        f"• 🌸 <b>+35% Гармонии</b> со всех действий и подарков\n"
        f"• 🏠 <b>+20% к доходу</b> Дома и комнат пары\n\n"
        f"⏳ Продлить на <b>7 дней</b>:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"💠 За {DUO_PASS_COINS//1000}k 🌑", callback_data=f"rel_w:duo_c:{rel_id}"),
            InlineKeyboardButton(text=f"💓 За {DUO_PASS_PULSE} Пульса", callback_data=f"rel_w:duo_p:{rel_id}"),
        ],
        [InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")],
    ])
    return text, kb


async def render_quests_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    quests = await get_or_reset_quests(rel_id)
    st = await get_world_state(rel_id, chat_id)
    q_meta = {
        "daily_pair": ("1", "Вдвоём", "пара делает действия в отн"),
        "daily_rp": ("2", "Нежности", "сделайте 10 РП-действий с половинкой"),
        "weekly_love": ("3", "Неделя любви", "сделайте 40 действий пары или РП"),
    }
    daily_lines, weekly_lines = [], []
    for q in quests:
        num, title, desc = q_meta.get(q["q_key"], ("•", q["q_key"], ""))
        mark = "✅" if q["done"] else "🔄"
        line = (
            f"{num} {mark} <b>{title}:</b> {desc} — "
            f"<code>{q['progress']} / {q['target']}</code> · <b>{q['reward_sparks']} 💓</b>"
        )
        if q["q_type"] == "daily":
            daily_lines.append(line)
        else:
            weekly_lines.append(line)

    text = (
        f"📝 <b>Задания пары</b>\n"
        f"💓 Пульс: <b>{st['sparks']:,}</b> · 🌸 Гармония: <b>{st['warmth']:,}</b>\n\n"
        f"<b>Сегодня</b> · <i>обновление в 00:00 МСК</i>\n"
        + "\n".join(daily_lines)
        + "\n\n<b>Неделя</b> · <i>обновление в понедельник</i>\n"
        + "\n".join(weekly_lines)
        + "\n\n<i>Награда начисляется автоматически при выполнении!</i>"
    ).replace(",", " ")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔄 Обновить", callback_data=f"rel_w:quests:{rel_id}"),
            InlineKeyboardButton(text="✨ Действия", callback_data=f"rel_w:acts:{rel_id}"),
        ],
        [InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")],
    ])
    return text, kb


async def render_house_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    h = await get_house(rel_id)
    if not h:
        lines = [
            f"🏠 <b>Дом пары</b>\n",
            f"Дом приносит Пульс 💓 и Монеты 🌑 каждый час: каждая комната увеличивает доход копилки и даёт Гармонию 🌸.\n",
            f"Раз в неделю приходит счёт за содержание. Неоплаченный счёт уходит в долг.\n",
            f"💓 Сейчас у пары: <b>{st['sparks']:,} Пульса</b>\n",
        ]
        kb_rows = []
        for hk, hm in HOUSE_CATALOG.items():
            lines.append(
                f"{hm['emoji']} <b>{hm['name']}</b> — <b>{hm['sparks']:,} 💓</b> (или {hm['coins']:,} 🌑)\n"
                f"   <i>+{hm['base_sparks_hr']} 💓/ч · до {hm['max_rooms']} комнат · счёт {hm['bill_sparks']} 💓/нед</i>"
            )
            kb_rows.append([
                InlineKeyboardButton(
                    text=f"{hm['emoji']} {hm['name']} ({hm['sparks']}💓)",
                    callback_data=f"rel_w:hbuy_s:{rel_id}:{hk}",
                ),
                InlineKeyboardButton(
                    text=f"За {hm['coins']//1000}k 🌑",
                    callback_data=f"rel_w:hbuy_c:{rel_id}:{hk}",
                ),
            ])
        kb_rows.append([
            InlineKeyboardButton(text="🏘 Улица беседы", callback_data=f"rel_w:street:{rel_id}"),
            InlineKeyboardButton(text="🔙 В меню", callback_data=f"rel_ui:main:{rel_id}"),
        ])
        return "\n".join(lines).replace(",", " "), InlineKeyboardMarkup(inline_keyboard=kb_rows)

    hm = h["meta"]
    rooms = h["rooms"]
    now = int(time.time())
    bill_left = max(0, int(h["next_bill_ts"]) - now)
    debt = int(h["debt_sparks"] or 0)
    rooms_str = ", ".join(f"{ROOM_CATALOG[r]['emoji']} {ROOM_CATALOG[r]['name']}" for r in rooms if r in ROOM_CATALOG) or "пока нет"

    text = (
        f"{hm['emoji']} <b>Дом пары: {hm['name']}</b>\n"
        f"<i>{hm['desc']}</i>\n\n"
        f"🛋 <b>Комнаты ({len(rooms)}/{hm['max_rooms']}):</b> {rooms_str}\n"
        f"⚡️ <b>Доход:</b> +{h['sparks_hr']} 💓/ч и +{h['coins_hr']:,} 🌑/ч\n"
        f"🏦 <b>Копилка дома:</b> <code>{h['pending_sparks']} 💓</code> · <code>{h['pending_coins']:,} 🌑</code>\n"
        f"🧾 <b>Следующий счёт ({hm['bill_sparks']} 💓):</b> через {human_period(bill_left)}\n"
        + (f"⚠️ <b>Долг за дом:</b> {debt} 💓 <i>(оплатите во избежание конфискации!)</i>\n" if debt > 0 else "✅ <b>Долгов нет</b>\n")
        + f"\n💓 Баланс пары: <b>{st['sparks']:,} Пульса</b>"
    ).replace(",", " ")

    kb_rows = [
        [InlineKeyboardButton(
            text=f"💰 Собрать копилку (+{h['pending_sparks']} 💓 | +{h['pending_coins']//1000}k 🌑)",
            callback_data=f"rel_w:hcol:{rel_id}",
        )]
    ]
    if debt > 0:
        kb_rows.append([InlineKeyboardButton(text=f"💳 Оплатить долг ({debt} 💓)", callback_data=f"rel_w:hpay:{rel_id}")])

    if len(rooms) < int(hm["max_rooms"]):
        avail_rooms = [(rk, rm) for rk, rm in ROOM_CATALOG.items() if rk not in rooms]
        for i in range(0, len(avail_rooms), 2):
            row_btns = []
            for rk, rm in avail_rooms[i:i + 2]:
                row_btns.append(InlineKeyboardButton(
                    text=f"{rm['emoji']} +{rm['name'].split()[0]} ({rm['sparks']}💓)",
                    callback_data=f"rel_w:hroom:{rel_id}:{rk}",
                ))
            kb_rows.append(row_btns)

    kb_rows.append([
        InlineKeyboardButton(text="🏘 Улица беседы", callback_data=f"rel_w:street:{rel_id}"),
        InlineKeyboardButton(text="🔙 В меню", callback_data=f"rel_ui:main:{rel_id}"),
    ])
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


async def render_street_panel(rel_id: int, chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    await ensure_rel_world_tables()
    rows = await db.fetchall(
        "SELECT DISTINCT h.*, r.user1_id, r.user2_id FROM rel_house h "
        "JOIN relationships r ON r.id = h.rel_id "
        "LEFT JOIN rel_world_state w ON w.rel_id = r.id "
        "LEFT JOIN chat_members m1 ON m1.chat_id = ? AND m1.user_id = r.user1_id AND m1.is_member = 1 "
        "LEFT JOIN chat_members m2 ON m2.chat_id = ? AND m2.user_id = r.user2_id AND m2.is_member = 1 "
        "WHERE h.chat_id=? OR w.chat_id=? OR (m1.user_id IS NOT NULL AND m2.user_id IS NOT NULL) "
        "ORDER BY h.bought_ts ASC LIMIT 15",
        (chat_id, chat_id, chat_id, chat_id),
    )
    if not rows:
        text = "🏘 <b>Улица беседы</b>\n\nНа этой улице пока нет ни одного дома пары. Станьте первыми в 🏠 <b>Дом</b>!"
    else:
        lines = [f"🏘 <b>Улица беседы ({len(rows)} домов):</b>\n"]
        for i, row in enumerate(rows, 1):
            hm = HOUSE_CATALOG.get(row["house_key"], HOUSE_CATALOG["studio"])
            u1 = await db.get_user(row["user1_id"])
            u2 = await db.get_user(row["user2_id"])
            n1 = (u1["first_name"] if u1 else "") or str(row["user1_id"])
            n2 = (u2["first_name"] if u2 else "") or str(row["user2_id"])
            try:
                rc = len(json.loads(row.get("rooms_json") or "[]"))
            except Exception:
                rc = 0
            lines.append(
                f"<b>{i}.</b> {hm['emoji']} <b>{hm['name']}</b> ({rc} комн.)\n"
                f"   💑 {mention_id(row['user1_id'], n1)} & {mention_id(row['user2_id'], n2)}"
            )
        text = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 К моему дому", callback_data=f"rel_w:home:{rel_id}")],
        [InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")],
    ])
    return text, kb


async def render_pets_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    pets = await get_rel_pets(rel_id)
    lines = [
        f"🐾 <b>Питомцы пары</b>",
        f"💓 Пульс пары: <b>{st['sparks']:,}</b> · Питомцев: <b>{len(pets)}/3</b>\n",
    ]
    kb_rows = []
    if pets:
        for p in pets:
            m = p["meta"]
            lines.append(
                f"{m['emoji']} <b>{html.escape(p['name'])}</b> (Ур. {p['level']} · +{m['sparks_hr']} 💓/ч)\n"
                f"   🍖 Сытость: <b>{p['satiety']}%</b> · 🎾 Настроение: <b>{p['mood']}%</b>"
            )
            kb_rows.append([
                InlineKeyboardButton(text=f"🍖 Покормить {m['emoji']} (15💓)", callback_data=f"rel_w:pfeed:{rel_id}:{p['id']}"),
                InlineKeyboardButton(text=f"🎾 Поиграть (+🌸)", callback_data=f"rel_w:pplay:{rel_id}:{p['id']}"),
            ])
        lines.append("")
    if len(pets) < 3:
        lines.append("<b>Приютить питомца:</b>")
        owned_keys = {p["pet_key"] for p in pets}
        row_btns = []
        for pk, pm in PET_CATALOG.items():
            if pk in owned_keys:
                continue
            lines.append(f"• {pm['emoji']} <b>{pm['name']}</b> — {pm['sparks']} 💓 (+{pm['sparks_hr']} 💓/ч)")
            row_btns.append(InlineKeyboardButton(
                text=f"{pm['emoji']} {pm['sparks']}💓",
                callback_data=f"rel_w:padopt:{rel_id}:{pk}",
            ))
            if len(row_btns) == 2:
                kb_rows.append(row_btns)
                row_btns = []
        if row_btns:
            kb_rows.append(row_btns)
    kb_rows.append([InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")])
    return "\n".join(lines).replace(",", " "), InlineKeyboardMarkup(inline_keyboard=kb_rows)


async def render_gifts_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    lines = [
        f"🎁 <b>Подарки половинке</b>",
        f"💓 Пульс пары: <b>{st['sparks']:,}</b> · 🌸 Гармония: <b>{st['warmth']:,}</b>\n",
        "Дарите подарки партнёру — каждый подарок поднимает Гармонию союза и опыт:\n",
    ]
    kb_rows = []
    row_btns = []
    for gk, gm in GIFT_CATALOG.items():
        lines.append(f"• {gm['emoji']} <b>{gm['name']}</b> — <b>{gm['sparks']} 💓</b> (+{gm['warmth']} 🌸, +{gm['xp']} ❤️)")
        row_btns.append(InlineKeyboardButton(
            text=f"{gm['emoji']} {gm['name'].split()[0]} ({gm['sparks']}💓)",
            callback_data=f"rel_w:gift:{rel_id}:{gk}",
        ))
        if len(row_btns) == 2:
            kb_rows.append(row_btns)
            row_btns = []
    if row_btns:
        kb_rows.append(row_btns)
    kb_rows.append([InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")])
    return "\n".join(lines).replace(",", " "), InlineKeyboardMarkup(inline_keyboard=kb_rows)


async def render_tree_panel(rel_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    bought = int(st.get("tree_bought") or 0)
    snow = int(st.get("tree_snow") or 0)
    lvl = int(st.get("tree_lvl") or 0)
    if not bought:
        need = max(0, 300 - int(st["sparks"]))
        warn = f"\n💓 <i>Не хватает {need} Пульса.</i>" if need > 0 else "\n✅ <i>Достаточно Пульса для установки!</i>"
        text = (
            f"🎄 <b>Новогодняя ёлка пары</b>\n\n"
            f"💓 <b>Цена:</b> 300 Пульса\n"
            f"❄️ <b>Снежинки:</b> {snow} · даются за действия и РП\n"
            f"🎁 <b>Награды за уровни:</b> до 450 Пульса, Гармония, подарки и зимний титул\n"
            f"📅 <b>Ивент:</b> до 31 января\n"
            f"{warn}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🎄 Поставить ёлку (300 💓)", callback_data=f"rel_w:tree_buy:{rel_id}"),
                InlineKeyboardButton(text="💓 Пульс", callback_data=f"rel_w:sparks:{rel_id}"),
            ],
            [
                InlineKeyboardButton(text="🏘 Ёлки беседы", callback_data=f"rel_w:trees_chat:{rel_id}"),
                InlineKeyboardButton(text="🔙 В меню", callback_data=f"rel_ui:main:{rel_id}"),
            ],
        ])
        return text, kb

    need_snow = (lvl + 1) * 10
    text = (
        f"🎄 <b>Новогодняя ёлка пары · Уровень {lvl}/10</b>\n\n"
        f"❄️ <b>Накоплено снежинок:</b> {snow} / {need_snow}\n"
        f"🎁 <b>Бонус улучшения:</b> +{50 + lvl * 25} 💓 и +{25 + lvl * 10} 🌸 Гармонии\n\n"
        f"<i>Делайте РП и действия пары, чтобы собирать снежинки и наряжать ёлку!</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✨ Улучшить ёлку ({need_snow} ❄️)", callback_data=f"rel_w:tree_up:{rel_id}")],
        [
            InlineKeyboardButton(text="🏘 Ёлки беседы", callback_data=f"rel_w:trees_chat:{rel_id}"),
            InlineKeyboardButton(text="🔙 В меню", callback_data=f"rel_ui:main:{rel_id}"),
        ],
    ])
    return text, kb


async def render_trees_chat_panel(rel_id: int, chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    await ensure_rel_world_tables()
    rows = await db.fetchall(
        "SELECT DISTINCT w.rel_id, w.tree_lvl, w.tree_snow, r.user1_id, r.user2_id "
        "FROM rel_world_state w JOIN relationships r ON r.id = w.rel_id "
        "LEFT JOIN chat_members m1 ON m1.chat_id = ? AND m1.user_id = r.user1_id AND m1.is_member = 1 "
        "LEFT JOIN chat_members m2 ON m2.chat_id = ? AND m2.user_id = r.user2_id AND m2.is_member = 1 "
        "WHERE w.tree_bought = 1 AND (w.chat_id = ? OR (m1.user_id IS NOT NULL AND m2.user_id IS NOT NULL)) "
        "ORDER BY w.tree_lvl DESC, w.tree_snow DESC LIMIT 15",
        (chat_id, chat_id, chat_id),
    )
    if not rows:
        txt = "🎄 <b>Ёлки беседы</b>\n\nВ этой беседе пока ни одна пара не поставила ёлку."
    else:
        lines = [f"🎄 <b>Рейтинг ёлок беседы ({len(rows)}):</b>\n"]
        for i, row in enumerate(rows, 1):
            u1 = await db.get_user(row["user1_id"])
            u2 = await db.get_user(row["user2_id"])
            n1 = (u1["first_name"] if u1 else "") or str(row["user1_id"])
            n2 = (u2["first_name"] if u2 else "") or str(row["user2_id"])
            lines.append(
                f"<b>{i}.</b> 🎄 Ур.{row['tree_lvl']} (❄️ {row['tree_snow']}) — "
                f"{mention_id(row['user1_id'], n1)} & {mention_id(row['user2_id'], n2)}"
            )
        txt = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎄 К нашей ёлке", callback_data=f"rel_w:tree:{rel_id}")],
        [InlineKeyboardButton(text="🔙 В меню", callback_data=f"rel_ui:main:{rel_id}")],
    ])
    return txt, kb


async def render_sparks_panel(rel_id: int, rel_lvl: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = await get_world_state(rel_id, chat_id)
    starter_done = int(st.get("starter_bought") or 0)
    lines = [
        f"💓 <b>Пульс союза и Пакеты</b>\n",
        f"Сейчас у пары <b>{st['sparks']:,} 💓</b>, уровень {rel_lvl}.\n",
    ]
    if not starter_done:
        lines.append(
            "🥂 <b>Медовый месяц:</b> 5 000 💓, 7 дн. Duo Pass и +120 🌸 за <b>250 000 🌑</b> вместо 400 000 🌑. Один раз на пару.\n"
        )
    lines.append("<b>Пополнить Пульс за Монеты 🌑:</b>")
    kb_rows = []
    if not starter_done:
        kb_rows.append([InlineKeyboardButton(text="🥂 Медовый месяц (250k 🌑)", callback_data=f"rel_w:sbuy:{rel_id}:starter")])

    row_btns = []
    for pk, pm in SPARK_PACKS.items():
        if pk == "starter":
            continue
        lines.append(f"• <b>{pm['label']}</b> — {pm['coins']:,} 🌑 (+{pm['bonus_warmth']} 🌸)")
        row_btns.append(InlineKeyboardButton(
            text=f"{pm['label'].split()[0]}т ({pm['coins']//1000}k 🌑)",
            callback_data=f"rel_w:sbuy:{rel_id}:{pk}",
        ))
        if len(row_btns) == 2:
            kb_rows.append(row_btns)
            row_btns = []
    if row_btns:
        kb_rows.append(row_btns)
    kb_rows.append([InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}")])
    return "\n".join(lines).replace(",", " "), InlineKeyboardMarkup(inline_keyboard=kb_rows)


async def render_chat_pairs_panel(chat_id: int, back_rel_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    await ensure_rel_world_tables()
    all_rels = await db.fetchall("SELECT * FROM relationships ORDER BY level DESC, xp DESC, id ASC")
    rows_m = await db.fetchall(
        "SELECT user_id FROM chat_members WHERE chat_id=? AND is_member=1 "
        "UNION SELECT user_id FROM chat_stats WHERE chat_id=?",
        (chat_id, chat_id),
    )
    members = {int(r["user_id"]) for r in rows_m}
    w_rows = await db.fetchall("SELECT rel_id FROM rel_world_state WHERE chat_id=?", (chat_id,))
    w_ids = {int(r["rel_id"]) for r in w_rows}
    rows = [r for r in all_rels if r["id"] in w_ids or r["user1_id"] in members or r["user2_id"] in members][:20]
    if not rows:
        text = "👩‍❤️‍👨 <b>Пары беседы</b>\n\nВ этой беседе пока нет зарегистрированных пар. Позовите человека: <code>отн запрос @ник</code>!"
    else:
        lines = [f"👩‍❤️‍👨 <b>Пары этой беседы ({len(rows)}):</b>\n"]
        for i, r in enumerate(rows, 1):
            u1 = await db.get_user(r["user1_id"])
            u2 = await db.get_user(r["user2_id"])
            n1 = (u1["first_name"] if u1 else "") or str(r["user1_id"])
            n2 = (u2["first_name"] if u2 else "") or str(r["user2_id"])
            title = UNION_TITLES.get(int(r.get("level") or 1), "")
            lines.append(
                f"<b>{i}.</b> 💍 {mention_id(r['user1_id'], n1)} ❤️ {mention_id(r['user2_id'], n2)} — "
                f"<b>Ур. {r['level']}</b> ({title})"
            )
        text = "\n".join(lines)
    kb_rows = []
    if back_rel_id:
        kb_rows.append([InlineKeyboardButton(text="💖 Наш союз", callback_data=f"rel_ui:main:{back_rel_id}")])
    kb_rows.append([
        InlineKeyboardButton(text="🏆 Топ ОТН", callback_data=f"rel_top:chat:1:{back_rel_id}"),
        InlineKeyboardButton(text="❌ Закрыть", callback_data="rel_ui:close"),
    ])
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


def render_help_panel(back_rel_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    text = (
        "💞 <b>Отношения MOXXI</b>\n\n"
        "Союз держится на <b>Пульсе 💓</b>: его приносят действия, забота и дом, а раз в сутки часть расходуется "
        f"(<b>{DAILY_BASE_UPKEEP} 💓</b>, с 💠 Duo Pass — <b>{DAILY_DUO_UPKEEP} 💓</b>). "
        "Упал Пульс до нуля — начинается ссора: на примирение есть сутки (с Duo Pass — 3 дня).\n\n"
        "🌸 <b>Гармония</b> растёт от всего, что вы делаете вместе: она повышает уровень союза, "
        "открывает новые действия и усиливает доходы ваших бизнесов.\n\n"
        "• <code>отн</code> / <code>отн профиль</code> — главное окно союза\n"
        "• <code>отн запрос @ник</code> — позвать в пару (реплаем или с ником)\n"
        "• <code>мойпол</code> — выбрать или сменить пол\n"
        "• <code>отн действия</code> — список действий союза\n"
        "• <code>отн обнять</code> — РП пары: <i>поцеловать, кусь, шлёп, погладить</i>\n"
        "• <code>отн презик</code> — снять или надеть защиту перед интимом\n"
        "• <code>отн секс</code> — сближение пары (без защиты есть шанс зачатия)\n"
        "• <code>отн бер</code> — беременность, палата, УЗИ, <code>отн бер имя ...</code>\n"
        "• <code>отн родить @ник</code> — позвать участника чата стать ребёнком семьи\n"
        "• <code>рб</code> — дети: питание, садик, школа, карьера и живые дети\n"
        "• <code>отн побег</code> — уйти из семьи, где вы ребёнок\n"
        "• <code>отн мир</code> — помириться и снять ссору в паре\n"
        "• <code>отн дом</code> / <code>отн питомцы</code> / <code>отн подарки</code> / <code>отн задания</code> / <code>отн ёлка</code>\n"
        "• <code>отн история</code> / <code>отн кт</code> / <code>отн список</code> / <code>отн топ</code> / <code>развод</code>"
    )
    kb_rows = []
    if back_rel_id:
        kb_rows.append([InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{back_rel_id}")])
    else:
        kb_rows.append([InlineKeyboardButton(text="❌ Закрыть", callback_data="rel_ui:close")])
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


# ================== CALLBACK МАРШРУТИЗАТОР rel_w: ==================

@world_router.callback_query(F.data.startswith("rel_w:"))
async def cb_rel_world(call: CallbackQuery, bot: Bot):
    try:
        await _cb_rel_world_inner(call, bot)
    except Exception as e:
        try:
            await call.answer(f"⚠️ Ошибка: {str(e)[:120]}", show_alert=True)
        except Exception:
            pass


async def _cb_rel_world_inner(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    act = parts[1]
    uid = call.from_user.id

    if act == "setgen":
        gender = parts[2]
        pending_target = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        owner_id = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else uid
        if uid != owner_id:
            return await call.answer("Эта кнопка не для вас!", show_alert=True)
        await set_user_gender(uid, gender)
        g_label = "🚹 Мужской" if gender == "m" else "🚺 Женский"
        if pending_target and pending_target != uid:
            u_to = await db.get_user(pending_target)
            t_name = (u_to["first_name"] if u_to else None) or str(pending_target)
            kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="💍 Да", callback_data=f"rel_prop:yes:{uid}:{pending_target}"),
                InlineKeyboardButton(text="💔 Нет", callback_data=f"rel_prop:no:{uid}:{pending_target}"),
            ]])
            await call.message.edit_text(
                f"💖 {mention_id(pending_target, t_name)}, минуточку внимания! "
                f"{mention(call.from_user)} ({g_label}) предлагает тебе вступить в отношения.\n\n"
                f"🕒 На ответ две минуты.",
                reply_markup=kb,
            )
            return await call.answer(f"Пол сохранён: {g_label}. Предложение отправлено!")
        await call.message.edit_text(f"✅ Ваш пол обновлён: <b>{g_label}</b>.")
        return await call.answer("Сохранено!")

    if act == "pairs_chat":
        back_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        txt, kb = await render_chat_pairs_panel(call.message.chat.id, back_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "help":
        back_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        txt, kb = render_help_panel(back_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act in ("sex_yes_raw", "sex_yes_safe", "sex_no"):
        rel_id, from_id, to_id = int(parts[2]), int(parts[3]), int(parts[4])
        if uid != to_id:
            return await call.answer("Предложение адресовано не вам! 🤫", show_alert=True)
        rel = await db.get_rel_by_id(rel_id)
        if not rel:
            return await call.answer("Отношения не найдены.", show_alert=True)
        if act == "sex_no":
            await call.message.edit_text("🙅‍♀️ В этот раз половинка предпочла просто обняться.")
            return await call.answer()
        await db.set_rel_cooldown(rel_id, from_id, "rel_sex")
        await db.set_rel_cooldown(rel_id, to_id, "rel_sex")
        await add_sparks_warmth(rel_id, sparks_delta=35, warmth_delta=30, season_delta=2, chat_id=call.message.chat.id)
        await record_couple_rp(rel_id, from_id, "кекс", call.message.chat.id)
        u1 = await db.get_user(from_id)
        u2 = await db.get_user(to_id)
        n1 = (u1["first_name"] if u1 else None) or str(from_id)
        n2 = (u2["first_name"] if u2 else None) or str(to_id)

        st = await get_world_state(rel_id, call.message.chat.id)
        unprotected = (act == "sex_yes_raw") or (int(st.get("condom_off") or 0) == 1)
        preg_note = ""
        if unprotected and act != "sex_yes_safe":
            existing_preg = await get_pregnancy(rel_id)
            if not existing_preg and random.random() < 0.55:
                await start_pregnancy(rel_id, to_id)
                preg_note = (
                    "\n\n🤰 <b>Через пару минут тест показал две полоски!</b>\n"
                    "Вы ждёте малыша! Следите за неделями и событиями: <code>отн бер</code>"
                )
        await add_history(rel_id, uid, "🫦 Близость вдвоём (+35 💓, +30 🌸)")
        await call.message.edit_text(
            f"🔥 <b>Жаркая ночь!</b> {mention_id(from_id, n1)} и {mention_id(to_id, n2)} уединились вместе.\n"
            f"💓 Пульс: <b>+35</b> · 🌸 Гармония: <b>+30</b>{preg_note}"
        )
        return await call.answer("❤️‍🔥 Сохранено в статистику союза!")

    if act in ("adopt_yes", "adopt_no"):
        rel_id, target_uid = int(parts[2]), int(parts[3])
        if uid != target_uid:
            return await call.answer("Это приглашение в семью адресовано не вам!", show_alert=True)
        if act == "adopt_no":
            await call.message.edit_text("🚫 Участник отказался вступать в семью.")
            return await call.answer()
        if await get_user_parent_family(target_uid):
            await call.message.edit_text("⚠️ Вы уже состоите в другой семье!")
            return await call.answer()
        await db.execute(
            "INSERT INTO rel_family_players(rel_id, child_user_id, chat_id, joined_ts) VALUES (?,?,?,?)",
            (rel_id, target_uid, call.message.chat.id, int(time.time())),
        )
        await add_history(rel_id, target_uid, f"👶 {call.from_user.first_name} стал(а) ребёнком семьи")
        await call.message.edit_text(
            f"🎉 <b>Пополнение в семье!</b>\n"
            f"👶 {mention(call.from_user)} теперь официально в семье! Меню детей: <code>рб</code> · Выйти: <code>отн побег</code>."
        )
        return await call.answer("👶 Вы приняты в семью!")

    rel_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    rel = await db.get_rel_by_id(rel_id)
    if not rel:
        return await call.answer("Отношения не найдены.", show_alert=True)
    if uid not in (rel["user1_id"], rel["user2_id"]):
        return await call.answer("Это меню чужой пары! 🔒", show_alert=True)

    chat_id = call.message.chat.id

    if act == "acts":
        txt, kb = await render_actions_panel(rel, uid)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "quests":
        txt, kb = await render_quests_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "season":
        txt, kb = await render_season_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "season_claim":
        st = await get_world_state(rel_id, chat_id)
        claimed = int(st.get("season_claimed") or 0)
        nxt = claimed + 1
        meta = SEASON_REWARDS.get(nxt)
        if not meta or int(st.get("season_pts") or 0) < meta["pts"]:
            return await call.answer("Недостаточно очков сезона!", show_alert=True)
        await db.execute("UPDATE rel_world_state SET season_claimed=? WHERE rel_id=?", (nxt, rel_id))
        await add_sparks_warmth(rel_id, sparks_delta=meta["pulse"], warmth_delta=meta["harmony"], chat_id=chat_id)
        half = meta["coins"] // 2
        await db.add_coins(rel["user1_id"], half, "rel_season")
        await db.add_coins(rel["user2_id"], meta["coins"] - half, "rel_season")
        if meta.get("duo_days"):
            await grant_duo_pass(rel_id, int(meta["duo_days"]))
        await add_history(rel_id, uid, f"🏆 Награда сезона Ур.{nxt}: {meta['label']}")
        txt, kb = await render_season_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"🎁 Получено: {meta['label']}!", show_alert=True)

    if act == "duo":
        txt, kb = await render_duo_pass_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act in ("duo_c", "duo_p"):
        if act == "duo_c":
            bal = await db.get_coins(uid)
            if bal < DUO_PASS_COINS:
                return await call.answer(f"Нужно {DUO_PASS_COINS:,} 🌑!".replace(",", " "), show_alert=True)
            await db.add_coins(uid, -DUO_PASS_COINS, "rel_duo_pass")
        else:
            st = await get_world_state(rel_id, chat_id)
            if int(st["sparks"]) < DUO_PASS_PULSE:
                return await call.answer(f"Нужно {DUO_PASS_PULSE} 💓 Пульса!", show_alert=True)
            await add_sparks_warmth(rel_id, sparks_delta=-DUO_PASS_PULSE, chat_id=chat_id)
        await grant_duo_pass(rel_id, 7)
        await add_history(rel_id, uid, "💠 Активирован MOXXI Duo Pass (+7 дн.)")
        txt, kb = await render_duo_pass_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer("💠 Duo Pass активирован на 7 дней для вашей пары!", show_alert=True)

    if act == "bonus50":
        st = await get_world_state(rel_id, chat_id)
        now = int(time.time())
        last_b = int(st.get("daily_bonus_ts") or 0)
        if now - last_b < 86400:
            left = 86400 - (now - last_b)
            return await call.answer(f"⏳ Бонус уже получен! Следующий через {human_period(left)}", show_alert=True)
        await db.execute("UPDATE rel_world_state SET daily_bonus_ts=? WHERE rel_id=?", (now, rel_id))
        await add_sparks_warmth(rel_id, sparks_delta=50, warmth_delta=15, season_delta=1, chat_id=chat_id)
        await add_history(rel_id, uid, "🎁 Забран ежедневный бонус (+50 💓)")
        return await call.answer("🎁 +50 💓 Пульса и +15 🌸 Гармонии зачислены паре!", show_alert=True)

    if act in ("preg_pet", "preg_feed", "preg_prep", "preg_uzi", "preg_palata", "preg_birth"):
        preg = await get_pregnancy(rel_id)
        if not preg:
            return await call.answer("Беременности нет!", show_alert=True)
        st = await get_world_state(rel_id, chat_id)
        if act == "preg_pet":
            now = int(time.time())
            if now - int(preg.get("last_care_ts") or 0) < 300:
                return await call.answer("⏳ Можно гладить раз в 5 минут!", show_alert=True)
            new_w = min(40, int(preg["weeks"]) + 2)
            ev = random.choice(PREGNANCY_EVENTS)
            await db.execute("UPDATE rel_pregnancy SET weeks=?, last_care_ts=?, event_note=? WHERE rel_id=?", (new_w, now, ev, rel_id))
            await add_sparks_warmth(rel_id, sparks_delta=10, warmth_delta=15, chat_id=chat_id)
            preg = await get_pregnancy(rel_id)
            txt, kb = await render_pregnancy_panel(rel, preg)
            await _show_panel(call.message, txt, kb)
            return await call.answer(f"🤰 Неделя {new_w}/40 · +15 🌸!")
        if act == "preg_feed":
            if int(st["sparks"]) < 30:
                return await call.answer("Нужно 30 💓 Пульса!", show_alert=True)
            new_w = min(40, int(preg["weeks"]) + 3)
            ev = random.choice(PREGNANCY_EVENTS)
            await db.execute("UPDATE rel_pregnancy SET weeks=?, event_note=? WHERE rel_id=?", (new_w, ev, rel_id))
            await add_sparks_warmth(rel_id, sparks_delta=-30, warmth_delta=25, chat_id=chat_id)
            preg = await get_pregnancy(rel_id)
            txt, kb = await render_pregnancy_panel(rel, preg)
            await _show_panel(call.message, txt, kb)
            return await call.answer(f"🍓 Порадовали половинку! Неделя {new_w}/40")
        if act == "preg_prep":
            if int(st["sparks"]) < 50:
                return await call.answer("Нужно 50 💓 Пульса!", show_alert=True)
            await db.execute("UPDATE rel_pregnancy SET prep_pts=prep_pts+10 WHERE rel_id=?", (rel_id,))
            await add_sparks_warmth(rel_id, sparks_delta=-50, warmth_delta=35, chat_id=chat_id)
            preg = await get_pregnancy(rel_id)
            txt, kb = await render_pregnancy_panel(rel, preg)
            await _show_panel(call.message, txt, kb)
            return await call.answer("📚 Занятия пройдены! +10 к дару малыша")
        if act == "preg_uzi":
            if int(st["sparks"]) < 120:
                return await call.answer("Нужно 120 💓 Пульса!", show_alert=True)
            new_w = min(40, int(preg["weeks"]) + 5)
            ev = f"🩺 УЗИ подтвердило: малыш развивается отлично, пол — {preg['baby_gender']}!"
            await db.execute("UPDATE rel_pregnancy SET weeks=?, event_note=? WHERE rel_id=?", (new_w, ev, rel_id))
            await add_sparks_warmth(rel_id, sparks_delta=-120, warmth_delta=45, chat_id=chat_id)
            preg = await get_pregnancy(rel_id)
            txt, kb = await render_pregnancy_panel(rel, preg)
            await _show_panel(call.message, txt, kb)
            return await call.answer(f"🩺 УЗИ пройдено! Неделя {new_w}/40")
        if act == "preg_palata":
            if int(preg.get("palata") or 0):
                return await call.answer("Палата уже оплачена!", show_alert=True)
            if int(st["sparks"]) < 350:
                return await call.answer("Нужно 350 💓 Пульса!", show_alert=True)
            await db.execute("UPDATE rel_pregnancy SET palata=1 WHERE rel_id=?", (rel_id,))
            await add_sparks_warmth(rel_id, sparks_delta=-350, warmth_delta=60, chat_id=chat_id)
            await add_history(rel_id, uid, "🏥 Оплачена родовая палата и автоуход")
            preg = await get_pregnancy(rel_id)
            txt, kb = await render_pregnancy_panel(rel, preg)
            await _show_panel(call.message, txt, kb)
            return await call.answer("🏥 Палата и автоуход подключены!")
        # preg_birth
        if int(preg["weeks"]) < 40:
            return await call.answer("Срок ещё не подошёл к 40 неделе!", show_alert=True)
        await db.add_rel_child(rel_id, preg["baby_name"], preg["baby_gender"])
        await db.execute("DELETE FROM rel_pregnancy WHERE rel_id=?", (rel_id,))
        bonus_p = 150 + int(preg.get("prep_pts") or 0) * 3
        await add_sparks_warmth(rel_id, sparks_delta=bonus_p, warmth_delta=100, season_delta=5, chat_id=chat_id)
        await add_history(rel_id, uid, f"👶 Родился малыш: {preg['baby_name']} ({preg['baby_gender']})")
        await call.message.edit_text(
            f"🎊 <b>ПОЗДРАВЛЯЕМ С ПОПОЛНЕНИЕМ!</b> 👶\n\n"
            f"На свет появился(лась) <b>{html.escape(preg['baby_name'])}</b> ({preg['baby_gender']})!\n"
            f"🎁 Бонус семье: <b>+{bonus_p} 💓 Пульса</b> и <b>+100 🌸 Гармонии</b>!\n"
            f"Забота, питание, садик и школа: <code>рб</code> или <code>дети</code>.",
            reply_markup=_back_kb(rel_id),
        )
        return await call.answer("👶 Малыш родился! Откройте рб!")

    if act == "home":
        txt, kb = await render_house_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "street":
        txt, kb = await render_street_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act in ("hbuy_s", "hbuy_c"):
        hk = parts[3]
        hm = HOUSE_CATALOG.get(hk)
        if not hm:
            return await call.answer("Дом не найден", show_alert=True)
        existing = await get_house(rel_id)
        if existing:
            return await call.answer("У пары уже есть дом!", show_alert=True)
        if act == "hbuy_s":
            st = await get_world_state(rel_id, chat_id)
            if int(st["sparks"]) < hm["sparks"]:
                return await call.answer(f"Нужно {hm['sparks']} 💓 (у вас {st['sparks']})", show_alert=True)
            await add_sparks_warmth(rel_id, sparks_delta=-hm["sparks"], warmth_delta=hm["warmth"], season_delta=5, chat_id=chat_id)
        else:
            bal = await db.get_coins(uid)
            if bal < hm["coins"]:
                return await call.answer(f"Нужно {hm['coins']:,} 🌑!".replace(",", " "), show_alert=True)
            await db.add_coins(uid, -hm["coins"], "rel_house_buy", hk)
            await add_sparks_warmth(rel_id, warmth_delta=hm["warmth"], season_delta=5, chat_id=chat_id)
        now = int(time.time())
        await db.execute(
            "INSERT INTO rel_house(rel_id, chat_id, house_key, rooms_json, last_collect_ts, next_bill_ts, bought_ts) "
            "VALUES (?,?,?,?,?,?,?)",
            (rel_id, chat_id, hk, "[]", now, now + 7 * 86400, now),
        )
        await add_history(rel_id, uid, f"{hm['emoji']} Куплен дом «{hm['name']}» (+{hm['warmth']} 🌸)")
        txt, kb = await render_house_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"🏡 Поздравляем с покупкой: {hm['name']}!", show_alert=True)

    if act == "hroom":
        rk = parts[3]
        rm = ROOM_CATALOG.get(rk)
        h = await get_house(rel_id)
        if not h or not rm:
            return await call.answer("Дом или комната не найдены.", show_alert=True)
        rooms = list(h["rooms"])
        if rk in rooms:
            return await call.answer("Эта комната уже построена!", show_alert=True)
        if len(rooms) >= int(h["meta"]["max_rooms"]):
            return await call.answer("Достигнут лимит комнат для этого дома!", show_alert=True)
        st = await get_world_state(rel_id, chat_id)
        if int(st["sparks"]) < rm["sparks"]:
            return await call.answer(f"Нужно {rm['sparks']} 💓 (у вас {st['sparks']})", show_alert=True)
        rooms.append(rk)
        await add_sparks_warmth(rel_id, sparks_delta=-rm["sparks"], warmth_delta=rm["warmth"], season_delta=2, chat_id=chat_id)
        await db.execute("UPDATE rel_house SET rooms_json=? WHERE rel_id=?", (json.dumps(rooms), rel_id))
        await add_history(rel_id, uid, f"{rm['emoji']} Построена комната «{rm['name']}»")
        txt, kb = await render_house_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"🛋 Комната «{rm['name']}» добавлена!")

    if act == "hcol":
        h = await get_house(rel_id)
        if not h:
            return await call.answer("Нет дома!", show_alert=True)
        sp, co = int(h["pending_sparks"]), int(h["pending_coins"])
        if sp <= 0 and co <= 0:
            return await call.answer("Копилка пока пуста, подождите немного.", show_alert=True)
        now = int(time.time())
        await db.execute(
            "UPDATE rel_house SET vault_sparks=0, vault_coins=0, last_collect_ts=? WHERE rel_id=?",
            (now, rel_id),
        )
        await add_sparks_warmth(rel_id, sparks_delta=sp, warmth_delta=max(1, sp // 2), chat_id=chat_id)
        half = co // 2
        other_c = co - half
        if half > 0:
            await db.add_coins(rel["user1_id"], half, "rel_house_col")
        if other_c > 0:
            await db.add_coins(rel["user2_id"], other_c, "rel_house_col")
        txt, kb = await render_house_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"💰 Собрано +{sp} 💓 и +{co:,} 🌑 (по 50%)!".replace(",", " "), show_alert=True)

    if act == "hpay":
        h = await get_house(rel_id)
        if not h or int(h["debt_sparks"]) <= 0:
            return await call.answer("Долгов нет!", show_alert=True)
        debt = int(h["debt_sparks"])
        st = await get_world_state(rel_id, chat_id)
        if int(st["sparks"]) < debt:
            return await call.answer(f"Нужно {debt} 💓 для оплаты счёта!", show_alert=True)
        await add_sparks_warmth(rel_id, sparks_delta=-debt, warmth_delta=10, chat_id=chat_id)
        await db.execute("UPDATE rel_house SET debt_sparks=0, debt_since_ts=0 WHERE rel_id=?", (rel_id,))
        await add_history(rel_id, uid, f"💳 Оплачен счёт за дом ({debt} 💓)")
        txt, kb = await render_house_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer("💳 Счёт за дом полностью оплачен!")

    if act == "pets":
        txt, kb = await render_pets_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "padopt":
        pk = parts[3]
        pm = PET_CATALOG.get(pk)
        if not pm:
            return await call.answer("Питомец не найден.", show_alert=True)
        pets = await get_rel_pets(rel_id)
        if len(pets) >= 3:
            return await call.answer("Максимум 3 питомца на пару!", show_alert=True)
        if any(p["pet_key"] == pk for p in pets):
            return await call.answer("Такой питомец уже живёт у вас!", show_alert=True)
        st = await get_world_state(rel_id, chat_id)
        if int(st["sparks"]) < pm["sparks"]:
            return await call.answer(f"Нужно {pm['sparks']} 💓!", show_alert=True)
        now = int(time.time())
        await add_sparks_warmth(rel_id, sparks_delta=-pm["sparks"], warmth_delta=25, season_delta=3, chat_id=chat_id)
        await db.execute(
            "INSERT INTO rel_pets(rel_id, pet_key, name, satiety, mood, level, xp, last_tick_ts, created_at) "
            "VALUES (?,?,?,?,100,1,0,?,?)",
            (rel_id, pk, pm["name"], 100, now, now),
        )
        await add_history(rel_id, uid, f"{pm['emoji']} Завели питомца «{pm['name']}»")
        txt, kb = await render_pets_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"🐾 В вашей семье появился {pm['name']}!")

    if act in ("pfeed", "pplay"):
        pid = int(parts[3])
        row = await db.fetchone("SELECT * FROM rel_pets WHERE id=? AND rel_id=?", (pid, rel_id))
        if not row:
            return await call.answer("Питомец не найден.", show_alert=True)
        pm = PET_CATALOG.get(row["pet_key"], PET_CATALOG["cat"])
        st = await get_world_state(rel_id, chat_id)
        if act == "pfeed":
            if int(st["sparks"]) < 15:
                return await call.answer("Нужно 15 💓 чтобы покормить!", show_alert=True)
            await add_sparks_warmth(rel_id, sparks_delta=-15, warmth_delta=pm["warmth_act"], chat_id=chat_id)
            new_sat = min(100, int(row["satiety"]) + 35)
            new_xp = int(row["xp"]) + 20
            new_lvl = int(row["level"]) + (1 if new_xp >= 100 else 0)
            if new_xp >= 100:
                new_xp -= 100
            await db.execute(
                "UPDATE rel_pets SET satiety=?, xp=?, level=?, last_tick_ts=? WHERE id=?",
                (new_sat, new_xp, new_lvl, int(time.time()), pid),
            )
            msg_toast = f"{pm['emoji']} Покормлен! +{pm['warmth_act']} 🌸"
        else:
            new_mood = min(100, int(row["mood"]) + 25)
            await add_sparks_warmth(rel_id, sparks_delta=pm["sparks_hr"], warmth_delta=max(5, pm["warmth_act"] // 2), chat_id=chat_id)
            await db.execute("UPDATE rel_pets SET mood=?, last_tick_ts=? WHERE id=?", (new_mood, int(time.time()), pid))
            msg_toast = f"🎾 Поиграли! +{pm['sparks_hr']} 💓"
        txt, kb = await render_pets_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(msg_toast)

    if act == "gifts":
        txt, kb = await render_gifts_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "gift":
        gk = parts[3]
        gm = GIFT_CATALOG.get(gk)
        if not gm:
            return await call.answer("Подарок не найден.", show_alert=True)
        st = await get_world_state(rel_id, chat_id)
        if int(st["sparks"]) < gm["sparks"]:
            return await call.answer(f"Нужно {gm['sparks']} 💓 (у вас {st['sparks']})", show_alert=True)
        await add_sparks_warmth(rel_id, sparks_delta=-gm["sparks"], warmth_delta=gm["warmth"], season_delta=2, chat_id=chat_id)
        await db.add_rel_xp(rel_id, gm["xp"])
        other_id = _other_id(rel, uid)
        ou = await db.get_user(other_id)
        oname = (ou["first_name"] if ou else None) or str(other_id)
        await add_history(rel_id, uid, f"{gm['emoji']} Подарок «{gm['name']}» (+{gm['warmth']} 🌸)")
        await call.message.answer(
            f"🎁 {mention(call.from_user)} подарил(а) {mention_id(other_id, oname)} "
            f"{gm['emoji']} <b>{gm['name']}</b>!\n"
            f"🌸 Гармония: <b>+{gm['warmth']}</b> · ❤️ Любовь: <b>+{gm['xp']}</b>"
        )
        txt, kb = await render_gifts_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"Подарок отправлен! +{gm['warmth']} 🌸")

    if act == "tree":
        txt, kb = await render_tree_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "trees_chat":
        txt, kb = await render_trees_chat_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "tree_buy":
        st = await get_world_state(rel_id, chat_id)
        if int(st.get("tree_bought") or 0):
            return await call.answer("Ёлка уже установлена!", show_alert=True)
        if int(st["sparks"]) < 300:
            return await call.answer("Не хватает Пульса (нужно 300 💓)!", show_alert=True)
        await add_sparks_warmth(rel_id, sparks_delta=-300, warmth_delta=50, season_delta=5, chat_id=chat_id)
        await db.execute("UPDATE rel_world_state SET tree_bought=1, tree_lvl=1 WHERE rel_id=?", (rel_id,))
        await add_history(rel_id, uid, "🎄 Поставлена Новогодняя ёлка пары")
        txt, kb = await render_tree_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer("🎄 Новогодняя ёлка пары установлена! +50 🌸", show_alert=True)

    if act == "tree_up":
        st = await get_world_state(rel_id, chat_id)
        lvl = int(st.get("tree_lvl") or 0)
        if not int(st.get("tree_bought") or 0):
            return await call.answer("Сначала поставьте ёлку!", show_alert=True)
        if lvl >= 10:
            return await call.answer("Ёлка уже максимального 10 уровня!", show_alert=True)
        need_snow = (lvl + 1) * 10
        snow = int(st.get("tree_snow") or 0)
        if snow < need_snow:
            return await call.answer(f"Нужно {need_snow} ❄️ снежинок (сейчас {snow})!", show_alert=True)
        rew_sp = 50 + lvl * 25
        rew_w = 25 + lvl * 10
        await db.execute(
            "UPDATE rel_world_state SET tree_lvl=tree_lvl+1, tree_snow=tree_snow-? WHERE rel_id=?",
            (need_snow, rel_id),
        )
        await add_sparks_warmth(rel_id, sparks_delta=rew_sp, warmth_delta=rew_w, season_delta=3, chat_id=chat_id)
        await add_history(rel_id, uid, f"🎄 Ёлка пары улучшена до Ур. {lvl+1} (+{rew_sp} 💓)")
        txt, kb = await render_tree_panel(rel_id, chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"✨ Ёлка теперь {lvl+1} уровня! +{rew_sp} 💓", show_alert=True)

    if act == "sparks":
        txt, kb = await render_sparks_panel(rel_id, int(rel.get("level") or 1), chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    if act == "sbuy":
        pk = parts[3]
        pm = SPARK_PACKS.get(pk)
        if not pm:
            return await call.answer("Пакет не найден.", show_alert=True)
        st = await get_world_state(rel_id, chat_id)
        if pm.get("once") and int(st.get("starter_bought") or 0):
            return await call.answer("Пакет «Медовый месяц» можно купить только 1 раз на пару!", show_alert=True)
        bal = await db.get_coins(uid)
        if bal < pm["coins"]:
            return await call.answer(f"Недостаточно монет! Нужно {pm['coins']:,} 🌑".replace(",", " "), show_alert=True)
        await db.add_coins(uid, -pm["coins"], "rel_pulse_pack", pk)
        if pm.get("once"):
            await db.execute("UPDATE rel_world_state SET starter_bought=1 WHERE rel_id=?", (rel_id,))
        if pm.get("duo_days"):
            await grant_duo_pass(rel_id, int(pm["duo_days"]))
        await add_sparks_warmth(rel_id, sparks_delta=pm["sparks"], warmth_delta=pm["bonus_warmth"], season_delta=5, chat_id=chat_id)
        await add_history(rel_id, uid, f"🥂 Активирован пакет «{pm['label']}» (+{pm['sparks']} 💓)")
        txt, kb = await render_sparks_panel(rel_id, int(rel.get("level") or 1), chat_id)
        await _show_panel(call.message, txt, kb)
        return await call.answer(f"✅ Зачислено +{pm['sparks']:,} 💓!".replace(",", " "), show_alert=True)

    if act == "cert":
        await call.answer("📜 Рисую Свидетельство о союзе...")
        u1 = await db.get_user(rel["user1_id"])
        u2 = await db.get_user(rel["user2_id"])
        n1 = (u1["first_name"] if u1 else None) or str(rel["user1_id"])
        n2 = (u2["first_name"] if u2 else None) or str(rel["user2_id"])
        try:
            jpg = await generate_union_certificate(
                bot, rel_id, rel["user1_id"], n1, rel["user2_id"], n2, int(rel["created_at"])
            )
            kb = _back_kb(rel_id)
            await call.message.answer_photo(
                BufferedInputFile(jpg, filename="moxxi_union.jpg"),
                caption=(
                    f"📜 <b>Свидетельство о союзе #{6000000 + rel_id}</b>\n"
                    f"💑 {mention_id(rel['user1_id'], n1)} & {mention_id(rel['user2_id'], n2)}"
                ),
                reply_markup=kb,
            )
        except Exception as e:
            await call.message.answer(f"⚠️ Не удалось сформировать сертификат: {html.escape(str(e))}")
        return

    if act == "history":
        rows = await get_history(rel_id, 15)
        if not rows:
            txt = "📖 <b>История союза</b>\n\nСобытий пока немного — развивайте союз, покупайте дом и дарите подарки!"
        else:
            lines = ["📖 <b>История вашего союза:</b>\n"]
            for r in rows:
                dt = time.strftime("%d.%m %H:%M", time.localtime(int(r["ts"] or 0)))
                lines.append(f"• <code>{dt}</code> — {html.escape(r['event_text'])}")
            txt = "\n".join(lines)
        await _show_panel(call.message, txt, _back_kb(rel_id))
        return await call.answer()

    if act in ("menu_open", "menu_close"):
        from h_relations import rel_main_keyboard
        user_rels = await db.get_user_relationships(uid)
        cur_idx = next((i + 1 for i, r in enumerate(user_rels) if r["id"] == rel_id), 1)
        st = await get_world_state(rel_id, chat_id)
        kb = rel_main_keyboard(
            rel_id, uid, len(user_rels), cur_idx,
            menu_open=(act == "menu_open"),
            season_lvl=int(st.get("season_claimed") or 0),
        )
        try:
            await call.message.edit_reply_markup(reply_markup=kb)
        except Exception:
            pass
        return await call.answer()

    if act == "more":
        fam_kids = await get_family_players(rel_id)
        txt = (
            f"⚙️ <b>Дополнительно о союзе</b>\n\n"
            f"👶 Игроков-детей в семье: <b>{len(fam_kids)}</b>\n"
            f"• <code>отн команды</code> — все команды союза\n"
            f"• <code>мойпол</code> — сменить пол\n"
            f"• <code>развод</code> — расторгнуть текущий союз"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🖼 Фон открытки", callback_data=f"rel_ui:bg:{rel_id}"),
                InlineKeyboardButton(text="💍 Кольца / Имущество", callback_data=f"rel_ui:shop:{rel_id}"),
            ],
            [
                InlineKeyboardButton(text="🏦 Общак", callback_data=f"rel_ui:bank:{rel_id}"),
                InlineKeyboardButton(text="🏭 Бизнес", callback_data=f"rel_ui:biz:{rel_id}"),
            ],
            [
                InlineKeyboardButton(text="🏆 Топ ОТН", callback_data=f"rel_ui:top:{rel_id}"),
                InlineKeyboardButton(text="👩‍❤️‍👨 Пары беседы", callback_data=f"rel_w:pairs_chat:{rel_id}"),
            ],
            [
                InlineKeyboardButton(text="📖 Команды и справка", callback_data=f"rel_w:help:{rel_id}"),
                InlineKeyboardButton(text="🔙 В меню союза", callback_data=f"rel_ui:main:{rel_id}"),
            ],
        ])
        await _show_panel(call.message, txt, kb)
        return await call.answer()

    await call.answer()
