"""Live lists (owner, 26 Nov: no restarts while people are on the site): tracker/live/<event>.json adds YouTube / Kick /
Twitch channels and takes streams off while the tracker runs; autoupdate pulls commits that only touch tracker/live/
without restarting; code restarts even on air (3 Dec), after saving the live streams. Run: python3 tests/test_live_lists.py"""
import json, os, subprocess, sys, tempfile, time, pathlib
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, autoupdate
ev = events.create("pmgc")
d = pathlib.Path(tempfile.mkdtemp())
events.LIVE_DIR = d
(d / "pmgc.json").write_text(json.dumps({"youtube": ["UCnew"], "kick": ["Ghatak"], "exclude": ["badvid", "UCbad"], "count": ["UCforced"]}))
events._LL.clear()
ll = events.live_list("pmgc")
assert ll["youtube"] == ["UCnew"] and ll["kick"] == ["Ghatak"]
assert "ghatak" in events.preset("pmgc")["kick"]["channels"] and "snaxgaming" in events.preset("pmgc")["kick"]["channels"]
s = lambda vid, cid, t: {"vid": vid, "channel": "x", "channel_id": cid, "title": t, "viewers": 5}
assert not events.relevant(ev, s("badvid", "UCok", "PMGC 2026 watch party"))
assert not events.relevant(ev, s("v2", "UCbad", "PMGC 2026 watch party"))
assert events.relevant(ev, s("v3", "UCforced", "BGMI rank push"))          # counted by hand: no checks
assert events.relevant(ev, s("v4", "UCok", "PMGC 2026 watch party"))
assert events.platforms.listed(ev, events.preset("pmgc"), "kick:ghatak")
# a change to the file is read again (no restart)
time.sleep(0.01)
(d / "pmgc.json").write_text(json.dumps({"exclude": []}))
os.utime(d / "pmgc.json", (time.time() + 5, time.time() + 5))
events._LL["pmgc"] = (0, events._LL["pmgc"][1], events._LL["pmgc"][2])
assert events.relevant(events.events()["pmgc"], s("badvid", "UCok", "PMGC 2026 watch party"))

# autoupdate: a commit touching only tracker/live/ is pulled without a restart, even on air; code waits
g = lambda cwd, *a: subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout
root = pathlib.Path(tempfile.mkdtemp())
g(root, "init", "-q", "--bare", "origin.git")
g(root, "clone", "-q", "origin.git", "server")
srv, dev = root / "server", root / "dev"
(srv / "tracker" / "live").mkdir(parents=True)
(srv / "tracker" / "live" / "pmgc.json").write_text("{}")
(srv / "tracker" / "a.py").write_text("x = 1\n")
(srv / "track.py").write_text("y = 1\n")
g(srv, "add", "-A"); g(srv, "commit", "-q", "-m", "start"); g(srv, "push", "-q", "origin", "HEAD:main")
g(srv, "branch", "-q", "-M", "main"); g(srv, "branch", "-q", "--set-upstream-to=origin/main")
g(root, "clone", "-q", "-b", "main", "origin.git", "dev")
autoupdate.ROOT = str(srv)
autoupdate._on_air = lambda: True
execs = []
autoupdate.os.execv = lambda *a: execs.append(a)
(srv / "track.py").write_text("y = 2  # rewritten by the tracker itself\n")      # a dirty file the updates don't touch
(dev / "tracker" / "live" / "pmgc.json").write_text('{"kick": ["ghatak"]}')
g(dev, "commit", "-qam", "add ghatak"); g(dev, "push", "-q", "origin", "main")
r = autoupdate.check_once()
assert r.startswith("live lists updated") and not execs and "ghatak" in (srv / "tracker" / "live" / "pmgc.json").read_text(), r
(dev / "docs").mkdir(); (dev / "docs" / "HANDOFF.md").write_text("note\n"); (dev / "NOTES.md").write_text("n\n")
g(dev, "add", "-A"); g(dev, "commit", "-qm", "notes"); g(dev, "push", "-q", "origin", "main")
r = autoupdate.check_once()
assert r.startswith("notes updated") and not execs and (srv / "docs" / "HANDOFF.md").exists(), r   # notes: no restart
assert not autoupdate._not_running("tracker/web.py") and not autoupdate._not_running("tracker/x.md") \
    and autoupdate._not_running("README.md") and autoupdate._not_running("tests/test_x.py")
(dev / "tracker" / "a.py").write_text("x = 2\n")
g(dev, "commit", "-qam", "code change"); g(dev, "push", "-q", "origin", "main")
saved = []
autoupdate_events = __import__("tracker.events", fromlist=["x"])
_save = autoupdate_events.save_for_restart
autoupdate_events.save_for_restart = lambda timeout=15: saved.append(timeout) or {}
assert autoupdate.check_once() == "restarted" and execs and saved == [15]   # on air too (owner, 3 Dec): readings
assert "x = 2" in (srv / "tracker" / "a.py").read_text()                     # written and live streams saved first
autoupdate._on_air = lambda: False
autoupdate_events.save_for_restart = _save
assert "y = 2" in (srv / "track.py").read_text()                       # left alone
# a local edit to a file the update changes does stop it
(srv / "tracker" / "a.py").write_text("x = 9\n")
(dev / "tracker" / "a.py").write_text("x = 3\n")
g(dev, "commit", "-qam", "code change 2"); g(dev, "push", "-q", "origin", "main")
assert autoupdate.check_once().startswith("skipped: edited by hand on this machine: tracker/a.py")
print("LIVE LISTS OK")

# taken off by hand: off Day 1's leaderboard too, not only off the count (Gamezo Tech)
from tracker import events as _e
_e.LIVE_DIR.joinpath("zz.json").write_text('{"exclude": ["gamezoVid", "UCgamezo"]}')
_e._LL.clear()
assert _e.taken_off("zz", {"vid": "gamezoVid"}) and _e.taken_off("zz", {"vid": "x", "channel_id": "UCgamezo"})
assert not _e.taken_off("zz", {"vid": "x", "channel_id": "UCother"}) and not _e.taken_off("nolist", {"vid": "gamezoVid"})
print("TAKEN OFF BOARDS OK")

# a restart during a broadcast: queued readings written, live streams kept, counted again on start (owner, 3 Dec)
from tracker import store as _st
_e._LIVE["pmgc"] = {"v1": {"vid": "v1", "channel": "PUBG MOBILE", "kind": "official", "viewers": 9000, "title": "PMGC"}}
_e._PHASE["pmgc"] = {"off_ts": time.time(), "on_ts": time.time() - 3600, "n": 5}
_e._WQ.put(lambda: None)
out = _e.save_for_restart(timeout=5)
assert out["streams"] == 1 and out["queued_left"] == 0, out
_e._LIVE.clear(); _e._PHASE.clear()
assert _e.resume_after_restart() == 1
assert _e._LIVE["pmgc"]["v1"]["kind"] == "official" and _e._PHASE["pmgc"]["on_ts"] < time.time() - 3000
assert _e.resume_after_restart() == 0                 # once
_st.kv_set("ev_resume", {"ts": time.time() - 3600, "live": {"pmgc": {"v2": {"vid": "v2"}}}})
assert _e.resume_after_restart() == 0                 # too old: a search finds them again
print("LIVE RESTART OK")
