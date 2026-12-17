"""Who sees the full tournament pages (owner, 17 Dec: "for whatever we are tracking, i want you to lock them. just show
the above and for rest ask them to text lge on x, ig, or email ... if i give access i want to send an email from
mail2lge@gmail.com directly").

Every tracked event page (/e/<key>/) shows everyone the top: watching now / the last broadcast's peak, its split and
platforms, and the tournament / day / average / official / watch-party peaks. Everything else (streams, watch parties,
charts, day by day, tournament stats) needs access: the owner (an admin Google account) or a person the owner added on
/admin/tools/access, signed in with Google under that email. The server never sends the locked parts to anyone else:
/e/<key>/data is cut down (lock()), /e/<key>/series and /daystreams answer {"locked": true}, and /api/tour of a tracked
tournament loses its channel lists (lock_tour()).

Access list: kv ev_access = [{email, events: ["*"] or [keys], until: ts or 0, note, added, by, mail: {ok, at, msg}}].
Granting sends an email from GMAIL_USER (default mail2lge@gmail.com) through Gmail with GMAIL_APP_PASSWORD from .env
(a Google app password; read at send time, so no restart is needed). Without it the admin page gives a ready Gmail
compose link instead.
"""
import os
import re
import smtplib
import ssl
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from urllib.parse import quote

KV = "ev_access"
SITE = os.getenv("SITE_URL", "https://live.letsgrowesports.com").rstrip("/")
CONTACT = {"x": "https://x.com/letsgrowesports", "ig": "https://ig.me/m/letsgrowesports.igc", "email": "mail2lge@gmail.com"}
EMAIL_RX = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[a-z]{2,}", re.I)
IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# what a visitor's /e/<key>/data keeps (everything else is dropped; unknown new fields stay private)
_TOP_LISTS = ("platforms", "platform_names")
_LB_KEEP = ("day", "date", "when", "start", "end", "peak", "peak_at", "peak_when", "split", "avg", "peak_official", "peak_watch")
_STREAM_KEEP = ("kind", "viewers", "platform")


# ---------------- the list ----------------
def _store():
    from tracker import store
    return store


def entries() -> list:
    try:
        return list(_store().kv_get(KV) or [])
    except Exception as e:
        print(f"Access list: {str(e)[:120]}")
        return []


def _save(rows: list):
    _store().kv_set(KV, rows)
    _CACHE["at"] = 0


_CACHE = {"at": 0, "v": {}}


def _by_email() -> dict:
    if time.time() - _CACHE["at"] > 20:
        _CACHE["v"] = {r["email"]: r for r in entries() if r.get("email")}
        _CACHE["at"] = time.time()
    return _CACHE["v"]


def active(r: dict, now: float = None) -> bool:
    return bool(r) and (not r.get("until") or (now or time.time()) < r["until"])


def keys_for(email: str):
    """The events this email may open in full: ["*"] (all), a list of keys, or [] (none / expired)."""
    r = _by_email().get((email or "").strip().lower())
    return list(r.get("events") or []) if active(r) else []


def allowed(key: str) -> bool:
    """May this request see event `key` in full? The owner, or a signed-in person on the access list for it."""
    from tracker import auth
    try:
        if auth.is_admin() or auth.trusted():     # the owner: signed in, their device, or their network
            return True
        u = auth.user() if auth.ENABLED else None
    except Exception:
        return False
    if not u or not u.get("email"):
        return False
    ks = keys_for(u["email"])
    return "*" in ks or key in ks


def me_keys(u) -> list:
    """For /auth/me: what this signed-in person may open in full (the page then asks for the full numbers)."""
    from tracker import auth
    if not u or not u.get("email"):
        return []
    if u["email"].lower() in auth.admins():
        return ["*"]
    return keys_for(u["email"])


def clean_email(s: str) -> str:
    m = EMAIL_RX.search((s or "").strip())
    return m.group(0).lower() if m else ""


