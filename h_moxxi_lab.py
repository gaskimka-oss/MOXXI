"""MOXXI experimental command directory and first steps, without data writes."""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from core_registry import REGISTRY, Cmd

router = Router(name="moxxi_lab")

LAB_COMMANDS = {
    "Игрокам": (
        "первые шаги", "мой рейтинг", "моя выписка", "оборот граммов",
        "бизнес бюджет", "сравнение предприятий", "активность по дням",
        "ищу напарника", "напарники", "не ищу напарника",
        "ссылка сообщения", "ссылка темы",
    ),
    "Админам": (
        "сроки модерации", "пробелы доказательств", "снятые наказания",
        "пульс модерации", "сверка санкций", "очередь офлайн", "источники мер",
        "часы модерации",
    ),
}

_GUIDE = {
    "start": (
        "🧭 <b>Первые шаги в MOXXI</b>\n\n"
        "Выбери, чего хочется прямо сейчас. Бот покажет команды, но ничего не купит и не спишет."
    ),
    "earn": (
        "💰 <b>Заработать первые граммы</b>\n\n"
        "1. <code>бонус</code> — забрать награду, если она доступна.\n"
        "2. <code>баланс</code> — проверить кошелёк.\n"
        "3. <code>бизнесы</code> — открыть список предприятий.\n\n"
        "Если в чате есть отдельная игровая тема, используй команды там."
    ),
    "quest": (
        "📜 <b>Найти первое задание</b>\n\n"
        "1. Напиши <code>квесты</code> в игровой теме.\n"
        "2. Выбери задание, которое можешь выполнить здесь.\n"
        "3. Открой <code>квесты</code> снова, чтобы проверить прогресс."
    ),
    "social": (
        "☃️ <b>Поиграть с другими</b>\n\n"
        "<code>ищу напарника</code> — добровольно появиться на доске своей беседы.\n"
        "<code>напарники</code> — посмотреть, кто сейчас ищет компанию.\n"
        "<code>снежная дуэль @ник</code> — по три броска, без ставок, если второй игрок согласен."
    ),
}

def _guide_kb(owner: int, step: str) -> InlineKeyboardMarkup:
    options = [
        ("💰 Заработать", "earn"),
        ("📜 Квесты", "quest"),
        ("🤝 Найти компанию", "social"),
    ] if step == "start" else [("⬅️ К выбору", "start")]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=f"moxxi_lab:guide:{owner}:{key}")]
        for label, key in options
    ])

@router.message(Cmd("первые шаги", section=14, desc="Короткий интерактивный план для новичка"))
async def cmd_first_steps(message: Message, **kw):
    if message.from_user is None or message.from_user.is_bot:
        return
    await message.reply(_GUIDE["start"], parse_mode="HTML",
                        reply_markup=_guide_kb(message.from_user.id, "start"))

@router.callback_query(F.data.startswith("moxxi_lab:guide:"))
async def cb_first_steps(call: CallbackQuery):
    data = (call.data or "").split(":")
    if len(data) != 4 or data[3] not in _GUIDE or not isinstance(call.message, Message):
        return await call.answer()
    if data[2] != str(call.from_user.id):
        return await call.answer("Это меню другого игрока. Вызови «первые шаги» отдельно.", show_alert=True)
    await call.message.edit_text(_GUIDE[data[3]], parse_mode="HTML",
                                 reply_markup=_guide_kb(call.from_user.id, data[3]))
    await call.answer()

def _lab_card() -> str:
    available = {item.key: item for item in REGISTRY}
    lines = ["🧪 <b>Лаборатория MOXXI</b>", "Команды, добавленные в эту сборку:"]
    for title, commands in LAB_COMMANDS.items():
        enabled = [available[key] for key in commands if key in available]
        if not enabled:
            continue
        lines.append(f"\n<b>{title}</b>")
        for item in enabled:
            lines.append(f"• <code>{html.escape(item.usage or item.key)}</code> · {html.escape(item.desc)}")
    if len(lines) == 2:
        lines.append("Пока нет доступных команд.")
    return "\n".join(lines)

@router.message(Cmd("мокси лаборатория", section=14, desc="Список новых команд MOXXI"))
async def cmd_moxxi_lab(message: Message, **kw):
    await message.reply(_lab_card(), parse_mode="HTML")
