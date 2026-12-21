"""gpaffadd: missed Free Fire watch parties added once to the gpaff totals (21 Dec)."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TRACKER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from tracker import events, store, scene, gpaffadd
store.init() if hasattr(store, "init") else None
events.get = lambda k: {"key": k}
c = events._db(); scene._db()
A = 1797679000
# official stream ticks every 2 s, 20,000 viewers
c.executemany("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", [("gpaff", A + 2 * i, 20000, 1, 20000, 0, 0) for i in range(5000)])
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", ("gpaff", "LxMeFtUYlcc", "NODWIN Gaming", "UCbgq", "t", "official", A, A + 10000, 20000, A))
# Nonstop: readings every 120 s rising to 38,000; Sid on Kick 10,000 flat; one before the official ticks begin
c.executemany("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)",
              [(A + 400 + 120 * i, "yt:UCzlb7-RxHTU8WriwZUE2qWw", 1000 * (i + 1) if i < 38 else 38000, "Free Fire") for i in range(80)])
c.executemany("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)",
              [(A - 1800 + 120 * i, "kick:s8ul_sid", 10000, "Free Fire") for i in range(60)])
c.commit()
r = gpaffadd.apply()
assert r["added"] == 2, r
top = c.execute("SELECT MAX(total) FROM ev_ticks WHERE event='gpaff'").fetchone()[0]
assert top == 20000 + 38000 + 10000, top
assert c.execute("SELECT COUNT(*) FROM ev_add_backup").fetchone()[0] > 4900
k = tuple(c.execute("SELECT kind, peak FROM ev_streams WHERE event='gpaff' AND vid='kick:s8ul_sid'").fetchone())
assert k == ("watch party", 10000), k
pre = tuple(c.execute("SELECT total, official, watch FROM ev_ticks WHERE event='gpaff' AND ts=?", (A - 1800,)).fetchone())
assert pre == (10000, 0, 10000), pre                  # Sid before the official ticks: his own total
w = c.execute("SELECT total, official, watch FROM ev_ticks WHERE event='gpaff' AND ts=?", (A,)).fetchone()
assert w[1] == 20000 and w[0] == 20000 + w[2]
again = gpaffadd.apply()                              # once
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event='gpaff'").fetchone()[0] == top
print("GPAFF ADD OK")
