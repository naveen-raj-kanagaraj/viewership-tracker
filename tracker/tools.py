"""Owner tools in the admin portal (owner, 14 Dec: "i feel like im wasting credits here ... build everything"; "i dont
want it to be accessible by everyone"). Every page and action is behind the admin check in web.py (admin Google
account or ADMIN_KEY); nothing here is public.

  /admin/tools            status in plain words + links
  /admin/tools/cards      share cards drawn in the browser (Predict & Win winners, event / tournament stats, top
                          channels, by day), post 1080x1350 or story 1080x1920, PNG download (no metadata)
  /admin/tools/reports    printable report (Save as PDF) and an .xlsx of an event or tournament
  /admin/tools/numbers    final numbers from outside sources: event peak by day + totals, tournament peak / hours
  /admin/tools/channel    why a channel is / isn't in the rankings and charts; mark real, block, Indian, category
  /admin/tools/events     event switches (ended, hidden), the hub strap, rankings recompute
  /admin/tools/access     who sees tracked event pages in full (tracker/access.py); granting emails them
"""
import html
import io
import json
import re
import time
from datetime import datetime, timedelta
from urllib.parse import unquote

from tracker import store, events

E = html.escape


# ---------------- data ----------------
def ev_list() -> list:
    out = []
    for k, ev in sorted(events.events().items(), key=lambda kv: -(kv[1].get("created") or 0)):
        p = events.PRESETS.get(k, {})
        out.append({"key": k, "name": ev.get("name") or k.upper(), "ended": bool(p.get("ended")), "hidden": bool(p.get("hidden")),
                    "active": bool(ev.get("active"))})
    return out


def tour_list(n: int = 60) -> list:
    from tracker import scene
    with store.reading():
        rows = scene._db().execute("SELECT tour, MAX(last_ts) FROM sc_tour WHERE region='global' GROUP BY tour "
                                   "ORDER BY 2 DESC LIMIT ?", (n,)).fetchall()
    names = [r[0] for r in rows if r[0] and not r[0].endswith(" tournaments")]
    for k in scene.tour_fixes():
        if k not in names:
            names.append(k)
    return [{"name": x, "slug": scene.slug(x)} for x in names]


def _num(v):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def ev_stats(key: str) -> dict:
    """An event in one shape (cards, reports, xlsx)."""
    import copy
    from tracker import eventpage
    c = eventpage._cache.get(key)
    d = c[1] if c else eventpage._disk_load(key)
    if not d:
        d = eventpage.live_data(key)
    d = eventpage.peak_fix(key, copy.deepcopy(d or {}))
    sm = d.get("summary") or {}
    ev = events.get(key) or {}

    def ch(x):
        return {"name": x.get("channel") or x.get("name") or "", "platform": x.get("platform") or "", "kind": x.get("kind") or "",
                "logo": x.get("logo") or "", "peak": _num(x.get("peak")) or 0, "hours": _num(x.get("hours")) or 0, "url": x.get("url") or ""}
    days = [{"day": r.get("day"), "peak": _num(r.get("peak")) or 0, "hours": _num(r.get("hours")), "avg": _num(r.get("avg"))}
            for r in sm.get("day_rows") or []]
    return {"kind": "event", "key": key, "name": ev.get("name") or d.get("name") or key.upper(),
            "peak": _num(sm.get("peak") or d.get("peak")) or 0, "peak_when": sm.get("peak_when") or d.get("peak_when") or "",
            "hours": _num(sm.get("hours")) or 0, "avg": _num(sm.get("avg") or d.get("avg")) or 0,
            "airtime_h": sm.get("airtime_h"), "days_n": sm.get("days") or len(days), "first": sm.get("first") or "",
            "last": sm.get("last") or "", "official": sm.get("official"), "watch": sm.get("watch"),
            "platforms": [{"name": p.get("name"), "peak": _num(p.get("peak")), "hours": _num(p.get("hours")), "pct": p.get("pct")}
                          for p in sm.get("platforms") or []],
            "days": days, "best_day": sm.get("best_day"),
            "top_peak": [ch(x) for x in (sm.get("top_peak") or [])[:10]],
            "top_hours": [ch(x) for x in (sm.get("top_hours") or [])[:10]],
            "officials": [ch(x) for x in (sm.get("officials") or [])[:10]],
            "channels": [ch(x) for x in (sm.get("channels") or [])[:300]], "languages": []}


def tour_stats(sl: str) -> dict:
    from tracker import scene
    name = scene.tour_name(sl) if re.fullmatch(r"[a-z0-9-]{1,80}", sl or "") else None
    if not name:
        return {}
    t = scene.tour_data(name, "global")
    chans = [{"name": x.get("name") or x.get("sid"), "platform": x.get("platform") or "", "kind": "", "logo": x.get("logo") or "",
              "peak": _num(x.get("peak")) or 0, "hours": _num(x.get("hw")) or 0, "url": x.get("url") or "",
              "language": x.get("language") or ""} for x in t.get("channels") or []]
    days = []
    for r in t.get("days") or []:
        try:
            lab = datetime.strptime(r["day"], "%Y-%m-%d").strftime("%a %d %b")
        except (ValueError, KeyError, TypeError):
            lab = r.get("day")
        days.append({"day": lab, "peak": _num(r.get("peak")) or 0, "hours": None, "avg": None})
    best = max(days, key=lambda r: r["peak"]) if days else None
    return {"kind": "tour", "key": sl, "name": name, "game": t.get("game") or "", "peak": _num(t.get("peak")) or 0,
            "peak_when": datetime.fromtimestamp(t["peak_at"], events.REPORT_TZ).strftime("%a %d %b") if t.get("peak_at") else "",
            "hours": _num(t.get("hw")) or 0, "avg": None, "airtime_h": None, "days_n": len(days),
            "first": t.get("start") or "", "last": t.get("end") or "", "official": None, "watch": None, "platforms": _plat_split(chans),
            "days": days, "best_day": best,
            "top_peak": sorted(chans, key=lambda x: -x["peak"])[:10], "top_hours": sorted(chans, key=lambda x: -x["hours"])[:10],
            "officials": [], "channels": chans,
            "languages": [{"lang": x.get("lang"), "hours": _num(x.get("hw"))} for x in t.get("languages") or []]}


def _plat_split(chans: list) -> list:
    by = {}
    for x in chans:
        b = by.setdefault(x["platform"] or "other", {"name": (x["platform"] or "other").title(), "peak": 0, "hours": 0})
        b["hours"] += x["hours"] or 0
        b["peak"] = max(b["peak"], x["peak"] or 0)
    tot = sum(b["hours"] for b in by.values()) or 1
    return sorted(({**b, "pct": round(100 * b["hours"] / tot, 1)} for b in by.values()), key=lambda b: -b["hours"])


GAMES = [("pmgc", "PMGC 2026 Grand Finals"), ("pmgc-gauntlet", "PMGC 2026 Gauntlet"), ("bmic", "BMIC 2026"), ("bmsd", "BMSD 2026")]


def winners(game: str) -> list:
    try:
        if game == "pmgc":
            from tracker import pmgcf
            return pmgcf.G.winners(10)
        if game == "pmgc-gauntlet":
            from tracker import pmgc
            return pmgc.winners(10)
        if game == "bmic":
            from tracker import crowd
            return [{**r, "right": r.get("correct", r.get("right"))} for r in crowd.winners(10)]
        if game == "bmsd":
            from tracker import predict
            snap = store.kv_get("pw_bmsd_crowd") or {}
            rows = (snap.get("winners") or [])[:10] or predict.bmsd_winners(10)
            return [{**r, "right": r.get("correct", r.get("right"))} for r in rows]
    except Exception as e:
        print(f"Tools winners {game}: {str(e)[:120]}")
    return []


def api(args) -> dict:
    k = args.get("kind")
    if k == "lists":
        return {"events": ev_list(), "tours": tour_list(), "games": [{"key": g, "name": n} for g, n in GAMES]}
    if k == "winners":
        g = args.get("game", "")
        return {"name": dict(GAMES).get(g, g), "rows": winners(g)}
    if k == "event":
        return ev_stats((args.get("key") or "")[:40])
    if k == "tour":
        return tour_stats((args.get("t") or "")[:80])
    return {}


def stats_for(args) -> dict:
    if args.get("ev"):
        return ev_stats(args["ev"][:40])
    if args.get("t"):
        return tour_stats(args["t"][:80])
    return {}


# ---------------- pages ----------------
def _sub_nav(on: str, key: str) -> str:
    q = f"?key={E(key)}" if key else ""
    items = [("home", "Status", "/admin/tools"), ("cards", "Share cards", "/admin/tools/cards"), ("reports", "Reports", "/admin/tools/reports"),
             ("numbers", "Final numbers", "/admin/tools/numbers"), ("channel", "Channel check", "/admin/tools/channel"),
             ("orgs", "Organisers", "/admin/tools/orgs"), ("events", "Events & strap", "/admin/tools/events"),
             ("access", "Access", "/admin/tools/access")]
    return ('<div style="display:flex;gap:6px;flex-wrap:wrap;margin:-6px 0 18px">'
            + "".join(f'<a class="btn{" l" if t == on else ""}" href="{u}{q}">{n}</a>' for t, n, u in items) + '</div>')


def _hidden_key(key: str) -> str:
    return f'<input type="hidden" name="key" value="{E(key)}">' if key else ""


def _msg(msg: str) -> str:
    return f'<div class="msg">{E(msg)}</div>' if msg else ""


def _fmt(n) -> str:
    return f"{n:,}" if isinstance(n, int) else ("-" if n is None else str(n))


