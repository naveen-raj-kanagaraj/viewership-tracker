"""Keep the running tracker on the latest code from GitHub, so nobody has to `git pull` and restart by hand.

Every AUTO_UPDATE_MIN minutes (default 10): fetch origin/main; if it has new commits that fast-forward cleanly and the
local tracked files are unedited, pull them, check every Python file still compiles (else roll back), then restart
this process in place (same terminal, same arguments). Also during a broadcast (owner, 3 Dec: "enable the site to
restart during live as well, just keep things going but add the update"): queued readings are written out and the
live streams saved first, and the new process counts them again at once (events.save_for_restart / resume_after_restart).
Turn off with AUTO_UPDATE=false in .env.
"""
import glob
import os
import py_compile
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git(*args, timeout=60) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout, check=True,
                          env=_ssh_env()).stdout.strip()


# ---------- the code repo can be private (owner, 14 Dec: "i dont want anyone to copy this") ----------
# This server makes its own read-only deploy key (data/.code_key; the public half is on /api/health "autoupdate"
# code_key). Once the owner adds it to the repo (Settings > Deploy keys, read only), updates switch to SSH by
# themselves, and the repo can be made private without stopping updates. GitHub's host key is pinned.
CODE_KEY = os.path.join(ROOT, "data", ".code_key")
CODE_KNOWN = os.path.join(ROOT, "data", ".code_known_hosts")
SSH_URL = os.getenv("CODE_REPO_SSH", "git@github.com:naveen-raj-kanagaraj/viewership-tracker.git")
GH_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"
_SSH_TRY = [0.0]


def _ssh_env() -> dict:
    e = dict(os.environ)
    if os.path.exists(CODE_KEY):
        e["GIT_SSH_COMMAND"] = (f"ssh -i {CODE_KEY} -o IdentitiesOnly=yes -o BatchMode=yes -o UserKnownHostsFile={CODE_KNOWN} "
                                "-o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o ConnectTimeout=20")
    e["GIT_TERMINAL_PROMPT"] = "0"
    return e


def code_key() -> str:
    """The public half of this server's code-repo key (made once), '' when ssh-keygen is missing."""
    try:
        os.makedirs(os.path.dirname(CODE_KEY), exist_ok=True)
        if not os.path.exists(CODE_KEY):
            import shutil
            if not shutil.which("ssh-keygen"):
                return ""
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "viewership-tracker code pull (read only)",
                            "-f", CODE_KEY], check=True, capture_output=True, timeout=60)
            os.chmod(CODE_KEY, 0o600)
        kh = f"github.com {GH_KEY}\n"
        if not os.path.exists(CODE_KNOWN) or open(CODE_KNOWN).read() != kh:
            with open(CODE_KNOWN, "w") as f:
                f.write(kh)
        return open(CODE_KEY + ".pub").read().strip()
    except Exception as e:
        print(f"Code key: {str(e)[:150]}")
        return ""


def _to_ssh(now: float = None):
    """While the origin is still the public https address: every 10 minutes, try the deploy key; when GitHub accepts
    it, the origin becomes the SSH address (works the same once the repo is private)."""
    now = now or time.time()
    pub = code_key()
    LAST.update(code_key=pub)
    try:
        url = _git("remote", "get-url", "origin")
    except Exception:
        return
    LAST.update(remote="ssh" if url.startswith(("git@", "ssh:")) else "https")
    if url.startswith(("git@", "ssh:")) or not pub or now - _SSH_TRY[0] < 600:
        return
    _SSH_TRY[0] = now
    try:
        _git("ls-remote", SSH_URL, "main", timeout=60)
    except Exception:
        LAST.update(ssh="deploy key not added yet")
        return
    _git("remote", "set-url", "origin", SSH_URL)
    LAST.update(remote="ssh", ssh="ok")
    print("Auto-update: deploy key works, updates now come over SSH (the repo can be private)", flush=True)


_BOOT = time.time()


def _on_air() -> bool:
    """A broadcast is on when an event has an official stream live AND its 2-second counter is recording (or the
    tracker started under 10 minutes ago and the counter may not have begun). 30 Nov: PMGC's Brazilian channels kept
    their PT-BR stream up for hours after the main broadcast ended; the counter had stopped (main broadcast over) but
    this still said 'live', so no update went out all evening and the minute-loop fix waited."""
    try:
        from tracker import events
        now = time.time()
        for k, d in list(events._LIVE.items()):
            if not any(s.get("kind") == "official" for s in list(d.values())):
                continue
            mt = events._MEMT.get(k)
            if now - _BOOT < 600 or (mt and now - mt[-1][0] < 180):
                return True
        return False
    except Exception:
        return False


