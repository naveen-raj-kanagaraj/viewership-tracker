"""Every day's data pushed to a private GitHub repo, in folders by month, day and category (owner, 13 Dec: "i want
everything to be saved maybe like csv or something in the repo. i dont want to lose any data"; "i dont need on telegram
anymore just add to github, maybe create a folder like month day category etc, so that its easy for me to understand
when im searching for data").

Where: DATA_REPO (default naveen-raj-kanagaraj/viewership-data, private), over SSH with this server's own deploy key
(data/.datarepo_key, made here on first start; the public half shows on /api/health "datarepo"; the owner adds it to
the repo with write access). Not the code repo: that one is public, and the data would slow every update.

Layout (see README below):
  2026/12-December/13/live-scan/viewers-every-few-minutes.csv.gz
  2026/12-December/13/channels/daily-peaks.csv
  2026/12-December/13/tournaments/pmgc/streams-ranked.csv  ...
  reference/<name>.csv(.gz)   lists without dates (channels, videos ...), as they are now
  reference/what-each-file-is.csv, reference/schema.sql   (scripts/restore_datarepo.py rebuilds a database)
Small tables are plain .csv (GitHub shows them as a table); the big readings are .csv.gz. A day's readings land in one
file once the day is over (rows from today wait for tomorrow); readings that arrive late for an older day go to
name-2.csv(.gz). Kept out (private): accounts and emails, API keys, the kv store, Predict & Win players / picks /
referrals, search and Ask logs.

How: a blobless, depth-1 fetch of the repo's last commit (trees only), the new files hashed in, one commit made on top
with git plumbing and pushed; the local folder is thrown away after each push, so the server never holds a copy of the
archive. Runs from the minutely loop on its own thread, 01:00 to 12:00 IST only (broadcasts are in the afternoon and
evening): the day's export after 04:30 IST, history since October in pieces of BATCH rows per table every 15 minutes
until it has caught up. Reads are 100,000-rowid slices on a read-only connection (one long read stops the database log
from resetting; see reportzip)."""
import csv
import gzip
import io
import json
import os
import re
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

PRIVATE = {"users", "api_keys", "api_use", "kv", "pw_players", "pw_picks", "pw_bmsd_picks", "pg_entries", "pg_refs", "pg_seen",
           "stat_req", "log", "usage", "spend", "eval", "eval_runs", "eval_sched", "picks", "sqlite_sequence"}
APPEND = {"sc_samples", "ev_samples", "ev_fine", "ev_ticks", "ev_anomalies", "sc_cat", "sc_reg", "sc_intra",
          "sc_refile_log", "moments", "live_curve"}          # insert-only, by rowid
BYTS = {"yt_vhist"}                             # insert-only but WITHOUT ROWID: by ts
STATE_DAY = {"chat_aud"}                        # has a day column but it is a last-seen mark: a list, not a day
# table: (category folder, file name, big = gzipped). Tournament tables go one folder per tournament.
NAMES = {
    "sc_samples": ("live-scan", "viewers-every-few-minutes", True),
    "sc_daily": ("channels", "daily-peaks", False),
    "sc_chstats": ("channels", "subscribers-and-views", False),
    "sc_intra": ("channels", "subscribers-and-views-through-the-day", True),
    "live_curve": ("channels", "big-streams-every-10-seconds", True),
    "sc_india_title": ("channels", "india-stream-titles", False),
    "sc_titles": ("channels", "stream-titles", False),
    "sc_cat": ("games", "game-viewers", True),
    "sc_reg": ("games", "game-viewers-by-region", True),
    "sc_reg_day": ("games", "daily-peaks-by-region", False),
    "ev_ticks": ("tournaments", "total-viewers", True),
    "ev_samples": ("tournaments", "streams-every-30-seconds", True),
    "ev_fine": ("tournaments", "streams-every-2-seconds", True),
    "ev_anomalies": ("tournaments", "sudden-jumps", False),
    "sc_tour_ch": ("tournaments", "channels-per-tournament", False),
    "yt_vhist": ("videos", "video-stats-history", True),
    "chat_stream": ("chat", "chat-per-stream", False),
    "sc_superchat": ("chat", "super-chats", False),
    "moments": ("moments", "moments", False),
    "sc_refile_log": ("system", "category-fixes-log", False),
}
LISTS = {"sc_channels": "channels", "yt_videos": "videos", "ev_streams": "tournament-streams", "sc_tour": "tournaments",
         "sc_vstreams": "live-streams", "chat_aud": "chat-audience", "chat_lang": "chat-languages",
         "chat_overlap": "chat-overlap", "ch_profile": "channel-profiles", "ch_metrics": "channel-metrics",
         "ch_period": "channel-metrics-by-period", "ch_bench": "benchmarks", "yt_card": "video-games",
         "yt_vcurve": "video-view-curves", "yt_comments": "top-comments", "alias": "search-aliases",
         "pw_questions": "predict-questions"}
