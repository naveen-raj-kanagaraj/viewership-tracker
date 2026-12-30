"""SQLite storage.

One connection shared across threads, guarded by a lock, with WAL enabled so the
live counter can write while the dashboard reads.

This module owns only the `kv` table, which holds JSON blobs: the event
definitions, tunnel state, visitor counters, export bookkeeping. Every other
table is created by the module that uses it:

  events.py    ev_streams, ev_samples, ev_fine, ev_ticks, ev_anomalies
  predict.py   pw_players, pw_questions, pw_picks
"""
import json
import os
import sqlite3
import sys
import threading
import time
import weakref
from datetime import datetime, timezone

DB_PATH = os.getenv("TRACKER_DB", os.path.join("data", "tracker.db"))

_tl = threading.local()


HOLDER = {}          # who holds the write lock right now (health page)
INTERRUPT_PAGES = int(os.getenv("WAL_INTERRUPT_PAGES", "375000"))
CALM_SEC = 1800      # after interrupting the readers didn't free the log: wait this long before interrupting again
# Disk emergency (19 Dec: 3.4 GB free, the log at 12.5 GB and growing 25 MB a minute through a restart: reads overlap
# all the time, so the reset never finds a moment without one). When the disk has less than EMERG_FREE_GB free or the
# log is over EMERG_WAL_GB: every EMERG_EVERY seconds new reads wait (the gate, at most GATE_MAX s), every read
# connection is stopped, the long jobs' too, and the log is reset with the writes held.
EMERG_FREE_GB = float(os.getenv("WAL_EMERG_FREE_GB", "6"))
EMERG_WAL_GB = float(os.getenv("WAL_EMERG_GB", "6"))
EMERG_EVERY = 120
GATE_MAX = 30
_GATE = threading.Event()
_GATE.set()
EMERG = {"at": 0, "result": "", "tries": 0, "freed_mb": 0}


def write_slices(sql: str, rows, n: int = 1000, rest: float = 0.3):
    """executemany in slices, taking and releasing the write lock per slice, so a big write never stalls the scans
    (20 Nov: one 'INSERT OR REPLACE' of every channel's period metrics held the lock for 14 minutes)."""
    rows = list(rows)
    for i in range(0, len(rows), n):
        with _lock:
            c = main()
            c.executemany(sql, rows[i:i + n])
            c.commit()
        if i + n < len(rows):
            time.sleep(rest)                    # let the scans and pages in between slices


def delete_slices(table: str, where: str, args=(), n: int = 2000):
    """DELETE ... WHERE in slices of n rows, releasing the write lock between them."""
    while True:
        with _lock:
            c = main()
            k = c.execute(f"DELETE FROM {table} WHERE rowid IN (SELECT rowid FROM {table} WHERE {where} LIMIT {n})", args).rowcount
            c.commit()
        if k < n:
            return


def delete_found(table: str, where: str, args=(), n: int = 2000) -> int:
    """DELETE ... WHERE on a condition no index helps: the rows are looked up on a read connection first (no write lock
    while the whole table is read), then deleted by rowid in slices."""
    with reading():
        ids = [(r[0],) for r in conn().execute(f"SELECT rowid FROM {table} WHERE {where}", args).fetchall()]
    if ids:
        write_slices(f"DELETE FROM {table} WHERE rowid=?", ids, n)
    return len(ids)


class _Lock:
    """The write lock (a re-entrant lock that remembers, per thread, that it is held): code that takes it inside a
    store.reading() block gets the read-write connection again, so nested writes keep working."""

    def __init__(self):
        self._l = threading.RLock()

    def acquire(self, *a, **k):
        ok = self._l.acquire(*a, **k)
        if ok:
            _tl.held = getattr(_tl, "held", 0) + 1
            if _tl.held == 1:
                f = sys._getframe(2) if hasattr(sys, "_getframe") else None
                _tl.since = (time.time(), f"{os.path.basename(f.f_code.co_filename)}:{f.f_lineno} {f.f_code.co_name}" if f else "?")
                HOLDER.update(at=_tl.since[0], where=_tl.since[1], thread=threading.current_thread().name)
        return ok

    def release(self):
        _tl.held -= 1
        if _tl.held == 0 and getattr(_tl, "since", None):
            dt = time.time() - _tl.since[0]
            HOLDER.clear()
            if dt > 2:                          # everyone else waited this long: name the culprit in the log
                print(f"Slow write lock: {dt:.1f}s held by {_tl.since[1]}")
        self._l.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
        return False


