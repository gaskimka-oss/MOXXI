"""Создание всех необходимых таблиц для 40 систем MOXXI 2026-2027.
Запускается автономно через aiosqlite в единой базе moxxi.db.
"""
from __future__ import annotations

import asyncio
import aiosqlite
from config import DB_PATH

SCHEMA_40_SYSTEMS = """
-- 1. Антирейд, карантин, антиараб, локдаун, слоумод
CREATE TABLE IF NOT EXISTS chat_security_settings (
    chat_id INTEGER PRIMARY KEY,
    antiraid INTEGER DEFAULT 0,
    antiarab INTEGER DEFAULT 0,
    antiinvite INTEGER DEFAULT 0,
    antiforward INTEGER DEFAULT 0,
    slowmode INTEGER DEFAULT 0,
    quarantine_hours INTEGER DEFAULT 0,
    lockdown INTEGER DEFAULT 0,
    updated_at INTEGER DEFAULT 0
);

-- 2. Черный список стоп-слов
CREATE TABLE IF NOT EXISTS chat_word_blacklist (
    chat_id INTEGER NOT NULL,
    word TEXT NOT NULL,
    added_by INTEGER DEFAULT 0,
    created_at INTEGER DEFAULT 0,
    PRIMARY KEY (chat_id, word)
);

-- 3. Журнал аудита действий администрации
CREATE TABLE IF NOT EXISTS chat_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    admin_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    target_id INTEGER DEFAULT 0,
    details TEXT DEFAULT '',
    created_at INTEGER DEFAULT 0
);

-- 4. Кастомные триггеры / авто-ответы
CREATE TABLE IF NOT EXISTS chat_custom_triggers (
    chat_id INTEGER NOT NULL,
    trigger_word TEXT NOT NULL,
    reply_text TEXT NOT NULL,
    created_by INTEGER DEFAULT 0,
    created_at INTEGER DEFAULT 0,
    PRIMARY KEY (chat_id, trigger_word)
);

-- 5. Денежные чеки
CREATE TABLE IF NOT EXISTS moxxi_checks (
    check_code TEXT PRIMARY KEY,
    creator_id INTEGER NOT NULL,
    chat_id INTEGER DEFAULT 0,
    amount_total INTEGER NOT NULL,
    activations_total INTEGER NOT NULL,
    activations_left INTEGER NOT NULL,
    amount_per_activation INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS moxxi_check_activations (
    check_code TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    activated_at INTEGER NOT NULL,
    PRIMARY KEY (check_code, user_id)
);

-- 6. Биржа акций MOXXI
CREATE TABLE IF NOT EXISTS user_stocks (
    user_id INTEGER NOT NULL,
    ticker TEXT NOT NULL,
    shares INTEGER NOT NULL DEFAULT 0,
    avg_buy_price REAL NOT NULL DEFAULT 0.0,
    PRIMARY KEY (user_id, ticker)
);

-- 7. Аукционы редких предметов
CREATE TABLE IF NOT EXISTS moxxi_auctions (
    lot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER DEFAULT 0,
    seller_id INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    current_bid INTEGER NOT NULL,
    leader_id INTEGER DEFAULT 0,
    end_time INTEGER NOT NULL,
    is_closed INTEGER DEFAULT 0
);

-- 8. Карма и репутация участников
CREATE TABLE IF NOT EXISTS user_reputation_history (
    giver_id INTEGER NOT NULL,
    target_id INTEGER NOT NULL,
    change INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    PRIMARY KEY (giver_id, target_id)
);

-- 9. Сейфы бесед с кодом
CREATE TABLE IF NOT EXISTS chat_safes (
    chat_id INTEGER PRIMARY KEY,
    code TEXT NOT NULL,
    bank INTEGER DEFAULT 1000000,
    attempts INTEGER DEFAULT 0,
    last_winner_id INTEGER DEFAULT 0
);

-- 10. Личные заметки и закладки
CREATE TABLE IF NOT EXISTS user_notes (
    user_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    note_text TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, key)
);

-- 11. Напоминания
CREATE TABLE IF NOT EXISTS user_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    chat_id INTEGER NOT NULL,
    remind_at INTEGER NOT NULL,
    text TEXT NOT NULL,
    is_sent INTEGER DEFAULT 0
);

-- 12. Кастомный профиль и био
CREATE TABLE IF NOT EXISTS user_custom_profile (
    user_id INTEGER PRIMARY KEY,
    bio TEXT DEFAULT '',
    badge TEXT DEFAULT '⭐',
    border_color TEXT DEFAULT 'blue'
);

-- 13. Коллекционные карточки
CREATE TABLE IF NOT EXISTS user_cards (
    user_id INTEGER NOT NULL,
    card_id INTEGER NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (user_id, card_id)
);

-- 14. Контракты наемников
CREATE TABLE IF NOT EXISTS user_contracts (
    user_id INTEGER NOT NULL,
    contract_id INTEGER NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    target_count INTEGER NOT NULL DEFAULT 20,
    reward INTEGER NOT NULL DEFAULT 100000,
    is_claimed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, contract_id)
);

-- 15. Снежная лотерея 2026-2027
CREATE TABLE IF NOT EXISTS snow_lottery (
    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    numbers TEXT NOT NULL,
    round_id INTEGER DEFAULT 1,
    created_at INTEGER NOT NULL
);

-- 16. Инвестиционный стейкинг
CREATE TABLE IF NOT EXISTS user_staking (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    percent REAL NOT NULL,
    end_time INTEGER NOT NULL,
    is_collected INTEGER DEFAULT 0
);

-- 17. Новогодние ваучеры 2026-2027
CREATE TABLE IF NOT EXISTS moxxi_vouchers (
    code TEXT PRIMARY KEY,
    creator_id INTEGER NOT NULL,
    reward_coins INTEGER NOT NULL,
    reward_crystals INTEGER NOT NULL,
    activations_max INTEGER NOT NULL,
    activations_used INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS voucher_uses (
    code TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (code, user_id)
);
"""

async def run_migration():
    print(f"Connecting to database at {DB_PATH}...")
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.executescript(SCHEMA_40_SYSTEMS)
        await conn.commit()
    print("✅ All 40 system tables successfully initialized!")

if __name__ == "__main__":
    asyncio.run(run_migration())
