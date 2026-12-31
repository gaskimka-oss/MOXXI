"""Пассивные обработчики: вход в группу, запрос прав, автовыдача ранга владельцу,
приветствие участников, триггеры, учёт активности.
Подключается ПОСЛЕДНИМ, чтобы не перехватывать команды."""
from __future__ import annotations

import html
import json
import time

from aiogram import Bot, F, Router
from aiogram.filters import IS_MEMBER, IS_NOT_MEMBER, ChatMemberUpdatedFilter
from aiogram.types import (CallbackQuery, ChatMemberUpdated, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

import db
from config import MSG_REWARD, MSG_REWARD_COOLDOWN, XP_PER_MESSAGE
from core_ranks import get_rank, require, set_rank
from core_registry import Cmd, MAX_RANK, RANK_NAMES, stars
from utils import mention, mention_id, money

router = Router(name="passive")

# Права, которые бот просит при добавлении в группу.
# Telegram сам покажет чекбоксы при выдаче админки по этой ссылке.
NEEDED_RIGHTS = (
    "change_info+delete_messages+restrict_members+invite_users+pin_messages+manage_chat"
)


def _rights_url(bot_username: str, is_forum: bool = False) -> str:
    rights = NEEDED_RIGHTS + ("+manage_topics" if is_forum else "")
    return f"https://t.me/{bot_username}?startgroup&admin={rights}"


def _check_member_rights(member, is_forum: bool = False) -> tuple[bool, list[str]]:
    """Проверяет статус администратора бота и список недостающих прав."""
    if not member or getattr(member, "status", "") != "administrator":
        return False, []
    missing = []
    if not getattr(member, "can_change_info", False):
        missing.append("🔧 Управление группой")
    if not getattr(member, "can_delete_messages", False):
        missing.append("🗑 Удаление сообщений")
    if not getattr(member, "can_restrict_members", False):
        missing.append("🚫 Блокировка пользователей")
    if not getattr(member, "can_pin_messages", False):
        missing.append("📌 Закрепление сообщений")
    if not getattr(member, "can_invite_users", False):
        missing.append("🔗 Приглашение по ссылке")
    if is_forum and not getattr(member, "can_manage_topics", False):
        missing.append("📂 Управление темами")
    return True, missing


def _rights_kb(bot_username: str, is_forum: bool = False, all_ok: bool = False) -> InlineKeyboardMarkup:
    """Кнопки выдачи и проверки прав бота."""
    if all_ok:
        first = InlineKeyboardButton(text="✅ Права админа выданы", callback_data="chk:rights")
    else:
        first = InlineKeyboardButton(text="⚙️ Выдать права администратора", url=_rights_url(bot_username, is_forum))
    return InlineKeyboardMarkup(inline_keyboard=[
        [first, InlineKeyboardButton(text="🩺 Проверить права", callback_data="chk:rights")],
    ])


def build_onboarding_card(
    bot_username: str,
    is_forum: bool,
    is_admin: bool,
    missing: list[str],
    view_mode: str | None = None,
    creator_info: str = "",
    bonus_info: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    """Собирает карточку авто-приветствия при входе с ✅ и ❌ по типу группы."""
    view = view_mode if view_mode in ("forum", "single") else ("forum" if is_forum else "single")

    if not is_admin:
        rights_line = (
            "⚠️ <b>Права админа не выданы:</b> нажмите кнопку ниже, "
            "чтобы работали <code>бан</code>, <code>мут</code>, удаление и команды без <code>/</code>."
        )
    elif missing:
        rights_line = "⚠️ <b>Бот администратор, но не хватает прав:</b> " + ", ".join(missing)
    else:
        rights_line = "✅ <b>Права администратора:</b> выданы, все команды активны!"

    meta_parts = []
    if creator_info:
        meta_parts.append(creator_info.strip())
    if bonus_info:
        meta_parts.append(bonus_info.strip())
    meta_block = ("\n<blockquote>" + "\n\n".join(meta_parts) + "</blockquote>") if meta_parts else ""

    if view == "forum":
        detected = "📂 <b>Определён тип группы: Группа по темам (Форум)</b>"
        mismatch = (
            "\n\nℹ️ <i>Сейчас в Telegram темы выключены (1 чат) — "
            "возможности ниже откроются, если включите «Темы» в настройках группы.</i>"
            if not is_forum else ""
        )
        body = (
            "\n\n<b>Что работает в группе по темам:</b>\n"
            "✅ <b>Вся экономика, казна, кланы и биржа</b> — бизнесы, кейсы, квесты, рыбалка и крафт\n"
            "✅ <b>Полная модерация и защита</b> — <code>бан</code>, <code>мут</code>, <code>варн</code>, антиспам, капча, чистка, триггеры, автонаказания\n"
            "✅ <b>Отношения (<code>отн</code>) и РП</b> — пары, сертификат, дом, питомцы, дети 2.0, Таро и РП-действия\n"
            "✅ <b>Отдельная ветка под казино и игры</b> (<code>тема граммы</code>) — слоты, рулетка, мины, краш, дуэли не спамят в общий чат\n"
            "✅ <b>Отдельная ветка под анкеты</b> (<code>тема описания</code>) — шаблоны и приветствие новичков в одной комнате\n"
            "✅ <b>Ветки под боссов, правила, СМС и анонсы</b> — рейдовые боссы, новости, розыгрыши и жалобы по своим вкладкам\n"
            "✅ <b>Автонастройка в 1 клик</b> (<code>темы</code> / <code>автонастройка</code>) — бот сам создаёт нужные ветки и разносит команды\n\n"
            "<b>Ограничения и что учитывать:</b>\n"
            "❌ <b>Telegram X</b> не поддерживает интерфейс тем — таким людям виден сплошной чат (лечит обычный Telegram или <code>режим чата</code> → смешанный)\n"
            "❌ Без права <i>«Управление темами»</i> бот не сможет сам создавать или переоткрывать закрытые ветки\n"
            "❌ При жёсткой привязке ветки (игры/анкеты) бот будет перенаправлять участников из других тем в нужную ветку\n\n"
            "📖 <code>команды</code> · 📂 <code>темы</code> · ⚙️ <code>режим чата</code> · 🔐 <code>ДК</code>"
        )
        switch_btn = InlineKeyboardButton(text="💬 Что в группе с 1 чатом?", callback_data="onb:view:single")
    else:
        detected = "💬 <b>Определён тип группы: Обычная группа (1 общий чат)</b>"
        mismatch = (
            "\n\nℹ️ <i>Сейчас в вашей группе включены темы — "
            "вы смотрите памятку для обычного чата без веток.</i>"
            if is_forum else ""
        )
        body = (
            "\n\n<b>Что работает прямо в этом чате (1 чат):</b>\n"
            "✅ <b>Полная модерация и антиспам</b> — <code>бан</code>, <code>мут</code>, <code>варн</code>, фильтры, капча, репорты, автонаказания\n"
            "✅ <b>Экономика, казна, кланы и бизнесы</b> — баланс, биржа MOXXI, магазины, кейсы, квесты и бонусы\n"
            "✅ <b>Все игры и казино в одном чате</b> — слоты, рулетка, мины, краш, дуэли, кубы, рыбалка, рейдовые боссы\n"
            "✅ <b>Отношения (<code>отн</code>), браки и РП</b> — пары, сертификат, дом, питомцы, дети 2.0, топ, РП-действия и Таро\n"
            "✅ <b>Заметки, закладки, таймеры и розыгрыши</b> — работают сразу без дополнительных настроек\n"
            "✅ <b>Удобное меню <code>команды</code></b> — разделы управления темами скрыты, чтобы не путать участников\n\n"
            "<b>Чего НЕ будет в группе с 1 чатом (есть только с темами):</b>\n"
            "❌ <b>Отдельных комнат под игры, казино, анкеты, боссов и правила</b> — всё идёт в одном общем чате\n"
            "❌ <b>Команд <code>темы</code> и <code>автонастройка</code></b> — нельзя привязывать разделы к разным веткам\n"
            "❌ <b>Изоляции флуда</b> — ставки в казино, дуэли, анкеты и уведомления идут вперемешку с общением\n"
            "❌ <b>Отдельных веток модерации и жалоб</b> — логи и уведомления приходят сюда же или в ЛС\n\n"
            "📖 Пишите сразу <code>команды</code> или <code>профиль</code> — всё уже готово к работе!"
        )
        switch_btn = InlineKeyboardButton(text="📂 Что есть в группе с темами?", callback_data="onb:view:forum")

    text = f"👋 <b>Спасибо за добавление!</b>\n\n{detected}\n{rights_line}{meta_block}{mismatch}{body}"

    all_ok = is_admin and not missing
    if all_ok:
        rights_row = [
            InlineKeyboardButton(text="✅ Права админа выданы", callback_data="chk:rights"),
            InlineKeyboardButton(text="🩺 Проверить права", callback_data="chk:rights"),
        ]
    else:
        rights_row = [
            InlineKeyboardButton(text="⚙️ Выдать права администратора", url=_rights_url(bot_username, is_forum)),
            InlineKeyboardButton(text="🩺 Проверить права", callback_data="chk:rights"),
        ]

    kb = InlineKeyboardMarkup(inline_keyboard=[
        rights_row,
        [switch_btn, InlineKeyboardButton(text="📖 Команды", callback_data="onb:help")],
    ])
    return text, kb


async def refresh_onboarding_message(
    bot: Bot,
    chat,
    member=None,
    view_mode: str | None = None,
    fallback_message: Message | None = None,
) -> bool:
    """Обновляет приветственную карточку группы в-месте при изменении прав или переключении."""
    cid = chat.id
    is_forum = bool(getattr(chat, "is_forum", False))
    me = await bot.me()
    if member is None:
        try:
            member = await bot.get_chat_member(cid, me.id)
        except Exception:
            member = None
    is_admin, missing = _check_member_rights(member, is_forum)

    raw_meta = await db.get_setting(cid, "onboarding_meta", "")
    creator_info, bonus_info = "", ""
    if raw_meta:
        try:
            meta = json.loads(raw_meta)
            creator_info = meta.get("creator_info", "")
            bonus_info = meta.get("bonus_info", "")
        except Exception:
            pass

    text, kb = build_onboarding_card(
        me.username, is_forum, is_admin, missing,
        view_mode=view_mode, creator_info=creator_info, bonus_info=bonus_info,
    )

    msg_id_raw = await db.get_setting(cid, "onboarding_msg_id", "")
    target_msg_id = int(msg_id_raw) if msg_id_raw and msg_id_raw.isdigit() else 0
    if not target_msg_id and fallback_message is not None:
        target_msg_id = fallback_message.message_id

    if target_msg_id:
        try:
            await bot.edit_message_text(
                chat_id=cid,
                message_id=target_msg_id,
                text=text,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            return True
        except Exception as e:
            if "message is not modified" in str(e).lower():
                return True
    return False


@router.my_chat_member(ChatMemberUpdatedFilter(IS_NOT_MEMBER >> IS_MEMBER))
async def on_added(event: ChatMemberUpdated, bot: Bot):
    """Бота добавили в группу: определяем тип группы, выдаём ранг и шлём карточку ✅/❌."""
    if event.chat.type not in {"group", "supergroup"}:
        return
    cid = event.chat.id
    is_forum = bool(getattr(event.chat, "is_forum", False))
    await db.register_chat(cid, event.chat.title)
    await db.track_daily_group_add(cid)

    cur_mode = await db.get_setting(cid, "chat_mode", "auto")
    if cur_mode in ("", "auto"):
        await db.set_setting(cid, "chat_mode", "topics" if is_forum else "single")

    creator_info = ""
    try:
        admins = await bot.get_chat_administrators(cid)
        for adm in admins:
            if adm.status == "creator" and adm.user and not adm.user.is_bot:
                await set_rank(cid, adm.user.id, MAX_RANK, by=0)
                await db.touch_user(adm.user.id, adm.user.username, adm.user.first_name)
                creator_info = f"👑 Создателю {mention_id(adm.user.id, adm.user.first_name)} выдан ранг <b>7⭐ Владелец чата</b>"
                break
    except Exception:
        pass

    bonus_info = ""
    try:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS chat_treasury ("
            "chat_id INTEGER PRIMARY KEY, "
            "balance INTEGER NOT NULL DEFAULT 0, "
            "updated_at INTEGER NOT NULL DEFAULT 0)"
        )
        row_treasury = await db.fetchone("SELECT balance FROM chat_treasury WHERE chat_id=?", (cid,))
        if not row_treasury:
            now_ts = int(time.time())
            await db.execute(
                "INSERT INTO chat_treasury (chat_id, balance, updated_at) VALUES (?, 1000000, ?)",
                (cid, now_ts)
            )
            adder_uid = event.from_user.id if event.from_user else 0
            if adder_uid and not (event.from_user and event.from_user.is_bot):
                vip_until = now_ts + 7 * 86400
                await db.set_vip(adder_uid, vip_until, level=1)
                bonus_info = (
                    f"🎁 <b>Бонус подключения:</b> <b>1 000 000 монет</b> в казну + "
                    f"<b>VIP 7 дн.</b> для {mention_id(adder_uid, event.from_user.first_name)}"
                )
    except Exception:
        pass

    me = await bot.me()
    is_admin, missing = _check_member_rights(event.new_chat_member, is_forum)
    text, kb = build_onboarding_card(
        me.username, is_forum, is_admin, missing,
        creator_info=creator_info, bonus_info=bonus_info,
    )

    try:
        sent = await bot.send_message(
            cid, text, reply_markup=kb, disable_web_page_preview=True,
        )
        await db.set_setting(cid, "onboarding_msg_id", str(sent.message_id))
        await db.set_setting(
            cid,
            "onboarding_meta",
            json.dumps({"creator_info": creator_info, "bonus_info": bonus_info}, ensure_ascii=False),
        )
    except Exception:
        pass


@router.my_chat_member(ChatMemberUpdatedFilter(IS_MEMBER >> IS_MEMBER))
async def on_rights_changed(event: ChatMemberUpdated, bot: Bot):
    """Боту выдали, изменили или забрали права — обновляем карточку и уведомляем."""
    if event.chat.type not in {"group", "supergroup"}:
        return
    cid = event.chat.id
    old = event.old_chat_member
    new = event.new_chat_member
    old_status = getattr(old, "status", "")
    new_status = getattr(new, "status", "")
    is_forum = bool(getattr(event.chat, "is_forum", False))
    me = await bot.me()

    # Права ЗАБРАЛИ (был administrator -> стал member / restricted)
    if old_status == "administrator" and new_status != "administrator":
        updated = await refresh_onboarding_message(bot, event.chat, member=new)
        try:
            note = (
                "⚠️ <b>У бота забрали права администратора!</b>\n"
                + ("<i>Приветственная карточка выше обновлена.</i>\n\n" if updated else "\n")
                + "Без прав админа не работают <code>бан</code>, <code>мут</code>, удаление сообщений и команды без слэша."
            )
            await bot.send_message(
                cid, note, reply_markup=_rights_kb(me.username, is_forum, all_ok=False),
                disable_web_page_preview=True,
            )
        except Exception:
            pass
        return

    if new_status != "administrator":
        return

    is_admin, missing = _check_member_rights(new, is_forum)
    updated = await refresh_onboarding_message(bot, event.chat, member=new)

    try:
        if missing:
            await bot.send_message(
                cid,
                "⚠️ <b>Права обновлены, но ещё не хватает:</b>\n"
                + "\n".join(f"• {m}" for m in missing)
                + "\n\nБез них часть команд работать не будет.",
                reply_markup=_rights_kb(me.username, is_forum, all_ok=False),
                disable_web_page_preview=True,
            )
        else:
            await bot.send_message(
                cid,
                "✅ <b>Права выданы — сообщение обновилось!</b>\n"
                "Бот полностью готов к работе: <code>команды</code> · <code>ДК</code> · <code>проверка</code>"
                if updated else
                "✅ <b>Все права получены — я полностью готов к работе!</b>\n"
                "📖 <code>команды</code> · 🔐 <code>ДК</code> · 🩺 <code>проверка</code>",
            )
    except Exception:
        pass


@router.callback_query(F.data.startswith("onb:"))
async def cb_onboarding(call: CallbackQuery, bot: Bot):
    """Переключение сравнения Форум / 1 чат и предпросмотра /help в приветственной карточке."""
    if not call.message or call.message.chat.type not in {"group", "supergroup"}:
        return await call.answer()
    parts = call.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    await db.set_setting(call.message.chat.id, "onboarding_msg_id", str(call.message.message_id))

    if action == "view" and len(parts) > 2:
        mode = parts[2]
        await refresh_onboarding_message(
            bot, call.message.chat, view_mode=mode, fallback_message=call.message,
        )
        return await call.answer("Открыт просмотр: " + ("📂 Группа по темам" if mode == "forum" else "💬 Обычная группа (1 чат)"))

    if action == "help":
        is_forum = bool(getattr(call.message.chat, "is_forum", False))
        from h_chatset import get_effective_chat_mode
        from h_helpmenu import _menu_kb, _menu_text
        eff = await get_effective_chat_mode(call.message.chat.id, is_forum)
        try:
            await call.message.edit_text(
                _menu_text(),
                reply_markup=_menu_kb(0, is_group=True, hide_topics=(eff == "single")),
                disable_web_page_preview=True,
            )
        except Exception:
            pass
        return await call.answer()

    await call.answer()


@router.chat_member(ChatMemberUpdatedFilter(IS_NOT_MEMBER >> IS_MEMBER))
async def on_user_joined_via_invite(event: ChatMemberUpdated, bot: Bot):
    """Отслеживание входа по реферальной ссылке пиарщика группы."""
    if not event.invite_link or not event.new_chat_member or not event.new_chat_member.user:
        return
    u = event.new_chat_member.user
    if u.is_bot:
        return
    link_url = event.invite_link.invite_link
    chat_id = event.chat.id
    try:
        row = await db.fetchone(
            "SELECT user_id FROM group_pr_links WHERE chat_id=? AND invite_link=?",
            (chat_id, link_url)
        )
        if not row:
            return
        inviter_id = row["user_id"]
        if inviter_id == u.id:
            return
        import time as _t
        now = int(_t.time())
        await db.execute(
            "INSERT OR IGNORE INTO group_referrals (chat_id, inviter_id, joined_user_id, joined_at) "
            "VALUES (?, ?, ?, ?)",
            (chat_id, inviter_id, u.id, now)
        )
        # Награда пиарщику за приглашение
        await db.add_coins(inviter_id, 250)
        # Если состоит в клане — клану начисляется казна
        clan_row = await db.fetchone("SELECT clan_id FROM clan_members WHERE user_id=?", (inviter_id,))
        if clan_row:
            await db.execute("UPDATE clans SET balance=balance+100 WHERE id=?", (clan_row["clan_id"],))
    except Exception:
        pass


@router.my_chat_member()
async def on_my_chat_member_change(event: ChatMemberUpdated):
    # Если бота выгнали или он покинул чат из любого статуса (участник или админ)
    if event.new_chat_member.status in ("left", "kicked"):
        await db.execute("DELETE FROM chats WHERE chat_id=?", (event.chat.id,))
        await db.execute("DELETE FROM chat_stats WHERE chat_id=?", (event.chat.id,))
        await db.execute("DELETE FROM hidden_chats WHERE chat_id=?", (event.chat.id,))
        await db.set_setting(event.chat.id, "onboarding_msg_id", "")
        await db.set_setting(event.chat.id, "chat_mode", "auto")


@router.message(F.new_chat_members)
async def on_new_members(message: Message, bot: Bot):
    me = await bot.me()
    tmpl = await db.get_setting(message.chat.id, "greeting")
    for u in message.new_chat_members or []:
        if u.id == me.id or u.is_bot:
            continue
        await db.touch_user(u.id, u.username, u.first_name)
        try:
            import core_members
            await core_members.remember_member(message.chat.id, u.id, "member", True)
        except Exception:
            pass
        # Проверка включена ли капча «Я человек»
        captcha_on = (await db.get_setting(message.chat.id, "captcha", "0") == "1")
        if captcha_on:
            from h_mod_bans import MUTE_OFF
            try:
                await bot.restrict_chat_member(message.chat.id, u.id, MUTE_OFF)
            except Exception:
                pass
            kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="🤖 Я человек, впустите! ✅", callback_data=f"cpt:{message.chat.id}:{u.id}")
            ]])
            c_msg = await message.answer(
                f"👋 Приветствуем, {mention(u)}!\n\n"
                f"🛡 <b>В чате включена капча-защита от ботов.</b>\n"
                f"Нажмите кнопку ниже в течение 3 минут, чтобы подтвердить, что вы человек, и получить право писать в чат:",
                reply_markup=kb
            )
            import asyncio as _a
            _a.create_task(_del_later(c_msg, 180))
            continue

        # Специальное приветствие для официального чата сообщества Moxxi
        comm_chat = await db.get_global_setting("global_community_chat", "")
        chat_u = getattr(message.chat, "username", "") or ""
        is_official = False
        if comm_chat:
            if str(message.chat.id) == comm_chat:
                is_official = True
            elif chat_u and (f"@{chat_u.lower()}" == comm_chat.lower() or f"https://t.me/{chat_u.lower()}" == comm_chat.lower()):
                is_official = True
        if chat_u.lower() == "moxxi_chat":
            is_official = True

        if is_official:
            card = (
                f"💜 ✨ <b>ДОБРО ПОЖАЛОВАТЬ В MOXXI COMMUNITY!</b> ✨ 💜\n"
                f"✦ ════════ • ⊰ 💖 🔮 🎰 🏢 ⚔️ 🪙 👑 ⊱ • ════════ ✦\n\n"
                f"👋 Приветствуем тебя в нашем официальном чате, {mention(u)}!\n"
                f"Ты попал в эпицентр азарта, клановых войн, экономики и умного ИИ!\n\n"
                f"🔮 <b>Навигация по темам сообщества:</b>\n"
                f"• 💬 <b>Общение</b> — знакомства, флуд, поиск союзников и кланов;\n"
                f"• 🤖 <b>Команды & ИИ</b> — тесты команд и ответы ИИ-помощника;\n"
                f"• 💡 <b>Идеи & Фидбек</b> — ваши предложения для обновлений;\n"
                f"• ⭐ <b>Отзывы & Звёзды</b> — честные отзывы игроков о покупках.\n\n"
                f"🎁 <b>Быстрый старт для новичка:</b>\n"
                f"• <code>бонус</code> — забрать ежедневный куш (до 30 000 🪙);\n"
                f"• <code>рулетка</code> — крутить Колесо Фортуны раз в день бесплатно;\n"
                f"• <code>квесты</code> — 3 ежедневных задания за щедрую награду;\n"
                f"• <code>меню</code> — открыть интерактивное главное меню.\n\n"
                f"🤖 <b>Нужна помощь?</b> Просто напиши <code>ии [твой вопрос]</code> в ветке команд или ответь на сообщение бота!\n"
                f"✦ ══════════════════════════════════ ✦\n"
                f"🍷 <i>Желаем приятного отдыха, верных друзей и лёгких побед!</i>"
            )
            comm_kb = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="🎁 Забрать бонус", url=f"https://t.me/{me.username}?start=bonus"),
                    InlineKeyboardButton(text="🤖 Задать вопрос ИИ", switch_inline_query_current_chat="ии как начать игру?")
                ],
                [
                    InlineKeyboardButton(text="📜 Правила сообщества", callback_data="chat_rules_btn"),
                    InlineKeyboardButton(text="📖 Меню бота", url=f"https://t.me/{me.username}?start=menu")
                ]
            ])
            await message.answer(card, reply_markup=comm_kb)
            continue

        ai_welc = (await db.get_setting(message.chat.id, "ai_welcome", "0") == "1")
        if ai_welc:
            try:
                from h_ai_features import generate_ai_welcome
                w_text = await generate_ai_welcome(u.first_name or "Боец", message.chat.title or "наш чат")
                await message.answer(f"{mention(u)}, {w_text}")
            except Exception:
                bal = (await db.get_user(u.id))["balance"]
                await message.answer(f"👋 Добро пожаловать, {mention(u)}!\n"
                                     f"🍬 Стартовый баланс: <b>{money(bal)}</b> — /команды")
        elif tmpl:
            text = (tmpl.replace("%имя%", html.escape(u.first_name or ""))
                        .replace("%чат%", html.escape(message.chat.title or "")))
            await message.answer(text)
        else:
            bal = (await db.get_user(u.id))["balance"]
            await message.answer(f"👋 Добро пожаловать, {mention(u)}!\n"
                                 f"🍬 Стартовый баланс: <b>{money(bal)}</b> — /команды")

        import time as _t
        await db.execute(
            "INSERT OR IGNORE INTO first_seen (chat_id, user_id, ts) VALUES (?,?,?)",
            (message.chat.id, u.id, int(_t.time())))

        from h_userinfo import (TEMPLATE, get_form_topic, needs_form,
                                topic_link)
        if await needs_form(message.chat.id, u.id):
            ft = await get_form_topic(message.chat.id)
            try:
                if ft:
                    link = topic_link(message.chat.id, ft)
                    # Оповещение новичка в основном чате
                    welcome_desc = await message.answer(
                        f"👋 {mention(u)}, добро пожаловать в чат!\n\n"
                        f"📝 <b>Чтобы общаться, сначала создайте своё описание в теме:</b>\n"
                        f"👉 {link}\n\n"
                        f"📌 Посмотреть образец: напишите <code>шаблон</code>, а затем отправьте своё описание через <code>+описание</code>.",
                        disable_web_page_preview=True
                    )
                    import asyncio as _a
                    _a.create_task(_del_later(welcome_desc, 180))

                    # Сам шаблон анкеты отправляем в тему описаний
                    hello = await message.bot.send_message(
                        message.chat.id,
                        f"📝 {mention(u)}, добро пожаловать!\n\n"
                        f"Скопируйте форму ниже, заполните данные и отправьте в эту тему:\n\n"
                        f"<code>{TEMPLATE}</code>\n\n"
                        f"<i>После этого вы сможете общаться во всех темах чата! ✨</i>",
                        message_thread_id=ft,
                        disable_web_page_preview=True)
                    _a.create_task(_del_later(hello, 600))
                else:
                    hello = await message.answer(
                        f"📝 {mention(u)}, заполните описание, чтобы писать "
                        f"в чат.\n\n"
                        f"Посмотреть образец: <code>шаблон</code>, сохранить: <code>+описание</code>\n\n"
                        f"<code>{TEMPLATE}</code>",
                        disable_web_page_preview=True)
                    import asyncio as _a
                    _a.create_task(_del_later(hello, 300))
            except Exception:
                pass