_lock = _Lock()
_conn = None


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class reading:
    """`with store.reading():` instead of `with store._lock:` for read-only work done while serving a page. Inside it,
    conn() hands this thread its own read-only connection, so pages read in parallel with each other and with the
    background writers (SQLite WAL) instead of queueing behind one lock. A write inside it raises at once."""

    def __enter__(self):
        if not _GATE.is_set() and not getattr(_tl, "depth", 0) and not getattr(_tl, "held", 0):
            _GATE.wait(GATE_MAX)                # the checkpointer is resetting the log (disk emergency): a moment
        _tl.depth = getattr(_tl, "depth", 0) + 1
        if _tl.depth == 1:                      # a fresh read connection now and then: a cursor left half-read in a
            h = _holder()
            c = h.rc                            # long-lived thread keeps its snapshot open, and the database log can't
            if c is not None and time.time() - getattr(_tl, "rc_at", 0) > 60:   # reset past it (20 Nov: 19 GB log)
                try:
                    c.close()
                except Exception:
                    pass
                _READERS.discard(c)
                h.rc = None
        return self

    def __exit__(self, *exc):
        _tl.depth -= 1
        return False


class _Holder:
    """A thread's read connection. Kept in an object, so the checkpointer can take it away without closing it, and
    closed when the thread ends (Python's own connection object otherwise waits for the garbage collector)."""
    rc = None

    def __del__(self):
        c, self.rc = self.rc, None
        try:
            if c is not None:
                c.close()
        except Exception:
            pass


def _holder() -> _Holder:
    h = getattr(_tl, "holder", None)
    if h is None:
        h = _tl.holder = _Holder()
    return h


def is_reading() -> bool:
    return getattr(_tl, "depth", 0) > 0


class _RConn(sqlite3.Connection):
    """A read-only connection. A subclass so _READERS can hold it weakly (sqlite3.Connection itself can't be)."""


# Every read-only connection, so the checkpointer can interrupt them. Weak: a connection belongs to its thread, and when
# the thread ends (the short-lived pools each poll makes) it is closed with it. A plain set kept every one open for the
# life of the process (28 Nov, FFWS final: "Too many open files" an hour after each start, the site stopped answering
# and the watchdog restarted it at 7:13 PM IST, 11 minutes not counted).
_READERS = weakref.WeakSet()
_ALL_READERS = weakref.WeakSet()   # every read connection, the protected long jobs' too (the disk emergency stops them)


class protected:
    """Reads in this thread are never interrupted by the checkpointer (23 Nov: it killed the rankings job every
    time, 'Ranks: interrupted', and the rankings went blank)."""

    def __enter__(self):
        _tl.protected = True
        c = _holder().rc
        if c is not None:
            _READERS.discard(c)
        return self

    def __exit__(self, *a):
        _tl.protected = False
_RGEN = [0]          # bumped when the checkpointer interrupts the readers: each thread then opens a fresh one


def _reader() -> sqlite3.Connection:
    h = _holder()
    c = h.rc
    if c is not None and getattr(_tl, "rc_gen", 0) != _RGEN[0]:
        _READERS.discard(c)
        c = h.rc = None                       # dropped: its statements are finalized, its snapshot released
    if c is None or getattr(_tl, "rc_path", None) != DB_PATH:
        if _conn is None:                       # tables exist before anyone reads them; never wait on the write lock
            main()                              # otherwise (20 Nov: every new reader queued behind 36 s writes)
        c = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None,   # autocommit: every read sees
                            factory=_RConn)                                            # the latest data, never an old snapshot
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout=5000")
        c.execute("PRAGMA query_only=1")
        c.holder = weakref.ref(h)                 # weak: a pair holding each other outlives its thread until a gc
        h.rc, _tl.rc_path, _tl.rc_at, _tl.rc_gen = c, DB_PATH, time.time(), _RGEN[0]
        _ALL_READERS.add(c)
        if not getattr(_tl, "protected", False):   # long background jobs (rankings) are never interrupted
            _READERS.add(c)
    return c