def grant(email: str, evs: list, days: int = 0, note: str = "", by: str = "") -> dict:
    email = clean_email(email)
    if not email:
        raise ValueError("That is not an email address.")
    evs = ["*"] if (not evs or "*" in evs) else sorted(set(evs))
    rows = [r for r in entries() if r.get("email") != email]
    old = next((r for r in entries() if r.get("email") == email), None)
    r = {"email": email, "events": evs, "until": int(time.time() + days * 86400) if days and days > 0 else 0,
         "note": (note or "")[:200], "added": (old or {}).get("added") or int(time.time()), "by": by or "", "mail": (old or {}).get("mail")}
    rows.append(r)
    _save(rows)
    return r


def revoke(email: str) -> bool:
    email = clean_email(email)
    rows = entries()
    keep = [r for r in rows if r.get("email") != email]
    if len(keep) == len(rows):
        return False
    _save(keep)
    return True


def note_mail(email: str, ok: bool, msg: str):
    rows = entries()
    for r in rows:
        if r.get("email") == email:
            r["mail"] = {"ok": ok, "at": int(time.time()), "msg": (msg or "")[:200]}
    _save(rows)


# ---------------- what visitors get ----------------
def _strip_streams(lst) -> list:
    return [{k: s.get(k) for k in _STREAM_KEEP} for s in (lst or []) if isinstance(s, dict)]


def lock(d: dict) -> dict:
    """An event's /data answer cut down to the page's top: the big number, its split and platforms, the peak cards."""
    out = {k: v for k, v in d.items() if not isinstance(v, (list, dict))}
    for k in _TOP_LISTS:
        if k in d:
            out[k] = d[k]
    out["live"] = _strip_streams(d.get("live"))
    lb = d.get("last_broadcast")
    if isinstance(lb, dict):
        out["last_broadcast"] = {**{k: lb[k] for k in _LB_KEEP if k in lb}, "streams": _strip_streams(lb.get("streams"))}
    if d.get("summary"):
        out["summary"] = {}           # the page only checks it is there
    out.update(days=[], wp=[], wp_all=[], streams_all=[], tail=[], wp_tail={}, locked=True)
    out.pop("roster", None)
    return out


def lock_tour(d: dict) -> dict:
    """/api/tour of a tournament this site tracks: the headline numbers only (the tracker page holds the rest)."""
    out = {k: v for k, v in d.items() if not isinstance(v, (list, dict))}
    out["tracker"] = d.get("tracker")
    out.update(series=[], days=[], live=[], channels=[], languages=[], locked=True)
    return out


# ---------------- email ----------------
def _env(name: str, default: str = "") -> str:
    v = os.getenv(name, "").strip()
    if v:
        return v
    try:                                   # added to .env after the start: read the file, no restart needed
        from dotenv import dotenv_values
        return (dotenv_values(os.path.join(ROOT, ".env")).get(name) or default).strip()
    except Exception:
        return default


def mail_from() -> str:
    return _env("GMAIL_USER", CONTACT["email"])


def mail_ready() -> bool:
    return bool(_env("GMAIL_APP_PASSWORD"))


def _ev_names(evs: list) -> list:
    from tracker import events
    if "*" in evs:
        return []
    out = []
    for k in evs:
        e = events.get(k)
        out.append((k, (e or {}).get("name") or k))
    return out


def _until_s(r: dict) -> str:
    return datetime.fromtimestamp(r["until"], IST).strftime("%d %b %Y") if r.get("until") else ""


