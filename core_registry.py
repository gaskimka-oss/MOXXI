"""Реестр команд: единый источник правды для диспетчера И для справки.

Каждая команда объявляется декоратором-фильтром Cmd(...) прямо в хэндлере,
попадает в REGISTRY и автоматически появляется в /help и в telegra.ph-справке.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from aiogram.filters import Filter
from aiogram.types import Message

# Префиксы MOXXI: !, ., /, «Мокси», «MOXXI», «Бот» + без префикса
PREFIX_CHARS = "!./"
PREFIX_WORDS = ("моккси", "мокси", "moxxi", "бот")

# Эти слова часто начинают обычные реплики, обращённые к людям. Без явного
# обращения бот обязан молчать. Команды остаются доступны через !, .,
# / или «Мокси ...». Это устраняет ответы на фразы вроде «кто играть?»,
# «выбери карту», «спасибо», «дай/дать ссылку».
EXPLICIT_ADDRESS_NAMES = {
    "кто", "шанс", "вероятность", "выбери", "выбор", "шар", "8ball",
    "рандом", "случайное число", "монетка", "монета", "правда", "действие",
    "правда или действие", "анекдот", "шутка", "погода",
    # Слишком разговорные алиасы других команд.
    "спасибо", "плюс", "сохранить", "напомни",
    # Слова разговорной речи, исключаемые от ложных триггеров в беседах:
    "дождь", "ребенок", "ребёнок", "дети", "пара", "пары", "ночь", "сон",
    "чай", "кофе", "сок", "пицца", "вода", "торт", "пять",
    "голос", "друг", "дать", "куш", "стаж", "акции",
}

SECTIONS: dict[int, str] = {
    1: "Команды модерации",
    2: "Система банов и предупреждений",
    3: "Триггеры и автонаказания",
    4: "Настройка доступа команд",
    5: "Чистка чата",
    6: "Настройка чата",
    7: "Сетка чатов",
    8: "Анкета пользователя",
    9: "Статистическая информация",
    10: "Темы модераторов",
    11: "Голосование за команды",
    12: "Антиспам и SCAM",
    13: "Экономика и бонусы",
    14: "Развлекательные команды",
    15: "Модуль «Дуэли»",
    16: "Модуль «Кубы»",
    17: "Модуль «Кланы»",
    18: "Модуль «Кружки»",
    19: "РП-команды (действия)",
    20: "Модуль «Браки»",
    21: "Модуль «Репутация»",
    22: "Модуль «Награды»",
    23: "Модуль «Закладки»",
    24: "Модуль «Заметки»",
    25: "Модуль «Таймеры»",
    26: "Модуль «Каталог»",
    27: "Модуль «Биржа MOXXI»",
    28: "Инлайн-режим",
    29: "Бизнес-бот",
    30: "Модуль «Репорты»",
    31: "Модуль «Розыгрыши»",
    32: "Интеграция с Telegram",
    33: "Монеты, бизнесы и игры",
    34: "Глобальное обновление 2.2",
    35: "Отзывы и сообщество",
    36: "Рейдовые боссы и темы",
    37: "Рыбалка и крафт",
    38: "Квесты и ачивки",
    39: "Магазин и кейсы",
    41: "VIP и VIP+ Diamond",
    42: "Голосовые и ИИ-модули",
    43: "Мини-игры",
    45: "Социальные модули и Таро",
}

SECTION_EMOJI: dict[int, str] = {
    1: "🛡", 2: "🚫", 3: "⚡️", 4: "🔐", 5: "🧹", 6: "⚙️", 7: "🕸", 8: "📝",
    9: "📊", 10: "🧵", 11: "🗳", 12: "🛰", 13: "🌑", 14: "🎲", 15: "⚔️",
    16: "🎯", 17: "🏰", 18: "⭕️", 19: "💞", 20: "💍", 21: "⭐️", 22: "🏅",
    23: "🔖", 24: "🗒", 25: "⏰", 26: "📚", 27: "💱", 28: "🔎", 29: "💼",
    30: "📣", 31: "🎁", 32: "🔗", 33: "🏢", 34: "🚀",
    35: "💬", 36: "🐉", 37: "🎣", 38: "📜", 39: "🛍", 41: "🌟",
    42: "🧠", 43: "🎮", 45: "💖",
}

MAX_RANK = 10

RANK_NAMES = {
    0: "Участник",
    1: "Стажёр",
    2: "Младший модератор",
    3: "Старший модератор",
    4: "Главный модератор",
    5: "Младший админ",
    6: "Старший админ",
    7: "Главный админ",
    8: "Технический администратор",
    9: "Заместитель",
    10: "Владелец чата",
}

# Заголовки групп в составе модерации (множественное число)
RANK_TITLES = {
    1: "Стажёры",
    2: "Младшие модераторы",
    3: "Старшие модераторы",
    4: "Главные модераторы",
    5: "Младшие админы",
    6: "Старшие админы",
    7: "Главные админы",
    8: "Технические администраторы",
    9: "Заместители",
    10: "Лидеры чата",
}

RANK_ICONS = {
    10: "👑 💖 🌟",
    9: "⚜️ 💜 💫",
    8: "💻 💙 ⚡️",
    7: "🏛 🩵 💠",
    6: "🛡 💚 ⭐️",
    5: "⚔️ 💛 ✨",
    4: "🔮 🟣 🪐",
    3: "🎖 🧡 💥",
    2: "🔰 ❤️ 🔥",
    1: "🍃 🤍 🕊",
    0: "👤",
}

RANK_RAINBOW_HEADERS = {
    10: "👑 💖 🌟 Владелец чата",
    9: "⚜️ 💜 💫 Заместитель (Зам)",
    8: "💻 💙 ⚡️ Тех. администратор",
    7: "🏛 🩵 💠 Главный админ",
    6: "🛡 💚 ⭐️ Старший админ",
    5: "⚔️ 💛 ✨ Младший админ",
    4: "🔮 🟣 🪐 Главный модератор",
    3: "🎖 🧡 💥 Старший модератор",
    2: "🔰 ❤️ 🔥 Младший модератор",
    1: "🍃 🤍 🕊 Стажёр",
}

RANK_RAINBOW_PLURAL_HEADERS = {
    10: "👑 💖 🌟 Лидеры чата",
    9: "⚜️ 💜 💫 Заместители (Замы)",
    8: "💻 💙 ⚡️ Тех. администраторы",
    7: "🏛 🩵 💠 Главные админы",
    6: "🛡 💚 ⭐️ Старшие админы",
    5: "⚔️ 💛 ✨ Младшие админы",
    4: "🔮 🟣 🪐 Главные модераторы",
    3: "🎖 🧡 💥 Старшие модераторы",
    2: "🔰 ❤️ 🔥 Младшие модераторы",
    1: "🍃 🤍 🕊 Стажёры",
}

RANK_RAINBOW_BULLETS = {
    10: "💎",
    9: "🔮",
    8: "🔷",
    7: "🔹",
    6: "🍀",
    5: "🟡",
    4: "🪻",
    3: "🍁",
    2: "🍒",
    1: "❄️",
}


def stars(rank: int) -> str:
    icon = RANK_ICONS.get(rank, "⭐")
    return f"{icon} " if rank > 0 else ""


@dataclass
class CmdInfo:
    names: tuple[str, ...]
    section: int
    usage: str = ""
    desc: str = ""
    rank: int = 0
    anchor: str = ""
    key: str = ""          # каноничное имя — ключ настроек ДК
    group_only: bool = False

    @property
    def base_rank(self) -> int:
        return self.rank


REGISTRY: list[CmdInfo] = []

# Все известные имена команд (включая скрытые) — для разрешения конфликтов
ALL_NAMES: set[str] = set()


def _norm(s: str) -> str:
    return s.lower().replace("ё", "е").strip()


NEED_TARGET_ACTIONS = {
    "бан", "кик", "мут", "варн", "пред", "разбан", "размут", "снять пред",
    "повысить", "понизить", "снять", "чек", "ограничить", "амнистия"
}


class Cmd(Filter):
    """Фильтр команды в стиле MOXXI.

    Понимает префиксы !, ., /, «Мокси», «MOXXI» и работу вообще без префикса.
    В хэндлер передаёт args — остаток строки после названия команды.
    """

    __slots__ = ("names", "need_prefix", "key", "base_rank", "group_only")

    def __init__(self, *names: str, section: int = 14, usage: str = "",
                 desc: str = "", rank: int = 0, need_prefix: bool = False,
                 hidden: bool = False, group_only: bool = False) -> None:
        # длинные названия первыми: «снять всех» должно матчиться раньше «снять»
        self.names = tuple(sorted((_norm(n) for n in names), key=len, reverse=True))
        self.key = _norm(names[0])      # каноничное имя — ключ для ДК
        self.base_rank = rank
        self.need_prefix = need_prefix
        self.group_only = group_only
        ALL_NAMES.update(self.names)
        if not hidden and not any(c.key == self.key for c in REGISTRY):
            REGISTRY.append(CmdInfo(tuple(names), section, usage or names[0],
                                    desc, rank, key=self.key,
                                    group_only=group_only))

    async def __call__(self, message: Message) -> bool | dict[str, Any]:
        text = (message.text or message.caption or "").strip()
        if not text:
            return False
        # команды чата не работают в личных сообщениях
        if self.group_only and getattr(message.chat, "type", "") == "private":
            return False
        body = text
        had_prefix = False

        # 1. Если сообщение начинается с тега самого бота: @moxxichat_bot help
        # Обычные упоминания пользователей (@username) НЕ являются обращением к боту!
        if body.startswith("@"):
            parts = body.split(maxsplit=1)
            first_word = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            if first_word in ("@moxxichat_bot", "@moxxi_bot", "@moxxi", "@zrgg_oblivion_bot") or ("moxxi" in first_word and first_word.endswith("bot")):
                body = rest
                had_prefix = True

        # 2. Символьный префикс: !, ., / (в т.ч. повторы !!! для рангов)
        if body and body[0] in PREFIX_CHARS:
            body = body.lstrip(PREFIX_CHARS).strip()
            had_prefix = True
        else:
            low = _norm(body)
            for w in PREFIX_WORDS:
                if low.startswith(w + " ") or low.startswith(w + ","):
                    if w in self.names:
                        break
                    body = body[len(w):].lstrip(" ,").strip()
                    had_prefix = True
                    break

        if not body:
            return False

        # 3. Суффикс бота в команде Telegram: /help@moxxichat_bot или /duels@moxxichat_bot
        parts = body.split(maxsplit=1)
        first_token = parts[0]
        rest_token = parts[1] if len(parts) > 1 else ""
        # Суффикс бота в команде Telegram: /help@moxxichat_bot или !duels@moxxichat_bot
        # ВАЖНО: обычные упоминания пользователей (@username) не должны считаться командами бота!
        if "@" in first_token and not first_token.startswith("@"):
            cmd_part, bot_mention = first_token.split("@", 1)
            if cmd_part and re.match(r"^[a-zA-Z0-9_]+$", bot_mention):
                body = f"{cmd_part} {rest_token}".strip() if rest_token else cmd_part
                had_prefix = True

        if self.need_prefix and not had_prefix:
            return False
        if not body:
            return False

        res = self._match_body(message, body, had_prefix)
        if not res and "\n" in body:
            lines = [l.strip() for l in body.splitlines() if l.strip()]
            if len(lines) > 1:
                # Поддержка цитирования AyuGram / Telegram Desktop (команда на последней строке после цитаты)
                res = self._match_body(message, lines[-1], had_prefix)
        return res

    def _match_body(self, message: Message, body: str, had_prefix: bool) -> bool | dict[str, Any]:
        low = _norm(body)
        in_group = getattr(message.chat, "type", "") in {"group", "supergroup"}
        replied = getattr(message, "reply_to_message", None)
        reply_user = getattr(replied, "from_user", None)
        addressed = had_prefix or bool(reply_user and getattr(reply_user, "is_bot", False))

        def shadowed(matched: str) -> bool:
            """Есть ли более длинная команда, которая тоже подходит под текст.

            «кто» не должно перехватывать «кто админ», «топ» — «топ дня».
            """
            for other in ALL_NAMES:
                if len(other) <= len(matched) or not low.startswith(other):
                    continue
                if len(low) == len(other) or low[len(other)] in (" ", "\n", ",", ":"):
                    return True
            return False

        delims = (" ", "\n") if (in_group and not addressed) else (" ", "\n", ",", ":")

        for name in self.names:
            if low == name:
                if in_group and not addressed and name in EXPLICIT_ADDRESS_NAMES:
                    return False
                if shadowed(name):
                    return False
                return {"args": "", "cmd_name": name,
                        "cmd_key": self.key, "cmd_rank": self.base_rank,
                        "had_prefix": had_prefix}
            if low.startswith(name):
                nxt = low[len(name):]
                # следующий символ — разделитель (пробел/перенос), а не часть слова
                if nxt[:1] in delims:
                    if in_group and not addressed and name in EXPLICIT_ADDRESS_NAMES:
                        return False
                    if shadowed(name):
                        return False
                    args_val = body[len(name):].lstrip(" ,:\n").strip()
                    # Защита от перехвата банковских/экономических команд (снять вклад, снять депозит и т.д.)
                    if self.key == "снять" or name == "снять":
                        first_arg = (args_val.lower().split()[0] if args_val else "")
                        if first_arg in {"вклад", "депозит", "банк", "монеты", "деньги", "кассу", "баланс", "прибыль", "выручку", "все", "всё"}:
                            return False
                    # Для команд модерации и администрирования (rank >= 1) без префикса в группе:
                    # требуем явный реплай или наличие аргументов-целей (@юзер, ID, настройки)
                    if (self.key in NEED_TARGET_ACTIONS or name in NEED_TARGET_ACTIONS) and in_group and not addressed:
                        if not replied and not args_val:
                            return False
                    return {"args": args_val,
                            "cmd_name": name, "cmd_key": self.key,
                            "cmd_rank": self.base_rank,
                            "had_prefix": had_prefix}
        return False


def registry_by_section() -> dict[int, list[CmdInfo]]:
    out: dict[int, list[CmdInfo]] = {}
    for c in REGISTRY:
        out.setdefault(c.section, []).append(c)
    return out


ROOT_CONFLICTS = {
    "бан": {"банк", "банка", "банки", "банковский", "банкомат", "банков"},
    "баны": {"банк", "банка", "банки", "банковский", "банкомат", "банков"},
    "банк": {"бан", "баны", "забанить", "разбанить", "банить", "разбан", "забанен"},
    "варн": {"варка", "варить", "варенье"},
    "мут": {"мутант", "мутация", "мутный", "муть"},
    "кик": {"кикбоксинг"},
}


def find_commands(query: str) -> list[CmdInfo]:
    """Интеллектуальный поиск команд по названию, алиасам и описанию.
    
    - Строгая изоляция корней (поиск «бан» не путается с «банком»);
    - Умный подсчет релевантности (прямые совпадения команд в начале списка);
    - Дедупликация (каждая команда выводится ровно один раз).
    """
    q = _norm(query).strip()
    if not q:
        return []

    conflicts = ROOT_CONFLICTS.get(q, set())
    q_words = q.split()

    scored: list[tuple[float, CmdInfo]] = []
    seen: set[str] = set()

    def has_conflict(token: str) -> bool:
        for conf in conflicts:
            if token == conf or token.startswith(conf):
                return True
        return False

    for c in REGISTRY:
        # Уникальный ключ команды (устраняет дублирование одинаковых команд)
        key_id = f"{c.key}:{c.usage.strip()}"
        if key_id in seen:
            continue

        c_names = [_norm(n) for n in c.names]
        c_usage = _norm(c.usage)
        c_desc = _norm(c.desc)

        desc_tokens = set(re.findall(r'[a-zA-Zа-яА-Я0-9]+', c_desc))
        usage_tokens = set(re.findall(r'[a-zA-Zа-яА-Я0-9]+', c_usage))

        score = 0.0

        # 1. Прямое точное совпадение с алиасом команды (высший приоритет)
        if q in c_names:
            score += 1000.0

        # 2. Алиас команды начинается с поискового запроса или содержит его отдельным словом
        for n in c_names:
            n_tokens = re.findall(r'[a-zA-Zа-яА-Я0-9]+', n)
            if q in n_tokens:
                score += 500.0
                break
            elif n.startswith(q + " "):
                score += 400.0
                break
            elif any(t.startswith(q) and not has_conflict(t) for t in n_tokens):
                score += 250.0
                break

        # 3. Шаблон использования содержит поисковое слово
        if q in usage_tokens:
            score += 200.0
        elif any(t.startswith(q) and not has_conflict(t) for t in usage_tokens):
            score += 150.0

        # 4. Описание команды содержит искомое действие или слово (без конфликтующих корней)
        if q in desc_tokens:
            score += 100.0
        elif any(t.startswith(q) and not has_conflict(t) for t in desc_tokens):
            score += 60.0
        elif any(q in t and not has_conflict(t) for t in desc_tokens):
            score += 30.0

        # Полная поисковая фраза в описании
        if len(q_words) > 1 and q in c_desc:
            score += 80.0

        if score > 0:
            seen.add(key_id)
            scored.append((score, c))

    # Сортировка: сначала самые релевантные, затем по рангу
    scored.sort(key=lambda x: (-x[0], x[1].rank))
    return [c for _, c in scored]
