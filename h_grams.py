"""Монеты-бот: игровая валюта «монеты» 🪙, предприятия, динамический рынок и игры.

Игры: слоты/казино, орёл/решка, мины, дартс, краш, колесо, сапёр (на двоих), кубик, рулетка.
Бизнесы и недвижимость: фермы, аренда домов, заводы, ТЦ, шахты, электростанции, вышки, космодромы.
Динамический рынок: цены колеблются каждый час в зависимости от спроса.
Игровой уровень: прокачка за игры в казино и открытие новых бизнесов.
"""
from __future__ import annotations

import asyncio
import html
import random
import time

from aiogram import Bot, F, Router
from aiogram.types import (CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

import db
import core_backup
from core_registry import Cmd
from core_resolve import human_period, parse_period, resolve_target
from utils import hms, mention, mention_id, parse_amount, money, make_game_replay_kb
from core_game_lock import is_in_game, lock_game, unlock_game
from h_buff_market import get_user_buff_multiplier

router = Router(name="grams")
S = 33  # раздел «Монеты, бизнесы и игры»

COIN = "🪙"
COINS = COIN
COMET = COIN
GRAM = COIN  # алиас для совместимости
MIN_BET = 100
MAX_BET = 10**300  # Фактически бесконечный лимит ставок
DAILY_COINS = 2_500
DAILY_COMETS = DAILY_COINS
DAILY_GRAMS = DAILY_COINS
DAILY_CD = 4 * 3600
START_COINS = 1_000
START_COMETS = START_COINS
START_GRAMS = START_COINS


def c(n: int) -> str:
    """Форматирование: 1 500 000 → 1 500 000 🪙"""
    return f"{n:,}".replace(",", " ") + f" {COIN}"


g = c  # алиас для совместимости


# ═══════════════ СПИСОК ПРЕДПРИЯТИЙ И НЕДВИЖИМОСТИ (50 ОБЪЕКТОВ) ═══════════════
BUSINESS_TYPES: dict[str, dict] = {
    "farm": {
        "id": 1,
        "name": "Ферма",
        "emoji": "🌾",
        "base_price": 5_000,
        "income_per_hour": 16_666,
        "income_per_min": 277,
        "capacity_limit": 400_000,
        "tax_rate": 0.02,
        "req_lvl": 1,
        "desc": "Выращивание урожая и органических культур",
        "aliases": ["ферма", "ферму", "фермы", "farm", "1"]
    },
    "cafe": {
        "id": 2,
        "name": "Кофейня",
        "emoji": "☕️",
        "base_price": 10_000,
        "income_per_hour": 33_333,
        "income_per_min": 555,
        "capacity_limit": 800_000,
        "tax_rate": 0.02,
        "req_lvl": 1,
        "desc": "Уютное городское кафе со свежей выпечкой",
        "aliases": ["кофейня", "кафе", "cafe", "2"]
    },
    "house": {
        "id": 3,
        "name": "Дом в аренду",
        "emoji": "🏠",
        "base_price": 50_000,
        "income_per_hour": 83_333,
        "income_per_min": 1_388,
        "capacity_limit": 2_000_000,
        "tax_rate": 0.02,
        "req_lvl": 2,
        "desc": "Сдача загородных коттеджей жильцам",
        "aliases": ["дом", "дом в аренду", "коттедж", "аренда", "house", "3"]
    },
    "autoservice": {
        "id": 4,
        "name": "Автосервис",
        "emoji": "🚗",
        "base_price": 80_000,
        "income_per_hour": 166_666,
        "income_per_min": 2_777,
        "capacity_limit": 4_000_000,
        "tax_rate": 0.02,
        "req_lvl": 2,
        "desc": "Ремонт, тюнинг и обслуживание автомобилей",
        "aliases": ["автосервис", "сервис", "сто", "авто", "autoservice", "4"]
    },
    "factory": {
        "id": 5,
        "name": "Завод",
        "emoji": "🏭",
        "base_price": 250_000,
        "income_per_hour": 416_666,
        "income_per_min": 6_944,
        "capacity_limit": 10_000_000,
        "tax_rate": 0.02,
        "req_lvl": 3,
        "desc": "Производство электроники и потребительских товаров",
        "aliases": ["завод", "заводы", "фабрика", "factory", "5"]
    },
    "pizzeria": {
        "id": 6,
        "name": "Пиццерия",
        "emoji": "🍕",
        "base_price": 350_000,
        "income_per_hour": 625_000,
        "income_per_min": 10_416,
        "capacity_limit": 15_000_000,
        "tax_rate": 0.02,
        "req_lvl": 3,
        "desc": "Сеть неаполитанских пиццерий и доставка",
        "aliases": ["пиццерия", "пицца", "pizzeria", "6"]
    },
    "mall": {
        "id": 7,
        "name": "Торговый центр",
        "emoji": "🏢",
        "base_price": 1_000_000,
        "income_per_hour": 1_666_666,
        "income_per_min": 27_777,
        "capacity_limit": 40_000_000,
        "tax_rate": 0.02,
        "req_lvl": 4,
        "desc": "Аренда бутиков, фудкортов и гипермаркетов",
        "aliases": ["тц", "торговый центр", "бизнес-центр", "бц", "mall", "7"]
    },
    "port": {
        "id": 8,
        "name": "Порт",
        "emoji": "🚢",
        "base_price": 1_500_000,
        "income_per_hour": 2_500_000,
        "income_per_min": 41_666,
        "capacity_limit": 60_000_000,
        "tax_rate": 0.02,
        "req_lvl": 4,
        "desc": "Морские грузоперевозки и контейнерный терминал",
        "aliases": ["порт", "морской порт", "доки", "port", "8"]
    },
    "mine": {
        "id": 9,
        "name": "Крипто-шахта",
        "emoji": "⛏",
        "base_price": 4_000_000,
        "income_per_hour": 6_250_000,
        "income_per_min": 104_166,
        "capacity_limit": 150_000_000,
        "tax_rate": 0.02,
        "req_lvl": 5,
        "desc": "Добыча редких кристаллов и крипто-руды",
        "aliases": ["шахта", "шахту", "крипто-шахта", "криптошахта", "mine", "9"]
    },
    "skyscraper": {
        "id": 10,
        "name": "Небоскрёб",
        "emoji": "🏙",
        "base_price": 6_000_000,
        "income_per_hour": 10_416_666,
        "income_per_min": 173_611,
        "capacity_limit": 250_000_000,
        "tax_rate": 0.02,
        "req_lvl": 5,
        "desc": "Элитные пентхаусы и офисы международных корпораций",
        "aliases": ["небоскрёб", "небоскреб", "башня", "сити", "skyscraper", "10"]
    },
    "power": {
        "id": 11,
        "name": "Электростанция",
        "emoji": "⚡",
        "base_price": 15_000_000,
        "income_per_hour": 20_833_333,
        "income_per_min": 347_222,
        "capacity_limit": 500_000_000,
        "tax_rate": 0.02,
        "req_lvl": 6,
        "desc": "Генерация энергии для крупнейших мегаполисов",
        "aliases": ["станция", "электростанция", "аэс", "гэс", "power", "11"]
    },
    "airline": {
        "id": 12,
        "name": "Авиакомпания",
        "emoji": "✈️",
        "base_price": 20_000_000,
        "income_per_hour": 31_250_000,
        "income_per_min": 520_833,
        "capacity_limit": 750_000_000,
        "tax_rate": 0.02,
        "req_lvl": 7,
        "desc": "Флот пассажирских авиалайнеров и международные рейсы",
        "aliases": ["авиа", "авиакомпания", "самолеты", "airline", "12"]
    },
    "rig": {
        "id": 13,
        "name": "Нефтяная вышка",
        "emoji": "🛢",
        "base_price": 50_000_000,
        "income_per_hour": 62_500_000,
        "income_per_min": 1_041_666,
        "capacity_limit": 1_500_000_000,
        "tax_rate": 0.02,
        "req_lvl": 8,
        "desc": "Добыча и переработка чёрного золота на шельфе",
        "aliases": ["вышка", "вышку", "нефтяная вышка", "нефть", "rig", "13"]
    },
    "biolab": {
        "id": 14,
        "name": "Биолаборатория",
        "emoji": "🧬",
        "base_price": 70_000_000,
        "income_per_hour": 91_666_666,
        "income_per_min": 1_527_777,
        "capacity_limit": 2_200_000_000,
        "tax_rate": 0.02,
        "req_lvl": 9,
        "desc": "Разработка нанотехнологий и генной инженерии",
        "aliases": ["био", "биолаб", "лаборатория", "биолаборатория", "biolab", "14"]
    },
    "space": {
        "id": 15,
        "name": "Космодром",
        "emoji": "🚀",
        "base_price": 180_000_000,
        "income_per_hour": 208_333_333,
        "income_per_min": 3_472_222,
        "capacity_limit": 5_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 10,
        "desc": "Запуск коммерческих шаттлов и научных ракет",
        "aliases": ["космодром", "космос", "ракета", "space", "15"]
    },
    "starlink": {
        "id": 16,
        "name": "Спутниковая сеть",
        "emoji": "🛰",
        "base_price": 250_000_000,
        "income_per_hour": 312_500_000,
        "income_per_min": 5_208_333,
        "capacity_limit": 7_500_000_000,
        "tax_rate": 0.02,
        "req_lvl": 11,
        "desc": "Орбитальная группировка глобальной квантовой связи",
        "aliases": ["спутники", "старлинк", "спутниковая сеть", "starlink", "16"]
    },
    "bank": {
        "id": 17,
        "name": "Банковский конгломерат",
        "emoji": "🏦",
        "base_price": 600_000_000,
        "income_per_hour": 625_000_000,
        "income_per_min": 10_416_666,
        "capacity_limit": 15_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 12,
        "desc": "Управление международными финансовыми потоками",
        "aliases": ["банк", "банки", "конгломерат", "bank", "17"]
    },
    "moon": {
        "id": 18,
        "name": "Лунная база",
        "emoji": "🪐",
        "base_price": 800_000_000,
        "income_per_hour": 833_333_333,
        "income_per_min": 13_888_888,
        "capacity_limit": 20_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 13,
        "desc": "Добыча изотопа Гелий-3 в лунных кратерах",
        "aliases": ["луна", "лунная база", "moon", "18"]
    },
    "orbital": {
        "id": 19,
        "name": "Орбитальная станция",
        "emoji": "🛰",
        "base_price": 2_000_000_000,
        "income_per_hour": 1_666_666_666,
        "income_per_min": 27_777_777,
        "capacity_limit": 40_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 15,
        "desc": "Космические исследования и верфи на околоземной орбите",
        "aliases": ["орбиталка", "орбитальная станция", "orbital", "19"]
    },
    "asteroid": {
        "id": 20,
        "name": "Астероидный рудник",
        "emoji": "☄️",
        "base_price": 2_500_000_000,
        "income_per_hour": 2_083_333_333,
        "income_per_min": 34_722_222,
        "capacity_limit": 50_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 16,
        "desc": "Разработка платиновых жил в поясе астероидов",
        "aliases": ["астероид", "астероидный рудник", "рудник", "asteroid", "20"]
    },
    "megacorp": {
        "id": 21,
        "name": "Межгалактическая корпорация",
        "emoji": "💎",
        "base_price": 6_000_000_000,
        "income_per_hour": 4_166_666_666,
        "income_per_min": 69_444_444,
        "capacity_limit": 100_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 18,
        "desc": "Владение торговыми путями через дальние звёздные сектора",
        "aliases": ["корпорация", "межгалактическая корпорация", "мегакорп", "megacorp", "21"]
    },
    "dyson": {
        "id": 22,
        "name": "Сфера Дайсона",
        "emoji": "🌌",
        "base_price": 18_000_000_000,
        "income_per_hour": 12_500_000_000,
        "income_per_min": 208_333_333,
        "capacity_limit": 300_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 22,
        "desc": "Мегаструктура вокруг звезды для колоссальной выработки энергии",
        "aliases": ["сфера дайсона", "дайсон", "сфера", "22"]
    },
    "mars_colony": {
        "id": 23,
        "name": "Колония на Марсе",
        "emoji": "🪐",
        "base_price": 50_000_000_000,
        "income_per_hour": 33_333_333_333,
        "income_per_min": 555_555_555,
        "capacity_limit": 800_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 26,
        "desc": "Терраформирование красной планеты и биокупола",
        "aliases": ["марс", "колония на марсе", "колония", "mars", "23"]
    },
    "collider": {
        "id": 24,
        "name": "Термоядерный коллайдер",
        "emoji": "⚛️",
        "base_price": 140_000_000_000,
        "income_per_hour": 83_333_333_333,
        "income_per_min": 1_388_888_888,
        "capacity_limit": 2_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 30,
        "desc": "Синтез редчайших античастиц и бозонов массы",
        "aliases": ["коллайдер", "термояд", "синтез", "collider", "24"]
    },
    "quantum_lab": {
        "id": 25,
        "name": "Квантовый биокомплекс",
        "emoji": "🧬",
        "base_price": 380_000_000_000,
        "income_per_hour": 208_333_333_333,
        "income_per_min": 3_472_222_222,
        "capacity_limit": 5_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 35,
        "desc": "Регенерация ДНК и квантовые нейрочипы",
        "aliases": ["квант", "биокомплекс", "квантовый биокомплекс", "25"]
    },
    "star_fleet": {
        "id": 26,
        "name": "Флот Звёздных Разрушителей",
        "emoji": "🛸",
        "base_price": 1_000_000_000_000,
        "income_per_hour": 500_000_000_000,
        "income_per_min": 8_333_333_333,
        "capacity_limit": 12_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 40,
        "desc": "Космическая армада для защиты торговых гипер-маршрутов",
        "aliases": ["флот", "разрушители", "армада", "звездный флот", "26"]
    },
    "stargate": {
        "id": 27,
        "name": "Звёздные врата Варпа",
        "emoji": "🌠",
        "base_price": 2_800_000_000_000,
        "income_per_hour": 1_250_000_000_000,
        "income_per_min": 20_833_333_333,
        "capacity_limit": 30_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 45,
        "desc": "Мгновенные гиперпространственные прыжки через парсеки",
        "aliases": ["врата", "варп", "звездные врата", "stargate", "27"]
    },
    "black_hole": {
        "id": 28,
        "name": "Генератор Чёрных Дыр",
        "emoji": "🌀",
        "base_price": 7_500_000_000_000,
        "income_per_hour": 3_333_333_333_333,
        "income_per_min": 55_555_555_555,
        "capacity_limit": 80_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 50,
        "desc": "Добыча гравитационной энергии из горизонта событий",
        "aliases": ["черная дыра", "генератор черных дыр", "гравитация", "28"]
    },
    "chrono_lab": {
        "id": 29,
        "name": "Хроно-лаборатория времени",
        "emoji": "🔮",
        "base_price": 20_000_000_000_000,
        "income_per_hour": 8_333_333_333_333,
        "income_per_min": 138_888_888_888,
        "capacity_limit": 200_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 55,
        "desc": "Манипуляции с квантовым потоком времени",
        "aliases": ["хроно", "время", "хроно-лаборатория", "chrono", "29"]
    },
    "dark_matter": {
        "id": 30,
        "name": "Фабрика Тёмной материи",
        "emoji": "💫",
        "base_price": 50_000_000_000_000,
        "income_per_hour": 20_833_333_333_333,
        "income_per_min": 347_222_222_222,
        "capacity_limit": 500_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 60,
        "desc": "Конденсация тёмной материи для двигателей судного дня",
        "aliases": ["темная материя", "фабрика темной материи", "материя", "30"]
    },
    "alliance": {
        "id": 31,
        "name": "Галактический Альянс",
        "emoji": "🌌",
        "base_price": 120_000_000_000_000,
        "income_per_hour": 45_833_333_333_333,
        "income_per_min": 763_888_888_888,
        "capacity_limit": 1_100_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 65,
        "desc": "Политический и торговый союз тысяч звёздных цивилизаций",
        "aliases": ["альянс", "галактический альянс", "союз", "31"]
    },
    "quasar": {
        "id": 32,
        "name": "Звёздный кузнец квазаров",
        "emoji": "☀️",
        "base_price": 300_000_000_000_000,
        "income_per_hour": 104_166_666_666_666,
        "income_per_min": 1_736_111_111_111,
        "capacity_limit": 2_500_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 70,
        "desc": "Ковка звёздных ядер на ревущей мощи квазаров",
        "aliases": ["квазар", "кузнец", "кузнец квазаров", "32"]
    },
    "singularity": {
        "id": 33,
        "name": "Энергостанция Сингулярности",
        "emoji": "🕳",
        "base_price": 800_000_000_000_000,
        "income_per_hour": 250_000_000_000_000,
        "income_per_min": 4_166_666_666_666,
        "capacity_limit": 6_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 75,
        "desc": "Абсолютная точка сжатия пространства и бесконечной тяги",
        "aliases": ["сингулярность", "станция сингулярности", "33"]
    },
    "ring_worlds": {
        "id": 34,
        "name": "Мегаструктура «Кольцо Миров»",
        "emoji": "🪐",
        "base_price": 2_000_000_000_000_000,
        "income_per_hour": 583_333_333_333_333,
        "income_per_min": 9_722_222_222_222,
        "capacity_limit": 14_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 80,
        "desc": "Обитаемый монолитный пояс радиусом в миллионы километров",
        "aliases": ["кольцо миров", "кольцо", "мегаструктура", "34"]
    },
    "mind_matrix": {
        "id": 35,
        "name": "Матрица Перерождения Разума",
        "emoji": "🧬",
        "base_price": 5_000_000_000_000_000,
        "income_per_hour": 1_250_000_000_000_000,
        "income_per_min": 20_833_333_333_333,
        "capacity_limit": 30_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 85,
        "desc": "Цифровое бессмертие и единое суперсознание вселенной",
        "aliases": ["матрица", "разум", "матрица разума", "35"]
    },
    "supercluster": {
        "id": 36,
        "name": "Сверхскопление Мета-Вселенной",
        "emoji": "🌌",
        "base_price": 12_000_000_000_000_000,
        "income_per_hour": 2_916_666_666_666_666,
        "income_per_min": 48_611_111_111_111,
        "capacity_limit": 70_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 90,
        "desc": "Полный контроль над миллионами взаимосвязанных галактик",
        "aliases": ["сверхскопление", "метавселенная", "мета", "36"]
    },
    "void_throne": {
        "id": 37,
        "name": "Трон Властелина Пространства",
        "emoji": "👑",
        "base_price": 30_000_000_000_000_000,
        "income_per_hour": 6_250_000_000_000_000,
        "income_per_min": 104_166_666_666_666,
        "capacity_limit": 150_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 93,
        "desc": "Центр управления законами физики и геометрии космоса",
        "aliases": ["трон", "властелин", "трон пространства", "37"]
    },
    "multiverse_core": {
        "id": 38,
        "name": "Ядро Мультивселенной",
        "emoji": "♾",
        "base_price": 80_000_000_000_000_000,
        "income_per_hour": 14_583_333_333_333_333,
        "income_per_min": 243_055_555_555_555,
        "capacity_limit": 350_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 96,
        "desc": "Слияние параллельных измерений в единый поток ресурсов",
        "aliases": ["ядро", "мультивселенная", "ядро мультивселенной", "38"]
    },
    "reality_forge": {
        "id": 39,
        "name": "Творец Реальностей",
        "emoji": "🌠",
        "base_price": 200_000_000_000_000_000,
        "income_per_hour": 33_333_333_333_333_333,
        "income_per_min": 555_555_555_555_555,
        "capacity_limit": 800_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 98,
        "desc": "Создание и уничтожение новых вселенных по щелчку пальцев",
        "aliases": ["творец", "реальность", "творец реальностей", "39"]
    },
    "omniverse": {
        "id": 40,
        "name": "Омниверсум Создателя",
        "emoji": "👑",
        "base_price": 500_000_000_000_000_000,
        "income_per_hour": 75_000_000_000_000_000,
        "income_per_min": 1_250_000_000_000_000,
        "capacity_limit": 1_800_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 100,
        "desc": "Абсолютная вершина мироздания и вечной власти",
        "aliases": ["омниверсум", "создатель", "абсолют", "40"]
    },
    "god_cradle": {
        "id": 41,
        "name": "Колыбель Богов",
        "emoji": "🏛",
        "base_price": 1_200_000_000_000_000_000,
        "income_per_hour": 166_666_666_666_666_666,
        "income_per_min": 2_777_777_777_777_777,
        "capacity_limit": 4_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 250,
        "desc": "Святилище сотворения сущностей высшего порядка",
        "aliases": ["колыбель", "боги", "колыбель богов", "41"]
    },
    "quantum_absolute": {
        "id": 42,
        "name": "Квантовый Абсолют",
        "emoji": "🔮",
        "base_price": 3_000_000_000_000_000_000,
        "income_per_hour": 375_000_000_000_000_000,
        "income_per_min": 6_250_000_000_000_000,
        "capacity_limit": 9_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 500,
        "desc": "Управление всеми возможными квантовыми исходами вселенной",
        "aliases": ["квант", "абсолют", "квантовый абсолют", "42"]
    },
    "hyper_ark": {
        "id": 43,
        "name": "Гипер-Ковчег Миров",
        "emoji": "🛸",
        "base_price": 8_000_000_000_000_000_000,
        "income_per_hour": 916_666_666_666_666_666,
        "income_per_min": 15_277_777_777_777_777,
        "capacity_limit": 22_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 1000,
        "desc": "Межгалактический флот колонизации бескрайних галактик",
        "aliases": ["ковчег", "гипер-ковчег", "ковчег миров", "43"]
    },
    "world_engine": {
        "id": 44,
        "name": "Титанический Двигатель",
        "emoji": "⚙️",
        "base_price": 20_000_000_000_000_000_000,
        "income_per_hour": 2_083_333_333_333_333_333,
        "income_per_min": 34_722_222_222_222_222,
        "capacity_limit": 50_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 2000,
        "desc": "Терраформирование и сбор энергии целых звёздных скоплений",
        "aliases": ["двигатель", "титан", "двигатель миров", "44"]
    },
    "chrono_singularity": {
        "id": 45,
        "name": "Хроно-Сингулярность",
        "emoji": "⌛️",
        "base_price": 50_000_000_000_000_000_000,
        "income_per_hour": 4_583_333_333_333_333_333,
        "income_per_min": 76_388_888_888_888_888,
        "capacity_limit": 110_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 3500,
        "desc": "Покорение временного континуума и добыча ресурсов из будущего",
        "aliases": ["хроно", "сингулярность", "время", "45"]
    },
    "galactic_hive": {
        "id": 46,
        "name": "Галактический Сверхразум",
        "emoji": "🧠",
        "base_price": 120_000_000_000_000_000_000,
        "income_per_hour": 10_000_000_000_000_000_000,
        "income_per_min": 166_666_666_666_666_666,
        "capacity_limit": 240_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 5000,
        "desc": "Единая сеть искусственного интеллекта по управлению метагалактикой",
        "aliases": ["сверхразум", "галактический разум", "разум", "46"]
    },
    "infinity_matrix": {
        "id": 47,
        "name": "Матрица Бесконечности",
        "emoji": "💠",
        "base_price": 300_000_000_000_000_000_000,
        "income_per_hour": 22_500_000_000_000_000_000,
        "income_per_min": 375_000_000_000_000_000,
        "capacity_limit": 540_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 6500,
        "desc": "Вычислительная сеть моделирования параллельных мультиверсов",
        "aliases": ["матрица", "бесконечность", "матрица бесконечности", "47"]
    },
    "dark_nexus": {
        "id": 48,
        "name": "Нексус Тёмной Материи",
        "emoji": "🌑",
        "base_price": 800_000_000_000_000_000_000,
        "income_per_hour": 54_166_666_666_666_666_666,
        "income_per_min": 902_777_777_777_777_777,
        "capacity_limit": 1_300_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 8000,
        "desc": "Источник неисчерпаемой антиматерии и тёмной космической энергии",
        "aliases": ["нексус", "тёмная материя", "нексус материи", "48"]
    },
    "primordial_supernova": {
        "id": 49,
        "name": "Сверхновая Первоздания",
        "emoji": "💥",
        "base_price": 2_000_000_000_000_000_000_000,
        "income_per_hour": 125_000_000_000_000_000_000,
        "income_per_min": 2_083_333_333_333_333_333,
        "capacity_limit": 3_000_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 9200,
        "desc": "Управляемый Большой Взрыв для генерации бесконечного богатства",
        "aliases": ["сверхновая", "первоздание", "взрыв", "49"]
    },
    "architect_throne": {
        "id": 50,
        "name": "Трон Архитектора Реальности",
        "emoji": "👑",
        "base_price": 5_000_000_000_000_000_000_000,
        "income_per_hour": 291_666_666_666_666_666_666,
        "income_per_min": 4_861_111_111_111_111_111,
        "capacity_limit": 7_000_000_000_000_000_000_000,
        "tax_rate": 0.02,
        "req_lvl": 10000,
        "desc": "Престол истинного Творца всего сущего во всех временах и пространствах",
        "aliases": ["трон", "архитектор", "трон архитектора", "50"]
    },
}


def get_business_tier(biz_key: str) -> str:
    """Возвращает категорию редкости бизнеса (cheap, normal, mythic, legendary)."""
    info = BUSINESS_TYPES.get(biz_key, {})
    bid = info.get("id", 1)
    if bid <= 10:
        return "cheap"
    elif bid <= 25:
        return "normal"
    elif bid <= 40:
        return "mythic"
    return "legendary"


def get_market_multiplier(biz_key: str) -> float:
    """Динамический множитель рынка (меняется каждый час, от 0.80 до 1.30)."""
    hour_seed = int(time.time() // 3600)
    # Псевдослучайный хэш для стабильности в течение часа
    h = (abs(hash(f"{biz_key}:{hour_seed}")) % 1000)
    return round(0.80 + (h / 1000.0) * 0.50, 2)


def get_market_price(biz_key: str, is_sell: bool = False) -> tuple[int, str]:
    """Возвращает (цена_акции, тренд_строка)."""
    info = BUSINESS_TYPES.get(biz_key)
    if not info:
        return 0, "➡️ 0%"
    mult = get_market_multiplier(biz_key)
    base = info["base_price"]
    if is_sell:
        price = max(1, int(base * 0.50 * mult))  # Срочная ликвидация б/у (уценка ~50%)
    else:
        price = max(1, int(base * mult))

    diff_pct = int(round((mult - 1.0) * 100))
    if diff_pct > 5:
        trend = f"📈 +{diff_pct}%"
    elif diff_pct < -5:
        trend = f"📉 {diff_pct}%"
    else:
        trend = f"➡️ ~0%"
    return price, trend


def find_business_by_alias(query: str) -> tuple[str | None, dict | None]:
    q = (query or "").strip().lower()
    for k, v in BUSINESS_TYPES.items():
        if q == k or q in v["aliases"] or q.startswith(v["name"].lower()):
            return k, v
    return None, None


async def _ensure_start(uid: int) -> None:
    """Первый вход — выдаём стартовые монеты."""
    u = await db.get_user(uid)
    if u["grams"] == 0:
        row = await db.fetchone(
            "SELECT 1 FROM log WHERE user_id=? AND action='gram_start'", (uid,))
        if not row:
            await db.add_coins(uid, START_COINS, "gram_start")


async def get_gram_topic(chat_id: int) -> int:
    from core_seed import MAIN_CHAT
    default_val = "132681" if (chat_id == MAIN_CHAT or str(chat_id).endswith("3934033202")) else "0"
    v = await db.get_setting(chat_id, "gram_topic", default_val)
    try:
        val = int(v)
        if val == 0 and (chat_id == MAIN_CHAT or str(chat_id).endswith("3934033202")):
            return 132681
        return val
    except ValueError:
        return 132681 if (chat_id == MAIN_CHAT or str(chat_id).endswith("3934033202")) else 0


def _tid(message: Message) -> int:
    return int(getattr(message, "message_thread_id", None) or 0)


def _tlink(chat_id: int, tid: int) -> str:
    cid = str(chat_id)
    short = cid[4:] if cid.startswith("-100") else cid.lstrip("-")
    return f"https://t.me/c/{short}/{tid}"


async def casino_enabled(chat_id: int) -> bool:
    """Включено ли казино и игры в этом чате (по умолчанию '1')."""
    return await db.get_setting(chat_id, "casino_enabled", "1") == "1"


async def _autodel(msg: Message, delay: float = 20.0) -> None:
    try:
        await asyncio.sleep(delay)
        await msg.delete()
    except Exception:
        pass


async def topic_ok(message: Message) -> bool:
    """Проверяет тему для игр, казино, заработка, ограблений и баланса."""
    if message.chat.type == "private":
        return True

    if not await casino_enabled(message.chat.id):
        await message.reply(
            "🎰 <b>Казино и игры отключены в этом чате администрацией.</b>\n"
            "Включить: <code>+казино</code> (доступно администрации)",
            disable_web_page_preview=True
        )
        return False

    ft = await get_gram_topic(message.chat.id)
    if ft and ft > 0:
        tid = _tid(message)
        if tid != ft:
            link = _tlink(message.chat.id, ft)
            u_mention = mention(message.from_user) if message.from_user else "-"
            sent = await message.reply(
                f"🎰 {u_mention}, <b>чтобы начать игру или посмотреть свой баланс, перейдите в тему:</b>\n"
                f"👉 {link}",
                disable_web_page_preview=True
            )
            asyncio.create_task(_autodel(sent, 20.0))
            return False

    return True


@router.message(Cmd("+казино", "+казик", "+игры", "вкл казино", "вкл казик", "вкл игры",
                    "-казино", "-казик", "-игры", "выкл казино", "выкл казик", "выкл игры",
                    "казино статус", "игры статус",
                    section=S, rank=3, group_only=True,
                    usage="+казино / -казино", desc="Включить/отключить казино и игры в чате"))
async def cmd_toggle_casino(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    cmd_word = (message.text or "").strip().lower()
    a = (args or "").strip().lower()

    if cmd_word.startswith(("-казино", "-казик", "-игры", "выкл казино", "выкл казик", "выкл игры")) or a in {"выкл", "off", "нет", "0", "disable"}:
        if not await require(message, bot, 3):
            return
        await db.set_setting(message.chat.id, "casino_enabled", "0")
        return await message.reply("🛑 <b>Казино и мини-игры в чате отключены!</b>\nВсе азартные команды заблокированы в этой беседе.")

    if cmd_word.startswith(("+казино", "+казик", "+игры", "вкл казино", "вкл казик", "вкл игры")) or a in {"вкл", "on", "да", "1", "enable"}:
        if not await require(message, bot, 3):
            return
        await db.set_setting(message.chat.id, "casino_enabled", "1")
        return await message.reply("✅ <b>Казино и мини-игры в чате включены!</b>\nИгрокам доступны слоты, мины, краш, дартс, рулетка и заработок.")

    cur = await casino_enabled(message.chat.id)
    status_str = "🟢 Включено" if cur else "⚪️ Отключено"
    await message.reply(
        f"🎰 <b>Игровая система (Казино и мини-игры)</b>\n\n"
        f"Текущий статус: <b>{status_str}</b>\n\n"
        f"• Включить: <code>+казино</code> или <code>вкл казик</code>\n"
        f"• Отключить: <code>-казино</code> или <code>выкл казик</code>\n"
        f"• Сыграть: <code>казик 100</code>"
    )


async def take_bet(message: Message, raw: str, **kw) -> int | None:
    """Проверяет ставку в монетах."""
    if not await topic_ok(message):
        return None
    uid = message.from_user.id
    active_game = is_in_game(uid)
    if active_game:
        await message.reply(
            f"⏳ <b>Вы уже находитесь в игре: {active_game}!</b>\n\n"
            f"⚠️ Дождитесь завершения текущей игры перед тем, как делать новую ставку или запускать другую игру."
        )
        return None

    await _ensure_start(uid)
    bal = await db.get_coins(uid)
    bet = parse_amount(raw, bal, MIN_BET)
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}

    if not bet or bet < MIN_BET:
        raw_str = (raw or "").strip()
        if not raw_str:
            await message.reply(
                f"🎲 <b>Укажите ставку!</b>\n"
                f"Минимальная ставка — <b>{c(MIN_BET)}</b>\n"
                f"Ваш баланс: <b>{c(bal)}</b>\n\n"
                f"👉 Пример: <code>краш 1000</code> · <code>мины 5к</code> · <code>краш все</code>")
        else:
            await message.reply(
                f"⚠️ <b>Минимальная ставка — {c(MIN_BET)}</b>\n"
                f"Ваш баланс: <b>{c(bal)}</b>\n\n"
                f"👉 Пример: <code>краш 1000</code> · <code>мины 5к</code> · <code>краш все</code>")
        return None

    if bet > MAX_BET:
        await message.reply(
            f"⚠️ <b>Максимальная ставка — {c(MAX_BET)}</b>\n"
            f"Ваш баланс: <b>{c(bal)}</b>\n\n"
            f"💡 <i>Сделайте ставку до {c(MAX_BET)}</i>")
        return None

    if bet > bal:
        await message.reply(
            f"⚠️ <b>Недостаточно монет!</b>\n"
            f"Ваша ставка: <b>{c(bet)}</b>\n"
            f"Ваш баланс: <b>{c(bal)}</b>\n\n"
            f"💡 <i>Сделайте ставку меньше или напишите <code>краш все</code></i>")
        return None

    # Отчисление 2% в накопительный джекпот чата
    if message.chat.type in {"group", "supergroup"}:
        try:
            await db.add_to_chat_jackpot(message.chat.id, int(bet * 0.02))
        except Exception:
            pass

    return bet


# ═══════════════ БАЛАНС И СТАТИСТИКА ═══════════════
@router.message(Cmd("б", "баланс", "монеты", "коины", "граммы", "деньги", "мои монеты", "баланс монет", "мои коины", "мои граммы", "б монет", "coins", "grams", section=S,
                    usage="б", desc="Финансовый профиль и баланс"))
async def cmd_balance(message: Message, bot: Bot, args: str = "", **kw):
    if not await topic_ok(message):
        return
    uid, name, _ = await resolve_target(message, args, bot)
    if not uid:
        uid, name = message.from_user.id, message.from_user.first_name
    await _ensure_start(uid)

    bal = await db.get_balance(uid)

    # Игровой уровень и опыт
    prof = await db.get_game_profile(uid)
    lvl = prof["level"]
    xp = prof["xp"]
    next_xp = prof["next_xp"]
    pct = prof["progress_pct"]
    bar_len = 10
    filled = int((pct / 100) * bar_len)
    bar = "▰" * filled + "▱" * (bar_len - filled)

    # Бизнесы и пассивный доход
    user_biz = await db.get_user_businesses(uid)
    total_biz = sum(b["count"] for b in user_biz.values())
    income_hour = sum(user_biz[k]["count"] * BUSINESS_TYPES[k]["income_per_hour"] for k in user_biz if k in BUSINESS_TYPES)

    # Проверка защиты мешка
    hide_left = await db.cooldown_left(uid, "bag_hidden", 5 * 3600)
    bag_status = f"🛡 Защищён ({hms(hide_left)})" if hide_left else "🔓 Открыт для воров"

    # Бонус
    vip_lvl, _, vip_active = await db.get_vip_info(uid)
    cd = 3600 if (vip_active and vip_lvl >= 2) else (7200 if (vip_active and vip_lvl >= 1) else 14400)
    left_bonus = await db.cooldown_left(uid, "gram_daily", cd)
    if left_bonus:
        bonus_line = f"⏳ Бонус через: <b>{hms(left_bonus)}</b>"
    else:
        bonus_line = f"🎁 <b>Бонус готов!</b> Заберите <code>бонус</code>"

    u_data = await db.get_user(uid)
    snowflakes = int(u_data.get("snowflakes", 0) or 0)

    txt = (
        f"❄️ ══ 🎄 ══ 🎁 <b>ЗИМНИЙ БАЛАНС 2026-2027</b> 🎁 ══ 🎄 ══ ❄️\n"
        f"👤 {mention_id(uid, name)}\n\n"
        f"🌑 <b>Баланс:</b> <code>{c(bal)}</code>\n"
        f"❄️ <b>Снежинки:</b> <b>{snowflakes:,} ❄️</b>\n\n"
        f"🎮 <b>Игровой уровень:</b> <b>{lvl} LVL</b> ({xp}/{next_xp} XP)\n"
        f"📊 Прогресс: <code>[{bar}]</code> {pct}%\n"
        f"🎲 Сыграно игр: <b>{prof['games_played']}</b> (побед: {prof['games_won']})\n\n"
        f"🏢 <b>Предприятия:</b> <b>{total_biz} шт.</b>\n"
        f"💵 Доход: <b>+{income_hour:,} 🌑/час</b>\n"
        f"🔒 Мешок: <b>{bag_status}</b>\n\n"
        f"{bonus_line}\n"
        f"💡 <i>Команды:</i> <code>бизнесы</code> · <code>игры</code> · <code>скрыть мешок</code> · <code>купить снежинки</code>"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎁 Забрать бонус", callback_data="gram:daily_claim"),
            InlineKeyboardButton(text="💰 Собрать прибыль", callback_data=f"biz:collect:1:{uid}")
        ],
        [
            InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data=f"biz:my:1:{uid}"),
            InlineKeyboardButton(text="🎰 Игры и Казино", callback_data="games:menu")
        ],
        [
            InlineKeyboardButton(text="❄️ Магазин Снежинок", callback_data="buy_snowflakes_menu")
        ]
    ])
    await message.reply(txt, reply_markup=kb)


