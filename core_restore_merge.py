"""Автоматическое восстановление и объединение балансов, уровней и бизнесов 22 и 03 числа.

Создано для безупречного восстановления всех игроков при миграции на хостинге.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger("moxxibot.restore_merge")

MERGED_USERS: dict[int, tuple[str, str, int]] = {5253562370: ('SvetochkaSvetlana777', 'Svetlana', 2000), 1391217157: ('', 'Игрок 1391217157', 2000), 8398927878: ('prettyboybeatz', 'NH', 1028), 8982242312: ('', 'Liqwid', 2156), 8873003532: ('Mity_g', 'Дима', 10512425260), 6815993870: ('D19_2244', 'ЛаНдЫш)', 2024), 8088110094: ('Angel7Death', 'Angel', 2480), 7922988048: ('', 'Владимир', 2004), 8602801170: ('ebashy_legitno', 'spl444sh | 1rev', 1000), 5435086355: ('vedernikov_88', 'Игорь', 2002), 8359311381: ('Kot_ccl', 'Николай', 2018), 8599553558: ('lyapks', 'M I L A', 2000), 1437987358: ('lixgit', 'Женя', 2328), 7732821025: ('Lopata_3939', '(:', 1000), 5610878001: ('Mashka21_M', 'Машка🎀', 3636), 2067748405: ('Slaymic1', 'Слаймик', 2000), 7543029314: ('BAGABOOM1', 'ᅠ ︎ ︎ ︎︎ᅠ ︎ ︎ ︎︎ᅠ ︎ ︎ ︎︎ᅠ ︎ ︎ ︎︎ᅠ ︎ ︎ ︎︎ᅠ ︎ ︎ ︎︎ᅠ ︎ ︎ᅠ ︎', 2000), 7857287235: ('Lucckky9873', 'DED Masom', 2000), 6762263622: ('Vipkamly', '@Vipkamly', 1024), 412204103: ('KseniaRus23', 'Ksy', 2000), 1424220234: ('KVvasss', 'KVAS', 2000), 5087789644: ('GRESHNIK_1905', 'Саня', 2000), 8382474317: ('Yegor11111', 'Yegor', 1000), 8690609744: ('Wkkd_kd', 'Yoru', 1000), 8094060116: ('Bazikaaa12', 'wq', 2000), 8785141847: ('Zrg_eg', 'Sana', 2016), 5146381403: ('sworowsky', 'سفوروفسكي', 1431007273), 8412527198: ('', 'Simba', 2636), 1427332203: ('Slim25a', 'Slim', 2000), 5095460463: ('Tamik0707p', 'Тамик00', 44260), 6387343996: ('Makar17_ma', '𝓜𝓪𝓴𝓪𝓻', 1004), 7856278653: ('saha3630D', 'ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤBeak Je', 2000), 8522227325: ('OxpaHHuk_LOW_Ta6a_2', 'OxpaHHuk_LOW_Ta6a', 1000), 8776596098: ('Sanina24_7', 'С̶А̶Н̶', 1020), 1712341124: ('NeonYd_Official', 'NeonYT', 2000), 8011817604: ('dabullarrr', 'Dabullarrr xxxx', 2808), 8052819077: ('Skr1nyyy_ww', 'Skr1nyyy', 2142), 5773385353: ('', 'кирюшка', 1000), 1477060747: ('Lyuba128', '~Lyubov ~', 162), 5592994967: ('rvvven', 'wenn', 2000), 8414593175: ('killedlegions', 'Фортуна', 1244), 8926261913: ('rusik_tm', 'РУСИК', 2352), 5365717147: ('kriswqb', '𝕶𝖗𝖎𝖘𝖙𝖎𝖓𝖆', 5096), 8092562076: ('Bandits_121', 'ℬ𝒶𝓃𝒹𝒾𝓉𝓈🔥😈', 2022), 7166379165: ('Mentosvial', 'Prettxd', 2000), 8279743137: ('zlodei_mb', '_trener_', 2028), 8154874537: ('UaAlbert', 'ALBERT(UA)', 2012), 7378666159: ('trent3578', 'Дмитрий', 2000), 5304633523: ('Darkjd123', 'Дарья', 2024), 8230992567: ('ZAKAT69K', 'ZakatLegends', 2396), 5966627511: ('Egorpppii', 'Егорик чикса', 1014), 8545937596: ('moxxichat_bot', 'MOXXI', 0), 1860723399: ('rrrrrrrrvks', 'James_Heaven', 2000), 8463118546: ('Sykyna08', 'Сукуна', 2000), 8631638229: ('', 'F4Baʟyツ', 3398097872), 6495923938: ('tatares', 'tatar', 1000), 7711391977: ('Saszii', 'Саззи', 2264), 7224614638: ('Danya_Kazino', '𝕃𝕦𝕕𝕠𝕞𝕒𝕟 🇮🇹 🇧🇾 🤙', 68), 5998340335: ('roxuze', 'привязанность', 1006), 6664696561: ('prosta_sakura', 'Просто Сакура -_-', 2032), 1174898930: ('Saha265', 'Саша', 24852), 7602569969: ('hoshinotera0', 'Денис', 2000), 8797348087: ('pridnen', '\uf8ffФеймовый', 2016), 8805839101: ('itstolib', 'TRRST', 2000), 7983826175: ('hellish_boli', 'Melonchik', 2000), 51654027521: ('', 'Игрок 51654027521', 1000), 7718744327: ('Strawberry14_2002', '💖🌸Клубничка🌸💖', 2000), 1464936209: ('S_o_F_i_a_SB', 'Ss', 2000), 1675000605: ('Zara89p', 'Виктория', 2000), 7206083360: ('n1wels', 'n1wels', 1002), 7950528296: ('', 'Игрок 7950528296', 2000), 1788518698: ('', 'депутат', 2000), 5104478714: ('kil_014', 'ПростоНик', 228058), 5817496375: ('FainNiki', 'Падаван', 2048), 5955897143: ('sneik132', 'Sssss🔥', 1501216), 6487038263: ('xasyma', '😵\u200d', 4948), 8484602686: ('HYDRA_DEFNET', 'HYDRA', 72), 8410518850: ('user974339', '🦍', 2452), 5022499651: ('Bzogsecret', '︎', 2140), 7320808268: ('Bfbdmr', 'ABSOLUTE', 1006), 52065454427: ('', 'Игрок 52065454427', 2000), 2077697373: ('kuy_muy', 'kuyy', 2028), 5024844130: ('tanyuschkassss', '♥*♡∞𝙏𝙖𝙩𝙮𝙖𝙣𝙘𝙝𝙞𝙠∞♡*♥', 2350), 8410243431: ('Malaya_0_2', 'ʚ♡🅲🅾🅷🅷🅰🆈🅰♡ɞ', 913590), 51816167276: ('', 'Игрок 51816167276', 2000), 7971311981: ('Foma_159rys', '𝙕𝙀𝙑𝘼𝙆𝘼', 36738), 6799409526: ('', 'Maksik', 2004), 7455696247: ('Den_1287', 'Drozdovich Denis', 10852936565), 52486505336: ('', 'Игрок 52486505336', 2000), 8469716858: ('vrytle', 'Добряк', 2000), 1308807048: ('Alja_03', 'Алеся Алексеевна', 2000), 5267621771: ('APECTOBAH_3A_MAXIHACII', '✟', 1670), 578878863: ('frlvn', '.', 1122), 6106364304: ('denis7187', 'Denis', 2000), 8036974481: ('', 'Фанат', 730264), 6915723670: ('SWIZY_12', '『ʟᴏɴ』swiz', 1014), 8297844640: ('Kaktys6390', 'Kaktys6390', 375954), 5844650916: ('DiSkoro', 'Дима', 1000), 6592023977: ('L_I_ZAVETKA', '✃𝐿𝒾𝓏𝒶𝓋𝑒𝓉𝒶 ✁', 241967764), 51717685174: ('', 'Игрок 51717685174', 2000), 7059387320: ('BABAY0005', 'Бабай', 2000), 7951176633: ('llegal1337', 'j0(x);', 2000), 7962398654: ('Saxorok34', '❤️MissBiTAMiNka❤️', 2010), 8011640771: ('username01337', 'hacker', 2000), 8063198664: ('Den9046', 'Denis', 2000), 8563918283: ('Lis_Lisen', 'LORD LIS', 2000), 5982260684: ('nebesnui2', '#лунныйПризрак', 2174), 8469760461: ('Tamik0770', 'Тамик00', 2000), 8594429390: ('Sadvnl', 'Дании73', 1438543538), 682842064: ('Ksyxa0201', 'D乇尺ZK卂ㄚ卂', 2000), 2011523032: ('Malaya547', '𝙲𝙾𝙷𝙷𝙰𝚢𝚊🦋', 1079), 8499167705: ('', 'EGA', 2052), 1985669609: ('nulevoy12', 'white', 1036), 8769226221: ('Elo4ka_metro', '[ZRG] Elo4ka', 2000), 7523153390: ('vladimir2025f', '23angel23', 2000), 7400135663: ('Artem0763', 'Артём', 2000), 5702088178: ('TRYBA_52', 'TRYBA👺', 1000), 5975794676: ('timyr173', '-', 23915744), 7925927418: ('Luv_morfi', '𝕱𝕺𝕽𝖅𝕰𝕹', 2000), 8458156539: ('', 'Dimon', 1000), 5265426942: ('Terroristatt', '𝕻𝖗𝖔𝖛𝖔𝖐𝖆𝖙𝖔𝖗', 16), 6546403839: ('Avakadik224477', '🥑АВОКАДИК🥑', 3697687143)}

MERGED_STATS: dict[int, tuple[int, int, int]] = {6546403839: (658, 658, 342), 6592023977: (2541, 485, 89), 7455696247: (1389, 378, 204), 8594429390: (608, 608, 302), 8631638229: (1393, 1393, 741), 8873003532: (2150, 2150, 305), 1174898930: (735, 103, 27), 1477060747: (141, 1, 0), 5365717147: (381, 5, 2), 5610878001: (2364, 1, 0), 7224614638: (528, 11, 3), 8297844640: (2235, 24, 6), 8410243431: (3921, 38, 15), 8412527198: (1020, 25, 14), 8414593175: (1902, 1, 0), 8484602686: (246, 5, 0), 5146381403: (2690, 2690, 1340), 5265426942: (96, 28, 11), 5267621771: (22, 22, 10), 5955897143: (834, 5, 2), 5975794676: (1746, 94, 21), 8398927878: (90, 90, 15), 8982242312: (168, 168, 28), 6815993870: (18, 18, 3), 8088110094: (462, 462, 77), 7922988048: (3, 3, 1), 5435086355: (3, 3, 1), 8359311381: (18, 18, 3), 1437987358: (327, 327, 54), 6762263622: (42, 42, 7), 8785141847: (30, 30, 5), 6387343996: (9, 9, 1), 8776596098: (30, 30, 5), 8011817604: (1056, 1056, 176), 8052819077: (240, 240, 40), 8926261913: (483, 483, 80), 8092562076: (24, 24, 4), 8279743137: (39, 39, 6), 8154874537: (27, 27, 4), 5304633523: (21, 21, 3), 8230992567: (510, 510, 85), 5966627511: (24, 24, 4), 7711391977: (405, 405, 67), 5998340335: (9, 9, 1), 6664696561: (54, 54, 9), 8797348087: (27, 27, 4), 7206083360: (3, 3, 1), 5104478714: (6, 6, 1), 5817496375: (45, 45, 7), 6487038263: (1422, 1422, 237), 8410518850: (225, 225, 37), 5022499651: (174, 174, 29), 7320808268: (21, 21, 3), 2077697373: (27, 27, 4), 5024844130: (60, 60, 10), 7971311981: (273, 273, 45), 6799409526: (6, 6, 1), 578878863: (360, 360, 60), 8036974481: (126, 126, 21), 6915723670: (27, 27, 4), 7962398654: (9, 9, 1), 5982260684: (180, 180, 30), 2011523032: (57, 57, 9), 8499167705: (48, 48, 8), 1985669609: (84, 84, 14)}

MERGED_BIZ: list[tuple[int, str, int]] = [(6546403839, 'farm', 1), (6546403839, 'cafe', 1), (8594429390, 'farm', 1), (8594429390, 'cafe', 1), (6592023977, 'farm', 1), (6592023977, 'cafe', 1), (7455696247, 'farm', 1), (7455696247, 'cafe', 1), (7455696247, 'house', 1), (7455696247, 'autoservice', 1), (7455696247, 'factory', 1), (7455696247, 'pizzeria', 1), (8631638229, 'farm', 1), (8631638229, 'cafe', 1), (8873003532, 'autoservice', 1), (8873003532, 'house', 1), (8873003532, 'cafe', 1), (8873003532, 'farm', 1), (8631638229, 'house', 1), (8631638229, 'autoservice', 1), (8594429390, 'autoservice', 1), (8631638229, 'factory', 1), (8631638229, 'pizzeria', 1), (6546403839, 'house', 1), (6546403839, 'autoservice', 1), (8631638229, 'mall', 1), (8631638229, 'port', 1), (6546403839, 'factory', 1), (6546403839, 'pizzeria', 1), (8873003532, 'pizzeria', 1), (8873003532, 'factory', 1), (8873003532, 'skyscraper', 1), (8873003532, 'mine', 1), (8873003532, 'port', 1), (8873003532, 'mall', 1), (8594429390, 'house', 1), (8594429390, 'factory', 1), (8297844640, 'farm', 1), (8297844640, 'cafe', 1), (6592023977, 'house', 1), (6592023977, 'autoservice', 1), (6592023977, 'factory', 1), (6592023977, 'pizzeria', 1), (6592023977, 'mall', 1), (6592023977, 'port', 1), (6592023977, 'mine', 1), (6592023977, 'skyscraper', 1), (8594429390, 'pizzeria', 1), (8594429390, 'mall', 1), (8594429390, 'port', 1), (8594429390, 'mine', 1), (8594429390, 'skyscraper', 1), (6546403839, 'mall', 1), (6546403839, 'port', 1), (8410243431, 'farm', 1), (8410243431, 'cafe', 1), (8631638229, 'mine', 1), (8631638229, 'skyscraper', 1), (1174898930, 'cafe', 1), (8412527198, 'farm', 1), (8412527198, 'cafe', 1), (8412527198, 'pizzeria', 1), (8873003532, 'power', 1), (8873003532, 'airline', 1), (8412527198, 'house', 1), (8412527198, 'autoservice', 1), (8873003532, 'rig', 1), (8412527198, 'factory', 1), (8873003532, 'biolab', 1), (8873003532, 'space', 1), (6592023977, 'power', 1), (8873003532, 'starlink', 1), (6592023977, 'airline', 1), (8873003532, 'bank', 1), (1174898930, 'autoservice', 1), (8410243431, 'port', 1), (8297844640, 'house', 1), (8297844640, 'autoservice', 1), (8873003532, 'moon', 1), (6592023977, 'rig', 1), (8410243431, 'house', 1), (8410243431, 'autoservice', 1), (8631638229, 'power', 1), (8631638229, 'airline', 1), (8410243431, 'factory', 1), (8410243431, 'pizzeria', 1), (1174898930, 'pizzeria', 1), (1174898930, 'mall', 1), (1174898930, 'port', 1), (8631638229, 'rig', 1), (1174898930, 'mine', 1), (1174898930, 'skyscraper', 1), (7455696247, 'mall', 1), (6592023977, 'biolab', 1), (7455696247, 'port', 1), (7455696247, 'mine', 1), (7455696247, 'skyscraper', 1), (6546403839, 'mine', 1), (6546403839, 'skyscraper', 1), (6546403839, 'power', 1), (6546403839, 'airline', 1), (5975794676, 'farm', 1), (5975794676, 'cafe', 1), (5975794676, 'house', 1), (5975794676, 'autoservice', 1), (8594429390, 'power', 1), (8594429390, 'airline', 1), (8594429390, 'rig', 1), (5975794676, 'pizzeria', 1), (5975794676, 'factory', 1), (8631638229, 'biolab', 1), (8594429390, 'biolab', 1), (5267621771, 'house', 1), (5267621771, 'farm', 1), (6546403839, 'rig', 1), (5975794676, 'mall', 1), (5975794676, 'port', 1), (8631638229, 'space', 1), (8594429390, 'space', 1), (8631638229, 'starlink', 1), (8631638229, 'bank', 1), (5146381403, 'farm', 1), (5146381403, 'autoservice', 1), (5146381403, 'house', 1), (5146381403, 'cafe', 1), (5146381403, 'factory', 1), (5146381403, 'pizzeria', 1), (5146381403, 'mall', 1), (5146381403, 'port', 1), (5146381403, 'mine', 1), (5146381403, 'skyscraper', 1), (5146381403, 'power', 1), (5146381403, 'airline', 1), (5146381403, 'rig', 1), (6546403839, 'biolab', 1), (5975794676, 'mine', 1), (5975794676, 'skyscraper', 1), (5146381403, 'biolab', 1), (5146381403, 'starlink', 1), (5146381403, 'bank', 1), (5146381403, 'moon', 1), (6546403839, 'space', 1), (5146381403, 'asteroid', 1), (8631638229, 'moon', 1), (8873003532, 'orbital', 1)]


async def transfer_account(old_uid: int, new_uid: int, *, db_mod=None, fallback_pozitiv: bool = False) -> dict:
    """Переносит все активы, бизнесы, апгрейды, снежинки, баланс и профиль с old_uid на new_uid и удаляет old_uid."""
    import db as _default_db
    db = db_mod or _default_db
    now = int(time.time())
    MAX_SQL_INT = 9_223_372_036_854_775_807

    old_u = await db.fetchone("SELECT * FROM users WHERE user_id=?", (old_uid,))
    new_u = await db.fetchone("SELECT * FROM users WHERE user_id=?", (new_uid,))
    if not old_u and not fallback_pozitiv:
        return {"transferred": False, "reason": "old_user_not_found"}

    if not new_u:
        uname = (old_u["username"] if old_u else None)
        fname = (old_u["first_name"] if old_u else "Pozitiv26") or "Игрок"
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, balance, balance_big, created_at) "
            "VALUES (?, ?, ?, 0, '0', ?)",
            (new_uid, uname, fname, now),
        )
        new_u = await db.fetchone("SELECT * FROM users WHERE user_id=?", (new_uid,))

    # Значения old_uid (или эталонный снимок от 19.12 10:50 если старый акк уже удалён)
    def _big_bal(u) -> int:
        if not u:
            return 0
        bb = str(u.get("balance_big") or "").strip()
        if bb and bb.lstrip("-").isdigit():
            return max(int(u.get("balance") or 0), int(bb))
        return int(u.get("balance") or 0)

    if old_u:
        old_bal = _big_bal(old_u)
        old_bank = int(old_u.get("bank") or 0)
        old_xp = int(old_u.get("xp") or 0)
        old_rep = int(old_u.get("rep") or 0)
        old_msgs = int(old_u.get("messages") or 0)
        old_grams = int(old_u.get("grams") or 0)
        old_coins = int(old_u.get("coins") or 0)
        old_crys = int(old_u.get("crystals") or 0)
        old_sf = int(old_u.get("snowflakes") or 0)
    else:
        old_bal, old_bank, old_xp, old_rep, old_msgs = 7_267_969, 0, 63, 0, 21
        old_grams, old_coins, old_crys, old_sf = 0, 0, 0, 99

    new_bal = old_bal if old_bal > 0 else _big_bal(new_u)
    bal_sql = min(MAX_SQL_INT, max(0, new_bal))
    await db.execute(
        "UPDATE users SET balance=?, balance_big=?, bank=bank+?, xp=xp+?, rep=rep+?, messages=messages+?, "
        "grams=grams+?, coins=coins+?, crystals=crystals+?, snowflakes=snowflakes+? WHERE user_id=?",
        (bal_sql, str(new_bal), old_bank, old_xp, old_rep, old_msgs, old_grams, old_coins, old_crys, old_sf, new_uid),
    )

    # Бизнесы и апгрейды
    biz_rows = await db.fetchall("SELECT biz_key, count, last_collect, purchased_at FROM user_businesses WHERE user_id=?", (old_uid,))
    if not biz_rows and fallback_pozitiv:
        biz_rows = [
            {"biz_key": k, "count": 1, "last_collect": now, "purchased_at": now}
            for k in ("farm", "cafe", "house", "autoservice")
        ]
    for br in biz_rows:
        await db.execute(
            "INSERT INTO user_businesses (user_id, biz_key, count, last_collect, purchased_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id, biz_key) DO UPDATE SET count=MAX(count, excluded.count)",
            (new_uid, br["biz_key"], int(br["count"] or 1), int(br["last_collect"] or now), int(br["purchased_at"] or now)),
        )

    upg_rows = await db.fetchall("SELECT biz_key, level FROM business_upgrades WHERE user_id=?", (old_uid,))
    if not upg_rows and fallback_pozitiv:
        upg_rows = [{"biz_key": k, "level": 5} for k in ("farm", "cafe", "house", "autoservice")]
    for ur in upg_rows:
        await db.execute(
            "INSERT INTO business_upgrades (user_id, biz_key, level) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, biz_key) DO UPDATE SET level=MAX(level, excluded.level)",
            (new_uid, ur["biz_key"], int(ur["level"] or 1)),
        )

    # Игровая статистика (XP, победы), инвентарь, машины, питомцы, стрики, статистика в чатах
    old_gs = await db.fetchone("SELECT xp, games_played, games_won FROM game_stats WHERE user_id=?", (old_uid,))
    if not old_gs and fallback_pozitiv:
        old_gs = {"xp": 22, "games_played": 22, "games_won": 3}
    if old_gs:
        await db.execute(
            "INSERT INTO game_stats (user_id, xp, games_played, games_won) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET xp=xp+excluded.xp, games_played=games_played+excluded.games_played, games_won=games_won+excluded.games_won",
            (new_uid, int(old_gs["xp"] or 0), int(old_gs["games_played"] or 0), int(old_gs["games_won"] or 0)),
        )
    for tbl in ("user_inventory", "user_cars", "user_pets", "user_jobs", "user_achievements"):
        try:
            await db.execute(f"UPDATE OR IGNORE {tbl} SET user_id=? WHERE user_id=?", (new_uid, old_uid))
        except Exception:
            pass
    old_ds = await db.fetchone("SELECT streak, max_streak, last_ts FROM daily_streaks WHERE user_id=?", (old_uid,))
    if old_ds:
        await db.execute(
            "INSERT INTO daily_streaks (user_id, streak, max_streak, last_ts) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET streak=MAX(streak, excluded.streak), max_streak=MAX(max_streak, excluded.max_streak)",
            (new_uid, int(old_ds["streak"] or 0), int(old_ds["max_streak"] or 0), int(old_ds["last_ts"] or 0)),
        )
    for cs in await db.fetchall("SELECT chat_id, messages, xp, last_seen FROM chat_stats WHERE user_id=?", (old_uid,)):
        await db.execute(
            "INSERT INTO chat_stats (chat_id, user_id, messages, xp, last_seen) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(chat_id, user_id) DO UPDATE SET messages=messages+excluded.messages, xp=xp+excluded.xp, last_seen=MAX(last_seen, excluded.last_seen)",
            (cs["chat_id"], new_uid, int(cs["messages"] or 0), int(cs["xp"] or 0), int(cs["last_seen"] or 0)),
        )
    for dc in await db.fetchall("SELECT cmd_key, discovered_at FROM user_discovered_commands WHERE user_id=?", (old_uid,)):
        await db.execute(
            "INSERT OR IGNORE INTO user_discovered_commands (user_id, cmd_key, discovered_at) VALUES (?, ?, ?)",
            (new_uid, dc["cmd_key"], dc["discovered_at"]),
        )

    # Полное удаление старого аккаунта old_uid
    for del_tbl in (
        "user_businesses", "business_upgrades", "game_stats", "user_inventory",
        "user_cars", "user_pets", "user_jobs", "user_achievements", "daily_streaks",
        "daily_stats", "daily_user_activity", "cooldowns", "relations",
        "profiles", "chat_profiles", "chat_stats", "chat_members",
        "first_seen", "user_discovered_commands", "users",
    ):
        try:
            await db.execute(f"DELETE FROM {del_tbl} WHERE user_id=?", (old_uid,))
        except Exception:
            pass

    return {"transferred": True, "old_uid": old_uid, "new_uid": new_uid, "new_bal": new_bal, "biz_moved": len(biz_rows)}


async def apply_pozitiv26_transfer() -> dict:
    """Одноразовый перенос POZITIV26 (5163011710) -> новый аккаунт Pozitiv26 (9067554097)."""
    import db
    if await db.get_setting(0, "merge_pozitiv26_applied", "0") == "1":
        return {"applied": False}
    res = await transfer_account(5163011710, 9067554097, db_mod=db, fallback_pozitiv=True)
    await db.set_setting(0, "merge_pozitiv26_applied", "1")
    log.info("✅ Автоперенос POZITIV26 (5163011710 -> 9067554097): %s", res)
    return {"applied": True, **res}


async def apply_full_merge(force: bool = False) -> dict:
    """Применяет полное объединение балансов, уровней XP и бизнесов."""
    import db

    await apply_pozitiv26_transfer()

    if not force:
        done = await db.get_setting(0, "merge_22_03_applied", "0")
        if done == "1":
            return {"applied": False, "reason": "already_applied"}

    log.info("Запуск объединения баз 22 и 03 числа...")
    now = int(time.time())
    users_updated = 0
    stats_updated = 0
    biz_updated = 0

    # 1. Восстанавливаем балансы пользователей
    for uid, (uname, fname, bal) in MERGED_USERS.items():
        row = await db.fetchone("SELECT balance FROM users WHERE user_id=?", (uid,))
        if row:
            cur_b = row["balance"]
            # Пользователь просил: соединить 22 и 03, не затирать больший баланс
            new_b = max(cur_b, bal)
            await db.execute(
                "UPDATE users SET balance=?, username=COALESCE(NULLIF(username,''),?), first_name=COALESCE(NULLIF(first_name,''),?) WHERE user_id=?",
                (new_b, uname, fname, uid)
            )
            users_updated += 1
        else:
            await db.execute(
                "INSERT INTO users (user_id, username, first_name, balance, bank, xp, rep, messages, grams, created_at) "
                "VALUES (?, ?, ?, ?, 0, 100, 0, 0, 0, ?)",
                (uid, uname, fname, bal, now)
            )
            users_updated += 1

    # 2. Восстанавливаем игровой уровень и опыт XP (game_stats)
    for uid, (xp, played, won) in MERGED_STATS.items():
        await db.execute(
            "INSERT INTO game_stats (user_id, xp, games_played, games_won) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET xp=MAX(xp, excluded.xp), games_played=MAX(games_played, excluded.games_played), games_won=MAX(games_won, excluded.games_won)",
            (uid, xp, played, won)
        )
        stats_updated += 1

    # 3. Восстанавливаем все предприятия
    for uid, bkey, cnt in MERGED_BIZ:
        await db.execute(
            "INSERT INTO user_businesses (user_id, biz_key, count, last_collect) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, biz_key) DO UPDATE SET count=MAX(count, excluded.count)",
            (uid, bkey, cnt, now)
        )
        biz_updated += 1

    await db.set_setting(0, "merge_22_03_applied", "1")
    log.info("Объединение успешно завершено: %d пользователей, %d статов, %d бизнесов", users_updated, stats_updated, biz_updated)

    return {
        "applied": True,
        "users_updated": users_updated,
        "stats_updated": stats_updated,
        "biz_updated": biz_updated
    }