BIG_LIST = 50_000                               # lists over this many rows are gzipped
WEEKLY_ROWS = 300_000                           # lists bigger than this go once a week (Sunday)
BATCH = int(os.getenv("DATA_REPO_BATCH", "300000"))    # rows per table per run while catching up (20 Dec: 2M made the
# first run longer than the gaps between the site's restarts, and a cut run saves nothing; small runs push often)
STEP = 100_000
SHORT_LIVED = 3                                 # times BATCH for sc_samples: its rows are deleted after 3 days
DAYS_PER_RUN = int(os.getenv("DATA_REPO_DAYS", "2"))   # day files per run while catching up (20 Dec: the first run wrote
# every day since October of every day table at once, ran 6+ hours, filled the disk and never pushed)
PASS_STEP, PASS_SECS, PASS_REST = 50_000, 1200, 0.05      # yt_vhist: rows per read, seconds per run, pause between reads
PART = 90 * 1024 * 1024                         # GitHub refuses files over 100 MB
MIN_FREE = 6e9
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
_BUSY = [False]


def _now():
    return time.time()


def _day(ts) -> str:
    return datetime.fromtimestamp(int(ts), IST).strftime("%Y-%m-%d")


def _start(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=IST).timestamp())


def folder(day: str) -> str:
    """2026-12-13 -> 2026/12-December/13"""
    if not day or len(day) != 10:
        return "undated"
    y, m, d = day.split("-")
    return f"{y}/{m}-{MONTHS[int(m) - 1]}/{d}"