def conn() -> sqlite3.Connection:
    if is_reading() and not getattr(_tl, "held", 0):
        return _reader()
    return main()


def main() -> sqlite3.Connection:
    """The one shared read-write connection (use it under _lock)."""
    global _conn
    with _lock:
        if _conn is None:
            os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
            c = sqlite3.connect(DB_PATH, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            # The live counter writes every couple of seconds while the dashboard reads.
            # Wait rather than raising "database is locked".
            c.execute("PRAGMA busy_timeout=5000")
            c.execute("PRAGMA synchronous=NORMAL")
            # Checkpoints run in their own thread (checkpointer), not inside commits made under the write lock: on
            # 19 Nov the WAL had grown to 5 GB (bigger than the 4 GB database) and commits stalled 40 s copying it.
            c.execute("PRAGMA wal_autocheckpoint=0")
            c.execute("PRAGMA journal_size_limit=268435456")
            _init(c)
            _conn = c       # only once the tables exist: a reader that sees _conn set reads them straight away
        return _conn


_CKPT = {"on": False}


def _tight(log_pages: int = 0) -> tuple:
    """(disk is tight, why)."""
    import shutil
    try:
        free = shutil.disk_usage(os.path.dirname(os.path.abspath(DB_PATH))).free / 1e9
    except Exception:
        free = 99.0
    try:
        wal = os.path.getsize(DB_PATH + "-wal") / 1e9
    except Exception:
        wal = 0.0
    if free < EMERG_FREE_GB:
        return True, f"{free:.1f} GB free"
    if wal > EMERG_WAL_GB:
        return True, f"log {wal:.1f} GB"
    return False, ""


def _stop_readers(which):
    """Stop the reads running now and let go of their connections (under the write lock). Never close() them here: a
    connection closed while its own thread is reading crashes the whole process, with nothing in the log (30 Dec:
    the tracker went down twice in the Skyesports broadcast; tests/test_reader_stop.py crashes within seconds with
    close()). interrupt() ends the running query, and a half-read cursor at its next row; the connection closes by
    itself when the last code using it lets go."""
    global _conn
    _RGEN[0] += 1                               # every thread opens a fresh connection for its next read
    for rc in list(which):
        try:
            rc.interrupt()
            h = getattr(rc, "holder", lambda: None)()
            if h is not None and h.rc is rc:
                h.rc = None
        except Exception:
            pass
    rc = None
    which.clear()
    _READERS.clear()
    if _conn is not None:                       # the shared connection too: a cursor left half-read on it (code
        try:                                    # reading through it outside the lock) pins the log
            if _conn.in_transaction:
                _conn.commit()
            _conn.interrupt()
        except Exception:
            pass
        _conn = None


def hard_reset(c) -> bool:
    """Disk emergency: hold new reads, stop every read (the long jobs' too), reset the log with the writes held."""
    import time as _t
    global _conn
    before = os.path.getsize(DB_PATH + "-wal") if os.path.exists(DB_PATH + "-wal") else 0
    _GATE.clear()
    ok = False
    try:
        _t.sleep(2)                                 # short reads already running finish
        with _lock:
            _stop_readers(_ALL_READERS)
            c.execute("PRAGMA busy_timeout=20000")
            tr = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            c.execute("PRAGMA busy_timeout=200")
            ok = bool(tr) and not tr[0]
    except Exception as e:
        print(f"WAL emergency: {str(e)[:120]}")
    finally:
        _GATE.set()
    after = os.path.getsize(DB_PATH + "-wal") if os.path.exists(DB_PATH + "-wal") else 0
    EMERG.update(at=int(_t.time()), tries=EMERG["tries"] + 1, result="reset done" if ok else "busy",
                 freed_mb=round(max(0, before - after) / 1e6) if ok else EMERG["freed_mb"])
    print(f"WAL emergency: {'reset done, ' + str(round((before - after) / 1e6)) + ' MB freed' if ok else 'busy'}")
    return ok


def checkpointer(every: int = 30):
    """Copy the WAL into the database every `every` seconds on a separate connection, outside the write lock, and
    reset the WAL file whenever no page is mid-read (TRUNCATE, short wait), so it stays small and reads stay fast."""
    if _CKPT["on"] or not os.path.exists(DB_PATH):
        return
    _CKPT["on"] = True

    def loop():
        import time as _t
        c = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
        c.execute("PRAGMA busy_timeout=200")
        n, fails, calm, last_emerg = 0, 0, 0, 0
        while True:
            t0 = _t.time()
            try:
                tight, why = _tight()
                if tight and t0 - last_emerg >= EMERG_EVERY:
                    last_emerg = t0
                    print(f"WAL emergency ({why}): resetting the log")
                    if hard_reset(c):
                        fails = 0
                    _t.sleep(every)
                    continue
                busy, log, done = c.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
                n += 1
                tr = None
                big = log > 250000                # ~1 GB
                if fails >= 2 and n % 4 == 0 and log > INTERRUPT_PAGES and t0 >= calm:   # log over ~1.5 GB: interrupting
                    # also kills long background jobs (22 Nov: rankings hadn't finished in 51 hours)
                    # Two resets in a row found readers in the way (a page read running for minutes or a cursor left
                    # half-read keeps an old snapshot). Stop them: interrupt every read connection's running query
                    # (that page build fails once and is served from its last copy), make every thread open a fresh
                    # connection, then reset while the tracker's writes are held. (20 Nov: the log grew 70 MB a
                    # minute for hours because a reset never found a moment without old readers.)
                    with _lock:
                        _stop_readers(_READERS)
                        c.execute("PRAGMA busy_timeout=15000")
                        tr = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                        c.execute("PRAGMA busy_timeout=200")
                    print(f"WAL checkpoint: readers interrupted, reset {'done' if tr and not tr[0] else 'busy'}")
                    if not (tr and not tr[0]):
                        # Still busy: what holds the log is a read the checkpointer can't stop (a long background
                        # job). Interrupting again cuts off every page read and holds the writes ~15 s for nothing
                        # (28 Nov: every 2 minutes for hours during the weekly zip; the FFWS page never rebuilt).
                        calm = t0 + CALM_SEC
                elif (n % 4 == 0 and not big) or (big and n % 30 == 0):
                    # Reset the file with the tracker's writes held. Normally there is little to copy, so 2 s is plenty.
                    # When it has grown (a long read kept it from resetting), wait up to 20 s every 10 minutes for the
                    # old readers to finish instead of 5 s every 30 s (20 Nov: that held writes 5 s of every 35 s and
                    # still never reset; the log reached 19 GB and every restart spent 6 minutes recovering it).
                    with _lock:
                        if _conn is not None and _conn.in_transaction:   # a write left uncommitted keeps an old
                            print(f"WAL checkpoint: committed a write left open on the main connection")   # snapshot
                            _conn.commit()
                        # big: wait up to 90 s, once every 15 min. Only reads that began before the copy finished
                        # block the reset (20 Nov: page reads of 60-130 s outlasted a 20 s wait every time)
                        c.execute(f"PRAGMA busy_timeout={90000 if big else 2000}")
                        tr = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                        c.execute("PRAGMA busy_timeout=200")
                if tr is not None:
                    fails = 0 if not tr[0] else fails + 1
                took = _t.time() - t0
                if took > 5 or tr is not None or n % 10 == 1:
                    print(f"WAL checkpoint: {took:.0f}s, {log} pages in the WAL, {done} copied"
                          + (f", reset {'done' if tr and not tr[0] else 'busy'}" if tr is not None else ""))
            except Exception as e:
                print(f"WAL checkpoint: {str(e)[:100]}")
            _t.sleep(every)
    threading.Thread(target=loop, name="wal-checkpoint", daemon=True).start()


def _init(c):
    c.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT)")
    c.commit()


def kv_get(key: str, default=None):
    """Read a setting. Never waits for the write lock: it uses this thread's read-only connection (which sees every
    committed write), unless this thread holds the lock already (then it must see its own uncommitted writes)."""
    if getattr(_tl, "held", 0):
        r = main().execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    else:
        r = _reader().execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    if not r:
        return default
    try:
        return json.loads(r["value"])
    except (ValueError, TypeError):
        return default


def kv_set(key: str, value):
    with _lock:
        c = main()
        c.execute(
            "INSERT INTO kv (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)))
        c.commit()
