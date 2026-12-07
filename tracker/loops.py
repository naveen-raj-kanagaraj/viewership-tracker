"""24/7 streams (owner, 8 Dec, option C).

clock: clocks, countdowns, trackers (DriftCore's 'Time in India now', Marvel's Doomsday clock, a stock tracker): never
       in creator rankings; still tracked, so platform / category / total hours stay complete.
loop:  reruns, playlists, looping songs (Lofi Girl, Bluey 24/7, Chanda Pop Songs' chant, Hanuman Chalisa loops):
       tagged '24/7 LOOP', hidden from creator rankings unless 'Show 24/7 streams' is on; still in every total.
Subathons, marathons and animal cams: not tagged.

Tags live in overrides.json ('loop', 'clock') and in the owner's edits on /admin/loops (kv 'stream_tags', which win).
suggestions(): channels that streamed 500+ hours in 30 days with the same title again and again (or one stream
running for days), not tagged or dismissed yet. Never applied by themselves: the owner reviews them."""
import html
import time
from collections import Counter

from tracker import overrides, store

E = html.escape
MIN_HOURS_LIVE = 500                      # hours streamed in 30 days (of 720)
_SUG = {"at": 0, "v": None}


def suggestions(limit: int = 100) -> list:
    if _SUG["v"] is not None and time.time() - _SUG["at"] < 600:
        return _SUG["v"][:limit]
    from tracker import ranks
    seen = set(overrides.stream_tags()) | set(overrides.admin_tags())
    with ranks._lock:
        rows = [r for r in (ranks._R.get("rows") or {}).values() if r.get("live_30d") and r.get("avg_30d")]
    cand = []
    for r in rows:
        hs = r["live_30d"] / r["avg_30d"]
        if hs >= MIN_HOURS_LIVE and r["sid"] not in seen and r.get("category") != "News & Politics":
            cand.append((r, hs))
    out = []
    with store.reading():
        c = store.conn()
        has_v = bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='yt_videos'").fetchone())
        for r, hs in cand:
            sid = r["sid"]
            titles = [t for (t,) in c.execute("SELECT title FROM yt_videos WHERE sid=? ORDER BY ts DESC LIMIT 12", (sid,))] \
                if has_v else []
            top_t, n = (Counter(titles).most_common(1) or [("", 0)])[0]
            long_s = c.execute("SELECT MAX(last_ts - first_ts) FROM sc_vstreams WHERE sid=?", (sid,)).fetchone()[0] or 0
            cur = (c.execute("SELECT title FROM sc_channels WHERE sid=?", (sid,)).fetchone() or ("",))[0] or ""
            why = []
            if n >= 3 or (titles and n / len(titles) >= .5 and n >= 2):
                why.append(f"same title {n} of the last {len(titles)} broadcasts")
            if long_s >= 3 * 86400:
                why.append(f"one stream running {long_s / 86400:.0f} days")
            if not why:
                continue
            out.append({"sid": sid, "name": r.get("name"), "platform": r.get("platform"), "category": r.get("category"),
                        "country": r.get("country_name") or "", "hours_live_30d": round(hs),
                        "hours_watched_30d": round(r["live_30d"]), "title": (top_t or cur)[:120], "why": "; ".join(why)})
    out.sort(key=lambda e: -e["hours_watched_30d"])
    _SUG.update(at=time.time(), v=out)
    return out[:limit]


def tag(sid: str, kind: str) -> bool:
    if kind not in ("loop", "clock", "none", "dismiss") or ":" not in sid or len(sid) > 120:
        return False
    overrides.set_stream_tag(sid, kind)
    _SUG["v"] = None
    return True


def admin_body(key: str = "") -> str:
    from tracker import ranks
    R = ranks._R.get("rows") or {}
    kf = f'<input type="hidden" name="key" value="{E(key)}">' if key else ""

    def btns(sid, kinds):
        lab = {"loop": "24/7 loop", "clock": "Clock / tracker", "none": "Not 24/7", "dismiss": "Not 24/7"}
        return "".join(f'<form method="post" action="/admin/loops/tag" style="display:inline">{kf}'
                       f'<input type="hidden" name="sid" value="{E(sid)}"><input type="hidden" name="kind" value="{k}">'
                       f'<button type="submit">{lab[k]}</button></form> ' for k in kinds)
    tagged = sorted(overrides.stream_tags().items(), key=lambda kv: -((R.get(kv[0]) or {}).get("live_30d") or 0))
    rows = "".join(f'<tr><td>{E((R.get(s) or {}).get("name") or s)}<div class="mut">{E(s)}</div></td><td>{"Clock / tracker" if k == "clock" else "24/7 loop"}'
                   f'<div class="mut">{"overrides.json" if src == "file" else "set here"}</div></td>'
                   f'<td>{round((R.get(s) or {}).get("live_30d") or 0):,} h</td>'
                   f'<td>{btns(s, [x for x in ("loop", "clock", "none") if x != k])}</td></tr>' for s, (k, src) in tagged)
    sug = suggestions()
    srows = "".join(f'<tr><td>{E(e["name"] or e["sid"])}<div class="mut">{E(e["sid"])} · {E(e["category"] or "")} {E(e["country"])}</div></td>'
                    f'<td>{E(e["title"])}<div class="mut">{E(e["why"])}</div></td><td>{e["hours_live_30d"]} h live<div class="mut">'
                    f'{e["hours_watched_30d"]:,} h watched</div></td><td>{btns(e["sid"], ("loop", "clock", "dismiss"))}</td></tr>' for e in sug)
    return (f'<div class="card"><h2>24/7 streams</h2><p class="mut">Clocks, countdowns and trackers are never in creator rankings. '
            f'24/7 loops (reruns, playlists, looping songs) are tagged and hidden from creator rankings unless "Show 24/7 streams" '
            f'is on. Both stay in platform, category and total hours. Changes reach the rankings within 30 minutes.</p>'
            f'<form method="post" action="/admin/loops/tag">{kf}<input name="sid" placeholder="yt:UC... / kick:name / twitch:name" '
            f'style="min-width:260px"> <select name="kind"><option value="loop">24/7 loop</option><option value="clock">Clock / tracker</option>'
            f'<option value="none">Not 24/7</option></select> <button type="submit">Set</button></form></div>'
            f'<div class="card"><h2>Tagged ({len(tagged)})</h2><table><tr><th>Channel</th><th>Tag</th><th>Watched, 30 days</th><th></th></tr>'
            f'{rows or "<tr><td colspan=4>None yet</td></tr>"}</table></div>'
            f'<div class="card"><h2>Suggested ({len(sug)})</h2><p class="mut">{MIN_HOURS_LIVE}+ hours live in 30 days with the same title '
            f'again and again, or one stream running for days. Not applied until you choose. News channels are left out.</p>'
            f'<table><tr><th>Channel</th><th>Title</th><th>30 days</th><th></th></tr>{srows or "<tr><td colspan=4>Nothing new</td></tr>"}</table></div>')