def status_lines(h: dict) -> list:
    """(ok, text) in plain words from /api/health."""
    out = []
    up = h.get("up_min")
    out.append((True, f"Site running version {h.get('code')}, restarted {up} min ago." if up is not None else f"Site version {h.get('code')}."))
    sc = h.get("scan") or {}
    ago = sc.get("last_saved_min_ago")
    out.append((ago is not None and ago < 6, f"Live scan: last saved {ago} min ago, {_fmt(sc.get('live'))} streams live, took {sc.get('last_took_s')} s."
                + (" Overloaded." if sc.get("overloaded") else "")))
    rk = h.get("rankings") or {}
    out.append((not rk.get("error") and (rk.get("updated_min_ago") or 0) < 50,
                f"Rankings: updated {rk.get('updated_min_ago')} min ago ({_fmt(rk.get('rows'))} channels)" + (f". Error: {rk['error']}" if rk.get("error") else ".")))
    wal = h.get("wal_mb") or 0
    out.append((wal < 2500, f"Database: {_fmt(h.get('db_mb'))} MB, write-ahead log {_fmt(wal)} MB" + (" (large: pages may be slow until it is folded in)." if wal >= 2500 else ".")))
    df = h.get("disk_free_gb")
    out.append((df is None or df >= 8, f"Disk: {df} GB free ({h.get('disk_used_pct')}% used)."))
    mem = (h.get("memory_mb") or {})
    out.append(((mem.get("MemAvailable") or 99999) > 3000, f"Memory: {_fmt(mem.get('MemAvailable'))} MB free of {_fmt(mem.get('MemTotal'))} MB. Load {', '.join(str(round(x, 1)) for x in (h.get('load') or [])[:3])}."))
    dr = h.get("datarepo") or {}
    st = dr.get("state") or dr.get("status") or ""
    out.append(("waiting" not in str(st) and "error" not in str(st).lower(), f"Daily data backup to GitHub: {st or 'see health'}."))
    q = h.get("yt_quota") or {}
    if q.get("limit"):
        out.append((q.get("used", 0) < 0.9 * q["limit"], f"YouTube quota today: {_fmt(q.get('used'))} of {_fmt(q.get('limit'))}."))
    oa = h.get("on_air") or []
    out.append((True, "Events on air now: " + (", ".join(str(x.get("key") if isinstance(x, dict) else x) for x in oa) if oa else "none") + "."))
    dp = h.get("ranks_dropped") or {}
    if dp.get("india") is not None:
        out.append((True, f"Left out of rankings by the viewbot test: {_fmt(dp.get('india'))} Indian channels ({_fmt(dp.get('india_10k'))} with 10K+ peak). Check any in Channel check."))
    return out


def _tile(ok, title, big, small="") -> str:
    col = "#b6f23a" if ok else "#ff4d5e"
    return (f'<div class="c" style="border-color:{"#1d1d28" if ok else "#5a1f28"}"><div class="l"><span style="display:inline-block;width:9px;height:9px;'
            f'border-radius:50%;background:{col};margin-right:7px"></span>{E(title)}</div><b style="font-size:22px">{E(big)}</b><small>{E(small)}</small></div>')


def health_page(h: dict, key: str) -> str:
    """The health of the site in plain words, problems first (owner, 14 Dec)."""
    D = lambda k: h.get(k) if isinstance(h.get(k), dict) else {}
    sc, rk, mem, wl, q, dr = D("scan"), D("rankings"), D("memory_mb"), D("write_lock"), D("yt_quota"), D("datarepo")
    ago, wal, df = sc.get("last_saved_min_ago"), h.get("wal_mb") or 0, h.get("disk_free_gb")
    ld = (h.get("load") or [0])[0]
    st = str(dr.get("state") or dr.get("status") or "-")
    tiles = [
        (ago is not None and ago < 6, "Live numbers", f"updated {ago} min ago", f"{_fmt(sc.get('live'))} streams live · a full scan takes {sc.get('last_took_s')} s"),
        (not rk.get("error") and (rk.get("updated_min_ago") or 0) < 50, "Rankings", f"updated {rk.get('updated_min_ago')} min ago",
         rk.get("error") or f"{_fmt(rk.get('rows'))} channels ranked"),
        ((wl.get("held_s") or 0) < 30, "Database writes", "smooth" if (wl.get("held_s") or 0) < 30 else f"busy {round(wl.get('held_s') or 0)} s",
         "pages may load slowly while it is busy" if (wl.get("held_s") or 0) >= 30 else "no waiting"),
        (wal < 2500, "Database log", f"{_fmt(wal)} MB", "folded into the database every few minutes" if wal < 2500 else "large: pages slow until it is folded in"),
        (df is None or df >= 8, "Disk", f"{df} GB free", f"{h.get('disk_used_pct')}% used"),
        ((mem.get("MemAvailable") or 99999) > 3000, "Memory", f"{_fmt(mem.get('MemAvailable'))} MB free", f"of {_fmt(mem.get('MemTotal'))} MB"),
        (ld < 8, "Server load", f"{round(ld, 1)}", "fine under 8" if ld < 8 else "very busy"),
        (not q.get("limit") or q.get("used", 0) < .9 * q["limit"], "YouTube quota today", f"{_fmt(q.get('used'))} used", f"of {_fmt(q.get('limit'))} units"),
        ("waiting" not in st and "error" not in st.lower(), "GitHub data backup", st[:40], "daily, 1 AM to noon IST"),
        (True, "Site version", str(h.get("code")), f"restarted {h.get('up_min')} min ago"),
    ]
    tiles.sort(key=lambda t: t[0])
    oa = h.get("on_air") or []
    rec = "".join(f"<tr><td class=mut style='font-size:13px'>{E(str(x))}</td></tr>" for x in (h.get("recent") or [])[-10:][::-1])
    q_ = f"?key={E(key)}" if key else ""
    bad = sum(1 for t in tiles if not t[0])
    return ('<h1>Health</h1><p class="sub">' + ("Everything is fine." if not bad else f"{bad} thing(s) to look at, shown first.")
            + f' Updates every 20 s. <a href="/admin/health/raw{q_}" style="color:var(--lime)">Technical page</a></p>'
            + '<div class="k">' + "".join(_tile(*t) for t in tiles) + '</div>'
            + f'<div class="card"><h2>Events on air</h2>{E(", ".join(str(x.get("key") if isinstance(x, dict) else x) for x in oa)) if oa else "<span class=mut>None right now</span>"}</div>'
            + f'<div class="card"><h2>Latest warnings <a href="/admin/health/raw{q_}">all details</a></h2><table>{rec or "<tr><td class=mut>None</td></tr>"}</table></div>'
            + '<script>setTimeout(()=>location.reload(),20000)</script>')


def home_page(h: dict, key: str) -> str:
    lines = "".join(f'<tr><td style="width:28px">{"<span class=pill p-ok>OK</span>" if ok else "<span class=pill p-live>LOOK</span>"}</td><td>{E(t)}</td></tr>'
                    for ok, t in status_lines(h))
    rec = "".join(f"<tr><td class=mut>{E(str(x))}</td></tr>" for x in (h.get("recent") or [])[-12:][::-1])
    return (_sub_nav("home", key) + '<h1>Status</h1><p class="sub">The site in plain words. Refresh for the latest.</p>'
            f'<div class="card"><table>{lines}</table></div>'
            f'<div class="card"><h2>Latest warnings</h2><table>{rec or "<tr><td class=mut>None</td></tr>"}</table></div>')


# ---- cards ----
def cards_page(key: str) -> str:
    q = f"&key={E(key)}" if key else ""
    return _sub_nav("cards", key) + CARDS_HTML.replace("__Q__", q)


