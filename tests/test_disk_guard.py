"""Disk guard (13 Dec: the server's disk filled, live numbers froze): old backups go, newest kept; under the floor the
newest too. Run: python3 tests/test_disk_guard.py"""
import os, sys, tempfile, shutil, collections
d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/a.db", BACKUP_DIR=d + "/backups")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import backup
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
shutil.disk_usage = real
print("DISK GUARD OK")