def message(r: dict) -> tuple:
    """(subject, plain text, html) of the access email."""
    names = _ev_names(r.get("events") or ["*"])
    first = f"/e/{names[0][0]}/" if len(names) == 1 else "/events"
    link = f"{SITE}/signin?next={quote(first)}"
    what = ("every tournament letsgrowesports tracks" if not names
            else ", ".join(n for _, n in names))
    until = _until_s(r)
    subj = f"Your access to {names[0][1]} viewership data" if len(names) == 1 else "Your access to letsgrowesports viewership data"
    lines = [f"Hi,", "", f"You now have full access to {what} on letsgrowesports live viewership: every stream and watch party, "
             "minute by minute charts, day by day numbers and the full tournament statistics.", "",
             f"Sign in with Google using this email address ({r['email']}):", link, ""]
    if names and len(names) > 1:
        lines += ["Your tournaments:"] + [f"- {n}: {SITE}/e/{k}/" for k, n in names] + [""]
    if until:
        lines += [f"Your access runs until {until}.", ""]
    lines += ["Questions? Reply to this email, or message us on X (@letsgrowesports) or Instagram (@letsgrowesports.igc).", "",
              "letsgrowesports", SITE]
    text = "\n".join(lines)
    li = "".join(f'<li><a href="{SITE}/e/{k}/" style="color:#7a9f1a">{_h(n)}</a></li>' for k, n in names) if len(names) > 1 else ""
    html = f"""<!doctype html><html><body style="margin:0;background:#f4f4f7;padding:24px 12px;font-family:Arial,Helvetica,sans-serif;color:#15151d">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center">
<table role="presentation" width="560" cellspacing="0" cellpadding="0" style="max-width:560px;width:100%;background:#0b0b12;border-radius:14px;overflow:hidden">
<tr><td style="padding:26px 28px 8px;color:#b6f23a;font-size:13px;letter-spacing:2px;font-weight:bold">LETSGROWESPORTS</td></tr>
<tr><td style="padding:0 28px 6px;color:#ffffff;font-size:26px;font-weight:bold;line-height:1.25">You have full access</td></tr>
<tr><td style="padding:6px 28px 0;color:#c9c8d6;font-size:15px;line-height:1.55">You can now see the full viewership data for
<b style="color:#fff">{_h(what)}</b>: every stream and watch party, minute by minute charts, day by day numbers and the full tournament statistics.</td></tr>
{f'<tr><td style="padding:10px 28px 0;color:#c9c8d6;font-size:15px"><ul style="margin:0;padding-left:20px">{li}</ul></td></tr>' if li else ''}
<tr><td style="padding:22px 28px 6px"><a href="{link}" style="display:inline-block;background:#b6f23a;color:#0b0b12;font-weight:bold;font-size:15px;padding:13px 22px;border-radius:8px;text-decoration:none">Sign in with Google</a></td></tr>
<tr><td style="padding:6px 28px 0;color:#8d8ca3;font-size:13px">Use this email address: <b style="color:#c9c8d6">{_h(r['email'])}</b>{f'<br>Access runs until {until}.' if until else ''}</td></tr>
<tr><td style="padding:22px 28px 26px;color:#8d8ca3;font-size:13px;line-height:1.5;border-top:1px solid #262636">Questions? Reply to this email, or message us on
<a href="https://x.com/letsgrowesports" style="color:#b6f23a">X</a> or <a href="https://www.instagram.com/letsgrowesports.igc/" style="color:#b6f23a">Instagram</a>.<br>
<a href="{SITE}" style="color:#8d8ca3">{SITE.replace('https://', '')}</a></td></tr>
</table></td></tr></table></body></html>"""
    return subj, text, html


def _h(s) -> str:
    import html
    return html.escape(str(s or ""))


def send(r: dict) -> tuple:
    """Email the access note from GMAIL_USER. (ok, message). Never raises."""
    pw = _env("GMAIL_APP_PASSWORD").replace(" ", "")
    if not pw:
        return False, "Email not set up (GMAIL_APP_PASSWORD missing in .env)."
    subj, text, html = message(r)
    m = EmailMessage()
    m["From"] = formataddr(("letsgrowesports", mail_from()))
    m["To"] = r["email"]
    m["Subject"] = subj
    m["Reply-To"] = mail_from()
    m.set_content(text)
    m.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
            s.login(mail_from(), pw)
            s.send_message(m)
        return True, f"Email sent to {r['email']}."
    except smtplib.SMTPAuthenticationError:
        return False, "Gmail refused the sign-in: check GMAIL_APP_PASSWORD (a Google app password, not the account password)."
    except Exception as e:
        return False, f"Email failed: {type(e).__name__}: {str(e)[:150]}"


def compose_link(r: dict) -> str:
    """Gmail's compose window, from the owner's account, with the email written (when sending from here is off)."""
    subj, text, _ = message(r)
    return (f"https://mail.google.com/mail/?authuser={quote(mail_from())}&view=cm&fs=1&to={quote(r['email'])}"
            f"&su={quote(subj)}&body={quote(text)}")
