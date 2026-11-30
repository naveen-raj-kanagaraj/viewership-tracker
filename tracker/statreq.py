"""Stats requests (owner, 29 Nov: "lock the media kit, compare, share stats ... show an option to sign in / dm
@letsgrowesports and we will send the stats ... in the back end admin panel, create a page where it shows their email
id and for which streamer have they asked for").

Share cards and media kits are made only for the owner (admin). Anyone else who presses SHARE or MEDIA KIT sees a
panel: signed in, one tap sends a request (kept here: who, which streamer, what, from which page); not signed in,
sign in or DM @letsgrowesports. /admin/requests lists them, newest first."""
import time
from datetime import datetime, timedelta, timezone

from tracker import store

IST = timezone(timedelta(hours=5, minutes=30))
PER_DAY = 30                   # requests one person can send in a day
SCHEMA = """CREATE TABLE IF NOT EXISTS stat_req (id INTEGER PRIMARY KEY, ts INTEGER, email TEXT, uname TEXT, sid TEXT,
    name TEXT, what TEXT, page TEXT, done INTEGER DEFAULT 0)"""


def _db():
    with store._lock:
        c = store.main()
        c.execute(SCHEMA)
        c.commit()


def add(email: str, uname: str, sid: str, name: str, what: str, page: str) -> bool:
    """Keep one request. False when this person sent PER_DAY already today (or the same one in the last minute)."""
    _db()
    now = int(time.time())
    with store._lock:
        c = store.main()
        n = c.execute("SELECT COUNT(*) FROM stat_req WHERE email=? AND ts>?", (email, now - 86400)).fetchone()[0]
        dup = c.execute("SELECT 1 FROM stat_req WHERE email=? AND name=? AND what=? AND ts>?", (email, name, what, now - 60)).fetchone()
        if n >= PER_DAY:
            return False
        if not dup:
            c.execute("INSERT INTO stat_req (ts, email, uname, sid, name, what, page) VALUES (?,?,?,?,?,?,?)",
                      (now, email[:200], uname[:120], sid[:80], name[:160], what[:60], page[:300]))
            c.commit()
    return True


def mark(rid: int, done: bool):
    _db()
    with store._lock:
        c = store.main()
        c.execute("UPDATE stat_req SET done=? WHERE id=?", (1 if done else 0, rid))
        c.commit()


def recent(limit: int = 500) -> list:
    _db()
    with store.reading():
        return [dict(zip(("id", "ts", "email", "uname", "sid", "name", "what", "page", "done"), r)) for r in store.conn().execute(
            "SELECT id, ts, email, uname, sid, name, what, page, COALESCE(done,0) FROM stat_req ORDER BY ts DESC, id DESC LIMIT ?", (limit,))]


def page_html(me: dict = None, key: str = "") -> str:
    from html import escape as E
    from tracker import adminpage
    rows = recent()
    kq = ("&key=" + E(key)) if key else ""
    open_n = sum(1 for r in rows if not r["done"])

    def link(r):
        if r["sid"]:
            return f'<a href="/india/ch/{E(r["sid"])}" target="_blank" rel="noopener">{E(r["name"] or r["sid"])}</a>'
        return f'<a href="{E(r["page"] or "/")}" target="_blank" rel="noopener">{E(r["name"] or r["page"] or "-")}</a>'
    tr = "".join(
        f'<tr style="{"opacity:.5" if r["done"] else ""}"><td><b>{E(r["uname"] or "")}</b><div class="mut">'
        f'<a href="mailto:{E(r["email"])}?subject={E("Your stats from letsgrowesports: " + (r["name"] or ""))}">{E(r["email"])}</a></div></td>'
        f'<td>{link(r)}</td><td>{E(r["what"] or "")}</td>'
        f'<td class="n mut">{datetime.fromtimestamp(r["ts"], IST).strftime("%d %b, %I:%M %p")}</td>'
        f'<td class="n"><form method="post" action="/admin/requests/done{("?key=" + E(key)) if key else ""}" style="margin:0">'
        f'<input type="hidden" name="id" value="{r["id"]}"><input type="hidden" name="done" value="{0 if r["done"] else 1}">'
        f'<button class="btn{"" if r["done"] else " l"}">{"Undo" if r["done"] else "Sent"}</button></form></td></tr>' for r in rows)
    body = (f'<h1>Stats requests</h1><p class="sub">{open_n:,} waiting · {len(rows):,} in all. People who pressed SHARE or MEDIA KIT '
            f'while signed in. Tap an email to reply with the cards; mark it sent when done.</p>'
            f'<div class="card"><div class="ov"><table><tr><th>Who</th><th>Streamer</th><th>Asked for</th><th class="n">When (IST)</th><th class="n"></th></tr>'
            f'{tr or "<tr><td colspan=5 class=mut>No requests yet.</td></tr>"}</table></div></div>')
    _ = kq
    return adminpage.page("requests", "Requests", body, me, key)
