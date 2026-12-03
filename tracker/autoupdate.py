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
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout, check=True).stdout.strip()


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
    _git("merge", "--ff-only", "-q", "origin/main")
    if not _compiles():
        _git("reset", "--hard", "-q", head)
        return "rolled back: the new code did not compile"
    msg = _git("log", "--oneline", "-1")
    _restart(f"auto-update, now on {msg}")
    return "restarted"


def _not_running(f: str) -> bool:
    return f.startswith(("docs/", "tests/")) or (f.endswith(".md") and "/" not in f.strip("/").replace("docs/", ""))


def _restart(why: str):
    print(f"Restarting in place: {why}", flush=True)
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
                try:
                    stuck = []
                    for tid, fr in sys._current_frames().items():
                        st = traceback.extract_stack(fr)
                        here = [f"{os.path.basename(x.filename)}:{x.lineno} {x.name}" for x in st if "/tracker/" in x.filename][-3:]
                        if here:
                            stuck.append(" < ".join(reversed(here)))
                    print("Watchdog: the site has not answered for 2 minutes. Threads: " + " | ".join(sorted(set(stuck))[:40]), flush=True)
                except Exception:
                    pass
                _restart("watchdog (site not answering)")
    threading.Thread(target=loop, daemon=True, name="watchdog").start()


LAST = {}     # the last check and the last change (health page): live-list updates don't restart, so the running
             # code's commit alone doesn't show them (28 Nov)


def start():
    watchdog()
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