CARDS_HTML = r"""<h1>Share cards</h1><p class="sub">Pick what to show, edit the words if you like, then Download. PNG straight from your browser: no metadata.</p>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800&display=swap" rel="stylesheet">
<div class="card"><div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px">
<label>Card<br><select id="tpl"><option value="winners">Predict &amp; Win winners (top 10)</option><option value="stats">Event / tournament stats</option>
<option value="top">Top channels by peak</option><option value="tophours">Top channels by hours watched</option><option value="days">Peak by day</option></select></label>
<label>Source<br><select id="src"></select></label>
<label>Size<br><select id="size"><option value="post">Post 1080x1350</option><option value="story">Story 1080x1920</option></select></label>
<label>Top line<br><input id="kick" placeholder="auto"></label><label>Title<br><input id="title" placeholder="auto"></label>
<label>Under the title<br><input id="sub" placeholder="auto"></label></div>
<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><button class="btn l" id="dl">Download PNG</button><button class="btn" id="re">Redraw</button><span id="st" class="mut"></span></div></div>
<div class="card" style="text-align:center"><canvas id="cv" width="1080" height="1350" style="width:min(100%,432px);height:auto;border:1px solid #1d1d28"></canvas></div>
<style>select,input{background:#0b0b11;border:1px solid #1d1d28;color:#fff;border-radius:8px;padding:8px 10px;width:100%;font:inherit;margin-top:4px}label{font-size:12px;color:#8d8ca3;font-weight:700;letter-spacing:.04em}</style>
<script>
(()=>{
const Q='__Q__',LIME='#b8f53e',GOLD='#f5c542',SIL='#d9d9e3',BRZ='#ff9a4d',PUR='#a99cff',INK='#0e0d14',F='"Barlow Condensed"';
const $=id=>document.getElementById(id),cv=$('cv'),cx=cv.getContext('2d');let L=null,D=null,IMG={};
const fmt=n=>n==null?'-':Math.round(n).toLocaleString('en-US'),sh=n=>n==null?'-':n>=1e6?(n/1e6).toFixed(2).replace(/\.?0+$/,'')+'M':n>=1e3?(n/1e3).toFixed(1).replace(/\.0$/,'')+'K':String(Math.round(n));
async function j(u){const r=await fetch(u+Q,{credentials:'same-origin'});return r.json()}
function font(w,s){return `${w} ${s}px ${F}`}
function txt(t,x,y,w,s,c,max,al){cx.font=font(w,s);cx.fillStyle=c;cx.textAlign=al||'left';t=String(t??'');if(max){while(cx.measureText(t).width>max&&t.length>1)t=t.slice(0,-2)+'…'}cx.fillText(t,x,y);return cx.measureText(t).width}
function rr(x,y,w,h,r,stroke,fill,lw){cx.beginPath();cx.roundRect(x,y,w,h,r);if(fill){cx.fillStyle=fill;cx.fill()}if(stroke){cx.lineWidth=lw||3;cx.strokeStyle=stroke;cx.stroke()}}
function img(u){if(!u)return Promise.resolve(null);if(IMG[u])return IMG[u];return IMG[u]=new Promise(r=>{const i=new Image();i.onload=()=>r(i);i.onerror=()=>r(null);i.src='/imgp?u='+encodeURIComponent(u);setTimeout(()=>r(null),6000)})}
function frame(H,k,t1,t2,sub){const g1=cx.createRadialGradient(1080,0,0,1080,0,900);g1.addColorStop(0,'rgba(110,80,200,.45)');g1.addColorStop(1,'rgba(110,80,200,0)');
 cx.fillStyle=INK;cx.fillRect(0,0,1080,H);cx.fillStyle=g1;cx.fillRect(0,0,1080,H);const g2=cx.createRadialGradient(0,H,0,0,H,700);g2.addColorStop(0,'rgba(184,245,62,.16)');g2.addColorStop(1,'rgba(184,245,62,0)');cx.fillStyle=g2;cx.fillRect(0,0,1080,H);
 const top=H>1400?300:64;txt(k,64,top+30,700,30,LIME,950);let y=top+124;const lines=String(t1).split('\n');for(const l of lines){txt(l.toUpperCase(),64,y,800,88,'#f1f0f6',950);y+=82}
 if(t2){txt(t2.toUpperCase(),64,y,800,88,GOLD,950);y+=60}else y-=22;if(sub){txt(sub,64,y+8,600,30,'#b9b8c6',950);y+=40}
 cx.fillStyle=LIME;cx.fillRect(0,H-96,1080,96);txt('LIVE.LETSGROWESPORTS.COM',64,H-36,800,38,INK);txt('BY LETSGROWESPORTS',1016,H-38,700,26,INK,0,'right');return y+24}
function winners(H,y,rows){const pod=[[rows[1],SIL,0],[rows[0],GOLD,1],[rows[2],BRZ,2]];pod.forEach(([r,c,i])=>{if(!r)return;const x=64+i*318,top=i==1?y:y+30,h=i==1?250:220;
 rr(x,top,300,h,10,c,i==1?'rgba(245,197,66,.16)':'rgba(14,13,20,.8)');txt('#'+r.rank,x+20,top+(i==1?78:64),800,i==1?72:58,c);
 txt('@'+r.handle,x+20,top+(i==1?126:110),800,32,'#f1f0f6',262);txt(r.name||'',x+20,top+(i==1?160:144),500,24,'#a4a3b0',262);txt(fmt(r.pts),x+20,top+h-24,800,44,'#f1f0f6');
 cx.font=font(800,44);const w=cx.measureText(fmt(r.pts)).width;txt('PTS',x+28+w,top+h-26,600,22,'#a4a3b0')});
 y+=272;cx.fillStyle='#2c2b36';cx.fillRect(64,y,952,2);const rh=Math.min(68,(H-120-y)/7);
 rows.slice(3,10).forEach((r,i)=>{const yy=y+i*rh+rh/2+14;txt('#'+r.rank,64,yy,800,40,'#8d8ca3');const w=txt('@'+r.handle,152,yy,800,36,'#f1f0f6',520);
 txt(r.name||'',162+w,yy,500,24,'#8d8ca3',Math.max(0,560-w));txt((r.right??'')+' RIGHT',880,yy-2,600,22,'#8d8ca3',0,'right');txt(fmt(r.pts),1016,yy,800,42,LIME,0,'right');cx.fillStyle='#2c2b36';cx.fillRect(64,y+(i+1)*rh,952,2)})}
function bars(H,y,days,h){days=days.slice(-14);if(!days.length)return y;const max=Math.max(...days.map(d=>d.peak))||1,w=952/days.length;
 days.forEach((d,i)=>{const bh=Math.max(4,(h-70)*d.peak/max),x=64+i*w;cx.fillStyle=d.peak==max?LIME:PUR;cx.fillRect(x+6,y+h-40-bh,w-12,bh);
 txt(sh(d.peak),x+w/2,y+h-48-bh,700,days.length>10?20:26,d.peak==max?LIME:'#f1f0f6',0,'center');txt(String(d.day||'').replace(/^\w+ /,''),x+w/2,y+h-8,600,days.length>10?18:22,'#a4a3b0',0,'center')});return y+h}
function stats(H,y,d){const big=[['PEAK VIEWERS',fmt(d.peak),d.peak_when||'',LIME],['HOURS WATCHED',sh(d.hours),'',PUR],['AVERAGE VIEWERS',d.avg?sh(d.avg):'-','',SIL]];
 big.forEach(([l,v,s,c],i)=>{rr(64,y+i*118,952,104,8,null,c);txt(l,96,y+i*118+64,800,34,INK);txt(v,984,y+i*118+74,800,64,INK,0,'right');if(s)txt(s,560,y+i*118+64,600,26,INK,0,'center')});y+=118*3+10;
 const tiles=[['DAYS',d.days_n||'-'],['AIRTIME',d.airtime_h?Math.round(d.airtime_h)+' H':'-'],['BEST DAY',d.best_day?d.best_day.day||'-':'-']];
 tiles.forEach(([l,v],i)=>{rr(64+i*322,y,306,104,8,'#2c2b36','rgba(255,255,255,.03)',2);txt(l,84+i*322,y+38,600,22,'#a4a3b0');txt(v,84+i*322,y+84,800,40,'#f1f0f6',266)});y+=130;
 if(d.official&&d.watch&&(d.official.pct||d.watch.pct)){const o=d.official.pct||0;txt('OFFICIAL vs WATCH PARTIES · HOURS',64,y+20,700,24,'#a4a3b0');
  rr(64,y+34,952,30,6,null,'#24232d');rr(64,y+34,952*o/100,30,6,null,'#ff8a3d');txt(`Official ${Math.round(o)}%`,64,y+96,700,28,'#ff8a3d');txt(`Watch parties ${Math.round(100-o)}%`,1016,y+96,700,28,LIME,0,'right');y+=120}
 return bars(H,y,d.days||[],Math.min(330,H-120-y))}
async function topList(H,y,rows,by){rows=rows.slice(0,10);const max=Math.max(...rows.map(r=>r[by]))||1,rh=Math.min(92,(H-130-y)/Math.max(rows.length,1));const ims=await Promise.all(rows.map(r=>img(r.logo)));
 rows.forEach((r,i)=>{const yy=y+i*rh;txt(i+1,64,yy+rh/2+14,800,38,i?'#8d8ca3':GOLD);const im=ims[i];if(im){cx.save();cx.beginPath();cx.arc(150,yy+rh/2,28,0,7);cx.clip();cx.drawImage(im,122,yy+rh/2-28,56,56);cx.restore()}else{cx.fillStyle='#2c2b36';cx.beginPath();cx.arc(150,yy+rh/2,28,0,7);cx.fill()}
 txt(r.name,196,yy+rh/2-4,800,34,'#f1f0f6',560);txt([r.kind,r.platform].filter(Boolean).join(' · ').toUpperCase(),196,yy+rh/2+24,600,20,'#8d8ca3',560);
 rr(196,yy+rh-14,560*r[by]/max,8,4,null,i?PUR:LIME);txt(by=='peak'?fmt(r.peak):sh(r.hours),1016,yy+rh/2+14,800,44,i?'#f1f0f6':LIME,0,'right')})}
async function draw(){const tpl=$('tpl').value,H=$('size').value=='story'?1920:1350;cv.height=H;const s=$('src').value;if(!s){return}$('st').textContent='Loading…';
 await Promise.all(['500','600','700','800'].map(w=>document.fonts.load(`${w} 40px ${F}`)));
 const [kind,id]=s.split(':');if(kind=='g'){D=await j('/admin/tools/api?kind=winners&game='+encodeURIComponent(id))}else if(kind=='e'){D=await j('/admin/tools/api?kind=event&key='+encodeURIComponent(id))}else{D=await j('/admin/tools/api?kind=tour&t='+encodeURIComponent(id))}
 const nm=D.name||'',auto={winners:['// PREDICT & WIN · FINAL RESULTS',nm,'TOP 10','Congratulations to the winners'],stats:['// TOURNAMENT VIEWERSHIP',nm,'',[D.first,D.last].filter(Boolean).join(' - ')],
 top:['// TOP CHANNELS BY PEAK VIEWERS',nm,'',''],tophours:['// TOP CHANNELS BY HOURS WATCHED',nm,'',''],days:['// PEAK VIEWERS BY DAY',nm,'',`Peak ${fmt(D.peak)}${D.peak_when?' · '+D.peak_when:''}`]}[tpl];
 const t0=$('title').value||auto[1];let t1=t0;if(t0.length>16&&!t0.includes('\n')){const sp=[...t0].map((c,i)=>c==' '?i:-1).filter(i=>i>0);if(sp.length){const m=sp.reduce((a,b)=>Math.abs(b-t0.length/2)<Math.abs(a-t0.length/2)?b:a);t1=t0.slice(0,m)+'\n'+t0.slice(m+1)}}let y=frame(H,$('kick').value||auto[0],t1,auto[2],$('sub').value||auto[3]);
 if(tpl=='winners'){if(kind!='g'){$('st').textContent='Pick a Predict & Win game as the source.';return}winners(H,y+10,D.rows||[])}
 else if(kind=='g'){$('st').textContent='Pick an event or tournament as the source.';return}
 else if(tpl=='stats')stats(H,y+6,D);else if(tpl=='days')bars(H,y+20,D.days||[],H-140-y);else await topList(H,y+10,tpl=='top'?D.top_peak||[]:D.top_hours||[],tpl=='top'?'peak':'hours');$('st').textContent=''}
function fill(){const t=$('tpl').value,o=[];if(t=='winners')L.games.forEach(g=>o.push(`<option value="g:${g.key}">${g.name}</option>`));else{L.events.forEach(e=>o.push(`<option value="e:${e.key}">Event: ${e.name}</option>`));L.tours.forEach(e=>o.push(`<option value="t:${e.slug}">Tournament: ${e.name}</option>`))}$('src').innerHTML=o.join('')}
$('tpl').onchange=()=>{fill();draw()};['src','size'].forEach(i=>$(i).onchange=draw);$('re').onclick=draw;
$('dl').onclick=()=>cv.toBlob(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=(($('src').selectedOptions[0]||{}).text||'card').replace(/^\w+: /,'').replace(/[^\w]+/g,'_')+'_'+$('tpl').value+'.png';a.click()},'image/png');
(async()=>{L=await j('/admin/tools/api?kind=lists');fill();draw()})();
})();
</script>"""


