"""The checkpointer stops the readers while they are reading, without crashing the process (30 Dec: it closed their
connections from its own thread; that is a segmentation fault, and the tracker went down twice in a live broadcast).
Run: python3 tests/test_reader_stop.py"""
import os, sqlite3, subprocess, sys, tempfile, threading, time
if len(sys.argv) == 1:
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "child"], capture_output=True, text=True, timeout=100)
    print((r.stdout + r.stderr)[-600:])
    assert r.returncode == 0, f"the process died: exit {r.returncode}"
    sys.exit(0)
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store
with store._lock:
    c = store.main()
    c.execute("CREATE TABLE t (a INTEGER PRIMARY KEY, b TEXT)")
    c.executemany("INSERT INTO t (b) VALUES (?)", [("x" * 50 + str(i),) for i in range(120000)])
    c.commit()
end = time.time() + 15
stopped, ok, bad = [0], [0], []


def read():
    while time.time() < end:
        try:
            with store.reading():
                r = store.conn()
                r.execute("SELECT b FROM t ORDER BY b LIMIT 20000").fetchall()
                for _ in r.execute("SELECT a, b FROM t"):
                    pass
                ok[0] += 1
        except sqlite3.OperationalError as e:
            if "interrupted" in str(e):
                stopped[0] += 1
            else:
                bad.append(str(e))
        except Exception as e:
            bad.append(f"{type(e).__name__}: {e}")


def write():
    while time.time() < end:
        with store._lock:
            m = store.main()
            m.execute("UPDATE t SET b=b||'y' WHERE a=?", (int(time.time() * 1000) % 100000,))
            m.commit()
        time.sleep(.005)


T = [threading.Thread(target=read) for _ in range(10)] + [threading.Thread(target=write)]
[t.start() for t in T]
k = sqlite3.connect(store.DB_PATH, check_same_thread=False, isolation_level=None)
n = done = 0
real = time.sleep
while time.time() < end - 1:
    n += 1
    if n % 6 == 0:
        done += bool(store.hard_reset(k))
    else:
        with store._lock:
            store._stop_readers(store._READERS)
        real(.2)
[t.join() for t in T]
assert not bad, bad[:3]
assert stopped[0] > 20 and done, (stopped, ok, done)
# a cursor left half-read by a thread that went on: let go of, so the log can be reset
with store.reading():
    cur = store.conn().execute("SELECT a FROM t"); cur.fetchone()
del cur
assert store.hard_reset(k) and os.path.getsize(store.DB_PATH + "-wal") == 0
with store.reading():
    assert store.conn().execute("SELECT COUNT(*) FROM t").fetchone()[0] == 120000
print(f"READER STOP OK: {stopped[0]} reads stopped, {ok[0]} finished, {done} log resets")
os._exit(0)
