"""Every event tracked, past and running (owner, 30 Dec: "why am i not seeing an option to check past events tracked?
if i select a game or if theres some ongoing event? in that i should see all the events that we tracked"). One list,
scene.past_events (/api/events), drawn by the same widget on game pages, the esports page, every event page and
/events. Before, /events existed but no page linked to it."""
import html
import json

CSS = """<style>
.pe{background:var(--card,#13131c);border:1px solid var(--line,#262636);margin-top:14px;padding:16px;scroll-margin-top:110px}
.pe *{box-sizing:border-box}.pe .peh{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:flex-end;justify-content:space-between}
.pe h2{margin:0;font:700 24px/1.1 "Barlow Condensed",sans-serif;letter-spacing:.02em;text-transform:uppercase;color:#eeeef5}
.pe .pes{color:#9a99b0;font-size:13px;margin-top:3px}
.pe .pea{font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.06em;color:#0b0b12;background:#b6f23a;padding:8px 12px;text-decoration:none;white-space:nowrap}
.pe .pec{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 4px}
.pe .pec button{background:none;border:1px solid #34344a;color:#c9c8da;font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:7px 11px;cursor:pointer;white-space:nowrap;border-radius:0}
.pe .pec button b{font-weight:400;opacity:.7;margin-left:5px}.pe .pec button.on{background:#b6f23a;border-color:#b6f23a;color:#0b0b12}
.pe .per,.pe .pet{display:grid;grid-template-columns:minmax(0,1fr) 190px 110px 120px 80px;gap:12px;align-items:center;padding:11px 4px;border-top:1px solid #1f1f2d;text-decoration:none;color:#eeeef5}
.pe .pet{border:0;padding:8px 4px 6px;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.07em;color:#8d8ca3}
.pe a.per:hover{background:#1a1a26}.pe .per .n{font-weight:600;font-size:15px;overflow-wrap:anywhere}.pe .per .g{color:#9a99b0;font-size:13px;margin-top:1px}
.pe .per .g .d{display:none}.pe .r{text-align:right}.pe .per .d1{color:#c9c8da;font-size:14px}
.pe .per .p{font:700 20px "Barlow Condensed",sans-serif;color:#b6f23a}.pe .per .h{color:#c9c8da;font-size:14px}
.pe .st{font:700 11px "Barlow Condensed",sans-serif;letter-spacing:.07em;color:#9a99b0}.pe .st.l{color:#ff5a69}.pe .st.o{color:#b6f23a}
.pe .peo{font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.09em;color:#8d8ca3;padding:18px 4px 7px}
.pe .pem{display:block;width:100%;margin-top:10px;background:none;border:1px solid #34344a;color:#eeeef5;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.06em;padding:11px;cursor:pointer}
@media(max-width:700px){.pe{padding:14px 12px}.pe .per,.pe .pet{grid-template-columns:minmax(0,1fr) auto;gap:10px}.pe .d1,.pe .h,.pe .pet .hh,.pe .per>.st{display:none}
.pe .per .g .d{display:inline}.pe .pec{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-12px;padding-right:12px}}
</style>"""