async def _award_daily_bonus(uid: int) -> tuple[bool, str, int, float, int, int, int, bool]:
    """Начисляет ежедневный бонус с учетом серий и VIP.

    Возвращает: (success, cd_text, reward, mult, bal, streak, max_streak, is_broken)
    """
    await _ensure_start(uid)
    vip_lvl, _, vip_active = await db.get_vip_info(uid)
    cd = 3600 if (vip_active and vip_lvl >= 2) else (7200 if (vip_active and vip_lvl >= 1) else 14400)
    left = await db.cooldown_left(uid, "gram_daily", cd)
    if left:
        return False, hms(left), 0, 0.0, 0, 0, 0, False

    await db.execute(
        "CREATE TABLE IF NOT EXISTS daily_streaks ("
        "user_id INTEGER PRIMARY KEY, "
        "streak INTEGER DEFAULT 1, "
        "max_streak INTEGER DEFAULT 1, "
        "last_ts INTEGER DEFAULT 0)"
    )

    now = int(time.time())
    streak_row = await db.fetchone("SELECT * FROM daily_streaks WHERE user_id=?", (uid,))

    is_broken = False
    if streak_row and streak_row["last_ts"] > 0:
        diff = now - streak_row["last_ts"]
        if diff <= 36 * 3600:
            streak = streak_row["streak"] + 1
        else:
            streak = 1
            is_broken = True
        max_streak = max(streak, streak_row["max_streak"])
    else:
        streak = 1
        max_streak = 1

    await db.execute(
        "INSERT INTO daily_streaks (user_id, streak, max_streak, last_ts) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET streak=?, max_streak=?, last_ts=?",
        (uid, streak, max_streak, now, streak, max_streak, now)
    )

    if streak >= 30:
        mult = 4.0
    elif streak >= 14:
        mult = 3.0
    elif streak >= 7:
        mult = 2.5
    elif streak == 6:
        mult = 2.0
    elif streak == 5:
        mult = 1.8
    elif streak == 4:
        mult = 1.6
    elif streak == 3:
        mult = 1.4
    elif streak == 2:
        mult = 1.2
    else:
        mult = 1.0

    reward = int(DAILY_COINS * mult)
    bal = await db.add_balance(uid, reward, "daily_bonus")
    await db.set_cooldown(uid, "gram_daily")
    return True, "", reward, mult, bal, streak, max_streak, is_broken


@router.message(Cmd("бонус", "бонус монет", "бонус коинов", "бонус грамм", "монеты бонус", "ежедневный бонус", "дейлик", "стрик", section=S,
                    usage="бонус", desc=f"Ежедневный бонус с серией (до {DAILY_COINS * 4:,} монет)"))
async def cmd_daily(message: Message, **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    success, cd_text, reward, mult, bal, streak, max_streak, is_broken = await _award_daily_bonus(uid)
    if not success:
        return await message.reply(f"⏳ Бонус уже получен.\nСледующий через <b>{cd_text}</b>")

    cycle_day = ((streak - 1) % 7) + 1
    p_bar = "🟩" * cycle_day + "⬜" * (7 - cycle_day)

    broken_text = "⚠️ <i>Вы пропустили день, серия началась заново!</i>\n\n" if is_broken else ""
    jackpot_text = "\n🔥 <b>НЕДЕЛЬНЫЙ ДЖЕКПОТ ЗАБРАН!</b> (+бонусный буст!)" if cycle_day == 7 else ""

    await message.reply(
        f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС!</b>\n\n"
        f"{broken_text}"
        f"💰 Начислено: <b>+{c(reward)}</b> (множитель: <b>x{mult:.1f}</b>) 🎉\n"
        f"💳 Баланс: <b>{c(bal)}</b>\n\n"
        f"🔥 <b>Серия посещений: {streak}-й день подряд!</b>\n"
        f"Цикл: [{p_bar}] ({cycle_day}/7 дней){jackpot_text}\n"
        f"🏆 Рекорд серии: <b>{max_streak} дн.</b>\n\n"
        f"<i>Заходите каждый день, чтобы множитель вырос до x4.0!</i>"
    )


@router.callback_query(F.data == "gram:daily_claim")
async def cb_gram_daily_claim(call: CallbackQuery):
    uid = call.from_user.id
    success, cd_text, reward, mult, bal, streak, max_streak, is_broken = await _award_daily_bonus(uid)
    if not success:
        return await call.answer(f"⏳ Бонус уже получен.\nСледующий через {cd_text}", show_alert=True)

    await call.answer(
        f"🎁 Ежедневный бонус получен!\n+{c(reward)} (x{mult:.1f})\nСерия: {streak} дн.\nБаланс: {c(bal)}",
        show_alert=True
    )

    # Обновляем карточку баланса
    try:
        user_biz = await db.get_user_businesses(uid)
        total_biz = sum(b["count"] for b in user_biz.values())
        income_hour = sum(user_biz[k]["count"] * BUSINESS_TYPES[k]["income_per_hour"] for k in user_biz if k in BUSINESS_TYPES)
        prof = await db.get_game_profile(uid)
        lvl = prof["level"]
        xp = prof["xp"]
        next_xp = prof["next_xp"]
        pct = prof["progress_pct"]
        bar_len = 10
        filled = int((pct / 100) * bar_len)
        bar = "▰" * filled + "▱" * (bar_len - filled)
        hide_left = await db.cooldown_left(uid, "bag_hidden", 5 * 3600)
        bag_status = f"🛡 Защищён ({hms(hide_left)})" if hide_left else "🔓 Открыт для воров"
        vip_lvl, _, vip_active = await db.get_vip_info(uid)
        cd = 3600 if (vip_active and vip_lvl >= 2) else (7200 if (vip_active and vip_lvl >= 1) else 14400)
        left_bonus = await db.cooldown_left(uid, "gram_daily", cd)
        bonus_line = f"⏳ Бонус через: <b>{hms(left_bonus)}</b>" if left_bonus else "🎁 <b>Бонус готов!</b> Заберите <code>бонус</code>"

        txt = (
            f"💳 <b>ФИНАНСОВЫЙ ПРОФИЛЬ</b>\n"
            f"👤 {mention_id(uid, call.from_user.first_name)}\n\n"
            f"🌑 <b>Баланс:</b> <code>{c(bal)}</code>\n\n"
            f"🎮 <b>Игровой уровень:</b> <b>{lvl} LVL</b> ({xp}/{next_xp} XP)\n"
            f"📊 Прогресс: <code>[{bar}]</code> {pct}%\n"
            f"🎲 Сыграно игр: <b>{prof['games_played']}</b> (побед: {prof['games_won']})\n\n"
            f"🏢 <b>Предприятия:</b> <b>{total_biz} шт.</b>\n"
            f"💵 Доход: <b>+{income_hour:,} 🌑/час</b>\n"
            f"🔒 Мешок: <b>{bag_status}</b>\n\n"
            f"{bonus_line}\n"
            f"💡 <i>Команды:</i> <code>бизнесы</code> · <code>игры</code> · <code>скрыть мешок</code>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Забрать бонус", callback_data="gram:daily_claim"),
                InlineKeyboardButton(text="💰 Собрать прибыль", callback_data=f"biz:collect:1:{uid}")
            ],
            [
                InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data=f"biz:my:1:{uid}"),
                InlineKeyboardButton(text="🎰 Игры и Казино", callback_data="games:menu")
            ]
        ])
        await call.message.edit_text(txt, reply_markup=kb)
    except Exception:
        pass


@router.callback_query(F.data == "games:menu")
async def cb_games_menu(call: CallbackQuery):
    from h_webapp import _get_webapp_kb
    is_grp = getattr(call.message.chat, "type", "") in {"group", "supergroup"}
    try:
        await call.message.reply(GAMES_TEXT, reply_markup=_get_webapp_kb(is_group=is_grp))
        await call.answer()
    except Exception:
        await call.answer("Откройте список игр командой: игры", show_alert=True)


@router.message(Cmd("топ", "топ монет", "топ игроков", "топ коинов", "топ грамм", "топ граммов", "топ грами", "топ богатых", "топ баланс", section=S,
                    usage="топ", desc="Богатейшие игроки"))