# ---- reports ----
def reports_page(key: str) -> str:
    ev = "".join(f'<option value="ev={E(e["key"])}">Event: {E(e["name"])}</option>' for e in ev_list())
    tr = "".join(f'<option value="t={E(t["slug"])}">Tournament: {E(t["name"])}</option>' for t in tour_list())
    k = f"&key={E(key)}" if key else ""
    return (_sub_nav("reports", key) + '<h1>Reports</h1><p class="sub">An organiser-ready report (opens in a new tab: press Save as PDF) '
            'and every number as an Excel file.</p><div class="card"><label class="mut">Event or tournament<br>'
            f'<select id="rs" style="background:#0b0b11;border:1px solid #1d1d28;color:#fff;border-radius:8px;padding:8px 10px;min-width:320px;max-width:100%">{ev}{tr}</select></label>'
            '<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><a class="btn l" id="pdf" target="_blank">Open report (Save as PDF)</a>'
            '<a class="btn" id="xl">Download Excel</a></div></div>'
            f'<script>const s=document.getElementById("rs"),f=()=>{{document.getElementById("pdf").href="/admin/tools/report?"+s.value+"{k}";'
            f'document.getElementById("xl").href="/admin/tools/data.xlsx?"+s.value+"{k}"}};s.onchange=f;f()</script>')