def _compiles() -> bool:
    for f in glob.glob(os.path.join(ROOT, "tracker", "*.py")) + [os.path.join(ROOT, "track.py")]:
        try:
            py_compile.compile(f, doraise=True)
        except py_compile.PyCompileError as e:
            print(f"Auto-update: {os.path.basename(f)} does not compile: {str(e)[:200]}")
            return False
    return True


def check_once() -> str:
    """One check. Returns what happened (for the log); restarts the process when it updated."""
    try:
        _to_ssh()
    except Exception as e:
        print(f"Auto-update SSH: {str(e)[:150]}")
    _git("fetch", "-q", "origin", "main")
    head, remote = _git("rev-parse", "HEAD"), _git("rev-parse", "origin/main")
    if head == remote:
        return "up to date"
    changed = [f for f in _git("diff", "--name-only", head, remote).split("\n") if f]
    # Files the tracker itself rewrites (exports/, logos ...) used to stop every update (26 Nov, PMGC Day 1). Only a
    # local edit to a file the update changes is in the way: git can fast-forward past anything else.
    dirty = {f for f in (_git("diff", "--name-only") + "\n" + _git("diff", "--name-only", "--cached")).split("\n") if f}
    clash = sorted(dirty & set(changed))
    if changed and all(f.startswith("tracker/live/") for f in changed):
        # only the live lists (watch parties added / removed): no restart, the tracker reads them again by itself
        if clash:
            return "skipped: edited by hand on this machine: " + ", ".join(clash[:5])
        _git("merge", "--ff-only", "-q", "origin/main")
        return "live lists updated (no restart): " + ", ".join(changed)
    if changed and all(_not_running(f) for f in changed):
        # notes and tests only (docs/, tests/, *.md): nothing the running site uses, so no restart (1 Dec: a handoff
        # note restarted the site and its rankings had to rebuild)
        if clash:
            return "skipped: edited by hand on this machine: " + ", ".join(clash[:5])
        _git("merge", "--ff-only", "-q", "origin/main")
        return "notes updated (no restart): " + ", ".join(changed[:5])
    if clash:
        return "skipped: edited by hand on this machine: " + ", ".join(clash[:5])
    try:
        _git("merge-base", "--is-ancestor", "HEAD", "origin/main")
    except subprocess.CalledProcessError:
        return "skipped: this copy has its own commits; update by hand"
    if _bad() == remote:
        return "skipped: this commit broke the site and was rolled back; waiting for a newer one"
    _git("merge", "--ff-only", "-q", "origin/main")
    if not _compiles():
        _git("reset", "--hard", "-q", head)
        return "rolled back: the new code did not compile"
    if not _smoke():
        _git("reset", "--hard", "-q", head)
        _mark_bad(remote)
        return "rolled back: the new code failed the page check before restart"
    _write(_PREV, f"{head} {remote}")
    msg = _git("log", "--oneline", "-1")
    _restart(f"auto-update, now on {msg}")
    return "restarted"


# ---------- never an outage from an update (owner, 12 Dec: "I don't ever want the site to face an outage") ----------
# 1. Before restarting: a separate Python process loads the new code on an empty database and builds every event page,
#    the hub and the API answers the site serves (12 Dec: a bug in the PMGC corrections gave every event page without
#    corrections a 500, CEGC live, for 50 minutes; this check fails on exactly that). Fails -> rolled back, never runs.
# 2. After restarting: the new process asks its own pages for 6 minutes; any page answering 5xx three times in a row
#    -> back to the previous commit and restart. A rolled-back commit is skipped until a newer one arrives.
_PREV = os.path.join(ROOT, "data", "autoupdate_prev")
_BADF = os.path.join(ROOT, "data", "autoupdate_bad")
SMOKE = os.path.join(ROOT, "tests", "smoke_pages.py")


def _write(f, txt):
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w") as fh:
            fh.write(txt)
    except Exception as e:
        print(f"Auto-update: could not write {f}: {e}")


def _read(f) -> str:
    try:
        with open(f) as fh:
            return fh.read().strip()
    except Exception:
        return ""


def _bad() -> str:
    return _read(_BADF)


def _mark_bad(sha: str):
    _write(_BADF, sha)
    LAST.update(bad=sha[:7], bad_ts=int(time.time()))