async def cmd_top(message: Message, **kw):
    if not await topic_ok(message):
        return
    rows = await db.fetchall(
        "SELECT user_id, first_name, username, balance FROM users WHERE balance > 0 AND user_id != 8545937596 AND (username IS NULL OR lower(username) != 'moxxichat_bot') "
        "ORDER BY balance DESC LIMIT 10")
    if not rows:
        return await message.reply("Пока никто не играл.")
    medals = ["👑🥇", "🥈", "🥉"] + ["❄️"] * 7
    lines = []
    for i, r in enumerate(rows):
        uname = r["first_name"] or r["username"] or f"Игрок {r['user_id']}"
        lines.append(f"{medals[i]} {mention_id(r['user_id'], uname)} — <b>{c(r['balance'])}</b>")
    await message.reply(
        "❄️ ══ 🎄 ══ 🎁 <b>ЗИМНИЙ ТОП БОГАЧЕЙ 2026-2027</b> 🎁 ══ 🎄 ══ ❄️\n"
        "🏆 <i>Самые успешные магнаты вселенной MOXXI:</i>\n\n"
        + "\n".join(lines) + "\n\n"
        "✨ <i>Фармите граммы и врывайтесь на праздничный пьедестал!</i>"
    )


@router.message(Cmd("восстановить топ", "сброс топа", "сбросить топ", "вернуть топ", "фикс топа", "исправить топ",
                    "вернуть балансы", "слить базы", "восстановить базу", "восстановить уровни",
                    "restore top", "reset top", section=S,
                    usage="восстановить топ", desc="Объединить базы 22 и 03, восстановить балансы, уровни и предприятия"))
async def cmd_restore_top(message: Message, bot: Bot, **kw):
    import config
    from core_ranks import effective_rank
    have = await effective_rank(message, bot)
    is_admin = bool(message.from_user and (message.from_user.id == config.OWNER_ID or message.from_user.id in config.ADMINS or message.from_user.id in (8412527198, 8297844640, 6592023977)))
    if have < 6 and not is_admin:
        return await message.reply("🔒 Команда доступна техническому администратору и руководству.")
    
    import core_restore_merge
    res = await core_restore_merge.apply_full_merge(force=True)
    rows = await db.fetchall(
        "SELECT user_id, first_name, balance FROM users WHERE balance > 0 AND user_id != 8545937596 AND (username IS NULL OR lower(username) != 'moxxichat_bot') "
        "ORDER BY balance DESC LIMIT 10")
    
    medals = ["🥇", "🥈", "🥉"] + ["🔹"] * 7
    top_lines = "\n".join(
        f"{medals[i]} {mention_id(r['user_id'], r['first_name'])} — {c(r['balance'])}"
        for i, r in enumerate(rows))
    
    await message.reply(
        f"🏆 ✨ <b>БАЗА ДАННЫХ 22 И 03 ЧИСЛА УСПЕШНО ОБЪЕДИНЕНА!</b> ✨ 🏆\n"
        f"✦ ══ • ⊰ 💰 🏢 ⚡️ ⊱ • ══ ✦\n\n"
        f"✅ Объединены балансы 22 + 03 у <b>{res.get('users_updated', 122)}</b> игроков!\n"
        f"✅ Восстановлены уровни и игровой опыт XP у <b>{res.get('stats_updated', 65)}</b> игроков!\n"
        f"✅ Восстановлены предприятия: <b>{res.get('biz_updated', 145)}</b> объектов!\n\n"
        f"🌑 <b>АКТУАЛЬНЫЙ ТОП ПО БАЛАНСУ:</b>\n{top_lines}")


@router.message(Cmd("снести фермы", "сброс ферм", "сбросить фермы", "снести бизнесы", "сброс бизнесов",
                    "сбросить бизнесы", "сброс экономики", "сбросить экономику", "снести все фермы",
                    "вайп ферм", "вайп бизнесов", "вайп экономики", "сброс уровней", "reset biz",
                    section=S,
                    usage="снести фермы", desc="Снести все купленные фермы/заводы, сбросить уровни и вернуть балансы"))
async def cmd_wipe_businesses(message: Message, bot: Bot, **kw):
    import config
    from core_ranks import effective_rank
    have = await effective_rank(message, bot)
    is_admin = bool(message.from_user and (message.from_user.id == config.OWNER_ID or message.from_user.id in config.ADMINS or message.from_user.id in (8412527198, 8297844640, 6592023977)))
    if have < 6 and not is_admin:
        return await message.reply("🔒 Команда доступна техническому администратору и руководству.")

    res = await db.reset_all_businesses_and_levels()
    rows = await db.fetchall(
        "SELECT user_id, first_name, balance FROM users WHERE balance > 0 AND user_id != 8545937596 AND (username IS NULL OR lower(username) != 'moxxichat_bot') "
        "ORDER BY balance DESC LIMIT 10")

    medals = ["🥇", "🥈", "🥉"] + ["🔹"] * 7
    top_lines = "\n".join(
        f"{medals[i]} {mention_id(r['user_id'], r['first_name'])} — {c(r['balance'])}"
        for i, r in enumerate(rows))

    await message.reply(
        f"🧹 <b>Экономика и имущество полностью очищены!</b>\n\n"
        f"✅ <b>Снесено предприятий:</b> {res['businesses_deleted']} шт. (все фермы, заводы, дома, ТЦ, шахты удалены)\n"
        f"✅ <b>Сброшены уровни казино:</b> у {res['stats_reset']} игроков\n"
        f"✅ <b>Балансы игроков:</b> возвращены к исходному состоянию до ошибки!\n\n"
        f"🌑 <b>Актуальный эталонный топ:</b>\n{top_lines}")


@router.message(Cmd("п", "п.", "передать", "перевод", "дать", "передать монеты", "дать монеты", "перевод монет",
                    "передать коины", "дать коины", "передать граммы", "дать граммы", "pay", "give", section=S,
                    usage="п {ссылка} {сумма}", desc="Передать валюту 🌑"))
async def cmd_give(message: Message, bot: Bot, args: str = "", **kw):
    had_prefix = kw.get("had_prefix", False)
    raw_args = (args or "").strip()
    if not had_prefix and not raw_args and not message.reply_to_message:
        return  # Одиночная буква 'п' в чате без параметров и без реплая игнорируется
    if not await topic_ok(message):
        return
    uid, name, rest = await resolve_target(message, args, bot)
    if not uid:
        if not had_prefix and not message.reply_to_message:
            return
        return await message.reply("Укажите получателя: реплаем или @ником.\nПример: <code>п @user 5000</code> или <code>п 5000</code> ответом")
    if uid == message.from_user.id:
        return await message.reply("Себе передать нельзя 🙂")
    bal = await db.get_balance(message.from_user.id)
    amount = parse_amount(rest, bal, 1)
    if not amount or amount <= 0:
        return await message.reply("Укажите сумму: <code>п @user 5000</code> или <code>п 5000</code> ответом")
    if amount > bal:
        return await message.reply(f"Недостаточно средств.\nВаш баланс: <b>{c(bal)}</b>")
    
    sender_bal = await db.add_balance(message.from_user.id, -amount, "give_out", str(uid))
    await db.add_balance(uid, amount, "give_in", str(message.from_user.id))
    await message.reply(
        f"✅ {mention(message.from_user)} ➡️ {mention_id(uid, name)}\n"
        f"Передано: <b>{c(amount)}</b>\n"
        f"Остаток на балансе: <b>{c(sender_bal)}</b>")



# ═══════════════ СИСТЕМА БИЗНЕСОВ И НАКОПИТЕЛЕЙ (50 ПРЕДПРИЯТИЙ) ═══════════════

def _format_single_biz_card(
    uid: int,
    user_name: str,
    biz_key: str,
    biz_data: dict,
    biz_lvl: int,
    buff_mult: float = 1.0,
    page: int = 1,
    owner_id: int | None = None
) -> tuple[str, InlineKeyboardMarkup]:
    """Карточка отдельного предприятия игрока по концепту накопителя прибыли."""
    from datetime import datetime, timezone, timedelta
    info = BUSINESS_TYPES.get(biz_key, {})
    now = int(time.time())

    purchased_at = biz_data.get("purchased_at") or biz_data.get("last_collect") or now
    msk_dt = datetime.fromtimestamp(purchased_at, timezone(timedelta(hours=3)))
    dt_str = msk_dt.strftime("%d.%m.%Y %H:%M")
    diff_sec = max(0, now - purchased_at)
    days = diff_sec // 86400
    hours = (diff_sec % 86400) // 3600

    last_col = biz_data.get("last_collect", now)
    time_elapsed = max(0, now - last_col)

    # 1/16 уровень (бонус +10% к доходу и ёмкости склада за каждый уровень)
    lvl_mult = 1.0 + 0.10 * (biz_lvl - 1)
    effective_hour_inc = int(info.get("income_per_hour", 1000) * lvl_mult * buff_mult)
    effective_cap = int(info.get("capacity_limit", 10000) * lvl_mult)

    # Накопление по времени (не превышая максимальный лимит склада)
    accumulated = min(effective_cap, int(effective_hour_inc * (time_elapsed / 3600.0)))
    tax_day = int(round(effective_hour_inc * 24 * info.get("tax_rate", 0.02)))

    bonus_inc = int(info.get("income_per_hour", 1000) * 0.10)
    upgrade_cost = int(info.get("base_price", 10000) * 0.60 * biz_lvl)

    lines = [
        f"{info['emoji']} <b>{info['name']}</b>\n",
        f"👤 <b>Владелец:</b> {mention_id(uid, user_name)}",
        f"📅 <b>Куплен:</b> <code>{dt_str}</code>",
        f"⏰ <b>Владеете:</b> <b>{days}д {hours}ч</b>\n",
        f"⭐ <b>Уровень:</b> <b>{biz_lvl}/16</b>",
        f"📈 <b>Доход:</b> <code>+{effective_hour_inc:,} 🪙/час</code>",
        f"📊 <b>Налог:</b> 2.0% (<code>{tax_day:,} 🪙/день</code>)",
        f"📦 <b>Накоплено:</b> <code>{accumulated:,} / {effective_cap:,} 🪙</code>\n"
    ]

    if biz_lvl < 16:
        lines.append(f"⬆️ <b>Улучшение:</b> <code>+{bonus_inc:,} 🪙/час</code> за <b>{upgrade_cost:,} 🪙</b>")
    else:
        lines.append("👑 <b>Максимальный уровень улучшения достигнут (16/16)!</b>")

    card_text = "\n".join(lines).replace(",", " ")

    oid = owner_id or uid
    kb_rows = [
        [InlineKeyboardButton(text=f"💰 Собрать прибыль (+{accumulated:,} 🪙)".replace(",", " "), callback_data=f"biz:col_one:{biz_key}:{page}:{oid}")],
    ]
    if biz_lvl < 16:
        kb_rows.append([
            InlineKeyboardButton(text=f"⬆️ Улучшить (+{bonus_inc:,}/ч за {upgrade_cost:,} 🪙)".replace(",", " "), callback_data=f"biz:upg_one:{biz_key}:{page}:{oid}")
        ])
    kb_rows.append([
        InlineKeyboardButton(text="◀️ Назад в каталог бизнесов", callback_data=f"biz:page:{page}:{oid}")
    ])

    return card_text, InlineKeyboardMarkup(inline_keyboard=kb_rows)


def _render_biz_menu(
    uid: int,
    user_biz: dict[str, dict],
    prof: dict,
    page: int = 1,
    user_biz_levels: dict[str, int] | None = None,
    user_name: str = "",
    owner_id: int | None = None,
    expanded: bool = False
) -> tuple[str, InlineKeyboardMarkup]:
    lvl = prof["level"]
    now = int(time.time())
    if user_biz_levels is None:
        user_biz_levels = {}
    oid = owner_id or uid

    total_income_hour = 0
    accumulated_profit = 0
    owned_items = []

    for k, info in BUSINESS_TYPES.items():
        cnt = user_biz.get(k, {}).get("count", 0)
        if cnt > 0:
            last_col = user_biz[k].get("last_collect", now)
            biz_lvl = user_biz_levels.get(k, 1)
            lvl_mult = 1.0 + 0.10 * (biz_lvl - 1)
            eff_inc = int(info["income_per_hour"] * lvl_mult)
            eff_cap = int(info["capacity_limit"] * lvl_mult)
            elapsed = max(0, now - last_col)
            profit = min(eff_cap, int(eff_inc * (elapsed / 3600.0)))

            total_income_hour += eff_inc
            accumulated_profit += profit
            line = f"• {info['emoji']} <b>{info['name']}</b> ({biz_lvl}/16 ⭐): {profit:,} / {eff_cap:,} 🪙 (+{eff_inc:,} 🪙/ч)".replace(",", " ")
            owned_items.append({
                "key": k,
                "info": info,
                "lvl": biz_lvl,
                "profit": profit,
                "eff_inc": eff_inc,
                "line": line
            })

    # Сортируем имущество по прибыльности (топ-бизнесы вверху)
    owned_items.sort(key=lambda x: x["eff_inc"], reverse=True)
    total_owned_count = len(owned_items)
    owned_keys = [item["key"] for item in owned_items]

    # Вариант 1 (Умный Топ-4)
    if total_owned_count <= 4 or expanded:
        owned_lines = [item["line"] for item in owned_items]
        if expanded and total_owned_count > 4:
            owned_lines.append(f"<i>(Показаны все {total_owned_count} предприятий)</i>")
    else:
        owned_lines = [item["line"] for item in owned_items[:4]]
        remaining = total_owned_count - 4
        owned_lines.append(f"• 🔽 <i>... и ещё {remaining} предприятий (нажмите кнопку ниже)</i>")

    main_biz = [(k, v) for k, v in BUSINESS_TYPES.items() if "id" in v]
    main_biz.sort(key=lambda x: x[1]["id"])
    per_page = 10
    total_pages = max(1, (len(main_biz) + per_page - 1) // per_page)
    page = max(1, min(total_pages, page))

    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    page_biz = main_biz[start_idx:end_idx]

    market_lines = []
    for k, info in page_biz:
        buy_p, trend = get_market_price(k, is_sell=False)
        sell_p, _ = get_market_price(k, is_sell=True)
        is_owned = user_biz.get(k, {}).get("count", 0) > 0
        lock = "👑 " if is_owned else ("🔒 " if lvl < info["req_lvl"] else "✅ ")
        lvl_note = " <i>(Куплено)</i>" if is_owned else (f" <i>(с {info['req_lvl']} LVL)</i>" if lvl < info["req_lvl"] else "")
        market_lines.append(
            f"{lock}{info['emoji']} <b>#{info['id']} {info['name']}</b>{lvl_note}\n"
            f"   Купить: <b>{c(buy_p)}</b> [{trend}] · Продать (б/у ~50%): <b>{c(sell_p)}</b>\n"
            f"   Доход: <code>+{info['income_per_hour']:,} 🪙/час</code> · Склад: <b>{info['capacity_limit']:,} 🪙</b>".replace(",", " ")
        )

    owned_txt = "\n".join(owned_lines) if owned_lines else "<i>У вас пока нет купленных предприятий.</i>"
    market_txt = "\n\n".join(market_lines)

    user_disp = mention_id(uid, user_name) if user_name else f"<b>Игрок {uid}</b>"
    text = (
        f"🏢 <b>РЫНОК БИЗНЕСОВ И ИМУЩЕСТВА</b> 📈\n\n"
        f"👤 <b>Владелец меню:</b> {user_disp}\n"
        f"🎮 <b>Ваш игровой уровень:</b> <b>{lvl} LVL</b> ({prof['xp']}/{prof['next_xp']} XP)\n"
        f"💵 <b>Суммарный доход:</b> <b>+{total_income_hour:,} 🪙/час</b>\n"
        f"💰 <b>Накоплено к сбору:</b> <b>+{accumulated_profit:,} 🪙</b>\n\n"
        f"📦 <b>Ваше имущество ({total_owned_count} шт.):</b>\n{owned_txt}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>Каталог рынка (Страница {page}/{total_pages}):</b>\n\n"
        f"{market_txt}\n\n"
        f"💡 <i>Команды:</i> <code>бизнес [название]</code> · <code>купить [номер/название]</code> · <code>собрать</code>"
    ).replace(",", " ")

    rows = [
        [InlineKeyboardButton(text=f"💰 Собрать прибыль (+{accumulated_profit:,} 🪙)".replace(",", " "), callback_data=f"biz:collect:{page}:{oid}")],
    ]

    # Кнопка сворачивания / разворачивания если предприятий больше 4
    if total_owned_count > 4:
        if expanded:
            rows.append([
                InlineKeyboardButton(text="🔼 Свернуть в Топ-4", callback_data=f"biz:collapse:{page}:{oid}")
            ])
        else:
            rows.append([
                InlineKeyboardButton(text=f"🔽 Развернуть все ({total_owned_count} шт.)", callback_data=f"biz:expand:{page}:{oid}")
            ])

    if owned_keys:
        owned_btns = []
        for ok in owned_keys[:4]:
            ob = BUSINESS_TYPES[ok]
            owned_btns.append(InlineKeyboardButton(text=f"⚙️ {ob['emoji']} {ob['name'][:10]}", callback_data=f"biz:card:{ok}:{page}:{oid}"))
        if len(owned_btns) <= 2:
            rows.append(owned_btns)
        else:
            rows.append(owned_btns[:2])
            rows.append(owned_btns[2:])

    for i in range(0, len(page_biz), 2):
        row = []
        k1, b1 = page_biz[i]
        b1_owned = user_biz.get(k1, {}).get("count", 0) > 0
        btn1_text = f"⚙️ {b1['name'][:11]}" if b1_owned else f"{b1['emoji']} {b1['name'][:11]}"
        btn1_cb = f"biz:card:{k1}:{page}:{oid}" if b1_owned else f"biz:buy:{k1}:{page}:{oid}"
        row.append(InlineKeyboardButton(text=btn1_text, callback_data=btn1_cb))

        if i + 1 < len(page_biz):
            k2, b2 = page_biz[i + 1]
            b2_owned = user_biz.get(k2, {}).get("count", 0) > 0
            btn2_text = f"⚙️ {b2['name'][:11]}" if b2_owned else f"{b2['emoji']} {b2['name'][:11]}"
            btn2_cb = f"biz:card:{k2}:{page}:{oid}" if b2_owned else f"biz:buy:{k2}:{page}:{oid}"
            row.append(InlineKeyboardButton(text=btn2_text, callback_data=btn2_cb))
        rows.append(row)

    prev_p = max(1, page - 1)
    next_p = min(total_pages, page + 1)
    rows.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data=f"biz:page:{prev_p}:{oid}"),
        InlineKeyboardButton(text=f"📄 Стр. {page}/{total_pages}", callback_data=f"biz:refresh:{page}:{oid}"),
        InlineKeyboardButton(text="Вперёд ▶️", callback_data=f"biz:page:{next_p}:{oid}"),
    ])
    my_title = f"🏢 Мои бизнесы ({total_owned_count})" if total_owned_count > 0 else "🏢 Мои бизнесы"
    rows.append([
        InlineKeyboardButton(text=my_title, callback_data=f"biz:my:{page}:{oid}"),
        InlineKeyboardButton(text="🔄 Обновить рынок", callback_data=f"biz:refresh:{page}:{oid}")
    ])
    rows.append([
        InlineKeyboardButton(text="🔙 Вернуться в меню", callback_data=f"biz:home:{oid}")
    ])

    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Cmd("бизнесы", "бизнес", "б", "предприятия", "имущество", "заводы", "фермы", "недвижимость", section=S,
                    usage="бизнесы [название]", desc="Рынок предприятий, карточка бизнеса и сбор прибыли"))
async def cmd_businesses(message: Message, args: str = "", **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)
    user_biz = await db.get_user_businesses(uid)
    user_levels = await db.get_user_business_levels(uid)
    uname = message.from_user.first_name or f"Игрок {uid}"

    q = (args or "").strip().lower()
    if q:
        biz_key, info = find_business_by_alias(q)
        if biz_key and biz_key in user_biz and user_biz[biz_key]["count"] > 0:
            biz_lvl = user_levels.get(biz_key, 1)
            buff_mult = await get_user_buff_multiplier(uid, "biz_mult")
            text, kb = _format_single_biz_card(uid, uname, biz_key, user_biz[biz_key], biz_lvl, buff_mult, owner_id=uid)
            return await message.reply(text, reply_markup=kb)

    prof = await db.get_game_profile(uid)
    text, kb = _render_biz_menu(uid, user_biz, prof, user_biz_levels=user_levels, user_name=uname, owner_id=uid)
    await message.reply(text, reply_markup=kb)


@router.message(Cmd("ферма", "кофейня", "автосервис", "завод", "пиццерия", "тц", "порт", "шахта", "небоскреб", "небоскрёб", section=S,
                    usage="ферма", desc="Быстрый просмотр карточки предприятия"))
async def cmd_single_biz_shortcut(message: Message, **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)
    txt = (message.text or "").strip().lower()
    biz_key, info = find_business_by_alias(txt)
    if not biz_key:
        return
    user_biz = await db.get_user_businesses(uid)
    if biz_key in user_biz and user_biz[biz_key]["count"] > 0:
        biz_lvl = await db.get_business_level(uid, biz_key)
        buff_mult = await get_user_buff_multiplier(uid, "biz_mult")
        uname = message.from_user.first_name or f"Игрок {uid}"
        text, kb = _format_single_biz_card(uid, uname, biz_key, user_biz[biz_key], biz_lvl, buff_mult, owner_id=uid)
        return await message.reply(text, reply_markup=kb)
    else:
        buy_p, trend = get_market_price(biz_key, is_sell=False)
        return await message.reply(
            f"ℹ️ У вас пока нет предприятия {info['emoji']} <b>«{info['name']}»</b>.\n\n"
            f"Купить его можно на рынке: <code>купить {info['name']}</code> за <b>{c(buy_p)}</b> [{trend}]\n"
            f"Или откройте весь каталог: <code>бизнесы</code>"
        )


@router.message(Cmd("собрать", "прибыль", "собрать прибыль", "снять прибыль", section=S,
                    usage="собрать", desc="Собрать накопленную прибыль с предприятий"))
