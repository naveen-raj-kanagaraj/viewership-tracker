"""PGC 2026 (owner, 3 Dec: "stop flagging random channels in pgc live, most of them aint streaming"): PUBG's own
regional channels are official; once an official stream has been seen the tracker is on air only while one is live;
titles that say later / tomorrow / training / patch don't count; the stored numbers get the same rules once.
Run: python3 tests/test_pgc_live.py"""
import os, re, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/p.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, store, scene, autoev

events._db(); scene._db()
c = store.main()

rx = autoev.OFFICIAL_RX["PUBG: Battlegrounds"]
for n in ("PUBG Esports", "PUBG Esports APAC", "PUBGEsportsMap", "pubgesportsbra", "PUBG_BATTLEGROUNDS", "PUBG:BATTLEGROUNDS BRA",
          "PUBG: BATTLEGROUNDS Ru", "pubg_battlegroundstr", "PUBG_Taiwan", "PUBG_CIS", "PUBG_BR", "PUBGJAPAN",
          "배틀그라운드 이스포츠", "KRAFTON INDIA ESPORTS"):
    assert re.search(rx, n, re.I), n
for n in ("k1im", "The Last IRONHIDE", "Rex PUBG fan", "PUBG MOBILE", "PUBG Mobile Esports", "배틀그라운드 하이라이트", "pubgidol"):
    assert not re.search(rx, n, re.I), n
print("OFFICIAL NAMES OK")

for t in ("PUBG PC Live - PUBG UNITED 2026 | PUBG Global Championship -Day-2 - Watchparty Later",
          "Tomorrow PUBG Global Championship 2026 🏆 and giveaways Gcoins", "PGC Leavel Training🔴Pubg Pc Live India",
          "ÚJ PATCH CSEKKOLÁS + GCOIN GIVEAWAY😎 | DEC 11-13 CHARITY + PGC WA"):
    assert scene._T_NOT.search(t), t
for t in ("[PGC 2026] Survival Stage Day 1", "PUBG UNITED 2026 Watch Party Survival Stage Day 1 PGC 2026",
          "PGC Day 2 Watch Party | giveaway later", "PUBG Global Championship 2026 - Survival Stage - Day 1"):
    assert not scene._T_NOT.search(t), t
print("NOT NOW TITLES OK")

K = "lp-pgc-2026-4949"
pr = autoev.build({"id": "pubg/PGC", "name": "PGC 2026", "game": "PUBG: Battlegrounds", "url": "", "start": "2026-12-01",
                   "end": "2026-12-13"}, "")
pr["official_rx"] = r"^pubg ?(esports|battlegrounds)|\bkrafton\b"        # the rule it was made with
store.kv_set("auto_presets", {K: pr})
autoev.load()
assert events.PRESETS[K]["official_rx"] == rx                             # load() brings the current rule
store.kv_set("events", {K: events.create(K) and events.events()[K]})
ev = events.get(K)
assert not events.official_seen(ev) and not events.gate_official(ev)      # nothing official seen yet: the scan decides

t0 = 1796212000
streams = [("v_off", "PUBG Esports", "PUBG Global Championship - Survival Stage - Day 1", "official"),
           ("v_kr", "배틀그라운드 이스포츠", "SURVIVAL STAGE DAY 1 | PGC 2026", "watch party"),
           ("twitch:pubg_cis", "PUBG_CIS", "[RU] PGC 2026 | Стадия Выживания | День1", "watch party"),
           ("v_wp", "SniPaul", "PUBG UNITED 2026 | PGC Survival Stage Day 1 WATCHPARTY!", "watch party"),
           ("v_later", "The Last IRONHIDE", "PUBG PC Live - PUBG Global Championship -Day-2 - Watchparty Later", "watch party"),
           ("twitch:k1im", "k1im", "PGC в 14:00 !tg", "watch party")]
for vid, ch, ti, k in streams:
    c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, vid, ch, "", ti, k, t0, t0 + 3600, 0, None))
view = {"v_off": 3000, "v_kr": 7000, "twitch:pubg_cis": 600, "v_wp": 300, "v_later": 10, "twitch:k1im": 500}
for i in range(0, 3600, 2):                    # the broadcast: an hour with everyone live
    ts = t0 + i
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, ts, sum(view.values()), 6, 3000, sum(view.values()) - 3000, 0))
    if i % 30 == 0:
        for vid, v in view.items():
            c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, ts, vid, v))
pre = t0 + 60000                               # next morning: only k1im and the 'Watchparty Later' stream
for i in range(0, 1800, 2):
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, pre + i, 510, 2, 0, 510, 0))
    if i % 30 == 0:
        c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, pre + i, "twitch:k1im", 500))
        c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, pre + i, "v_later", 10))
c.commit()

events._OFFSEEN.clear()                                                   # (cached for 5 minutes)
assert events.official_seen(ev) and events.gate_official(ev)             # PUBG Esports was counted: official needed now

out = events.official_cleanup_once(ev)
assert set(out["relabeled"]) == {"v_kr", "twitch:pubg_cis"} and out["dropped"] == ["v_later"], out
assert out["readings_without_official"] == 900, out
kinds = dict(c.execute("SELECT vid, kind FROM ev_streams WHERE event=?", (K,)).fetchall())
assert kinds["v_kr"] == kinds["twitch:pubg_cis"] == "official" and "v_later" not in kinds and kinds["v_wp"] == "watch party", kinds
tot, off, wat, live = c.execute("SELECT total, official, watch, live FROM ev_ticks WHERE event=? AND ts=?", (K, t0 + 600)).fetchone()
assert (tot, off, wat, live) == (11400, 10600, 800, 5), (tot, off, wat, live)
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=? AND ts>=?", (K, pre)).fetchone()[0] == 0
assert c.execute("SELECT COUNT(*) FROM ev_samples WHERE event=? AND ts>=?", (K, pre)).fetchone()[0] == 0
assert events.official_cleanup_once(ev) == {}                              # once
print("PGC CLEAN-UP OK")

# from now on: no official stream live, nothing is recorded and the tracker isn't live
events._LIVE[K] = {"twitch:k1im": {"vid": "twitch:k1im", "channel": "k1im", "title": "PGC в 14:00", "kind": "watch party",
                                   "viewers": 500, "platform": "twitch"}}
events._FAST[K] = {"twitch:k1im": {"viewers": 500, "ts": time.time(), "misses": 0}}
r = events.fast_tick(ev)
assert r.get("official_live") is False, r
n0 = c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0]
assert n0 == 1800, n0
print("NO OFFICIAL, NOT LIVE OK")
