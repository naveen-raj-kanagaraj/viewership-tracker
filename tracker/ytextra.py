"""YouTube extras: Super Chats on the biggest live streams, and daily channel stats (subscribers, total views,
videos) for every YouTube channel the site has seen live.

Super Chats
  The live chat of the top SUPERCHAT_TOP YouTube streams (by viewers, any country) and the top SUPERCHAT_TOP_IN
  Indian ones is read the way the YouTube
  player reads it: the chat popout page gives the first continuation, then youtubei/v1/live_chat/get_live_chat
  returns new chat actions and the next continuation every few seconds. Paid items are stored once each (by their
  chat id) in sc_superchat:
    superchat  liveChatPaidMessageRenderer       amount shown on the message ("₹500.00", "$5.00", "CA$10.00")
    sticker    liveChatPaidStickerRenderer       amount shown on the sticker
    member     liveChatMembershipItemRenderer     a new or renewing member (YouTube shows no amount)
    gift       ...GiftPurchaseAnnouncementRenderer  memberships gifted (count, no amount)
  Amounts are converted to USD and INR with that day's exchange rates (open.er-api.com, else a built-in table).
  They are what viewers paid, before YouTube's cut.

Channel stats
  Once a day (IST) per channel: YouTube Data API channels.list (statistics) when YOUTUBE_API_KEY is set, else the
  channel's About page. Stored in sc_chstats (day, sid, subs, views, videos); views gained = difference between days.
"""
import html
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from tracker import events, platforms, store

SUPERCHAT_TOP = int(os.getenv("SUPERCHAT_TOP", "50"))       # how many of the biggest YouTube streams to read chat for
SUPERCHAT_TOP_IN = int(os.getenv("SUPERCHAT_TOP_IN", "50"))  # plus the biggest Indian ones (India totals need them)
SUPERCHAT_MIN_VIEWERS = int(os.getenv("SUPERCHAT_MIN_VIEWERS", "50"))   # and every other stream with this many watching
SUPERCHAT_MAX = int(os.getenv("SUPERCHAT_MAX", "400"))                  # streams read at once, at most
SUPERCHAT_ON = os.getenv("SUPERCHAT", "true").lower() == "true"
STATS_ON = os.getenv("CHANNEL_STATS", "true").lower() == "true"
# channels snapshotted per day, most watched first: 50 per API unit, so 300,000 channels = 6,000 units
STATS_MAX = int(os.getenv("CHANNEL_STATS_MAX", "1200000" if os.getenv("YOUTUBE_API_KEY") else "3000"))   # 14 Dec: every
# known YouTube channel (~1.07M) gets its daily numbers (owner: "i want to check everything and every channel data");
# 24,000 API units a day of the 600,000
_pool = ThreadPoolExecutor(16)
INTRA_DAYS = int(os.getenv("INTRA_DAYS", "35"))      # readings through the day (every 1-3 h for ranked channels) kept this long

# ---------- storage ----------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sc_superchat (id TEXT PRIMARY KEY, sid TEXT, vid TEXT, ts INTEGER, day TEXT, kind TEXT,
    author TEXT, amount REAL, currency TEXT, usd REAL, inr REAL, n INTEGER, text TEXT);
CREATE INDEX IF NOT EXISTS sc_superchat_ix ON sc_superchat(sid, day);
CREATE INDEX IF NOT EXISTS sc_superchat_day ON sc_superchat(day);
CREATE TABLE IF NOT EXISTS sc_chstats (day TEXT, sid TEXT, subs INTEGER, views INTEGER, videos INTEGER, ts INTEGER,
    PRIMARY KEY (day, sid));
CREATE INDEX IF NOT EXISTS sc_chstats_sid ON sc_chstats(sid, day);
CREATE TABLE IF NOT EXISTS yt_videos (vid TEXT PRIMARY KEY, sid TEXT, ts INTEGER, title TEXT, views INTEGER, likes INTEGER,
    comments INTEGER, secs INTEGER, live INTEGER, approx INTEGER, updated INTEGER);
