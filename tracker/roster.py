"""The Revenant XSpark (RNTX) roster (owner, 29 Dec: "add this to our tracker. and from now on track all of them").
Always followed, whatever the lists in the database say: daily stats, live viewers on every scan (YouTube: feeds read
in full and first in line, scene.yt_watch_once; Kick: scene.ALWAYS), and marked Indian (overrides.get). Before this, 98 of
their 230 December YouTube streams had no viewer counts: the scan read only a feed's 4 newest videos, so a stream
followed by Shorts was never seen, and small channels came last in the 400 it watches."""
import time

YOUTUBE = {
    "UCMSOHyGYlXiXKWqWF2uv4SA": "Sensei",
    "UCvxfyl1I7B9LRrhwlpZ9EKw": "Punk",
    "UCNs1QCT8hy7HfHVkADe5Zvg": "Ninja",
    "UCSYPZzljsjNTtIic_OITqOA": "Spraygod",
    "UC8hC8IiPQKqAtumygtT4Mpw": "Tracegod",
    "UC19e9GeBjZhYkrLaavUolzg": "Pain",
    "UCTqCRtpNGHviWEL0FSZ66Tg": "Shadow",
    "UCYxMATvBqKQx7utYcYK3waA": "Scout",
    "UCbTOgDRbAA5qTQosHM7DjVg": "Kaash Plays",
    "UCfLuT3JwLx8rvHjHfTymekw": "Triggered Insaan",
    "UCFwKgzKe-EdTz83r6wzhmOw": "Live Insaan",
    "UC2ue0PuRZwRHPfp2rQfQpdw": "Nischay Malhan Reacts",
    "UCgsWayzDGwj9CclwicO_R3w": "UnGraduate Gamer",
    "UCV2w59Kxt8ZKKxCWJCAcPww": "Vanshaj",
    "UC-toBXJuoumnoRFK26Vvs8Q": "Alpha Clasher",
    "UCNYFkd4KhIA64QGuHx64N0A": "Ruchika Rathore",
    "UC8pVSDbDpITTiPovuygOn8Q": "Ghatak",
    "UCwOK4HH6H2UpFtkPsi6B3-g": "Shagun",
    "UCqQfK7YxUCmIWu4hl_Qv74g": "Xyaa",
    "UCsc_lhwW2wPpmyjDPHqbYlQ": "Neyoo",
    "UCN3S-GAmJTcdAh7LZjg3jHQ": "Bitty",
    "UCwBhvRQS79rGalJtAhCbIPQ": "Mogambo",
    "UCHiJeGffXKqzJVcRa6CKytQ": "Pardhan",
    "UCe1Ua_aOhOD4cDCVfJHOaYQ": "Hastar",
    "UCkFdBzdJMkc8nWPBpyDigQQ": "Kiwi",
    "UCRLTsuCNjsZ32sTkyy_XUMQ": "W Max",
    "UChpNPWoPmhU9C1z_P1t0IxA": "Adit",
    "UCBDNl724M3qWtXZ0mWLuYqw": "ABHI9AV",
    "UC98qr27hACJlgWQCeygAzFg": "Sardarjiyt",
    "UCq5nZMIsUfKKxOsOfmEamLw": "Spero",
    "UCdF1KvMaZi8fKllGOqpT_qA": "Aayushkya",
    "UCCquGEhdJB2bY1M23F81qpw": "Kushal",
    "UC2xwGIxLvtRU_6JzOFqDpGg": "Harshit",
    "UCKFqPESkHAeui9KWqYbSzpg": "Armaan.fuzbol",
    "UCt5sfFkrXrDipk88JgCcyfg": "Kavvaie",
    "UCYaYBvEDMrvr02_eUKVb-6A": "Sam999",
    "UCznVxDjmtbFvbZA8ckMqIlQ": "BrownVoid",
    "UC7YRCjUIFn6hkY1FPK24kLQ": "DevilDeez",
    "UCxWBfIj5wLntdoUW0QeN27g": "Salty",
    "UCYMO54DWomt06BGPDrXKamA": "Nura",
    "UCjaMUAoAnydpqpYAKZOeAqg": "Jenny",
    "UCjLumIQw1aUbM4Nqur3PMmw": "Parag",
    "UCn97bVON6-u605Q80QYA88w": "Mimo",
}
# devildeez and paraggaur: quiet since November, kept so a comeback is counted from its first stream
KICK = ["sensei", "kaashplays", "vanshajsingh", "ungraduategamer", "alphaclasher", "ghatakofficial", "xyaa", "neyoo_gaming",
        "mogambo", "pardhan", "hastar", "kiwishio", "aditminocha", "abhi9av", "sardarjiyt", "aayushkya", "kushalmahajan",
        "armaan_fuzbol", "ninjajod", "devildeez", "paraggaur"]
_ST = {"at": 0.0}


def sids() -> set:
    return {"yt:" + c for c in YOUTUBE} | {"kick:" + k for k in KICK}


def ensure(now: float = None) -> int:
    """Every roster channel is in sc_channels, followed and Indian (once an hour; writes only what is missing)."""
    now = now or time.time()
    if now - _ST["at"] < 3600:
        return 0
    _ST["at"] = now
    from tracker import overrides, scene, store
    rows = [("yt:" + c, "youtube", n, f"https://www.youtube.com/channel/{c}") for c, n in YOUTUBE.items()] + \
           [("kick:" + k, "kick", k, f"https://kick.com/{k}") for k in KICK]
    no = overrides.not_india()
    with store.reading():
        have = {r[0]: (r[1], r[2]) for r in scene._db().execute(
            f"SELECT sid, COALESCE(tracked,0), COALESCE(india,0) FROM sc_channels WHERE sid IN ({','.join('?' * len(rows))})", [r[0] for r in rows])}
    new = [r for r in rows if r[0] not in have]
    fix = [r[0] for r in rows if r[0] in have and (not have[r[0]][0] or (not have[r[0]][1] and r[0] not in no))]
    if not new and not fix:
        return 0
    with store._lock:
        c = scene._db()
        c.executemany("""INSERT OR IGNORE INTO sc_channels (sid, platform, name, url, logo, first_seen, last_live, title, game, tracked, india)
                         VALUES (?,?,?,?,'',?,NULL,'','',1,1)""", [(*r, now) for r in new])
        c.executemany("UPDATE sc_channels SET tracked=1, india=CASE WHEN ? THEN india ELSE 1 END WHERE sid=?", [(int(s in no), s) for s in fix])
        c.commit()
    return len(new) + len(fix)
