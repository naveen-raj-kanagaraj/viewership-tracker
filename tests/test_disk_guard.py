"""Disk guard (13 Dec: the server's disk filled, live numbers froze): old backups go, newest kept; under the floor the
newest too. Run: python3 tests/test_disk_guard.py"""
import os, sys, tempfile, shutil, collections
d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/a.db", BACKUP_DIR=d + "/backups")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import backup, eventlog, tunnel
sent = []
eventlog._send = lambda text, *a: sent.append(text)
os.makedirs(d + "/backups", exist_ok=True)
for n in ("tracker-2026-12-10.db", "tracker-2026-12-11.db", "tracker-2026-12-12.db", "users-2026-12-11.db", "users-2026-12-12.db", "x.part"):
    open(os.path.join(d, "backups", n), "w").write("x")
DU = collections.namedtuple("DU", "total used free")
real = shutil.disk_usage
state = {"free": 2.5e9}
shutil.disk_usage = lambda p: DU(48e9, 48e9 - state["free"], state["free"])
backup.disk_guard()
left = sorted(os.listdir(d + "/backups"))
assert left == ["tracker-2026-12-12.db", "users-2026-12-12.db"], left
state["free"] = 1e9
backup.disk_guard()
assert sorted(os.listdir(d + "/backups")) == ["users-2026-12-12.db"], os.listdir(d + "/backups")
state["free"] = 10e9
assert backup.disk_guard() == 10.0
assert not sent, sent                        # quiet on Telegram unless asked for (owner, 26 Dec)
backup.TELL = True
state["free"] = 2.5e9
backup.disk_guard()
assert len(sent) == 1 and "Disk guard" in sent[0], sent
shutil.disk_usage = real
os.environ.update(TELEGRAM_BOT_TOKEN="x", OWNER_TELEGRAM_ID="1")
posts = []
tunnel.requests.post = lambda *a, **k: posts.append(a)
tunnel._notify("link")
assert not posts
os.environ["TUNNEL_TELEGRAM"] = "true"
tunnel._notify("link")
assert len(posts) == 1
print("DISK GUARD OK")