async def cmd_collect_profit(message: Message, **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)
    user_biz = await db.get_user_businesses(uid)
    if not user_biz:
        return await message.reply("У вас пока нет купленных предприятий. Купите что-нибудь в <code>бизнесы</code>!")

    now = int(time.time())
    total_collected = 0
    keys_to_update = []
    biz_buff = await get_user_buff_multiplier(uid, "biz_mult")
    user_levels = await db.get_user_business_levels(uid)

    for k, data in user_biz.items():
        if k in BUSINESS_TYPES and data["count"] > 0:
            info = BUSINESS_TYPES[k]
            last_col = data.get("last_collect", now)
            time_elapsed = max(0, now - last_col)
            biz_lvl = user_levels.get(k, 1)
            lvl_mult = 1.0 + 0.10 * (biz_lvl - 1)
            eff_hour_inc = int(info["income_per_hour"] * lvl_mult * biz_buff)
            eff_cap = int(info["capacity_limit"] * lvl_mult)

            profit = min(eff_cap, int(eff_hour_inc * (time_elapsed / 3600.0)))
            if profit > 0:
                total_collected += profit
                keys_to_update.append(k)

    if total_collected <= 0:
        return await message.reply("⏳ Прибыль ещё не успела накопиться (начисление происходит по мере работы предприятий).")

    await db.update_business_collect_time(uid, keys_to_update)
    new_bal = await db.add_coins(uid, total_collected, "biz_income")

    buff_tag = f"\n⚡️ <i>Активен буст прибыли: <b>x{biz_buff:.1f}</b>!</i>" if biz_buff > 1.0 else ""
    await message.reply(
        f"💰 <b>Прибыль успешно собрана!</b>\n\n"
        f"Начислено: <b>+{c(total_collected)}</b> 🎉{buff_tag}\n"
        f"Ваш новый баланс: <b>{c(new_bal)}</b>"
    )


@router.message(Cmd("прокачать", "улучшить", "прокачать бизнес", "улучшить бизнес",
                    "апнуть", "апнуть бизнес", "прокачка", section=S,
                    usage="прокачать {бизнес}",
                    desc="Прокачать уровень предприятия (до 16 LVL, +10% к доходу и складу)"))
async def cmd_upgrade_business(message: Message, bot: Bot, args: str = "", **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)

    parts = (args or "").strip().split()
    if not parts:
        return await message.reply(
            "🏢 <b>Прокачка предприятий (до 16 LVL):</b>\n\n"
            "Каждый уровень даёт <b>+10% к доходу в час</b> и вместимости склада!\n\n"
            "Формат: <code>прокачать [название/номер]</code>\n"
            "Пример: <code>прокачать ферма</code> · <code>прокачать кофейня</code> · <code>прокачать 1</code>\n\n"
            "Ваши предприятия: <code>бизнесы</code>"
        )

    q = parts[0]
    biz_key, info = find_business_by_alias(q)
    if not biz_key:
        return await message.reply("❌ Предприятие не найдено. Проверьте название в <code>бизнесы</code>.")

    user_biz = await db.get_user_businesses(uid)
    if biz_key not in user_biz or user_biz[biz_key]["count"] <= 0:
        return await message.reply(f"❌ У вас нет предприятия {info['emoji']} <b>{info['name']}</b>!")

    cur_lvl = await db.get_business_level(uid, biz_key)
    if cur_lvl >= 16:
        return await message.reply(f"⭐ Предприятие {info['emoji']} <b>{info['name']}</b> уже достигло максимального 16 уровня!")

    upgrade_cost = int(info["base_price"] * 0.60 * cur_lvl)
    bal = await db.get_coins(uid)
    if bal < upgrade_cost:
        return await message.reply(f"❌ Недостаточно монет! Нужно: <b>{c(upgrade_cost)}</b>, у вас: <b>{c(bal)}</b>.")

    await db.add_coins(uid, -upgrade_cost, "biz_upgrade", f"{biz_key}:{cur_lvl+1}")
    await db.execute(
        "INSERT INTO business_upgrades (user_id, biz_key, level) VALUES (?, ?, ?) ON CONFLICT(user_id, biz_key) DO UPDATE SET level=?",
        (uid, biz_key, cur_lvl + 1, cur_lvl + 1)
    )
    new_inc = int(info["income_per_hour"] * (1.0 + 0.10 * cur_lvl))
    new_cap = int(info["capacity_limit"] * (1.0 + 0.10 * cur_lvl))
    await message.reply(
        f"🎉 <b>Улучшение выполнено!</b>\n\n"
        f"{info['emoji']} <b>{info['name']}</b> прокачан до <b>{cur_lvl+1}/16 LVL</b>!\n"
        f"📈 Новый доход: <code>+{new_inc:,} 🪙/час</code>\n"
        f"📦 Новый лимит склада: <code>{new_cap:,} 🪙</code>".replace(",", " ")
    )


@router.callback_query(F.data.startswith("biz:"))
async def cb_business(call: CallbackQuery):
    parts = call.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    # Проверка владельца меню: доступно только тому, кто вызвал команду б / бизнесы
    owner_id = None
    if len(parts) >= 3 and parts[-1].isdigit():
        owner_id = int(parts[-1])

    if owner_id and call.from_user.id != owner_id:
        return await call.answer("⛔️ Это не ваше меню бизнеса! Откройте своё командой «б» или «бизнесы».", show_alert=True)

    uid = call.from_user.id
    uname = call.from_user.first_name or f"Игрок {uid}"

    if action in ("page", "refresh", "expand", "collapse"):
        expanded = (action == "expand")
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        user_biz = await db.get_user_businesses(uid)
        user_levels = await db.get_user_business_levels(uid)
        prof = await db.get_game_profile(uid)
        text, kb = _render_biz_menu(uid, user_biz, prof, page=page, user_biz_levels=user_levels, user_name=uname, owner_id=uid, expanded=expanded)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        if action == "expand":
            return await call.answer("🔽 Список предприятий развёрнут")
        elif action == "collapse":
            return await call.answer("🔼 Свёрнуто в Топ-4")
        return await call.answer(f"📄 Страница {page}" if action == "page" else "🔄 Рынок обновлён")

    if action in ("home", "back_menu"):
        try:
            if call.message.chat.type == "private":
                from h_start import main_kb, main_text
                u = await db.get_user(uid)
                await call.message.edit_text(await main_text(call.from_user.first_name, u),
                                             reply_markup=await main_kb(uid))
            else:
                from h_helpmenu import _menu_kb, _menu_text
                await call.message.edit_text(_menu_text(), reply_markup=_menu_kb(0))
        except Exception:
            pass
        return await call.answer()

    if action == "card":
        biz_key = parts[2] if len(parts) > 2 else ""
        page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
        user_biz = await db.get_user_businesses(uid)
        if biz_key not in user_biz or user_biz[biz_key]["count"] <= 0:
            return await call.answer("У вас нет этого предприятия!", show_alert=True)
        biz_lvl = await db.get_business_level(uid, biz_key)
        buff_mult = await get_user_buff_multiplier(uid, "biz_mult")
        text, kb = _format_single_biz_card(uid, uname, biz_key, user_biz[biz_key], biz_lvl, buff_mult, page=page, owner_id=uid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return await call.answer()

    if action == "col_one":
        biz_key = parts[2] if len(parts) > 2 else ""
        page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
        user_biz = await db.get_user_businesses(uid)
        if biz_key not in user_biz or user_biz[biz_key]["count"] <= 0:
            return await call.answer("У вас нет этого предприятия!", show_alert=True)

        info = BUSINESS_TYPES.get(biz_key)
        now = int(time.time())
        last_col = user_biz[biz_key].get("last_collect", now)
        time_elapsed = max(0, now - last_col)
        biz_lvl = await db.get_business_level(uid, biz_key)
        buff_mult = await get_user_buff_multiplier(uid, "biz_mult")

        lvl_mult = 1.0 + 0.10 * (biz_lvl - 1)
        eff_hour_inc = int(info["income_per_hour"] * lvl_mult * buff_mult)
        eff_cap = int(info["capacity_limit"] * lvl_mult)
        profit = min(eff_cap, int(eff_hour_inc * (time_elapsed / 3600.0)))

        if profit <= 0:
            return await call.answer("⏳ Прибыль ещё не успела накопиться!", show_alert=True)

        await db.update_business_collect_time(uid, [biz_key])
        await db.add_coins(uid, profit, "biz_income", biz_key)

        boost_tag = f" (⚡️ Буст x{buff_mult:.1f})" if buff_mult > 1.0 else ""
        await call.answer(f"💰 Собрано: +{profit:,} 🪙{boost_tag}!".replace(",", " "), show_alert=True)

        # Перерисовываем карточку
        user_biz = await db.get_user_businesses(uid)
        text, kb = _format_single_biz_card(uid, uname, biz_key, user_biz[biz_key], biz_lvl, buff_mult, page=page, owner_id=uid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return

    if action == "upg_one":
        biz_key = parts[2] if len(parts) > 2 else ""
        page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
        info = BUSINESS_TYPES.get(biz_key)
        if not info:
            return await call.answer("Предприятие не найдено")

        user_biz = await db.get_user_businesses(uid)
        if biz_key not in user_biz or user_biz[biz_key]["count"] <= 0:
            return await call.answer("У вас нет этого предприятия!", show_alert=True)

        biz_lvl = await db.get_business_level(uid, biz_key)
        if biz_lvl >= 16:
            return await call.answer("⭐ Максимальный 16 уровень уже достигнут!", show_alert=True)

        upgrade_cost = int(info["base_price"] * 0.60 * biz_lvl)
        bal = await db.get_coins(uid)
        if bal < upgrade_cost:
            return await call.answer(f"❌ Недостаточно монет! Нужно: {upgrade_cost:,} 🪙, у вас: {bal:,} 🪙".replace(",", " "), show_alert=True)

        await db.add_coins(uid, -upgrade_cost, "biz_upgrade", f"{biz_key}:{biz_lvl+1}")
        await db.execute(
            "INSERT INTO business_upgrades (user_id, biz_key, level) VALUES (?, ?, ?) ON CONFLICT(user_id, biz_key) DO UPDATE SET level=?",
            (uid, biz_key, biz_lvl + 1, biz_lvl + 1)
        )
        await call.answer(f"🎉 «{info['name']}» прокачан до {biz_lvl+1}/16 LVL!\nДоход и склад выросли на +10%!", show_alert=True)

        buff_mult = await get_user_buff_multiplier(uid, "biz_mult")
        user_biz = await db.get_user_businesses(uid)
        text, kb = _format_single_biz_card(uid, uname, biz_key, user_biz[biz_key], biz_lvl + 1, buff_mult, page=page, owner_id=uid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return

    if action == "my":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        user_biz = await db.get_user_businesses(uid)
        user_levels = await db.get_user_business_levels(uid)
        tot_inc = 0
        tot_accum = 0
        now = int(time.time())
        owned_lines = []
        my_btns = []

        for k, info in BUSINESS_TYPES.items():
            cnt = user_biz.get(k, {}).get("count", 0)
            if cnt > 0:
                biz_lvl = user_levels.get(k, 1)
                lvl_mult = 1.0 + 0.10 * (biz_lvl - 1)
                eff_inc = int(info["income_per_hour"] * lvl_mult)
                eff_cap = int(info["capacity_limit"] * lvl_mult)
                elapsed = max(0, now - user_biz[k].get("last_collect", now))
                acc = min(eff_cap, int(eff_inc * (elapsed / 3600.0)))
                tot_inc += eff_inc
                tot_accum += acc
                owned_lines.append(f"• {info['emoji']} <b>{info['name']}</b> ({biz_lvl}/16 ⭐): {acc:,} / {eff_cap:,} 🪙 (+{eff_inc:,} 🪙/ч)".replace(",", " "))
                my_btns.append(InlineKeyboardButton(text=f"{info['emoji']} {info['name']}", callback_data=f"biz:card:{k}:{page}:{uid}"))

        owned_txt = "\n".join(owned_lines) if owned_lines else "<i>У вас пока нет купленных предприятий.</i>"
        txt = (
            f"🏢 <b>МОИ ПРЕДПРИЯТИЯ И ИМУЩЕСТВО</b>\n\n"
            f"👤 <b>Владелец:</b> {mention_id(uid, call.from_user.first_name)}\n"
            f"💵 <b>Суммарный доход:</b> <b>+{tot_inc:,} 🪙/час</b>\n"
            f"📦 <b>Накоплено к сбору:</b> <b>+{tot_accum:,} 🪙</b>\n\n"
            f"{owned_txt}\n\n"
            f"💡 <i>Нажмите на предприятие ниже, чтобы открыть его карточку:</i>"
        ).replace(",", " ")

        kb_grid = [
            [InlineKeyboardButton(text=f"💰 Собрать всё (+{tot_accum:,} 🪙)".replace(",", " "), callback_data=f"biz:collect:{page}:{uid}")],
        ]
        for i in range(0, len(my_btns), 2):
            kb_grid.append(my_btns[i:i+2])
        kb_grid.append([InlineKeyboardButton(text="◀️ Назад в каталог", callback_data=f"biz:page:{page}:{uid}")])
        kb_grid.append([InlineKeyboardButton(text="🔙 Вернуться в меню", callback_data=f"biz:home:{uid}")])

        try:
            await call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_grid))
        except Exception:
            pass
        return await call.answer("Мои бизнесы")

    if action == "collect":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        user_biz = await db.get_user_businesses(uid)
        if not user_biz:
            return await call.answer("У вас нет предприятий!", show_alert=True)
        now = int(time.time())
        total = 0
        keys = []
        biz_buff = await get_user_buff_multiplier(uid, "biz_mult")
        user_levels = await db.get_user_business_levels(uid)

        for k, data in user_biz.items():
            if k in BUSINESS_TYPES and data["count"] > 0:
                info = BUSINESS_TYPES[k]
                last_col = data.get("last_collect", now)
                time_elapsed = max(0, now - last_col)
                biz_lvl = user_levels.get(k, 1)
                lvl_mult = 1.0 + 0.10 * (biz_lvl - 1)
                eff_hour_inc = int(info["income_per_hour"] * lvl_mult * biz_buff)
                eff_cap = int(info["capacity_limit"] * lvl_mult)

                profit = min(eff_cap, int(eff_hour_inc * (time_elapsed / 3600.0)))
                if profit > 0:
                    total += profit
                    keys.append(k)

        if total <= 0:
            return await call.answer("⏳ Прибыль ещё не успела накопиться!", show_alert=True)

        await db.update_business_collect_time(uid, keys)
        await db.add_coins(uid, total, "biz_income")
        boost_note = f" (⚡️ Буст x{biz_buff:.1f})" if biz_buff > 1.0 else ""
        await call.answer(f"💰 Собрано: +{total:,} 🪙{boost_note}!".replace(",", " "), show_alert=True)

        user_biz = await db.get_user_businesses(uid)
        prof = await db.get_game_profile(uid)
        text, kb = _render_biz_menu(uid, user_biz, prof, page=page, user_biz_levels=user_levels, user_name=uname, owner_id=uid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return

    if action == "buy":
        biz_key = parts[2] if len(parts) > 2 else ""
        page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
        info = BUSINESS_TYPES.get(biz_key)
        if not info:
            return await call.answer("Предприятие не найдено")
        prof = await db.get_game_profile(uid)
        if prof["level"] < info["req_lvl"]:
            return await call.answer(f"🔒 Требуется {info['req_lvl']} LVL!", show_alert=True)
        user_biz = await db.get_user_businesses(uid)
        if user_biz.get(biz_key, {}).get("count", 0) >= 1:
            biz_lvl = await db.get_business_level(uid, biz_key)
            buff_mult = await get_user_buff_multiplier(uid, "biz_mult")
            text, kb = _format_single_biz_card(uid, uname, biz_key, user_biz[biz_key], biz_lvl, buff_mult, page=page, owner_id=uid)
            try:
                await call.message.edit_text(text, reply_markup=kb)
            except Exception:
                pass
            return await call.answer(f"⚠️ Вы уже владеете «{info['name']}»! Открыта карточка.", show_alert=True)

        buy_p, _ = get_market_price(biz_key, is_sell=False)
        bal = await db.get_coins(uid)
        if bal < buy_p:
            return await call.answer(f"Недостаточно монет! Нужно {buy_p:,} 🪙".replace(",", " "), show_alert=True)

        await db.add_coins(uid, -buy_p, "biz_buy", biz_key)
        await db.change_user_business(uid, biz_key, 1)
        try:
            import core_backup
            core_backup.schedule_quick_backup(call.bot)
        except Exception:
            pass
        await call.answer(f"🎉 Куплено: {info['name']}!", show_alert=True)
        user_biz = await db.get_user_businesses(uid)
        user_levels = await db.get_user_business_levels(uid)
        text, kb = _render_biz_menu(uid, user_biz, prof, page=page, user_biz_levels=user_levels, user_name=uname, owner_id=uid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
        return

    return await call.answer()


# ═══════════════ БИЗНЕС-АУКЦИОНЫ В ЧАТЕ ═══════════════
class ChatAuction:
    def __init__(self, chat_id: int, biz_key: str, start_bid: int, duration_sec: int = 900, tier_name: str = "Обычный"):
        self.chat_id = chat_id
        self.biz_key = biz_key
        self.start_bid = start_bid
        self.current_bid = start_bid
        self.tier_name = tier_name
        self.has_bids = False
        self.highest_bidder_id: int | None = None
        self.highest_bidder_name: str | None = None
        self.end_ts = int(time.time()) + duration_sec
        self.msg_id: int | None = None
        self.thread_id: int | None = None
        self.task: asyncio.Task | None = None


_active_auctions: dict[int, ChatAuction] = {}
_auction_votes: dict[int, dict[int, str]] = {}


def _render_auction_card(auc: ChatAuction) -> tuple[str, InlineKeyboardMarkup]:
    info = BUSINESS_TYPES.get(auc.biz_key, {})
    name = info.get("name", auc.biz_key)
    emoji = info.get("emoji", "🏢")
    base = info.get("base_price", 0)
    income = info.get("income_per_min", 0)

    now = int(time.time())
    left_sec = max(0, auc.end_ts - now)
    mins = left_sec // 60
    secs = left_sec % 60
    time_str = f"{mins} мин. {secs:02d} сек." if mins > 0 else f"{secs} сек."

    if auc.has_bids and auc.highest_bidder_id:
        leader_str = f"👑 {mention_id(auc.highest_bidder_id, auc.highest_bidder_name or 'Игрок')} (<b>{c(auc.current_bid)}</b>)"
    else:
        leader_str = "<i>Пока нет ставок (стартовая цена)</i>"

    step1 = max(100, int(auc.current_bid * 0.05))
    step2 = max(500, int(auc.current_bid * 0.15))
    step3 = max(1000, int(auc.current_bid * 0.35))

    text = (
        f"🏛 ══ 🔨 ══ 🏢 <b>ГОСУДАРСТВЕННЫЙ БИЗНЕС-АУКЦИОН</b> 🏢 ══ 🔨 ══ 🏛\n\n"
        f"📦 <b>Выставленный лот:</b> {emoji} <b>{name}</b> ({auc.tier_name})\n"
        f"🏷 <b>Рыночная цена:</b> <b>{c(base)}</b>\n"
        f"💵 <b>Пассивный доход:</b> <code>+{income:,} 🌑/мин</code>\n\n"
        f"💰 <b>Текущая ставка:</b> <b>{c(auc.current_bid)}</b>\n"
        f"👤 <b>Лидер аукциона:</b> {leader_str}\n"
        f"⏳ <b>До завершения торгов:</b> <b>{time_str}</b>\n\n"
        f"⚠️ <b>Антимонопольное правило:</b> <i>у одного игрока может быть максимум 1 бизнес каждой фирмы!</i>\n"
        f"┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
        f"💡 <i>Перебить ставку:</i> напишите <code>ставка [сумма]</code>\n"
        f"<i>(например, <code>ставка {auc.current_bid + step1}</code>) или нажмите кнопки ниже:</i>"
    )

    rows = [
        [
            InlineKeyboardButton(text=f"➕ {step1:,} 🌑", callback_data=f"auc_bid:{auc.chat_id}:{step1}"),
            InlineKeyboardButton(text=f"➕ {step2:,} 🌑", callback_data=f"auc_bid:{auc.chat_id}:{step2}"),
            InlineKeyboardButton(text=f"➕ {step3:,} 🌑", callback_data=f"auc_bid:{auc.chat_id}:{step3}"),
        ],
        [
            InlineKeyboardButton(text="🔄 Обновить статус", callback_data=f"auc_refresh:{auc.chat_id}"),
        ]
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def _auction_timer_task(bot: Bot, chat_id: int):
    while True:
        await asyncio.sleep(5)
        auc = _active_auctions.get(chat_id)
        if not auc:
            break
        now = int(time.time())
        if now >= auc.end_ts:
            _active_auctions.pop(chat_id, None)
            info = BUSINESS_TYPES.get(auc.biz_key, {})
            name = info.get("name", auc.biz_key)
            emoji = info.get("emoji", "🏢")

            if auc.has_bids and auc.highest_bidder_id:
                await db.change_user_business(auc.highest_bidder_id, auc.biz_key, 1)
                win_text = (
                    f"🔨 💥 <b>АУКЦИОН ЗАВЕРШЁН! ПРОДАНО!</b> 💥 🔨\n\n"
                    f"👑 <b>Победитель:</b> {mention_id(auc.highest_bidder_id, auc.highest_bidder_name or 'Игрок')}\n"
                    f"🏆 <b>Выигранный лот:</b> {emoji} <b>{name}</b> за <b>{c(auc.current_bid)}</b>!\n\n"
                    f"🎉 Предприятие перешло в вашу собственность! Прибыль начисляется каждую минуту (<code>бизнесы</code>)."
                )
            else:
                win_text = (
                    f"⌛️ <b>Аукцион завершён!</b>\n\n"
                    f"📦 Лот {emoji} <b>{name}</b> снят с торгов, так как никто не сделал начальную ставку <b>{c(auc.start_bid)}</b>."
                )

            try:
                await bot.send_message(chat_id, win_text, message_thread_id=auc.thread_id)
            except Exception:
                pass
            break


async def _select_auction_business(chat_id: int) -> tuple[str, str]:
    """Анализирует экономическое состояние игроков беседы и выбирает подходящее предприятие."""
    max_bal = 0
    max_lvl = 1
    try:
        rows = await db.fetchall(
            """
            SELECT u.balance, u.grams, COALESCE(gp.level, 1) as lvl
            FROM chat_stats cs
            JOIN users u ON cs.user_id = u.user_id
            LEFT JOIN game_profiles gp ON cs.user_id = gp.user_id
            WHERE cs.chat_id = ?
            ORDER BY cs.messages DESC
            LIMIT 25
            """,
            (chat_id,)
        )
        if rows:
            bals = [max(r["balance"] or 0, r["grams"] or 0) for r in rows]
            lvls = [r["lvl"] or 1 for r in rows]
            max_bal = max(bals) if bals else 0
            max_lvl = max(lvls) if lvls else 1
    except Exception:
        pass

    # Голосование беседы (если участники голосовали через «аукцион голос»)
    votes = _auction_votes.get(chat_id, {})
    user_voted_tier = None
    if votes:
        c_cnt = sum(1 for t in votes.values() if t == "cheap")
        m_cnt = sum(1 for t in votes.values() if t == "mythic")
        l_cnt = sum(1 for t in votes.values() if t == "legendary")
        best = max(c_cnt, m_cnt, l_cnt)
        candidates = []
        if c_cnt == best: candidates.append("cheap")
        if m_cnt == best: candidates.append("mythic")
        if l_cnt == best: candidates.append("legendary")
        if candidates:
            user_voted_tier = random.choice(candidates)

    if user_voted_tier:
        allowed = [k for k in BUSINESS_TYPES.keys() if get_business_tier(k) == user_voted_tier]
    else:
        # Экономический анализ капитала беседы:
        # 1. Если у игроков мало денег (до 350к монет и начальный уровень) —
        #    падают доступные бизнесы 1-6 уровня (ферма, дом, завод, тц, шахта, электростанция)
        if max_bal < 350_000 and max_lvl <= 6:
            allowed = [k for k, v in BUSINESS_TYPES.items() if 1 <= v.get("id", 1) <= 6]
        elif max_bal < 3_000_000 and max_lvl <= 10:
            # 2. Средний капитал — бизнесы 3-10 уровня
            allowed = [k for k, v in BUSINESS_TYPES.items() if 3 <= v.get("id", 1) <= 10]
        elif max_bal < 25_000_000:
            # 3. Высокий капитал — бизнесы 6-18 уровня
            allowed = [k for k, v in BUSINESS_TYPES.items() if 6 <= v.get("id", 1) <= 18]
        else:
            # 4. Олигархи беседы — предприятия от 7 уровня и выше (вплоть до 30)
            allowed = [k for k, v in BUSINESS_TYPES.items() if v.get("id", 1) >= 7]

    if not allowed:
        allowed = list(BUSINESS_TYPES.keys())

    chosen_key = random.choice(allowed)
    chosen_tier = get_business_tier(chosen_key)
    return chosen_key, chosen_tier


async def start_chat_auction(bot: Bot, chat_id: int, biz_key: str | None = None, thread_id: int | None = None) -> bool:
    if not await casino_enabled(chat_id):
        return False
    if chat_id in _active_auctions:
        return False

    chosen_tier = None
    if not biz_key or biz_key not in BUSINESS_TYPES:
        biz_key, chosen_tier = await _select_auction_business(chat_id)
    else:
        chosen_tier = get_business_tier(biz_key)

    # сбрасываем голоса после старта
    _auction_votes.pop(chat_id, None)

    info = BUSINESS_TYPES[biz_key]
    tier_label = TIER_TITLES.get(chosen_tier, "Обычный")
    start_bid = max(100, int(info["base_price"] * 0.40))

    if thread_id is None:
        t_val = await get_gram_topic(chat_id)
        try:
            thread_id = int(t_val) if t_val and int(t_val) > 1 else None
        except Exception:
            thread_id = None
    elif isinstance(thread_id, int) and thread_id <= 1:
        thread_id = None

    # Длительность аукциона: ровно 15 минут (900 секунд)
    auc = ChatAuction(chat_id=chat_id, biz_key=biz_key, start_bid=start_bid, duration_sec=900, tier_name=tier_label)
    auc.thread_id = thread_id
    _active_auctions[chat_id] = auc

    text, kb = _render_auction_card(auc)
    try:
        msg = await bot.send_message(chat_id, text, reply_markup=kb, message_thread_id=thread_id)
        auc.msg_id = msg.message_id
    except Exception:
        _active_auctions.pop(chat_id, None)
        return False

    auc.task = asyncio.create_task(_auction_timer_task(bot, chat_id))
    return True


async def place_auction_bid(bot: Bot, chat_id: int, user_id: int, user_name: str, bid_amount: int) -> tuple[bool, str]:
    if not await casino_enabled(chat_id):
        return False, "Казино и азартные игры отключены в этом чате."

    auc = _active_auctions.get(chat_id)
    if not auc:
        return False, "В этом чате сейчас нет активного аукциона."

    # Проверка: если у человека уже есть это предприятие — не даём делать ставку!
    user_biz = await db.get_user_businesses(user_id)
    have_count = user_biz.get(auc.biz_key, {}).get("count", 0)
    if have_count > 0:
        info = BUSINESS_TYPES.get(auc.biz_key, {})
        return False, (
            f"❌ <b>Ставка отклонена!</b>\n"
            f"У вас уже есть {info.get('emoji', '🏢')} <b>{info.get('name', 'это предприятие')}</b> ({have_count} шт.)!\n\n"
            f"📜 <i>Антимонопольный закон MOXXI: разрешено иметь только 1 предприятие каждой фирмы. Боритесь за другие лоты!</i>"
        )

    now = int(time.time())
    if now >= auc.end_ts:
        return False, "Время аукциона истекло!"

    min_required = (auc.current_bid + 1) if auc.has_bids else auc.start_bid
    if bid_amount < min_required:
        return False, f"Ставка слишком мала! Минимальная ставка: <b>{c(min_required)}</b>."

    bal = await db.get_coins(user_id)
    if bal < bid_amount:
        return False, f"Недостаточно монет на балансе!\nУ вас: <b>{c(bal)}</b>, а ставка: <b>{c(bid_amount)}</b>."

    prev_bidder = auc.highest_bidder_id
    prev_bid = auc.current_bid

    # Списываем ставку
    await db.add_coins(user_id, -bid_amount, "auction_bid", auc.biz_key)

    # Если был предыдущий лидер и это другой игрок — возвращаем ему монеты
    if auc.has_bids and prev_bidder:
        await db.add_coins(prev_bidder, prev_bid, "auction_refund", auc.biz_key)

    auc.current_bid = bid_amount
    auc.has_bids = True
    auc.highest_bidder_id = user_id
    auc.highest_bidder_name = user_name

    # Анти-снайп продление (+60 секунд если < 60 сек)
    if auc.end_ts - now < 60:
        auc.end_ts = now + 60

    # Обновляем карточку
    if auc.msg_id:
        text, kb = _render_auction_card(auc)
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=auc.msg_id, reply_markup=kb)
        except Exception:
            pass

    return True, f"✅ Ваша ставка <b>{c(bid_amount)}</b> принята! Вы новый лидер аукциона!"


async def auction_schedule_worker(bot: Bot):
    """Фоновый воркер: периодически проводит бизнес-аукционы в активных чатах."""
    while True:
        try:
            await asyncio.sleep(60)
            now = int(time.time())
            chats = await db.fetchall("SELECT chat_id FROM chats WHERE silent=0")
            for c_row in chats:
                cid = c_row["chat_id"]
                if not await casino_enabled(cid):
                    continue
                if cid in _active_auctions:
                    continue

                int_hours_str = await db.get_setting(cid, "auction_interval", "4")
                if int_hours_str in ("0", "выкл", "off", "disable"):
                    continue
                try:
                    int_hours = max(1, int(int_hours_str))
                except Exception:
                    int_hours = 4

                interval_sec = int_hours * 3600
                last_auc_str = await db.get_setting(cid, "last_auction_ts", "0")
                try:
                    last_auc = int(last_auc_str)
                except Exception:
                    last_auc = 0

                if (now - last_auc) >= interval_sec:
                    await db.set_setting(cid, "last_auction_ts", str(now))
                    await start_chat_auction(bot, cid)
        except Exception:
            pass


@router.message(Cmd("бизнес аукцион", "аукцион бизнесов", "бизнесаукцион", "аукцион", section=S,
                    usage="аукцион [старт/стоп/интервал]", desc="Бизнес-аукцион предприятий в чате"))
async def cmd_business_auction(message: Message, bot: Bot, args: str = "", **kw):
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}

    if not in_group:
        return await message.reply("🏛 Бизнес-аукционы проводятся в беседах между игроками!")

    if not await topic_ok(message):
        return

    parts = (args or "").strip().split()
    sub = parts[0].lower() if parts else ""

    from core_ranks import effective_rank
    have_rank = await effective_rank(message, bot)

    if sub in ("старт", "start", "запуск", "начать"):
        if have_rank < 3:
            return await message.reply("🔒 Запуск аукциона вручную доступен администраторам (3+ ранг).")
        if message.chat.id in _active_auctions:
            return await message.reply("⚠️ В чате уже идёт активный аукцион!")

        target_biz = parts[1].lower() if len(parts) > 1 else None
        biz_key, _ = find_business_by_alias(target_biz) if target_biz else (None, None)
        ok = await start_chat_auction(bot, message.chat.id, biz_key, thread_id=_tid(message))
        if not ok:
            return await message.reply("Не удалось запустить аукцион (проверьте тему или настройки казино).")
        return

    elif sub in ("стоп", "stop", "отмена", "cancel"):
        if have_rank < 3:
            return await message.reply("🔒 Отмена аукциона доступна администраторам (3+ ранг).")
        auc = _active_auctions.pop(message.chat.id, None)
        if not auc:
            return await message.reply("Сейчас нет активного аукциона.")
        if auc.task:
            auc.task.cancel()
        if auc.has_bids and auc.highest_bidder_id:
            await db.add_coins(auc.highest_bidder_id, auc.current_bid, "auction_cancel_refund", auc.biz_key)
        return await message.reply(f"🛑 <b>Аукцион отменён администратором.</b>\nСтавки возвращены игрокам.")

    elif sub in ("интервал", "время", "период"):
        if have_rank < 3:
            return await message.reply("🔒 Настройка интервала доступна администраторам (3+ ранг).")
        val = parts[1].lower() if len(parts) > 1 else ""
        if val in ("выкл", "off", "0", "disable"):
            await db.set_setting(message.chat.id, "auction_interval", "0")
            return await message.reply("🛑 Автоматические аукционы в чате отключены. Запуск только вручную: <code>аукцион старт</code>")
        elif val.isdigit():
            h = max(1, min(24, int(val)))
            await db.set_setting(message.chat.id, "auction_interval", str(h))
            return await message.reply(f"✅ Интервал авто-аукционов установлен: <b>каждые {h} ч.</b>")
        else:
            cur = await db.get_setting(message.chat.id, "auction_interval", "4")
            return await message.reply(
                f"⚙️ Текущий интервал авто-аукционов: <b>{cur} ч.</b>\n"
                f"Изменить: <code>аукцион интервал 4</code> (каждые 4 часа) или <code>аукцион интервал выкл</code>"
            )

    auc = _active_auctions.get(message.chat.id)
    if auc:
        text, kb = _render_auction_card(auc)
        return await message.reply(text, reply_markup=kb)
    else:
        cur_int = await db.get_setting(message.chat.id, "auction_interval", "4")
        int_desc = f"каждые {cur_int} ч." if cur_int != "0" else "отключен (запуск вручную)"
        return await message.reply(
            f"🏛 <b>БИЗНЕС-АУКЦИОН ЧАТА</b> 🔨\n\n"
            f"Сейчас на торгах нет активного лота.\n"
            f"⏰ Автоматический запуск: <b>{int_desc}</b>\n\n"
            f"💡 <i>Администраторы могут запустить аукцион вручную:</i>\n"
            f"• <code>аукцион старт</code> — случайное предприятие\n"
            f"• <code>аукцион старт шахта</code> — выставить конкретный лот\n"
            f"• <code>аукцион интервал [часы/выкл]</code> — настройка периода\n\n"
            f"💰 <i>Делать ставки:</i> <code>ставка [сумма]</code> во время торгов!"
        )


@router.message(Cmd("ставка", "бид", "перебить", section=S,
                    usage="ставка [сумма]", desc="Сделать ставку на бизнес-аукционе"))
async def cmd_auction_bid(message: Message, bot: Bot, args: str = "", **kw):
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}

    if not in_group:
        return await message.reply("Ставки на аукционе принимаются только в группе!")

    if not await topic_ok(message):
        return

    auc = _active_auctions.get(message.chat.id)
    if not auc:
        if had_prefix:
            return await message.reply("В чате сейчас нет активного аукциона. Запуск: <code>аукцион старт</code>")
        return

    raw = (args or "").strip()
    if not raw:
        return await message.reply(f"Укажите сумму ставки: <code>ставка {auc.current_bid + 5000}</code>")

    bal = await db.get_coins(message.from_user.id)
    amount = parse_amount(raw, bal, 1)
    if not amount or amount <= 0:
        return await message.reply(f"Укажите корректную сумму ставки: <code>ставка {auc.current_bid + 5000}</code>")

    uname = message.from_user.first_name or f"Игрок {message.from_user.id}"
    ok, err_msg = await place_auction_bid(bot, message.chat.id, message.from_user.id, uname, amount)
    await message.reply(err_msg)


@router.callback_query(F.data.startswith("auc_bid:"))
async def cb_auction_bid(call: CallbackQuery, bot: Bot):
    parts = call.data.split(":")
    cid = int(parts[1])
    add_amt = int(parts[2])

    auc = _active_auctions.get(cid)
    if not auc:
        return await call.answer("Аукцион уже завершён!", show_alert=True)

    uname = call.from_user.first_name or f"Игрок {call.from_user.id}"
    new_bid = (auc.current_bid + add_amt) if auc.has_bids else max(auc.start_bid, auc.current_bid + add_amt)

    ok, msg = await place_auction_bid(bot, cid, call.from_user.id, uname, new_bid)
    await call.answer(msg.replace("<b>", "").replace("</b>", "").replace("✅ ", "").replace("❌ ", ""), show_alert=not ok)


@router.callback_query(F.data.startswith("auc_refresh:"))
async def cb_auction_refresh(call: CallbackQuery):
    cid = int(call.data.split(":")[1])
    auc = _active_auctions.get(cid)
    if not auc:
        return await call.answer("Аукцион завершён!", show_alert=True)

    text, kb = _render_auction_card(auc)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await call.answer("Статус обновлён")


def _render_auction_vote_kb(cid: int) -> InlineKeyboardMarkup:
    votes = _auction_votes.get(cid, {})
    c_cnt = sum(1 for t in votes.values() if t == "cheap")
    m_cnt = sum(1 for t in votes.values() if t == "mythic")
    l_cnt = sum(1 for t in votes.values() if t == "legendary")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🟢 Доступные (1-6) [{c_cnt}]", callback_data=f"auc_vote:{cid}:cheap")],
        [InlineKeyboardButton(text=f"🟣 Мифические (7-14) [{m_cnt}]", callback_data=f"auc_vote:{cid}:mythic")],
        [InlineKeyboardButton(text=f"🟡 Легендарные (15-20) [{l_cnt}]", callback_data=f"auc_vote:{cid}:legendary")],
        [InlineKeyboardButton(text="🔄 Обновить голоса", callback_data=f"auc_vote_rf:{cid}")]
    ])