JS = r"""<script>(function(){
const O=__OPT__,box=document.getElementById('past');if(!box)return;
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const IN=O.region!=='global',F=n=>{n=+n||0;const r=(v,d,u)=>String(+(n/v).toFixed(d))+u;return IN?(n>=1e7?r(1e7,2,' Cr'):n>=1e5?r(1e5,2,' L'):n>=1e3?r(1e3,1,'K'):''+Math.round(n)):(n>=1e6?r(1e6,2,'M'):n>=1e3?r(1e3,1,'K'):''+Math.round(n))};
const D1=(s,y)=>new Date(s+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',...(y?{year:'numeric'}:{})});
const SP=e=>!e.first?'':e.last&&e.last!==e.first?D1(e.first,e.first.slice(0,4)!==e.last.slice(0,4))+' to '+D1(e.last,1):D1(e.first,1);
let J=O.data||null,game=O.game||'',all=!!O.full;
const ST={live:['LIVE NOW','l'],on:['RUNNING','o'],ended:['ENDED','']};
function row(e){const s=ST[e.state]||ST.ended,sp=SP(e);
 return `<a class="per" href="${E(e.url)}"><span><div class="n">${E(e.name)}</div><div class="g">${e.state==='live'?'<span class="d"><span class="st l">LIVE NOW</span> · </span>':''}${E(e.game||'')}${e.world&&IN?' · worldwide':''}${sp?`<span class="d"> · ${E(sp)}</span>`:''}</div></span><span class="d1">${E(sp)}</span><span class="r p">${e.peak?F(e.peak):'-'}</span><span class="r h">${e.hw?F(e.hw)+' h':'-'}</span><span class="r st ${s[1]}">${s[0]}</span></a>`}
function draw(){if(!J)return;const A=(J.events||[]).filter(e=>e.key!==O.key);
 const n={};A.forEach(e=>{if(e.game)n[e.game]=(n[e.game]||0)+1});
 if(O.need&&!n[O.game]){box.style.display='none';return}
 if(!A.length&&!O.full){box.style.display='none';return}box.style.display='';
 if(game&&!n[game])game='';
 const L=A.filter(e=>!game||e.game===game),T=L.filter(e=>e.tracked),R=L.filter(e=>!e.tracked),N=all?1e9:10;
 const G=Object.keys(n).sort((a,b)=>(b===O.game)-(a===O.game)||n[b]-n[a]||a.localeCompare(b));
 const head='<div class="pet"><span>EVENT</span><span class="hh">DATES</span><span class="r">PEAK VIEWERS</span><span class="r hh">HOURS WATCHED</span><span class="hh"></span></div>';
 const t=T.slice(0,N),r=R.slice(0,Math.max(0,N-t.length));
 box.innerHTML=`<div class="peh"><div><h2>${game?E(game)+' events tracked':'All events tracked'}</h2><div class="pes">Tap an event for its numbers. Peak: most people watching at once, official streams plus watch parties.</div></div>${O.full?'':`<a class="pea" href="/events${IN?'':'?region=global'}">ALL EVENTS</a>`}</div>`
 +`<div class="pec"><button data-g="" class="${game?'':'on'}">ALL<b>${A.length}</b></button>${G.map(g=>`<button data-g="${E(g)}" class="${g===game?'on':''}">${E(g.toUpperCase())}<b>${n[g]}</b></button>`).join('')}</div>`
 +(L.length?head:'<div class="pes" style="padding:14px 4px">No events tracked yet.</div>')+t.map(row).join('')+(r.length?(t.length?'<div class="peo">OTHER TOURNAMENTS RECORDED</div>':'')+r.map(row).join(''):'')
 +(L.length>N?`<button class="pem" data-m="1">SHOW ALL ${L.length}</button>`:'');
 const b=document.getElementById('pastbtn');if(b&&O.game&&n[O.game]){b.textContent='PAST '+O.game.toUpperCase()+' EVENTS ('+n[O.game]+')';b.style.display='inline-block'}}
box.addEventListener('click',e=>{const g=e.target.closest('[data-g]'),m=e.target.closest('[data-m]');
 if(g){game=g.dataset.g;all=!!O.full;draw();if(O.full){const u=new URL(location.href);game?u.searchParams.set('game',game):u.searchParams.delete('game');history.replaceState(null,'',u)}}else if(m){all=true;draw()}});
async function load(){try{const r=await fetch('/api/events?region='+(IN?'in':'global'));if(r.ok){J=await r.json();draw()}}catch(e){}}
if(O.full){const g=new URLSearchParams(location.search).get('game')||'';const hit=((J||{}).events||[]).find(e=>e.game&&e.game.toLowerCase()===g.toLowerCase());if(hit)game=hit.game}
draw();if(!J)load();
})();</script>"""

BTN = ('<a id="pastbtn" href="#past" style="display:none;margin-top:10px;border:1px solid #b6f23a;color:#b6f23a;text-decoration:none;'
       'font:700 13px \'Barlow Condensed\',sans-serif;letter-spacing:.06em;padding:8px 12px"></a>')


def widget(game: str = "", region: str = "in", key: str = "", need: bool = False, full: bool = False, data=None) -> str:
    """The list, ready to put in a page. game: opened on that game; key: the event of this page (left out); need: hide
    it when that game has no event; full: the whole page (/events), everything open."""
    opt = json.dumps({"game": game, "region": region, "key": key, "need": need, "full": full, "data": data}, default=str)
    opt = opt.replace("<", "\\u003c").replace("\u2028", "").replace("\u2029", "")
    return CSS + '<section class="pe" id="past" style="display:none"></section>' + JS.replace("__OPT__", opt)


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Every esports event tracked | __BRAND__</title><meta name="description" content="Peak viewers and hours watched of every esports event tracked by __BRAND__, by game: official streams plus watch parties.">
<meta name="theme-color" content="#07051a"><link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>:root{color-scheme:dark;--card:#13131c;--line:#262636}*{box-sizing:border-box}body{margin:0;background:#0b0b12;color:#eeeef5;font:15px/1.4 "Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
.top{border-bottom:1px solid var(--line)}.top .in{max-width:1100px;margin:0 auto;padding:11px 16px;display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center}
.brand{color:#b6f23a;font:700 18px "Barlow Condensed",sans-serif;text-transform:uppercase;text-decoration:none;letter-spacing:.04em}
.nav{display:flex;gap:14px;font:600 14px "Barlow Condensed",sans-serif;letter-spacing:.04em;margin-left:auto}.nav a{color:#9a99b0;text-decoration:none}.nav a:hover{color:#b6f23a}
.wrap{max-width:1100px;margin:0 auto;padding:8px 16px 40px}.note{color:#8d8ca3;font-size:12px;margin-top:12px}
@media(max-width:700px){.wrap{padding:4px 12px 30px}.nav{margin-left:0;width:100%}}</style></head><body>
<div class="top"><div class="in"><a class="brand" href="__HOME__">__BRAND__</a><span class="nav"><a href="__HOME__">DASHBOARD</a><a href="__HOME__/s/esports">ESPORTS</a><a href="__HOME__/rankings">RANKINGS</a></span></div></div>
<div class="wrap">__WIDGET__<p class="note">Tournament dates: Liquipedia (CC-BY-SA). Unofficial numbers by __BRAND__.</p></div></body></html>"""


def build_html(region: str = "in") -> str:
    from tracker import eventpage, scene
    return (PAGE.replace("__BRAND__", html.escape(eventpage.BRAND)).replace("__HOME__", "/global" if region == "global" else "/india")
            .replace("__WIDGET__", widget(region=region, full=True, data=scene.past_events(region))))
