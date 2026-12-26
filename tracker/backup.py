"""Copies of the database, so the history survives a broken disk or a move to another machine.

`python track.py backup` makes one now; the running tracker makes one every night (about 03:30 IST, when traffic is
lowest). Each is a complete, consistent SQLite file made with SQLite's own online backup (safe while the tracker is
writing), saved as backups/tracker-YYYY-MM-DD.db. The newest BACKUP_COPIES (default 2; owner, 28 Nov: 3 filled the disk) are kept. backups/ is git-ignored
(the database holds Predict & Win player data): copy a backup to another disk or cloud folder yourself, or set
BACKUP_DIR to a folder that syncs (iCloud Drive, Google Drive, Dropbox).
"""
import glob
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

from tracker import store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def folder() -> str:
    d = os.path.expanduser(os.getenv("BACKUP_DIR", os.path.join(ROOT, "backups")))
    os.makedirs(d, exist_ok=True)
    return d


MARGIN = 8e9          # bytes left free after a backup: the copy is one long read, the live log grows all the while
                      # (13 Dec: the disk filled and the site stopped saving)


def _clear_parts():
    """Half-made copies (a backup stopped by a restart or a full disk) are of no use and can be as big as the database."""
    for p in glob.glob(os.path.join(folder(), "*.part")):
        try:
            os.remove(p)
        except OSError:
            pass


def room() -> tuple:
    """(free bytes, bytes a backup needs): the database and its log, plus a margin."""
    import shutil
    need = sum(os.path.getsize(f) for f in (store.DB_PATH, store.DB_PATH + "-wal") if os.path.exists(f)) + MARGIN
    return shutil.disk_usage(folder()).free, need


def _keep() -> int:
    """How many nightly copies to keep: BACKUP_COPIES, default 2 (owner, 28 Nov: three copies of ~6.5 GB filled the
    disk). The old BACKUP_KEEP (3 in the .env made from .env.example) is no longer read."""
    try:
        return max(1, int(os.getenv("BACKUP_COPIES") or 2))
    except ValueError:
        return 2


def prune():
    keep = max(1, _keep())
    for old in sorted(glob.glob(os.path.join(folder(), "tracker-*.db")))[:-keep]:
        try:
            os.remove(old)
            print(f"Backup removed (keeping {keep}): {os.path.basename(old)}", flush=True)
        except OSError:
            pass


def make() -> str:
    """One backup now. Returns its path. Refuses when the disk can't hold it: a full disk stops the tracker's own
    writes (28 Nov: 3.8 GB free while a 6.4 GB copy was being made)."""
    _clear_parts()
    free, need = room()
    if free < need:
        raise RuntimeError(f"not enough disk: {free / 1e9:.1f} GB free, a backup needs {need / 1e9:.1f} GB")
    dest = os.path.join(folder(), f"tracker-{datetime.now().strftime('%Y-%m-%d')}.db")
    tmp = dest + ".part"
    src = sqlite3.connect(store.DB_PATH, timeout=30)
    out = sqlite3.connect(tmp)
    try:
        # One step: one consistent read of the whole database. In pieces, every write the tracker made between two
        # pieces (every 2 seconds) started the copy again from the first page, so it could run for hours. A reader
        # never blocks the writers in WAL mode.
        src.backup(out, pages=-1)
    except BaseException:
        out.close()
        src.close()
        _clear_parts()
        raise
    out.close()
    src.close()
    os.replace(tmp, dest)
    try:                                       # the accounts (Sign in with Google), when there are any
        from tracker import auth
        if os.path.exists(auth.DB_PATH):
            ud = os.path.join(folder(), f"users-{datetime.now().strftime('%Y-%m-%d')}.db")
            a, b = sqlite3.connect(auth.DB_PATH, timeout=30), sqlite3.connect(ud + ".part")
            try:
                a.backup(b)
            finally:
                b.close()
                a.close()
            os.replace(ud + ".part", ud)
            os.chmod(ud, 0o600)
            for old in sorted(glob.glob(os.path.join(folder(), "users-*.db")))[:-max(1, _keep())]:
                os.remove(old)
    except Exception as e:
        print(f"Accounts backup failed: {str(e)[:120]}")
    try:                                       # the Ask box's question counts and log (owner, 4 Dec: a crash must not
        from tracker import ask                # reset everyone's counts)
        if os.path.exists(ask.DB_PATH):
            ad = os.path.join(folder(), f"ask-{datetime.now().strftime('%Y-%m-%d')}.db")
            a, b = sqlite3.connect(ask.DB_PATH, timeout=30), sqlite3.connect(ad + ".part")
            try:
                a.backup(b)
            finally:
                b.close()
                a.close()
            os.replace(ad + ".part", ad)
            os.chmod(ad, 0o600)
            for old in sorted(glob.glob(os.path.join(folder(), "ask-*.db")))[:-max(1, _keep())]:
                os.remove(old)
    except Exception as e:
        print(f"Ask backup failed: {str(e)[:120]}")
    keep = max(1, _keep())
    for old in sorted(glob.glob(os.path.join(folder(), "tracker-*.db")))[:-keep]:
        os.remove(old)
    return dest


GUARD_GB = float(os.getenv("DISK_GUARD_GB", "4"))     # under this, free the disk
FLOOR_GB = float(os.getenv("DISK_FLOOR_GB", "1.5"))   # under this, even the last backup goes (the live site first)
TELL = os.getenv("DISK_GUARD_TELEGRAM", "false").lower() == "true"
_GUARD = {"last": 0, "freed": []}