CREATE INDEX IF NOT EXISTS yt_videos_sid ON yt_videos(sid, ts);
CREATE TABLE IF NOT EXISTS sc_intra (sid TEXT, ts INTEGER, subs INTEGER, views INTEGER, PRIMARY KEY (sid, ts));
CREATE TABLE IF NOT EXISTS yt_vhist (vid TEXT, ts INTEGER, views INTEGER, likes INTEGER, comments INTEGER,
    PRIMARY KEY (vid, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS yt_vcurve (vid TEXT PRIMARY KEY, sid TEXT, pts TEXT);
CREATE INDEX IF NOT EXISTS yt_videos_ts ON yt_videos(ts);
"""
_ready = False


def _db():
    global _ready
    from tracker import scene
    c = scene._db()
    if _ready:
        return c
    with store._lock:
        c = store.main()
        c.executescript(_SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(yt_videos)")}
        if "short" not in cols:
            c.execute("ALTER TABLE yt_videos ADD COLUMN short INTEGER DEFAULT 0")
        if "url" not in cols:
            c.execute("ALTER TABLE yt_videos ADD COLUMN url TEXT DEFAULT ''")
        if "game" not in cols:
            c.execute("ALTER TABLE yt_videos ADD COLUMN game TEXT DEFAULT ''")
            c.execute("CREATE INDEX IF NOT EXISTS yt_videos_game ON yt_videos(game, ts)")
        if "cat" not in cols:
            c.execute("ALTER TABLE yt_videos ADD COLUMN cat INTEGER")
        if not store.kv_get("topics_v3"):                       # old coarse names -> YouTube's own category names
            c.execute("UPDATE sc_channels SET ytcat='' WHERE ytcat='Other'")
            for a, b in (("News & politics", "News & Politics"), ("Lifestyle", "People & Blogs"), ("Religion", "People & Blogs"), ("Other", "")):
                c.execute("UPDATE sc_channels SET topic=? WHERE topic=?", (b, a))
            c.commit()
            store.kv_set("topics_v3", True)
        if not store.kv_get("chstats_fix_below_video"):        # lifetime views below the channel's own biggest video
            c.execute("""DELETE FROM sc_chstats WHERE sid LIKE 'yt:%' AND views IS NOT NULL AND views <
                         (SELECT MAX(v.views) FROM yt_videos v WHERE v.sid=sc_chstats.sid AND v.approx=0)""")
            c.commit()
            store.kv_set("chstats_fix_below_video", True)
        if not store.kv_get("ytv_fix_premieres"):
            c.execute("UPDATE yt_videos SET updated=0")          # re-read: premieres were counted as live
            c.commit()
            store.kv_set("ytv_fix_premieres", True)
        if not store.kv_get("chstats_fix_about") and not os.getenv("YOUTUBE_API_KEY"):
            c.execute("DELETE FROM sc_chstats WHERE sid LIKE 'yt:%'")      # the old reader could store a video's views
            c.commit()
            store.kv_set("chstats_fix_about", True)
        _ready = True
    return c


def _day(ts=None) -> str:
    return datetime.fromtimestamp(ts or time.time(), events.REPORT_TZ).strftime("%Y-%m-%d")


# ---------- money ----------

_SYM = {"₹": "INR", "$": "USD", "US$": "USD", "CA$": "CAD", "A$": "AUD", "AU$": "AUD", "NZ$": "NZD", "HK$": "HKD",
        "NT$": "TWD", "MX$": "MXN", "R$": "BRL", "€": "EUR", "£": "GBP", "¥": "JPY", "JP¥": "JPY", "CN¥": "CNY",
        "₩": "KRW", "₱": "PHP", "₫": "VND", "฿": "THB", "₽": "RUB", "₺": "TRY", "₪": "ILS", "zł": "PLN", "Rp": "IDR",
        "RM": "MYR", "S$": "SGD", "SGD": "SGD", "kr": "SEK", "CHF": "CHF", "R": "ZAR", "E£": "EGP", "₦": "NGN",
        "Rs": "PKR", "৳": "BDT", "₴": "UAH", "₸": "KZT"}
# units per 1 USD, used when the live rates can't be fetched (approximate, 2026)
_FX_FALLBACK = {"USD": 1, "INR": 88, "EUR": .92, "GBP": .78, "JPY": 150, "CAD": 1.37, "AUD": 1.52, "NZD": 1.67,
                "HKD": 7.8, "TWD": 32, "MXN": 18.5, "BRL": 5.4, "KRW": 1380, "PHP": 57, "VND": 25500, "THB": 35,
                "RUB": 90, "TRY": 41, "ILS": 3.7, "PLN": 3.9, "IDR": 16300, "MYR": 4.4, "SGD": 1.32, "SEK": 10.5,
                "NOK": 10.7, "DKK": 6.9, "CHF": .86, "ZAR": 18, "EGP": 48, "NGN": 1500, "PKR": 281, "BDT": 120,
                "UAH": 41, "KZT": 500, "CNY": 7.2, "AED": 3.67, "SAR": 3.75, "ARS": 1000, "CLP": 950, "COP": 4000,
                "PEN": 3.7, "CZK": 23, "HUF": 360, "RON": 4.6, "LKR": 300, "NPR": 140, "QAR": 3.64, "KWD": .31}
_FX = {"day": "", "rates": dict(_FX_FALLBACK)}


def _rates() -> dict:
    d = _day()
    if _FX["day"] != d:
        _FX["day"] = d
        try:
            r = events._http.get("https://open.er-api.com/v6/latest/USD", timeout=10)
            got = r.json().get("rates") or {}
            if got.get("INR"):
                _FX["rates"] = {**_FX_FALLBACK, **{k: float(v) for k, v in got.items()}}
        except Exception as e:
            print(f"Exchange rates: using the built-in table ({str(e)[:80]})")
    return _FX["rates"]


def parse_money(txt: str):
    """'₹1,000.00' -> (1000.0, 'INR'); 'CA$5.00' -> (5.0, 'CAD'); 'PHP 100.00' -> (100.0, 'PHP'). None if unreadable."""
    t = (txt or "").replace(" ", " ").replace(" ", " ").strip()
    m = re.match(r"^\s*([^\d\s.,]*)\s*([\d.,]+)\s*([^\d\s.,]*)\s*$", t)
    if not m:
        return None
    pre, num, post = m.group(1), m.group(2), m.group(3)
    cur_s = pre or post
    cur = _SYM.get(cur_s) or (cur_s.upper() if re.fullmatch(r"[A-Za-z]{3}", cur_s or "") else None)
    if not cur:
        return None
    if re.search(r",\d{2}$", num) and "." not in num:          # 5,00 (decimal comma)
        num = num.replace(".", "").replace(",", ".")
    else:
        num = num.replace(",", "")
    try:
        return float(num), cur
    except ValueError:
        return None


def to_usd(amount: float, cur: str) -> float:
    r = _rates().get(cur)
    return amount / r if r else 0.0


# ---------- live chat ----------

_CHAT = {}            # vid -> {sid, cont, key, ver, next, fails, seen}
_SC_STATE = {"running": False}


def _text(o) -> str:
    if not o:
        return ""
    return o.get("simpleText") or "".join(r.get("text") or (r.get("emoji") or {}).get("shortcuts", [""])[0] for r in o.get("runs", []))


def _cont_of(conts) -> tuple:
    for c in conts or []:
        for k in ("invalidationContinuationData", "timedContinuationData", "reloadContinuationData"):
            if k in c:
                return c[k].get("continuation"), int(c[k].get("timeoutMs") or 8000)
    return None, 8000


def _chat_start(vid: str) -> dict:
    """The chat popout page: first continuation, API key and client version, plus the chat already on screen."""
    r = events._http.get("https://www.youtube.com/live_chat", params={"is_popout": "1", "v": vid}, timeout=15,
                         headers={"User-Agent": events._UA, "Accept-Language": "en-US,en;q=0.9"},
                         cookies={"CONSENT": "YES+", "SOCS": "CAI"})
    r.raise_for_status()
    h = r.text
    m = re.search(r'(?:window\["ytInitialData"\]|var ytInitialData)\s*=\s*(\{.+?\})\s*;\s*</script>', h, re.S)
    if not m:
        raise ValueError("no chat data (chat off or stream not live)")
    data = json.loads(m.group(1))
    key = (re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', h) or [None, ""])[1]
    ver = (re.search(r'"INNERTUBE_CONTEXT_CLIENT_VERSION"\s*:\s*"([^"]+)"', h) or
           re.search(r'"clientVersion"\s*:\s*"([^"]+)"', h) or [None, "2.20251001.00.00"])[1]
    lcr = ((data.get("contents") or {}).get("liveChatRenderer") or {})
    cont, wait = _cont_of(lcr.get("continuations"))
    if not cont:
        raise ValueError("chat has no continuation")
    return {"cont": cont, "key": key, "ver": ver, "wait": wait, "actions": lcr.get("actions") or []}


def _chat_next(st: dict) -> dict:
    r = events._http.post("https://www.youtube.com/youtubei/v1/live_chat/get_live_chat",
                          params={"prettyPrint": "false", **({"key": st["key"]} if st.get("key") else {})},
                          json={"context": {"client": {"clientName": "WEB", "clientVersion": st["ver"], "hl": "en", "gl": "US"}},
                                "continuation": st["cont"]},
                          headers={"User-Agent": events._UA, "Content-Type": "application/json",
                                   "Origin": "https://www.youtube.com"}, timeout=15)
    r.raise_for_status()
    lcc = ((r.json().get("continuationContents") or {}).get("liveChatContinuation") or {})
    cont, wait = _cont_of(lcc.get("continuations"))
    return {"cont": cont, "wait": wait, "actions": lcc.get("actions") or []}


def paid_items(actions: list) -> list:
    """Paid things in a batch of chat actions: [{id, ts, kind, author, amount, currency, n, text}]."""
    out = []
    for a in actions or []:
        it = (a.get("addChatItemAction") or {}).get("item") or {}
        for kind, key in (("superchat", "liveChatPaidMessageRenderer"), ("sticker", "liveChatPaidStickerRenderer"),
                          ("member", "liveChatMembershipItemRenderer"),
                          ("gift", "liveChatSponsorshipsGiftPurchaseAnnouncementRenderer")):
            r = it.get(key)
            if not r:
                continue
            x = {"id": r.get("id") or "", "ts": int(r.get("timestampUsec") or time.time() * 1e6) // 1_000_000,
                 "kind": kind, "author": _text(r.get("authorName")), "amount": 0.0, "currency": "", "n": 1,
                 "text": _text(r.get("message"))[:200]}
            if kind in ("superchat", "sticker"):
                pm = parse_money(_text(r.get("purchaseAmountText")))
                if not pm:
                    continue
                x["amount"], x["currency"] = pm
            elif kind == "member" and _text(r.get("headerPrimaryText")):
                x["kind"] = "milestone"           # "Member for 6 months": a renewal shown in chat, not a new member
            elif kind == "gift":
                hdr = ((r.get("header") or {}).get("liveChatSponsorshipsHeaderRenderer") or {})
                x["author"] = x["author"] or _text(hdr.get("authorName"))
                n = re.search(r"(\d+)", _text(hdr.get("primaryText")))
                x["n"] = int(n.group(1)) if n else 1
            if x["id"]:
                out.append(x)
    return out


def _store(vid: str, sid: str, items: list):
    if not items:
        return
    rows = []
    for x in items:
        usd = to_usd(x["amount"], x["currency"]) if x["amount"] else 0.0
        rows.append((x["id"], sid, vid, x["ts"], _day(x["ts"]), x["kind"], x["author"], x["amount"], x["currency"],
                     round(usd, 4), round(usd * _rates()["INR"], 2), x["n"], x["text"]))
    with store._lock:
        c = _db()
        c.executemany("INSERT OR IGNORE INTO sc_superchat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        c.commit()


def _count_chat(sid: str, actions: list):
    """Chat speed for Moments: one count per chat item, at the time YouTube stamped it."""
    from tracker import chat
    for a in actions or []:
        it = (a.get("addChatItemAction") or {}).get("item") or {}
        for r in it.values():
            if isinstance(r, dict) and r.get("timestampUsec"):
                chat.add(sid, 1, int(r["timestampUsec"]) / 1e6)
                break


def _targets() -> dict:
    """{video id: (channel sid, viewers)}: every YouTube stream in the latest scan with SUPERCHAT_MIN_VIEWERS+ watching,
    biggest first, up to SUPERCHAT_MAX (the biggest worldwide and Indian ones always included)."""
    from tracker import scene
    rows = [r for r in scene._SCAN.get("rows") or [] if r.get("platform") == "youtube" and (r.get("url") or "").startswith("https://youtu.be/")]
    rows.sort(key=lambda r: -(r.get("viewers") or 0))
    pick = rows[:SUPERCHAT_TOP] + [r for r in rows if r.get("india")][:SUPERCHAT_TOP_IN]
    pick += [r for r in rows if (r.get("viewers") or 0) >= SUPERCHAT_MIN_VIEWERS]
    out = {}
    for r in pick:
        if len(out) >= SUPERCHAT_MAX:
            break
        out.setdefault(r["url"].rsplit("/", 1)[-1], (r["sid"], r.get("viewers") or 0))
    return out


def _poll(vid: str):
    st = _CHAT[vid]
    try:
        if not st.get("cont"):
            got = _chat_start(vid)
            st.update(cont=got["cont"], key=got["key"], ver=got["ver"])
        else:
            got = _chat_next(st)
            st["cont"] = got["cont"]
        _store(vid, st["sid"], paid_items(got["actions"]))
        _count_chat(st["sid"], got["actions"])
        try:
            from tracker import chatstats
            chatstats.add(vid, st["sid"], got["actions"])
        except Exception as e:
            print(f"Chat stats add: {str(e)[:100]}")
        st["fails"] = 0
        v = st.get("viewers") or 0           # big chats as often as YouTube allows; small ones less often (nothing is
        gap = min(15, max(5, got["wait"] / 1000)) if v >= 5000 else (15 if v >= 500 else 30)   # lost: each read
        st["next"] = time.time() + gap        # returns every message since the last one)
        if not st["cont"]:                    # chat ended or turned off: start over later
            st["next"] = time.time() + 300
    except Exception as e:
        st["fails"] = st.get("fails", 0) + 1
        st["cont"] = None
        st["next"] = time.time() + min(900, 30 * 2 ** min(st["fails"], 5))
        st["err"] = str(e)[:120]
    finally:
        st["busy"] = False


def run_superchats():
    if _SC_STATE["running"] or not SUPERCHAT_ON:
        return
    _SC_STATE["running"] = True
    time.sleep(60)                            # after the first scan
    while True:
        try:
            want = _targets()
            now = time.time()
            for vid, (sid, viewers) in want.items():
                st = _CHAT.setdefault(vid, {"sid": sid, "cont": None, "next": 0, "fails": 0, "busy": False})
                st["seen"], st["viewers"] = now, viewers
            for vid in [v for v, s in _CHAT.items() if now - s.get("seen", 0) > 300 and not s.get("busy")]:
                del _CHAT[vid]
            for vid, st in list(_CHAT.items()):
                if not st["busy"] and st["next"] <= now:
                    st["busy"] = True
                    _pool.submit(_poll, vid)
        except Exception as e:
            print(f"Super Chat loop: {str(e)[:150]}")
        time.sleep(1)


# ---------- channel stats ----------

def _about_stats(cid: str):
    """(subs, views, videos) from the channel's About page, or None."""
    r = events._http.get(f"https://www.youtube.com/channel/{cid}/about", timeout=12,
                         headers={"User-Agent": events._UA, "Accept-Language": "en-US,en;q=0.9"},
                         cookies={"CONSENT": "YES+", "SOCS": "CAI"})
    if r.status_code != 200:
        return None
    i = r.text.find('"aboutChannelViewModel"')
    if i < 0:
        return None                           # no About panel in the page: better nothing than a wrong number
    h = r.text[i:i + 30000]                   # only the About panel: video tiles elsewhere have their own view counts

    def grab(name):
        m = re.search(r'"%s"\s*:\s*(?:"([^"]+)"|\{"(?:simpleText|content)"\s*:\s*"([^"]+)")' % name, h)
        return (m.group(1) or m.group(2)) if m else ""
    vt = grab("viewCountText")
    if "view" not in vt.lower():
        return None
    views = platforms.parse_count(vt)
    if views is None:
        return None
    grab_n = lambda n: platforms.parse_count(grab(n))
    return grab_n("subscriberCountText"), views, grab_n("videoCountText")
    return grab("subscriberCountText"), views, grab("videoCountText")


_META = {}            # channel id -> {topic, country, name, logo} from the last API read
# YouTube's own video categories (videos.list snippet.categoryId). A channel's category is the one most of its
# recent videos are filed under; until its videos are read, it's derived from the channel's topic tags.
YT_CATS = {1: "Film & Animation", 2: "Autos & Vehicles", 10: "Music", 15: "Pets & Animals", 17: "Sports", 19: "Travel & Events",
           20: "Gaming", 22: "People & Blogs", 23: "Comedy", 24: "Entertainment", 25: "News & Politics", 26: "Howto & Style",
           27: "Education", 28: "Science & Technology", 29: "Nonprofits & Activism"}
CATEGORIES = sorted(set(YT_CATS.values()))
_TOPICS = [("Gaming", r"game|gaming|esport"), ("Music", r"music|jazz|reggae"),
           ("Sports", r"sport|football|cricket|basketball|tennis|racing|boxing|golf|baseball|hockey|volleyball|mixed_martial"),
           ("Comedy", r"humour"), ("Film & Animation", r"film"), ("Pets & Animals", r"\bpet\b"), ("Autos & Vehicles", r"vehicle"),
           ("Travel & Events", r"tourism"), ("Science & Technology", r"technology"),
           ("Howto & Style", r"fashion|physical_attractiveness|food|fitness|hobby|health"), ("News & Politics", r"politic|military"),
           ("Education", r"knowledge|business"), ("People & Blogs", r"lifestyle|religion"),
           ("Entertainment", r"entertainment|television|performing_arts|wrestling"), ("People & Blogs", r"society")]


def topic_of(urls: list) -> str:
    """YouTube's topic tags (Wikipedia links like .../Action_game) -> the nearest YouTube category."""
    names = " ".join(u.rsplit("/", 1)[-1].lower() for u in urls)
    for cat, rx in _TOPICS:
        if re.search(rx, names):
            return cat
    return ""


def cat_of(row) -> str:
    """A channel's category: from its videos when known, else from its topic tags."""
    return (row["ytcat"] if "ytcat" in row.keys() and row["ytcat"] else row["topic"]) or ""


def channel_stats(cids: list) -> dict:
    """{channel id: (subs, views, videos)}. YouTube Data API (exact views; 1 quota unit per 50) when
    YOUTUBE_API_KEY is set, else About pages."""
    key, out = os.getenv("YOUTUBE_API_KEY"), {}
    if key and events.yt_quota_left(.95):
        for i in range(0, len(cids), 50):
            r = events._http.get("https://www.googleapis.com/youtube/v3/channels",
                                 params={"part": "statistics,topicDetails,snippet", "id": ",".join(cids[i:i + 50]), "key": key}, timeout=15)
            if r.status_code >= 400:          # quota used up or refused: read the rest from the free About pages
                why = (r.json().get('error') or {}).get('errors', [{}])[0].get('reason', '') if r.headers.get('content-type', '').startswith('application/json') else r.text[:80]
                print(f"Channel stats via API: {r.status_code} {why}; reading About pages instead")
                rest = cids[i:i + 300]
                for cid, v in _pool.map(lambda c: (c, _safe(_about_stats, c) or None), rest):
                    if v:
                        out[cid] = v
                if not out:
                    raise RuntimeError(f"YouTube API {r.status_code}: {why}")
                return out
            for it in r.json().get("items", []):
                s = it.get("statistics") or {}
                _META[it["id"]] = {"topic": topic_of((it.get("topicDetails") or {}).get("topicCategories") or []),
                                   "country": (it.get("snippet") or {}).get("country") or "",
                                   "name": (it.get("snippet") or {}).get("title") or "",
                                   "lang": ((it.get("snippet") or {}).get("defaultLanguage") or "").lower(),
                                   "text": ((it.get("snippet") or {}).get("title") or "") + " " + ((it.get("snippet") or {}).get("description") or "")[:400],
                                   "logo": (((it.get("snippet") or {}).get("thumbnails") or {}).get("medium") or {}).get("url") or ""}
                out[it["id"]] = (None if s.get("hiddenSubscriberCount") else int(s.get("subscriberCount") or 0),
                                 int(s.get("viewCount") or 0), int(s.get("videoCount") or 0))
        return out

    def one(cid):
        try:
            return cid, _about_stats(cid)
        except Exception:
            return cid, None
    for cid, v in _pool.map(one, cids):
        if v:
            out[cid] = v
    return out


# Indian-script text (Devanagari, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada, Malayalam). Bengali is left out:
# it is just as much Bangladesh's. Used only for channels that have not set a country.
_INDIC = re.compile("[\u0900-\u097F\u0A00-\u0D7F]")
IN_LANGS = {"hi", "ta", "te", "kn", "ml", "mr", "gu", "pa", "or", "as", "en-in", "hi-in", "ta-in", "te-in"}


def looks_indian(m: dict) -> bool:
    """A channel with no country set: Indian if its default language is an Indian one or most of the letters in its
    name and description are in an Indian script (Bengali excluded)."""
    if (m.get("lang") or "") in IN_LANGS:
        return True
    t = m.get("text") or ""
    letters = [ch for ch in t if ch.isalpha()]
    if len(letters) < 8:
        return False
    return len(_INDIC.findall(t)) >= .4 * len(letters)


_SWEEP = {"at": 0.0}     # save_stats: when the whole-table steps last ran


def save_stats(got: dict, cats: dict = None):
    """Store today's (subs, views, videos) for channels and the details read with them (topic, country, name, logo).
    cats: {channel id: YouTube category} known from where the channel was found (a category chart)."""
    d = _day()
    now = int(time.time())
    _db()                                     # the tables exist
    # In pieces; the two steps that go through a whole table (old readings, Indian channels not marked yet) read outside
    # the write lock and only now and then (29 Dec: every call did both under it, 39 s)
    store.write_slices("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)",
                       [(d, "yt:" + cid, s, v, n, now) for cid, (s, v, n) in got.items()], 200)
    store.write_slices("INSERT OR IGNORE INTO sc_intra VALUES (?,?,?,?)", [("yt:" + cid, now, s, v) for cid, (s, v, n) in got.items()], 200)
    meta = [(m["topic"], m["country"], m["name"], m["logo"], "yt:" + cid) for cid, m in _META.items() if cid in got]
    store.write_slices("""UPDATE sc_channels SET topic=COALESCE(NULLIF(?,''), topic),
                         country=CASE WHEN ?!='' THEN ? ELSE country END, name=COALESCE(NULLIF(?,''), name),
                         logo=COALESCE(NULLIF(?,''), logo),
                         india=CASE WHEN ?='IN' AND platform='youtube' THEN 1 ELSE india END WHERE sid=?""",
                       [(t, ct, ct, n, lg, ct, sid) for t, ct, n, lg, sid in meta], 200)
    store.write_slices("UPDATE sc_channels SET india=1 WHERE sid=? AND COALESCE(country,'')='' AND COALESCE(india,0)=0",
                       [("yt:" + cid,) for cid, m in _META.items() if cid in got and not m.get("country") and looks_indian(m)], 200)
    if cats:
        store.write_slices("UPDATE sc_channels SET ytcat=? WHERE sid=? AND COALESCE(ytcat,'')=''",
                           [(cat, "yt:" + cid) for cid, cat in cats.items() if cat and cid in got], 200)
    if now - _SWEEP["at"] >= 3600:
        _SWEEP["at"] = now
        with store.reading():
            ids = [(r[0],) for r in _db().execute("SELECT sid FROM sc_channels WHERE country='IN' AND platform='youtube' "
                                                  "AND COALESCE(india,0)=0").fetchall()]
        store.write_slices("UPDATE sc_channels SET india=1 WHERE sid=? AND country='IN'", ids, 200)
        store.delete_found("sc_intra", "ts < ?", (now - INTRA_DAYS * 86400,))
    for cid in got:
        _META.pop(cid, None)


def stats_once(limit: int = 300) -> int:
    """Snapshot up to `limit` YouTube channels that have none for today yet, most watched first."""
    d = _day()
    since = (datetime.now(events.REPORT_TZ).date() - timedelta(days=30)).strftime("%Y-%m-%d")
    with store.reading():
        c = _db()
        todo = [r[0] for r in c.execute(
            """SELECT c.sid FROM sc_channels c LEFT JOIN (SELECT sid, SUM(hw) hw FROM sc_daily WHERE day>=? GROUP BY sid) d
               ON d.sid=c.sid WHERE c.platform='youtube' AND c.sid NOT IN (SELECT sid FROM sc_chstats WHERE day=?)
               ORDER BY COALESCE(c.tracked,0) DESC, COALESCE(d.hw,0) DESC LIMIT ?""", (since, d, STATS_MAX)).fetchall()]
        done_today = c.execute("SELECT COUNT(*) FROM sc_chstats WHERE day=?", (d,)).fetchone()[0]
    todo = todo[:max(0, min(limit, STATS_MAX - done_today))]
    if not todo:
        return 0
    got = _sane(channel_stats([s[3:] for s in todo]))
    save_stats(got)
    return len(got)


def _sane(got: dict) -> dict:
    """Drop readings that can't be right: lifetime views below the channel's own biggest video, or a total that
    went down by more than 2% since the last reading (YouTube totals only grow, apart from small corrections)."""
    if not got:
        return got
    sids = ["yt:" + k for k in got]
    q = ",".join("?" * len(sids))
    with store.reading():
        c = _db()
        top = dict(c.execute(f"SELECT sid, MAX(views) FROM yt_videos WHERE sid IN ({q}) AND approx=0 GROUP BY sid", sids).fetchall())
        prev = dict(c.execute(f"""SELECT s.sid, s.views FROM sc_chstats s JOIN (SELECT sid, MAX(day) d FROM sc_chstats
                                  WHERE sid IN ({q}) GROUP BY sid) m ON m.sid=s.sid AND m.d=s.day""", sids).fetchall())
    out = {}
    for cid, (subs, views, n) in got.items():
        sid = "yt:" + cid
        if views is not None and ((top.get(sid) and views < top[sid]) or (prev.get(sid) and views < .98 * prev[sid])):
            print(f"Stats: ignored a wrong reading for {sid} ({views} views)")
            continue
        out[cid] = (subs, views, n)
    return out


INTRA_PER_RUN = int(os.getenv("CHANNEL_INTRA_PER_RUN", "600"))      # 12 API units per 15 min, ~1,150 a day


def intra_once(limit: int = INTRA_PER_RUN) -> int:
    """Hourly readings of the biggest followed channels (50 per API unit), so "views in the last hours" shows for
    them all day, not only after tomorrow's daily snapshot."""
    if not os.getenv("YOUTUBE_API_KEY") or not events.yt_quota_left(.6):
        return 0
    with store.reading():
        c = _db()
        todo = [r[0] for r in c.execute(
            """SELECT c.sid FROM sc_channels c LEFT JOIN (SELECT sid, MAX(ts) t FROM sc_intra GROUP BY sid) i ON i.sid=c.sid
               LEFT JOIN (SELECT s.sid, s.subs FROM sc_chstats s JOIN (SELECT sid, MAX(day) d FROM sc_chstats GROUP BY sid) m
               ON m.sid=s.sid AND m.d=s.day) t ON t.sid=c.sid
               WHERE c.platform='youtube' AND COALESCE(i.t,0) < ? ORDER BY COALESCE(c.tracked,0) DESC, COALESCE(t.subs,0) DESC LIMIT ?""",
            (time.time() - 3300, limit))]
    if not todo:
        return 0
    got = _sane(channel_stats([s[3:] for s in todo]))
    _META.clear()
    now = int(time.time())
    with store._lock:
        c = _db()
        c.executemany("INSERT OR IGNORE INTO sc_intra VALUES (?,?,?,?)", [("yt:" + k, now, s_, v) for k, (s_, v, n) in got.items()])
        c.commit()
    return len(got)


def run_rss():
    """Every 5 minutes: the latest posts of 400 channels with nothing stored yet, from their free public feeds
    (about 115,000 channels a day; no API units)."""
    time.sleep(90)
    while True:
        try:
            rss_once(800)
            video_stats_once(max(30, events.YT_QUOTA // 2000))   # views, likes, comments: 1 API unit per 50 videos
        except Exception as e:
            print(f"Channel feeds: {str(e)[:150]}")
        time.sleep(300)


def run_stats():
    if not STATS_ON:
        return
    threading.Thread(target=run_rss, daemon=True).start()
    time.sleep(120)
    while True:
        try:
            key = os.getenv("YOUTUBE_API_KEY")
            stats_once(12500 if key and events.yt_quota_left(.85) else 120)    # 96 runs a day: every channel
            discover_once(DISCOVER_PER_RUN)
            try:
                from tracker import catfill
                catfill.run_once()                # top Indian channels in every YouTube category
            except Exception as e:
                print(f"Category fill: {str(e)[:150]}")
            prefetch_once(max(16, events.YT_QUOTA // 600) if key else 2)    # scales with the quota Google allows
            followers_once(100)
            intra_once()
        except Exception as e:
            print(f"Channel stats: {str(e)[:150]}")
        time.sleep(900)                       # every 15 min, until every channel has today's numbers


def start():
    threading.Thread(target=run_superchats, daemon=True).start()
    threading.Thread(target=run_stats, daemon=True).start()


# ---------- numbers for the pages ----------

def _since(n: int) -> str:
    return (datetime.now(events.REPORT_TZ).date() - timedelta(days=n - 1)).strftime("%Y-%m-%d") if n else ""


_STAT_BUSY = set()


def _first_stats(sid: str):
    try:
        got = _sane(channel_stats([sid[3:]]))
        if got:
            (s_, v_, n_), now = next(iter(got.values())), int(time.time())
            with store._lock:
                c = _db()
                c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (_day(), sid, s_, v_, n_, now))
                c.execute("INSERT OR IGNORE INTO sc_intra VALUES (?,?,?,?)", (sid, now, s_, v_))
                c.commit()
    except Exception as e:
        print(f"Stats of {sid}: {str(e)[:100]}")
    finally:
        _STAT_BUSY.discard(sid)


def channel_extra(sid: str) -> dict:
    """Super Chats (today / 7 / 30 days / all time, biggest ones) and channel stats (latest, gains) for one channel."""
    with store.reading():
        c = _db()
        # one pass over this channel's rows, by its own index (owner, 4 Dec: a big YouTube channel's page took over 2
        # minutes: four all-time sums, each free to walk the whole table by day)
        per = c.execute("""SELECT day, SUM(usd), SUM(inr), SUM(CASE WHEN kind IN ('superchat','sticker') THEN 1 ELSE 0 END),
                           SUM(CASE WHEN kind IN ('member','gift') THEN n ELSE 0 END) FROM sc_superchat INDEXED BY sc_superchat_ix
                           WHERE sid=? GROUP BY day""", (sid,)).fetchall()
        sc = {}
        for k, n in (("today", 1), ("7d", 7), ("30d", 30), ("all", 0)):
            d0 = _since(n)
            rr = [r for r in per if r[0] >= d0]
            sc[k] = {"usd": round(sum(r[1] or 0 for r in rr), 2), "inr": round(sum(r[2] or 0 for r in rr)),
                     "count": sum(r[3] or 0 for r in rr), "members": sum(r[4] or 0 for r in rr)}
        top = [dict(r) for r in c.execute("""SELECT author, amount, currency, usd, inr, ts, text FROM sc_superchat INDEXED BY sc_superchat_ix
                                             WHERE sid=? AND day>=? AND kind IN ('superchat','sticker') ORDER BY usd DESC LIMIT 5""",
                                          (sid, _since(30)))]
        st = [dict(r) for r in c.execute("SELECT day, subs, views, videos FROM sc_chstats WHERE sid=? ORDER BY day DESC LIMIT 31", (sid,))]
    if not st and sid.startswith("yt:") and sid not in _STAT_BUSY:   # never read yet: read it in the background (the
        _STAT_BUSY.add(sid)                                            # page doesn't wait; it shows on the next load)
        threading.Thread(target=_first_stats, args=(sid,), daemon=True).start()
    if False:
        try:
            got = _sane(channel_stats([sid[3:]]))
            if got:
                (s_, v_, n_), now = next(iter(got.values())), int(time.time())
                with store._lock:
                    c = _db()
                    c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (_day(), sid, s_, v_, n_, now))
                    c.execute("INSERT OR IGNORE INTO sc_intra VALUES (?,?,?,?)", (sid, now, s_, v_))
                    c.commit()
                st = [{"day": _day(), "subs": s_, "views": v_, "videos": n_}]
        except Exception as e:
            print(f"Stats of {sid}: {str(e)[:100]}")
    stats = None
    if st:
        last = st[0]

        def gain(n):
            old = next((x for x in st if x["day"] <= (datetime.strptime(last["day"], "%Y-%m-%d").date()
                                                     - timedelta(days=n)).strftime("%Y-%m-%d")), None)
            if old and n == 1 and len(st) >= 2:      # a frozen counter's catch-up spread over the frozen days
                asc = [(x["day"], x["views"]) for x in reversed(st)]
                f = frozen_start(asc, 0, 1)
                d = max(1, (datetime.strptime(last["day"], "%Y-%m-%d") - datetime.strptime(f[0], "%Y-%m-%d")).days)
                if d > 1 and last["views"] is not None and f[1] is not None:
                    return {"views": round((last["views"] - f[1]) / d), "spread_days": d,
                            "subs": (last["subs"] - old["subs"]) if last["subs"] is not None and old["subs"] is not None else None}
            return None if not old else {"views": (last["views"] or 0) - (old["views"] or 0),
                                         "subs": (last["subs"] or 0) - (old["subs"] or 0) if last["subs"] is not None and old["subs"] is not None else None}
        stats = {"day": last["day"], "subs": last["subs"], "views": last["views"], "videos": last["videos"],
                 "gain_1d": gain(1), "gain_7d": gain(7), "gain_30d": gain(30),
                 "days": [{"day": x["day"], "views": x["views"], "subs": x["subs"]} for x in reversed(st)]}
    has_sc = any(v["count"] or v["members"] for v in sc.values())
    reading = any(st.get("sid") == sid and st.get("cont") for st in list(_CHAT.values()))
    return {"superchats": sc if has_sc else None, "top_superchats": top, "stats": stats,
            "sc_status": "reading" if reading else ("recorded" if has_sc else ("off" if not SUPERCHAT_ON else "not_top"))}


def window_superchats(d0: str, d1: str) -> dict:
    """{sid: {usd, inr, count}} for days d0..d1."""
    with store.reading():
        rows = _db().execute("""SELECT sid, SUM(usd), SUM(inr), SUM(CASE WHEN kind IN ('superchat','sticker') THEN 1 ELSE 0 END)
                                FROM sc_superchat WHERE day BETWEEN ? AND ? GROUP BY sid""", (d0, d1)).fetchall()
    return {r[0]: {"usd": round(r[1] or 0, 2), "inr": round(r[2] or 0), "count": r[3] or 0} for r in rows}


def window_views(d0: str, d1: str) -> dict:
    """{sid: {views gained, subs gained, subs, views}} between the last snapshot before d0 (or on it) and the last on
    or before d1. Channels with a single snapshot in reach have no gain yet."""
    prev = (datetime.strptime(d0, "%Y-%m-%d").date() - timedelta(days=1)).strftime("%Y-%m-%d")
    with store.reading():
        rows = _db().execute("""SELECT sid, day, subs, views FROM sc_chstats WHERE day BETWEEN ? AND ? ORDER BY sid, day""",
                             ((datetime.strptime(prev, "%Y-%m-%d").date() - timedelta(days=3)).strftime("%Y-%m-%d"), d1)).fetchall()
    by = {}
    for r in rows:
        by.setdefault(r[0], []).append(r)
    out = {}
    for sid, L in by.items():
        start = [x for x in L if x[1] <= prev] or [x for x in L if x[1] <= d0]
        if not start:
            continue
        a, b = start[-1], L[-1]
        if a[1] == b[1]:
            continue
        out[sid] = {"vg": max(0, (b[3] or 0) - (a[3] or 0)), "sg": (b[2] - a[2]) if a[2] is not None and b[2] is not None else None,
                    "subs": b[2], "views": b[3]}
    return out


def probe_chat(vid: str, seconds: int = 60) -> str:
    """Read one stream's chat for a while and list what was found (for checking from the command line)."""
    vid = vid.strip().rstrip("/").rsplit("/", 1)[-1].split("v=")[-1].split("&")[0]
    try:
        st = _chat_start(vid)
    except Exception as e:
        return f"Could not open the chat of {vid}: {e}"
    lines = [f"Chat opened for {vid} (client {st['ver']}, key {'yes' if st['key'] else 'no'}). On screen now: {len(st['actions'])} items."]
    found = paid_items(st["actions"])
    t_end, polls = time.time() + seconds, 0
    while time.time() < t_end and st.get("cont"):
        time.sleep(min(10, max(4, st["wait"] / 1000)))
        try:
            nx = _chat_next(st)
        except Exception as e:
            lines.append(f"Poll failed: {e}")
            break
        polls += 1
        st.update(cont=nx["cont"], wait=nx["wait"])
        found += paid_items(nx["actions"])
        lines.append(f"poll {polls}: {len(nx['actions'])} chat actions")
    for x in found:
        usd = to_usd(x["amount"], x["currency"]) if x["amount"] else 0
        lines.append(f"  {x['kind']:9} {x['author'][:24]:24} {x['amount']:>10.2f} {x['currency']:3}  = ${usd:,.2f}  x{x['n']}")
    lines.append(f"{len(found)} paid items found in {seconds}s." + ("" if found else " (None is normal if nobody paid in that time.)"))
    return "\n".join(lines)


def resolve_handle(chan: str):
    """'@handle', a channel URL or a UC id -> the channel's UC id. YouTube Data API forHandle when a key is set
    (exact), else the channel page's canonical link (not the first id on the page: pages list other channels too)."""
    x = chan.strip().rstrip("/").rsplit("/", 1)[-1]
    if re.fullmatch(r"UC[\w-]{22}", x):
        return x
    h = "@" + x.lstrip("@")
    key = os.getenv("YOUTUBE_API_KEY")
    try:
        if key:
            j = events._http.get("https://www.googleapis.com/youtube/v3/channels",
                                 params={"part": "id", "forHandle": h, "key": key}, timeout=12).json()
            if j.get("items"):
                return j["items"][0]["id"]
        r = events._http.get(f"https://www.youtube.com/{h}", timeout=12,
                             headers={"User-Agent": events._UA}, cookies={"CONSENT": "YES+", "SOCS": "CAI"})
        m = (re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', r.text)
             or re.search(r'"externalId"\s*:\s*"(UC[\w-]{22})"', r.text))
        return m.group(1) if m else None
    except Exception:
        return None


def probe_stats(chan: str) -> str:
    cid = resolve_handle(chan)
    if not cid:
        return f"Could not find {chan}."
    got = channel_stats([cid]).get(cid)
    if not got:
        return f"No stats read for {cid} ({'YouTube Data API' if os.getenv('YOUTUBE_API_KEY') else 'About page'})."
    s, v, n = got
    return f"{cid}: subscribers {s if s is not None else 'hidden'}, total views {v:,}, videos {n}  (via {'YouTube Data API' if os.getenv('YOUTUBE_API_KEY') else 'About page'})"


# ---------- past streams (last 30 days), from the platforms themselves ----------

_PAST = {}            # sid -> (time fetched, result)


def _ago_to_ts(txt: str):
    """'Streamed 2 days ago' / '3 weeks ago' -> approximate unix time."""
    m = re.search(r"(\d+)\s*(seconds?|minutes?|hours?|days?|weeks?|months?|years?|mo|s|m|h|d|w|y)\s+ago", (txt or "").lower())
    if not m:
        return None
    sec = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2592000, "year": 31536000,
           "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "mo": 2592000, "y": 31536000}
    u = m.group(2)
    return int(time.time() - int(m.group(1)) * sec[u if u in sec else u.rstrip("s")])


def _dur(txt: str) -> int:
    """'3:45:12' -> seconds; Twitch '3h2m1s' -> seconds."""
    if not txt:
        return 0
    if ":" in txt:
        n = 0
        for p in txt.split(":"):
            n = n * 60 + int(p or 0)
        return n
    return sum(int(v) * {"h": 3600, "m": 60, "s": 1}[u] for v, u in re.findall(r"(\d+)([hms])", txt))


def _walk(o, key, out):
    if isinstance(o, dict):
        if key in o:
            out.append(o[key])
        for v in o.values():
            _walk(v, key, out)
    elif isinstance(o, list):
        for v in o:
            _walk(v, key, out)
    return out


def _yt_past(cid: str, tab: str = "streams") -> list:
    """Videos on a channel tab: 'streams' (past live streams) or 'videos' (uploads)."""
    r = events._http.get(f"https://www.youtube.com/channel/{cid}/{tab}", timeout=15,
                         headers={"User-Agent": events._UA, "Accept-Language": "en-US,en;q=0.9"},
                         cookies={"CONSENT": "YES+", "SOCS": "CAI"})
    r.raise_for_status()
    m = re.search(r'var ytInitialData\s*=\s*(\{.+?\})\s*;\s*</script>', r.text, re.S)
    if not m:
        return []
    out = _parse_tab(json.loads(m.group(1)))
    # a channel with no Live tab answers with its home page: uploads were listed as past streams (Triggered Insaan, 30 Dec)
    return [x for x in out if (x["when"] or "").lower().startswith("streamed")] if tab == "streams" else out


def _parse_tab(data) -> list:
    out = []
    # newer layout: lockupViewModel (title, "2M" views with "2 million views" label, "Streamed 16h ago", duration badge)
    for v in _walk(data, "lockupViewModel", []):
        if v.get("contentType") not in (None, "LOCKUP_CONTENT_TYPE_VIDEO") or not v.get("contentId"):
            continue
        md = ((v.get("metadata") or {}).get("lockupMetadataViewModel") or {})
        parts = [p for row in (((md.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or [])
                 for p in (row.get("metadataParts") or [])]
        labels = [(p.get("accessibilityLabel") or ((p.get("text") or {}).get("content") or "")) for p in parts]
        views = next((x for x in labels if "view" in x.lower()), "")
        when = next((x for x in labels if "ago" in x.lower()), "")
        if any("watching" in x.lower() for x in labels):
            continue
        badge = next((b.get("thumbnailBadgeViewModel", {}).get("text") for o in _walk(v.get("contentImage") or {}, "badges", [])
                      for b in o if b.get("thumbnailBadgeViewModel")), "")
        out.append({"id": v["contentId"], "title": (md.get("title") or {}).get("content") or "", "ts": _ago_to_ts(when),
                    "when": when, "views": platforms.parse_count(views),
                    "secs": _dur(badge) if badge and re.fullmatch(r"[\d:]+", badge) else 0,
                    "url": f"https://www.youtube.com/watch?v={v['contentId']}"})
    for v in _walk(data, "videoRenderer", []):
        when = (v.get("publishedTimeText") or {}).get("simpleText") or ""
        views = (v.get("viewCountText") or {}).get("simpleText") or _text(v.get("viewCountText"))
        if "watching" in (views or "").lower():
            continue                              # live right now: that's on the live part of the page
        ts = _ago_to_ts(when)
        out.append({"id": v.get("videoId"), "title": _text(v.get("title")), "ts": ts, "when": when,
                    "views": platforms.parse_count(views), "secs": _dur((v.get("lengthText") or {}).get("simpleText")),
                    "url": f"https://www.youtube.com/watch?v={v.get('videoId')}"})
    return out


def _tw_past(login: str) -> list:
    u = platforms._get("twitch", "https://api.twitch.tv/helix/users", {"login": login}).get("data") or []
    if not u:
        return []
    j = platforms._get("twitch", "https://api.twitch.tv/helix/videos", {"user_id": u[0]["id"], "type": "archive", "first": 50})
    out = []
    for v in j.get("data") or []:
        try:
            ts = int(datetime.fromisoformat(v["created_at"].replace("Z", "+00:00")).timestamp())
        except Exception:
            ts = None
        out.append({"id": v.get("id"), "title": v.get("title") or "", "ts": ts, "when": "", "views": v.get("view_count"),
                    "secs": _dur(v.get("duration")), "url": v.get("url") or ""})
    return out


def _ago_span(txt: str) -> int:
    """How coarse a 'N units ago' is: YouTube rounds down, so '2 weeks ago' is 14 to 21 days ago."""
    m = re.search(r"\d+\s*(second|minute|hour|day|week|month|year)", (txt or "").lower())
    return {"second": 60, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2678400,
            "year": 31622400}.get(m.group(1) if m else "", 86400)


def _past_fresh(sid: str) -> int:
    """Seconds to keep a channel's past-streams list: 10 minutes when it streamed in the last 12 hours (a stream that
    just ended must show up), an hour otherwise."""
    from tracker import scene
    with scene._lock:
        live = sid in scene._LIVE
    with store.reading():
        r = _db().execute("SELECT MAX(last_ts) FROM sc_vstreams WHERE sid=?", (sid,)).fetchone()
    return 600 if live or (r and r[0] and time.time() - r[0] < 12 * 3600) else 3600


def past_streams(sid: str) -> dict:
    """The channel's streams in the last 30 days as the platform lists them (title, length, total views), with the
    exact start (owner, 24 Nov: '2 weeks ago' put a 4 Nov stream on 11 Nov, so its peak showed '-') and the peak we
    recorded. YouTube: the channel's Live tab; Twitch: its past broadcasts; Kick: not available."""
    hit = _PAST.get(sid)
    if hit and time.time() - hit[0] < hit[2]:
        return hit[1]
    plat, _, ident = sid.partition(":")
    res = {"source": "", "streams": [], "note": ""}
    try:
        if plat == "yt":
            res.update(source="YouTube channel, Live tab", streams=_yt_past(ident))
        elif plat == "twitch":
            res.update(source="Twitch past broadcasts", streams=_tw_past(ident))
        else:
            res["note"] = "Kick doesn't list past streams publicly; only what this site recorded is shown."
    except Exception as e:
        res["note"] = f"Couldn't read past streams right now ({str(e)[:80]})."
    ids = [x.get("id") for x in res["streams"] if x.get("id")]
    q = ",".join("?" * len(ids))
    with store.reading():
        c = _db()
        vs = {v: (a, pk) for v, a, pk in c.execute(f"SELECT vid, first_ts, peak FROM sc_vstreams WHERE vid IN ({q})", ids)} if ids else {}
        yv = {v: t for v, t in c.execute(f"SELECT vid, ts FROM yt_videos WHERE vid IN ({q}) AND live=1 AND approx=0", ids)} if ids else {}
    for x in res["streams"]:
        # when it started: as this site saw it go live, else YouTube's exact start if it fits the 'N ago' text, else that text
        est, v = x["ts"], x.get("id")
        if v in vs and vs[v][0]:
            x["ts"] = vs[v][0]
        elif v in yv and yv[v] and (not est or est - _ago_span(x.get("when")) - 86400 <= yv[v] <= est + 86400):
            x["ts"] = yv[v]
    cut = time.time() - 30 * 86400
    res["streams"] = sorted((x for x in res["streams"] if not x["ts"] or x["ts"] >= cut), key=lambda x: -(x["ts"] or 0))[:40]
    by = _days_of(sid)                                    # each live day's peak, the rankings' rule
    per_day = {}
    for x in res["streams"]:
        x["day"] = _day(x["ts"]) if x["ts"] else ""
        span = [_day(t) for t in range(int(x["ts"]), int(x["ts"] + max(x.get("secs") or 0, 1)) + 1, 3600)] if x["ts"] else []
        pk = [by[d][0] for d in dict.fromkeys(span) if d in by and by[d][0]]    # a stream past midnight: both days
        x["peak_day"] = max(pk) if pk else None
        x["peak"] = (vs.get(x.get("id")) or (None, None))[1]     # this stream alone (recorded from 13 Nov 2026)
        per_day[x["day"]] = per_day.get(x["day"], 0) + 1
    for x in res["streams"]:
        x["same_day"] = per_day.get(x["day"], 1)          # streams that day: the day peak is all of them at once
    _PAST[sid] = (time.time(), res, _past_fresh(sid))
    if len(_PAST) > 2000:
        for k in sorted(_PAST, key=lambda k: _PAST[k][0])[:500]:
            _PAST.pop(k, None)
    return res


def stream_day(sid: str, day: str) -> dict:
    """One channel's live day for a share card: every stream that day (title, views, likes, length, own peak when
    recorded), the peak with all streams at once, hours watched, and the viewer line (this site's readings)."""
    from tracker import scene
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or ""):
        return {}
    P = [x for x in (past_streams(sid).get("streams") or []) if x.get("day") == day]
    likes = {v["vid"]: v for v in _safe(channel_videos, sid) or []}
    d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()
    with store.reading():
        c = scene._db()
        D = c.execute("SELECT MAX(peak), SUM(hw), SUM(mins) FROM sc_daily WHERE sid=? AND day=?", (sid, day)).fetchone()
        pat = c.execute("SELECT peak_at FROM sc_daily WHERE sid=? AND day=? ORDER BY peak DESC LIMIT 1", (sid, day)).fetchone()
        S = c.execute("SELECT ts, MAX(viewers) FROM sc_samples WHERE sid=? AND ts>=? AND ts<? GROUP BY ts ORDER BY ts",
                      (sid, d0, d0 + 86400)).fetchall()
    streams = []
    for x in P:
        v = likes.get(x.get("id")) or {}
        streams.append({"vid": x.get("id"), "title": x["title"], "views": x.get("views") if x.get("views") is not None else v.get("views"),
                        "likes": v.get("likes"), "secs": x.get("secs") or 0, "peak": x.get("peak"), "url": x.get("url"),
                        "ts": v["ts"] if v.get("ts") and not v.get("approx") else x.get("ts")})   # YouTube's own start time when known
    from tracker import livecurve
    S = livecurve.merged([list(r) for r in S], livecurve.points(sid, d0, d0 + 86400))
    peak, pat = (D[0] or 0) if D else 0, pat[0] if pat else None
    top = max(S, key=lambda p: p[1], default=None)
    if top and peak and top[1] >= peak * .999:    # the detailed line has the peak itself: its real time, not the scan's
        pat = top[0]
    streams.sort(key=lambda z: -(z["views"] or 0))
    lk = [z["likes"] for z in streams if z["likes"] is not None]
    return {"sid": sid, "day": day, "peak": peak, "peak_at": pat,
            "hw": round(D[1] or 0) if D else 0, "avg": round(D[1] / (D[2] / 60)) if D and D[1] and D[2] else None, "live_mins": round(D[2] or 0) if D else 0,
            "views": sum(z["views"] or 0 for z in streams), "likes": sum(lk) if lk else None,
            "secs": max((z["secs"] for z in streams), default=0), "streams": streams, "series": [[a, b] for a, b in S],
            "event": _safe_d(sid, day)}


def _safe_d(sid, day):
    try:
        from tracker import eventpage
        return eventpage.day_event(sid, day)
    except Exception as e:
        print(f"day_event failed: {str(e)[:120]}")
        return {}


# ---------- any YouTube channel: search, add, track daily ----------

_YTS = {}             # query -> (time, results)


def yt_channel_search(q: str, gl: str = "IN") -> list:
    """YouTube's own channel search: [{sid, name, logo, subs_text, handle}]. Cached 10 minutes."""
    q = (q or "").strip()[:60]
    hit = _YTS.get(q.lower())
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    r = events._http.post("https://www.youtube.com/youtubei/v1/search?prettyPrint=false",
                          json={"context": {"client": {"clientName": "WEB", "clientVersion": "2.20251001.00.00", "hl": "en", "gl": gl}},
                                "query": q, "params": "EgIQAg=="},          # filter: channels
                          headers={"User-Agent": events._UA, "Content-Type": "application/json",
                                   "Origin": "https://www.youtube.com"}, timeout=10)
    r.raise_for_status()
    out = []
    for ch in _walk(r.json(), "channelRenderer", []):
        cid = ch.get("channelId") or ""
        if not cid.startswith("UC"):
            continue
        texts = [_text(ch.get(k)) for k in ("subscriberCountText", "videoCountText")]
        subs = next((t for t in texts if "subscriber" in t.lower()), "")
        handle = next((t for t in texts if t.startswith("@")), "")
        th = ((ch.get("thumbnail") or {}).get("thumbnails") or [{}])[-1].get("url", "")
        out.append({"sid": "yt:" + cid, "name": _text(ch.get("title")), "logo": ("https:" + th) if th.startswith("//") else th,
                    "subs_text": subs, "handle": handle})
    _YTS[q.lower()] = (time.time(), out[:10])
    if len(_YTS) > 1000:
        _YTS.clear()
    return out[:10]


def _channel_info(cid: str) -> dict:
    """Name, avatar and country from the channel's page."""
    r = events._http.get(f"https://www.youtube.com/channel/{cid}/about", timeout=12,
                         headers={"User-Agent": events._UA, "Accept-Language": "en-US,en;q=0.9"},
                         cookies={"CONSENT": "YES+", "SOCS": "CAI"})
    r.raise_for_status()
    h = r.text
    meta = lambda p: (re.search(r'<meta property="%s" content="([^"]*)"' % p, h) or [None, ""])[1]
    import html as _html
    m = re.search(r'"country"\s*:\s*"([^"]+)"', h)
    return {"name": _html.unescape(meta("og:title")), "logo": meta("og:image"), "country": m.group(1) if m else ""}


def ensure_channel(sid: str, name: str = "", logo: str = "") -> bool:
    """Make sure a YouTube channel is in sc_channels and followed daily (tracked=1), even if it has never been seen
    live. Takes its first stats snapshot right away. False if the channel can't be found."""
    from tracker import scene
    if not re.fullmatch(r"yt:UC[\w-]{22}", sid or ""):
        return False
    with store.reading():
        row = _db().execute("SELECT sid, tracked, EXISTS(SELECT 1 FROM sc_chstats WHERE sid=?) FROM sc_channels WHERE sid=?", (sid, sid)).fetchone()
    if row and row[1] and row[2]:
        return True
    cid = sid[3:]
    if not row:
        try:
            info = _channel_info(cid)
        except Exception:
            info = {"name": name, "logo": logo, "country": ""}
        nm = info.get("name") or name
        if not nm:
            return False
        ctry = scene._norm_country(info.get("country"))
        with store._lock:
            c = _db()
            c.execute("""INSERT OR IGNORE INTO sc_channels (sid, platform, name, url, logo, first_seen, last_live, title, game,
                         country, india, language, tracked) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                      (sid, "youtube", nm, f"https://www.youtube.com/channel/{cid}", info.get("logo") or logo, time.time(),
                       None, "", "", ctry, 1 if ctry == "IN" else 0, ""))
            c.commit()
    else:
        with store._lock:
            c = _db()
            c.execute("UPDATE sc_channels SET tracked=1 WHERE sid=?", (sid,))
            c.commit()
    try:
        got = _sane(channel_stats([cid])).get(cid)
        if got:
            with store._lock:
                c = _db()
                c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (_day(), sid, *got, int(time.time())))
                c.execute("INSERT OR IGNORE INTO sc_intra VALUES (?,?,?,?)", (sid, int(time.time()), got[0], got[1]))
                c.commit()
    except Exception as e:
        print(f"First stats for {sid}: {str(e)[:100]}")
    return True


def views_series(sid: str, days: int = 90) -> dict:
    """Daily snapshots and the views / subscribers gained between them, plus 7 / 30 day and per-month totals."""
    with store.reading():
        st = [dict(r) for r in _db().execute("SELECT day, subs, views, videos FROM sc_chstats WHERE sid=? ORDER BY day DESC LIMIT ?",
                                             (sid, days + 1))]
    st.reverse()
    gains = []
    for a, b in zip(st, st[1:]):
        gap = (datetime.strptime(b["day"], "%Y-%m-%d") - datetime.strptime(a["day"], "%Y-%m-%d")).days or 1
        dv = (b["views"] - a["views"]) if a["views"] and b["views"] else None
        if dv is not None and (dv < 0 or dv > .6 * b["views"]):
            dv = None                     # a missing or broken reading, not growth (24 Nov: LoLzZz '+1.04B in 30 days')
        gains.append({"day": b["day"], "views": dv, "days": gap,
                      "subs": (b["subs"] - a["subs"]) if a["subs"] is not None and b["subs"] is not None else None})
    months = {}
    for g in gains:
        months[g["day"][:7]] = months.get(g["day"][:7], 0) + (g["views"] or 0)
    return {"first": st[0]["day"] if st else None, "snapshots": st, "gains": gains,
            "months": [{"month": k, "views": v} for k, v in sorted(months.items())], "recent": recent_views(sid)}


_IBUSY = set()


def recent_views(sid: str) -> dict:
    """Views gained over the last hours, from readings taken during the day: shows a newly followed channel's views
    the same day instead of waiting for tomorrow's snapshot. Opening the page takes a fresh reading at most once an
    hour (1 YouTube API unit)."""
    with store.reading():
        R = _db().execute("SELECT ts, subs, views FROM sc_intra WHERE sid=? AND ts>? ORDER BY ts", (sid, time.time() - 26 * 3600)).fetchall()
    if sid.startswith("yt:") and os.getenv("YOUTUBE_API_KEY") and (not R or time.time() - R[-1][0] > 3600) and sid not in _IBUSY:
        _IBUSY.add(sid)

        def read():
            try:
                got = _sane(channel_stats([sid[3:]])).get(sid[3:])
                if got:
                    with store._lock:
                        c = _db()
                        c.execute("INSERT OR IGNORE INTO sc_intra VALUES (?,?,?,?)", (sid, int(time.time()), got[0], got[1]))
                        c.commit()
            except Exception:
                pass
            finally:
                _IBUSY.discard(sid)
                _META.clear()
        threading.Thread(target=read, daemon=True).start()
    if len(R) < 2 or R[-1][0] - R[0][0] < 1800 or R[0][2] is None or R[-1][2] is None or R[-1][2] < R[0][2]:
        return {"since": R[0][0] if R else None}
    return {"since": R[0][0], "ts": R[-1][0], "hours": round((R[-1][0] - R[0][0]) / 3600, 1), "views": R[-1][2] - R[0][2],
            "subs": (R[-1][1] - R[0][1]) if R[0][1] is not None and R[-1][1] is not None else None}


_SUBS = re.compile(r"([\d.,]+)\s*([KMB]?)\s*subscriber", re.I)


def subs_num(text: str) -> int:
    """'1.2K subscribers' -> 1200, '5.3M subscribers' -> 5300000, '2 subscribers' -> 2; unknown -> 0."""
    m = _SUBS.search(text or "")
    if not m:
        return 0
    try:
        return int(float(m.group(1).replace(",", "")) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2).upper()])
    except ValueError:
        return 0


def keep_real(q: str, res: dict) -> dict:
    """Search results from YouTube, Twitch and Kick, minus throwaway accounts (owner, 23 Dec: "dont show irrelevant
    channels ... not some random account that has scout name"): YouTube 1,000+ subscribers (the exact name or handle:
    100+), biggest first; Twitch live now or the exact login; Kick the exact channel (it is looked up by name)."""
    from tracker import scene
    out = {"youtube": [], "twitch": [], "kick": []}
    for x in res.get("youtube") or []:
        n = subs_num(x.get("subs_text"))
        exact = scene.name_match(q, x.get("name") or "") >= 1 or scene.name_match(q, (x.get("handle") or "").lstrip("@")) >= 1
        if n >= 1000 or (exact and n >= 100):
            out["youtube"].append({**x, "subs": n})
    out["youtube"].sort(key=lambda x: -x["subs"])
    out["twitch"] = [x for x in res.get("twitch") or [] if x.get("live") or scene.name_match(q, x.get("handle") or "") >= 1]
    out["kick"] = list(res.get("kick") or [])
    return out


def track_found(res: dict) -> int:
    """Follow every channel a search turned up (daily stats start without anyone opening them). Only adds rows:
    the stats loop reads them in batches (YouTube: 1 API unit per 50 channels)."""
    from tracker import scene
    rows = []
    for plat, L in res.items():
        for x in L:
            sid = x.get("sid") or ""
            if not re.fullmatch(r"(yt:UC[\w-]{22}|(twitch|kick):[a-z0-9_-]{2,40})", sid):
                continue
            url = (f"https://www.youtube.com/channel/{sid[3:]}" if sid.startswith("yt:") else
                   f"https://www.twitch.tv/{sid[7:]}" if sid.startswith("twitch:") else f"https://kick.com/{sid[5:]}")
            rows.append((sid, sid.split(":")[0].replace("yt", "youtube"), x.get("name") or sid.split(":", 1)[1], url, x.get("logo") or "", time.time()))
    if not rows:
        return 0
    with store._lock:
        c = _db()
        n0 = c.total_changes
        c.executemany("""INSERT OR IGNORE INTO sc_channels (sid, platform, name, url, logo, first_seen, last_live, title, game, tracked)
                         VALUES (?,?,?,?,?,?,NULL,'','',1)""", rows)
        c.executemany("UPDATE sc_channels SET tracked=1 WHERE sid=? AND COALESCE(tracked,0)=0", [(r[0],) for r in rows])
        c.commit()
        return c.total_changes - n0


# ---------- Twitch and Kick channels (lookup, followers) ----------

_KINFO = {}           # kick slug -> (time, json from kick.com/api/v2/channels/<slug>) ; shared with chat.py's chatroom ids


def kick_info(slug: str) -> dict:
    """Kick's own channel JSON (followers_count, chatroom id, user, livestream). Unofficial; Kick may block it."""
    hit = _KINFO.get(slug)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    j = {}
    try:
        r = events._http.get(f"https://kick.com/api/v2/channels/{slug}", timeout=10,
                             headers={"User-Agent": events._UA, "Accept": "application/json"})
        if r.status_code == 200:
            j = _kick_slim(r.json())
    except Exception:
        pass
    now = time.time()
    if len(_KINFO) > 3000:
        for s in [s for s, v in list(_KINFO.items()) if now - v[0] > 3600]:
            _KINFO.pop(s, None)
    _KINFO[slug] = (now, j)
    return j


def _kick_slim(j: dict) -> dict:
    """Only what the site reads. The full answer lists the channel's past streams, and every Kick channel ever asked
    about was kept whole until the next restart (31 Dec: the tracker's memory grew ~10 MB a minute)."""
    u = j.get("user") or {}
    return {"followers_count": j.get("followers_count") or j.get("followersCount"),
            "chatroom": {"id": (j.get("chatroom") or {}).get("id")},
            "user": {k: u.get(k) for k in ("profile_pic", "bio", "instagram", "twitter", "youtube", "tiktok", "facebook",
                                           "discord")} if u else {}}


def lookup(q: str, wait: float = 6.0) -> dict:
    """Channels matching q on YouTube (channel search), Twitch (channel search) and Kick (exact channel name). The three
    are asked at once and whatever hasn't answered within `wait` seconds is left out (8 Dec: one after another, the
    compare page's search took 30 to 60 s)."""
    from concurrent.futures import ThreadPoolExecutor, wait as _wait
    out = {"youtube": [], "twitch": [], "kick": []}

    def yt():
        return yt_channel_search(q)

    def tw():
        res = []
        for x in (platforms._get("twitch", "https://api.twitch.tv/helix/search/channels", {"query": q, "first": 6}).get("data") or []):
            res.append({"sid": "twitch:" + x["broadcaster_login"].lower(), "name": x.get("display_name") or x["broadcaster_login"],
                        "logo": x.get("thumbnail_url") or "", "live": bool(x.get("is_live")),
                        "subs_text": x.get("game_name") or "", "handle": x["broadcaster_login"]})
        return res

    slug = re.sub(r"[^a-z0-9_-]", "", q.lower().replace(" ", ""))[:40]

    def kk():
        res = []
        for x in (platforms._get("kick", "https://api.kick.com/public/v1/channels", [("slug", slug)]).get("data") or []):
            live = (x.get("stream") or {}).get("is_live")
            res.append({"sid": "kick:" + x["slug"].lower(), "name": x["slug"], "logo": "", "live": bool(live),
                        "subs_text": (x.get("category") or {}).get("name") or "", "handle": x["slug"]})
        return res
    jobs = {"youtube": yt}
    if platforms._keys("twitch"):
        jobs["twitch"] = tw
    if slug and platforms._keys("kick"):
        jobs["kick"] = kk
    ex = ThreadPoolExecutor(max_workers=3)
    futs = {ex.submit(f): k for k, f in jobs.items()}
    done, _ = _wait(futs, timeout=wait)
    for f in done:
        try:
            out[futs[f]] = f.result() or []
        except Exception:
            pass
    ex.shutdown(wait=False)
    return out


def _twitch_users(logins: list) -> dict:
    out = {}
    for i in range(0, len(logins), 100):
        for u in platforms._get("twitch", "https://api.twitch.tv/helix/users", [("login", x) for x in logins[i:i + 100]]).get("data") or []:
            out[u["login"].lower()] = u
    return out


def twitch_followers(logins: list) -> dict:
    """{login: followers}. Needs the connected Twitch account (track.py twitch-login); Twitch only gives follower totals
    to logged-in accounts."""
    from tracker import moments
    if not logins:
        return {}
    tok = moments._user_token()
    if not tok:
        return _twitch_followers_public(logins)
    cid = (platforms._keys("twitch") or ("",))[0]
    users, out = _twitch_users(logins), {}
    for login, u in users.items():
        r = platforms._http.get("https://api.twitch.tv/helix/channels/followers", params={"broadcaster_id": u["id"], "first": 1},
                                headers={"Authorization": f"Bearer {tok}", "Client-Id": cid}, timeout=10)
        if r.status_code == 200:
            out[login] = int(r.json().get("total") or 0)
    return out


_GQL_CID = "kimne78kx3ncx6brgo4mv6wki5h1ko"     # the public client id twitch.tv itself uses


def _twitch_followers_public(logins: list) -> dict:
    """{login: followers} without a connected account: Twitch's own public website API (the follower count shown on
    every channel page). Unofficial, so it is only the fallback; batches of 30."""
    out = {}
    logins = [l.lower() for l in logins if re.fullmatch(r"[a-z0-9_]{2,40}", l.lower())]
    for i in range(0, len(logins), 30):
        part = logins[i:i + 30]
        body = [{"query": 'query{user(login:"%s"){login followers{totalCount}}}' % l} for l in part]
        try:
            r = platforms._http.post("https://gql.twitch.tv/gql", json=body, headers={"Client-Id": _GQL_CID}, timeout=15)
            if r.status_code != 200:
                break
            for item in r.json() if isinstance(r.json(), list) else []:
                u = ((item or {}).get("data") or {}).get("user") or {}
                n = (u.get("followers") or {}).get("totalCount")
                if u.get("login") and isinstance(n, int):
                    out[u["login"].lower()] = n
        except Exception as e:
            print(f"Twitch followers (public): {str(e)[:100]}")
            break
    return out


def ensure_any(sid: str) -> bool:
    """Like ensure_channel, for Twitch and Kick: add the channel, follow it daily, take its first follower count."""
    if sid.startswith("yt:"):
        return ensure_channel(sid)
    plat, _, ident = sid.partition(":")
    if plat not in ("twitch", "kick") or not re.fullmatch(r"[a-z0-9_-]{2,40}", ident or ""):
        return False
    with store.reading():
        row = _db().execute("SELECT tracked, EXISTS(SELECT 1 FROM sc_chstats WHERE sid=?) FROM sc_channels WHERE sid=?", (sid, sid)).fetchone()
    if row and row[0] and row[1]:
        return True
    if not row:
        name, logo = ident, ""
        try:
            if plat == "twitch":
                u = _twitch_users([ident]).get(ident)
                if not u:
                    return False
                name, logo = u.get("display_name") or ident, u.get("profile_image_url") or ""
            else:
                j = platforms._get("kick", "https://api.kick.com/public/v1/channels", [("slug", ident)]).get("data") or []
                if not j:
                    return False
                name = j[0].get("slug") or ident
                logo = ((kick_info(ident).get("user") or {}).get("profile_pic")) or ""
        except Exception:
            return False
        url = f"https://www.twitch.tv/{ident}" if plat == "twitch" else f"https://kick.com/{ident}"
        with store._lock:
            c = _db()
            c.execute("""INSERT OR IGNORE INTO sc_channels (sid, platform, name, url, logo, first_seen, last_live, title, game,
                         country, india, language, tracked) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                      (sid, plat, name, url, logo, time.time(), None, "", "", None, 0, ""))
            c.commit()
    else:
        with store._lock:
            c = _db()
            c.execute("UPDATE sc_channels SET tracked=1 WHERE sid=?", (sid,))
            c.commit()
    try:
        _follower_snapshot([sid])
    except Exception as e:
        print(f"First followers for {sid}: {str(e)[:100]}")
    return True


def _follower_snapshot(sids: list) -> int:
    """Today's follower count for Twitch / Kick channels into sc_chstats (subs column = followers)."""
    tw = [s.split(":", 1)[1] for s in sids if s.startswith("twitch:")]
    kk = [s.split(":", 1)[1] for s in sids if s.startswith("kick:")]
    got = {f"twitch:{k}": v for k, v in twitch_followers(tw).items()}
    for slug in kk:
        f = (kick_info(slug) or {}).get("followers_count") or ((kick_info(slug) or {}).get("followersCount"))
        if f is not None:
            got[f"kick:{slug}"] = int(f)
    now = time.time()
    for sid in sids:
        if sid not in got:
            _FFAIL[sid] = now                 # no count came back (banned, renamed, Kick refused): try it again later
    if got:
        with store._lock:
            c = _db()
            c.executemany("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)",
                          [(_day(), sid, n, None, None, int(time.time())) for sid, n in got.items()])
            c.commit()
    return len(got)


_FFAIL = {}      # sid -> when its follower count last failed to come back


def _streamers_first(platforms_=("twitch", "kick")) -> list:
    """Kick / Twitch channels in the rankings, Indian ones first, then by hours watched in the last 30 days (the
    rankings' own numbers: no scan of sc_daily)."""
    from tracker import ranks
    rows = [r for r in (ranks._R.get("rows") or {}).values() if r.get("platform") in platforms_ and r.get("live_30d")]
    rows.sort(key=lambda r: (r.get("country") != "IN", -(r.get("live_30d") or 0)))
    return [r["sid"] for r in rows]


def followers_once(limit: int = 300) -> int:
    """Daily follower counts for Twitch/Kick channels: followed (tracked) ones first, then the streamers in the
    rankings (India first, most watched first), then the rest by hours watched. A channel whose count didn't come back
    waits 12 hours: 1 Dec only 197 of India's 452 Kick streamers in November had a follower count (soulzeref, 4,795
    hours watched, none), as the same failing channels took the head of the queue every 15 minutes."""
    d = _day()
    since = (datetime.now(events.REPORT_TZ).date() - timedelta(days=30)).strftime("%Y-%m-%d")
    now = time.time()
    with store.reading():
        c = _db()
        done = {r[0] for r in c.execute("SELECT sid FROM sc_chstats WHERE day=? AND (sid LIKE 'kick:%' OR sid LIKE 'twitch:%')", (d,))}
        tracked = [r[0] for r in c.execute("SELECT sid FROM sc_channels WHERE platform IN ('twitch','kick') AND tracked=1")]
        ranked = _streamers_first()
        rest = [] if len(ranked) > 50 else [r[0] for r in c.execute(
            """SELECT c.sid FROM sc_channels c LEFT JOIN (SELECT sid, SUM(hw) hw FROM sc_daily WHERE day>=? GROUP BY sid) d
               ON d.sid=c.sid WHERE c.platform IN ('twitch','kick') ORDER BY COALESCE(d.hw,0) DESC LIMIT ?""",
            (since, limit * 20)).fetchall()]
    todo, seen = [], set()
    for sid in tracked + ranked + rest:
        if sid in seen or sid in done or now - _FFAIL.get(sid, 0) < 12 * 3600:
            continue
        seen.add(sid)
        todo.append(sid)
        if len(todo) >= limit:
            break
    return _follower_snapshot(todo) if todo else 0


# ---------- a channel's videos (uploads and past live streams) ----------

def _iso_dur(t: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", t or "")
    return sum(int(v or 0) * k for v, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def _yt_tab_all(cid: str, tab: str, since: float, pages: int = 12) -> list:
    """Every video on a channel tab back to `since`, following the tab's "load more" pages."""
    from tracker import scene
    r = events._http.get(f"https://www.youtube.com/channel/{cid}/{tab}", timeout=15,
                         headers={"User-Agent": events._UA, "Accept-Language": "en-US,en;q=0.9"},
                         cookies={"CONSENT": "YES+", "SOCS": "CAI"})
    r.raise_for_status()
    m = re.search(r'var ytInitialData\s*=\s*(\{.+?\})\s*;\s*</script>', r.text, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    out = _parse_tab(data)
    for _ in range(pages):
        if not out or min((x["ts"] or time.time()) for x in out) < since:
            break
        tok = scene._continuation(data)
        if not tok:
            break
        r = events._http.post("https://www.youtube.com/youtubei/v1/browse?prettyPrint=false",
                              json={"context": {"client": {"clientName": "WEB", "clientVersion": "2.20251001.00.00", "hl": "en", "gl": "US"}},
                                    "continuation": tok},
                              headers={"User-Agent": events._UA, "Content-Type": "application/json",
                                       "Origin": "https://www.youtube.com"}, timeout=15)
        if r.status_code != 200:
            break
        data = r.json()
        more = _parse_tab(data)
        if not more:
            break
        out += more
    return out


def _playlist_ids(pid: str, since: float, key: str, pages: int = 20) -> list:
    """Video ids in a playlist (newest first) published since `since`. Missing playlists give []."""
    ids, tok = [], None
    for _ in range(pages):
        p = {"part": "contentDetails", "playlistId": pid, "maxResults": 50, "key": key, **({"pageToken": tok} if tok else {})}
        r = events._http.get("https://www.googleapis.com/youtube/v3/playlistItems", params=p, timeout=15)
        j = r.json()
        if r.status_code == 404:                 # the channel has no such playlist (no Shorts, no live streams)
            break
        if r.status_code >= 400:
            raise RuntimeError(((j.get("error") or {}).get("errors") or [{}])[0].get("reason") or f"HTTP {r.status_code}")
        old = False
        for it in j.get("items") or []:
            pub = (it.get("contentDetails") or {}).get("videoPublishedAt")
            ts = datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp() if pub else None
            if ts and ts < since:
                old = True
                continue
            ids.append(it["contentDetails"]["videoId"])
        tok = j.get("nextPageToken")
        if old or not tok:
            break
    return ids


def _api_videos(cid: str, since: float, key: str, pages: int = 20) -> list:
    """YouTube Data API: the uploads playlist (newest first) back to `since`, with exact dates, views, likes,
    comments and length. What kind each video is comes from YouTube's own per-channel playlists: UULV<id> holds the
    channel's live streams and UUSH<id> its Shorts. A premiere is a normal video (it's in neither), even though the
    API gives it live-stream details too. About 1 quota unit per 50 videos."""
    ids = _playlist_ids("UU" + cid[2:], since, key, pages)       # a channel's uploads playlist is UU + its id
    lives, shorts = set(_playlist_ids("UULV" + cid[2:], since, key, pages)), set(_playlist_ids("UUSH" + cid[2:], since, key, pages))
    out = []
    for i in range(0, len(ids), 50):
        j = events._http.get("https://www.googleapis.com/youtube/v3/videos",
                             params={"part": "snippet,statistics,contentDetails,liveStreamingDetails", "id": ",".join(ids[i:i + 50]),
                                     "key": key}, timeout=15).json()
        for v in j.get("items") or []:
            st, sn, ls = v.get("statistics") or {}, v.get("snippet") or {}, v.get("liveStreamingDetails") or {}
            pub = ls.get("actualStartTime") or sn.get("publishedAt")
            out.append({"id": v["id"], "title": sn.get("title") or "", "short": 1 if v["id"] in shorts else 0,
                        "ts": int(datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp()) if pub else None,
                        "views": int(st["viewCount"]) if "viewCount" in st else None,
                        "likes": int(st["likeCount"]) if "likeCount" in st else None,
                        "comments": int(st["commentCount"]) if "commentCount" in st else None,
                        "secs": _iso_dur((v.get("contentDetails") or {}).get("duration")), "live": 1 if v["id"] in lives else 0, "approx": 0,
                        "cat": int(sn["categoryId"]) if str(sn.get("categoryId") or "").isdigit() else None})
    return out


def _tw_videos(login: str, since: float) -> list:
    """Twitch: past broadcasts, highlights and uploads (title, date, views, length). Twitch keeps past broadcasts for
    7 to 60 days, so older streams only appear if the streamer saved them as highlights."""
    u = (platforms._get("twitch", "https://api.twitch.tv/helix/users", {"login": login}).get("data") or [{}])[0]
    if not u.get("id"):
        return []
    out, cur = [], None
    for _ in range(10):
        j = platforms._get("twitch", "https://api.twitch.tv/helix/videos",
                           {"user_id": u["id"], "type": "all", "first": 100, **({"after": cur} if cur else {})})
        for v in j.get("data") or []:
            ts = int(datetime.fromisoformat(v["created_at"].replace("Z", "+00:00")).timestamp()) if v.get("created_at") else None
            if ts and ts < since:
                continue
            out.append({"id": "tw:" + v["id"], "title": v.get("title") or "", "ts": ts, "views": v.get("view_count"),
                        "likes": None, "comments": None, "secs": _dur(v.get("duration")), "live": 1 if v.get("type") == "archive" else 0,
                        "short": 0, "approx": 0, "url": v.get("url") or ""})
        cur = (j.get("pagination") or {}).get("cursor")
        if not cur:
            break
    return out


def _kick_videos(slug: str, since: float) -> list:
    """Kick: past broadcasts from kick.com's channel videos list (unofficial; Kick may block it)."""
    r = events._http.get(f"https://kick.com/api/v2/channels/{slug}/videos", timeout=12,
                         headers={"User-Agent": events._UA, "Accept": "application/json"})
    if r.status_code != 200:
        return []
    out = []
    for v in r.json() if isinstance(r.json(), list) else []:
        ls = v.get("livestream") or v         # the list's items are the past livestreams themselves (title, duration)
        created = v.get("created_at") or ls.get("created_at") or ls.get("start_time")
        try:
            ts = int(datetime.fromisoformat(str(created).replace("Z", "+00:00").replace(" ", "T")).timestamp()) if created else None
        except ValueError:
            ts = None
        if ts and ts < since:
            continue
        uid = v.get("uuid") or v.get("id")
        vu = (v.get("video") or {}).get("uuid") or uid           # the VOD's page is under the video's uuid
        out.append({"id": f"kk:{uid}", "title": ls.get("session_title") or v.get("title") or "", "ts": ts,
                    "views": v.get("views") or ls.get("views"), "likes": None, "comments": None,
                    "secs": int((ls.get("duration") or 0) / 1000) if (ls.get("duration") or 0) > 10000 else int(ls.get("duration") or 0),
                    "live": 1, "short": 0, "approx": 0, "url": f"https://kick.com/{slug}/videos/{vu}"})
    return out


_VBUSY = set()
_VFAIL = {}      # sid -> when reading its videos last came back empty


def _refresh_videos(sid: str, full: bool, since_ts: float = None):
    """Fetch the channel's videos (everything on a full pass, the last 60 days otherwise, or back to since_ts) and
    store them."""
    if sid in _VBUSY:
        return
    _VBUSY.add(sid)
    try:
        plat, _, ident = sid.partition(":")
        failed = False
        since = since_ts if since_ts else (0 if full else time.time() - 60 * 86400)
        full = full or bool(since_ts)
        key = os.getenv("YOUTUBE_API_KEY")
        if plat == "yt":
            vids = None
            if key and events.yt_quota_left(.9):
                try:
                    vids = _api_videos(ident, since, key, pages=60 if full else 3)
                except Exception as e:           # quota used up or YouTube refused: read the channel's pages instead (free)
                    print(f"Videos of {sid} via API: {str(e)[:80]}; reading the channel pages")
            failed = vids is None
            if vids is None:
                vids = [{**x, "live": 0, "approx": 1} for x in _yt_tab_all(ident, "videos", since, pages=30 if full else 3)]
                vids += [{**x, "live": 1, "approx": 1} for x in _yt_tab_all(ident, "streams", since, pages=15 if full else 2)]
        elif plat == "twitch":
            vids = _tw_videos(ident, since)
        elif plat == "kick":
            vids = _kick_videos(ident, since)
        else:
            vids = []
        now = int(time.time())
        from tracker import scene
        rows = [(v["id"], sid, v["ts"], v["title"], v.get("views"), v.get("likes"), v.get("comments"), v.get("secs") or 0,
                 v.get("live", 0), v.get("approx", 1), now, v.get("short", 0), v.get("url") or "",
                 scene.classify("", v.get("title") or ""), v.get("cat")) for v in vids if v.get("id")]
        # In pieces, the write lock let go between them, and the reads outside it: a channel's whole history (up to 3,000
        # videos) in one go held every other write, the live scan's too, for up to 43 s (29 Dec)
        if rows:
            # without the API a date is only "3 days ago": keep the first (closer) estimate once we have one
            store.write_slices("""INSERT INTO yt_videos (vid, sid, ts, title, views, likes, comments, secs, live, approx, updated, short, url, game, cat)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(vid) DO UPDATE SET game=excluded.game,
                                 cat=COALESCE(excluded.cat, yt_videos.cat),
                                 title=excluded.title, views=excluded.views,
                                 likes=COALESCE(excluded.likes, yt_videos.likes), comments=COALESCE(excluded.comments, yt_videos.comments),
                                 secs=CASE WHEN excluded.secs>0 THEN excluded.secs ELSE yt_videos.secs END,
                                 live=CASE WHEN excluded.approx=0 THEN excluded.live ELSE MAX(excluded.live, yt_videos.live) END,
                                 short=CASE WHEN excluded.approx=0 THEN excluded.short ELSE yt_videos.short END,
                                 ts=CASE WHEN excluded.approx=0 OR yt_videos.ts IS NULL THEN excluded.ts ELSE yt_videos.ts END,
                                 approx=MIN(excluded.approx, yt_videos.approx), updated=excluded.updated,
                                 url=CASE WHEN excluded.url!='' THEN excluded.url ELSE yt_videos.url END""", rows, 100)
        # what the channel makes: the game of most of its last 40 posts (for uploaders never seen live)
        with store.reading():
            c = _db()
            gs = [g for (g,) in c.execute("SELECT game FROM yt_videos WHERE sid=? ORDER BY ts DESC LIMIT 40", (sid,)).fetchall()]
            cs = [k for (k,) in c.execute("SELECT cat FROM yt_videos WHERE sid=? AND cat IS NOT NULL ORDER BY ts DESC LIMIT 40", (sid,)).fetchall()]
        named = [g for g in gs if g and g != "Other"]
        top = max(set(named), key=named.count) if named else None
        with store._lock:
            c = _db()
            if top and named.count(top) >= .3 * len(gs):
                c.execute("UPDATE sc_channels SET game=? WHERE sid=? AND (COALESCE(game,'') IN ('', 'Other') OR last_live IS NULL)", (top, sid))
            if len(cs) >= 3:
                c.execute("UPDATE sc_channels SET ytcat=? WHERE sid=?", (YT_CATS.get(max(set(cs), key=cs.count), ""), sid))
            c.commit()
        m = store.kv_get(f"vids:{sid}") or {}
        if not rows and plat == "yt" and failed:            # nothing came back: try again later instead of showing an empty page for days
            _VFAIL[sid] = time.time()
            return
        m["recent"] = now
        if since_ts:
            m["since"] = min(since_ts, m.get("since") or since_ts)
            m["since_at"] = now
        elif full:
            m["full"] = now
        store.kv_set(f"vids:{sid}", m)
    except Exception as e:
        print(f"Videos of {sid}: {str(e)[:120]}")
    finally:
        _VBUSY.discard(sid)


def channel_videos(sid: str, force: bool = False, wait: bool = True) -> list:
    """Every stored video / Short / past stream of the channel. The first visit fetches the whole history (YouTube with
    YOUTUBE_API_KEY: up to 3,000 videos, exact; without it: what the channel tabs show, dates approximate). After that
    the page is served from the database at once, while the last 60 days are refreshed in the background every 6 hours
    and the whole history weekly."""
    m = store.kv_get(f"vids:{sid}") or {}
    now = time.time()
    if force:
        _refresh_videos(sid, full=True)
    elif not m.get("full"):
        # first visit: the last 60 days now (a second or two), the whole history in the background
        if not m.get("recent") and sid not in _VBUSY:
            if wait:
                _refresh_videos(sid, full=False)
            else:                                   # compare: answer now with what is stored; the page re-asks
                def first(s_=sid):
                    _refresh_videos(s_, full=False)
                    _refresh_videos(s_, full=True)
                threading.Thread(target=first, daemon=True).start()
                with store.reading():
                    return [dict(r) for r in _db().execute("SELECT * FROM yt_videos WHERE sid=? ORDER BY ts DESC", (sid,))]
        if sid not in _VBUSY:
            threading.Thread(target=_refresh_videos, args=(sid, True), daemon=True).start()
    elif now - m["full"] > 7 * 86400:
        threading.Thread(target=_refresh_videos, args=(sid, True), daemon=True).start()
    elif now - m.get("recent", 0) > 6 * 3600:
        threading.Thread(target=_refresh_videos, args=(sid, False), daemon=True).start()
    with store.reading():
        return [dict(r) for r in _db().execute("SELECT * FROM yt_videos WHERE sid=? ORDER BY ts DESC", (sid,))]


RANGES = {"1d": 1, "3d": 3, "7d": 7, "30d": 30, "90d": 90, "6m": 182, "ytd": None, "1y": 365, "all": 0,
          "1w": 7, "1m": 30, "3m": 91}                       # (old names still accepted)


def history_loading(sid: str) -> bool:
    """True while the history is being read; false once read, or if the last try failed in the past 30 minutes."""
    if sid in _VBUSY:
        return True
    return not (store.kv_get(f"vids:{sid}") or {}).get("full") and time.time() - _VFAIL.get(sid, 0) > 1800


def prefetch_once(n: int = 5) -> int:
    """Read the last 60 days of videos of channels that have none yet (followed ones first, then the biggest), so
    every channel page shows its performance before anyone opens it. About 4 API units a channel."""
    with store.reading():
        cand = [r[0] for r in _db().execute(
            """SELECT c.sid FROM sc_channels c LEFT JOIN (SELECT s.sid, s.subs FROM sc_chstats s JOIN
               (SELECT sid, MAX(day) d FROM sc_chstats GROUP BY sid) m ON m.sid=s.sid AND m.d=s.day) t ON t.sid=c.sid
               WHERE c.platform IN ('youtube','twitch','kick') ORDER BY COALESCE(c.tracked,0) DESC, COALESCE(t.subs,0) DESC LIMIT 2000""")]
        live_recent = {r[0] for r in _db().execute("SELECT sid FROM sc_channels WHERE platform IN ('twitch','kick') AND last_live>?",
                                                   (time.time() - 3 * 86400,))}
    seen_ = set(cand)                         # Kick / Twitch: every streamer in the rankings, India first, not only the
    cand += [s_ for s_ in _streamers_first() if s_ not in seen_]   # biggest 2,000 by followers among YouTube's millions
    done = other = 0                          # (1 Dec: 184 of India's 452 Kick streamers in November had past-stream views)
    for sid in cand:
        if done >= n and other >= 30:
            break
        m = store.kv_get(f"vids:{sid}") or {}
        stale = not sid.startswith("yt:") and time.time() - max(m.get("recent", 0), m.get("full", 0)) > 6 * 3600 \
            and sid in live_recent              # Kick / Twitch: their past broadcasts' views feed the rankings
        if (m.get("recent") or m.get("full")) and not stale or sid in _VBUSY or time.time() - _VFAIL.get(sid, 0) < 6 * 3600:
            continue
        if sid.startswith("yt:"):              # YouTube API units; Twitch and Kick cost none
            if done >= n or not events.yt_quota_left(.6):
                continue
            done += 1
        else:
            if other >= 30:
                continue
            other += 1
        _refresh_videos(sid, full=False)      # the last 60 days (a few API units); the whole history when the page is opened
    return done + other


def _rss_videos(cid: str) -> list:
    """A channel's latest 15 posts from its public feed, with views and likes. Free: no API units."""
    r = events._http.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", timeout=10,
                         headers={"User-Agent": events._UA})
    if r.status_code != 200:
        return []
    return _rss_parse(r.text)


def _rss_parse(text: str) -> list:
    out = []
    for e in re.findall(r"<entry>(.*?)</entry>", text, re.S):
        v, pub = re.search(r"<yt:videoId>([\w-]{11})</yt:videoId>", e), re.search(r"<published>([^<]+)</published>", e)
        if not (v and pub):
            continue
        t, vw = re.search(r"<title>([^<]*)</title>", e), re.search(r'<media:statistics views="(\d+)"', e)
        lk, ln = re.search(r'<media:starRating count="(\d+)"', e), re.search(r'<link rel="alternate" href="([^"]+)"', e)
        out.append({"id": v.group(1), "title": html.unescape(t.group(1)) if t else "",
                    "ts": int(datetime.fromisoformat(pub.group(1).replace("Z", "+00:00")).timestamp()),
                    "views": int(vw.group(1)) if vw else None, "likes": int(lk.group(1)) if lk else None,
                    "short": 1 if ln and "/shorts/" in ln.group(1) else 0, "url": ln.group(1) if ln else "", "approx": 1})
    return out


_RSSTRIED = {}


RSS_STATS = {"last": 0, "asked": 0, "got": 0, "failed": 0, "videos": 0}


def _rss_get(cid: str):
    """The feed's posts, or None if YouTube refused (not the same as a channel with no posts)."""
    try:
        r = events._http.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", timeout=10,
                             headers={"User-Agent": events._UA})
    except Exception:
        return None
    if r.status_code != 200:
        return None
    return _rss_parse(r.text)


_FEED = {"down_at": 0, "probe_at": 0}


def _playlist_page(list_id: str):
    """ytInitialData of a public playlist page (free), or None if YouTube refused."""
    try:
        r = events._http.get(f"https://www.youtube.com/playlist?list={list_id}", timeout=15,
                             headers={"User-Agent": events._UA, "Accept-Language": "en-US,en;q=0.9"},
                             cookies={"CONSENT": "YES+", "SOCS": "CAI"})
    except Exception:
        return None
    if r.status_code != 200:
        return None
    m = re.search(r'var ytInitialData\s*=\s*(\{.+?\})\s*;\s*</script>', r.text, re.S)
    return m.group(1) if m else None


def _uploads_free(cid: str):
    """The channel's newest ~100 posts (videos, Shorts, ended streams) from its public uploads playlist page, or None.
    Dates and views are approximate ("18h ago", "1.2K views"); video_stats_once then reads the exact ones."""
    raw = _playlist_page("UU" + cid[2:])
    if raw is None:
        return None
    items = _parse_tab(json.loads(raw))
    return [{"id": v["id"], "title": v["title"], "ts": v["ts"] or int(time.time()), "views": v["views"], "likes": None,
             "short": 0, "url": v["url"], "approx": 1} for v in items if v.get("id")]


def _shorts_ids(cid: str) -> set:
    raw = _playlist_page("UUSH" + cid[2:])
    return set(re.findall(r'"videoId":\s*"([\w-]{11})"', raw or ""))


def _latest_posts(sid: str):
    """Newest posts of a YouTube channel: the public feed when YouTube serves it, else the uploads playlist page.
    When the feed fails for most channels (YouTube switched it off for a while), stop asking it for 30 minutes."""
    cid = sid[3:]
    if time.time() - _FEED["down_at"] > 1800:
        got = _rss_get(cid)
        if got is not None:
            return got
        _FEED["fails"] = _FEED.get("fails", 0) + 1
        if _FEED["fails"] >= 20:
            _FEED.update(down_at=time.time(), fails=0)
            print("YouTube channel feeds are failing: reading uploads playlist pages instead for 30 minutes")
    got = _uploads_free(cid)
    if got:
        with store.reading():
            have = {r[0] for r in _db().execute(f"SELECT vid FROM yt_videos WHERE vid IN ({','.join('?' * len(got))})",
                                               [v["id"] for v in got])}
        if any(v["id"] not in have for v in got):
            sh = _shorts_ids(cid)
            for v in got:
                v["short"] = 1 if v["id"] in sh else 0
            if sh:
                for v in got:
                    if v["short"]:
                        v["url"] = f"https://www.youtube.com/shorts/{v['id']}"
    return got


def rss_once(n: int = 600) -> int:
    """Free, no API units. Every 5 minutes: channels with nothing stored yet first (biggest first), then channels
    whose latest posts haven't been re-read for a day, so views and likes of recent posts stay current."""
    day = time.time() - 86400
    with store.reading():
        c = _db()
        new = [r[0] for r in c.execute(
            """SELECT c.sid FROM sc_channels c LEFT JOIN yt_videos v ON v.sid=c.sid
               WHERE c.platform='youtube' AND v.vid IS NULL
               ORDER BY COALESCE(c.tracked,0) DESC, COALESCE(c.last_live,0) DESC LIMIT ?""", (n * 4,))]
        old = [r[0] for r in c.execute(
            "SELECT sid FROM yt_videos WHERE sid LIKE 'yt:%' GROUP BY sid HAVING MAX(updated) < ? ORDER BY MAX(updated) LIMIT ?",
            (day, n))]
    gap = {}                                   # ranked channels more often: top tier hourly, the rest every 6 hours
    try:
        from tracker import deep
        A, B = deep.ranked_set()
        gap.update({x: 6 * 3600 - 300 for x in B})
        gap.update({x: 3300 for x in A})
    except Exception:
        A, B = [], []
    now_ = time.time()
    due = [x for x in A + B if now_ - _RSSTRIED.get(x, 0) > gap[x]]
    cand = [x for x in dict.fromkeys(new + due + old) if now_ - _RSSTRIED.get(x, 0) > gap.get(x, 86400)][:n]
    for x in cand:
        _RSSTRIED[x] = time.time()
    if not cand:
        return 0
    from tracker import scene
    got = list(_pool.map(lambda sid: (sid, _latest_posts(sid)), cand))
    now, rows = int(time.time()), []
    for sid, vids in got:
        rows += [(v["id"], sid, v["ts"], v["title"], v["views"], v["likes"], None, 0, 0, 1, now, v["short"], v["url"],
                  scene.classify("", v["title"]), None) for v in vids or []]
    _db()                                     # in slices: one write of every channel's new posts held the lock 86 s
    store.write_slices("""INSERT INTO yt_videos (vid, sid, ts, title, views, likes, comments, secs, live, approx, updated, short, url, game, cat)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(vid) DO UPDATE SET
                         views=MAX(COALESCE(excluded.views, 0), COALESCE(yt_videos.views, 0)),
                         likes=COALESCE(excluded.likes, yt_videos.likes), title=excluded.title,
                         short=MAX(COALESCE(yt_videos.short, 0), excluded.short)""", rows, n=500)
    RSS_STATS.update(last=now, asked=len(cand), got=sum(1 for _, v in got if v), failed=sum(1 for _, v in got if v is None),
                     videos=len(rows))
    return RSS_STATS["got"]


VSTATS = {"last": 0, "videos": 0, "calls": 0}


def video_stats_once(max_calls: int = 30) -> int:
    """Exact views, likes, comments, length and live/upload for posts read from the free feeds: 50 videos per API
    unit, batched across channels (about 0.3 units a channel). Posts never checked first, then the oldest checks;
    stops at 80% of the day's API allowance so channel pages and live counts keep theirs."""
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        return 0
    with store.reading():
        ids = [r[0] for r in _db().execute(
            """SELECT vid FROM yt_videos WHERE sid LIKE 'yt:%' AND ts>? AND (comments IS NULL OR updated<?
               OR (ts>? AND updated<?) OR (updated<? AND vid IN (SELECT vid FROM sc_vstreams WHERE last_ts>?)))
               ORDER BY vid NOT IN (SELECT vid FROM sc_vstreams WHERE last_ts>? AND last_ts<?), comments IS NOT NULL, ts<=?, updated LIMIT ?""",
            (time.time() - 60 * 86400, time.time() - 86400, time.time() - 2 * 86400, time.time() - 3 * 3600,
             time.time() - 3 * 3600, time.time() - 2 * 86400,
             time.time() - 2 * 86400, time.time() - 1800, time.time() - 2 * 86400, max_calls * 50))]
    done = calls = 0
    for i in range(0, len(ids), 50):
        if not events.yt_quota_left(.92):
            break
        part = ids[i:i + 50]
        try:
            r = events._http.get("https://www.googleapis.com/youtube/v3/videos", timeout=15,
                                 params={"part": "statistics,contentDetails,liveStreamingDetails,snippet", "id": ",".join(part), "key": key})
        except Exception:
            break
        calls += 1
        if r.status_code >= 400:
            break
        now, rows, seen = int(time.time()), [], set()
        for v in r.json().get("items") or []:
            st, ls, sn = v.get("statistics") or {}, v.get("liveStreamingDetails") or {}, v.get("snippet") or {}
            pub = ls.get("actualStartTime") or sn.get("publishedAt")
            seen.add(v["id"])
            rows.append((int(st["viewCount"]) if "viewCount" in st else None, int(st["likeCount"]) if "likeCount" in st else None,
                         int(st.get("commentCount") or 0), _iso_dur((v.get("contentDetails") or {}).get("duration")),
                         1 if ls.get("actualStartTime") else 0,
                         int(datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp()) if pub else None,
                         int(sn["categoryId"]) if str(sn.get("categoryId") or "").isdigit() else None, now, v["id"]))
        with store._lock:
            c = _db()
            c.executemany("""UPDATE yt_videos SET views=COALESCE(?, views), likes=COALESCE(?, likes), comments=?,
                             secs=CASE WHEN ?>0 THEN ? ELSE secs END, live=?, ts=COALESCE(?, ts), cat=COALESCE(?, cat),
                             approx=0, updated=? WHERE vid=?""",
                          [(a, b, cm, d, d, lv, t, ct, u, vid) for a, b, cm, d, lv, t, ct, u, vid in rows])
            c.executemany("INSERT OR IGNORE INTO yt_vhist VALUES (?,?,?,?,?)",     # each check kept: the video page's curve
                          [(vid, u, a, b, cm) for a, b, cm, d, lv, t, ct, u, vid in rows if a is not None])
            gone = [x for x in part if x not in seen]          # deleted or private: stop asking
            c.executemany("UPDATE yt_videos SET comments=COALESCE(comments, 0), updated=? WHERE vid=?", [(now, x) for x in gone])
            c.commit()
        done += len(rows)
    VSTATS.update(last=int(time.time()), videos=done, calls=calls)
    return done


def coverage() -> dict:
    """How many YouTube channels have their numbers: for the owner page."""
    d = _day()
    with store.reading():
        c = _db()
        tot = c.execute("SELECT COUNT(*) FROM sc_channels WHERE platform='youtube'").fetchone()[0]
        st = c.execute("SELECT COUNT(*) FROM sc_chstats WHERE day=? AND sid LIKE 'yt:%'", (d,)).fetchone()[0]
        vids = c.execute("SELECT COUNT(DISTINCT sid) FROM yt_videos WHERE sid LIKE 'yt:%'").fetchone()[0]
        fresh = c.execute("SELECT COUNT(DISTINCT sid) FROM yt_videos WHERE sid LIKE 'yt:%' AND updated>?", (time.time() - 86400,)).fetchone()[0]
        exact = c.execute("SELECT COUNT(DISTINCT sid) FROM yt_videos WHERE sid LIKE 'yt:%' AND approx=0").fetchone()[0]
    return {"channels": tot, "stats_today": st, "with_videos": vids, "videos_24h": fresh, "exact": exact,
            "feeds": dict(RSS_STATS), "vstats": dict(VSTATS)}


def _safe(f, *a):
    try:
        return f(*a)
    except Exception:
        return []


def videos_summary(sid: str, rng: str = "3m", kind: str = "all") -> dict:
    """Uploads and past live streams published in the range, with totals: count, views, average and median views per
    video, likes, comments, engagement ((likes + comments) / views) and the best video."""
    vids = channel_videos(sid)
    now = datetime.now(events.REPORT_TZ)
    days = RANGES.get(rng, 91)
    t0 = (datetime(now.year, 1, 1, tzinfo=events.REPORT_TZ).timestamp() if days is None else
          min((v["ts"] for v in vids if v["ts"]), default=time.time()) if days == 0 else time.time() - days * 86400)
    kind_of = lambda v: "live" if v["live"] else "shorts" if v.get("short") else "uploads"
    L = [dict(v) for v in vids if (v["ts"] or 0) >= t0 and (kind == "all" or kind_of(v) == kind)]
    up = [v for v in L if v["live"] and not v["views"]]          # scheduled streams: not started, no numbers yet
    for v in up:
        v["upcoming"] = True
    L = [v for v in L if not v.get("upcoming")]
    live_days = _live_stats(sid, L, t0)
    views = [v["views"] or 0 for v in L]
    lk = [v for v in L if v["likes"] is not None]
    eng = (sum((v["likes"] or 0) + (v["comments"] or 0) for v in lk) / max(1, sum(v["views"] or 0 for v in lk))) if lk else None
    srt = sorted(views)
    return {"range": rng, "kind": kind, "since": int(t0), "count": len(L), "views": sum(views),
            "avg": round(sum(views) / len(L)) if L else 0, "median": srt[len(srt) // 2] if srt else 0,
            "likes": sum(v["likes"] or 0 for v in lk) if lk else None, "comments": sum(v["comments"] or 0 for v in lk) if lk else None,
            "engagement": round(100 * eng, 2) if eng is not None else None,
            "uploads": sum(1 for v in L if kind_of(v) == "uploads"), "lives": sum(1 for v in L if v["live"]),
            "shorts": sum(1 for v in L if kind_of(v) == "shorts"),
            "per_week": round(len(L) / max(1, (time.time() - t0) / 604800), 1),
            "best": max(L, key=lambda v: v["views"] or 0) if L else None,
            "exact": bool(os.getenv("YOUTUBE_API_KEY")), "oldest": min((v["ts"] for v in vids if v["ts"]), default=None),
            "loading": history_loading(sid), "insights": _insights(L, kind_of), "upcoming": up, "live_days": live_days,
            **_chart(L, t0)}


def _live_stats(sid: str, L: list, t0: float) -> list:
    """Live numbers this site recorded: per stream (peak CCV, average, hours watched, length; from 12 Nov 2026) added
    to each live video, and per day for the channel (all its streams at once: the peak of the sum)."""
    from tracker import scene
    with store.reading():
        c = scene._db()
        vids = [v["vid"] for v in L if v["live"]]
        S = {}
        for i in range(0, len(vids), 400):
            q = vids[i:i + 400]
            S.update({r[0]: r[1:] for r in c.execute(f"SELECT vid, peak, peak_at, hw, first_ts, last_ts FROM sc_vstreams "
                                                      f"WHERE vid IN ({','.join('?' * len(q))})", q)})
        d0 = datetime.fromtimestamp(t0, events.REPORT_TZ).strftime("%Y-%m-%d")
        D = c.execute("SELECT day, MAX(peak), SUM(hw), SUM(mins) FROM sc_daily WHERE sid=? AND day>=? GROUP BY day ORDER BY day DESC",
                      (sid, d0)).fetchall()
    for v in L:
        r = S.get(v["vid"])
        if r:
            pk, pat, hw, a, b = r
            hrs = max((b - a) / 3600, 0.05)
            v.update(peak=pk, peak_at=pat, hw=round(hw), live_hours=round(hrs, 1), avg_ccv=round(hw / hrs))
    if not sid.startswith("yt:"):
        _broadcast_peaks(sid, [v for v in L if v["live"] and v.get("ts")])
    return [{"day": d, "peak": pk or 0, "hw": round(hw or 0), "hours": round((m or 0) / 60, 1)} for d, pk, hw, m in D if pk]


def _broadcast_peaks(sid: str, L: list):
    """Kick / Twitch past broadcasts: their peak live viewers, from the channel's day totals (sc_daily). Exact when
    it was the channel's only broadcast that day and the day's peak happened during it; otherwise left out ('-'),
    never guessed (owner, 23 Nov: show the peak of each live)."""
    if not L:
        return
    from tracker import scene
    day = lambda t: datetime.fromtimestamp(t, events.REPORT_TZ).strftime("%Y-%m-%d")
    span = {}
    for v in L:
        a = v["ts"]
        b = a + max(int(v.get("secs") or 0), 0)
        ds, t = [], a
        while True:
            ds.append(day(t))
            if t >= b:
                break
            t = min(t + 86400, b)
        span[v["vid"]] = (a, b, sorted(set(ds)))
    used = {}
    for a, b, ds in span.values():
        for d in ds:
            used[d] = used.get(d, 0) + 1
    with store.reading():
        rows = scene._db().execute("SELECT day, peak, peak_at, hw, mins FROM sc_daily WHERE sid=? AND day>=? AND day<=?",
                                   (sid, min(min(x[2]) for x in span.values()), max(max(x[2]) for x in span.values()))).fetchall()
    D = {}
    for d, pk, pat, hw, mins in rows:
        e = D.setdefault(d, [0, None, 0.0, 0.0])
        if (pk or 0) > e[0]:
            e[0], e[1] = pk, pat
        e[2] += hw or 0
        e[3] += mins or 0
    for v in L:
        if v.get("peak"):
            continue
        a, b, ds = span[v["vid"]]
        if any(used[d] > 1 for d in ds) or not all(d in D for d in ds[:1]):
            continue                              # two broadcasts that day: the day's peak can't be split between them
        best = max((D[d] for d in ds if d in D), key=lambda e: e[0])
        pk, pat = best[0], best[1]
        if not pk or (pat and b > a and not a - 3600 <= pat <= b + 3600):
            continue                              # the day's peak was outside this broadcast (a stream with no VOD)
        hw = sum(D[d][2] for d in ds if d in D)
        hrs = sum(D[d][3] for d in ds if d in D) / 60
        v.update(peak=pk, peak_at=pat, hw=round(hw), live_hours=round(hrs, 1), avg_ccv=round(hw / hrs) if hrs else None)


def _insights(L: list, kind_of) -> dict:
    """Average views by weekday and time of day (IST) and by format, over every post in the range (exact dates only)."""
    P = [v for v in L if v["ts"] and not v["approx"]]
    if len(P) < 5:
        return {}
    def avg_by(f):
        m = {}
        for v in P:
            m.setdefault(f(v), []).append(v["views"] or 0)
        return {k: {"avg": round(sum(a) / len(a)), "n": len(a)} for k, a in m.items()}
    dt = lambda v: datetime.fromtimestamp(v["ts"], events.REPORT_TZ)
    slot = lambda h: "Late night (0-6)" if h < 6 else "Morning (6-12)" if h < 12 else "Afternoon (12-17)" if h < 17 else "Evening (17-21)" if h < 21 else "Night (21-24)"
    return {"weekday": avg_by(lambda v: dt(v).strftime("%a")), "time": avg_by(lambda v: slot(dt(v).hour)), "format": avg_by(kind_of)}


def _chart(L: list, t0: float) -> dict:
    """What the chart and the lists need. Up to ~120 posts: every post. More (long ranges, busy channels): one point
    per week or month (posts, total views, average per post), so the line stays readable; the lists then get the
    top posts by each measure instead of all of them."""
    span = time.time() - t0
    pts = [v for v in L if v["ts"]]
    if len(pts) <= 120:
        return {"bucket": "post", "videos": L}
    size = 30 * 86400 if span > 2 * 365 * 86400 else 7 * 86400
    b = {}
    for v in pts:
        k = int(v["ts"] // size * size)
        z = b.setdefault(k, {"ts": k, "posts": 0, "views": 0, "likes": 0, "comments": 0, "lk": 0})
        z["posts"] += 1
        z["views"] += v["views"] or 0
        if v["likes"] is not None:
            z["likes"] += v["likes"] or 0
            z["comments"] += v["comments"] or 0
            z["lk"] += v["views"] or 0
    series = [{**z, "avg": round(z["views"] / z["posts"]), "eng": round(100 * (z["likes"] + z["comments"]) / z["lk"], 2) if z["lk"] else None}
              for _, z in sorted(b.items())]
    keep = {}
    for key in (lambda v: v["views"] or 0, lambda v: v["likes"] or 0, lambda v: v["comments"] or 0,
                lambda v: ((v["likes"] or 0) + (v["comments"] or 0)) / v["views"] if v["views"] and v["likes"] is not None and v["views"] > 1000 else 0):
        for v in sorted(L, key=key, reverse=True)[:30]:
            keep[v["vid"]] = v
    for v in sorted(L, key=lambda v: -(v["ts"] or 0))[:30]:          # and the newest, for sorting by date
        keep[v["vid"]] = v
    return {"bucket": "month" if size > 7 * 86400 else "week", "series": series,
            "videos": sorted(keep.values(), key=lambda v: -(v["ts"] or 0))}


# ---------- discovery: grow the list of channels so ranks mean something ----------

DISCOVER = ["BGMI", "Free Fire", "GTA 5 RP", "Valorant", "Minecraft", "Fortnite", "COD Mobile", "PUBG Mobile", "Roblox",
            "Clash of Clans", "Pokemon Unite", "Mobile Legends", "Counter Strike 2", "League of Legends", "Genshin Impact",
            "gaming", "esports", "live gaming", "news", "music", "comedy", "vlog", "tech", "cricket", "devotional",
            "podcast", "education", "cooking", "movie review", "kids"]
DISCOVER_GL = [("IN", " india"), ("IN", " tamil"), ("IN", " telugu"), ("IN", " hindi"), ("US", ""), ("BR", ""), ("ID", ""),
               ("PH", ""), ("PK", ""), ("BD", ""), ("GB", "")]


DISCOVER_PER_RUN = int(os.getenv("CHANNEL_DISCOVER_PER_RUN", "6"))   # YouTube channel searches per 15 min (no API quota)


def discover_once(n: int = 2) -> int:
    """A couple of YouTube channel searches per run (rotating through games/topics x countries); new channels are
    added untracked and picked up by the daily stats. Free: uses YouTube's site search, not the API allowance."""
    i = store.kv_get("discover_i") or 0
    added = 0
    for k in range(n):
        q, (gl, suffix) = DISCOVER[(i + k) % len(DISCOVER)], DISCOVER_GL[((i + k) // len(DISCOVER)) % len(DISCOVER_GL)]
        try:
            res = yt_channel_search(q + suffix, gl)
        except Exception:
            continue
        with store._lock:
            c = _db()
            for x in res:
                cur = c.execute("""INSERT OR IGNORE INTO sc_channels (sid, platform, name, url, logo, first_seen, last_live, title, game,
                                   country, india, language, tracked) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)""",
                                (x["sid"], "youtube", x["name"], f"https://www.youtube.com/channel/{x['sid'][3:]}", x["logo"], time.time(),
                                 None, "", "", None, 0, ""))
                added += cur.rowcount
            c.commit()
    store.kv_set("discover_i", i + n)
    return added


# ---------- the same creator on several platforms ----------

_NN = {"at": 0, "map": {}}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


_NN_LOCK = threading.Lock()


def _nn_build():
    if not _NN_LOCK.acquire(blocking=False):   # 9 Dec: the startup job and a page both built it, two ~1M-entry maps at once
        return
    try:
        m = {}
        with store.reading():
            for s_, n in _db().execute("SELECT sid, name FROM sc_channels"):
                k = _norm(n)
                if len(k) >= 5:
                    m.setdefault(k, []).append(s_)
        _NN.update(at=time.time(), map=m)
    except Exception as e:
        print(f"Channel name map: {str(e)[:100]}")
    finally:
        _NN["busy"] = False
        _NN_LOCK.release()


def linked(sid: str) -> list:
    """The same creator's channels on the other platforms: links set by hand (track.py scene link ...), else channels
    whose name matches exactly once spaces and symbols are dropped (e.g. "Soul Aman" on YouTube and "soulaman" on Kick)."""
    groups = store.kv_get("chan_links") or []
    for g in groups:
        if sid in g:
            others = [x for x in g if x != sid]
            break
    else:
        if (not _NN["at"] or time.time() - _NN["at"] > 600) and not _NN.get("busy"):
            _NN["busy"] = True                  # built / rebuilt by one background thread: a page never waits on a full
            threading.Thread(target=_nn_build, daemon=True).start()   # channel scan (4 Dec: after a start, every page
                                                # thread built it at once and channel pages took minutes)
        with store.reading():
            row = _db().execute("SELECT name FROM sc_channels WHERE sid=?", (sid,)).fetchone()
        mine = sid.split(":", 1)[0]
        others = [x for x in _NN["map"].get(_norm(row[0] if row else ""), []) if x.split(":", 1)[0] != mine]
        if sid.startswith(("kick:", "twitch:")):                    # a Kick slug / Twitch login equal to a name elsewhere
            others += [x for x in _NN["map"].get(_norm(sid.split(":", 1)[1]), []) if x.split(":", 1)[0] != mine and x not in others]
    if not others:
        return []
    with store.reading():
        rows = _db().execute(f"SELECT sid, platform, name, logo FROM sc_channels WHERE sid IN ({','.join('?' * len(others))})", others).fetchall()
    best = {}
    for r in rows:                                               # one per platform
        best.setdefault(r["platform"], dict(r))
    return list(best.values())


def creator_keys(sid: str, name) -> set:
    """The keys one_per_creator matches a creator by: the name, and the Kick slug / Twitch login (5+ characters)."""
    ks = {_norm(name)}
    if sid.startswith(("kick:", "twitch:")):
        ks.add(_norm(sid.split(":", 1)[1]))
    return {k for k in ks if len(k) >= 5}


def one_per_creator(rows: list, metric: str, keys: dict = None) -> list:
    """All-platform lists: one entry per creator. `rows` sorted best first; a later row of the same creator on another
    platform (linked by hand, or the same name / Kick slug / Twitch login once spaces and symbols are dropped, 5+
    characters) is folded into the first one as `also` (owner, 24 Nov: LoLzZz Gaming on YouTube and lolzzzgaming on
    Kick were #2 and #3 of the BGMI list)."""
    gid = {x: "link:" + min(g) for g in (store.kv_get("chan_links") or []) for x in g}
    seen, out = {}, []
    for r in rows:
        sid, pl = r["sid"], r.get("platform") or sid.split(":", 1)[0]
        ks = (keys.get(sid) if keys else None)
        if ks is None:
            ks = creator_keys(sid, r.get("name"))
        ks = ks | {gid[sid]} if sid in gid else ks
        hit = next((seen[k] for k in ks if k in seen), None)
        if hit is not None and pl != hit["platform"] and pl not in {a["platform"] for a in hit["also"]}:
            hit["also"].append({"sid": sid, "platform": pl, "name": r.get("name"), "value": r.get(metric), "hw": r.get("hw")})
            continue
        r = {**r, "platform": pl, "also": []}
        out.append(r)
        for k in ks:
            seen.setdefault(k, r)
    return out


def link(a: str, b: str, on: bool = True) -> list:
    groups = [set(g) for g in (store.kv_get("chan_links") or [])]
    ga = next((g for g in groups if a in g), None)
    gb = next((g for g in groups if b in g), None)
    if on:
        new = (ga or {a}) | (gb or {b})
        groups = [g for g in groups if g is not ga and g is not gb] + [new]
    else:
        for g in groups:
            g.discard(b if a in g else a)
        groups = [g for g in groups if len(g) > 1]
    store.kv_set("chan_links", [sorted(g) for g in groups])
    return [sorted(g) for g in groups]


# ---------- home page and game pages: channels and videos, not only live ----------

def frozen_start(L: list, day_i: int, val_i: int):
    """The snapshot a channel's latest view gain really starts from. YouTube sometimes freezes a channel's view counter
    for days and then adds all of it at once (Techno Gamerz, 7-11 Dec 2026: the same number five days, then +62.5M):
    the gain belongs to every frozen day, not the last one. L: rows by day, oldest first; walks back over the snapshots
    equal to the one before the newest."""
    j = len(L) - 2
    while j > 0 and L[j - 1][val_i] is not None and L[j - 1][val_i] == L[-2][val_i] and L[-1][val_i] != L[-2][val_i]:
        j -= 1
    return L[j]


_GR = {}
_GRL = threading.Lock()


def gain_rows(upto: str, back: int = 7, latest: bool = False) -> dict:
    """{sid: (d1, s1, v1, d2, s2, v2, fz, d3, s3, v3)}: each YouTube channel's snapshot on `upto` (latest=True: its
    newest snapshot in the 2 days before too) and the two before it within `back` days (day, subscribers, views),
    and fz, the first day its views stood at v2 (a frozen counter's start). Index seeks per channel (sc_chstats_sid),
    no sorting and no Python over the history: reading every row into Python took 100+ s (12 Dec). Cached 10 min."""
    key = f"{upto}:{int(latest)}"
    hit = _GR.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    with _GRL:
        hit = _GR.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        up = datetime.strptime(upto, "%Y-%m-%d").date()
        lo = (up - timedelta(days=back)).strftime("%Y-%m-%d")
        where = ("t.day BETWEEN ? AND ? AND t.day=(SELECT MAX(x.day) FROM sc_chstats x WHERE x.sid=t.sid AND x.day<=?)"
                 if latest else "t.day=?")
        args = ((up - timedelta(days=2)).strftime("%Y-%m-%d"), upto, upto) if latest else (upto,)
        with store.reading():
            rows = _db().execute(f"""
                SELECT t.sid, t.day, t.subs, t.views, p.day, p.subs, p.views,
                       (SELECT MIN(f.day) FROM sc_chstats f WHERE f.sid=t.sid AND f.day>=? AND f.day<t.day AND f.views=p.views),
                       q.day, q.subs, q.views
                FROM sc_chstats t
                JOIN sc_chstats p ON p.sid=t.sid AND p.day=(SELECT MAX(y.day) FROM sc_chstats y WHERE y.sid=t.sid AND y.day<t.day AND y.day>=?)
                LEFT JOIN sc_chstats q ON q.sid=t.sid AND q.day=(SELECT MAX(z.day) FROM sc_chstats z WHERE z.sid=t.sid AND z.day<p.day AND z.day>=?)
                WHERE t.sid LIKE 'yt:%' AND {where}""", (lo, lo, lo, *args)).fetchall()
        out = {r[0]: tuple(r[1:]) for r in rows}
        _GR[key] = (time.time(), out)
        for k in [k for k in _GR if k != key and time.time() - _GR[k][0] > 3600]:
            _GR.pop(k, None)
        return out


_ORD = {}


def _days(a: str, b: str) -> int:
    """Days from a to b (YYYY-MM-DD); parsed once per date string (200K channels per call)."""
    def o(x):
        v = _ORD.get(x)
        if v is None:
            v = _ORD[x] = datetime.strptime(x, "%Y-%m-%d").toordinal()
            if len(_ORD) > 5000:
                _ORD.clear()
        return v
    return o(b) - o(a)


def gain_of(t) -> tuple:
    """(views per day, subs gained, frozen days or None) from a gain_rows entry: a frozen view counter's catch-up
    (YouTube held Techno Gamerz at the same number 7-11 Dec 2026, then added 62.5M) spread over the frozen days."""
    d1, s1, v1, d2, s2, v2, fz = t[:7]
    v = sp = None
    if v1 is not None and v2 is not None and 0 <= v1 - v2 <= 0.25 * max(v1, 1):
        a = fz if (v1 != v2 and fz) else d2
        gap = max(1, _days(a, d1))
        v = round((v1 - v2) / gap)
        sp = gap if a != d2 and gap > 1 else None
    sg = None
    if s1 is not None and s2 is not None and abs(s1 - s2) <= max(0.05 * s2, 500):   # +10M subs in a day = a misread
        sg = round((s1 - s2) / max(1, _days(d2, d1)))
    return v, sg, sp


def _latest_gains(day_back: int = 1) -> dict:
    """{sid: (views gained per day, subs gained)} between each channel's last two daily snapshots (the newest no older
    than two days)."""
    today = datetime.now(events.REPORT_TZ).date()
    d0 = (today - timedelta(days=2)).strftime("%Y-%m-%d")
    out = {}
    for sid, t in gain_rows(today.strftime("%Y-%m-%d"), latest=True).items():
        if t[0] >= d0:
            v, sg, _ = gain_of(t)
            out[sid] = (v, sg)
    return out


def _prev_gains() -> dict:
    """{sid: (views gained, subs gained)} one day earlier than _latest_gains: for rank arrows."""
    out = {}
    for sid, t in gain_rows(datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d"), latest=True).items():
        v2, s2, v3, s3 = t[5], t[4], t[9], t[8]
        if t[7] is None:
            continue
        ok = v3 is not None and v2 is not None and 0 <= v2 - v3 <= 0.25 * max(v2, 1)
        out[sid] = (v2 - v3 if ok else None, s2 - s3 if s2 is not None and s3 is not None else None)
    return out


def _arrows(L: list, key: str, prev: dict, i: int):
    """delta = place among these channels the day before minus place now (None: no number the day before)."""
    have = sorted((x for x in L if (prev.get(x["sid"]) or (None, None))[i] is not None), key=lambda x: -prev[x["sid"]][i])
    pr = {x["sid"]: n + 1 for n, x in enumerate(have)}
    for n, x in enumerate(L):
        x["delta"] = (pr[x["sid"]] - (n + 1)) if x["sid"] in pr else None


def _chan_rows(sids: list) -> dict:
    if not sids:
        return {}
    with store.reading():
        return {r["sid"]: dict(r) for r in _db().execute(
            f"SELECT sid, platform, name, logo, url, game, COALESCE(NULLIF(ytcat,''), topic) topic, country, COALESCE(india,0) india FROM sc_channels WHERE sid IN ({','.join('?' * len(sids))})", sids)}


def home_lists(region: str = "global", game: str = "", n: int = 25, topic: str = "") -> dict:
    """Top channels by views gained in their last day (YouTube) and the most-viewed videos posted in the last 3 days,
    for a region and optionally one game or one YouTube category."""
    g = _latest_gains()
    ch = _chan_rows([s for s, (v, _) in g.items() if v])
    top = []
    for sid, (v, sg) in sorted(g.items(), key=lambda kv: -(kv[1][0] or 0)):
        c = ch.get(sid)
        if not c or not v or (region == "in" and not c["india"]) or (game and c["game"] != game) or (topic and c["topic"] != topic):
            continue
        top.append({**c, "views_day": v, "subs_day": sg})
        if len(top) >= n:
            break
    subs = []
    for sid, (v, sg) in sorted(g.items(), key=lambda kv: -(kv[1][1] or 0)):
        if not sg or sg <= 0:
            break
        c = ch.get(sid) or _chan_rows([sid]).get(sid)
        if not c or (region == "in" and not c["india"]) or (game and c["game"] != game) or (topic and c["topic"] != topic):
            continue
        subs.append({**c, "views_day": v, "subs_day": sg})
        if len(subs) >= n:
            break
    t0 = time.time() - 3 * 86400
    q = """SELECT v.vid, v.sid, v.title, v.ts, v.views, v.likes, v.comments, v.live, v.short, v.url, v.game, c.name, c.logo, c.platform
           FROM yt_videos v JOIN sc_channels c ON c.sid=v.sid WHERE v.ts >= ? AND v.approx=0"""
    a = [t0]
    if region == "in":
        q += " AND COALESCE(c.india,0)=1"
    if game:
        q += " AND v.game=?"
        a.append(game)
    if topic:
        ids = [k for k, v in YT_CATS.items() if v == topic]
        q += f" AND (v.cat IN ({','.join('?' * len(ids)) or 'NULL'}) OR (v.cat IS NULL AND COALESCE(NULLIF(c.ytcat,''), c.topic)=?))"
        a += ids + [topic]
    with store.reading():
        vids = [dict(r) for r in _db().execute(q + " ORDER BY v.views DESC LIMIT ?", (*a, n))]
        live_sids = [r[0] for r in _db().execute("SELECT sid FROM sc_channels WHERE COALESCE(NULLIF(ytcat,''), topic)=? AND last_live>?",
                                                  (topic, time.time() - 2 * 86400))] if topic else []
    try:
        pg = _prev_gains()
        _arrows(top, "views_day", pg, 0)
        _arrows(subs, "subs_day", pg, 1)
    except Exception as e:
        print(f"Home arrows: {str(e)[:80]}")
    return {"channels_today": top, "subs_today": subs, "trending": vids, "live_sids": live_sids}


def category_channels(game: str, region: str = "global", n: int = 25, topic: str = "") -> list:
    """Channels whose main game is this one, or in this YouTube category (streamers and uploaders), biggest first,
    with today's views gained."""
    with store.reading():
        rows = [dict(r) for r in _db().execute(
            """SELECT c.sid, c.platform, c.name, c.logo, c.url, c.game, COALESCE(c.india,0) india, s.subs, s.views
               FROM sc_channels c JOIN (SELECT s.sid, s.subs, s.views FROM sc_chstats s JOIN (SELECT sid, MAX(day) d FROM sc_chstats GROUP BY sid) m
               ON m.sid=s.sid AND m.d=s.day) s ON s.sid=c.sid WHERE """ + ("COALESCE(NULLIF(c.ytcat,''), c.topic)=?" if topic else "c.game=?") +
            (" AND COALESCE(c.india,0)=1" if region == "in" else "") + " ORDER BY COALESCE(s.subs,0) DESC LIMIT ?", (topic or game, n))]
    g = _latest_gains()
    for r in rows:
        r["views_day"] = (g.get(r["sid"]) or (None, None))[0]
    return rows


def _peak_ok(pk, hw, mins) -> bool:
    from tracker import scene
    return scene.peak_ok(pk, hw, mins)


def _days_of(sid: str) -> dict:
    """{day: [peak (rankings' rule), hours watched, minutes live]} for every day the channel was live."""
    with store.reading():
        rows = _db().execute("SELECT day, peak, hw, mins FROM sc_daily WHERE sid=?", (sid,)).fetchall()
    by = {}
    for day, pk, hw, mins in rows:
        z = by.setdefault(day, [0, 0.0, 0.0])
        if _peak_ok(pk, hw, mins):
            z[0] = max(z[0], pk)
        z[1] += hw or 0
        z[2] += mins or 0
    return by


def _agg(by: dict, n: int, back: int = 0) -> dict:
    """Live numbers over the rankings' window for n days (today and the n IST days before it; n=0: all days), or with
    back=1 the n whole days before that window: peak, average, hours watched, hours live, and the fair-comparison
    numbers per live day (a day with 10+ minutes live), so a daily streamer and a twice-a-month one compare fairly."""
    today = datetime.now(events.REPORT_TZ).date()
    d0, d1 = (today - timedelta(days=n) if n else date(2000, 1, 1)), today
    if back:
        d1 = today - timedelta(days=n + 1)
        d0 = d1 - timedelta(days=n - 1)
    a, b = d0.strftime("%Y-%m-%d"), d1.strftime("%Y-%m-%d")
    zs = [z for d, z in by.items() if a <= d <= b]
    hw, mins = sum(z[1] for z in zs), sum(z[2] for z in zs)
    live = [z for z in zs if z[2] >= 10]
    nd = len(live)
    pks = [z[0] for z in live if z[0]]
    return {"peak": max([z[0] for z in zs] or [0]), "hw": round(hw), "hours": round(mins / 60, 1),
            "avg": round(hw * 60 / mins) if mins else 0, "days": nd,
            "dpeak": round(sum(pks) / len(pks)) if pks else 0,                  # average of each live day's peak
            "dhw": round(hw / nd) if nd else 0, "dhours": round(mins / 60 / nd, 1) if nd else 0}


def _window(sid: str, n: int, back: int = 0) -> dict:
    return _agg(_days_of(sid), n, back)


def _gain(G: list, youtube: bool, n: int, back: int = 0):
    """Views (YouTube) or followers (Twitch / Kick) gained over n days ending `back` windows ago; None when the
    readings cover less than 3/4 of those days (a channel tracked only lately, or missed readings): a part-covered
    window would show growth that isn't there. A gain spanning missed days counts only its share inside the window."""
    today = datetime.now(events.REPORT_TZ).date()
    hi = today - timedelta(days=n * back)
    lo = hi - timedelta(days=n)
    tot, cover = 0.0, 0
    for g in G:
        v = g["views"] if youtube else g["subs"]
        if v is None:
            continue
        d = datetime.strptime(g["day"], "%Y-%m-%d").date()
        span = max(1, g.get("days") or 1)
        inside = (min(d, hi) - max(d - timedelta(days=span), lo)).days
        if inside > 0:
            tot += v * inside / span
            cover += inside
    return round(tot) if cover and cover >= .75 * n else None


PER = {"1d": "24h", "3d": "3d", "7d": "7d", "30d": "30d", "90d": "3m", "6m": "6m", "ytd": "ytd", "1y": "1y", "all": "all",
       "1w": "7d", "1m": "30d", "3m": "3m"}
UI_RANGES = ("1d", "3d", "7d", "30d", "90d", "6m", "1y", "all")
_RK = {}


def _ranks(sid: str) -> dict:
    """The channel's place in the rankings page for each range: by hours watched, on its platform, in its country,
    among channels streaming its game (gaming / esports), else in its category: {"7d": {"rank": 1, "where": "BGMI"}}.
    The same lists as ranks.top(), without the page's extras (country / game lists, world ranks), all ranges in one
    pass and kept 10 minutes per list."""
    from tracker import ranks, scene
    with ranks._lock:
        r = ranks._R["rows"].get(sid)
        at = ranks._R["at"]
    if not r:
        return {}
    game = r.get("game") or ""
    if game and scene.section_of(game) not in ("gaming", "esports"):
        game = ""
    cat = "" if game else (r.get("category") or "")
    plat, ctry = r["platform"], r.get("country") or ""
    key = (plat, ctry, cat, game, at)
    hit = _RK.get(key)
    if not hit or time.time() - hit[0] > 600:
        ms = ["live_" + PER[g] for g in UI_RANGES]
        cand = {m: [] for m in ms}
        if game:                                  # hours watched while streaming the game, as the rankings page counts
            gl = ranks.game_live(game)
            with ranks._lock:
                R = ranks._R["rows"]
                for s2, gv in gl.items():
                    x = R.get(s2)
                    if x and x["platform"] == plat and (not ctry or x["country"] == ctry) and ranks.plays(s2, game, gv, x):
                        for m in ms:
                            if gv.get(m):
                                cand[m].append((gv[m], s2, x.get("name")))
        else:
            with ranks._lock:
                for x in ranks._R["rows"].values():
                    if x["platform"] == plat and (not ctry or x["country"] == ctry) and (not cat or x["category"] == cat):
                        for m in ms:
                            if x.get(m):
                                cand[m].append((x[m], x["sid"], x.get("name")))
        bad = {}

        def ok(s2, nm):
            if s2 not in bad:
                bad[s2] = scene.name_blocked(nm) or scene.not_in_game(nm, game, s2)
            return not bad[s2]
        res = {}
        for m, L in cand.items():
            L.sort(key=lambda c: -c[0])
            res[m] = {s2: i + 1 for i, s2 in enumerate(s2 for v, s2, nm in L if ok(s2, nm))}
        hit = _RK[key] = (time.time(), res)
        for k in [k for k, v in list(_RK.items()) if time.time() - v[0] > 900]:
            _RK.pop(k, None)
    where = game or cat or r.get("country_name") or ""
    return {g: {"rank": hit[1]["live_" + PER[g]][sid], "where": where} for g in UI_RANGES if sid in hit[1]["live_" + PER[g]]}


def _rank(sid: str, rng: str):
    return _ranks(sid).get(rng)


def _head(sid: str):
    """Name, logo, platform, country of a channel: the cheap part of the channel page (no Super Chats, samples ...)."""
    from tracker import scene
    with store.reading():
        r = scene._db().execute("SELECT * FROM sc_channels WHERE sid=?", (sid,)).fetchone()
    if not r:
        return None
    r = dict(r)
    ct = scene.country_of(r.get("country")) if r.get("country") else None
    return {"name": r["name"], "platform": r["platform"], "url": r["url"], "logo": scene._logo({"sid": sid, "logo": r["logo"]}),
            "country": (ct or ("", 0, ""))[2] or ("India" if r.get("india") else ""), "first_seen": r.get("first_seen")}


def _posts(vids: list, t0: float, t1: float = None) -> dict:
    """Videos, Shorts and past streams published between t0 and t1: count, views, average, median, engagement, and
    the past streams alone (their count and average views)."""
    L = [v for v in vids if v["ts"] and t0 <= v["ts"] < (t1 or 9e9) and not (v["live"] and not v["views"])]   # not scheduled
    views = sorted(v["views"] or 0 for v in L)
    lk = [v for v in L if v["likes"] is not None]
    eng = (sum((v["likes"] or 0) + (v["comments"] or 0) for v in lk) / max(1, sum(v["views"] or 0 for v in lk))) if lk else None
    lv = [v["views"] or 0 for v in L if v["live"]]
    return {"count": len(L), "views": sum(views), "avg": round(sum(views) / len(L)) if L else None,
            "median": views[len(views) // 2] if views else None, "engagement": round(100 * eng, 2) if eng is not None else None,
            "per_week": round(len(L) / max(1, ((t1 or time.time()) - t0) / 604800), 1),
            "streams": len(lv), "savg": round(sum(lv) / len(lv)) if lv else None}


def _span(rng: str):
    """(days, t0) of a range: days 0 = all time."""
    days = RANGES.get(rng, 90)
    if days is None:                                            # year to date
        days = max(1, (datetime.now(events.REPORT_TZ).date() - date(datetime.now().year, 1, 1)).days + 1)
    return days, time.time() - (days or 3650) * 86400


def _block(sid: str):
    """Everything compare shows for one channel, for every range at once: its videos, readings and live days are
    read once and sliced per range, so switching range or adding a channel costs nothing extra."""
    from tracker import profiles
    T, tick = {}, [time.time()]

    def lap(k):                                                 # where the time goes, logged when slow
        T[k] = T.get(k, 0) + time.time() - tick[0]
        tick[0] = time.time()
    h = _head(sid)
    if not h:
        return None
    yt = h["platform"] == "youtube"
    lap("head")
    vids = channel_videos(sid, wait=False)
    loading = history_loading(sid)
    lap("videos")
    VS = views_series(sid, 760)
    G, snaps = VS["gains"], VS["snapshots"]
    last = snaps[-1] if snaps else {}
    if yt:
        stats = {"subs": last.get("subs"), "views": last.get("views"), "videos": last.get("videos")} if last else \
            channel_extra(sid).get("stats")                     # never read yet: fetches it once
    else:
        f = last.get("subs") if last.get("subs") is not None else profiles.followers(sid)[0]
        stats = {"subs": f} if f is not None else None
    lap("growth")
    by = _days_of(sid)
    lap("live")
    rk = _ranks(sid)
    lap("rank")
    R = {}
    for rng in UI_RANGES:
        days, t0 = _span(rng)
        c0 = t0 if days else min([v["ts"] for v in vids if v["ts"]] or [time.time()])   # all time: since its first video
        size = max(86400 / 4, (time.time() - t0) / 14)          # ~14 points whatever the range
        b = {}
        for v in vids:
            if v["ts"] and v["ts"] >= t0:
                z = b.setdefault(int((v["ts"] - t0) // size), [0, 0])
                z[0] += v["views"] or 0
                z[1] += 1
        prev = {}
        if days:                                                # the same range just before: for the arrows
            p0 = t0 - days * 86400
            fs = h["first_seen"]
            pl = _agg(by, days, 1) if fs and fs <= p0 + 86400 else {}       # live numbers only if tracked all along
            prev = {"growth": _gain(G, yt, days, 1), **{k: pl.get(k2) or None for k, k2 in (
                ("peak", "peak"), ("lavg", "avg"), ("hw", "hw"), ("hours", "hours"), ("days", "days"), ("dpeak", "dpeak"),
                ("dhw", "dhw"), ("dhours", "dhours"))}}
            if yt:                                              # YouTube's video list is complete; Twitch / Kick VODs expire
                pp = _posts(vids, p0, t0)
                prev.update({"count": pp["count"], "views": pp["views"], "avg": pp["avg"], "savg": pp["savg"]})
        R[rng] = {"growth": _gain(G, yt, days) if days else None, "posts": _posts(vids, c0), "live": _agg(by, days),
                  "prev": prev, "rank": rk.get(rng),
                  "series": [[int(t0 + (k + .5) * size), round(z[0] / z[1])] for k, z in sorted(b.items())]}
    lap("ranges")
    if sum(T.values()) > 2:
        print(f"Slow compare {sid}: " + ", ".join(f"{k} {v:.1f}s" for k, v in T.items()))
    return {"sid": sid, "name": h["name"], "logo": h["logo"], "platform": h["platform"], "url": h["url"], "country": h["country"],
            "stats": stats, "peak_all": _agg(by, 0)["peak"], "loading": loading, "R": R,
            "gains": [[g["day"], g["views"], g["subs"]] for g in G],                    # charts: per day
            "daily": sorted([d, round(z[1]), z[0]] for d, z in by.items() if z[2] >= 10),  # live days: hours watched, peak
            "took": {k: round(v, 2) for k, v in T.items()}}


_CB = {}                                                        # sid -> (time, block)


_CB_BUSY = set()


def _cb_refresh(s):
    try:
        _CB[s] = (time.time(), _block(s))
    except Exception as e:
        print(f"Compare {s}: {str(e)[:150]}")
    finally:
        _CB_BUSY.discard(s)


def blocks(sids: list) -> list:
    """Blocks of up to four channels, read in parallel. A block up to 30 minutes old is answered at once and read
    again in the background after 2 minutes (20 s while the video history loads); owner, 29 Nov: "compare channels
    takes a lot of time to load"."""
    from concurrent.futures import ThreadPoolExecutor
    now = time.time()
    for s in sids:                                            # old but usable: answer now, refresh behind
        hit = _CB.get(s)
        if hit and hit[1] and now - hit[0] < 1800 and now - hit[0] >= (20 if hit[1].get("loading") else 120) and s not in _CB_BUSY:
            _CB_BUSY.add(s)
            threading.Thread(target=_cb_refresh, args=(s,), daemon=True).start()
    todo = [s for s in sids if not (_CB.get(s) and (_CB[s][1] and now - _CB[s][0] < 1800 or now - _CB[s][0] < 120))]

    def one(s):
        try:
            return s, _block(s)
        except Exception as e:
            print(f"Compare {s}: {str(e)[:150]}")
            return s, None
    if todo:
        with ThreadPoolExecutor(max_workers=min(4, len(todo))) as ex:
            for s, b in ex.map(one, todo):
                _CB[s] = (time.time(), b)
    for s in [s for s, v in list(_CB.items()) if time.time() - v[0] > 3600]:
        _CB.pop(s, None)
    return [(_CB.get(s) or (0, None))[1] for s in sids]


def ranges_meta() -> dict:
    """Per range: days, since, and how many days the current numbers cover (today counts in part): live windows are
    today plus n whole days, growth runs from the reading n days ago to now (n - 1 whole days plus today's part)."""
    ist = datetime.now(events.REPORT_TZ)
    f = (ist.hour * 3600 + ist.minute * 60 + ist.second) / 86400
    out = {}
    for rng in UI_RANGES:
        days, t0 = _span(rng)
        out[rng] = {"days": days, "since": int(t0), "done": round(days + f, 3) if days else 0,
                    "done_g": round(days - 1 + f, 3) if days else 0}
    return out


def compare_all(sids: list) -> dict:
    """Every range for up to four channels; the page slices it per range (/api/compare?c=...&ranges=all)."""
    B = blocks(sids[:4])
    return {"ranges": ranges_meta(), "channels": [b for b in B if b], "missing": [s for s, b in zip(sids[:4], B) if not b]}


def compare(sids: list, rng: str = "90d") -> dict:
    """One range, the older answer's shape: lifetime counters, growth, posts and live numbers (with per-live-day
    averages), the same numbers for the range just before (arrows), the rank and charts."""
    rng = rng if rng in UI_RANGES else "90d"
    J = compare_all(sids)
    m = J["ranges"][rng]
    lo = (datetime.now(events.REPORT_TZ).date() - timedelta(days=m["days"] or 730)).strftime("%Y-%m-%d")
    out = []
    for b in J["channels"]:
        x = b["R"][rng]
        out.append({**{k: b[k] for k in ("sid", "name", "logo", "platform", "url", "country", "stats", "loading")},
                    **x, "live": {**x["live"], "peak_all": b["peak_all"]},
                    "views": [{"day": d, "views": v, "subs": s} for d, v, s in b["gains"] if d > lo]})
    return {"range": rng, **m, "channels": out, "missing": J["missing"]}