def _render_auction_voting_view(cid: int) -> tuple[str, InlineKeyboardMarkup]:
    votes = _auction_votes.get(cid, {})
    c_cnt = sum(1 for t in votes.values() if t == "cheap")
    m_cnt = sum(1 for t in votes.values() if t == "mythic")
    l_cnt = sum(1 for t in votes.values() if t == "legendary")
    total = len(votes)
    text = (
        "🗳 <b>ГОЛОСОВАНИЕ: КАТЕГОРИЯ СЛЕДУЮЩЕГО АУКЦИОНА</b>\n\n"
        "Выберите, бизнесы какой категории должны выставиться на следующий аукцион:\n\n"
        f"🟢 <b>Доступные (1-6 уровень):</b> {c_cnt} голосов\n"
        f"🟣 <b>Мифические (7-14 уровень):</b> {m_cnt} голосов\n"
        f"🟡 <b>Легендарные (15-20 уровень):</b> {l_cnt} голосов\n\n"
        f"👥 Всего проголосовало: <b>{total}</b> чел.\n"
        "💡 <i>Нажмите кнопку ниже или напишите:</i> <code>аукцион голос [1|2|3]</code>"
    )
    return text, _render_auction_vote_kb(cid)


@router.callback_query(F.data.startswith("auc_vote:"))
async def cb_auction_vote(call: CallbackQuery):
    parts = call.data.split(":")
    cid = int(parts[1])
    tier = parts[2]
    uid = call.from_user.id
    if tier not in ("cheap", "mythic", "legendary"):
        return await call.answer("Неверная категория", show_alert=True)

    if cid not in _auction_votes:
        _auction_votes[cid] = {}
    _auction_votes[cid][uid] = tier

    tier_title = TIER_TITLES.get(tier, tier)
    await call.answer(f"✅ Ваш голос принят: {tier_title}!", show_alert=True)

    text_body = getattr(call.message, "text", "") or ""
    if "ГОЛОСОВАНИЕ: КАТЕГОРИЯ" in text_body:
        text, kb = _render_auction_voting_view(cid)
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
    else:
        vote_kb = _render_auction_vote_kb(cid)
        try:
            await call.message.edit_reply_markup(reply_markup=vote_kb)
        except Exception:
            pass


@router.callback_query(F.data.startswith("auc_vote_rf:"))
async def cb_auction_vote_refresh(call: CallbackQuery):
    cid = int(call.data.split(":")[1])
    text, kb = _render_auction_voting_view(cid)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await call.answer("Результаты голосования обновлены!")


@router.message(Cmd("аукцион голос", "голос аукцион", "аук голос", "голос аукциона",
                    "аукцион голосование", "голосование аукцион", "выбор аукциона",
                    "аукцион кнопки", "аукцион категории",
                    section=S, usage="аукцион голос [дешёвый/мифический/легендарный]",
                    desc="Голосовать за категорию бизнеса на следующем аукционе"))
async def cmd_auction_vote_message(message: Message, bot: Bot, args: str = "", **kw):
    raw = (args or "").strip().lower()
    cid = message.chat.id
    uid = message.from_user.id

    tier = None
    if any(w in raw for w in ("деш", "дешев", "дешевый", "cheap", "1")):
        tier = "cheap"
    elif any(w in raw for w in ("миф", "мифич", "мифический", "mythic", "2")):
        tier = "mythic"
    elif any(w in raw for w in ("лег", "легенд", "легендарный", "legendary", "3")):
        tier = "legendary"

    if tier:
        if cid not in _auction_votes:
            _auction_votes[cid] = {}
        _auction_votes[cid][uid] = tier

    text, kb = _render_auction_voting_view(cid)
    if tier:
        tier_title = TIER_TITLES.get(tier, tier)
        await message.reply(
            f"✅ Ваш голос учтён: <b>{tier_title}</b>!\n\n" + text,
            reply_markup=kb
        )
    else:
        await message.reply(text, reply_markup=kb)


# ═══════════════ СПИСОК ИГР ═══════════════
GAMES_TEXT = f"""🎮 <b>АРСЕНАЛ ИГР И РАЗВЛЕЧЕНИЙ MOXXI 🌑</b>

🏰 <b>БАШНЯ / ЛЕСЕНКА</b> — <code>башня 1000</code> / <code>лесенка 1к</code>
   Пройди 5 этажей цитадели и забери супер-куш · множитель до x7.0

📦 <b>СУНДУКИ ФОРТУНЫ</b> — <code>сундуки 1000</code> / <code>сундук 1к</code>
   4 древних сундука удачи с бриллиантовым призом · до x3.5

🃏 <b>ХАЙ-ЛОУ (БОЛЬШЕ/МЕНЬШЕ)</b> — <code>хайлоу 1000</code> / <code>карты 1к</code>
   Угадывай карты колоды подряд · серия побед до x10.0

🎯 <b>СТРЕЛЬКОВЫЙ ТИР</b> — <code>тир 1000</code> / <code>снайпер 1к</code>
   Выстрел по 5 мишеням: яблочко и пороховая бочка · до x5.0

🔐 <b>ВЗЛОМ СЕЙФА</b> — <code>сейф 1000</code>
   Подбери секретный код из 6 цифр · куш x5.0

🍾 <b>БУТЫЛОЧКА ДЛЯ БЕСЕД</b> — <code>бутылочка</code>
   Вращение бутылочки в чате: пара участников и весёлое задание

🥤 <b>НАПЁРСТКИ</b> — <code>наперстки 1000</code> / <code>стаканчики 1к</code>
   Угадай, под каким из 3 стаканчиков шарик · x2.80

🪨✂️📄 <b>КНБ</b> — <code>кнб 1000</code> / <code>кнб @юзер 1к</code>
   Камень, Ножницы, Бумага: соло против Мокси или PvP дуэль

❌⭕️ <b>КРЕСТИКИ-НОЛИКИ</b> — <code>кн @юзер 1000</code>
   Дуэль на выбор стороны, 3 арены (3x3, 6x6, 15x15) и рулетка ИИ

🔫 <b>РУССКАЯ РУЛЕТКА</b> — <code>русская рулетка @юзер 1000</code>
   Револьвер на 6 камор, 1 боевой патрон, игра на выбывание

🤠 <b>КОВБОЙ (ДУЭЛЬ НА РЕАКЦИЮ)</b> — <code>ковбой @юзер 1000</code>
   Выстрел по сигналу «ОГОНЬ» · фальстарт = поражение

🎲 <b>КОСТИ PVP</b> — <code>кости дуэль @юзер 1000</code>
   Бросок нативных кубиков Telegram с соперником

🧠 <b>КВИЗ / ВИКТОРИНА</b> — <code>квиз</code>
   Интеллектуальный вопрос с 4 вариантами и наградой

🎰 <b>СЛОТЫ / КАЗИНО</b> — <code>казик 1000</code> / <code>слоты 1к</code>
   Крути барабан · множитель до x10

💣 <b>МИНЫ</b> — <code>мины 1000</code>
   Открывай клетки, избегай бомб · множитель до x24

💥 <b>КРАШ</b> — <code>краш 1000</code>
   Ракета набирает высоту — успей забрать куш · до x50

🃏 <b>БЛЭКДЖЕК / 21 ОЧКО</b> — <code>бд 1000</code> / <code>21 1к</code>
   Карточная игра против дилера Мокси · x2.5

🏇 <b>СКАЧКИ / ИППОДРОМ</b> — <code>скачки 1 1000</code> / <code>ипподром</code>
   Заезд 5 скакунов · коэффициенты до x15

🎡 <b>КОЛЕСО ФОРТУНЫ</b> — <code>колесо 1000</code>
   Барабан удачи · множитель до x10

🎯 <b>ДАРТС</b> — <code>дартс 1000</code> · 🎳 <b>БОУЛИНГ</b> — <code>боулинг 1000</code> (Страйк = x3.0)
⚽ <b>ПЕНАЛЬТИ</b> — <code>пенальти 1000</code> (x1.95) · 🏀 <b>БАСКЕТБОЛ</b> — <code>баскетбол 1000</code>

🚀 <i>За каждую игру вы получаете монеты, опыт XP и прокачиваете игровой уровень!</i>"""


@router.message(Cmd("игры", "список игр", "games", "казик инфо", section=S, usage="игры",
                    desc="Список всех игр на монеты"))
async def cmd_games(message: Message, args: str = "", **kw):
    if not await topic_ok(message):
        return
    had_prefix = kw.get("had_prefix", False)
    if not had_prefix and message.chat.type in {"group", "supergroup"} and (args or "").strip():
        return
    from h_webapp import _get_webapp_kb
    is_grp = getattr(message.chat, "type", "") in {"group", "supergroup"}
    await message.reply(GAMES_TEXT, reply_markup=_get_webapp_kb(is_group=is_grp))


# ═══════════════ МИНИ-ИГРЫ НА КОМЕТЫ ═══════════════