def disk_guard():
    """Every minute: a full disk stops every write (13 Dec 05:40 IST: 0 GB free, live numbers frozen, no update could
    even download). Under GUARD_GB free: half-made copies, then old nightly backups (newest kept), then under FLOOR_GB
    the newest too. What went is in the log and on /api/health; Telegram only with DISK_GUARD_TELEGRAM=true (owner, 26 Dec:
    "i dont need this")."""
    import shutil
    free = shutil.disk_usage(folder()).free / 1e9
    if free >= GUARD_GB:
        return free
    gone = []
    _clear_parts()
    for pat in ("tracker-*.db", "users-*.db", "ask-*.db"):
        files = sorted(glob.glob(os.path.join(folder(), pat)))
        for old in files[:-1]:
            try:
                os.remove(old)
                gone.append(os.path.basename(old))
            except OSError:
                pass
    free = shutil.disk_usage(folder()).free / 1e9
    if free < FLOOR_GB:
        for f in sorted(glob.glob(os.path.join(folder(), "tracker-*.db"))):
            try:
                os.remove(f)
                gone.append(os.path.basename(f))
            except OSError:
                pass
        free = shutil.disk_usage(folder()).free / 1e9
    msg = f"Disk guard: {free:.1f} GB free" + (f" after removing {', '.join(gone)}" if gone else " (nothing left to remove)")
    print(msg, flush=True)
    _GUARD.update(last=int(time.time()), freed=gone[-6:], free_gb=round(free, 1))
    if TELL and (gone or time.time() - _GUARD.get("told", 0) > 3600):
        _GUARD["told"] = time.time()
        try:
            from tracker import eventlog
            eventlog._send("letsgrowesports: " + msg)
        except Exception:
            pass
    return free


_USE = {"at": 0, "v": {}}


def usage() -> dict:
    """What this tracker keeps on the disk, in MB, for /api/health (at most every 10 minutes): the nightly copies, the
    data folder's biggest entries, exports. Names and sizes only."""
    if time.time() - _USE["at"] < 600:
        return _USE["v"]

    def size(p):
        if not os.path.isdir(p):
            return os.path.getsize(p) if os.path.isfile(p) else 0
        n = 0
        for d, _, fs in os.walk(p):
            for f in fs:
                try:
                    n += os.lstat(os.path.join(d, f)).st_size
                except OSError:
                    pass
        return n
    mb = lambda b: round(b / 1e6)
    out = {"backups": {os.path.basename(f): mb(size(f)) for f in sorted(glob.glob(os.path.join(folder(), "*")))}}
    data = os.path.dirname(os.path.abspath(store.DB_PATH))
    big = sorted(((size(f), os.path.basename(f)) for f in glob.glob(os.path.join(data, "*"))), reverse=True)
    out["data"] = {n: mb(b) for b, n in big[:12] if b > 5e6}
    for n in ("exports", ".git"):
        out[n] = mb(size(os.path.join(ROOT, n)))
    _USE.update(at=time.time(), v=out)
    return out


def start_guard():
    def loop():
        while True:
            try:
                disk_guard()
            except Exception as e:
                print(f"Disk guard failed: {str(e)[:120]}", flush=True)
            time.sleep(60)
    threading.Thread(target=loop, daemon=True, name="disk-guard").start()


def github_has_it(now: float = None) -> bool:
    """The data is safe in the private GitHub data repo (tracker/datarepo.py): its pushes work, it has caught up with
    the history and it pushed a day's export within the last two days. Then the nightly full copies on the server stop
    and the old ones go (owner, 16 Dec: "move the daily backup to github bro automatically, why on oracle? i dont think
    so enough space there"): each copy is the whole database (~11 GB), and two of them filled the 48 GB disk on 13 Dec."""
    from tracker import datarepo
    st = datarepo.status()
    d = st.get("daily_done")
    if st.get("state") != "ok" or st.get("catching_up") or not d:
        return False
    try:
        age = (now or time.time()) - datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return False
    return age < 3 * 86400


def drop_all() -> list:
    gone = []
    for old in glob.glob(os.path.join(folder(), "tracker-*.db")):
        try:
            os.remove(old)
            gone.append(os.path.basename(old))
        except OSError:
            pass
    return gone


def start():
    """Nightly backup thread for the running tracker."""
    if os.getenv("BACKUP_NIGHTLY", "true").lower() != "true":
        return

    _clear_parts()                       # left by a backup the last restart stopped
    prune()                              # down to the number kept now, not only after the next backup

    def loop():
        while True:
            time.sleep(600)
            try:
                from tracker import events
                now = datetime.now(events.REPORT_TZ)
                done = store.kv_get("backup_last_day")
                if now.hour == 3 and now.strftime("%Y-%m-%d") != done and github_has_it():
                    gone = drop_all()
                    store.kv_set("backup_last_day", now.strftime("%Y-%m-%d"))
                    print(f"Backup: the data is in GitHub, no copy on the server{' (removed ' + ', '.join(gone) + ')' if gone else ''}", flush=True)
                elif now.hour == 3 and now.strftime("%Y-%m-%d") != done:
                    path = make()
                    store.kv_set("backup_last_day", now.strftime("%Y-%m-%d"))
                    print(f"Backup saved: {path} ({os.path.getsize(path) / 1e6:.0f} MB)", flush=True)
            except Exception as e:
                print(f"Nightly backup failed: {str(e)[:160]}", flush=True)
    threading.Thread(target=loop, daemon=True).start()