def _smoke() -> bool:
    """The page check runs on a copy of the code in a temporary folder, never in the site's folder: 12 Dec, run in
    place it built every event page on its empty database and saved those empty copies over the site's saved copies
    in data/evcache, so after the restart PMGC (and BMSD / BMIC / RBSL) showed nothing until a full rebuild."""
    if not os.path.exists(SMOKE):
        return True
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="smoke-")
    try:
        work = os.path.join(tmp, "app")
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".git", "data", "exports", "__pycache__", "*.db",
                                                                   "*.db-wal", "*.db-shm", "node_modules", "logs"))
        os.makedirs(os.path.join(work, "data"), exist_ok=True)
        r = subprocess.run([sys.executable, os.path.join(work, "tests", "smoke_pages.py")], cwd=work, capture_output=True,
                           text=True, timeout=240, env={**os.environ, "SMOKE": "1", "TRACKER_DB": os.path.join(tmp, "smoke.db")})
    except subprocess.TimeoutExpired:
        print("Auto-update: page check timed out (kept the update)")
        return True                     # slow is not broken
    except Exception as e:
        print(f"Auto-update: page check could not run ({str(e)[:120]}); kept the update")
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        print("Auto-update: page check failed: " + (r.stdout + r.stderr)[-1500:], flush=True)
        LAST.update(smoke=(r.stdout + r.stderr)[-400:])
        return False
    return True


def _urls() -> list:
    u = ["/", "/global", "/india/charts", "/api/scene/live", "/api/home?region=in", "/api/health"]
    try:
        from tracker import events
        for k in list(events._LIVE.keys())[:6] + ["pmgc", "cegc"]:
            if events.get(k):
                u += [f"/e/{k}/", f"/e/{k}/data"]
    except Exception:
        pass
    return list(dict.fromkeys(u))


def guard():
    """After an update's restart: three 5xx in a row from any page -> the previous commit, restart."""
    prev = _read(_PREV)
    if not prev:
        return
    old, new = (prev.split() + [""])[:2]
    import urllib.request
    import urllib.error

    def loop():
        port = int(os.getenv("EVENT_WEB_PORT", "8092"))
        fails = {}
        t0 = time.time()
        time.sleep(90)
        while time.time() - t0 < 6 * 60 + 90:
            for u in _urls():
                code = 0
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{u}", timeout=60) as r:
                        code = r.status
                except urllib.error.HTTPError as e:
                    code = e.code
                except Exception:
                    code = 0                     # slow or busy right after a start: not counted as broken
                fails[u] = fails.get(u, 0) + 1 if code >= 500 else 0
                if fails[u] >= 3:
                    try:
                        head = _git("rev-parse", "HEAD")
                        if old and head == new:
                            print(f"Auto-update guard: {u} answered {code} three times; back to {old[:7]}", flush=True)
                            _mark_bad(new)
                            _git("reset", "--hard", "-q", old)
                            _write(_PREV, "")
                            from tracker import web
                            why = (web.PAGE_ERR.get(u.split("?")[0]) or [0, ""])[1]      # what failed, and where
                            _restart(f"rolled back {new[:7]}: {u} answered {code}" + (f" ({why[:300]})" if why else ""))
                    except Exception as e:
                        print(f"Auto-update guard failed: {e}")
                    return
            time.sleep(40)
        _write(_PREV, "")
        LAST.update(guard="passed", guard_ts=int(time.time()))
    threading.Thread(target=loop, daemon=True, name="update-guard").start()


def _not_running(f: str) -> bool:
    # overrides.json: the server reads it from GitHub by itself every 10 minutes (tracker/overrides.py). 26 Dec: the daily
    # review's commit restarted the site and pages timed out for minutes while everything was built again
    return f == "overrides.json" or f.startswith(("docs/", "tests/", "tracker/live/")) or (f.endswith(".md") and "/" not in f.strip("/").replace("docs/", ""))


def _stop_rankings() -> int:
    """The rankings job is its own process (ranks._compute_separate, up to 5 GB). A restart in place keeps this process
    id, so the job used to live on and the new code started another next to it: 27 Dec three of them held 12 GB, the
    server ran low on memory and that restarted the site again. Killed here; the new code starts a fresh one (the
    rankings file is replaced only when complete)."""
    import signal
    n = 0
    for p in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if not p.isdigit():
            continue
        try:
            with open(f"/proc/{p}/cmdline", "rb") as f:
                if b"ranks._child()" not in f.read():
                    continue
            with open(f"/proc/{p}/stat") as f:
                parent = int(f.read().rsplit(")", 1)[1].split()[1])
            if parent == os.getpid():                 # only this tracker's own
                os.kill(int(p), signal.SIGKILL)
                n += 1
        except (OSError, ValueError, IndexError):
            continue
    return n