def _ro():
    c = sqlite3.connect(f"file:{store.DB_PATH}?mode=ro", uri=True, timeout=30, check_same_thread=False, factory=store._RConn)
    store._ALL_READERS.add(c)                 # the disk emergency can stop this long read (store.hard_reset)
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
                            "-o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o ConnectTimeout=20 -o ServerAliveInterval=30 -o ServerAliveCountMax=10")
    e.update(GIT_AUTHOR_NAME="letsgrowesports tracker", GIT_AUTHOR_EMAIL="tracker@letsgrowesports.com",
             GIT_COMMITTER_NAME="letsgrowesports tracker", GIT_COMMITTER_EMAIL="tracker@letsgrowesports.com",
             GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    return e


def _git(*a, cwd=None, env=None, timeout=3600) -> str:
    r = subprocess.run(["git", *a], cwd=cwd or WORK, env=env or _env(), capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: {(r.stderr or r.stdout).strip()[:700]}")   # the first lines say why
    return r.stdout.strip()


def push(files: dict, msg: str, url: str = None) -> str:
    """files: {path in the repo: (local file, mode)}; mode "put" replaces the file, "add" never does: when the path is
    taken (more readings of a day that already has a file) it becomes name-2, name-3 ... One commit on top of the
    remote's main; returns the commit id ('' when nothing changed). The local folder holds trees only and is removed."""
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
        _git("config", "core.bigFileThreshold", "1m")        # the files are gzipped already: comparing them with each
        _git("config", "pack.threads", "1")                  # other only costs the server memory and time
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
        listed = [x.split("\t", 1) for x in _git("ls-files", "-s", "-z", env=env).split("\0") if x] if parent else []
        taken = {name for _, name in listed}
        have = {meta.split()[1] for meta, _ in listed}
        for path, (local, mode) in sorted(files.items()):
            if mode == "add":
                path = free_name(path, taken)
            taken.add(path)
            # A file GitHub already has (a list that did not change) is only named: writing it makes git look for its
            # copy here, which the blobless fetch never downloads, and the whole run was lost (27 Dec)
            sha = _git("hash-object", local)
            if sha not in have:
                _git("hash-object", "-w", local)
            _git("update-index", "--add", "--cacheinfo", f"100644,{sha},{path}", env=env)
        tree = _git("write-tree", "--missing-ok", env=env)
        if parent and tree == _git("rev-parse", parent + "^{tree}"):
            return ""
        commit = _git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg)
        # --no-thin: a thin pack stores a replaced file (reference/channels.csv) as changes to GitHub's old copy, which
        # this folder never downloads, so every push that updated a list failed (26 Dec; the first push had none)
        _git("push", "-q", "--no-thin", "origin", f"{commit}:refs/heads/main")
        return commit
    finally:
        shutil.rmtree(WORK, ignore_errors=True)


def free_name(path: str, taken: set) -> str:
    """folder/name.csv(.gz) -> the first of name, name-2, name-3 ... not in taken."""
    ext = ".csv.gz" if path.endswith(".csv.gz") else ".csv"
    stem = path[: -len(ext)]
    n, p = 1, path
    while p in taken:
        n += 1
        p = f"{stem}-{n}{ext}"
    return p


# ---------------- writing CSV ----------------
class _Out:
    """CSV (gzipped when gz) in parts under PART bytes; same rows give the same bytes (gzip mtime 0), so an unchanged
    list adds nothing to the repo. .files: [(repo path, local file)]."""

    def __init__(self, tmp, path, header, gz):
        self.tmp, self.path, self.header, self.gz = tmp, path, header, gz
        self.n, self.files, self.rows = 0, [], 0
        self._open()

    def _open(self):
        self.n += 1
        ext = ".csv.gz" if self.gz else ".csv"
        repo = f"{self.path}{ext}" if self.n == 1 else f"{self.path}-{self.n}{ext}"
        local = os.path.join(self.tmp, repo.replace("/", "__"))
        self.raw = open(local, "wb")
        self.z = gzip.GzipFile(filename="", mode="wb", fileobj=self.raw, mtime=0, compresslevel=6) if self.gz else None
        self.txt = io.TextIOWrapper(self.z or self.raw, encoding="utf-8", newline="")
        self.w = csv.writer(self.txt)
        self.w.writerow(self.header)
        self.files.append((repo, local))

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
        if not self.raw.closed:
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
    return "list"


def _place(t):
    """(category, file name, gz) for a dated table; an unknown table goes to other/<table>."""
    return NAMES.get(t) or ("other", t, True)


def _slices(c, t, lo, hi, where="", args=()):
    a = lo
    while a < hi:
        b = min(a + STEP, hi)
        yield from c.execute(f"SELECT rowid, * FROM {t} WHERE rowid > ? AND rowid <= ?{where}", (a, b) + args).fetchall()
        a = b


def _event_dir(r, cols, rowid_first):
    if "event" in cols:
        v = r[cols.index("event") + (1 if rowid_first else 0)]
        return "/" + str(v or "unknown").replace("/", "-")
    return ""


class _Run:
    def __init__(self, tmp):
        self.tmp, self.files, self.outs, self.total = tmp, {}, {}, 0

    def out(self, path, header, gz, mode):
        o = self.outs.get(path)
        if o is None:
            o = self.outs[path] = (_Out(self.tmp, path, header, gz), mode)
        return o[0]

    def close(self):
        for o, mode in self.outs.values():
            o.close()
            self.total += o.rows
            for repo, local in o.files:
                self.files[repo] = (local, mode)
        self.outs = {}


def _summaries(c, run: "_Run", day: str):
    """tournaments/<event>/day-summary.csv and streams-ranked.csv for a closed day, from the tracker's own readings."""
    t0, t1 = _start(day), _start(day) + 86400
    try:
        from tracker import events as _ev, platforms as _pl
        names = {k: (v or {}).get("name") or k for k, v in _ev.events().items()}
        link = _pl.link
    except Exception:
        names, link = {}, (lambda v: "")
    tf = lambda ts: datetime.fromtimestamp(ts, IST).strftime("%I:%M:%S %p") if ts else ""
    for (key,) in c.execute("SELECT DISTINCT event FROM ev_streams").fetchall():
        ticks = c.execute("SELECT ts, total, official, watch, community FROM ev_ticks WHERE event=? AND ts>=? AND ts<?",
                          (key, t0, t1)).fetchall()
        if not ticks:
            continue
        meta = {r[0]: r for r in c.execute("SELECT vid, channel, kind, title FROM ev_streams WHERE event=?", (key,))}
        st = {}
        for ts, vid, v in c.execute("SELECT ts, vid, viewers FROM ev_samples WHERE event=? AND ts>=? AND ts<?",
                                    (key, t0, t1)):
            s = st.setdefault(vid, [0, 0, 0, 0])          # peak, peak at, sum, readings
            v = v or 0
            if v > s[0]:
                s[0], s[1] = v, ts
            s[2] += v
            s[3] += 1
        pk = max(ticks, key=lambda r: r[1] or 0)
        d = f"{folder(day)}/tournaments/{key}"
        o = run.out(f"{d}/day-summary", ["Date", "Tournament", "Peak viewers", "Peak time (IST)", "Average viewers",
                                         "Official peak", "Watch-party peak", "Community peak", "Streams"], False, "put")
        o.row([day, names.get(key, key), pk[1] or 0, tf(pk[0]), round(sum(r[1] or 0 for r in ticks) / len(ticks)),
               max(r[2] or 0 for r in ticks), max(r[3] or 0 for r in ticks), max(r[4] or 0 for r in ticks), len(st)])
        o = run.out(f"{d}/streams-ranked", ["Date", "Rank", "Channel", "Platform", "Type", "Peak viewers",
                                            "Peak time (IST)", "Average viewers", "Title", "Link"], False, "put")
        for i, (vid, s) in enumerate(sorted(st.items(), key=lambda kv: -kv[1][0]), 1):
            m = meta.get(vid) or (vid, "", "", "")
            plat = vid.split(":", 1)[0] if ":" in vid else "youtube"
            try:
                url = link(vid)
            except Exception:
                url = ""
            o.row([day, i, m[1], plat.title(), m[2], s[0], tf(s[1]), round(s[2] / max(1, s[3])), m[3], url])


def _kv(c, key):
    try:
        r = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r and r[0] else None
    except Exception:
        return None


def export_once(tmp: str, now: float = None, batch: int = None, full: bool = True) -> tuple:
    """Writes this run's files into tmp. Returns ({repo path: (local file, mode)}, {kv mark: value to set after the
    push}, rows written, behind); behind = True when a table still has history left. full=False (catch-up runs):
    only the readings; the per-day tables, summaries and lists go once a day."""
    now = now or _now()
    batch = batch or BATCH
    today = _day(now)
    t_today = _start(today)
    c = _ro()
    run = _Run(tmp)
    marks, behind = {}, False
    # Heavy tables (lists over WEEKLY_ROWS, yt_vhist): never with the day's normal data, one per run after it, so a
    # slow or cut one loses only itself (29 Dec: hours on chat_aud and nothing had reached GitHub for a day)
    more_was, more, heavy = bool(store.kv_get("datarepo_more")) and not full, False, 1 if full else 0
    try:
        tables = sorted(_tables(c), key=lambda t: t == "chat_aud")        # the slowest one last
        done_days = set(store.kv_get("datarepo_days") or [])
        sunday = datetime.fromtimestamp(now, IST).weekday() == 6
        first = store.kv_get("datarepo_first_day")
        if not first:                                 # the earliest day any day table has
            ds = []
            for t in tables:
                if _kind(t, _cols(c, t)) == "day":
                    try:
                        v = c.execute(f"SELECT MIN(day) FROM {t}").fetchone()[0]
                    except sqlite3.Error:
                        v = None
                    if v and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
                        ds.append(str(v))
            first = max(min(ds), "2026-10-01") if ds else today
        d0, pend_all = datetime.strptime(first, "%Y-%m-%d"), []
        while d0.strftime("%Y-%m-%d") < today:
            if d0.strftime("%Y-%m-%d") not in done_days:
                pend_all.append(d0.strftime("%Y-%m-%d"))
            d0 += timedelta(days=1)
        todo = pend_all[:DAYS_PER_RUN]                # the oldest days not out yet, a few a run
        behind |= len(pend_all) > len(todo)
        for t in tables:
            cols = _cols(c, t)
            kind = _kind(t, cols)
            if not full and kind not in ("append", "day") and not more_was:
                continue
            RUN["step"] = f"reading {t} ({run.total:,} rows so far)"
            if kind == "append":
                lo = int(store.kv_get(f"datarepo_rowid:{t}") or 0)
                top = c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0
                # Rows the tracker has dropped already (sc_samples keeps SCENE_KEEP_DAYS) are jumped over: counting
                # through them 300,000 at a time, no live-scan reading had reached GitHub by 27 Dec
                lo = max(lo, (c.execute(f"SELECT MIN(rowid) FROM {t}").fetchone()[0] or 1) - 1)
                hi = min(top, lo + batch * (SHORT_LIVED if t == "sc_samples" else 1))
                if hi <= lo:
                    continue
                cat, name, gz = _place(t)
                tsi = 1 + cols.index("ts")
                mark, stopped = lo, False
                for r in _slices(c, t, lo, hi):
                    ts = r[tsi]
                    if ts and ts >= t_today:              # today's readings wait for tomorrow (one file per day)
                        stopped = True
                        break
                    d = _day(ts) if ts else ""
                    run.out(f"{folder(d)}/{cat}{_event_dir(r, cols, True)}/{name}", ["rowid"] + cols, gz, "add").row(r)
                    mark = r[0]
                if not stopped:
                    mark = hi
                    behind |= hi < top
                marks[f"datarepo_rowid:{t}"] = mark
            elif kind == "byts":
                # yt_vhist has no ts index, so new rows are found by going through the whole table. One SELECT for it
                # ran 4 hours, kept the database log from being reset (6 GB, pages 40-60 s) until the disk emergency cut
                # it, and the whole run was lost (29 Dec). Now short reads in key order, PASS_SECS a run; the next run
                # carries on from the saved place.
                ps = store.kv_get(f"datarepo_pass:{t}") or None
                if not ps and (store.kv_get("datarepo_behind") is not False
                               or int(store.kv_get(f"datarepo_ts:{t}") or 0) >= t_today - 1):
                    continue                          # a new pass only after catch-up, once a day
                if heavy:
                    more = True
                    continue
                heavy = 1
                RUN["step"] = f"reading {t}"
                ps = ps or {"lo": int(store.kv_get(f"datarepo_ts:{t}") or 0), "hi": t_today - 1, "at": ["", 0]}
                cat, name, gz = _place(t)
                tsi, at, began = cols.index("ts"), tuple(ps["at"]), time.time()
                while True:
                    rows = c.execute(f"SELECT * FROM {t} WHERE (vid, ts) > (?, ?) ORDER BY vid, ts LIMIT ?",
                                     (*at, PASS_STEP)).fetchall()
                    for r in rows:
                        if ps["lo"] < r[tsi] <= ps["hi"]:
                            run.out(f"{folder(_day(r[tsi]))}/{cat}{_event_dir(r, cols, False)}/{name}", cols, gz, "add").row(r)
                    if len(rows) < PASS_STEP:
                        marks[f"datarepo_ts:{t}"], marks[f"datarepo_pass:{t}"] = ps["hi"], None
                        break
                    at = (rows[-1][cols.index("vid")], rows[-1][tsi])
                    if time.time() - began > PASS_SECS:
                        marks[f"datarepo_pass:{t}"] = {**ps, "at": list(at)}
                        more = True
                        break
                    time.sleep(PASS_REST)             # no read open: the log can be reset
            elif kind == "day":
                cat, name, gz = _place(t)
                for d in todo:                            # one day at a time (the daily tables' keys start with day)
                    for r in c.execute(f"SELECT * FROM {t} WHERE day = ?", (d,)):
                        run.out(f"{folder(d)}/{cat}{_event_dir(r, cols, False)}/{name}", cols, gz, "put").row(r)
            else:
                prev = store.kv_get(f"datarepo_state:{t}") or 0
                if prev and _day(prev) == today:
                    continue
                try:                                  # about how many rows (MAX(rowid): no full count of a big table)
                    n = c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0
                except sqlite3.OperationalError:      # WITHOUT ROWID
                    n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                if n > WEEKLY_ROWS and (not sunday and prev or store.kv_get("datarepo_behind") is not False):
                    continue                          # big lists: weekly, and only once the days have caught up (20 Dec)
                if n > WEEKLY_ROWS:
                    if heavy:
                        more = True
                        continue
                    heavy = 1
                    RUN["step"] = f"reading {t} (about {n:,} rows)"
                o = run.out(f"reference/{LISTS.get(t, t)}", cols, n > BIG_LIST, "put")
                try:
                    top = c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0
                    rows = (r[1:] for r in _slices(c, t, 0, top))
                except sqlite3.OperationalError:          # WITHOUT ROWID
                    rows = c.execute(f"SELECT * FROM {t}")
                for r in rows:
                    o.row(r)
                marks[f"datarepo_state:{t}"] = int(now)
        marks["datarepo_more"] = more
        if "ev_streams" in tables:
            for k in todo:
                _summaries(c, run, k)
        if todo:
            marks["datarepo_days"] = sorted(done_days | set(todo))
        if full:
            marks["datarepo_full"] = today
            schema = "\n".join(r[1] + ";" for r in c.execute(
                "SELECT tbl_name, sql FROM sqlite_master WHERE type IN ('table','index') AND sql IS NOT NULL "
                "ORDER BY type DESC, name") if r[0] not in PRIVATE and not r[0].startswith("sqlite_"))
            p = os.path.join(tmp, "schema.sql")
            open(p, "w").write(schema + "\n")
            run.files["reference/schema.sql"] = (p, "put")
            p = os.path.join(tmp, "manifest.csv")
            with open(p, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["file name", "folder", "database table", "what it is"])
                for t in tables:
                    if t in NAMES:
                        cat, name, gz = NAMES[t]
                        w.writerow([name, f"<year>/<month>/<day>/{cat}" + ("/<tournament>" if t.startswith("ev_") else ""),
                                    t, ABOUT.get(t, "")])
                    elif t in LISTS:
                        w.writerow([LISTS[t], "reference", t, ABOUT.get(t, "")])
                    else:
                        w.writerow([t, "other" if _kind(t, _cols(c, t)) != "list" else "reference", t, ""])
                w.writerow(["day-summary", "<year>/<month>/<day>/tournaments/<tournament>", "",
                            "the day's peak, time, average and split (tracker readings)"])
                w.writerow(["streams-ranked", "<year>/<month>/<day>/tournaments/<tournament>", "",
                            "every stream of the day ranked by peak, with average and link"])
            run.files["reference/what-each-file-is.csv"] = (p, "put")
            # the owner's decisions in /admin/tools (owner, 14 Dec: "i want to commit on github"): numbers, channel
            # verdicts, event switches, strap and organisers, so they are in GitHub too and can be restored
            adm = {k: _kv(c, k) for k in ("admin_presets", "admin_tour_fix", "overrides_admin", "hub_strap", "orgs")}
            p = os.path.join(tmp, "admin-settings.json")
            open(p, "w").write(json.dumps(adm, indent=1, sort_keys=True, default=str) + "\n")
            run.files["reference/admin-settings.json"] = (p, "put")
    finally:
        run.close()
        c.close()
    return run.files, marks, run.total, behind


ABOUT = {
    "sc_samples": "every live stream's viewers, every few minutes (channel id, viewers, game)",
    "sc_daily": "each channel's peak, peak time and minutes live per game for the day",
    "sc_chstats": "each channel's subscribers, total views and videos for the day",
    "sc_intra": "subscribers and views read through the day",
    "sc_india_title": "the stream title that decided a channel counts as India",
    "sc_titles": "every title each Indian live stream had that day: stream id, game, first and last time seen, peak",
    "sc_cat": "viewers and streams per game over the day",
    "sc_reg": "viewers and streams per game per region over the day",
    "sc_reg_day": "each game's daily peak per region",
    "ev_ticks": "the tournament's total viewers (official / watch party / community) every few seconds",
    "ev_samples": "every tournament stream's viewers about every 30 seconds",
    "ev_fine": "every tournament stream's viewers every 2 seconds (finals)",
    "ev_anomalies": "sudden jumps or drops the tracker flagged",
    "sc_tour_ch": "channels that streamed a tournament that day, with peaks",
    "yt_vhist": "YouTube video views / likes / comments read over time",
    "chat_stream": "chat messages and chatters per stream",
    "sc_superchat": "super chats and stickers",
    "moments": "notable moments (records, milestones)",
    "sc_refile_log": "streams moved to another game by the tracker's checks",
    "sc_channels": "every tracked channel: platform, name, link, logo, country",
    "yt_videos": "YouTube videos: title, views, likes, published",
    "ev_streams": "every stream counted for a tournament: channel, type, peak",
    "sc_tour": "tournaments: peak, peak time, first seen",
    "sc_vstreams": "YouTube live streams seen: first and last seen",
}


README = """# viewership-data

Everything the letsgrowesports tracker records, saved by the server every morning (about 4:30 AM IST).
Times are IST. Small files are plain .csv (GitHub shows them as a table); the big readings are .csv.gz
(open with Excel / Google Sheets after unzipping, or pandas).

## Where to look

```
2026/
  12-December/
    13/
      live-scan/      viewers-every-few-minutes        every live stream, every few minutes
      channels/       daily-peaks                      each channel's peak per game that day
                      subscribers-and-views            subscribers, views, videos that day
      games/          game-viewers, daily-peaks-by-region
      tournaments/    <tournament>/day-summary         the day's peak, time, average, split
                      <tournament>/streams-ranked      every stream ranked by peak, with link
                      <tournament>/total-viewers, streams-every-30-seconds, streams-every-2-seconds
      videos/         video-stats-history
      chat/           chat-per-stream, super-chats
reference/            channels, videos, tournaments ... (lists, as of the last save)
                      what-each-file-is.csv (every file explained), schema.sql
```

A day's folder is written once the day is over. A file ending in -2, -3 holds readings that arrived late or a
very large day split in parts. Older versions of the reference lists are in this repo's history.

Rebuild the full database: `python3 scripts/restore_datarepo.py <this folder> restored.db` (script in the tracker
repo). Private data (accounts, emails, API keys, Predict & Win players) is never saved here.
"""


RUN = {"since": 0, "step": ""}     # what a run is doing now (20 Dec: a long first run showed nothing in /api/health)


def run(now: float = None, batch: int = None, full: bool = None) -> dict:
    """One export + push. Marks move only after GitHub accepted the push. full: None = once a day."""
    RUN.update(since=int(time.time()), step="checking GitHub access")
    try:
        return _run(now, batch, full)
    finally:
        RUN.update(since=0, step="")


def _run(now: float = None, batch: int = None, full: bool = None) -> dict:
    now = now or _now()
    tmp = os.path.join(DATA, "datarepo_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    t0 = time.time()
    try:
        _git("ls-remote", _url(), cwd=DATA, timeout=120)    # no access yet (deploy key not added): stop before reading
        if full is None:
            full = store.kv_get("datarepo_full") != _day(now)
        RUN["step"] = "reading the data"
        files, marks, rows, behind = export_once(tmp, now, batch, full)
        RUN["step"] = f"pushing {len(files)} files ({rows:,} rows)"
        rp = os.path.join(tmp, "README.md")
        open(rp, "w").write(README)
        files["README.md"] = (rp, "put")
        mb = sum(os.path.getsize(f) for f, _ in files.values()) / 1e6
        commit = push(files, f"data saved {datetime.fromtimestamp(now, IST):%d %b %Y %H:%M} IST ({rows:,} rows)")
        for k, v in marks.items():
            store.kv_set(k, v)
        store.kv_set("datarepo_behind", behind)
        if not behind and not store.kv_get("datarepo_more") and (full or store.kv_get("datarepo_full") == _day(now)):   # the lists went out in an earlier run today
            store.kv_set("datarepo_daily", _day(now))
        out = {"result": "ok", "commit": commit[:10], "rows": rows, "mb": round(mb, 1), "files": len(files),
               "behind": behind, "full": full, "secs": round(time.time() - t0), "ts": int(now)}
    except Exception as e:
        fails = ((store.kv_get("datarepo_last") or {}).get("fails") or 0) + 1
        out = {"result": "failed: " + str(e)[:700], "ts": int(now), "secs": round(time.time() - t0), "fails": fails}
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
    res = str(last.get("result"))
    return {"repo": REPO, "pubkey": pub, "last": last, "daily_done": store.kv_get("datarepo_daily"),
            "running": {"min": round((time.time() - RUN["since"]) / 60), "step": RUN["step"]} if RUN["since"] else None,
            "free_gb": round(_free() / 1e9, 1), "min_free_gb": MIN_FREE / 1e9, "due": due(),
            "catching_up": bool(store.kv_get("datarepo_behind") or store.kv_get("datarepo_more")),
            "state": "ok" if res == "ok" else ("waiting for the deploy key" if not last or "denied" in res
                                               or "publickey" in res or "not found" in res.lower() else "error")}


def due(now: float = None):
    """'daily' / 'catchup' / None. 01:00-12:00 IST; daily after 04:30 once per day; catch-up every 15 minutes; after a
    failure, again in an hour. Until the first push has worked: any hour, again 15 minutes after a failure."""
    now = now or _now()
    n = datetime.fromtimestamp(now, IST)
    last = store.kv_get("datarepo_last") or {}
    gap = now - (last.get("ts") or 0)
    # a failed run reads for up to an hour: failures in a row wait longer each time (15 min, 30 min ... 6 h), 26 Dec
    wait = min(6 * 3600, 900 * 2 ** min(10, max(0, (last.get("fails") or 1) - 1)))
    if last and last.get("result") != "ok" and gap < wait + (last.get("secs") or 0):
        return None
    if not store.kv_get("datarepo_daily") and not store.kv_get("datarepo_full"):
        return "catchup"                          # never pushed yet: start now, any hour (owner, 19 Dec: "you can do it now")
    if not (1 <= n.hour < 12):
        return None
    if last and last.get("result") != "ok" and gap < 3600:
        return None
    if (store.kv_get("datarepo_behind") or store.kv_get("datarepo_more")) and gap >= 900:
        return "catchup"
    if store.kv_get("datarepo_daily") != _day(now) and (n.hour, n.minute) >= (4, 30) and gap >= 900:
        return "daily"
    return None


def tick():
    """From the minutely loop: makes the key once, starts a due run on its own thread."""
    if os.getenv("DATA_REPO_ENABLED", "1") == "0" or _BUSY[0]:
        return
    pub = ensure_key()
    if not pub or _free() < MIN_FREE or not due():
        return
    _BUSY[0] = True

    def go():
        try:
            run()
        finally:
            _BUSY[0] = False
    threading.Thread(target=go, daemon=True, name="datarepo").start()
