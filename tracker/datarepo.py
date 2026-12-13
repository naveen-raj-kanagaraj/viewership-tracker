"""Every day's data, as gzipped CSV, pushed to a private GitHub repo (owner, 13 Dec: "i want everything to be saved
maybe like csv or something in the repo. i dont want to lose any data").

Where: DATA_REPO (default naveen-raj-kanagaraj/viewership-data, private), over SSH with this server's own deploy key
(data/.datarepo_key, made here on first start; the public half shows on /api/health "datarepo" and goes to Telegram
once; the owner adds it to the repo with write access). Not the code repo: that one is public, and a daily 40 MB of
data would slow every update.

Layout in the data repo:
  days/<IST day>/<table>-r<rowid>.csv.gz   insert-only readings (scan, event counters, history), by the day of each row;
                                            -r<rowid> = the first rowid of that export run (a day can have 2 files)
  days/<IST day>/<table>.csv.gz            tables kept per day (daily peaks, channel stats ...), once the day is over
  state/<table>.csv.gz                     tables without a time key (channels, videos ...), as they are now
  state/schema.sql                         the CREATE statements; scripts/restore_datarepo.py rebuilds a database
Kept out (private): accounts and emails, API keys, the kv store, Predict & Win players / picks / referrals, search
and Ask logs.

How: a blobless, depth-1 fetch of the repo's last commit (trees only, a few hundred KB), the new files hashed in, one
commit made on top with git plumbing and pushed; the local folder is thrown away after each push, so the server never
holds a copy of the archive. Runs from the minutely loop on its own thread, 01:00 to 12:00 IST only (broadcasts are in
the afternoon and evening): the day's export after 04:30 IST, history since October in pieces of BATCH rows per table
every 15 minutes until it has caught up. Reads are 100,000-rowid slices on a read-only connection (one long read stops
the database log from resetting; see reportzip)."""
import csv
import gzip
import io
import os
import shutil
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone

from tracker import store

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
KEY = os.path.join(DATA, ".datarepo_key")
KNOWN = os.path.join(DATA, ".datarepo_known_hosts")
WORK = os.path.join(DATA, "datarepo")
REPO = os.getenv("DATA_REPO", "naveen-raj-kanagaraj/viewership-data")
# GitHub's published host key (docs.github.com, "GitHub's SSH key fingerprints"): pinned, never trust-on-first-use
GH_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"

PRIVATE = {"users", "api_keys", "api_use", "kv", "pw_players", "pw_picks", "pg_entries", "pg_refs", "pg_seen",
           "stat_req", "log", "usage", "spend", "eval", "eval_runs", "eval_sched", "picks", "sqlite_sequence"}
APPEND = {"sc_samples", "ev_samples", "ev_fine", "ev_ticks", "ev_anomalies", "sc_cat", "sc_reg", "sc_intra",
          "sc_refile_log", "moments"}          # insert-only, by rowid
BYTS = {"yt_vhist"}                             # insert-only but WITHOUT ROWID: by ts
STATE_DAY = {"chat_aud"}                        # has a day column but it is a last-seen mark: a state table
WEEKLY_ROWS = 300_000                           # state tables bigger than this go once a week (Sunday)
BATCH = int(os.getenv("DATA_REPO_BATCH", "2000000"))   # rows per table per run while catching up
STEP = 100_000
PART = 90 * 1024 * 1024                         # GitHub refuses files over 100 MB
MIN_FREE = 6e9
_BUSY = [False]
_last_try = [0.0]


def _now():
    return time.time()


def _day(ts) -> str:
    return datetime.fromtimestamp(int(ts), IST).strftime("%Y-%m-%d")


def _ro():
    c = sqlite3.connect(f"file:{store.DB_PATH}?mode=ro", uri=True, timeout=30, check_same_thread=False)
    c.execute("PRAGMA busy_timeout=30000")
    return c


def _free() -> float:
    return shutil.disk_usage(DATA).free


# ---------------- key and git ----------------
def ensure_key() -> str:
    """This server's deploy key (made once); returns the public half, '' when ssh-keygen is missing."""
    os.makedirs(DATA, exist_ok=True)
    if not os.path.exists(KEY):
        if not shutil.which("ssh-keygen"):
            return ""
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "viewership-tracker data push", "-f", KEY],
                       check=True, capture_output=True, timeout=60)
        os.chmod(KEY, 0o600)
    kh = f"github.com {GH_KEY}\n[ssh.github.com]:443 {GH_KEY}\n"
    if not os.path.exists(KNOWN) or open(KNOWN).read() != kh:
        with open(KNOWN, "w") as f:
            f.write(kh)
    try:
        return open(KEY + ".pub").read().strip()
    except OSError:
        return ""


