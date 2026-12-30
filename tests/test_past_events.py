"""Past events (owner, 30 Dec): every event tracked is listed on its game's page, on every event page and on /events.
Run: python3 tests/test_past_events.py"""
import os, sys, tempfile, time, json
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, scene, store, liquipedia, eventpage, web
eventpage.DISK = tempfile.mkdtemp() + "/evcache"
now = time.time()
day = lambda d: scene.datetime.fromtimestamp(now + d * 86400, events.REPORT_TZ).date().isoformat()
for k in ("skychamp", "bmic", "gpaff", "pic"):
    events.create(k)
events.PRESETS["skychamp"].update(start=day(-3), end=day(9)); events.PRESETS["skychamp"].pop("ended", None)
for k in ("bmic", "gpaff", "pic"):
    events.PRESETS[k]["ended"] = True
events.PRESETS["pic"]["hidden"] = True
c = events._db()
T = {"skychamp": (now - 5, 50000), "bmic": (now - 40 * 86400, 400000), "gpaff": (now - 9 * 86400, 82276), "pic": (now - 20 * 86400, 35000)}
with store.reading():
    cols = [r[1] for r in c.execute("PRAGMA table_info(ev_ticks)")]
for k, (ts, v) in T.items():
    c.execute(f"INSERT INTO ev_ticks ({','.join(cols[:5])}) VALUES (?,?,?,?,?)",
              [{"event": k, "ts": ts, "total": v, "official": v // 2, "watch": v // 2}.get(x, 0) for x in cols[:5]])
s = scene._db()
s.executemany("INSERT INTO sc_tour (tour, region, peak, peak_at, first_ts, last_ts, hw) VALUES (?,?,?,?,?,?,?)", [
    ("VCT Test Cup 2026", "in", 9000, now, now, now, 5000), ("Tiny Cup 2026", "in", 90, now, now, now, 5),
    ("VCT Running Cup 2026", "in", 9000, now, now, now, 5)])
s.commit()
c.commit()
tour = lambda n, e: {"id": n, "name": n, "game": "Valorant", "start": day(-9), "end": day(e), "status": "completed", "names": [n]}
liquipedia.HAND_FILE = ""
liquipedia._CACHE.update(ts=now + 9e6, all=[tour("VCT Test Cup 2026", -2), tour("Tiny Cup 2026", -2), tour("VCT Running Cup 2026", 4)], active=[])
liquipedia.tours = lambda *a, **k: liquipedia._CACHE["all"]
scene._TRK["ts"] = 0
E_ = scene.past_events("in")["events"]
by = {e["key"] or e["name"]: e for e in E_}
print([(e["name"], e["state"], e["peak"], e["first"], e["last"]) for e in E_])
assert "pic" not in by                                              # hidden by the owner
assert by["skychamp"]["state"] == "live" and E_[0]["key"] == "skychamp"
assert by["bmic"]["state"] == "ended" and by["bmic"]["peak"] >= 400000
assert by["gpaff"]["peak"] == events.peak_floor("gpaff", 82276)
assert by["VCT Test Cup 2026"]["url"] == "/india/t/vct-test-cup-2026" and not by["VCT Test Cup 2026"]["tracked"]
assert "Tiny Cup 2026" not in by and "VCT Running Cup 2026" not in by
w = web.app.test_client()
j = w.get("/api/events?region=in").get_json(); assert len(j["events"]) == len(E_)
h = w.get("/events").data.decode(); assert '"key": "bmic"' in h and "__" not in h.split("<body>")[1].split("<script>")[0]
g = w.get("/india/c/bgmi").data.decode(); assert 'id="past"' in g and 'id="pastbtn"' in g and '/events' in g and "__PAST" not in g
g = w.get("/india").data.decode(); assert 'id="past"' not in g and "Past events</a>" in g and "__PAST" not in g
g = w.get("/india/s/esports").data.decode(); assert 'id="past"' in g and "__PAST" not in g
g = w.get("/e/skychamp/").data.decode(); assert 'href="#past"' in g and '"key": "skychamp"' in g and "__PAST" not in g
print("OK")
os._exit(0)
