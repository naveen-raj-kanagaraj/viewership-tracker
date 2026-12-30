"""The health page says why the tracker last restarted (30 Dec: a restart mid-broadcast left no trace)."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TRACKER_DB", os.path.join(tempfile.mkdtemp(), "t.db"))
from tracker import autoupdate as au, events, tunnel

d = tempfile.mkdtemp()
au._WHYF, au._HISTF = os.path.join(d, "why.json"), os.path.join(d, "hist.json")
au._on_air = lambda: False
events.save_for_restart = lambda timeout=5: {}
tunnel.stop = lambda: None
au._stop_rankings = lambda: 0
ran = []
os.execv = lambda *a: ran.append(a)

au._note_start()                                   # nothing left behind: said so, never guessed
assert "reboot" in au.RESTARTS[0]["why"] or "no reason left" in au.RESTARTS[0]["why"], au.RESTARTS
au._restart("watchdog (site not answering)", "store.py:1 a < web.py:2 b")
assert ran
au._note_start()
assert au.RESTARTS[0]["why"].startswith("watchdog") and "store.py:1" in au.RESTARTS[0]["threads"] and len(au.RESTARTS) == 2, au.RESTARTS
au._note_start()                                   # the reason is used once
assert "watchdog" not in au.RESTARTS[0]["why"] and len(au.RESTARTS) == 3, au.RESTARTS
for _ in range(30):
    au._note_start()
assert len(au.RESTARTS) == 15
open(au._HISTF, "w").write("{broken")              # a damaged file never stops the start
au._note_start()
print("RESTART WHY OK")