async def _del_later(msg, delay: int = 60) -> None:
    try:
        import asyncio
        await asyncio.sleep(delay)
        await msg.delete()
    except Exception:
        pass


# ================== КАПЧА: ОБРАБОТЧИКИ И КОМАНДЫ ==================

@router.callback_query(F.data.startswith("cpt:"))
async def cb_captcha_verify(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    cid = int(parts[1])
    uid = int(parts[2])
    if call.from_user.id != uid:
        return await call.answer("⛔️ Эта проверка предназначена для другого участника!", show_alert=True)
    from h_mod_bans import MUTE_ON
    try:
        await bot.restrict_chat_member(cid, uid, MUTE_ON)
    except Exception:
        pass
    await call.answer("✅ Проверка успешно пройдена! Добро пожаловать!", show_alert=False)
    try:
        await call.message.edit_text(f"✅ {mention(call.from_user)} успешно прошёл проверку «Я человек»! Добро пожаловать в чат! 🎉")
    except Exception:
        pass
    import asyncio as _a
    _a.create_task(_del_later(call.message, 5))


@router.message(Cmd("+капча", "-капча", "капча",
                    "+антибот", "-антибот", "антибот", "+анти бот", "-анти бот", "анти бот",
                    "+защита от ботов", "-защита от ботов", "защита от ботов",
                    section=6, rank=0,
                    usage="антибот [вкл/выкл]", desc="Проверка новых участников кнопкой «Я человек»"))
async def cmd_captcha_toggle(message: Message, bot: Bot, args: str = "", **kw):
    a = (args or "").strip().lower()
    cmd_name = (kw.get("cmd_name") or (message.text or "")).strip().lower()

    # Включение (+антибот, капча вкл, +капча, +защита от ботов)
    if cmd_name.startswith(("+антибот", "+анти бот", "+капча", "+защита от ботов")) or a in {"вкл", "on", "1", "да", "enable"}:
        if not await require(message, bot, 3):
            return
        await db.set_setting(message.chat.id, "captcha", "1")
        return await message.reply("🛡 <b>Защита от ботов (капча) включена!</b>\nНовые участники будут замьючены, пока не нажмут кнопку «✅ Я человек».")

    # Выключение (-антибот, капча выкл, -капча, -защита от ботов)
    if cmd_name.startswith(("-антибот", "-анти бот", "-капча", "-защита от ботов")) or a in {"выкл", "off", "0", "нет", "disable"}:
        if not await require(message, bot, 3):
            return
        await db.set_setting(message.chat.id, "captcha", "0")
        return await message.reply("⚪️ <b>Защита от ботов (капча) выключена.</b> Новые участники сразу могут писать в чат.")

    # Просмотр статуса доступен любому участнику
    cur = await db.get_setting(message.chat.id, "captcha", "0")
    state = "🟢 включена" if cur == "1" else "🔴 выключена"
    await message.reply(
        f"🤖 <b>Защита от ботов (Капча):</b> {state}\n\n"
        f"• Включить: <code>+антибот</code> (или <code>капча вкл</code>)\n"
        f"• Выключить: <code>-антибот</code> (или <code>капча выкл</code>)"
    )


async def transcribe_voice(message: Message, bot: Bot) -> None:
    """Слушает голосовое или кружок и присылает текст ответом.

    Само сообщение не трогаем — просто добавляем расшифровку,
    чтобы можно было прочитать, если некогда слушать.
    """
    try:
        import core_stt as stt
        if not stt.available():
            return
        if await db.get_setting(message.chat.id, "stt", "1") != "1":
            return

        obj = message.voice or message.video_note
        if obj is None:
            return
        if (obj.duration or 0) > stt.MAX_SECONDS:
            return
        if (obj.file_size or 0) > stt.MAX_BYTES:
            return

        f = await bot.get_file(obj.file_id)
        buf = await bot.download_file(f.file_path)
        audio = buf.read()
        name = "voice.ogg" if message.voice else "circle.mp4"

        text = await stt.transcribe(audio, name)
        if not text:
            return

        kind = "🎙 Голосовое" if message.voice else "⭕️ Кружок"
        who = mention(message.from_user)
        mm, ss = divmod(int(obj.duration or 0), 60)
        dur = f"{mm}:{ss:02d}"
        body = html.escape(text[:3500])
        try:
            await message.reply(
                f"{kind} от {who} · {dur}\n\n💬 {body}",
                disable_web_page_preview=True)
        except Exception:
            pass
    except Exception as e:
        import logging
        logging.getLogger("moxxibot").warning("расшифровка: %s", str(e)[:150])


# ── Медиа от тех, кто без описания ──────────────────────────────────
MEDIA_BLOCK = (F.voice | F.video_note | F.sticker | F.animation | F.photo
               | F.video | F.audio | F.document)


@router.message(MEDIA_BLOCK)
async def media_gate(message: Message, bot: Bot):
    """Пока описание не заполнено — никаких кружочков, голосовых и медиа."""
    if message.chat.type == "private":
        return
    if not message.from_user or message.from_user.is_bot:
        return
    uid = message.from_user.id

    # Проверка ночного режима («Тихий час»: запрет стикеров/медиа)
    try:
        from h_nightmode import check_night_restrictions
        if await check_night_restrictions(message, bot):
            return
    except Exception:
        pass

    from core_ranks import effective_rank
    from config import OWNER_ID
    is_staff = (uid == OWNER_ID) or (await effective_rank(message, bot) >= 1)
    if is_staff or message.reply_to_message:
        if message.voice or message.video_note:
            import asyncio as _a
            from h_ai_features import process_voice_message
            _a.create_task(process_voice_message(message, bot))
        return

    from h_userinfo import (get_form_topic, needs_form, topic_id,
                                   topic_link)
    if not await needs_form(message.chat.id, uid):
        # голосовое или кружок — расшифруем в текст
        if message.voice or message.video_note:
            import asyncio as _a
            from h_ai_features import process_voice_message
            _a.create_task(process_voice_message(message, bot))
        return

    try:
        await message.delete()
    except Exception:
        pass

    if await db.cooldown_left(uid, "form_media", 90):
        return
    await db.set_cooldown(uid, "form_media")
    ft = await get_form_topic(message.chat.id)
    link = topic_link(message.chat.id, ft) if ft else ""
    try:
        warn = await message.bot.send_message(
            message.chat.id,
            f"🔇 {mention(message.from_user)}, голосовые, кружочки и медиа "
            f"будут доступны после описания.\n\n"
            + (f"✍️ Заполнить: {link}" if link else
               "✍️ Заполнить: команда <code>шаблон</code>"),
            message_thread_id=ft or None,
            disable_web_page_preview=True)
        import asyncio as _a
        _a.create_task(_del_later(warn, 60))
    except Exception:
        pass


@router.message(F.text | F.caption)
async def activity(message: Message, bot: Bot):
    """XP, монеты, триггеры и проверка обязательной анкеты."""
    if not message.from_user or message.from_user.is_bot:
        return
    uid = message.from_user.id
    text_raw = (message.text or message.caption or "").strip()

    # --- проверка ночного режима («Тихий час»: кулдаун сообщений) ---
    try:
        from h_nightmode import check_night_restrictions
        if await check_night_restrictions(message, bot):
            return
    except Exception:
        pass

    # --- интерактивные наказания и царский указ (клоун, пьяница, указ) ---
    try:
        from h_update_2_2 import check_interactive_punishments_and_decrees
        if await check_interactive_punishments_and_decrees(message, bot):
            return
    except Exception:
        pass

    # --- теплокарта активности 7x24 ---
    if message.chat and message.chat.type in {"group", "supergroup"}:
        try:
            from h_update_2_2 import record_chat_activity
            await record_chat_activity(message.chat.id)
        except Exception:
            pass

    # --- буфер для контекста в логах модерации ---
    try:
        import core_modlog as _ml
        await _ml.remember(message)
    except Exception:
        pass

    # --- автомодерация: оскорбления и мат ---
    try:
        from h_automod import handle as _automod
        if await _automod(message, bot):
            return
    except Exception:
        pass

    # --- автообразец для темы команд (ИИ + команды) ---
    try:
        from h_community_support import check_and_send_commands_sample
        if await check_and_send_commands_sample(message, bot):
            pass
    except Exception:
        pass

    # --- присланная анкета: сохраняем в любом чате ----------------------
    from h_userinfo import (LINE_RE as _LR, parse_form as _pf,
                                   _save_form as _sf, _split_lines as _sl,
                                   looks_like_form as _lf,
                                   is_topping_up as _top)
    _lines = _sl(text_raw)
    _hits = sum(1 for l in _lines if _LR.match(l.strip()))
    if len(_lines) >= 2 and _hits >= 2:
        if _pf(text_raw):
            await _sf(message, text_raw)
            return
    # дозаполнение начатой анкеты: «☆ Айди: 123» одной строкой
    elif _hits >= 1:
        _d = _pf(text_raw)
        if _d and await _top(uid, _d):
            await _sf(message, text_raw)
            return

    # --- обязательная анкета -------------------------------------------
    if message.chat.type != "private":
        from core_ranks import effective_rank
        from config import OWNER_ID
        is_staff = (uid == OWNER_ID) or (await effective_rank(message, bot) >= 1)
        is_reply = message.reply_to_message is not None

        # Стафф (хелперы, модераторы, админы, владелец) и ответы на сообщения НИКОГДА не блокируются
        if not is_staff and not is_reply:
            from h_userinfo import (LINE_RE, TEMPLATE, _save_form,
                                           _split_lines, get_form_topic,
                                           is_topping_up, looks_like_form,
                                           needs_form, parse_form,
                                           topic_id, topic_link)
            if await needs_form(message.chat.id, uid):
                form_topic = await get_form_topic(message.chat.id)
                here = topic_id(message)
                in_form_topic = (not form_topic) or (here == form_topic)

                lines = _split_lines(text_raw)
                hits = sum(1 for l in lines if LINE_RE.match(l.strip()))
                is_form = (hits >= 2 or looks_like_form(text_raw)
                           or (hits >= 1 and await is_topping_up(uid, parse_form(text_raw))))

                if is_form:
                    if in_form_topic:
                        await _save_form(message, text_raw)
                        return
                    else:
                        link = topic_link(message.chat.id, form_topic)
                        try:
                            sent = await message.reply(
                                f"📝 {mention(message.from_user)}, отправьте анкету <b>в тему описаний</b>:\n"
                                f"👉 {link}",
                                disable_web_page_preview=True
                            )
                            from h_userinfo import _autodel
                            _autodel(sent, 20)
                        except Exception:
                            pass
                        return

                try:
                    await message.delete()
                except Exception:
                    pass

                if not await db.cooldown_left(uid, "form_warn", 10):
                    await db.set_cooldown(uid, "form_warn")
                    if in_form_topic:
                        note = (f"📝 {mention(message.from_user)}, чтобы общаться в чате, "
                                f"сначала заполните описание.\n\n"
                                f"Скопируйте, заполните и отправьте прямо сюда:\n\n"
                                f"<code>{TEMPLATE}</code>")
                    else:
                        link = topic_link(message.chat.id, form_topic)
                        note = (f"⚠️ {mention(message.from_user)}, у вас ещё нет описания!\n"
                                f"Сообщения без описания удаляются.\n\n"
                                f"👉 <b>Перейдите в тему описания и создайте его:</b>\n{link}\n\n"
                                f"📌 Образец: <code>шаблон</code>, сохранить: <code>+описание</code>")
                    target_thread = here or None
                    try:
                        warn = await message.bot.send_message(
                            message.chat.id, note,
                            message_thread_id=target_thread,
                            disable_web_page_preview=True)
                        import asyncio as _a
                        _a.create_task(_del_later(warn, 7))
                    except Exception:
                        try:
                            warn2 = await message.answer(note, disable_web_page_preview=True)
                            import asyncio as _a
                            _a.create_task(_del_later(warn2, 7))
                        except Exception:
                            pass
                return
    await db.add_xp(uid, XP_PER_MESSAGE)
    # Фиксация суточной активности и прогресса квестов игрока
    try:
        await db.track_daily_activity(uid, action="msg", is_group=(message.chat.type != "private"))
        await db.update_quest_progress(uid, "chat_msgs", 1)
    except Exception:
        pass

    if message.chat.type != "private":
        # Автоматическое запоминание активной темы общения, если sms_topic ещё не задан
        tid = int(getattr(message, "message_thread_id", None) or 0)
        if tid and tid > 1:
            cur_sms = await db.get_setting(message.chat.id, "sms_topic", "0")
            if cur_sms == "0":
                from h_userinfo import get_form_topic
                from h_grams import get_gram_topic
                ft = await get_form_topic(message.chat.id)
                gt = await get_gram_topic(message.chat.id)
                if tid != ft and tid != gt:
                    await db.set_setting(message.chat.id, "sms_topic", str(tid))

        import time as _t
        await db.execute(
            "INSERT OR IGNORE INTO first_seen (chat_id, user_id, ts) VALUES (?,?,?)",
            (message.chat.id, uid, int(_t.time())))
    if not await db.cooldown_left(uid, "msg_reward", MSG_REWARD_COOLDOWN):
        await db.add_balance(uid, MSG_REWARD)
        await db.set_cooldown(uid, "msg_reward")

    raw_txt = (message.text or message.caption or "").strip()
    # ── ИИ-Автоответчик в теме команд и по вопросам новичков ────────────────
    if message.chat.type != "private" and raw_txt and not (message.from_user and message.from_user.is_bot):
        if not raw_txt.startswith(("/", "!", ".")):
            cmd_t = await db.get_setting(message.chat.id, "commands_topic", "0")
            tid = getattr(message, "message_thread_id", None) or 0
            global_c_chat = await db.get_global_setting("global_commands_chat", "")
            global_c_topic = await db.get_global_setting("global_commands_topic", "")
            if not global_c_topic:
                global_c_topic = await db.get_global_setting("global_commands_chat_topic", "")

            is_cmd_topic = False
            if cmd_t != "0" and str(tid) == cmd_t:
                is_cmd_topic = True
            elif global_c_chat and str(message.chat.id) == global_c_chat:
                if not global_c_topic or str(tid) == global_c_topic:
                    is_cmd_topic = True

            low_text = raw_txt.lower()
            starts_as_question = any(low_text.startswith(p) for p in (
                "как сделать ", "как работает ", "как грабить", "как завести ", "как играть ",
                "как заработать ", "как поднять ", "как купить ", "как создать ", "как перевести ",
                "как настроить ", "как получить ", "что делает команда ", "подскажите как "
            ))

            if is_cmd_topic or starts_as_question:
                # Если включен образец оформления темы
                sample_on = (await db.get_setting(message.chat.id, "sample_topic_enabled", "0") == "1")
                if sample_on and not await db.cooldown_left(uid, "sample_hint_cd", 180):
                    await db.set_cooldown(uid, "sample_hint_cd")
                    try:
                        await message.reply(
                            "💡 <b>Образец правильного вопроса:</b>\n"
                            "<code>❓ Вопрос: [ваш вопрос]</code>\n"
                            "<code>💬 Подробности: [название команды / описание ситуации]</code>"
                        )
                    except Exception:
                        pass

                from h_community_support import handle_ai_command_question
                await handle_ai_command_question(message, bot, raw_txt)
                return

    text = raw_txt.lower()
    if message.chat.type != "private" and text:
        rows = await db.fetchall("SELECT pattern, answer FROM triggers WHERE chat_id=?",
                                 (message.chat.id,))
        for r in rows:
            p = (r["pattern"] or "").lower()
            if p and (p == text or p in text):
                try:
                    await message.reply(r["answer"])
                except Exception:
                    pass
                break