# 1. Орёл и Решка
@router.message(Cmd("орёл", "орел", "решка", "монетка", section=S,
                    usage="орёл {ставка}", desc="Орёл или решка (x2)"))
async def cmd_coin(message: Message, args: str = "", **kw):
    bet = await take_bet(message, args, **kw)
    if bet is None:
        return
    uid = message.from_user.id
    side = "орёл" if "ор" in (message.text or "").lower() else "решка"
    await db.add_comets(uid, -bet, "gram_bet_coin")
    flip = random.choice(["орёл", "решка"])
    is_win = flip == side
    lvl, lvl_up = await db.add_game_xp(uid, 1, is_win=is_win)
    lvl_note = f"\n🚀 <i>Игровой уровень повышен до <b>{lvl} LVL</b>!</i>" if lvl_up else ""
    kb = make_game_replay_kb("coin", bet, uid, side)
    if is_win:
        win = bet * 2
        bal = await db.add_comets(uid, win, "gram_win_coin")
        await message.reply(
            f"🪙 Выпал <b>{flip}</b>!\n\n"
            f"🎉 <b>ПОБЕДА! +{c(bet)}</b>\n"
            f"Баланс: <b>{c(bal)}</b>{lvl_note}", reply_markup=kb)
    else:
        bal = await db.get_comets(uid)
        await message.reply(
            f"🪙 Выпал <b>{flip}</b>\n\n"
            f"💔 Проигрыш −{c(bet)}\n"
            f"Баланс: <b>{c(bal)}</b>{lvl_note}", reply_markup=kb)


# 2. Мины
_mines: dict[str, dict] = {}
MINE_MULT = [1.1, 1.25, 1.5, 1.9, 2.5, 3.4, 4.8, 7.0, 11.0, 18.0, 32.0, 65.0]


def _mines_kb(key: str, state: dict, over: bool = False) -> InlineKeyboardMarkup:
    rows = []
    for r in range(4):
        row = []
        for col in range(4):
            idx = r * 4 + col
            if idx in state["opened"]:
                row.append(InlineKeyboardButton(text="💎", callback_data="h:noop"))
            elif over and idx in state["bombs"]:
                row.append(InlineKeyboardButton(text="💣", callback_data="h:noop"))
            elif over:
                row.append(InlineKeyboardButton(text="▫️", callback_data="h:noop"))
            else:
                row.append(InlineKeyboardButton(text="⬛", callback_data=f"mine:{key}:{idx}"))
        rows.append(row)
    if not over and state["opened"]:
        mult = MINE_MULT[min(len(state["opened"]) - 1, len(MINE_MULT) - 1)]
        cash = int(state["bet"] * mult)
        rows.append([InlineKeyboardButton(
            text=f"💰 Забрать {c(cash)} (x{mult})", callback_data=f"mine:{key}:cash")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Cmd("мины", "mines", section=S, usage="мины {ставка}",
                    desc="Поле 4x4, 3 мины · до x24"))
async def cmd_mines(message: Message, args: str = "", **kw):
    bet = await take_bet(message, args, **kw)
    if bet is None:
        return
    uid = message.from_user.id
    lock_game(uid, "mines", message.chat.id)
    await db.add_comets(uid, -bet, "gram_bet_mines")
    bombs = set(random.sample(range(16), 3))
    key = f"{message.chat.id}:{uid}:{int(time.time()*1000)}"
    st = {"bet": bet, "uid": uid, "bombs": bombs, "opened": set()}
    _mines[key] = st
    await message.reply(
        f"💣 <b>МИНЫ (3 мины на поле)</b>\n"
        f"Ставка: <b>{c(bet)}</b>\n\n"
        f"Открывайте клетки! 💎 увеличивает множитель.",
        reply_markup=_mines_kb(key, st))


@router.callback_query(F.data.startswith("mine:"))
async def cb_mine(call: CallbackQuery):
    parts = call.data.split(":")
    key = f"{parts[1]}:{parts[2]}:{parts[3]}"
    st = _mines.get(key)
    if not st:
        return await call.answer("Игра устарела.")
    if call.from_user.id != st["uid"]:
        return await call.answer("Это не ваша игра!", show_alert=True)

    action = parts[4]
    if action == "cash":
        _mines.pop(key, None)
        unlock_game(st["uid"])
        mult = MINE_MULT[min(len(st["opened"]) - 1, len(MINE_MULT) - 1)]
        win = int(st["bet"] * mult)
        bal = await db.add_comets(st["uid"], win, "gram_win_mines")
        lvl, lvl_up = await db.add_game_xp(st["uid"], 1, is_win=True)
        lvl_note = f"\n🚀 <i>Игровой уровень: <b>{lvl} LVL</b>!</i>" if lvl_up else ""
        await call.message.edit_text(
            f"💰 <b>ВЫИГРЫШ ЗАБРАН!</b> x{mult}\n\n"
            f"Начислено: <b>+{c(win - st['bet'])}</b>\n"
            f"Баланс: <b>{c(bal)}</b>{lvl_note}",
            reply_markup=_mines_kb(key, st, over=True))
        return await call.answer("Победа!")

    idx = int(action)
    if idx in st["opened"]:
        return await call.answer()

    if idx in st["bombs"]:
        _mines.pop(key, None)
        unlock_game(st["uid"])
        bal = await db.get_comets(st["uid"])
        await db.add_game_xp(st["uid"], 1, is_win=False)
        await call.message.edit_text(
            f"💥 <b>БА-БАХ! Вы наступили на мину.</b>\n\n"
            f"Проигрыш: <b>−{c(st['bet'])}</b>\n"
            f"Баланс: <b>{c(bal)}</b>",
            reply_markup=_mines_kb(key, st, over=True))
        return await call.answer("Взрыв!", show_alert=True)

    st["opened"].add(idx)
    if len(st["opened"]) >= 13:
        _mines.pop(key, None)
        unlock_game(st["uid"])
        mult = MINE_MULT[-1]
        win = int(st["bet"] * mult)
        bal = await db.add_comets(st["uid"], win, "gram_win_mines")
        lvl, lvl_up = await db.add_game_xp(st["uid"], 2, is_win=True)
        lvl_note = f"\n🚀 <i>Игровой уровень: <b>{lvl} LVL</b>!</i>" if lvl_up else ""
        await call.message.edit_text(
            f"🏆 <b>ПОЛЕ ПОЛНОСТЬЮ ОЧИЩЕНО!</b> x{mult}\n\n"
            f"Выигрыш: <b>+{c(win - st['bet'])}</b>\nБаланс: <b>{c(bal)}</b>{lvl_note}",
            reply_markup=_mines_kb(key, st, over=True))
        return await call.answer("Идеально!")

    mult = MINE_MULT[min(len(st["opened"]) - 1, len(MINE_MULT) - 1)]
    await call.message.edit_text(
        f"💣 <b>МИНЫ</b>\nСтавка: <b>{c(st['bet'])}</b> · "
        f"Открыто: <b>{len(st['opened'])}</b> · Множитель: <b>x{mult}</b>",
        reply_markup=_mines_kb(key, st))
    await call.answer(f"💎 x{mult}")


# 3. Дартс на кометы
@router.message(Cmd("дартс кометы", "дартс", "darts", section=S, usage="дартс {ставка}",
                    desc="🎯 Бросок в мишень · до x3"))
async def cmd_darts(message: Message, args: str = "", **kw):
    bet = await take_bet(message, args, **kw)
    if bet is None:
        return
    uid = message.from_user.id
    lock_game(uid, "darts", message.chat.id)
    try:
        await db.add_comets(uid, -bet, "gram_bet_darts")
        m = await message.answer_dice(emoji="🎯")
        await asyncio.sleep(3.5)
        v = m.dice.value
        mult = {6: 3.0, 5: 2.0, 4: 1.5, 3: 1.0}.get(v, 0)
        names = {6: "🎯 В яблочко!", 5: "Почти центр", 4: "Хорошо",
                 3: "Задел мишень", 2: "Край", 1: "Мимо"}
        is_win = mult > 1.0
        lvl, lvl_up = await db.add_game_xp(uid, 1, is_win=is_win)
        lvl_note = f"\n🚀 <i>Игровой уровень: <b>{lvl} LVL</b>!</i>" if lvl_up else ""
        if mult:
            win = int(bet * mult)
            bal = await db.add_comets(uid, win, "gram_win_darts")
            diff = win - bet
            res = (f"🎉 <b>+{c(diff)}</b>" if diff > 0 else "🔸 Ставка возвращена")
            await message.reply(f"🎯 {names[v]} (x{mult})\n\n{res}\nБаланс: <b>{c(bal)}</b>{lvl_note}")
        else:
            bal = await db.get_comets(uid)
            await message.reply(f"🎯 {names.get(v, 'Мимо')}\n\n"
                                f"💔 Проигрыш −{c(bet)}\nБаланс: <b>{c(bal)}</b>{lvl_note}")
    finally:
        unlock_game(uid)


# 4. Краш
_crash: dict[str, dict] = {}


@router.message(Cmd("краш", "crash", section=S, usage="краш {ставка}",
                    desc="💥 Множитель растёт — успей забрать"))
async def cmd_crash(message: Message, args: str = "", **kw):
    uid = message.from_user.id
    for k, st in list(_crash.items()):
        if st.get("uid") == uid and not st.get("cashed") and not st.get("over"):
            return await message.reply("⚠️ <b>У вас уже идёт активная игра в Краш!</b>\nНажмите «Забрать» или дождитесь исхода раунда.")

    bet = await take_bet(message, args, **kw)
    if bet is None:
        return
    lock_game(uid, "crash", message.chat.id)
    await db.add_comets(uid, -bet, "gram_bet_crash")

    r = random.random()
    if r < 0.03:
        crash_at = round(random.uniform(10, 50), 2)
    elif r < 0.25:
        crash_at = round(random.uniform(3, 10), 2)
    elif r < 0.65:
        crash_at = round(random.uniform(1.5, 3), 2)
    else:
        crash_at = round(random.uniform(1.0, 1.5), 2)

    key = f"{message.chat.id}:{uid}:{int(time.time()*1000)}"
    _crash[key] = {"bet": bet, "uid": uid, "crash": crash_at,
                   "cashed": False, "over": False}

    msg = await message.reply(
        f"🚀 <b>КРАШ</b> · Ставка: <b>{c(bet)}</b>\n\n"
        f"Множитель: <b>x1.00</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="💰 ЗАБРАТЬ", callback_data=f"cr:{key}:cash")]]))

    mults = [1.1, 1.25, 1.5, 1.8, 2.2, 2.7, 3.5, 4.5, 6.0, 8.0, 12.0, 20.0, 35.0, 50.0]
    cur = 1.0
    try:
        for target in mults:
            await asyncio.sleep(1.2)
            st = _crash.get(key)
            if not st or st["cashed"]:
                return
            if target > crash_at:
                st["over"] = True
                _crash.pop(key, None)
                unlock_game(uid)
                bal = await db.get_comets(uid)
                await db.add_game_xp(uid, 1, is_win=False)
                try:
                    await msg.edit_text(
                        f"💥 <b>КРАШ НА x{crash_at:.2f}!</b>\n\n"
                        f"Вы не успели забрать.\n"
                        f"Проигрыш: <b>−{c(bet)}</b>\nБаланс: <b>{c(bal)}</b>")
                except Exception:
                    pass
                return
            cur = target
            st["cur"] = cur
            try:
                await msg.edit_text(
                    f"🚀 <b>КРАШ</b> · Ставка: <b>{c(bet)}</b>\n\n"
                    f"Множитель: <b>x{cur:.2f}</b>",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text=f"💰 ЗАБРАТЬ x{cur:.2f} (+{c(int(bet*cur)-bet)})",
                            callback_data=f"cr:{key}:cash")]]))
            except Exception:
                pass
    finally:
        st = _crash.get(key)
        if not st or st.get("over") or st.get("cashed"):
            unlock_game(uid)


@router.callback_query(F.data.startswith("cr:"))
async def cb_crash(call: CallbackQuery):
    parts = call.data.split(":")
    key = f"{parts[1]}:{parts[2]}:{parts[3]}"
    st = _crash.get(key)
    if not st or st["cashed"] or st["over"]:
        return await call.answer("Игра завершена.")
    if call.from_user.id != st["uid"]:
        return await call.answer("Это не ваша игра!", show_alert=True)
    st["cashed"] = True
    _crash.pop(key, None)
    unlock_game(st["uid"])
    cur = st.get("cur", 1.1)
    win = int(st["bet"] * cur)
    bal = await db.add_comets(st["uid"], win, "gram_win_crash")
    lvl, lvl_up = await db.add_game_xp(st["uid"], 1, is_win=True)
    lvl_note = f"\n🚀 <i>Игровой уровень: <b>{lvl} LVL</b>!</i>" if lvl_up else ""
    await call.message.edit_text(
        f"🎉 <b>УСПЕЛ ЗАБРАТЬ!</b>\n\n"
        f"Множитель: <b>x{cur:.2f}</b>\n"
        f"Выигрыш: <b>+{c(win - st['bet'])}</b>\n"
        f"Баланс: <b>{c(bal)}</b>{lvl_note}")
    await call.answer(f"Забрано x{cur:.2f}!")


# 5. Колесо фортуны
WHEEL_SECTORS = [
    (0, "0x · Пусто"),
    (0.5, "0.5x · Половина"),
    (1.0, "1x · Возврат"),
    (1.5, "1.5x"),
    (2.0, "2x"),
    (3.0, "3x"),
    (5.0, "5x"),
    (10.0, "🔥 10x ДЖЕКПОТ"),
]


@router.message(Cmd("колесо", "wheel", "фортуна", section=S,
                    usage="колесо {ставка}", desc="Колесо фортуны (до x10)"))
async def cmd_wheel(message: Message, args: str = "", **kw):
    bet = await take_bet(message, args, **kw)
    if bet is None:
        return
    uid = message.from_user.id
    lock_game(uid, "wheel", message.chat.id)
    try:
        await db.add_comets(uid, -bet, "gram_bet_wheel")
        msg = await message.reply("🎡 <i>Крутим барабан…</i>")
        await asyncio.sleep(2.5)

        weights = [30, 25, 20, 12, 7, 4, 1.5, 0.5]
        mult, label = random.choices(WHEEL_SECTORS, weights=weights, k=1)[0]
        is_win = mult > 1.0
        lvl, lvl_up = await db.add_game_xp(uid, 1, is_win=is_win)
        lvl_note = f"\n🚀 <i>Игровой уровень: <b>{lvl} LVL</b>!</i>" if lvl_up else ""
        kb = make_game_replay_kb("wheel", bet, uid)
        if mult > 0:
            win = int(bet * mult)
            bal = await db.add_comets(uid, win, "gram_win_wheel")
            diff = win - bet
            res = (f"🎉 <b>+{c(diff)}</b>" if diff > 0 else (f"🔸 Возврат" if diff == 0 else f"💔 −{c(-diff)}"))
            await msg.edit_text(
                f"🎡 Сектор: <b>{label}</b>\n\n"
                f"{res}\nБаланс: <b>{c(bal)}</b>{lvl_note}", reply_markup=kb)
        else:
            bal = await db.get_comets(uid)
            await msg.edit_text(
                f"🎡 Сектор: <b>{label}</b>\n\n"
                f"💔 Проигрыш −{c(bet)}\nБаланс: <b>{c(bal)}</b>{lvl_note}", reply_markup=kb)
    finally:
        unlock_game(uid)


# 6. Сапёр (Дуэль на двоих)
_sapper_duels: dict[str, dict] = {}


@router.message(Cmd("сапёр", "сапер", "sapper", section=S,
                    usage="сапёр {ставка} (ответом на сообщение)",
                    desc="Дуэль в сапёра на двоих"))
async def cmd_sapper(message: Message, bot: Bot, args: str = "", **kw):
    if not await topic_ok(message):
        return
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}

    if not message.reply_to_message or not message.reply_to_message.from_user:
        if not had_prefix and in_group:
            return
        return await message.reply("Ответьте командой на сообщение соперника!")
    target = message.reply_to_message.from_user
    if target.id == message.from_user.id or target.is_bot:
        if not had_prefix and in_group:
            return
        return await message.reply("Нельзя вызвать себя или бота.")

    bet = await take_bet(message, args, **kw)
    if bet is None:
        return

    bal_t = await db.get_comets(target.id)
    if bal_t < bet:
        if not had_prefix and in_group:
            return
        return await message.reply(f"У соперника недостаточно комет.")

    key = f"{message.chat.id}:{message.from_user.id}:{target.id}"
    _sapper_duels[key] = {
        "u1": message.from_user.id, "n1": message.from_user.first_name,
        "u2": target.id, "n2": target.first_name,
        "bet": bet, "bomb": random.randint(0, 8),
        "turn": message.from_user.id, "opened": set()
    }

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⚔️ ПРИНЯТЬ ДУЭЛЬ", callback_data=f"sap:{key}:accept"),
        InlineKeyboardButton(text="❌ ОТКАЗ", callback_data=f"sap:{key}:decline")]])

    await message.reply(
        f"💣 <b>ДУЭЛЬ В САПЁРА</b>\n\n"
        f"{mention(message.from_user)} вызывает {mention(target)}!\n"
        f"Ставка: <b>{c(bet)}</b> с каждого.\n\n"
        f"Поле 3x3 (9 клеток). На поле 1 мина. Кто наступит — проиграл!",
        reply_markup=kb)