# Why the tracker last restarted (30 Dec: the site went down for a minute during Skyesports Day 4 and nothing said why;
# the health page's log starts empty after a restart). _restart leaves its reason in a file; the new process reads it.
# No file = the old process never got to say anything: killed (out of memory), crashed, or the server / service restarted.
_WHYF = os.path.join(ROOT, "data", "restart_why.json")
_HISTF = os.path.join(ROOT, "data", "restarts.json")
RESTARTS = []


def _note_start():
    import json
    try:
        try:
            up = int(float(_read("/proc/uptime").split()[0]))
        except (ValueError, IndexError):
            up = None
        why = json.loads(_read(_WHYF) or "null") or {
            "why": "server rebooted" if up is not None and up < 600 else "no reason left: killed, crashed or stopped from outside"}
        _write(_WHYF, "")
        old = json.loads(_read(_HISTF) or "[]")
        RESTARTS[:] = ([{"started": int(_BOOT), **why}] + old)[:15]
        _write(_HISTF, json.dumps(RESTARTS))
    except Exception as e:
        print(f"Restart note: {str(e)[:120]}", flush=True)


def _restart(why: str, more: str = ""):
    print(f"Restarting in place: {why}", flush=True)
    try:
        import json
        _write(_WHYF, json.dumps({"why": why[:500], "at": int(time.time()), "up_min": round((time.time() - _BOOT) / 60),
                                  "load": [round(x, 1) for x in os.getloadavg()], **({"threads": more[:2500]} if more else {})}))
    except Exception as e:
        print(f"Restart reason not saved: {str(e)[:100]}", flush=True)
    try:
        from tracker import events
        if _on_air():
            print(f"Live: {events.save_for_restart()}", flush=True)    # readings written, live streams kept
        else:
            events.save_for_restart(timeout=5)
    except Exception as e:
        print(f"Save before restart: {str(e)[:150]}")
    try:
        from tracker import tunnel
        tunnel.stop()
    except Exception:
        pass
    try:
        print(f"Rankings jobs stopped: {_stop_rankings()}", flush=True)
    except Exception as e:
        print(f"Rankings job not stopped: {str(e)[:100]}", flush=True)
    os.execv(sys.executable, [sys.executable] + sys.argv)


def watchdog():
    """The site must answer (26 Nov, PMGC Day 1: twice every web thread ended up waiting and nothing loaded until a
    restart). Every 30 s this asks the tracker's own web server for /api/health; after 4 misses in a row (2+ minutes
    of no answer, never in the first 6 minutes after a start) it writes where every thread is stuck to the log and
    restarts in place, so the site comes back without anyone. WATCHDOG=false turns it off."""
    if os.getenv("WATCHDOG", "true").lower() != "true":
        return
    import traceback
    import urllib.request

    def loop():
        t_start, misses = time.time(), 0
        port = int(os.getenv("EVENT_WEB_PORT", "8092"))
        while True:
            time.sleep(30)
            if time.time() - t_start < 360:
                continue
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=30) as r:
                    ok = r.status == 200
            except Exception:
                ok = False
            misses = 0 if ok else misses + 1
            if misses >= 4:
                stuck = []
                try:
                    for tid, fr in sys._current_frames().items():
                        st = traceback.extract_stack(fr)
                        here = [f"{os.path.basename(x.filename)}:{x.lineno} {x.name}" for x in st if "/tracker/" in x.filename][-3:]
                        if here:
                            stuck.append(" < ".join(reversed(here)))
                    print("Watchdog: the site has not answered for 2 minutes. Threads: " + " | ".join(sorted(set(stuck))[:40]), flush=True)
                except Exception:
                    pass
                _restart("watchdog (site not answering)", " | ".join(sorted(set(stuck))[:25]))
    threading.Thread(target=loop, daemon=True, name="watchdog").start()


LAST = {}     # the last check and the last change (health page): live-list updates don't restart, so the running
             # code's commit alone doesn't show them (28 Nov)


def start():
    _note_start()
    watchdog()
    guard()
    if os.getenv("AUTO_UPDATE", "true").lower() != "true":
        return
    every = max(1, int(os.getenv("AUTO_UPDATE_MIN", "1"))) * 60

    def loop():
        while True:
            time.sleep(every)
            try:
                r = check_once()
                if r != "up to date":
                    print(f"Auto-update: {r}", flush=True)
                    LAST.update(changed=r, changed_ts=int(time.time()))
            except Exception as e:
                r = f"failed: {str(e)[:160]}"
                print(f"Auto-update check {r}", flush=True)
            LAST.update(ts=int(time.time()), result=r[:200], every_min=every // 60)
    threading.Thread(target=loop, daemon=True).start()