def _url() -> str:
    if "/" in REPO and not REPO.startswith(("/", "file:", "git@", "ssh:", "http")):
        return f"git@github.com:{REPO}.git"
    return REPO


def _env() -> dict:
    e = dict(os.environ)
    e["GIT_SSH_COMMAND"] = (f"ssh -i {KEY} -o IdentitiesOnly=yes -o BatchMode=yes -o UserKnownHostsFile={KNOWN} "
                            "-o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o ConnectTimeout=20")
    e.update(GIT_AUTHOR_NAME="letsgrowesports tracker", GIT_AUTHOR_EMAIL="tracker@letsgrowesports.com",
             GIT_COMMITTER_NAME="letsgrowesports tracker", GIT_COMMITTER_EMAIL="tracker@letsgrowesports.com",
             GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    return e


def _git(*a, cwd=None, env=None, timeout=3600) -> str:
    r = subprocess.run(["git", *a], cwd=cwd or WORK, env=env or _env(), capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout.strip()


def push(files: dict, msg: str, url: str = None) -> str:
    """files: {path in the repo: local file}. One commit on top of the remote's main; returns the commit id ('' when
    nothing changed). The local folder holds trees only and is removed afterwards."""
    url = url or _url()
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    try:
        _git("init", "-q", "-b", "main")
        _git("remote", "add", "origin", url)
        _git("config", "remote.origin.promisor", "true")
        _git("config", "remote.origin.partialclonefilter", "blob:none")
        _git("config", "core.repositoryformatversion", "1")
        _git("config", "extensions.partialClone", "origin")
        parent = None
        try:
            _git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", "main")
            parent = _git("rev-parse", "FETCH_HEAD")
        except RuntimeError as e:
            if "couldn't find remote ref" not in str(e) and "not our ref" not in str(e):
                raise                                         # no access / no network: try later
        env = _env()
        env["GIT_INDEX_FILE"] = os.path.join(WORK, ".git", "dr-index")
        _git("read-tree", parent if parent else "--empty", env=env)
        for path, local in sorted(files.items()):
            sha = _git("hash-object", "-w", local)
            _git("update-index", "--add", "--cacheinfo", f"100644,{sha},{path}", env=env)
        tree = _git("write-tree", "--missing-ok", env=env)
        if parent and tree == _git("rev-parse", parent + "^{tree}"):
            return ""
        commit = _git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg)
        _git("push", "-q", "origin", f"{commit}:refs/heads/main")
        return commit
    finally:
        shutil.rmtree(WORK, ignore_errors=True)


# ---------------- writing CSV ----------------
class _Gz:
    """Gzipped CSV parts under PART bytes each; same rows give the same bytes (mtime 0), so an unchanged table adds
    nothing to the repo."""

    def __init__(self, folder, base, header):
        self.folder, self.base, self.header = folder, base, header
        self.n, self.parts, self.rows = 0, [], 0
        self._open()

    def _open(self):
        self.n += 1
        name = f"{self.base}.csv.gz" if self.n == 1 else f"{self.base}.part{self.n}.csv.gz"
        self.raw = open(os.path.join(self.folder, name.replace("/", "__")), "wb")
        self.gz = gzip.GzipFile(filename="", mode="wb", fileobj=self.raw, mtime=0, compresslevel=6)
        self.txt = io.TextIOWrapper(self.gz, encoding="utf-8", newline="")
        self.w = csv.writer(self.txt)
        self.w.writerow(self.header)
        self.parts.append(name)

    def row(self, r):
        self.w.writerow(r)
        self.rows += 1
        if self.rows % 20000 == 0:
            self.txt.flush()
            if self.raw.tell() > PART:
                self.close()
                self._open()

    def close(self):
        self.txt.close()
        self.raw.close()


def _cols(c, t):
    return [r[1] for r in c.execute(f"PRAGMA table_info({t})")]


def _tables(c):
    return [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            if r[0] not in PRIVATE and not r[0].startswith("sqlite_")]


def _kind(t, cols):
    if t in APPEND:
        return "append"
    if t in BYTS:
        return "byts"
    if "day" in cols and t not in STATE_DAY:
        return "day"
    return "state"


def _slices(c, t, lo, hi, where="", args=()):
    a = lo
    while a < hi:
        b = min(a + STEP, hi)
        yield from c.execute(f"SELECT rowid, * FROM {t} WHERE rowid > ? AND rowid <= ?{where}", (a, b) + args).fetchall()
        a = b


def export_once(tmp: str, now: float = None, batch: int = None, full: bool = True) -> tuple:
    """Writes this run's files into tmp. Returns ({repo path: local file}, {kv mark: value to set after the push},
    rows written, behind); behind = True when a table still has history left. full=False (catch-up runs): only the
    insert-only tables; the per-day and state tables go once a day."""
    now = now or _now()
    batch = batch or BATCH
    today = _day(now)
    c = _ro()
    files, marks, total, behind = {}, {}, 0, False
    try:
        tables = _tables(c)
        schema = "\n".join(r[1] + ";" for r in c.execute(
            "SELECT tbl_name, sql FROM sqlite_master WHERE type IN ('table','index') AND sql IS NOT NULL "
            "ORDER BY type DESC, name") if r[0] not in PRIVATE and not r[0].startswith("sqlite_"))
        p = os.path.join(tmp, "schema.sql")
        open(p, "w").write(schema + "\n")
        files["state/schema.sql"] = p
        done_days = set(store.kv_get("datarepo_days") or [])
        sunday = datetime.fromtimestamp(now, IST).weekday() == 6
        for t in tables:
            cols = _cols(c, t)
            kind = _kind(t, cols)
            if not full and kind != "append":
                continue
            if kind == "append":
                lo = int(store.kv_get(f"datarepo_rowid:{t}") or 0)
                top = c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0
                hi = min(top, lo + batch)
                if hi <= lo:
                    continue
                behind |= hi < top
                tsi = cols.index("ts")
                outs = {}
                for r in _slices(c, t, lo, hi):
                    d = _day(r[1 + tsi]) if r[1 + tsi] else "undated"
                    g = outs.get(d)
                    if g is None:
                        g = outs[d] = _Gz(tmp, f"days/{d}/{t}-r{lo + 1}", ["rowid"] + cols)
                    g.row(r)
                for g in outs.values():
                    g.close()
                    total += g.rows
                    for nm in g.parts:
                        files[nm] = os.path.join(tmp, nm.replace("/", "__"))
                marks[f"datarepo_rowid:{t}"] = hi
            elif kind == "byts":
                lo = int(store.kv_get(f"datarepo_ts:{t}") or 0)
                hi = int(now) - 600
                outs = {}
                for r in c.execute(f"SELECT * FROM {t} WHERE ts > ? AND ts <= ?", (lo, hi)):
                    d = _day(r[cols.index("ts")])
                    g = outs.get(d)
                    if g is None:
                        g = outs[d] = _Gz(tmp, f"days/{d}/{t}-t{lo + 1}", cols)
                    g.row(r)
                for g in outs.values():
                    g.close()
                    total += g.rows
                    for nm in g.parts:
                        files[nm] = os.path.join(tmp, nm.replace("/", "__"))
                marks[f"datarepo_ts:{t}"] = hi
            elif kind == "day":
                try:
                    top = c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0
                except sqlite3.OperationalError:          # WITHOUT ROWID
                    top = None
                outs = {}
                if top is None:
                    rows = c.execute(f"SELECT * FROM {t} WHERE day < ?", (today,))
                else:
                    rows = (r[1:] for r in _slices(c, t, 0, top, " AND day < ?", (today,)))
                di = cols.index("day")
                for r in rows:
                    d = r[di]
                    if not d or d in done_days:
                        continue
                    g = outs.get(d)
                    if g is None:
                        g = outs[d] = _Gz(tmp, f"days/{d}/{t}", cols)
                    g.row(r)
                for d, g in outs.items():
                    g.close()
                    total += g.rows
                    for nm in g.parts:
                        files[nm] = os.path.join(tmp, nm.replace("/", "__"))
            else:
                n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                if n > WEEKLY_ROWS and not sunday and store.kv_get(f"datarepo_state:{t}"):
                    continue
                if (store.kv_get(f"datarepo_state:{t}") or 0) and _day(store.kv_get(f"datarepo_state:{t}")) == today:
                    continue
                g = _Gz(tmp, f"state/{t}", cols)
                try:
                    top = c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0
                    rows = (r[1:] for r in _slices(c, t, 0, top))
                except sqlite3.OperationalError:          # WITHOUT ROWID
                    rows = c.execute(f"SELECT * FROM {t}")
                for r in rows:
                    g.row(r)
                g.close()
                total += g.rows
                for nm in g.parts:
                    files[nm] = os.path.join(tmp, nm.replace("/", "__"))
                marks[f"datarepo_state:{t}"] = int(now)
        if not full:
            return files, marks, total, behind
        # day tables: every closed day up to yesterday now counts as done (a day with no rows has nothing to wait for)
        first = store.kv_get("datarepo_first_day") or "2026-10-01"
        d, days = datetime.strptime(first, "%Y-%m-%d"), set(done_days)
        while d.strftime("%Y-%m-%d") < today:
            days.add(d.strftime("%Y-%m-%d"))
            d += timedelta(days=1)
        marks["datarepo_days"] = sorted(days)
    finally:
        c.close()
    marks["datarepo_full"] = today
    return files, marks, total, behind


README = """# viewership-data

The letsgrowesports tracker's data, pushed by the server every day (gzipped CSV, times in IST).

- `days/<day>/<table>-r<rowid>.csv.gz`: readings (live scan, event counters, history) by the day of each row
- `days/<day>/<table>.csv.gz`: per-day tables (daily peaks, channel stats ...), written once the day is over
- `state/<table>.csv.gz`: tables without a time key (channels, videos ...), as they were at the last push;
  older versions are in this repo's history
- `state/schema.sql`: the tables' CREATE statements

Rebuild a database: `python3 scripts/restore_datarepo.py <this folder> restored.db` (script in the tracker repo).
`ts` columns are unix seconds. Private data (accounts, emails, API keys, Predict & Win players) is never pushed.
"""


def run(now: float = None, batch: int = None, full: bool = None) -> dict:
    """One export + push. Marks move only after GitHub accepted the push. full: None = once a day."""
    now = now or _now()
    tmp = os.path.join(DATA, "datarepo_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    t0 = time.time()
    try:
        _git("ls-remote", _url(), cwd=DATA, timeout=120)    # no access yet (deploy key not added): stop before reading
        if full is None:
            full = store.kv_get("datarepo_full") != _day(now)
        files, marks, rows, behind = export_once(tmp, now, batch, full)
        rp = os.path.join(tmp, "README.md")
        open(rp, "w").write(README)
        files["README.md"] = rp
        mb = sum(os.path.getsize(f) for f in files.values()) / 1e6
        commit = push(files, f"data to {datetime.fromtimestamp(now, IST):%Y-%m-%d %H:%M} IST ({rows:,} rows)")
        for k, v in marks.items():
            store.kv_set(k, v)
        store.kv_set("datarepo_behind", behind)
        if not behind and full:
            store.kv_set("datarepo_daily", _day(now))
        out = {"result": "ok", "commit": commit[:10], "rows": rows, "mb": round(mb, 1), "files": len(files),
               "behind": behind, "secs": round(time.time() - t0), "ts": int(now)}
    except Exception as e:
        out = {"result": "failed: " + str(e)[:200], "ts": int(now), "secs": round(time.time() - t0)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    store.kv_set("datarepo_last", out)
    print(f"Data repo push: {out}", flush=True)
    return out


def status() -> dict:
    pub = ""
    try:
        pub = open(KEY + ".pub").read().strip()
    except OSError:
        pass
    last = store.kv_get("datarepo_last") or {}
    return {"repo": REPO, "pubkey": pub, "last": last, "daily_done": store.kv_get("datarepo_daily"),
            "state": "ok" if last.get("result") == "ok" else ("waiting for the deploy key" if not last or
                     "denied" in str(last.get("result")) or "publickey" in str(last.get("result")) else "error")}


def due(now: float = None):
    """'daily' / 'catchup' / None. 01:00-12:00 IST; daily after 04:30 once per day; catch-up every 15 minutes; after a
    failure, again in an hour."""
    now = now or _now()
    n = datetime.fromtimestamp(now, IST)
    if not (1 <= n.hour < 12):
        return None
    last = store.kv_get("datarepo_last") or {}
    gap = now - (last.get("ts") or 0)
    if last and last.get("result") != "ok" and gap < 3600:
        return None
    if store.kv_get("datarepo_behind") and gap >= 900:
        return "catchup"
    if store.kv_get("datarepo_daily") != _day(now) and (n.hour, n.minute) >= (4, 30) and gap >= 900:
        return "daily"
    return None


def tick():
    """From the minutely loop: makes the key once, tells the owner, starts a due run on its own thread."""
    if os.getenv("DATA_REPO_ENABLED", "1") == "0" or _BUSY[0]:
        return
    pub = ensure_key()
    if pub and not store.kv_get("datarepo_key_sent"):
        try:
            from tracker import eventlog
            r = eventlog._send("Data repo: add this deploy key (Allow write access) to github.com/" + REPO +
                               " > Settings > Deploy keys:\n\n" + pub)
            if r == "ok":
                store.kv_set("datarepo_key_sent", True)
        except Exception:
            pass
    if not pub or _free() < MIN_FREE or not due():
        return
    _BUSY[0] = True

    def go():
        try:
            run()
        finally:
            _BUSY[0] = False
    threading.Thread(target=go, daemon=True, name="datarepo").start()