@router.callback_query(F.data.startswith("sap:"))
async def cb_sapper(call: CallbackQuery):
    parts = call.data.split(":")
    key = f"{parts[1]}:{parts[2]}:{parts[3]}"
    st = _sapper_duels.get(key)
    if not st:
        return await call.answer("Дуэль устарела.")

    action = parts[4]
    if action == "decline":
        if call.from_user.id != st["u2"]:
            return await call.answer("Только соперник может отклонить.")
        _sapper_duels.pop(key, None)
        return await call.message.edit_text("❌ Дуэль отклонена соперником.")

    if action == "accept":
        if call.from_user.id != st["u2"]:
            return await call.answer("Только соперник может принять!")
        b1 = await db.get_comets(st["u1"])
        b2 = await db.get_comets(st["u2"])
        if b1 < st["bet"] or b2 < st["bet"]:
            _sapper_duels.pop(key, None)
            return await call.message.edit_text("У одного из участников не хватает комет.")

        await db.add_comets(st["u1"], -st["bet"], "sap_bet")
        await db.add_comets(st["u2"], -st["bet"], "sap_bet")

        rows = []
        for r in range(3):
            row = []
            for col in range(3):
                idx = r * 3 + col
                row.append(InlineKeyboardButton(text="⬛", callback_data=f"sap:{key}:step:{idx}"))
            rows.append(row)

        await call.message.edit_text(
            f"💣 <b>САПЁР</b> · Банк: <b>{c(st['bet']*2)}</b>\n\n"
            f"Ходит: <b>{st['n1']}</b>\n"
            f"Открывайте клетки по очереди!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return

    if action == "step":
        idx = int(parts[5])
        if call.from_user.id != st["turn"]:
            return await call.answer("Сейчас не ваш ход!", show_alert=True)
        if idx in st["opened"]:
            return await call.answer()

        st["opened"].add(idx)

        if idx == st["bomb"]:
            _sapper_duels.pop(key, None)
            loser_id = call.from_user.id
            winner_id = st["u2"] if loser_id == st["u1"] else st["u1"]
            winner_name = st["n2"] if loser_id == st["u1"] else st["n1"]
            bank = int(st["bet"] * 2 * 0.95)
            await db.add_comets(winner_id, bank, "sap_win")
            await db.add_game_xp(winner_id, 2, is_win=True)
            await db.add_game_xp(loser_id, 1, is_win=False)

            return await call.message.edit_text(
                f"💥 <b>БА-БАХ! Клетка {idx+1} оказалась миной!</b>\n\n"
                f"🏆 Победитель: <b>{winner_name}</b> (+{c(bank - st['bet'])})\n"
                f"💀 {call.from_user.first_name} подорвался на мине!")

        # Передача хода
        st["turn"] = st["u2"] if st["turn"] == st["u1"] else st["u1"]
        next_name = st["n2"] if st["turn"] == st["u2"] else st["n1"]

        rows = []
        for r in range(3):
            row = []
            for col in range(3):
                i = r * 3 + col
                if i in st["opened"]:
                    row.append(InlineKeyboardButton(text="💎", callback_data="h:noop"))
                else:
                    row.append(InlineKeyboardButton(text="⬛", callback_data=f"sap:{key}:step:{i}"))
            rows.append(row)

        await call.message.edit_text(
            f"💣 <b>САПЁР</b> · Банк: <b>{c(st['bet']*2)}</b>\n\n"
            f"Ходит: <b>{next_name}</b>\n"
            f"Открыто клеток: {len(st['opened'])}/9",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return


# 7. Рулетка на кометы
@router.message(Cmd("рулетка кометы", section=S,
                    usage="рулетка красное 1000", desc="Рулетка на кометы"))
async def cmd_comet_roulette(message: Message, args: str = "", **kw):
    had_prefix = kw.get("had_prefix", False)
    in_group = message.chat.type in {"group", "supergroup"}
    p = (args or "").split()
    if len(p) < 2:
        if not had_prefix and in_group:
            return
        return await message.reply("Формат: <code>рулетка красное 1000</code>")
    choice = p[0].lower()
    bet = await take_bet(message, p[1], **kw)
    if bet is None:
        return
    uid = message.from_user.id
    await db.add_comets(uid, -bet, "gram_bet_roulette")
    num = random.randint(0, 36)
    red = {1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36}
    color = "зеро" if num == 0 else ("красное" if num in red else "чёрное")
    mult = 0
    if choice in {"красное", "красн", "red"} and color == "красное": mult = 2
    elif choice in {"чёрное", "черное", "black"} and color == "чёрное": mult = 2
    elif choice in {"чет", "чёт", "even"} and num and num % 2 == 0: mult = 2
    elif choice in {"нечет", "нечёт", "odd"} and num % 2 == 1: mult = 2
    elif choice in {"зеро", "zero"} and num == 0: mult = 14
    elif choice.isdigit() and int(choice) == num: mult = 14

    is_win = mult > 0
    lvl, lvl_up = await db.add_game_xp(uid, 1, is_win=is_win)
    lvl_note = f"\n🚀 <i>Игровой уровень: <b>{lvl} LVL</b>!</i>" if lvl_up else ""
    if mult:
        win = bet * mult
        bal = await db.add_comets(uid, win, "gram_win_roulette")
        await message.reply(f"🎡 Выпало <b>{num} {color}</b> — x{mult}: +{c(win - bet)}\nБаланс: <b>{c(bal)}</b>{lvl_note}")
    else:
        bal = await db.get_comets(uid)
        await message.reply(f"🎡 Выпало <b>{num} {color}</b> — проигрыш −{c(bet)}\nБаланс: <b>{c(bal)}</b>{lvl_note}")


# ═══════════════ 8. БЛЭКДЖЕК / 21 ОЧКО ПРОТИВ МОКСИ ═══════════════
_bj_games: dict[str, dict] = {}

CARD_SUITS = ["♠️", "♥️", "♦️", "♣️"]
CARD_RANKS = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]


def _create_deck() -> list[tuple[str, str]]:
    deck = [(r, s) for s in CARD_SUITS for r in CARD_RANKS]
    random.shuffle(deck)
    return deck


def _calc_hand_points(hand: list[tuple[str, str]]) -> int:
    pts = 0
    aces = 0
    for r, _ in hand:
        if r in ("J", "Q", "K"):
            pts += 10
        elif r == "A":
            pts += 11
            aces += 1
        else:
            pts += int(r)
    while pts > 21 and aces > 0:
        pts -= 10
        aces -= 1
    return pts


def _fmt_hand(hand: list[tuple[str, str]], hide_second: bool = False) -> str:
    if hide_second and len(hand) >= 2:
        return f"[ {hand[0][1]} {hand[0][0]} ] [ 🂠 ??? ] (?? очков)"
    cards_str = " ".join(f"[ {s} {r} ]" for r, s in hand)
    pts = _calc_hand_points(hand)
    return f"{cards_str} (<b>{pts}</b> очков)"


def _bj_kb(key: str, can_double: bool = False) -> InlineKeyboardMarkup:
    row1 = [
        InlineKeyboardButton(text="🃏 Взять карту", callback_data=f"bj:hit:{key}"),
        InlineKeyboardButton(text="🛑 Хватит", callback_data=f"bj:stand:{key}"),
    ]
    if can_double:
        row1.append(InlineKeyboardButton(text="💥 2x Удвоить", callback_data=f"bj:double:{key}"))
    return InlineKeyboardMarkup(inline_keyboard=[row1])


async def _finish_bj_game(call: CallbackQuery, key: str, st: dict, outcome: str):
    _bj_games.pop(key, None)
    uid = st["uid"]
    bet = st["bet"]
    chat_id = st["chat_id"]

    is_win = False
    payout = 0
    res_title = ""

    if outcome == "blackjack":
        is_win = True
        payout = int(bet * 2.5)  # Натуральный блэкджек x2.5
        res_title = "🎉 💥 <b>НАТУРАЛЬНЫЙ БЛЭКДЖЕК (21)! x2.5!</b> 💥 🎉"
    elif outcome == "win":
        is_win = True
        payout = bet * 2
        res_title = "🎉 <b>ВЫ ПОБЕДИЛИ МОКСИ! +x2!</b> 🎉"
    elif outcome == "draw":
        is_win = False
        payout = bet
        res_title = "🤝 <b>НИЧЬЯ (PUSH)!</b> Ставка возвращена."
    elif outcome == "bust":
        is_win = False
        payout = 0
        res_title = "💥 <b>ПЕРЕБОР (>21)! ВЫ ПРОИГРАЛИ.</b> 💔"
    elif outcome == "lose":
        is_win = False
        payout = 0
        res_title = "💔 <b>МОКСИ ВЫИГРАЛА ЭТУ РАЗДАЧУ!</b>"

    lvl, lvl_up = await db.add_game_xp(uid, 1, is_win=is_win)
    lvl_note = f"\n🚀 <i>Игровой уровень повышен до <b>{lvl} LVL</b>!</i>" if lvl_up else ""

    if payout > 0:
        new_bal = await db.add_comets(uid, payout, "bj_payout")
        profit = payout - bet
        if profit >= 10_000 or outcome == "blackjack":
            try:
                await db.record_big_win(uid, call.from_user.first_name, chat_id, "Блэкджек 🃏", bet, payout)
            except Exception:
                pass
        profit_str = f"+{c(profit)}" if profit > 0 else "0 🌑 (возврат)"
        gain_line = f"💰 <b>Выплата:</b> <b>{profit_str}</b>\n"
    else:
        new_bal = await db.get_comets(uid)
        gain_line = f"💸 <b>Потеряно:</b> <b>−{c(bet)}</b>\n"

    p_hand_str = _fmt_hand(st["player"], hide_second=False)
    d_hand_str = _fmt_hand(st["dealer"], hide_second=False)

    text = (
        f"🃏 <b>БЛЭКДЖЕК / 21 ОЧКО ПРОТИВ МОКСИ</b> 🍸\n"
        f"✦ ══ • ⊰ ♠️ ♥️ ♦️ ♣️ ⊱ • ══ ✦\n\n"
        f"{res_title}\n\n"
        f"👤 <b>Ваши карты:</b>\n{p_hand_str}\n\n"
        f"💋 <b>Карты Мокси (дилера):</b>\n{d_hand_str}\n\n"
        f"{gain_line}"
        f"💰 <b>Ваш баланс:</b> <b>{c(new_bal)}</b>{lvl_note}"
    )

    replay_kb = make_game_replay_kb("bj", bet, uid)
    try:
        await call.message.edit_text(text, reply_markup=replay_kb)
    except Exception:
        await call.message.reply(text, reply_markup=replay_kb)


async def start_quick_blackjack(call: CallbackQuery, bet: int):
    """Быстрый старт блэкджека по нажатию инлайн-кнопки реплея."""
    uid = call.from_user.id
    chat_id = call.message.chat.id
    bal = await db.get_comets(uid)
    if bal < bet:
        return await call.answer(f"Недостаточно монет! Баланс: {c(bal)}", show_alert=True)

    await db.add_comets(uid, -bet, "bj_bet")
    if call.message.chat.type in {"group", "supergroup"}:
        try:
            await db.add_to_chat_jackpot(chat_id, int(bet * 0.02))
        except Exception:
            pass

    deck = _create_deck()
    player_hand = [deck.pop(), deck.pop()]
    dealer_hand = [deck.pop(), deck.pop()]

    key = f"{chat_id}:{uid}:{int(time.time() * 1000)}"
    st = {
        "bet": bet,
        "uid": uid,
        "chat_id": chat_id,
        "deck": deck,
        "player": player_hand,
        "dealer": dealer_hand,
        "can_double": True
    }
    _bj_games[key] = st

    p_pts = _calc_hand_points(player_hand)
    d_pts = _calc_hand_points(dealer_hand)

    if p_pts == 21:
        if d_pts == 21:
            _bj_games.pop(key, None)
            new_bal = await db.add_comets(uid, bet, "bj_refund")
            p_hand_str = _fmt_hand(player_hand, hide_second=False)
            d_hand_str = _fmt_hand(dealer_hand, hide_second=False)
            text = (
                f"🃏 <b>БЛЭКДЖЕК / 21 ОЧКО</b> 🍸\n\n"
                f"🤝 <b>ДВОЙНОЙ БЛЭКДЖЕК! НИЧЬЯ (PUSH)!</b>\n\n"
                f"👤 <b>Ваши карты:</b> {p_hand_str}\n"
                f"💋 <b>Карты Мокси:</b> {d_hand_str}\n\n"
                f"Ставка возвращена: <b>{c(bet)}</b>\nБаланс: <b>{c(new_bal)}</b>"
            )
            return await call.message.reply(text, reply_markup=make_game_replay_kb("bj", bet, uid))
        else:
            _bj_games.pop(key, None)
            payout = int(bet * 2.5)
            new_bal = await db.add_comets(uid, payout, "bj_natural_win")
            try:
                await db.record_big_win(uid, call.from_user.first_name, chat_id, "Блэкджек 🃏", bet, payout)
            except Exception:
                pass
            p_hand_str = _fmt_hand(player_hand, hide_second=False)
            d_hand_str = _fmt_hand(dealer_hand, hide_second=False)
            text = (
                f"🃏 💥 <b>НАТУРАЛЬНЫЙ БЛЭКДЖЕК! x2.5!</b> 💥 🍸\n\n"
                f"👤 <b>Ваши карты:</b> {p_hand_str}\n"
                f"💋 <b>Карты Мокси:</b> {d_hand_str}\n\n"
                f"🎉 Выигрыш: <b>+{c(payout - bet)}</b>\nБаланс: <b>{c(new_bal)}</b>"
            )
            return await call.message.reply(text, reply_markup=make_game_replay_kb("bj", bet, uid))

    p_hand_str = _fmt_hand(player_hand, hide_second=False)
    d_hand_str = _fmt_hand(dealer_hand, hide_second=True)

    text = (
        f"🃏 <b>БЛЭКДЖЕК / 21 ОЧКО ПРОТИВ МОКСИ</b> 🍸\n"
        f"✦ ══ • ⊰ ♠️ ♥️ ♦️ ♣️ ⊱ • ══ ✦\n\n"
        f"👤 <b>Ваши карты:</b>\n{p_hand_str}\n\n"
        f"💋 <b>Карты Мокси (дилера):</b>\n{d_hand_str}\n\n"
        f"💰 Ставка: <b>{c(bet)}</b>\n"
        f"👉 <i>Сделайте ход с помощью кнопок:</i>"
    )
    can_double = (await db.get_comets(uid)) >= bet
    await call.message.reply(text, reply_markup=_bj_kb(key, can_double=can_double))


@router.message(Cmd("блэкджек", "блекджек", "бд", "21", "очко", "blackjack", "bj", section=S,
                    usage="бд {ставка}", desc="Карточный блэкджек (21 очко) против Мокси · Натуральный x2.5"))
async def cmd_blackjack(message: Message, args: str = "", **kw):
    bet = await take_bet(message, args, **kw)
    if bet is None:
        return
    uid = message.from_user.id
    chat_id = message.chat.id

    # Списываем ставку
    await db.add_comets(uid, -bet, "bj_bet")

    # 2% в джекпот чата
    if message.chat.type in {"group", "supergroup"}:
        try:
            await db.add_to_chat_jackpot(chat_id, int(bet * 0.02))
        except Exception:
            pass

    deck = _create_deck()
    player_hand = [deck.pop(), deck.pop()]
    dealer_hand = [deck.pop(), deck.pop()]

    key = f"{chat_id}:{uid}:{int(time.time() * 1000)}"
    st = {
        "bet": bet,
        "uid": uid,
        "chat_id": chat_id,
        "deck": deck,
        "player": player_hand,
        "dealer": dealer_hand,
        "can_double": True
    }
    _bj_games[key] = st

    p_pts = _calc_hand_points(player_hand)
    d_pts = _calc_hand_points(dealer_hand)

    if p_pts == 21:
        if d_pts == 21:
            _bj_games.pop(key, None)
            new_bal = await db.add_comets(uid, bet, "bj_refund")
            p_hand_str = _fmt_hand(player_hand, hide_second=False)
            d_hand_str = _fmt_hand(dealer_hand, hide_second=False)
            text = (
                f"🃏 <b>БЛЭКДЖЕК / 21 ОЧКО</b> 🍸\n\n"
                f"🤝 <b>ДВОЙНОЙ БЛЭКДЖЕК! НИЧЬЯ (PUSH)!</b>\n\n"
                f"👤 <b>Ваши карты:</b> {p_hand_str}\n"
                f"💋 <b>Карты Мокси:</b> {d_hand_str}\n\n"
                f"Ставка возвращена: <b>{c(bet)}</b>\nБаланс: <b>{c(new_bal)}</b>"
            )
            return await message.reply(text, reply_markup=make_game_replay_kb("bj", bet, uid))
        else:
            _bj_games.pop(key, None)
            payout = int(bet * 2.5)
            new_bal = await db.add_comets(uid, payout, "bj_natural_win")
            try:
                await db.record_big_win(uid, message.from_user.first_name, chat_id, "Блэкджек 🃏", bet, payout)
            except Exception:
                pass
            p_hand_str = _fmt_hand(player_hand, hide_second=False)
            d_hand_str = _fmt_hand(dealer_hand, hide_second=False)
            text = (
                f"🃏 💥 <b>НАТУРАЛЬНЫЙ БЛЭКДЖЕК! x2.5!</b> 💥 🍸\n\n"
                f"👤 <b>Ваши карты:</b> {p_hand_str}\n"
                f"💋 <b>Карты Мокси:</b> {d_hand_str}\n\n"
                f"🎉 Выигрыш: <b>+{c(payout - bet)}</b>\nБаланс: <b>{c(new_bal)}</b>"
            )
            return await message.reply(text, reply_markup=make_game_replay_kb("bj", bet, uid))

    p_hand_str = _fmt_hand(player_hand, hide_second=False)
    d_hand_str = _fmt_hand(dealer_hand, hide_second=True)

    text = (
        f"🃏 <b>БЛЭКДЖЕК / 21 ОЧКО ПРОТИВ МОКСИ</b> 🍸\n"
        f"✦ ══ • ⊰ ♠️ ♥️ ♦️ ♣️ ⊱ • ══ ✦\n\n"
        f"👤 <b>Ваши карты:</b>\n{p_hand_str}\n\n"
        f"💋 <b>Карты Мокси (дилера):</b>\n{d_hand_str}\n\n"
        f"💰 Ставка: <b>{c(bet)}</b>\n"
        f"👉 <i>Сделайте ход с помощью кнопок:</i>"
    )
    can_double = (await db.get_comets(uid)) >= bet
    await message.reply(text, reply_markup=_bj_kb(key, can_double=can_double))


@router.callback_query(F.data.startswith("bj:"))
async def cb_bj_action(call: CallbackQuery):
    parts = call.data.split(":")
    act = parts[1]
    key = f"{parts[2]}:{parts[3]}:{parts[4]}"
    st = _bj_games.get(key)
    if not st:
        return await call.answer("Эта партия уже завершена или устарела.", show_alert=True)

    if call.from_user.id != st["uid"]:
        return await call.answer("Это не ваша партия! Напишите бд [ставка] для своей игры 😉", show_alert=True)

    if act == "hit":
        st["can_double"] = False
        st["player"].append(st["deck"].pop())
        pts = _calc_hand_points(st["player"])

        if pts > 21:
            await call.answer("Перебор!")
            return await _finish_bj_game(call, key, st, "bust")
        elif pts == 21:
            await call.answer("21 очко!")
            while _calc_hand_points(st["dealer"]) < 17:
                st["dealer"].append(st["deck"].pop())
            d_pts = _calc_hand_points(st["dealer"])
            if d_pts > 21 or 21 > d_pts:
                return await _finish_bj_game(call, key, st, "win")
            elif d_pts == 21:
                return await _finish_bj_game(call, key, st, "draw")
            else:
                return await _finish_bj_game(call, key, st, "lose")

        p_hand_str = _fmt_hand(st["player"], hide_second=False)
        d_hand_str = _fmt_hand(st["dealer"], hide_second=True)
        text = (
            f"🃏 <b>БЛЭКДЖЕК / 21 ОЧКО ПРОТИВ МОКСИ</b> 🍸\n"
            f"✦ ══ • ⊰ ♠️ ♥️ ♦️ ♣️ ⊱ • ══ ✦\n\n"
            f"👤 <b>Ваши карты:</b>\n{p_hand_str}\n\n"
            f"💋 <b>Карты Мокси (дилера):</b>\n{d_hand_str}\n\n"
            f"💰 Ставка: <b>{c(st['bet'])}</b>\n"
            f"👉 <i>Сделайте ход:</i>"
        )
        await call.answer(f"Счёт: {pts}")
        try:
            await call.message.edit_text(text, reply_markup=_bj_kb(key, can_double=False))
        except Exception:
            pass
        return

    elif act == "double":
        bal = await db.get_comets(st["uid"])
        if bal < st["bet"]:
            return await call.answer("Недостаточно монет для удвоения ставки!", show_alert=True)
        await db.add_comets(st["uid"], -st["bet"], "bj_double_bet")
        st["bet"] *= 2
        st["player"].append(st["deck"].pop())
        pts = _calc_hand_points(st["player"])

        if pts > 21:
            await call.answer("Перебор!")
            return await _finish_bj_game(call, key, st, "bust")

        while _calc_hand_points(st["dealer"]) < 17:
            st["dealer"].append(st["deck"].pop())
        d_pts = _calc_hand_points(st["dealer"])

        if d_pts > 21 or pts > d_pts:
            return await _finish_bj_game(call, key, st, "win")
        elif pts == d_pts:
            return await _finish_bj_game(call, key, st, "draw")
        else:
            return await _finish_bj_game(call, key, st, "lose")

    elif act == "stand":
        await call.answer("Ход дилера...")
        pts = _calc_hand_points(st["player"])

        while _calc_hand_points(st["dealer"]) < 17:
            st["dealer"].append(st["deck"].pop())
        d_pts = _calc_hand_points(st["dealer"])

        if d_pts > 21:
            return await _finish_bj_game(call, key, st, "win")
        elif pts > d_pts:
            return await _finish_bj_game(call, key, st, "win")
        elif pts == d_pts:
            return await _finish_bj_game(call, key, st, "draw")
        else:
            return await _finish_bj_game(call, key, st, "lose")


# ═══════════════ СКАЧКИ НА ИППОДРОМЕ ═══════════════
HORSES = [
    {"id": 1, "name": "⚡ Молния", "odds": 2.2, "weight": 42, "desc": "Фаворит трека", "icon": "⚡"},
    {"id": 2, "name": "🛡 Буцефал", "odds": 3.5, "weight": 26, "desc": "Могучий тяжеловес", "icon": "🛡"},
    {"id": 3, "name": "🪽 Пегас", "odds": 5.0, "weight": 18, "desc": "Стремительный скакун", "icon": "🪽"},
    {"id": 4, "name": "🌪 Торнадо", "odds": 8.0, "weight": 10, "desc": "Буйный мустанг", "icon": "🌪"},
    {"id": 5, "name": "💨 Ветерок", "odds": 15.0, "weight": 4, "desc": "Дерзкий аутсайдер", "icon": "💨"},
]


def _horse_menu_kb(bet: int = 1000) -> InlineKeyboardMarkup:
    rows = []
    rows.append([
        InlineKeyboardButton(text="1️⃣ ⚡ Молния (x2.2)", callback_data=f"horse_pick:1:{bet}"),
        InlineKeyboardButton(text="2️⃣ 🛡 Буцефал (x3.5)", callback_data=f"horse_pick:2:{bet}"),
    ])
    rows.append([
        InlineKeyboardButton(text="3️⃣ 🪽 Пегас (x5.0)", callback_data=f"horse_pick:3:{bet}"),
        InlineKeyboardButton(text="4️⃣ 🌪 Торнадо (x8.0)", callback_data=f"horse_pick:4:{bet}"),
    ])
    rows.append([
        InlineKeyboardButton(text="5️⃣ 💨 Ветерок (x15.0 - ДЖЕКПОТ!)", callback_data=f"horse_pick:5:{bet}"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _run_race_animation(msg: Message, user_name: str, chosen_h: dict, bet: int, uid: int, chat_id: int):
    try:
        # Кадр 1: Старт
        f1 = (
            f"🏇 <b>БОЛЬШИЕ СКАЧКИ НА ИППОДРОМЕ МОКСИ!</b> 🏇\n"
            f"✦ ══ • ⊰ ⚡ 🛡 🪽 🌪 💨 ⊱ • ══ ✦\n\n"
            f"👤 Жокей: <b>{html.escape(user_name)}</b>\n"
            f"🎯 Ставка: <b>{c(bet)}</b> на <b>{chosen_h['name']} (x{chosen_h['odds']})</b>\n\n"
            f"🚦 <i>Ворота распахнуты! Скакуны рванули вперед!</i>\n\n"
            f"1. ⚡ Молния:    🟩🟩🟩🏇─────────────\n"
            f"2. 🛡 Буцефал:   🟩🟩🏇───────────────\n"
            f"3. 🪽 Пегас:     🟩🟩🟩🟩🏇───────────\n"
            f"4. 🌪 Торнадо:   🟩🟩🏇───────────────\n"
            f"5. 💨 Ветерок:   🟩🏇─────────────────\n"
        )
        try:
            await msg.edit_text(f1)
        except Exception:
            pass

        await asyncio.sleep(1.2)

        # Кадр 2: Борьба на вираже
        f2 = (
            f"🏇 <b>ФИНИШНАЯ ПРЯМАЯ!</b> 🔥\n"
            f"✦ ══ • ⊰ ⚡ 🛡 🪽 🌪 💨 ⊱ • ══ ✦\n\n"
            f"👤 Жокей: <b>{html.escape(user_name)}</b>\n"
            f"🎯 Ставка: <b>{c(bet)}</b> на <b>{chosen_h['name']} (x{chosen_h['odds']})</b>\n\n"
            f"🔥 <i>Трибуны ревут! Кони идут ноздря в ноздрю!</i>\n\n"
            f"1. ⚡ Молния:    🟩🟩🟩🟩🟩🟩🟩🏇─────\n"
            f"2. 🛡 Буцефал:   🟩🟩🟩🟩🟩🟩🏇───────\n"
            f"3. 🪽 Пегас:     🟩🟩🟩🟩🟩🟩🟩🟩🏇───\n"
            f"4. 🌪 Торнадо:   🟩🟩🟩🟩🟩🏇─────────\n"
            f"5. 💨 Ветерок:   🟩🟩🟩🟩🟩🟩🟩🟩🟩🏇─\n"
        )
        try:
            await msg.edit_text(f2)
        except Exception:
            pass

        await asyncio.sleep(1.2)

        # Определение победителя по весам
        weights = [h["weight"] for h in HORSES]
        winner = random.choices(HORSES, weights=weights, k=1)[0]
        is_win = (winner["id"] == chosen_h["id"])

        lvl, lvl_up = await db.add_game_xp(uid, 1, is_win=is_win)
        lvl_tag = f"\n🚀 <i>Игровой уровень повышен до <b>{lvl} LVL</b>!</i>" if lvl_up else ""

        kb = make_game_replay_kb("race", bet, uid, str(chosen_h["id"]))

        if is_win:
            win_amt = int(bet * winner["odds"])
            profit = win_amt - bet
            new_bal = await db.add_comets(uid, win_amt, "horse_win")
            if profit >= 5000:
                await record_big_win(chat_id, uid, user_name, f"🏇 Скачки ({winner['name']})", profit)

            f3 = (
                f"🏆 <b>ФИНИШ! ПОБЕДИТЕЛЬ: {winner['name']} (x{winner['odds']})!</b> 🏆\n"
                f"✦ ══ • ⊰ 🥇 🏇 ✨ ⊱ • ══ ✦\n\n"
                f"🎉 <b>ПОБЕДА! Ваш скакун пересёк черту первым!</b>\n"
                f"💰 Выигрыш: <b>+{c(win_amt)}</b> <i>(чистая прибыль: +{c(profit)})</i>\n"
                f"🪙 Ваш баланс: <b>{c(new_bal)}</b>{lvl_tag}"
            )
        else:
            bal = await db.get_comets(uid)
            f3 = (
                f"🏆 <b>ФИНИШ! ПОБЕДИТЕЛЬ: {winner['name']} (x{winner['odds']})!</b> 🏆\n"
                f"✦ ══ • ⊰ 🏁 🏇 🥀 ⊱ • ══ ✦\n\n"
                f"💔 <b>Увы, {chosen_h['name']} не пришёл первым...</b>\n"
                f"Потери: <b>−{c(bet)}</b>\n"
                f"🪙 Ваш баланс: <b>{c(bal)}</b>{lvl_tag}"
            )

        try:
            await msg.edit_text(f3, reply_markup=kb)
        except Exception:
            await msg.reply(f3, reply_markup=kb)
    finally:
        unlock_game(uid)


@router.message(Cmd("скачки", "ипподром", "лошади", "заезд", "кони", section=S,
                    usage="скачки {номер} {ставка}", desc="Скачки на ипподроме (до x15)"))
async def cmd_horse_race(message: Message, args: str = "", **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)

    parts = (args or "").strip().split()
    if not parts or not parts[0].isdigit() or int(parts[0]) not in {1, 2, 3, 4, 5}:
        text = (
            f"🏇 <b>БОЛЬШИЕ СКАЧКИ НА ИППОДРОМЕ МОКСИ!</b> 🏇\n"
            f"✦ ══ • ⊰ 🏆 🏇 ⚡ 🛡 🪽 🌪 💨 ⊱ • ══ ✦\n\n"
            f"Добро пожаловать на главную арену королевских скачек!\n"
            f"Выберите своего скакуна и сорвите огромный куш:\n\n"
            f"1️⃣ ⚡ <b>Молния</b> — кэф <code>x2.20</code> (Фаворит, шанс 42%)\n"
            f"2️⃣ 🛡 <b>Буцефал</b> — кэф <code>x3.50</code> (Могучий скакун, шанс 26%)\n"
            f"3️⃣ 🪽 <b>Пегас</b> — кэф <code>x5.00</code> (Стремительный, шанс 18%)\n"
            f"4️⃣ 🌪 <b>Торнадо</b> — кэф <code>x8.00</code> (Буйный мустанг, шанс 10%)\n"
            f"5️⃣ 💨 <b>Ветерок</b> — кэф <code>x15.00</code> (Дерзкий аутсайдер, шанс 4%!)\n\n"
            f"💡 <i>Сделайте ставку командой:</i> <code>скачки 1 1000</code>\n"
            f"<i>или выберите скакуна со ставкой 1 000 🪙 кнопкой:</i>"
        )
        return await message.reply(text, reply_markup=_horse_menu_kb(1000))

    horse_id = int(parts[0])
    chosen_h = next(h for h in HORSES if h["id"] == horse_id)
    bet_raw = " ".join(parts[1:]) if len(parts) > 1 else "1000"

    bet = await take_bet(message, bet_raw, **kw)
    if bet is None:
        return

    lock_game(uid, "race", message.chat.id)
    await db.add_comets(uid, -bet, "horse_bet")
    init_msg = await message.reply(
        f"🏇 <b>Ставка принята!</b>\n"
        f"Вы поставили <b>{c(bet)}</b> на <b>{chosen_h['name']}</b>!\n"
        f"Подготовка к старту..."
    )
    await _run_race_animation(init_msg, message.from_user.first_name, chosen_h, bet, uid, message.chat.id)


@router.callback_query(F.data.startswith("horse_pick:"))
async def cb_horse_pick(call: CallbackQuery):
    parts = call.data.split(":")
    horse_id = int(parts[1])
    bet = int(parts[2])
    uid = call.from_user.id

    if not await topic_ok(call.message):
        return await call.answer("Казино отключено в этом чате или теме.", show_alert=True)

    active = is_in_game(uid)
    if active:
        return await call.answer(f"⏳ Вы уже играете в {active}! Дождитесь завершения раунда.", show_alert=True)

    bal = await db.get_comets(uid)
    if bal < bet:
        return await call.answer(f"Недостаточно монет! Нужно {c(bet)}, у вас: {c(bal)}", show_alert=True)

    lock_game(uid, "race", call.message.chat.id)
    chosen_h = next((h for h in HORSES if h["id"] == horse_id), HORSES[0])
    await db.add_comets(uid, -bet, "horse_bet")
    await call.answer(f"Ставка {c(bet)} на {chosen_h['name']}!")

    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    await _run_race_animation(call.message, call.from_user.first_name, chosen_h, bet, uid, call.message.chat.id)


async def start_quick_race(call: CallbackQuery, bet: int, horse_idx: int):
    uid = call.from_user.id
    active = is_in_game(uid)
    if active:
        return await call.answer(f"⏳ Вы уже играете в {active}! Дождитесь завершения раунда.", show_alert=True)

    bal = await db.get_comets(uid)
    if bal < bet:
        return await call.answer(f"Недостаточно монет! Нужно {c(bet)}, у вас: {c(bal)}", show_alert=True)

    lock_game(uid, "race", call.message.chat.id)
    chosen_h = next((h for h in HORSES if h["id"] == horse_idx), HORSES[0])
    await db.add_comets(uid, -bet, "horse_bet")
    await call.answer(f"🏇 Скачки на {chosen_h['name']}!")

    msg = await call.message.reply(f"🏇 Новый заезд! Ставка <b>{c(bet)}</b> на <b>{chosen_h['name']}</b>...")
    await _run_race_animation(msg, call.from_user.first_name, chosen_h, bet, uid, call.message.chat.id)


# ═══════════════ АДМИНСКИЕ КОМАНДЫ ДЛЯ ВАЛЮТЫ ═══════════════
@router.message(Cmd("монеты выдать", "выдать монеты", "начислить монеты", "coin give", "coins give", "выдать коины", "выдать граммы", "выдать кометы", "кометы выдать", "выдать", "начислить", "p give", section=S, rank=6,
                    usage="выдать {ссылка} {сумма}",
                    desc="Начислить валюту 🌑 (техадмин / 6+ ранг)"))
async def cmd_give_admin(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    if not await require(message, bot, 6):
        return
    uid, name, rest = await resolve_target(message, args, bot)
    if not uid:
        # Если цель не указана — действие к себе
        uid, name = message.from_user.id, message.from_user.first_name
        rest = args
    amount = parse_amount(rest, 10**14, 1)
    if not amount:
        return await message.reply("Укажите сумму: <code>выдать @user 50000</code>")
    bal = await db.add_balance(uid, amount, "admin_add", str(message.from_user.id))
    await message.reply(f"✅ {mention_id(uid, name)} получил <b>+{c(amount)}</b>\n"
                        f"Баланс: <b>{c(bal)}</b>")


@router.message(Cmd("выдать бизнес", "дать бизнес", "бизнес выдать", "выдать предприятие", section=S, rank=6,
                    usage="выдать бизнес {ссылка} {название} [кол-во]",
                    desc="Выдать предприятие игроку (техадмин / 6+ ранг)"))
async def cmd_give_business(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    if not await require(message, bot, 6):
        return
    uid, name, rest = await resolve_target(message, args, bot)
    if not uid:
        uid, name = message.from_user.id, message.from_user.first_name
        rest = args
    parts = (rest or "").strip().split()
    if not parts:
        return await message.reply("Использование: <code>выдать бизнес @user ферма 1</code>")
    count = 1
    if parts[-1].isdigit():
        count = max(1, min(1000, int(parts[-1])))
        name_q = " ".join(parts[:-1])
    else:
        name_q = " ".join(parts)
    biz_key, info = find_business_by_alias(name_q)
    if not biz_key:
        return await message.reply("❌ Предприятие не найдено. Напишите <code>бизнесы</code>.")
    new_count = await db.change_user_business(uid, biz_key, count)
    try:
        core_backup.schedule_quick_backup(bot)
    except Exception:
        pass
    await message.reply(f"✅ {mention_id(uid, name)} выдано: {info['emoji']} <b>{info['name']}</b> × {count} шт. (всего: <b>{new_count} шт.</b>)")


@router.message(Cmd("монеты сет", "монеты set", "сет монет", "установить монеты", "coin set", "set coins", "кометы сет", "сет", "set", "установить", "p set", section=S, rank=6,
                    usage="сет {ссылка} {сумма}",
                    desc="Установить точный баланс (техадмин / 6+ ранг)"))
async def cmd_set_admin(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    if not await require(message, bot, 6):
        return
    uid, name, rest = await resolve_target(message, args, bot)
    if not uid:
        uid, name = message.from_user.id, message.from_user.first_name
        rest = args
    amount = parse_amount(rest, 10**14, 0)
    if amount is None or amount < 0:
        return await message.reply("Укажите сумму: <code>сет @user 100000</code>")
    bal = await db.set_balance(uid, amount)
    await message.reply(f"✅ Баланс {mention_id(uid, name)} установлен на <b>{c(bal)}</b>")


@router.message(Cmd("монеты снять", "снять монеты", "забрать монеты", "снять коины", "забрать коины", "кометы снять", "монеты забрать", section=S, rank=6,
                    usage="снять {ссылка} {сумма}",
                    desc="Снять валюту 🌑 (техадмин / 6+ ранг)"))
async def cmd_take_admin(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    if not await require(message, bot, 6):
        return
    uid, name, rest = await resolve_target(message, args, bot)
    if not uid:
        uid, name = message.from_user.id, message.from_user.first_name
        rest = args
    amount = parse_amount(rest, 10**14, 1)
    if not amount:
        return await message.reply("Укажите сумму: <code>снять @user 50000</code>")
    bal = await db.add_balance(uid, -amount, "admin_take", str(message.from_user.id))
    await message.reply(f"✅ У {mention_id(uid, name)} списано <b>−{c(amount)}</b>\n"
                        f"Баланс: <b>{c(bal)}</b>")


# ═══════════════ ПРИВЯЗКА ТЕМЫ ДЛЯ ИГР ═══════════════
@router.message(Cmd("тема игр", "тема монет", "тема коинов", "тема казино", "тема казик", "тема граммов", "тема комет",
                    "+тема игр", "+тема монет", "+тема казино", "+тема казик",
                    "казик тема", "казино тема", "игры здесь", "казик здесь", "казино здесь",
                    "игры тут", "казик тут", "казино тут",
                    "игры везде", "казик везде", "казино везде",
                    "тема игр сброс", "тема казик сброс", "тема казино сброс",
                    section=S, rank=0, group_only=True,
                    usage="тема казик",
                    desc="Привязать текущую тему для игр, казино и валюты"))
async def cmd_gram_topic(message: Message, bot: Bot, args: str = "", **kw):
    from config import is_bot_owner
    from core_ranks import effective_rank
    uid = message.from_user.id if message.from_user else 0
    have = await effective_rank(message, bot)
    if have < 3 and not is_bot_owner(uid):
        return await message.reply("🔒 Настройка игровой темы доступна администраторам беседы (от 3 ранга).")

    cmd_raw = (message.text or message.caption or "").strip().lower()
    a = (args or "").strip().lower()

    # Сброс привязки — разрешить везде
    if a in {"сброс", "убрать", "выкл", "off", "везде", "все", "отмена"} or any(w in cmd_raw for w in ("везде", "сброс")):
        await db.set_setting(message.chat.id, "gram_topic", "0")
        return await message.reply(
            "🌐 ✨ <b>ИГРЫ И КАЗИНО ТЕПЕРЬ РАЗРЕШЕНЫ ВО ВСЕХ ТЕМАХ!</b> ✨ 🌐\n"
            "✦ ══════════════════════════════════ ✦\n\n"
            "Все игроки могут свободно запускать слоты, мины, краш, блэкджек, рулетку и ставки в любой ветке чата."
        )

    import re as _re
    tid = 0
    m = _re.search(r"t\.me/c/\d+/(\d+)", a)
    if m:
        tid = int(m.group(1))
    elif a.isdigit():
        tid = int(a)
    else:
        tid = _tid(message)

    if not tid:
        cur = await get_gram_topic(message.chat.id)
        cur_txt = (f"Сейчас: {_tlink(message.chat.id, cur)}" if cur else "Сейчас: разрешено во всех темах (не ограничено)")
        kb_rows = [
            [InlineKeyboardButton(text="🌐 Разрешить во всех темах (сброс)", callback_data="topics:unbind:gram:0")],
            [InlineKeyboardButton(text="🧵 Все темы чата", callback_data="topics:main:0")]
        ]
        return await message.reply(
            f"🎰 <b>Настройка игровой темы (Казино)</b>\n\n"
            f"📍 {cur_txt}\n\n"
            f"👉 <b>Чтобы привязать текущую ветку:</b> напишите прямо в ней: <code>тема казик</code> или <code>казик здесь</code>\n"
            f"👉 <b>Или ссылкой:</b> <code>тема игр https://t.me/c/123456/789</code>\n"
            f"👉 <b>Разрешить везде:</b> <code>игры везде</code> или <code>тема казик сброс</code>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows),
            disable_web_page_preview=True)

    await db.set_setting(message.chat.id, "gram_topic", str(tid))
    await message.reply(
        f"🎰 ✨ <b>ТЕМА КАЗИНО И ИГР УСПЕШНО ПРИВЯЗАНА!</b> ✨ 🎰\n"
        f"✦ ══════════════════════════════════ ✦\n\n"
        f"📍 <b>Игровая зона:</b> {_tlink(message.chat.id, tid)}\n"
        f"🎮 Теперь слоты, мины, краш, блэкджек, рулетка, скачки и заработок работают <b>в этой теме</b>!\n\n"
        f"💡 <i>Чтобы разрешить игры во всех темах беседы:</i> <code>игры везде</code>",
        disable_web_page_preview=True)


@router.callback_query(F.data.startswith("set_gram_topic:"))
async def cb_set_gram_topic(call: CallbackQuery, bot: Bot):
    from config import is_bot_owner
    from core_ranks import effective_rank
    uid = call.from_user.id
    cid = call.message.chat.id
    have = await effective_rank(call.message, bot)
    if have < 3 and not is_bot_owner(uid):
        return await call.answer("🔒 Доступно только администрации беседы!", show_alert=True)
    
    target_tid = call.data.split(":")[1]
    await db.set_setting(cid, "gram_topic", target_tid)
    if target_tid == "0":
        await call.message.edit_text("🌐 ✅ <b>Игры, казино и ставки теперь разрешены во ВСЕХ темах этой группы!</b>")
    else:
        await call.message.edit_text(
            f"🎰 ✅ <b>Тема успешно привязана для Казино и Игр!</b>\n"
            f"Все игры теперь работают в этой теме: {_tlink(cid, int(target_tid))}",
            disable_web_page_preview=True
        )
    await call.answer("Настройка сохранена!")


# ═══════════════ ИНФОРМАЦИЯ О ЕДИНОЙ ВАЛЮТЕ ═══════════════
@router.message(Cmd("обмен", "обменять", "курс", "exchange", section=S,
                    usage="обмен",
                    desc="Информация о единой валюте бота"))
async def cmd_exchange(message: Message, **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)
    bal = await db.get_balance(uid)
    await message.reply(
        f"ℹ️ В боте действует <b>единая валюта {COIN}</b>!\n\n"
        f"💰 Ваш баланс: <b>{c(bal)}</b>\n\n"
        f"Обмен не требуется — все игры, предприятия, переводы и покупки работают напрямую с вашим единым балансом 🌑.\n\n"
        f"💡 <i>Открыть рынок: <code>бизнесы</code> · Игры: <code>игры</code> · Баланс: <code>б</code></i>")


# ═══════════════ ВЫПКА (VIP) ЗА ВАЛЮТУ ═══════════════
VIP_PRICE = 100_000
VIP_DAYS = 5


@router.message(Cmd("выпка", "купить выпку", "вypka", section=S,
                    usage="выпка",
                    desc=f"Купить выпку на {VIP_DAYS} дней за {c(VIP_PRICE)}"))
async def cmd_vip(message: Message, **kw):
    if not await topic_ok(message):
        return
    uid = message.from_user.id
    await _ensure_start(uid)
    row = await db.fetchone("SELECT until FROM vip WHERE user_id=?", (uid,))
    active = row and row["until"] > time.time()
    left = ""
    if active:
        d = int((row["until"] - time.time()) // 86400)
        h = int(((row["until"] - time.time()) % 86400) // 3600)
        left = f"\n\n✅ <b>Выпка активна</b> ещё {d} д {h} ч"
    bal = await db.get_balance(uid)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"👑 Купить за {c(VIP_PRICE)}",
                             callback_data="vipbuy")]])
    await message.reply(
        f"👑 <b>ВЫПКА</b> — {VIP_DAYS} дней за <b>{c(VIP_PRICE)}</b>\n\n"
        f"Что даёт:\n"
        f"• ×2 к ежедневным бонусам\n"
        f"• Бонусы к работе и защита от воров\n"
        f"• 👑 значок в профиле\n\n"
        f"Ваш баланс: <b>{c(bal)}</b>{left}",
        reply_markup=kb)


@router.callback_query(F.data == "vipbuy")
async def cb_vip(call: CallbackQuery):
    uid = call.from_user.id
    bal = await db.get_balance(uid)
    if bal < VIP_PRICE:
        return await call.answer(
            f"Недостаточно средств.\nНужно {c(VIP_PRICE)}, у вас {c(bal)}",
            show_alert=True)
    await db.add_balance(uid, -VIP_PRICE, "vip_buy")
    row = await db.fetchone("SELECT until FROM vip WHERE user_id=?", (uid,))
    base = max(int(time.time()), int(row["until"]) if row else 0)
    until = base + VIP_DAYS * 86400
    await db.execute(
        "INSERT INTO vip (user_id, until, level) VALUES (?,?,1) "
        "ON CONFLICT(user_id) DO UPDATE SET until=excluded.until", (uid, until))
    nu = await db.get_balance(uid)
    try:
        await call.message.edit_text(
            f"👑 <b>Выпка куплена!</b>\n\n"
            f"Срок: <b>{VIP_DAYS} дней</b>\n"
            f"Списано: <b>−{c(VIP_PRICE)}</b>\n"
            f"Баланс: <b>{c(nu)}</b>")
    except Exception:
        pass
    await call.answer("👑 Выпка активирована!")


# ═══════════════ ВЫДАЧА ВЫПКИ АДМИНОМ ═══════════════
@router.message(Cmd("выдать выпку", "дать выпку", "+выпка", "выпку",
                    "начислить выпку", section=S, rank=4,
                    usage="выдать выпку @ник 7 дней",
                    desc="Выдать участнику выпку бесплатно (ранг 4+)"))
async def cmd_vip_give(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    if not await require(message, bot, 4):
        return

    a = (args or "").strip()
    if not a and not message.reply_to_message:
        return await message.reply(
            "👑 <b>Выдать выпку</b>\n\n"
            "<code>выдать выпку @ник 7 дней</code>\n"
            "<code>выдать выпку @ник 1 месяц</code>\n"
            "<code>выдать выпку @ник навсегда</code>\n"
            "<code>выдать выпку @ник</code> — на 5 дней\n\n"
            "Или ответом на сообщение человека.\n\n"
            "Снять: <code>снять выпку @ник</code>\n"
            "Список: <code>кто с выпкой</code>")

    uid, name, rest = await resolve_target(message, a, bot)
    if not uid:
        return await message.reply(
            "🤔 Кому выдать? Укажите <code>@ник</code> "
            "или ответьте на сообщение человека.")

    rest = (rest or "").strip().lower()
    forever = rest in {"навсегда", "вечно", "бессрочно", "forever"}
    if forever:
        secs = 0
    else:
        secs, _ = parse_period(rest)
        if not secs:
            secs = VIP_DAYS * 86400

    row = await db.fetchone("SELECT until FROM vip WHERE user_id=?", (uid,))
    had = row and int(row["until"] or 0) > int(time.time())
    if forever:
        until = 4102444800
    else:
        base = max(int(time.time()), int(row["until"]) if row else 0)
        until = base + secs

    await db.execute(
        "INSERT INTO vip (user_id, until, level) VALUES (?,?,1) "
        "ON CONFLICT(user_id) DO UPDATE SET until=excluded.until", (uid, until))

    term = "навсегда" if forever else human_period(secs)
    when = ("" if forever else
            f"\n📅 До: <b>{time.strftime('%d.%m.%Y %H:%M', time.localtime(until))}</b>")
    await message.reply(
        f"👑 <b>Выпка выдана</b>\n"
        f"👤 {mention_id(uid, name)}\n"
        f"⏱ Срок: <b>{term}</b>"
        f"{' <i>(продлена)</i>' if had and not forever else ''}"
        f"{when}\n"
        f"🎁 Бесплатно, от {mention_id(message.from_user.id, message.from_user.first_name)}")

    try:
        await bot.send_message(
            uid,
            f"👑 <b>Вам выдали выпку!</b>\n\n"
            f"⏱ Срок: <b>{term}</b>{when}\n\n"
            f"Что даёт: удвоенный бонус, приоритет в играх "
            f"и значок 👑 в профиле.")
    except Exception:
        pass


@router.message(Cmd("снять выпку", "убрать выпку", "-выпка", "забрать выпку",
                    section=S, rank=4, usage="снять выпку @ник",
                    desc="Снять выпку у участника (ранг 4+)"))
async def cmd_vip_take(message: Message, bot: Bot, args: str = "", **kw):
    from core_ranks import require
    if not await require(message, bot, 4):
        return
    a = (args or "").strip()
    uid, name, _ = await resolve_target(message, a, bot)
    if not uid:
        return await message.reply(
            "🤔 У кого снять? Укажите <code>@ник</code> или ответьте "
            "на сообщение.")
    row = await db.fetchone("SELECT until FROM vip WHERE user_id=?", (uid,))
    if not row or int(row["until"] or 0) <= int(time.time()):
        return await message.reply(f"У {mention_id(uid, name)} и так нет выпки.")
    await db.execute("DELETE FROM vip WHERE user_id=?", (uid,))
    await message.reply(f"🚫 Выпка снята у {mention_id(uid, name)}")


@router.message(Cmd("кто с выпкой", "список выпок", "выпки", "вип лист",
                    section=S, rank=1, usage="кто с выпкой",
                    desc="Список участников с выпкой"))
async def cmd_vip_list(message: Message, bot: Bot, **kw):
    from core_ranks import require
    if not await require(message, bot, 1):
        return
    now = int(time.time())
    rows = await db.fetchall(
        "SELECT v.user_id, v.until, u.first_name, u.username FROM vip v "
        "LEFT JOIN users u ON u.user_id=v.user_id "
        "WHERE v.until > ? ORDER BY v.until DESC LIMIT 40", (now,))
    if not rows:
        return await message.reply(
            "👑 Сейчас ни у кого нет выпки.\n\n"
            "Выдать: <code>выдать выпку @ник 7 дней</code>")
    out = [f"👑 <b>С выпкой: {len(rows)}</b>\n"]
    for r in rows:
        nm = r["first_name"] or (f"@{r['username']}" if r["username"] else str(r["user_id"]))
        left = int(r["until"]) - now
        term = "навсегда" if int(r["until"]) > 4000000000 else human_period(left)
        out.append(f"👑 {mention_id(r['user_id'], nm)} — ещё {term}")
    await message.reply("\n".join(out), disable_web_page_preview=True)