def report_html(d: dict) -> str:
    if not d:
        return "<p>Not found</p>"
    e = E
    days = d.get("days") or []
    mx = max([x["peak"] for x in days] or [1]) or 1
    bw = 940 / max(len(days), 1)
    svg = "".join(
        f'<rect x="{20 + i * bw + 3:.1f}" y="{360 - 300 * x["peak"] / mx:.1f}" width="{max(bw - 6, 2):.1f}" height="{300 * x["peak"] / mx:.1f}" fill="{"#b8f53e" if x["peak"] == mx else "#a99cff"}"/>'
        + (f'<text x="{20 + i * bw + bw / 2:.1f}" y="{352 - 300 * x["peak"] / mx:.1f}" text-anchor="middle" font-size="{14 if len(days) > 14 else 18}" fill="#f1f0f6">{_short(x["peak"])}</text>' if len(days) <= 24 else "")
        + f'<text x="{20 + i * bw + bw / 2:.1f}" y="384" text-anchor="middle" font-size="{12 if len(days) > 14 else 15}" fill="#a4a3b0">{e(str(x["day"] or "")[4:])}</text>'
        for i, x in enumerate(days))

    def tbl(rows, by):
        return "".join(f'<tr><td>{i + 1}</td><td><b>{e(r["name"])}</b><br><small>{e(" · ".join(x for x in (r.get("kind"), r.get("platform"), r.get("language")) if x))}</small></td>'
                       f'<td class="n">{_fmt(r["peak"])}</td><td class="n">{_fmt(r["hours"])}</td></tr>' for i, r in enumerate(rows))
    split = ""
    if d.get("official") and d.get("watch"):
        o, w = d["official"], d["watch"]
        split = (f'<div class="sp"><i style="width:{o.get("pct") or 0}%"></i></div><div class="spl"><span>Official {o.get("pct")}% · peak {_fmt(_num(o.get("peak")))} · {_fmt(_num(o.get("hours")))} h · {o.get("channels")} channels</span>'
                 f'<span>Watch parties {w.get("pct")}% · peak {_fmt(_num(w.get("peak")))} · {_fmt(_num(w.get("hours")))} h · {w.get("channels")} channels</span></div>')
    plat = "".join(f'<tr><td>{e(p["name"] or "")}</td><td class="n">{_fmt(p["peak"])}</td><td class="n">{_fmt(p["hours"])}</td><td class="n">{p.get("pct")}%</td></tr>' for p in d.get("platforms") or [])
    drows = "".join(f'<tr><td>{e(str(x["day"]))}</td><td class="n">{_fmt(x["peak"])}</td><td class="n">{_fmt(x.get("hours"))}</td><td class="n">{_fmt(x.get("avg"))}</td></tr>' for x in days)
    langs = "".join(f'<tr><td>{e(x["lang"] or "")}</td><td class="n">{_fmt(x["hours"])}</td></tr>' for x in (d.get("languages") or [])[:12])
    third = (f'<h2>Official channels</h2><table><tr><th>#</th><th>Channel</th><th class="n">Peak</th><th class="n">Hours</th></tr>{tbl(d["officials"], "peak")}</table>' if d.get("officials") else
             f'<h2>Languages · hours watched</h2><table><tr><th>Language</th><th class="n">Hours</th></tr>{langs}</table>' if langs else "")
    when = " - ".join(x for x in (d.get("first"), d.get("last")) if x)
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{e(d["name"])} viewership report</title><meta name="robots" content="noindex">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800&family=Barlow:wght@400;600&display=swap" rel="stylesheet">
<style>@page{{size:1080px 1350px;margin:0}}*{{box-sizing:border-box;margin:0;padding:0}}body{{background:#1a1a22;font:16px Barlow,sans-serif;color:#f1f0f6;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.pg{{width:1080px;height:1350px;margin:20px auto;position:relative;overflow:hidden;padding:64px;background:radial-gradient(900px 600px at 100% 0,rgba(110,80,200,.4),transparent 70%),#0e0d14;page-break-after:always}}
.k{{font:700 26px "Barlow Condensed";letter-spacing:.14em;color:#b8f53e}}h1{{font:800 84px/0.95 "Barlow Condensed";text-transform:uppercase;margin-top:10px}}h2{{font:800 34px "Barlow Condensed";text-transform:uppercase;margin:28px 0 12px}}
.sub{{font:600 26px "Barlow Condensed";color:#b9b8c6;margin-top:10px}}.bg{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:34px}}.b{{border-radius:8px;padding:20px 22px;color:#0e0d14}}
.b span{{font:800 24px "Barlow Condensed";letter-spacing:.06em}}.b b{{display:block;font:800 60px "Barlow Condensed"}}.b small{{font:600 20px "Barlow Condensed"}}
.tl{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:14px}}.t{{border:2px solid #2c2b36;border-radius:8px;padding:14px 20px}}.t span{{font:600 18px "Barlow Condensed";color:#a4a3b0;letter-spacing:.08em}}.t b{{display:block;font:800 36px "Barlow Condensed"}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:7px 8px;border-bottom:1px solid #2c2b36;text-align:left;font-size:17px}}th{{font:700 15px "Barlow Condensed";letter-spacing:.08em;color:#a4a3b0;text-transform:uppercase}}.n{{text-align:right}}small{{color:#8d8ca3}}
.sp{{height:28px;background:#b8f53e;border-radius:6px;overflow:hidden;margin-top:10px}}.sp i{{display:block;height:100%;background:#ff8a3d}}.spl{{display:flex;justify-content:space-between;font:600 20px "Barlow Condensed";margin-top:8px;gap:20px}}
.ft{{position:absolute;left:0;right:0;bottom:0;height:80px;background:#b8f53e;color:#0e0d14;display:flex;align-items:center;justify-content:space-between;padding:0 64px;font:800 30px "Barlow Condensed";letter-spacing:.06em}}
.ft span{{font:700 20px "Barlow Condensed";letter-spacing:.1em}}.cols{{display:grid;grid-template-columns:1fr 1fr;gap:30px}}
.pb{{position:fixed;top:14px;right:14px;z-index:9}}.pb button{{background:#b8f53e;border:0;padding:12px 18px;font:800 20px "Barlow Condensed";cursor:pointer;border-radius:8px}}@media print{{.pb{{display:none}}body{{background:#0e0d14}}.pg{{margin:0}}}}</style></head><body>
<div class="pb"><button onclick="print()">SAVE AS PDF</button></div>
<div class="pg"><div class="k">// VIEWERSHIP REPORT</div><h1>{e(d["name"])}</h1><div class="sub">{e(when)}{" · " + e(d.get("game") or "") if d.get("game") else ""}</div>
<div class="bg"><div class="b" style="background:#b8f53e"><span>PEAK VIEWERS</span><b>{_fmt(d["peak"])}</b><small>{e(d.get("peak_when") or "")}</small></div>
<div class="b" style="background:#a99cff"><span>HOURS WATCHED</span><b>{_short(d["hours"])}</b><small>{_fmt(d["hours"])} hours</small></div>
<div class="b" style="background:#4cc3e6"><span>AVERAGE VIEWERS</span><b>{_short(d["avg"]) if d.get("avg") else "-"}</b><small>{"across " + str(round(d["airtime_h"])) + " h of broadcast" if d.get("airtime_h") else ""}</small></div></div>
<div class="tl"><div class="t"><span>DAYS</span><b>{d.get("days_n") or "-"}</b></div><div class="t"><span>BEST DAY</span><b>{e(str((d.get("best_day") or {}).get("day") or "-"))}</b></div><div class="t"><span>CHANNELS</span><b>{_fmt(len(d.get("channels") or []))}{"+" if len(d.get("channels") or []) >= 200 else ""}</b></div></div>
{"<h2>Official vs watch parties</h2>" + split if split else ""}<h2>Peak viewers by day</h2><svg viewBox="0 0 980 390" width="952" font-family="Barlow Condensed" font-weight="700">{svg}</svg>
<div class="ft">LIVE.LETSGROWESPORTS.COM<span>BY LETSGROWESPORTS</span></div></div>
<div class="pg"><div class="k">// BY DAY AND PLATFORM</div><h2 style="margin-top:14px">Every day</h2><table><tr><th>Day</th><th class="n">Peak</th><th class="n">Hours watched</th><th class="n">Average</th></tr>{drows}</table>
<h2>Platforms</h2><table><tr><th>Platform</th><th class="n">Peak</th><th class="n">Hours</th><th class="n">Share</th></tr>{plat}</table>
<div class="ft">LIVE.LETSGROWESPORTS.COM<span>BY LETSGROWESPORTS</span></div></div>
<div class="pg"><div class="k">// CHANNELS</div><h2 style="margin-top:14px">Top 10 by peak viewers</h2><table><tr><th>#</th><th>Channel</th><th class="n">Peak</th><th class="n">Hours</th></tr>{tbl(d["top_peak"], "peak")}</table>
<h2>Top 10 by hours watched</h2><table><tr><th>#</th><th>Channel</th><th class="n">Peak</th><th class="n">Hours</th></tr>{tbl(d["top_hours"], "hours")}</table>
<div class="ft">LIVE.LETSGROWESPORTS.COM<span>BY LETSGROWESPORTS</span></div></div>
{f'<div class="pg"><div class="k">// MORE</div>{third}<div class="ft">LIVE.LETSGROWESPORTS.COM<span>BY LETSGROWESPORTS</span></div></div>' if third else ""}
</body></html>"""


def _short(n):
    if n is None:
        return "-"
    return f"{n / 1e6:.2f}M".replace(".00M", "M") if n >= 1e6 else f"{n / 1e3:.1f}K".replace(".0K", "K") if n >= 1e3 else str(n)


def xlsx_bytes(d: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    rows = [("Name", d.get("name")), ("From", d.get("first")), ("To", d.get("last")), ("Peak viewers", d.get("peak")),
            ("Peak day", d.get("peak_when")), ("Hours watched", d.get("hours")), ("Average viewers", d.get("avg")),
            ("Airtime (h)", d.get("airtime_h")), ("Days", d.get("days_n"))]
    for k in ("official", "watch"):
        x = d.get(k) or {}
        if x:
            rows += [(f"{k.title()} peak", _num(x.get("peak"))), (f"{k.title()} hours", _num(x.get("hours"))),
                     (f"{k.title()} share %", x.get("pct")), (f"{k.title()} channels", x.get("channels"))]
    rows.append(("Source", "live.letsgrowesports.com"))
    for r in rows:
        ws.append(list(r))

    def sheet(title, head, data):
        s = wb.create_sheet(title)
        s.append(head)
        for c in s[1]:
            c.font = Font(bold=True)
        for r in data:
            s.append(r)
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width = max(12, min(48, max(len(str(c.value or "")) for c in col) + 2))
    sheet("By day", ["Day", "Peak", "Hours watched", "Average"], [[x["day"], x["peak"], x.get("hours"), x.get("avg")] for x in d.get("days") or []])
    sheet("Platforms", ["Platform", "Peak", "Hours", "Share %"], [[p["name"], p["peak"], p["hours"], p.get("pct")] for p in d.get("platforms") or []])
    ch = lambda L: [[i + 1, r["name"], r.get("kind"), r.get("platform"), r.get("language", ""), r["peak"], r["hours"], r.get("url")] for i, r in enumerate(L)]
    hd = ["#", "Channel", "Type", "Platform", "Language", "Peak", "Hours watched", "Link"]
    sheet("Top by peak", hd, ch(d.get("top_peak") or []))
    sheet("Top by hours", hd, ch(d.get("top_hours") or []))
    if d.get("officials"):
        sheet("Official channels", hd, ch(d["officials"]))
    sheet("All channels", hd, ch(d.get("channels") or []))
    if d.get("languages"):
        sheet("Languages", ["Language", "Hours watched"], [[x["lang"], x["hours"]] for x in d["languages"]])
    wb.properties.creator = "letsgrowesports"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ---- final numbers ----
def numbers_page(key: str, msg: str = "") -> str:
    hk = _hidden_key(key)
    evs = ev_list()
    blocks = []
    for e in evs:
        p = events.PRESETS.get(e["key"], {})
        fx = p.get("peak_fix")
        fx = [fx] if isinstance(fx, dict) else (fx or [])
        lines = "\n".join(f'{f["date"]} {f["peak"]}' for f in fx)
        tf = p.get("totals_fix") or {}
        blocks.append(f'''<div class="card"><h2>{E(e["name"])} <span class="mut" style="font-weight:400">event {E(e["key"])}</span></h2>
<form method="post" action="/admin/tools/act">{hk}<input type="hidden" name="action" value="ev_numbers"><input type="hidden" name="ev" value="{E(e["key"])}">
<div class="grid"><label class="mut">Peak by day, one per line: YYYY-MM-DD peak<br><textarea name="peaks" rows="4" style="{_IN}width:100%">{E(lines)}</textarea></label>
<div><label class="mut">Total hours watched<br><input name="hours" value="{E(str(tf.get("hours") or ""))}" style="{_IN}"></label><br>
<label class="mut">Airtime (hours)<br><input name="airtime" value="{E(str(tf.get("airtime_h") or ""))}" style="{_IN}"></label></div></div>
<p class="mut" style="margin:8px 0">Only raises numbers: where the site measured more, the site's number stays. Empty boxes = no correction. Average = hours / airtime.</p>
<button class="btn l">Save</button> <button class="btn bad" name="clear" value="1">Back to the code's numbers</button></form></div>''')
    tfx = __import__("tracker.scene", fromlist=["x"]).tour_fixes()
    opts = "".join(f'<option value="{E(t["name"])}">{E(t["name"])}</option>' for t in tour_list())
    cur = "".join(f'<tr><td>{E(n)}</td><td class="n">{_fmt(v.get("peak"))}</td><td class="n">{_fmt(v.get("hw"))}</td><td class="mut">{E(", ".join(f"{d} {p:,}" for d, p in sorted((v.get("days") or {}).items())))}</td></tr>'
                  for n, v in tfx.items())
    tour = f'''<div class="card"><h2>Tournament (Liquipedia name)</h2><table><tr><th>Tournament</th><th class="n">Peak</th><th class="n">Hours</th><th>Day peaks</th></tr>{cur or "<tr><td class=mut colspan=4>None</td></tr>"}</table>
<form method="post" action="/admin/tools/act" style="margin-top:12px">{hk}<input type="hidden" name="action" value="tour_numbers">
<div class="grid"><div><label class="mut">Tournament<br><input name="name" list="tl" style="{_IN}width:100%" placeholder="PGL Major Singapore 2026"></label><datalist id="tl">{opts}</datalist><br>
<label class="mut">Peak viewers<br><input name="peak" style="{_IN}"></label><br><label class="mut">Hours watched<br><input name="hw" style="{_IN}"></label></div>
<label class="mut">Peak by day, one per line: YYYY-MM-DD peak<br><textarea name="peaks" rows="5" style="{_IN}width:100%"></textarea></label></div>
<p class="mut" style="margin:8px 0">Shown on the tournament page and the tournaments table (worldwide). Only raises numbers.</p>
<button class="btn l">Save</button> <button class="btn bad" name="clear" value="1">Remove my numbers for this tournament</button></form></div>'''
    return (_sub_nav("numbers", key) + '<h1>Final numbers</h1><p class="sub">Put in the final numbers from an official or outside source. '
            'They show on the site within a minute, with no source named.</p>' + _msg(msg) + tour + "".join(blocks))


_IN = "background:#0b0b11;border:1px solid #1d1d28;color:#fff;border-radius:8px;padding:8px 10px;font:inherit;margin-top:4px;"


def _parse_peaks(text: str) -> list:
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*(\d{4}-\d{2}-\d{2})\s*[,;:= \t]\s*([\d,\.]+)\s*$", line)
        if m:
            v = _num(m.group(2).replace(",", ""))
            if v and v > 0:
                out.append({"peak": v, "date": m.group(1)})
    return out


def act_numbers(f) -> str:
    from tracker import eventpage
    if f.get("action") == "ev_numbers":
        k = (f.get("ev") or "")[:40]
        if not events.get(k):
            return "No such event."
        if f.get("clear"):
            events.admin_save(k, peak_fix=None, totals_fix=None)
            msg = "Back to the code's numbers."
        else:
            pk = _parse_peaks(f.get("peaks", ""))
            h, a = _num((f.get("hours") or "").replace(",", "")), (f.get("airtime") or "").strip()
            try:
                a = float(a) if a else None
            except ValueError:
                a = None
            events.admin_save(k, peak_fix=pk or None, totals_fix={"hours": h, "airtime_h": a, "abs": True} if h else None)
            msg = f"Saved: {len(pk)} day peak(s)" + (f", {h:,} hours" if h else "") + (f", {a} h airtime" if a else "") + "."
        eventpage._cache.pop(k, None)
        return msg
    if f.get("action") == "tour_numbers":
        name = (f.get("name") or "").strip()[:120]
        if not name:
            return "Type the tournament's name."
        a = store.kv_get("admin_tour_fix") or {}
        if f.get("clear"):
            a.pop(name, None)
            msg = f"Removed my numbers for {name}."
        else:
            x = a.get(name) or {}
            pk, hw = _num((f.get("peak") or "").replace(",", "")), _num((f.get("hw") or "").replace(",", ""))
            if pk:
                x["peak"] = pk
            if hw:
                x["hw"] = hw
            days = {d["date"]: d["peak"] for d in _parse_peaks(f.get("peaks", ""))}
            if days:
                x["days"] = {**(x.get("days") or {}), **days}
            a[name] = x
            msg = f"Saved for {name}."
        store.kv_set("admin_tour_fix", a)
        from tracker import scene
        scene._TFX["at"] = 0
        return msg
    return "Nothing done."


# ---- channel check ----
def resolve(q: str):
    """(sid, choices) from a site / platform link, sid, @handle or name."""
    from tracker import scene
    q = unquote((q or "").strip())[:200]
    if not q:
        return None, []
    m = re.search(r"/ch/((?:yt|kick|twitch|tiktok):[A-Za-z0-9_.@-]+)", q) or re.fullmatch(r"((?:yt|kick|twitch|tiktok):[A-Za-z0-9_.-]+)", q)
    if m:
        s = m.group(1)
        return (s if s.startswith("yt:") else s.lower()), []
    m = re.search(r"youtube\.com/channel/(UC[A-Za-z0-9_-]{22})", q) or re.fullmatch(r"(UC[A-Za-z0-9_-]{22})", q)
    if m:
        return "yt:" + m.group(1), []
    for rx, p in ((r"kick\.com/([A-Za-z0-9_-]+)", "kick:"), (r"twitch\.tv/([A-Za-z0-9_]+)", "twitch:"), (r"tiktok\.com/@([A-Za-z0-9_.]+)", "tiktok:")):
        m = re.search(rx, q)
        if m:
            return p + m.group(1).lower(), []
    m = re.search(r"youtube\.com/(@[A-Za-z0-9_.-]+)", q) or re.fullmatch(r"(@[A-Za-z0-9_.-]+)", q)
    if m:
        with store.reading():
            r = scene._db().execute("SELECT sid FROM sc_channels WHERE url LIKE ? LIMIT 1", ("%/" + m.group(1),)).fetchone()
        if r:
            return r[0], []
        q = m.group(1)[1:]
    try:
        ch = (scene.search(q, "global", 10) or {}).get("channels") or []
    except Exception:
        ch = []
    return None, [{"sid": c.get("sid"), "name": c.get("name"), "platform": c.get("platform")} for c in ch if c.get("sid")]


def check(sid: str) -> dict:
    from tracker import scene, ranks, overrides
    with store.reading():
        c = scene._db().cursor()
        c.row_factory = __import__("sqlite3").Row               # this cursor only: the connection is shared
        r = c.execute("SELECT * FROM sc_channels WHERE sid=?", (sid,)).fetchone()
        ch = dict(r) if r else {}
        d14 = (datetime.now(events.REPORT_TZ).date() - timedelta(days=14)).strftime("%Y-%m-%d")
        days = [dict(x) for x in c.execute("SELECT day, game, peak, mins, hw FROM sc_daily WHERE sid=? AND day>=? ORDER BY day DESC", (sid, d14)).fetchall()]
    o = overrides.get()
    sidn = sid if sid.startswith("yt:") else sid.lower()
    adm = (store.kv_get(overrides.ADMIN_KV) or {}).get(sidn) or {}
    row = (ranks._R.get("rows") or {}).get(sid)
    drop = next((x for x in ranks._R.get("dropped") or [] if x.get("sid") == sid), None)
    notes = ""
    try:
        raw = json.load(open(__import__("os").path.join(overrides.ROOT, "overrides.json"), encoding="utf-8"))
        notes = (raw.get("notes") or {}).get(sidn, "")
    except Exception:
        pass
    why = []
    nm = ch.get("name") or sid
    if not ch:
        why.append((False, "The site has never seen this channel live. It is added the first time it streams with enough viewers."))
    if overrides.blocked(sid):
        why.append((False, "Blocked by the daily review" + (f": {notes}" if notes else "") + ". Unblock it below if that was wrong."))
    if ch and scene.name_blocked(nm):
        why.append((False, "Its name is on the blocked-names list (bots / fakes by name)."))
    if drop:
        why.append((False, f"Left out by the viewbot test: peak {_fmt(drop.get('peak_30d'))} (30 days) is more than its {drop.get('test')} ({_fmt(drop.get('count'))})"
                    + (f", or average {_fmt(drop.get('avg_30d'))} is over a quarter of them" if drop.get("avg_30d") else "") + ". If it is real (a broadcaster, an event channel), press Mark real."))
    if sidn in o.get("real", set()):
        why.append((True, "Marked real: the viewbot test doesn't apply."))
    if row:
        why.append((True, f"In the rankings: {row.get('country_name') or row.get('country') or 'no country'}, {row.get('category') or 'no category'}, "
                    f"peak 30 days {_fmt(row.get('peak_30d'))}, average {_fmt(row.get('avg_30d'))}."))
        if row.get("shorts_live"):
            why.append((False, "Marked as a Shorts-feed live (vertical lives counted by swipes): left out of the default rankings and charts."))
        if row.get("country") != "IN":
            why.append((False, "Not counted as Indian, so it is not on India's charts. Press Mark Indian if it is."))
    elif ch and not drop and not overrides.blocked(sid):
        why.append((False, "Not in the rankings: no live stream with 10+ viewers recorded in the last 30 days, or no subscriber / follower reading yet."))
    places = []
    try:
        places = ranks.for_channel(sid)[:6]
    except Exception:
        pass
    return {"sid": sid, "ch": ch, "days": days, "why": why, "places": places, "admin": adm, "notes": notes,
            "india": "yes" if sidn in o["india"] else "no" if sidn in o["not_india"] else "", "category": o["category"].get(sidn, ""),
            "real": sidn in o.get("real", set()), "blocked": overrides.blocked(sid)}


def channel_page(key: str, q: str = "", msg: str = "") -> str:
    hk = _hidden_key(key)
    body = (_sub_nav("channel", key) + '<h1>Channel check</h1><p class="sub">Paste a channel link (site, YouTube, Kick, Twitch), an @handle or a name. '
            'It says why the channel is or isn\'t in the rankings and charts, and you can fix it here.</p>' + _msg(msg)
            + f'<form class="card" method="get" action="/admin/tools/channel">{hk}<input type="search" name="q" value="{E(q)}" style="width:520px" placeholder="https://live.letsgrowesports.com/india/ch/yt%3AUC... or @handle">'
            ' <button class="btn l">Check</button></form>')
    if not q:
        return body
    sid, choices = resolve(q)
    if not sid:
        if not choices:
            return body + '<div class="card mut">No channel found.</div>'
        q_ = f"&key={E(key)}" if key else ""
        return body + '<div class="card"><h2>Which one?</h2>' + "".join(
            f'<div style="padding:6px 0"><a href="/admin/tools/channel?q={E(x["sid"])}{q_}">{E(x["name"] or x["sid"])}</a> <span class="mut">{E(x["platform"] or "")} · {E(x["sid"])}</span></div>' for x in choices) + "</div>"
    r = check(sid)
    ch = r["ch"]
    why = "".join(f'<tr><td style="width:60px">{"<span class=pill p-ok>OK</span>" if ok else "<span class=pill p-live>WHY</span>"}</td><td>{E(t)}</td></tr>' for ok, t in r["why"])
    days = "".join(f'<tr><td>{E(d["day"])}</td><td>{E(d["game"] or "")}</td><td class="n">{_fmt(d["peak"])}</td><td class="n">{round((d["mins"] or 0) / 60, 1)} h</td></tr>' for d in r["days"])
    pl = "".join(f'<span class="pill p-w" style="margin:2px">#{p["rank"]} of {p["of"]} {E(p["metric"])} · {E(p["where"])}</span>' for p in r["places"])

    def btn(field, val, label, cls=""):
        return (f'<form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="channel">'
                f'<input type="hidden" name="sid" value="{E(sid)}"><input type="hidden" name="field" value="{field}"><input type="hidden" name="val" value="{E(val)}">'
                f'<button class="btn {cls}">{label}</button></form> ')
    acts = (btn("real", "0" if r["real"] else "1", "Unmark real" if r["real"] else "Mark real", "" if r["real"] else "l")
            + btn("block", "0" if r["blocked"] else "1", "Unblock" if r["blocked"] else "Block", "" if r["blocked"] else "bad")
            + btn("india", "yes", "Mark Indian") + btn("india", "no", "Mark not Indian") + btn("india", "", "India: automatic"))
    cat = (f'<form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="channel"><input type="hidden" name="sid" value="{E(sid)}">'
           f'<input type="hidden" name="field" value="category"><select name="val" style="{_IN}">'
           + "".join(f'<option value="{c}"{" selected" if c == r["category"] else ""}>{c or "Category: automatic"}</option>' for c in ("", "Gaming", "Sports", "Entertainment", "News", "Music", "IRL", "Education"))
           + '</select> <button class="btn">Set category</button></form>')
    q_ = f"?key={E(key)}" if key else ""
    return body + f'''<div class="card"><h2>{E(ch.get("name") or sid)} <a href="/global/ch/{E(sid)}" target="_blank">open channel page</a></h2>
<p class="mut" style="margin:0 0 10px">{E(sid)} · {E(ch.get("platform") or "")} · country {E(ch.get("country") or "-")} · game {E(ch.get("game") or "-")}{(" · review note: " + E(r["notes"])) if r["notes"] else ""}</p>
<table>{why}</table><div style="margin-top:10px">{pl}</div></div>
<div class="card"><h2>Fix it</h2><div>{acts}</div><div style="margin-top:10px">{cat}</div>
<form method="post" action="/admin/tools/act" style="margin-top:10px">{hk}<input type="hidden" name="action" value="rankings_now"><button class="btn">Update rankings now</button>
<span class="mut"> Decisions count within a minute; the rankings and charts pick them up at their next update (every 30 min) or now with this button (takes ~6 min).</span></form></div>
<div class="card"><h2>Last 14 days</h2><table><tr><th>Day</th><th>Game</th><th class="n">Peak</th><th class="n">Live</th></tr>{days or "<tr><td class=mut colspan=4>No live days</td></tr>"}</table></div>'''


def act_channel(f) -> str:
    from tracker import overrides
    sid = (f.get("sid") or "")[:120]
    if not re.fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid):
        return "Bad channel."
    sidn = sid if sid.startswith("yt:") else sid.lower()
    fld, v = f.get("field"), f.get("val", "")
    if fld in ("real", "block"):
        overrides.admin_set(sidn, **{fld: v == "1"})
        return f"{'Marked real' if fld == 'real' and v == '1' else 'Unmarked real' if fld == 'real' else 'Blocked' if v == '1' else 'Unblocked'}: {sid}."
    if fld == "india" and v in ("yes", "no", ""):
        overrides.admin_set(sidn, india=v or None)
        return f"India: {v or 'automatic'} for {sid}."
    if fld == "category":
        overrides.admin_set(sidn, category=(v or None) if v in ("", "Gaming", "Sports", "Entertainment", "News", "Music", "IRL", "Education") else None)
        return f"Category: {v or 'automatic'} for {sid}."
    return "Nothing done."


# ---- organisers ----
def org_args(args):
    from tracker import orgs
    o = (args.get("o") or "")[:40]
    if o not in orgs.orgs():
        o = ""
    today = datetime.now(events.REPORT_TZ).date()
    try:
        days = max(1, min(400, int(args.get("days") or 30)))
    except ValueError:
        days = 30
    d0, d1 = args.get("from") or "", args.get("to") or ""
    if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", d0) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d1)):
        d0, d1 = (today - timedelta(days=days - 1)).strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d")
    return o, d0, d1


def _grp(title, rows, unit="") -> str:
    if not rows:
        return ""
    mx = max(a["hours"] for a in rows) or 1
    tr = "".join(f'<tr><td>{E(str(a["name"]))}<div style="height:5px;background:#24232d;border-radius:3px;margin-top:4px"><div style="height:5px;width:{100 * a["hours"] / mx:.1f}%;background:#b6f23a;border-radius:3px"></div></div></td>'
                 f'<td class="n">{a["streams"]}</td><td class="n">{_fmt(a["hours"])}</td><td class="n">{_fmt(a["peak"])}</td><td class="n">{_fmt(a["avg"])}</td></tr>' for a in rows[:40])
    return f'<div class="card"><h2>{E(title)}</h2><div class="ov"><table><tr><th>{E(unit)}</th><th class="n">Streams</th><th class="n">Hours watched</th><th class="n">Peak</th><th class="n">Average</th></tr>{tr}</table></div></div>'


def orgs_page(key: str, args, msg: str = "") -> str:
    from tracker import orgs
    hk = _hidden_key(key)
    kq = f"&key={E(key)}" if key else ""
    os_ = orgs.orgs()
    o, d0, d1 = org_args(args)
    chips = "".join(f'<a class="btn{" l" if k == o else ""}" href="/admin/tools/orgs?o={k}{kq}">{E(v["name"])} <span class="mut">{len(orgs.channels(k))}</span></a> '
                    for k, v in os_.items())
    st = orgs.status()
    head = (_sub_nav("orgs", key) + '<h1>Organisers</h1><p class="sub">Every channel of each organiser on YouTube, Kick and Twitch, every stream, by game, '
            'language, platform and tournament. Owner only.</p>' + _msg(msg)
            + f'<div class="card">{chips}<p class="mut" style="margin:10px 0 0;font-size:13px">Extra YouTube coverage from the spare quota: last search '
            f'{_ago_s(st.get("search_at"))}, {st.get("search_n")} live streams found, {_fmt(st.get("search_units"))} units used since restart; '
            f'{_fmt(st.get("lang_n"))} stream languages read.{(" Last error: " + E(st["err"])) if st.get("err") else ""}</p></div>'
            + f'<form class="card" method="post" action="/admin/tools/act">{hk}<input type="hidden" name="action" value="org_new">'
            f'<b>Add an organiser</b> <input name="name" placeholder="Name, e.g. Villager Esports" style="{_IN}"> <input name="words" placeholder="words in channel names, comma separated" style="{_IN}width:320px">'
            ' <button class="btn">Add</button></form>')
    if not o:
        return head
    r = orgs.report(o, d0, d1)
    per = "".join(f'<a class="btn" href="/admin/tools/orgs?o={o}&days={n}{kq}">{n} days</a> ' for n in (7, 30, 90, 180, 365))
    cards = [("Streams", _fmt(r["n_streams"]), ""), ("Hours watched", _fmt(r["hours"]), ""), ("Average viewers", _fmt(r["avg"]), "per stream minute"),
             ("Biggest stream", _fmt(r["peak_single"]), "one stream's peak"),
             ("All streams at once", _fmt(r["peak_combined"]) if r["peak_combined"] else "-",
              "peak of every stream added up" + (f", since {datetime.fromtimestamp(r['combined_since'], events.REPORT_TZ).strftime('%d %b')}" if r["combined_since"] else ": counted from today on")),
             ("Channels", _fmt(len(r["channels"])), "")]
    k_ = "".join(f'<div class="c"><div class="l">{E(a)}</div><b>{E(b)}</b><small>{E(c)}</small></div>' for a, b, c in cards)
    srows = "".join(
        f'<tr><td class="mut">{E(x["day"][5:])}{"" if x.get("per_day") else " " + datetime.fromtimestamp(x["start"], events.REPORT_TZ).strftime("%H:%M")}</td>'
        f'<td>{E(x["channel"])}<br><small class="mut">{E(x["platform"])}</small></td><td><a href="{E(x["url"])}" target="_blank" rel="noopener">{E(x["title"][:90] or "(whole day)")}</a>'
        f'<br><small class="mut">{E(" · ".join(z for z in (x["game"], orgs.NAMES.get(x["lang"], x["lang"]) if x["lang"] else "", x["tour"]) if z))}</small></td>'
        f'<td class="n">{_fmt(x["peak"])}</td><td class="n">{_fmt(x["avg"])}</td><td class="n">{_fmt(x["hours"])}</td></tr>' for x in r["streams"][:400])
    oo = os_[o]
    chs = "".join(f'<tr><td>{E(c.get("name") or c["sid"])}</td><td class="mut">{E(c.get("platform") or "")}</td><td class="mut" style="font-size:12px">{E(c["sid"])}</td>'
                  f'<td><form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="org_ch">'
                  f'<input type="hidden" name="o" value="{o}"><input type="hidden" name="sid" value="{E(c["sid"])}"><input type="hidden" name="do" value="remove">'
                  '<button class="btn bad">Remove</button></form></td></tr>' for c in sorted(r["channels"], key=lambda c: (c.get("platform") or "", (c.get("name") or "").lower())))
    manage = (f'<div class="card"><h2>Channels of {E(oo["name"])}</h2><p class="mut" style="margin:0 0 8px">Found by the words: {E(", ".join(oo.get("words") or []))}. '
              'Add any channel the words miss (link, @handle or name); remove fan or wrong channels.</p>'
              f'<form method="post" action="/admin/tools/act" style="margin-bottom:10px">{hk}<input type="hidden" name="action" value="org_ch"><input type="hidden" name="o" value="{o}">'
              f'<input type="hidden" name="do" value="add"><input name="q" placeholder="channel link or @handle" style="{_IN}width:360px"> <button class="btn l">Add channel</button></form>'
              f'<form method="post" action="/admin/tools/act" style="margin-bottom:10px">{hk}<input type="hidden" name="action" value="org_words"><input type="hidden" name="o" value="{o}">'
              f'<input name="words" value="{E(", ".join(oo.get("words") or []))}" style="{_IN}width:360px"> <button class="btn">Save words</button></form>'
              f'<div class="ov"><table>{chs}</table></div></div>')
    return (head + f'<div class="card"><h2>{E(r["name"])} · {E(d0)} to {E(d1)} <a href="/admin/tools/org.xlsx?o={o}&from={d0}&to={d1}{kq}">Download Excel (every stream)</a></h2>'
            f'{per}<form method="get" action="/admin/tools/orgs" style="display:inline">{hk}<input type="hidden" name="o" value="{o}">'
            f' <input type="date" name="from" value="{d0}" style="{_IN}"> <input type="date" name="to" value="{d1}" style="{_IN}"> <button class="btn">Show</button></form></div>'
            f'<div class="k">{k_}</div><div class="grid">{_grp("By game", r["by_game"], "Game")}{_grp("By language", r["by_lang"], "Language")}'
            f'{_grp("By platform", r["by_platform"], "Platform")}{_grp("By channel", r["by_channel"], "Channel")}</div>'
            + _grp("By tournament", r["by_tour"], "Tournament (from stream titles)")
            + f'<div class="card"><h2>Every stream ({_fmt(r["n_streams"])}{", newest 400 shown: all in the Excel" if r["n_streams"] > 400 else ""})</h2>'
            f'<div class="ov"><table><tr><th>When</th><th>Channel</th><th>Stream</th><th class="n">Peak</th><th class="n">Avg</th><th class="n">Hours</th></tr>{srows or "<tr><td class=mut colspan=6>No streams in this period</td></tr>"}</table></div>'
            '<p class="mut" style="font-size:13px;margin:8px 0 0">YouTube: each stream. Kick / Twitch / TikTok: each day (those platforms are read per channel).</p></div>' + manage)


def _ago_s(ts) -> str:
    if not ts:
        return "not yet"
    m = int((time.time() - ts) / 60)
    return "just now" if m < 1 else f"{m} min ago"


def act_orgs(f) -> tuple:
    from tracker import orgs
    a = f.get("action")
    o = (f.get("o") or "")[:40]
    if a == "org_new":
        name = (f.get("name") or "").strip()[:60]
        words = [w.strip().lower() for w in (f.get("words") or "").split(",") if len(w.strip()) >= 3][:10]
        if not name or not words:
            return "orgs", "Give a name and at least one word of 3+ letters."
        k = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "org"
        orgs.save(k, name=name, words=words, deleted=False)
        return f"orgs?o={k}", f"Added {name}."
    if o not in orgs.orgs():
        return "orgs", "No such organiser."
    cur = orgs.orgs()[o]
    if a == "org_words":
        words = [w.strip().lower() for w in (f.get("words") or "").split(",") if len(w.strip()) >= 3][:15]
        orgs.save(o, words=words)
        return f"orgs?o={o}", "Words saved: channels refresh now."
    if a == "org_ch":
        if f.get("do") == "add":
            sid, ch = resolve(f.get("q") or "")
            if not sid:
                return f"orgs?o={o}", "Channel not found: paste its link." + (f" Did you mean: {', '.join((c.get('name') or '') for c in ch[:5])}?" if ch else "")
            orgs.save(o, add=sorted(set(cur.get("add") or []) | {sid}), remove=sorted(set(cur.get("remove") or []) - {sid}))
            return f"orgs?o={o}", f"Added {sid}."
        sid = (f.get("sid") or "")[:120]
        orgs.save(o, remove=sorted(set(cur.get("remove") or []) | {sid}), add=sorted(set(cur.get("add") or []) - {sid}))
        return f"orgs?o={o}", f"Removed {sid}."
    return "orgs", "Nothing done."


# ---- events & strap ----
def events_page(key: str, msg: str = "") -> str:
    hk = _hidden_key(key)
    rows = ""
    for e in ev_list():
        def tog(field, on, a, b):
            return (f'<form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="ev_flag">'
                    f'<input type="hidden" name="ev" value="{E(e["key"])}"><input type="hidden" name="field" value="{field}"><input type="hidden" name="val" value="{"0" if on else "1"}">'
                    f'<button class="btn{" l" if on else ""}">{a if on else b}</button></form>')
        rows += (f'<tr><td><b>{E(e["name"])}</b><br><a class="mut" href="/e/{E(e["key"])}/" target="_blank">/e/{E(e["key"])}/</a></td>'
                 f'<td>{tog("ended", e["ended"], "Ended (press to reopen)", "Running (press to end)")}</td>'
                 f'<td>{tog("hidden", e["hidden"], "Hidden (press to show)", "Shown (press to hide)")}</td></tr>')
    s = store.kv_get("hub_strap") or {}
    strap = f'''<div class="card"><h2>Hub strap (India and worldwide home pages)</h2>
<form method="post" action="/admin/tools/act">{hk}<input type="hidden" name="action" value="strap">
<div class="grid"><label class="mut">Small top line<br><input name="kicker" value="{E(s.get("kicker") or "")}" style="{_IN}width:100%" placeholder="// LIVE NOW"></label>
<label class="mut">Title<br><input name="title" value="{E(s.get("title") or "")}" style="{_IN}width:100%" placeholder="PMGC 2026 Grand Finals"></label>
<label class="mut">Text<br><input name="text" value="{E(s.get("text") or "")}" style="{_IN}width:100%" placeholder="Watching now, peak and every watch party"></label>
<label class="mut">Link (starts with / or https://)<br><input name="link" value="{E(s.get("link") or "")}" style="{_IN}width:100%" placeholder="/e/pmgc/"></label></div>
<p style="margin:10px 0"><label><input type="checkbox" name="on" value="1"{" checked" if s.get("on") else ""}> Show it</label></p><button class="btn l">Save strap</button></form></div>'''
    return (_sub_nav("events", key) + '<h1>Events & strap</h1><p class="sub">Ended: the event stops recording and its page shows the final numbers. '
            'Hidden: off the site\'s lists. Changes apply within a minute.</p>' + _msg(msg) + strap
            + f'<div class="card"><h2>Events</h2><table><tr><th>Event</th><th>Status</th><th>On the site</th></tr>{rows}</table></div>'
            + f'<div class="card"><h2>Rankings</h2><form method="post" action="/admin/tools/act">{hk}<input type="hidden" name="action" value="rankings_now">'
            '<button class="btn">Update rankings now</button> <span class="mut">Takes about 6 minutes.</span></form></div>')


def act_events(f) -> str:
    a = f.get("action")
    if a == "ev_flag":
        k = (f.get("ev") or "")[:40]
        fld = f.get("field")
        if not events.get(k) or fld not in ("ended", "hidden"):
            return "Nothing done."
        events.admin_save(k, **{fld: f.get("val") == "1"})
        return f"{k}: {fld} = {'yes' if f.get('val') == '1' else 'no'}."
    if a == "strap":
        link = (f.get("link") or "").strip()[:300]
        store.kv_set("hub_strap", {"on": f.get("on") == "1", "kicker": (f.get("kicker") or "")[:60], "title": (f.get("title") or "")[:80],
                                   "text": (f.get("text") or "")[:160], "link": link if link.startswith(("/", "https://")) else ""})
        return "Strap saved." + (" It is on the home pages within a minute." if f.get("on") == "1" else " It is off.")
    if a == "rankings_now":
        from tracker import ranks
        ranks.request_now()
        return "Rankings update started: about 6 minutes."
    return "Nothing done."


def access_page(key: str, msg: str = "", mail: str = "") -> str:
    from tracker import access
    hk = _hidden_key(key)
    evs = ev_list()
    names = {e["key"]: e["name"] for e in evs}
    ready = access.mail_ready()
    rows = ""
    for r in sorted(access.entries(), key=lambda r: -(r.get("added") or 0)):
        on = access.active(r)
        what = "All tracked events" if "*" in (r.get("events") or []) else ", ".join(names.get(k, k) for k in r.get("events") or [])
        until = datetime.fromtimestamp(r["until"]).strftime("%d %b %Y") if r.get("until") else "No end"
        m = r.get("mail") or {}
        ms = (f'<span style="color:{"#b6f23a" if m.get("ok") else "#ff4d5e"}">{E(m.get("msg") or "")}</span> <span class="mut">{_ago_s(m.get("at"))}</span>'
              if m else '<span class="mut">No email sent</span>')
        btn = lambda act, label, cls="": (f'<form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="{act}">'
                                          f'<input type="hidden" name="email" value="{E(r["email"])}"><button class="btn{cls}">{label}</button></form>')
        gm = f' <a class="btn" href="{E(access.compose_link(r))}" target="_blank" rel="noopener">Open in Gmail</a>'
        rows += (f'<tr><td><b>{E(r["email"])}</b>{"" if on else " <span style=color:#ff4d5e>expired</span>"}<br><span class="mut">{E(r.get("note") or "")}</span></td>'
                 f'<td>{E(what)}</td><td>{until}</td><td>{ms}</td>'
                 f'<td style="white-space:nowrap">{btn("access_mail", "Email again") if ready else gm} {btn("access_del", "Remove")}</td></tr>')
    pick = ('<label style="display:block;margin:4px 0"><input type="checkbox" name="ev" value="*"> <b>All tracked events</b> (now and future)</label>'
            + "".join(f'<label style="display:inline-block;margin:4px 14px 4px 0"><input type="checkbox" name="ev" value="{E(e["key"])}"> {E(e["name"])}</label>' for e in evs))
    hint = ('<p class="mut">Emails go out from <b>' + E(access.mail_from()) + '</b>.</p>' if ready else
            '<div class="msg">Sending from ' + E(access.mail_from()) + ' is not set up yet. Until it is, each person gets an '
            '<b>Open in Gmail</b> button with the email written for you. To send straight from here: turn on 2-Step Verification on '
            'that Google account, create an app password at myaccount.google.com/apppasswords, and add it to the server\'s .env as '
            '<code>GMAIL_APP_PASSWORD=...</code> (no restart needed). Never paste it in a chat.</div>')
    just = next((r for r in access.entries() if r.get("email") == mail), None) if mail else None
    jl = (f'<div class="msg">Access saved. <a class="btn l" href="{E(access.compose_link(just))}" target="_blank" rel="noopener">Open the email in Gmail</a></div>'
          if just and not ready else "")
    from tracker import auth
    nets = {n: t for n, t in (auth._trusted_nets() or {}).items() if t > time.time()}
    own = (f'''<div class="card"><h2>Your devices and network</h2><p class="mut">This browser is {"<b style=color:#b6f23a>remembered as yours</b>" if auth.owner_device() else "not remembered yet (it will be after this page loads)"}: it never asks you to sign in and always sees everything, admin included.
Your network{"s" if len(nets) != 1 else ""} ({len(nets)}) see{"" if len(nets) != 1 else "s"} every locked number without signing in; each visit from your device renews it for {auth.TRUST_DAYS} days. A shared network (college, office, cafe) is trusted too while you use it.</p>
<form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="owner_forget"><button class="btn">Forget all my devices</button></form>
<form method="post" action="/admin/tools/act" style="display:inline">{hk}<input type="hidden" name="action" value="nets_forget"><button class="btn">Forget my networks</button></form></div>''')
    return (_sub_nav("access", key) + '<h1>Access</h1><p class="sub">Tracked event pages show everyone the top numbers only '
            '(watching now or the last peak, the split, and the peak cards). The rest (every stream and watch party, charts, day by day, '
            'tournament stats) needs access: you, or the people below, signed in with Google under that email. Visitors see buttons to '
            'message you on X, Instagram or email.</p>' + _msg(msg) + jl + hint
            + f'''<div class="card"><h2>Give access</h2><form method="post" action="/admin/tools/act">{hk}<input type="hidden" name="action" value="access_add">
<div class="grid"><label class="mut">Their Google email<br><input name="email" type="email" required style="{_IN}width:100%" placeholder="name@company.com"></label>
<label class="mut">For how long<br><select name="days" style="{_IN}width:100%"><option value="0">No end</option><option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option><option value="365">1 year</option></select></label>
<label class="mut">Note (only you see it)<br><input name="note" style="{_IN}width:100%" placeholder="NODWIN, sponsor deal"></label></div>
<div style="margin:12px 0">{pick}</div>
<p style="margin:10px 0"><label><input type="checkbox" name="send" value="1" checked> Email them now</label></p>
<button class="btn l">Give access</button></form></div>'''
            + f'<div class="card"><h2>People with access ({len(access.entries())})</h2><table><tr><th>Email</th><th>Events</th><th>Until</th><th>Email sent</th><th></th></tr>{rows or "<tr><td colspan=5 class=mut>Nobody yet.</td></tr>"}</table></div>' + own)


def act_access(f) -> tuple:
    from tracker import access, auth
    a = f.get("action")
    if a == "access_add":
        try:
            by = ((auth.user() or {}).get("email") or "") if auth.ENABLED else ""
        except Exception:
            by = ""
        try:
            days = int(f.get("days") or 0)
        except ValueError:
            days = 0
        evs = [k for k in (f.getlist("ev") if hasattr(f, "getlist") else [f.get("ev")]) if k and (k == "*" or events.get(k))]
        if not evs:
            return "access", "Pick at least one event (or All tracked events)."
        r = access.grant(f.get("email") or "", evs, days, f.get("note") or "", by)
        if f.get("send") != "1":
            return "access", f"Access given to {r['email']} (no email)."
        if not access.mail_ready():
            return f"access?mail={r['email']}", f"Access given to {r['email']}."
        ok, m = access.send(r)
        access.note_mail(r["email"], ok, m)
        return "access", f"Access given to {r['email']}. {m}"
    if a == "access_mail":
        r = next((x for x in access.entries() if x.get("email") == access.clean_email(f.get("email"))), None)
        if not r:
            return "access", "Not on the list."
        ok, m = access.send(r)
        access.note_mail(r["email"], ok, m)
        return "access", m
    if a == "access_del":
        e = access.clean_email(f.get("email"))
        return "access", (f"{e} removed: their pages lock within a minute." if access.revoke(e) else "Not on the list.")
    return "access", "Nothing done."


def act(f) -> tuple:
    """(page to go back to, message)."""
    a = f.get("action")
    if a in ("owner_forget", "nets_forget"):
        from tracker import auth
        if a == "owner_forget":
            auth.forget_owner_devices()
            return "access", "Every remembered device is forgotten. This browser is remembered again only if you are signed in with Google or used the admin key."
        auth.forget_networks()
        return "access", "Your networks are forgotten. Your device trusts the one it is on again on its next visit."
    if a in ("access_add", "access_mail", "access_del"):
        try:
            return act_access(f)
        except ValueError as e:
            return "access", str(e)
    if a in ("ev_numbers", "tour_numbers"):
        return "numbers", act_numbers(f)
    if a == "channel":
        return "channel?q=" + (f.get("sid") or ""), act_channel(f)
    if a in ("org_new", "org_words", "org_ch"):
        return act_orgs(f)
    if a in ("ev_flag", "strap", "rankings_now"):
        return ("channel?q=" + f.get("sid")) if (a == "rankings_now" and f.get("sid")) else "events", act_events(f)
    return "", "Nothing done."
