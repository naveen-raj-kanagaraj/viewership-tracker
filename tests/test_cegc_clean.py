"""CEGC clean-up: a day without a CEGC broadcast goes, readings outside the broadcast go, YouTube streams titled for
another event go, Kick channels with no BGMI that day go; totals lose them at each moment; nothing is lost."""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/c.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, events, scene, cegcclean
events._db(); scene._db()
K = "cegc"
d1 = cegcclean._bounds("2026-11-29")[0]      # broadcast 14:00-17:00 IST, PMGC watch party at 21:00
d2 = cegcclean._bounds("2026-12-06")[0]      # no CEGC broadcast
S = [("kick:skyesports", "skyesports", "CEGC 2026 - Day 3", "official"),
     ("kick:lolzzzgaming", "lolzzzgaming", "CEGC WATCHPARTY", "watch party"),
     ("kick:sharkshe", "sharkshe", "CEGC WATCHPARTY", "watch party"),          # streamed Just Chatting that day
     ("kick:mrspikeyt", "mrspikeyt", "CEGC WATCHPARTY", "watch party"),        # filed under PUBG Mobile: stays
     ("abcdefghijk", "Snax Gaming", "PMGC 2026 | GROUP GREEN DAY 1 - WATCHPARTY WITH SNAX", "watch party")]
with store._lock:
    c = store.conn()
    for vid, ch, title, kind in S:
        c.execute("INSERT INTO ev_streams (event, vid, channel, title, kind, peak) VALUES (?,?,?,?,?,0)", (K, vid, ch, title, kind))
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-11-29','kick:lolzzzgaming','BGMI',900)")
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-11-29','kick:sharkshe','Just Chatting',500)")
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-11-29','kick:mrspikeyt','PUBG Mobile',100)")
    for h in range(14 * 3600, 17 * 3600, 30):                       # the broadcast
        t = d1 + h
        c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [(K, t, "kick:skyesports", 5000), (K, t, "kick:lolzzzgaming", 3000),
                                                                (K, t, "kick:sharkshe", 400), (K, t, "kick:mrspikeyt", 100)])
        c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, t, 8500, 4, 5000, 3500, 0))
    for h in range(21 * 3600, 22 * 3600, 30):                       # PMGC in the evening
        t = d1 + h
        c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [(K, t, "abcdefghijk", 68000), (K, t, "kick:lolzzzgaming", 9000)])
        c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, t, 77000, 2, 0, 77000, 0))
    for h in range(18 * 3600, 19 * 3600, 30):
        t = d2 + h
        c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [(K, t, "kick:skyesports", 10), (K, t, "kick:lolzzzgaming", 6000)])
        c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, t, 6010, 2, 10, 6000, 0))
    c.commit()
s = cegcclean.plan(K)
a, b = s["days"]
assert a["day"] == "2026-11-29" and a["peak_before"] == 77000 and a["peak_after"] == 8100, a
assert a["split_after"] == {"official": 5000, "watch": 3100}, a
why = {g["channel"]: g["why"] for g in a["streams_removed"]}
assert why["Snax Gaming"] == "YouTube title is not CEGC" and why["sharkshe"] == "not BGMI that day", why
assert why["lolzzzgaming"] == "outside the CEGC broadcast", why        # only its evening readings
assert b["drop_day"] and b["peak_after"] == 0, b
assert s["peak_before"] == 77000 and s["peak_after"] == 8100
n_before = store.conn().execute("SELECT COUNT(*) FROM ev_samples").fetchone()[0]
cegcclean.apply(K)
c = store.conn()
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 8100
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=? AND ts>=?", (K, d1 + 21 * 3600)).fetchone()[0] == 0
assert c.execute("SELECT COUNT(*) FROM ev_samples WHERE vid='abcdefghijk'").fetchone()[0] == 0
left = c.execute("SELECT COUNT(*) FROM ev_samples").fetchone()[0]
gone = c.execute("SELECT COUNT(*) FROM ev_clean_removed").fetchone()[0]
assert left + gone == n_before, (left, gone, n_before)                # nothing lost
assert c.execute("SELECT COUNT(*) FROM ev_clean_ticks").fetchone()[0] > 0
pk = dict(c.execute("SELECT vid, peak FROM ev_streams WHERE event=?", (K,)).fetchall())
assert pk == {"kick:skyesports": 5000, "kick:lolzzzgaming": 3000, "kick:mrspikeyt": 100}, pk
assert store.kv_get(cegcclean.DONE)["peak_now"] == 8100
print("CEGC CLEAN OK")
