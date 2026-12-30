"""The site's dashboard pages, one template for all of them:

  /  and /global                 overview: KPIs, sections, top live streams, top streamers today, tournaments, chart
  /s/<section>, /global/s/...    one section (Gaming, Esports, IRL, Just Chatting, News ...) with its games/categories
  /c/<game>, /global/c/...       one game or category

Numbers come from /api/scene (everything, every 30s) and /api/scene/live (what moves, every 2s), see tracker/scene.py.
Share cards are drawn on a canvas in the browser.
"""
import html
import json

from tracker import sharekit, eventpage, events, scene

PANEL_CSS = r""".row.x{cursor:pointer}.row.x.open{background:#171722;border-bottom-color:transparent}.row .car{color:var(--muted);font-size:10px;margin-left:6px;display:inline-block;transition:transform .15s}.row.open .car{transform:rotate(90deg);color:var(--lime)}
.cx{background:#0f0f17;border-bottom:1px solid var(--line);border-left:2px solid var(--lime);padding:12px 14px 14px;font-size:13px}
.cxh{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center}.cxh .nm{font-weight:700;font-size:16px}.cxh .ds{font-size:12px;color:var(--muted)}
.cxtt{color:#c9c8d8;font-size:12px;margin-top:8px;overflow:hidden;overflow-wrap:anywhere;min-width:0}
.cxt{width:100%;border-collapse:collapse;margin-top:10px;font-size:13px}.cxt th{font:500 11px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.05em;text-align:right;padding:4px 6px;border-bottom:1px solid var(--line)}
.cxt th:first-child,.cxt td:first-child{text-align:left;padding-left:0;color:var(--muted)}.cxt td{text-align:right;padding:5px 6px;font:600 15px "Barlow Condensed",sans-serif;border-bottom:1px solid #1c1c29}
.cxt td:first-child{font:400 13px "Barlow",sans-serif}.cxt tr td:nth-child(2){color:var(--lime)}
.cxt td.cxlk{text-align:center;vertical-align:middle;padding:8px 6px;border-bottom:0;width:34%}.cxlk a{display:flex;flex-direction:column;align-items:center;gap:6px;justify-content:center;height:100%;min-height:110px;border:1px dashed #3a3a4c;border-radius:10px;background:#12121b;color:var(--lime);text-decoration:none;font:600 13px/1.3 "Barlow",sans-serif;padding:10px 8px}.cxlk a:hover{border-color:var(--lime)}.cxlk span{color:#e6e6ef}
.cxg{margin-top:8px;color:var(--muted);font-size:12px}.cxg b{color:var(--ink);font-weight:500}
.cxs{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin-top:10px}.cxs div{background:var(--card);padding:7px 9px;font-size:11px;color:var(--muted)}.cxs b{display:block;font:600 17px "Barlow Condensed",sans-serif;color:var(--ink)}
@media(max-width:600px){.cxs{grid-template-columns:repeat(3,1fr)}}
.cxc{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:12px}.cxc svg{width:100%;height:80px;display:block;margin-top:6px;background:var(--card)}.cxc .cap{font-size:11px;color:var(--muted);margin-top:4px}
.cxd{display:grid;gap:2px;margin-top:6px}.cxd div{display:grid;grid-template-columns:70px minmax(0,1fr) 80px 70px 60px;gap:8px;font-size:12px;padding:4px 0;border-bottom:1px solid #1c1c29;color:var(--muted)}
.cxd div span:nth-child(2){color:var(--ink);overflow:hidden;overflow-wrap:anywhere;min-width:0}.cxd b{color:var(--ink);font-weight:600}"""

PANEL_JS = r"""// ---------- one channel's analytics, opened under its row ----------
const CH={},CHT={};
const MONEY=(typeof REGION!=='undefined'&&REGION==='in')?'inr':'usd';
const money=v=>{v=+v||0;return MONEY==='inr'?'₹'+(v>=1e7?(v/1e7).toFixed(2)+' Cr':v>=1e5?(v/1e5).toFixed(2)+' L':Math.round(v).toLocaleString('en-IN')):'$'+(v>=1e6?(v/1e6).toFixed(2)+'M':v>=1e4?(v/1e3).toFixed(1)+'K':Math.round(v).toLocaleString('en-US'))};
function rowX(list,x,inner){const k=list+':'+x.sid,o=OPEN===k;return `<div class="row x${o?' open':''}" data-k="${esc(k)}">${inner}</div>${o?panel(x.sid):''}`}
function toggleRow(k){OPEN=OPEN===k?null:k;render();if(!OPEN)return;const sid=k.slice(2);if(CH[sid]&&Date.now()-CHT[sid]<30000)return;
 fetch('/api/channel?sid='+encodeURIComponent(sid)).then(r=>r.json()).then(j=>{CH[sid]=j;CHT[sid]=Date.now();render()}).catch(()=>{})}
const dshort=d=>new Date(d+'T12:00:00+05:30').toLocaleDateString('en-IN',{day:'numeric',month:'short'});
function barsSVG(days,n){const t=new Date(),M={};days.forEach(d=>M[d.day]=d);const L=[];for(let i=(n||30)-1;i>=0;i--){const d=new Date(t.getTime()-i*864e5).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'});L.push(M[d]||{day:d,peak:0})}
 const mx=Math.max(1,...L.map(d=>d.peak));const W=10*L.length;return `<svg viewBox="0 0 ${W} 80" preserveAspectRatio="none">${L.map((d,i)=>`<rect x="${i*10+1}" y="${80-76*d.peak/mx}" width="8" height="${76*d.peak/mx}" fill="${d.peak===mx?'#b6f23a':'#7a5cff'}"><title>${dshort(d.day)}: peak ${full(d.peak)}</title></rect>`).join('')}</svg>`}
function lineSVG(S){if(!S||S.length<2)return '<svg viewBox="0 0 300 80"></svg>';const t0=S[0][0],t1=S[S.length-1][0],mx=Math.max(1,...S.map(p=>p[1]));
 const pts=S.map(p=>`${(300*(p[0]-t0)/((t1-t0)||1)).toFixed(1)},${(78-74*p[1]/mx).toFixed(1)}`).join(' ');
 return `<svg viewBox="0 0 300 80" preserveAspectRatio="none"><polygon points="0,80 ${pts} 300,80" fill="rgba(182,242,58,.15)"/><polyline points="${pts}" fill="none" stroke="#b6f23a" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>`}
function panel(sid){const c=CH[sid];if(!c)return '<div class="cx"><span class="muted">Loading channel analytics...</span></div>';if(!c.sid)return '<div class="cx"><span class="muted">No history for this channel yet.</span></div>';
 const P=c.periods,LK=!P['30d'],cols=[['today','TODAY'],['7d','7 DAYS'],['30d','30 DAYS'],['all','ALL TIME']].filter(k=>P[k[0]]),now=liveMap()[sid]||c.now,best=(c.days||[]).reduce((a,d)=>d.peak>(a?a.peak:0)?d:a,null),G30=(P['30d']||P['7d']||{games:[]}).games||[];
 const R=[['Peak viewers','peak',fmt],['Average viewers','avg',fmt],['Hours watched','hw',v=>fmt(v)+'h'],['Hours streamed','hours',v=>v+'h'],['Days live','days',v=>v]];
 if(c.superchats&&!LK){cols.forEach(k=>{P[k[0]].sc=c.superchats[k[0]][MONEY];P[k[0]].scn=c.superchats[k[0]].count;P[k[0]].mem=c.superchats[k[0]].members});
  R.push(['Super Chats','sc',money],['Paid messages','scn',v=>full(v)],['Memberships','mem',v=>full(v)])}
 const S=c.stats,g=(o,k)=>o&&o[k]!=null?(o[k]>=0?'+':'')+fmt(o[k]):'-';
 return `<div class="cx"><div class="cxh"><div style="min-width:0"><div class="ds">${now?`<span class="lv">LIVE</span>${full(now)} watching now`:c.last_live?'Last live '+ago(c.last_live):''}${c.country?' · '+esc(c.country):''}${c.first_seen?' · tracked since '+ist(c.first_seen,{day:'numeric',month:'short'}):''}</div></div><span style="display:flex;gap:6px"><a class="btn" style="text-decoration:none" href="${RP}/ch/${encodeURIComponent(sid)}">FULL STATS</a><button class="btn" data-ch="${esc(sid)}">SHARE</button><a class="btn" style="text-decoration:none;text-align:center" href="${esc(c.url)}" target="_blank" rel="noopener">${now?'WATCH':'OPEN'} ON ${(NAMES[c.platform]||'').toUpperCase()}</a></span></div>
 ${now&&c.title?`<div class="cxtt">${esc(c.title)}</div>`:''}
 <table class="cxt"><thead><tr><th></th>${cols.map(k=>`<th>${k[1]}</th>`).join('')}${LK?'<th>30 DAYS · ALL TIME</th>':''}</tr></thead><tbody>${R.map((r,i)=>`<tr><td>${r[0]}</td>${cols.map(k=>`<td>${r[2](P[k[0]][r[1]])}</td>`).join('')}${LK&&!i?`<td rowspan="${R.length}" class="cxlk"><a href="/signin?next=${encodeURIComponent(location.pathname+location.search)}"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg><span>Sign in free to see 30 days and all time</span></a></td>`:''}</tr>`).join('')}</tbody></table>
 ${G30.length?`<div class="cxg">Streams: <b>${G30.map(esc).join(', ')}</b> (last ${LK?7:30} days)</div>`:''}
 ${c.platform==='youtube'&&!c.superchats?`<div class="cxg">Super Chats: ${c.sc_status==='reading'?'reading this stream\'s chat now; none paid yet.':'none recorded. Chat is read while a stream is among the 50 biggest YouTube streams live.'}</div>`:''}
 ${c.superchats&&c.sc_status==='reading'?'<div class="cxg"><span class="lv">LIVE</span>Reading this stream\'s Super Chats now.</div>':''}
 ${S?`<div class="cxs"><div><b>${S.subs!=null?fmt(S.subs):'hidden'}</b>subscribers</div><div><b>${fmt(S.views)}</b>total views</div><div><b>${full(S.videos||0)}</b>videos</div><div><b>${g(S.gain_1d,'views')}</b>views, last day</div><div><b>${g(S.gain_7d,'views')}</b>views, 7 days</div><div><b>${g(S.gain_7d,'subs')}</b>subs, 7 days</div></div>`:''}
 ${(c.top_superchats||[]).length?`<div class="lbl" style="margin-top:12px">Biggest Super Chats, 30 days</div><div class="cxd">${c.top_superchats.map(t=>`<div><span>${ist(t.ts,{day:'numeric',month:'short'})}</span><span>${esc(t.author)}${t.text?' · '+esc(t.text):''}</span><span><b>${esc(t.currency)} ${full(t.amount)}</b></span><span>${money(t[MONEY])}</span></div>`).join('')}</div>`:''}
 <div class="cxc"><div><div class="lbl">Peak viewers per day, ${LK?7:30} days</div>${barsSVG(c.days||[],LK?8:30)}<div class="cap">${best?`Best day ${dshort(best.day)}: ${full(best.peak)} at once`:'No days recorded yet'}</div></div>
  <div><div class="lbl">Viewers, last 3 days</div>${lineSVG(c.recent)}<div class="cap">${(c.recent||[]).length>1?ist(c.recent[0][0],{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})+' to now':'Not enough readings yet'}</div></div></div>
 <div class="lbl" style="margin-top:12px">Recent days live</div><div class="cxd">${(c.days||[]).slice(-7).reverse().map(d=>`<div><span>${dshort(d.day)}</span><span>${esc(d.game)}</span><span>peak <b>${fmt(d.peak)}</b></span><span>avg ${fmt(d.avg)}</span><span>${d.hours}h live</span></div>`).join('')||'<span class="muted">Nothing recorded yet.</span>'}</div></div>`}
"""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__ | __BRAND__ (beta)</title>
<meta name="description" content="__DESC__">
<meta property="og:title" content="__TITLE__ | __BRAND__"><meta property="og:description" content="__DESC__">
<meta property="og:type" content="website"><meta name="theme-color" content="#07051a">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<script>const G6=__G6__;window.__F=fetch('/api/scene?__QS__&period=today&t='+Math.floor(Date.now()/20000),{cache:'no-store'}).then(function(r){return r.json()}).catch(function(){return null});</script>
<style>
:root{color-scheme:dark;--bg:#0b0b12;--bg2:#121219;--card:#13131c;--card2:#1a1a26;--ink:#eeeef5;--muted:#8d8ca3;--line:#262636;
--lime:#b6f23a;--purple:#a58bff;--red:#ff4d5e;--yt:#ff4d5e;--kick:#53fc18;--twitch:#a970ff}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
.mono,.lbl,.kpi .k,.lth,.crumb,.seg button,.ev .st,.upd,.rg,.brand,.beta{letter-spacing:.04em}
body{background:radial-gradient(900px 420px at 85% -15%,rgba(124,92,255,.13),transparent 60%),var(--bg);min-height:100vh}
a{color:inherit}.wrap{max-width:1200px;margin:0 auto;padding:0 16px 24px}
.mono,.lbl,th{font-family:"Barlow Condensed",sans-serif}.muted{color:var(--muted)}.sub{color:var(--muted);font-size:13px}
.lbl{color:var(--red);font-size:12px;letter-spacing:.06em;text-transform:uppercase}
.top{position:sticky;top:0;z-index:30;background:rgba(11,11,18,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .in{max-width:1200px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.brand{color:var(--lime);font:700 18px "Barlow Condensed",sans-serif;text-transform:uppercase;text-decoration:none;white-space:nowrap}
.rg{display:inline-flex;border:1px solid var(--line);font:12px "Barlow Condensed",sans-serif;flex:none}.rg a{padding:4px 10px;text-decoration:none;color:var(--muted)}.rg a.on{background:var(--lime);color:#0b0b12}
.upd{margin-left:auto;font:12px "Barlow Condensed",sans-serif;color:var(--muted);white-space:nowrap}.upd b{color:var(--ink);font-weight:400}
.beta{font:700 10px "Barlow Condensed",sans-serif;color:#0b0b12;background:var(--lime);padding:2px 6px;letter-spacing:.08em;margin-left:-6px;flex:none}
.secnav a i{display:none}.gmore{margin-top:12px;border:1px solid var(--line)}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--red);margin-right:6px;box-shadow:0 0 8px var(--red);animation:pl 2s infinite}
@keyframes pl{50%{opacity:.35}}
.secnav{max-width:1200px;margin:0 auto;padding:0 16px;display:flex;flex-wrap:wrap;gap:0 2px;scrollbar-width:none}.secnav::-webkit-scrollbar{display:none}
.secnav a{flex:none;padding:9px 10px;text-decoration:none;color:var(--muted);font-size:14px;border-bottom:2px solid transparent;white-space:nowrap}
.secnav a b{font:12px "Barlow Condensed",sans-serif;font-weight:400;margin-left:6px;color:var(--muted)}
.secnav a.on{color:var(--ink);border-bottom-color:var(--lime)}.secnav a:hover{color:var(--ink)}
.crumb{font:12px "Barlow Condensed",sans-serif;color:var(--muted);margin-top:18px}.crumb a{text-decoration:none}.crumb a:hover{color:var(--lime)}
h1{font:700 38px/1.05 "Barlow Condensed",sans-serif;margin:6px 0 4px;text-transform:uppercase;letter-spacing:.01em}h1 em{font-style:normal;color:var(--purple)}
.intro{color:#c9c8d8;margin:0;font-size:15px;max-width:780px}
.head .lbl,.head .sub:not(#chs){display:none}.head h2{font-size:20px}
.ic{background:linear-gradient(145deg,var(--c1),var(--c2))!important;color:#0b0b12}.ic svg{width:58%;height:58%}
.dl{font:600 11px "Barlow Condensed",sans-serif;margin-left:6px;letter-spacing:.02em}.dl.up{color:#3ddc84}.dl.dn{color:var(--red)}.dl.nw{color:var(--purple)}
.row .rk.r1{color:#ffd23f}.row .rk.r2{color:#d9dde8}.row .rk.r3{color:#ff9f5a}.row .rk.r1,.row .rk.r2,.row .rk.r3{font-weight:700;font-size:14px}
a.more{text-align:center;text-decoration:none;color:var(--lime)}
.row,.ev,.sc,.gc,.tc{transition:background .2s,border-color .2s}
.hero{display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:10px;margin-top:16px}.hero.noglobe{grid-template-columns:1fr}
.kpis{display:grid;grid-template-columns:1.6fr 1fr 1fr 1fr;gap:10px}.hero:not(.noglobe) .kpis{grid-template-columns:repeat(3,1fr)}.hero:not(.noglobe) .kpi.main{grid-column:1/-1}
.gcard{background:radial-gradient(circle at 50% 58%,#18113d,var(--card) 70%);border:1px solid #3a2f6b;display:flex;flex-direction:column;min-width:0;position:relative}
.gsub{font-size:12px;color:var(--muted);margin-top:2px}.gcard .gh{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;padding:12px 14px 0}.gcard h2{font-size:17px}
.gcard iframe{border:0;width:100%;flex:1;min-height:250px;display:block;background:transparent}
.hchart{height:320px;margin-top:10px}#hc{width:100%;height:100%;display:block}
__PANEL_CSS__
.kpi{background:var(--card);border:1px solid var(--line);padding:14px;min-width:0;position:relative}
.kpi .k{font:11px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.06em;text-transform:uppercase}
.kpi .v{font:700 34px "Barlow Condensed",sans-serif;margin-top:4px;line-height:1.1;white-space:nowrap}.kpi .s{font-size:12px;color:var(--muted);margin-top:4px}
.kpi.main{border-color:#3a2f6b;background:linear-gradient(160deg,rgba(124,92,255,.18),var(--card) 60%)}.kpi.main .v{font-size:50px}
.bar{display:flex;height:6px;margin-top:10px;background:var(--line);overflow:hidden}.bar div{height:100%;transition:width .8s cubic-bezier(.2,.8,.2,1)}
.leg{display:flex;flex-wrap:wrap;gap:4px 12px;font:11px "Barlow Condensed",sans-serif;color:var(--muted);margin-top:6px}.leg b{color:var(--ink);font-weight:400}
.sw{display:inline-block;width:8px;height:8px;margin-right:5px}
.kpi .shr{position:absolute;right:10px;top:10px}
.card{background:var(--card);border:1px solid var(--line);padding:16px;margin-top:12px;min-width:0}
.head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap}h2{margin:2px 0 0;font-size:19px;font-weight:700}
.btn{background:var(--lime);color:#0b0b12;border:0;font:700 11px "Barlow Condensed",sans-serif;padding:5px 10px;cursor:pointer;clip-path:polygon(7px 0,100% 0,100% calc(100% - 7px),calc(100% - 7px) 100%,0 100%,0 7px)}
.btn.ghost{background:none;color:var(--muted);border:1px solid var(--line);clip-path:none}
.secs{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-top:12px}
.sc{display:block;text-decoration:none;background:var(--card2);border:1px solid var(--line);padding:12px;min-width:0;transition:border-color .15s}
.sc:hover{border-color:var(--lime)}.sc .n{display:flex;align-items:center;gap:8px;font-weight:700}.sc .n svg{color:var(--lime);flex:none}
.sc .v{font:22px "Barlow Condensed",sans-serif;margin-top:6px}.sc .s{font-size:12px;color:var(--muted);overflow:hidden;overflow-wrap:anywhere;min-width:0}
.sc.zero{display:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin-top:12px}
.gc{display:flex;gap:10px;align-items:center;text-decoration:none;background:var(--card2);border:1px solid var(--line);padding:10px;min-width:0}
.gc:hover{border-color:var(--lime)}.gc img,.gc .ph{width:42px;height:56px;border-radius:4px;object-fit:cover;flex:none;background:var(--card);display:grid;place-items:center;font-weight:700;color:#0b0b12}
.gc .n{font-weight:700;overflow:hidden;overflow-wrap:anywhere;min-width:0}.gc .v{font:17px "Barlow Condensed",sans-serif}.gc .s{font-size:11px;color:var(--muted);overflow:hidden;overflow-wrap:anywhere;min-width:0}
.hbar{display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap;margin-top:18px}.hbar h2{margin:0;font-size:22px}.hbar .lbl{font:600 11px "Barlow Condensed",sans-serif;letter-spacing:.08em;color:var(--muted);text-transform:uppercase}
.hsel{margin-left:auto;display:flex;align-items:center;gap:8px;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.05em;color:var(--muted);text-transform:uppercase}
.hsel select{background:var(--card);color:var(--ink);border:1px solid #3a2f6b;font:15px "Barlow",sans-serif;padding:7px 30px 7px 10px;max-width:240px;appearance:none;background-image:linear-gradient(45deg,transparent 50%,#8d8ca3 50%),linear-gradient(135deg,#8d8ca3 50%,transparent 50%);background-position:calc(100% - 15px) 52%,calc(100% - 10px) 52%;background-size:5px 5px;background-repeat:no-repeat}
.pulse{width:100%;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.03em;color:var(--muted);margin-top:8px;padding:8px 12px;background:var(--card);border:1px solid var(--line)}
.pulse b{color:var(--ink);font-weight:700}.pulse .pl{display:inline-flex;align-items:center;gap:5px}.pulse .pl i{width:8px;height:8px;border-radius:50%;display:inline-block}
.pulse .pbs{margin-left:auto;color:#ffd23f;cursor:pointer;background:none;border:1px solid #4a4020;font:600 12px "Barlow Condensed",sans-serif;padding:3px 8px}
.qf{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.qf .seg{margin:0}.qf .seg a,.qf .seg button{text-decoration:none}
.qf .seg.rg a{display:inline-block;padding:6px 10px;color:var(--muted);font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.04em}.qf .seg.rg a.on{background:var(--lime);color:#0b0b12}
.ytt{display:inline-flex;border:1px solid var(--line);margin-left:auto}.ytt button{background:none;border:0;color:var(--muted);font:600 11px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:4px 8px;cursor:pointer}.ytt button.on{background:var(--lime);color:#0b0b12}
.pbb{margin-left:5px;font-size:12px}.vv small.up{color:#3ddc84}.vv small.dn{color:var(--red)}
.hopen{color:var(--lime);font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.04em;text-decoration:none;align-self:center}
.hcs{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px;align-items:stretch}.hcs .list{height:100%}.hcs .hrows{flex:1}.hcs .row .ds,.hcs .row .nm{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}.hcs .list.open .hrows{max-height:420px;overflow-y:auto;overscroll-behavior:contain}.hcs .list{margin-top:0}.hcs{margin-top:12px}.hcs .lh{padding:11px 14px}.hcs .lh h2{font-size:16px;flex:1;min-width:0}.hcs .lh .r{margin-left:auto}
.hcs .lh .cap{width:100%;font-size:11.5px;color:var(--muted);margin-top:-4px}
.row.v{grid-template-columns:22px 64px minmax(0,1fr) auto}.row.v .th{width:64px;height:36px;object-fit:cover;background:var(--card2);display:block}
@media(max-width:640px){.hcs .lh .r{width:auto!important;margin-left:auto!important}.hcs{grid-template-columns:1fr}.hsel{margin-left:0;width:100%}.hsel select{flex:1;max-width:none}.qf{width:100%}.pulse .pbs{margin-left:0}}
.mtw{overflow-x:auto;padding:0 16px 14px}.mtab{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}.mtab th{font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.06em;color:var(--muted);text-align:right;padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap}.mtab td{padding:8px;border-bottom:1px solid #1c1c29;text-align:right;white-space:nowrap}.mtab .l{text-align:left}.mtab .up{color:var(--lime)}.mtab .dn{color:#ff4d5e}.mtab .mu{color:var(--muted)}
@media(max-width:640px){.mtab .hide{display:none}.mtab td,.mtab th{padding:7px 4px}.mtw{padding:0 12px 12px}}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.list{background:var(--card);border:1px solid var(--line);margin-top:12px;display:flex;flex-direction:column;min-width:0}
.lh{display:flex;align-items:center;gap:8px;padding:13px 14px;flex-wrap:wrap}.lh h2{font-size:17px;margin:0}.lh .r{margin-left:auto;display:flex;gap:6px;align-items:center}
.lth{display:flex;justify-content:space-between;padding:6px 14px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);font:11px "Barlow Condensed",sans-serif;color:var(--muted);background:var(--card2)}
.row{display:grid;grid-template-columns:22px 38px minmax(0,1fr) auto;gap:10px;align-items:center;padding:8px 14px;text-decoration:none;border-bottom:1px solid #1c1c29}
.row:hover{background:#171722}.row .rk{font:12px "Barlow Condensed",sans-serif;color:var(--muted)}.row .rk.t{color:var(--lime)}
.row .nm{font-weight:600;overflow:hidden;overflow-wrap:anywhere;min-width:0}.row .ds{font-size:12px;color:var(--muted);overflow:hidden;overflow-wrap:anywhere;min-width:0}
.row .vv{text-align:right;font:14px "Barlow Condensed",sans-serif;white-space:nowrap}.row .vv small{display:block;font-size:11px;color:var(--muted)}
.lv{color:var(--red);font:10px "Barlow Condensed",sans-serif;margin-right:4px}.lv:before{content:"\25CF ";}
.av{position:relative;width:38px;height:38px}.av img,.av .ph{width:38px;height:38px;border-radius:50%;object-fit:cover;background:var(--card2);border:1px solid var(--line);display:grid;place-items:center;font:700 12px "Barlow",sans-serif;color:var(--muted)}
.av .bd{position:absolute;right:-3px;bottom:-3px;width:15px;height:15px;border-radius:4px;display:grid;place-items:center;font:700 9px "Barlow",sans-serif;color:#0b0b12;border:2px solid var(--card)}.pf{font:500 11px Barlow,sans-serif;color:var(--muted);margin-left:6px;letter-spacing:.02em}
.more{display:block;width:100%;background:var(--card2);border:0;border-top:1px solid var(--line);color:var(--ink);font:13px "Barlow",sans-serif;padding:11px;cursor:pointer;margin-top:auto}.more:hover{color:var(--lime)}
.seg{display:inline-flex;border:1px solid var(--line)}.seg button{background:none;border:0;color:var(--muted);font:11px "Barlow Condensed",sans-serif;padding:5px 8px;cursor:pointer}.seg button.on{background:var(--lime);color:#0b0b12}
.tools{display:flex;gap:8px;flex-wrap:wrap;padding:0 14px 10px}
input{background:var(--card2);border:1px solid var(--line);color:var(--ink);font:13px "Barlow Condensed",sans-serif;padding:6px 9px;min-width:0;flex:1}
.tours{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;margin-top:12px}
.tc{display:grid;grid-template-columns:48px minmax(0,1fr) auto;gap:12px;align-items:center;background:var(--card2);border:1px solid var(--line);padding:12px}
.tc .ta{width:48px;height:64px;object-fit:cover;border-radius:4px;background:var(--card);display:grid;place-items:center;font-weight:700;color:#0b0b12}
.tc .tn{font-weight:700;font-size:16px}.tc .tg{font-size:12px;color:var(--muted);text-decoration:none}.tc .tv{font:20px "Barlow Condensed",sans-serif;text-align:right}.tc .tv small{display:block;font-size:11px;color:var(--muted)}
.tc .ts{grid-column:1/-1;display:flex;gap:6px;flex-wrap:wrap}.tc .ts a{display:flex;align-items:center;gap:5px;font-size:12px;text-decoration:none;background:var(--card);border:1px solid var(--line);padding:2px 7px 2px 2px;border-radius:99px}
.tc .ts img,.tc .ts .ph{width:18px;height:18px;border-radius:50%;object-fit:cover;background:var(--line)}
.evs{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.ev{flex:1;min-width:240px;display:flex;justify-content:space-between;align-items:center;gap:10px;text-decoration:none;background:var(--card);border:1px solid var(--line);padding:12px 14px}
.ev.live{border-color:var(--red)}.ev .st{font:11px "Barlow Condensed",sans-serif;color:var(--lime)}.ev.live .st{color:var(--red)}.ev.ended .st{color:var(--muted)}
.ev .n{font-weight:700;font-size:16px}.ev .v{font:18px "Barlow Condensed",sans-serif;text-align:right}
#cv{width:100%;height:240px;display:block;margin-top:10px}
.sbtn{background:none;border:1px solid var(--line);color:var(--ink);width:32px;height:28px;display:grid;place-items:center;cursor:pointer;flex:none;padding:0}
.sbtn:hover,.sbtn.on{border-color:var(--lime);color:var(--lime)}
.sbox{display:none;max-width:1200px;margin:0 auto;padding:0 16px 10px;position:relative}.sbox.on{display:block}
.sbox input{width:100%;font:16px "Barlow",sans-serif;padding:10px 12px;border-color:#3a2f6b}
.sres{position:absolute;z-index:40;left:16px;right:16px;top:100%;margin-top:-6px;background:var(--bg2);border:1px solid var(--line);max-height:70vh;overflow:auto;box-shadow:0 20px 40px rgba(0,0,0,.5)}
.sres:empty{display:none}.sres .h{padding:8px 14px 4px;font:12px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.06em}
.sres .gc{margin:4px 14px;background:var(--card)}
.sres .schips{position:sticky;top:0;z-index:2;display:flex;gap:8px;flex-wrap:wrap;padding:10px 14px;background:var(--bg2);border-bottom:1px solid var(--line)}
.sres .schips button,.sres .sfp button{font:600 13px "Barlow",sans-serif;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 12px;cursor:pointer}
.sres .schips button.on{background:var(--ink);color:var(--bg2);border-color:var(--ink)}.sres .schips .flt{margin-left:auto}.sres .schips .flt.on{background:none;color:var(--lime);border-color:var(--lime)}
.sres .sfp{display:flex;gap:28px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--line);background:var(--bg2)}.sres .sfp>div{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.sres .sfp b{font:12px "Barlow Condensed",sans-serif;letter-spacing:.06em;color:var(--muted);margin-right:4px;font-weight:600}.sres .sfp button.on{border-color:var(--lime);color:var(--lime)}
.sres .smore{display:block;padding:8px 14px;font:600 13px "Barlow",sans-serif;color:var(--lime);border-top:1px solid var(--line)}
@media(max-width:640px){.sres .schips{flex-wrap:nowrap;overflow-x:auto}.sres .schips .flt{margin-left:0}}

.sres .vrow{display:grid;grid-template-columns:96px minmax(0,1fr) auto;gap:12px;align-items:center;padding:8px 14px;color:var(--ink);text-decoration:none;border-top:1px solid var(--line)}
.sres .vrow:hover{background:var(--card);text-decoration:none}
.sres .vrow .th{position:relative;width:96px;height:54px;border-radius:6px;overflow:hidden;background:#1a1a26;display:grid;place-items:center}
.sres .vrow .th img{width:100%;height:100%;object-fit:cover;display:block}.sres .vrow .th .av{width:34px;height:34px}
.sres .vrow .th i{position:absolute;left:4px;bottom:4px;font:700 10px "Barlow Condensed",sans-serif;letter-spacing:.06em;font-style:normal;background:#ff2d4a;color:#fff;padding:1px 5px;border-radius:3px}
.sres .vrow .vv{text-align:right;font:15px "Barlow Condensed",sans-serif;white-space:nowrap}.sres .vrow .vv small{display:block;font-size:11px;color:var(--muted)}
.sres .vrow .ds{font-size:12.5px;color:var(--muted);margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sres .vrow .vt{font-weight:600;font-size:14px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
@media(max-width:640px){.sres .vrow{grid-template-columns:80px minmax(0,1fr);}.sres .vrow .th{width:80px;height:45px}.sres .vrow .vv{display:none}}
.secnav a.mapl{color:var(--lime)}.secnav a.g6{color:#ff4f93;font-weight:600}.secnav a.g6.on{border-bottom-color:#ff2d78}
.hist{margin-top:12px;display:grid;gap:5px}
.hr{display:grid;grid-template-columns:150px minmax(0,1fr) 64px;gap:10px;align-items:center;font-size:13px}
.hr .hb{height:16px;background:var(--line);position:relative}.hr .hb div{height:100%;background:linear-gradient(90deg,#5b47c8,var(--purple))}
.hr.rec .hb div{background:linear-gradient(90deg,#7fb21f,var(--lime))}.hr.cur .hb div{background:linear-gradient(90deg,#b8323f,var(--red))}
.hr .hv{text-align:right;font:600 15px "Barlow Condensed",sans-serif}.hr .hn{overflow:hidden;overflow-wrap:anywhere;min-width:0}.hr.rec .hn,.hr.rec .hv{color:var(--lime)}
#k3p{color:var(--ink);overflow:hidden;overflow-wrap:anywhere;min-width:0}#k3p a{text-decoration:none}#k3p a:hover{color:var(--lime)}
details.how{margin-top:14px;color:var(--muted);font-size:13px;line-height:1.6}details.how summary{cursor:pointer;color:var(--ink)}details.how b{color:var(--ink);font-weight:500}
.foot{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:14px;padding-top:12px;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
.empty{padding:14px;color:var(--muted);font-size:14px}
.modal{position:fixed;inset:0;z-index:60;background:rgba(3,2,12,.82);display:none;align-items:center;justify-content:center;padding:16px}
.modal.on{display:flex}.mbox{background:var(--bg2);border:1px solid var(--line);padding:14px;max-width:440px;width:100%;max-height:94vh;overflow:auto}
.mbox img{width:100%;display:block;border:1px solid var(--line);margin:10px 0;min-height:120px}.mrow{display:flex;gap:8px;flex-wrap:wrap}#mhint{font-size:12px;color:var(--muted);margin-top:8px}
@media(max-width:1000px){.hero{grid-template-columns:1fr}.kpis{grid-template-columns:1fr 1fr}.kpi.main{grid-column:1/-1}.kpi.topk{grid-column:1/-1}.secs{grid-template-columns:repeat(3,1fr)}.two{grid-template-columns:1fr}}
@media(max-width:600px){
body{font-size:14px}.wrap{padding:0 12px 20px}
.top .in{padding:9px 10px;gap:6px}.brand{font-size:14px;min-width:0;overflow:hidden;text-overflow:ellipsis}.top .beta,.top .upd{display:none}
.top .bk{height:30px;padding:0 4px}.top .sbtn,.top #lgeacct{width:30px;height:30px}.top #lgeacct.nx{margin-left:4px}
@media(max-width:420px){.top .bk{display:none}}   /* phones go back with a swipe: the site name shows in full instead */
.hbar{flex-wrap:wrap}.hsel{min-width:0}.hsel select{min-width:0;width:100%}.top .rg a{padding:3px 6px;font-size:12px}.upd span{display:none}.upd{font-size:11px}
.secnav{padding:8px 12px 10px;gap:6px;flex-wrap:nowrap;overflow-x:auto;-webkit-mask-image:linear-gradient(90deg,#000 88%,transparent);mask-image:linear-gradient(90deg,#000 88%,transparent)}
.secnav a{display:flex;align-items:center;gap:6px;padding:6px 11px;border:1px solid var(--line);border-radius:99px;font-size:13px;background:var(--card)}
.secnav a i{display:inline-flex;color:var(--lime)}.secnav a b{margin-left:2px;font-size:11px}
.secnav a.on{background:var(--lime);color:#0b0b12;border-color:var(--lime)}.secnav a.g6{border-color:#ff2d78}.secnav a.g6 i{color:#ff4f93}.secnav a.g6.on{background:#ff2d78;color:#fff}.secnav a.on i,.secnav a.on b{color:#0b0b12}.secnav a.z{opacity:.5}.secnav a.on.z{opacity:1;background:var(--lime)!important;color:#0b0b12!important}
.crumb{margin-top:12px;font-size:11px}h1{font-size:24px;margin:4px 0}.intro{font-size:13px;color:var(--muted)}
.hero{margin-top:12px;gap:8px}.kpis,.hero:not(.noglobe) .kpis{grid-template-columns:repeat(3,1fr);gap:8px}.gcard iframe{min-height:280px}.hchart{height:250px}
.cx{padding:10px 12px 12px}.cxc{grid-template-columns:1fr}.cxt td{font-size:14px;padding:4px 3px}.cxt th{padding:4px 3px;font-size:10px}.cxt td:first-child{font-size:12px}
.cxd div{grid-template-columns:52px minmax(0,1fr) 64px 50px}.cxd div span:nth-child(5){display:none}.cxh .btn{grid-column:1/-1}.kpi{padding:10px}.kpi.main,.kpi.topk{grid-column:1/-1}.kpi.hwk{grid-column:auto}
.kpi .k{font-size:9.5px;letter-spacing:.03em}.kpi .v{font-size:19px}.kpi .s{display:none}.kpi.main .v{font-size:34px}.kpi.main .leg{font-size:10px}
.kpi.topk .row{grid-template-columns:34px minmax(0,1fr) auto!important}
.card{padding:12px}h2{font-size:16px}.head .sub{display:none}.head .lbl{font-size:10px}
.btn{font-size:10px;padding:4px 8px}
.secs{grid-template-columns:repeat(3,1fr);gap:8px;margin-top:10px}.sc{padding:9px}.sc .n{font-size:12px;gap:5px}.sc .n svg{width:14px;height:14px}
.sc .v{font-size:16px;margin-top:3px}.sc .s{display:none}.sc.zero{display:none}
.grid{display:grid;grid-template-columns:minmax(0,1fr);gap:6px}
.gc{padding:7px 10px;gap:10px}.gc>span{display:grid!important;grid-template-columns:minmax(0,1fr) auto;column-gap:10px;align-items:center;flex:1}
.gc img,.gc .ph{width:30px;height:40px}.gc .n{font-size:14px}.gc .v{font-size:17px;grid-row:1/3;grid-column:2;text-align:right}.gc .s{display:block;font-size:11px}
.two{gap:0}.list{margin-top:12px}.lh{padding:11px 12px;gap:6px}.lh h2{font-size:16px}.lh .r{margin-left:0;width:100%;justify-content:space-between}
.tools{padding:0 12px 8px}.seg button{padding:5px 7px;font-size:10px}.lth{padding:5px 12px}
.row{grid-template-columns:18px 34px minmax(0,1fr) auto;gap:8px;padding:8px 12px}.av,.av img,.av .ph{width:34px;height:34px}.row .nm{font-size:14px}.row .ds{font-size:11px}.row .vv{font-size:13px}
.tours{display:grid;grid-template-columns:minmax(0,1fr);gap:8px}
.evs{gap:8px}.ev{min-width:0;flex:1 1 100%;padding:10px 12px}
#cv{height:190px}details.how{font-size:12px}
.kpi #k3p{display:block;font-size:10.5px;margin-top:3px}.sbox{padding:0 12px 10px}.sres{left:12px;right:12px}
.hr{grid-template-columns:96px minmax(0,1fr) 52px;gap:8px;font-size:12px}.hr .hb{height:13px}.foot{font-size:11px}
}
.ott{margin-top:6px}.oth,.otr{display:grid;grid-template-columns:26px minmax(0,1fr) 110px 110px 120px;gap:10px;align-items:center;padding:9px 6px}
.oth{font:700 11px "Barlow Condensed",sans-serif;letter-spacing:.09em;color:var(--muted);border-bottom:1px solid var(--line);padding-top:4px}.oth span,.otr .c{text-align:right;white-space:nowrap}
.otr{border-bottom:1px solid var(--line);text-decoration:none;color:inherit}.otr:hover{background:#14141e}.otr .rk{font:700 15px "Barlow Condensed",sans-serif;color:var(--muted);text-align:center}
.otr .t{display:flex;gap:10px;align-items:center;min-width:0}.otr .t img,.otr .t .ph{width:30px;height:40px;object-fit:cover;border-radius:3px;flex:none}
.otr .n{font-weight:700;line-height:1.2;overflow:hidden;overflow-wrap:anywhere;min-width:0}.otr .m{color:var(--muted);font-size:12px;overflow:hidden;overflow-wrap:anywhere;min-width:0}
.otr .c{font:700 18px "Barlow Condensed",sans-serif;white-space:nowrap}.otr .c.mu{color:var(--muted);font-weight:500}.otr .c.lv{color:#ff4d5e}
.otr .pill{display:inline-block;font:700 10px "Barlow Condensed",sans-serif;letter-spacing:.08em;padding:1px 5px;margin-right:6px;vertical-align:1px}.pill.l{background:#ff4d5e;color:#fff}.pill.k{background:var(--lime);color:#0b0b12}.pill.e{border:1px solid var(--line);color:var(--muted)}
.otgrid{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:26px;align-items:start}
.osh{font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.1em;color:var(--muted);margin:4px 0 2px}
.otside{border-left:1px solid var(--line);padding-left:22px}.otside .osh{border-bottom:1px solid var(--line);padding-bottom:7px}.otside .osh+.osr{border-top:0}
.osr{display:flex;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line);text-decoration:none;color:inherit;min-width:0}.osr:hover{background:#14141e}
.osr img,.osr .ph{width:24px;height:32px;object-fit:cover;border-radius:3px;flex:none}.osr .x{min-width:0;flex:1}
.osr .n{font-weight:700;font-size:14px;line-height:1.2;overflow:hidden;overflow-wrap:anywhere;min-width:0}.osr .m{color:var(--muted);font-size:12px;overflow:hidden;overflow-wrap:anywhere;min-width:0}
.osr .v{font:700 15px "Barlow Condensed",sans-serif;white-space:nowrap;text-align:right}.osr .v small{display:block;font:500 10px "Barlow Condensed",sans-serif;letter-spacing:.06em;color:var(--muted)}
.otside .gap{height:18px}.otside .empty{padding:10px 0;color:var(--muted);font-size:13px}
@media(max-width:1000px){.otgrid{grid-template-columns:minmax(0,1fr);gap:18px}.otside{border-left:0;padding-left:0}}
.otr.nos{opacity:.55}.otr .mnow{display:none}.oth i{font-style:normal}.oth .sm{display:none}
@media(max-width:640px){.oth,.otr{grid-template-columns:20px minmax(0,1fr) 78px;gap:8px;padding:9px 2px}.oth .w,.otr .w{display:none}.otr .mnow{display:inline}.otr .c{font-size:16px}.otr .m{white-space:normal}.oth .sm{display:inline}.oth .lg{display:none}}
.otchips{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 12px}.otchips a{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:#14141e;padding:6px 10px;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.05em;text-decoration:none;color:var(--ink)}.otchips a.tk{background:var(--lime);color:#0b0b12;border-color:var(--lime)}.otchips a i{width:7px;height:7px;border-radius:50%;background:#ff4d5e;display:inline-block}
.otg{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:10px}.otg a{display:flex;gap:10px;align-items:center;border:1px solid var(--line);background:#14141e;padding:10px;text-decoration:none;color:inherit;min-width:0}.otg a:hover{border-color:var(--lime)}
.otg img,.otg .ph{width:36px;height:48px;object-fit:cover;border-radius:3px;flex:none;background:#1a1a26}.otg .n{font-weight:700;line-height:1.2}.otg .m{color:var(--muted);font-size:12px}.otg .v{margin-left:auto;text-align:right;font:700 20px "Barlow Condensed",sans-serif;white-space:nowrap}.otg .v small{display:block;font:500 11px "Barlow",sans-serif;color:var(--muted)}
.otg .lvb{display:inline-block;background:#ff4d5e;color:#fff;font:700 10px "Barlow Condensed",sans-serif;letter-spacing:.08em;padding:0 5px;margin-right:5px}.otmore{color:var(--muted);font-size:12px;margin-top:10px}.otmore a{color:var(--muted)}
</style></head><body>
<div class="top"><div class="in"><a class="brand" href="__HOME__">__BRAND__</a><span class="beta" title="Under testing: numbers may be incomplete or change">BETA</span><span class="rg" id="rg"></span><span class="upd"><span class="dot"></span><span>UPDATED </span><b id="upd">-</b></span><button class="sbtn" id="sbtn" aria-label="Search streamers"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg></button></div>
<div class="sbox" id="sbox"><input id="gs" type="search" placeholder="Search channels, live streams, videos or games" autocomplete="off"><div class="sres" id="sres"></div></div>
<nav class="secnav" id="secnav"></nav></div>
<div class="wrap">
<div class="crumb" id="crumb"></div>
<h1 id="h1"></h1><p class="intro" id="intro"></p>__PASTBTN__<div id="g6cd" style="display:none"></div>__EVBANNER__
<div class="hero" id="hero"><div class="kpis">
 <div class="kpi main"><div class="k" id="k1l">Watching now</div><div class="v mono" id="k1">-</div><div class="bar" id="pbar"></div><div class="leg" id="pleg"></div><button class="btn shr" data-share="now">SHARE</button></div>
 <div class="kpi"><div class="k">Live channels</div><div class="v mono" id="k2">-</div><div class="s" id="k2s">streaming right now</div></div>
 <div class="kpi"><div class="k">Peak, last 24 hours</div><div class="v mono" id="k3">-</div><div class="s" id="k3s"></div><div class="s" id="k3p"></div></div>
 <div class="kpi hwk"><div class="k">Hours watched, last 24 hours</div><div class="v mono" id="k4">-</div><div class="s" id="k4s"></div></div>
 </div>
 <div class="gcard" id="gcardw"><div class="gh"><div><h2>Where the streamers are from</h2><div class="gsub">Viewers by the streamer's country. Grey: no located streamer live.</div></div><a class="btn" href="/map" style="text-decoration:none">OPEN MAP</a></div><iframe id="gframe" title="World map of live viewers" loading="lazy"></iframe></div>
</div>
__ASKBOX__<div id="evwrap"></div>
<div class="card" id="otcard" style="display:none"><div class="head"><div><div class="lbl">Esports</div><h2>Tournaments</h2><div class="sub" id="ots"></div></div></div>
<div class="otgrid"><div><div class="osh" id="otah"></div><div class="ott" id="ott"></div><div class="otmore" id="otmore"></div></div><aside class="otside" id="otside"></aside></div></div>
<div class="hbar" id="hbar"><div><div class="lbl">Today</div><h2 id="hbt">Top today</h2></div><div class="qf" id="qf"></div><label class="hsel"><span>Category</span><select id="hcat"><option value="">All categories</option></select></label><a class="hopen" id="hopen" style="display:none"></a><div class="pulse" id="pulse" style="display:none"></div></div>
<div class="hcs" id="hcs"></div>
__PASTEV__
<div class="card" id="histcard" style="display:none"><div class="head"><div><div class="lbl" id="hl">Past events</div><h2 id="hh">Peak viewers of past tournaments</h2><div class="sub">Highest number watching at once, official broadcast plus co-streams.</div></div><button class="btn" data-share="hist">SHARE</button></div><div class="hchart"><canvas id="hc"></canvas></div></div>
<div class="card" id="secard"><div class="head"><div><div class="lbl">Sections</div><h2>What people are watching</h2><div class="sub">Viewers right now in each section. Tap one to open it.</div></div><button class="btn" data-share="sections">SHARE</button></div><div class="secs" id="secs"></div></div>
<div class="card" id="gcard"><div class="head"><div><div class="lbl" id="gl">Games</div><h2 id="gh">Games live now</h2><div class="sub">Tap one for its streams and top streamers.</div></div><button class="btn" data-share="cats">SHARE</button></div><div class="grid" id="grid"></div><button class="more gmore" id="gmore"></button></div>
<div class="two">
 <div class="list"><div class="lh"><span class="dot"></span><h2>Top live streams</h2><div class="r"><div class="seg" id="plat"></div><button class="btn" data-share="live">SHARE</button></div></div>
  <div class="lth"><span>STREAM</span><span>WATCHING NOW</span></div><div id="live"></div><button class="more" id="lmore"></button></div>
 <div class="list"><div class="lh"><h2 id="bh">Top streamers today</h2><div class="r"><div class="seg" id="per"></div><button class="btn" data-share="board">SHARE</button></div></div>
  <div class="lth"><span>STREAMER</span><span id="bm">HOURS WATCHED</span></div><div id="board"></div><button class="more" id="bmore"></button><a class="more" id="rlink"></a></div>
</div>
<div class="card" id="tourcard"><div class="head"><div><div class="lbl">Esports</div><h2 id="th">Tournaments live now</h2><div class="sub">Official broadcasts and co-streams added together per tournament.</div></div><button class="btn" data-share="tours">SHARE</button></div><div class="tours" id="tours"></div></div>
<div class="card"><div class="head"><div><div class="lbl">Over time</div><h2 id="ch">Day by day</h2><div class="sub" id="chs"></div></div><div style="display:flex;gap:6px"><div class="seg" id="cmode"></div><button class="btn" data-share="chart">SHARE</button></div></div><canvas id="cv"></canvas></div>
<div class="card" id="monthcard" style="display:none"><div class="head"><div><div class="lbl">By month</div><h2 id="monh">Month by month</h2><div class="sub" id="mons"></div></div></div><div class="mtw"><table class="mtab"><thead><tr><th class="l">Month</th><th>Avg. watching</th><th>Gain</th><th>% gain</th><th>Peak</th><th class="hide">Hours watched</th></tr></thead><tbody id="monb"></tbody></table></div></div>
<details class="how"><summary>How these numbers are counted</summary><div id="note"></div></details>
<div class="foot"><span>Unofficial live streaming rankings by __BRAND__. Not affiliated with YouTube, Kick, Twitch or any publisher.</span><span>__SOCIAL__</span></div>
</div>
<div class="modal" id="modal"><div class="mbox"><div class="head"><h2>Share</h2><button class="btn ghost" id="mclose">CLOSE</button></div>
 <img id="mimg" alt="Share card"><div class="mrow"><button class="btn" id="mig">INSTAGRAM</button><button class="btn" id="mxb">X</button><button class="btn ghost" id="mdl">DOWNLOAD</button><button class="btn ghost" id="mcp">COPY LINK</button></div><div id="mhint"></div></div></div>
<script>
const CAT=__CAT__,CATNAME=__CATNAME__,SEC=__SEC__,REGION=__REGION__,SECTIONS=__SECTIONS__,GL=REGION==='global',RP=GL?'/global':'/india';
const SITE=__SITEURL__,PATH=RP+(CAT?'/c/'+CAT:SEC?'/s/'+SEC:''),PAGEURL=SITE+PATH;
const NAMES={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'},COL={youtube:'#ff4d5e',kick:'#53fc18',twitch:'#a970ff',tiktok:'#ff2a6d'};
const SECNAME=Object.fromEntries(SECTIONS),WHERE=GL?'worldwide':'in India';
let D=null,cmode='days',OPEN=null,per='today',sort='hw',plat='all',bplat='all',q='',lAll=false,bAll=false,LOGOS=true;
const _H={};function setH(id,h){const e=document.getElementById(id);if(e&&_H[id]!==h){_H[id]=h;e.innerHTML=h}}
const RM=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
// numbers count to their new value instead of jumping
const TW={};function tw(id,v,f){const e=document.getElementById(id);if(!e)return;v=+v||0;const o=TW[id];TW[id]=v;if(o===undefined||RM||o===v){e.textContent=f(v);return}
 const t0=performance.now(),st=t=>{if(TW[id]!==v)return;const k=Math.min(1,(t-t0)/700),q=1-Math.pow(1-k,3);e.textContent=f(o+(v-o)*q);if(k<1)requestAnimationFrame(st)};requestAnimationFrame(st)}
// list rows glide to their new rank instead of jumping (FLIP)
function flipH(id,h){const e=document.getElementById(id);if(!e||_H[id]===h)return;const pos={};e.querySelectorAll('[data-k]').forEach(r=>pos[r.dataset.k]=r.getBoundingClientRect().top);setH(id,h);if(RM)return;
 e.querySelectorAll('[data-k]').forEach(r=>{const p=pos[r.dataset.k];if(p===undefined){if(Object.keys(pos).length)r.animate([{opacity:0},{opacity:1}],{duration:450});return}
  const d=p-r.getBoundingClientRect().top;if(Math.abs(d)>1)r.animate([{transform:`translateY(${d}px)`},{transform:'none'}],{duration:550,easing:'cubic-bezier(.2,.8,.2,1)'})})}
function setT(id,t){const e=document.getElementById(id);if(e&&e.textContent!==t)e.textContent=t}
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>{n=+n||0;return n>=1e9?(n/1e9).toFixed(2)+'B':n>=1e7?(n/1e6).toFixed(1)+'M':n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e4?(n/1e3).toFixed(1)+'K':Math.round(n).toLocaleString('en-IN')};
const full=n=>Math.round(+n||0).toLocaleString(location.pathname.startsWith('/india')?'en-IN':'en-US');   // worldwide pages: 7,079,086; India: 70,79,086
const ist=(ts,o)=>new Date(ts*1000).toLocaleString('en-IN',Object.assign({timeZone:'Asia/Kolkata'},o));
const CZ=location.pathname.startsWith('/india')?{tz:'Asia/Kolkata',lb:'IST',loc:'en-IN'}:{tz:'America/Chicago',lb:'CT',loc:'en-US'};   // share cards: Central Time on worldwide pages, IST on India
const ctm=(ts,o)=>new Date(ts*1000).toLocaleString(CZ.loc,Object.assign({timeZone:CZ.tz},o));
const when=ts=>ts?ist(ts,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})+' IST':'';
const ago=ts=>{const s=Date.now()/1000-ts;return s<120?'just now':s<3600?Math.round(s/60)+' min ago':s<86400?Math.round(s/3600)+' h ago':Math.round(s/86400)+' d ago'};
const CU=sl=>RP+'/c/'+sl,SU=k=>RP+'/s/'+k,HOME=GL?'/global':'/india';
const ini=s=>esc(String(s||'?').replace(/[^A-Za-z0-9]/g,'').slice(0,2).toUpperCase()||'?');
const HUE=g=>{let h=0;for(const ch of String(g))h=(h*31+ch.charCodeAt(0))%360;return `hsl(${h} 70% 62%)`};
const PER={today:'last 24 hours','7d':'last 7 days','30d':'last 30 days'},PERB={today:'today','7d':'last 7 days','30d':'last 30 days'};
const SCOPE=()=>(CAT?CATNAME:SEC?SECNAME[SEC]:'Live streaming')+' '+WHERE;
const ICON={overview:'<path d="M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z"/>',gaming:'<path d="M6 11h4M8 9v4M15 12h.01M18 10h.01M17.3 5H6.7a4 4 0 0 0-4 3.6L2 15a3 3 0 0 0 5.2 2L9 15h6l1.8 2a3 3 0 0 0 5.2-2l-.7-6.4A4 4 0 0 0 17.3 5z"/>',
 esports:'<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/>',irl:'<path d="M12 21s-6-5.3-6-11a6 6 0 0 1 12 0c0 5.7-6 11-6 11z"/><circle cx="12" cy="10" r="2"/>',
 'just-chatting':'<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',news:'<path d="M4 5h13v14H6a2 2 0 0 1-2-2zM17 9h3v8a2 2 0 0 1-2 2M7 8h7M7 11h7M7 14h4"/>',
 music:'<path d="M9 18V6l11-2v12M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z"/>',sports:'<circle cx="12" cy="12" r="9"/><path d="M12 3a15 15 0 0 1 0 18M3 12h18"/>',
 devotional:'<path d="M12 3c1.5 2.5 3 4 3 6a3 3 0 0 1-6 0c0-2 1.5-3.5 3-6zM4 15h16l-2 5H6z"/>',podcasts:'<path d="M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/>',other:'<path d="M4 6h16v10H4zM9 20h6M12 16v4"/>',cricket:'<path d="M14.5 3.5l6 6-9.5 9.5-3-3zM8 16l-4.5 4.5M5 13l3 3"/><circle cx="17.5" cy="17.5" r="2.5"/>',
 football:'<circle cx="12" cy="12" r="9"/><path d="M12 7l4 3-1.5 4.5h-5L8 10zM12 7V3M16 10l4-1M14.5 14.5l2.5 3.5M9.5 14.5L7 18M8 10L4 9"/>',
 target:'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>',
 bolt:'<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
 dice:'<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="1.2"/><circle cx="16" cy="8" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="8" cy="16" r="1.2"/><circle cx="16" cy="16" r="1.2"/>',
 broadcast:'<circle cx="12" cy="12" r="2"/><path d="M8.5 15.5a5 5 0 0 1 0-7M15.5 8.5a5 5 0 0 1 0 7M5.6 18.4a9 9 0 0 1 0-12.8M18.4 5.6a9 9 0 0 1 0 12.8"/>',
 rank:'<path d="M5 21V10h4v11M10 21V4h4v17M15 21v-7h4v7"/>',globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>'};
const svg=(k,s)=>`<svg viewBox="0 0 24 24" width="${s||18}" height="${s||18}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICON[k]||ICON.other}</svg>`;
function imgErr(i){if(!i.dataset.r&&i.dataset.sid){i.dataset.r=1;i.src='/api/logo?sid='+encodeURIComponent(i.dataset.sid)}else{const s=document.createElement('span');s.className='ph';s.textContent=i.dataset.ini||'';i.replaceWith(s)}}
const av=x=>`<span class="av">${x.logo||x.sid?`<img src="${esc(x.logo||('/api/logo?sid='+encodeURIComponent(x.sid)))}" alt="" loading="lazy" referrerpolicy="no-referrer" data-sid="${esc(x.logo?x.sid||'':'')}" data-ini="${ini(x.name)}" onerror="imgErr(this)">`:`<span class="ph">${ini(x.name)}</span>`}</span>`;
const CICON=g=>{const l=String(g).toLowerCase();return /slot|casino|poker|roulette|gambl|blackjack/.test(l)&&!/chat/.test(l)?'dice':/chat/.test(l)?'just-chatting':/cricket/.test(l)?'cricket':/football|fifa|fc\b|soccer/.test(l)?'football':/call of duty|cod|warzone|shoot|battle/.test(l)?'target':
 l==='news'?'news':l==='music'?'music':l==='devotional'?'devotional':/podcast/.test(l)?'podcasts':l==='irl'?'irl':/chatting/.test(l)?'just-chatting':/sport|kabaddi|tennis|basketball/.test(l)?'sports':l==='other'?'broadcast':/tournament/.test(l)?'esports':'gaming'};
const PAL2=[['#b6f23a','#5fb31f'],['#a58bff','#6b4fe0'],['#4cc9f0','#2a7fd4'],['#ffd23f','#f08c00'],['#ff8a9a','#e0405a'],['#53fc18','#1fae5b'],['#ff9f5a','#e0602a']];
const art=(g,a,cls)=>{let h=0;for(const ch of String(g))h=(h*31+ch.charCodeAt(0))%PAL2.length;
 const ic=`<span class="${cls||''} ph ic" style="--c1:${PAL2[h][0]};--c2:${PAL2[h][1]}${a?';display:none':''}" title="${esc(g)}">${svg(CICON(g),24)}</span>`;
 // a cover that fails to load falls back to the icon tile instead of a broken image
 return a?`<img class="${cls||''}" src="${esc(a)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.display='none';this.nextElementSibling.style.display='grid'">${ic}`:ic};
function seg(id,opts,cur,on){const e=document.getElementById(id);setH(id,opts.map(([v,l])=>`<button data-v="${v}" class="${v===cur?'on':''}">${l}</button>`).join(''));e.onclick=ev=>{const b=ev.target.closest('button');if(b)on(b.dataset.v)}}
{const tail=CAT?'/c/'+CAT:SEC?'/s/'+SEC:'';setH('rg',`<a href="/global${tail}" class="${GL?'on':''}">GLOBAL</a><a href="/india${tail}" class="${GL?'':'on'}">INDIA</a>`)}
if(CAT==='gta-6'&&Date.now()<Date.UTC(2026,10,18,10)){const el=document.getElementById('g6cd'),T=new Date(2026,10,19,0,0,0).getTime();   // no countdown once it's out   // midnight 19 Nov, local time
 el.style.cssText='display:block;margin:6px 0 16px;padding:16px 18px;border:1px solid rgba(255,45,120,.5);background:linear-gradient(135deg,rgba(255,45,120,.18),rgba(124,92,255,.12))';
 const tick=()=>{let s=Math.max(0,Math.floor((T-Date.now())/1000));const d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60),c=s%60,b=(v,l)=>`<span style="display:inline-block;min-width:64px;text-align:center"><b style="display:block;font:700 40px 'Barlow Condensed',sans-serif;line-height:1">${String(v).padStart(2,'0')}</b><span style="font:600 11px 'Barlow Condensed',sans-serif;letter-spacing:.1em;color:#c9c8da">${l}</span></span>`;
  el.innerHTML=s?`<div style="font:700 13px 'Barlow Condensed',sans-serif;letter-spacing:.12em;color:#ff7aa8">GTA 6 LAUNCHES IN</div><div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${b(d,'DAYS')}${b(h,'HOURS')}${b(m,'MINUTES')}${b(c,'SECONDS')}</div><div style="color:#c9c8da;font-size:13px;margin-top:6px">19 November 2026, midnight your time (PS5 and Xbox Series X|S)</div>`
   :`<div style="font:700 22px 'Barlow Condensed',sans-serif;color:#ff7aa8">GTA 6 IS OUT</div><div style="color:#c9c8da;font-size:13px">Every GTA 6 stream on YouTube, Kick, Twitch and TikTok, live below.</div>`};
 tick();setInterval(tick,1000)}
setH('crumb',`<a href="${HOME}">${GL?'WORLDWIDE':'INDIA'}</a>`+(SEC||CAT?` / ${SEC?esc(SECNAME[SEC].toUpperCase()):''}${CAT?esc(CATNAME.toUpperCase()):''}`:' / OVERVIEW'));
setH('h1',CAT?`<em>${esc(CATNAME)}</em> live ${WHERE}`:SEC?`<em>${esc(SECNAME[SEC])}</em> live ${WHERE}`:GL?`Live streaming <em>worldwide</em>, right now`:`Live streaming <em>in India</em>, right now`);
setT('intro','YouTube, Kick, Twitch and TikTok, updated every 2 seconds.');
document.getElementById('secard').style.display='none';
if(GL&&!CAT&&!SEC){if(window.innerWidth<640){const g=document.getElementById('gcardw');g.style.marginTop='12px';document.getElementById('hcs').after(g)}setTimeout(()=>{document.getElementById('gframe').src='/map?embed=1'},1200)}else{document.getElementById('gcardw').remove();document.getElementById('hero').classList.add('noglobe')}
{const sb=document.getElementById('sbox'),gs=document.getElementById('gs'),sr=document.getElementById('sres');let st=null,sq='',SK='all',SW='',SP='relevance',SF=false;
 // YouTube-style search (owner, 23 Dec): chips All / Channels / Live / Videos / Shorts / Recently uploaded, Filters with
 // Upload date and Prioritize (YouTube's own menus since Jan 2026), channels ranked by match and size, no throwaway accounts
 document.getElementById('sbtn').onclick=()=>{const on=sb.classList.toggle('on');document.getElementById('sbtn').classList.toggle('on',on);if(on)gs.focus()};
 document.addEventListener('keydown',e=>{if(e.key==='/'&&document.activeElement.tagName!=='INPUT'){e.preventDefault();sb.classList.add('on');gs.focus()}if(e.key==='Escape'){sb.classList.remove('on');sr.innerHTML=''}});
 const PF={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'};
 const CH=[['all','All'],['channels','Channels'],['live','Live'],['videos','Videos'],['shorts','Shorts'],['recent','Recently uploaded']];
 const WH=[['','Any time'],['today','Today'],['week','This week'],['month','This month'],['year','This year']];
 const bar=()=>`<div class="schips">${CH.map(([k,l])=>`<button data-k="${k}" class="${k===SK?'on':''}">${l}</button>`).join('')}<button data-f="1" class="flt${SF||SW||SP!=='relevance'?' on':''}">Filters</button></div>`+
  (SF?`<div class="sfp"><div><b>UPLOAD DATE</b>${WH.map(([k,l])=>`<button data-w="${k}" class="${k===SW?'on':''}">${l}</button>`).join('')}</div><div><b>PRIORITIZE</b>${[['relevance','Relevance'],['popularity','Popularity']].map(([k,l])=>`<button data-p="${k}" class="${k===SP?'on':''}">${l}</button>`).join('')}</div></div>`:'');
 sr.addEventListener('click',e=>{const b=e.target.closest('.schips button,.sfp button,[data-more]');if(!b)return;e.preventDefault();
  if(b.dataset.f)SF=!SF;else if(b.dataset.k!==undefined)SK=b.dataset.k;else if(b.dataset.w!==undefined)SW=b.dataset.w;else if(b.dataset.p)SP=b.dataset.p;else if(b.dataset.more)SK=b.dataset.more;
  run(true)});
 const chRow=x=>`<a class="row" href="${RP}/ch/${encodeURIComponent(x.sid)}"><span></span>${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${PF[x.platform]||''}</span>${x.now?' <span class="lv">LIVE</span>':''}</div><div class="ds">${[x.subs?fmt(x.subs)+(x.platform==='youtube'?' subscribers':' followers'):'',x.hours?fmt(x.hours)+' hours watched':'',x.game?esc(x.game):''].filter(Boolean).join(' · ')}</div>${x.now?`<div class="ds">${full(x.now)} watching now</div>`:x.by==='title'&&x.title?`<div class="ds" style="color:var(--ink)">${esc(x.title)}</div>`:x.last_live?`<div class="ds">Last live ${ago(x.last_live)}</div>`:''}</span><span class="vv">${x.now?full(x.now)+'<small>watching</small>':x.peak?fmt(x.peak)+'<small>best peak</small>':''}</span></a>`;
 const vRow=x=>`<a class="vrow" href="${RP}/v/${encodeURIComponent(x.vid)}"><span class="th">${x.thumb?`<img src="${esc(x.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">`:av({sid:x.sid,name:x.channel,logo:x.logo})}${x.now?'<i>LIVE</i>':x.short?'<i style="background:#7c5cff">SHORT</i>':x.live?'<i style="background:#3a3950">STREAM</i>':''}</span><span style="min-width:0"><div class="vt">${esc(x.title)}</div><div class="ds">${esc(x.channel)}${PF[x.platform]?' · '+PF[x.platform]:''}${x.ts?' · '+ago(x.ts):''}</div></span><span class="vv">${x.now?full(x.now)+'<small>watching</small>':x.views?fmt(x.views)+'<small>views</small>':x.peak?fmt(x.peak)+'<small>live peak</small>':''}</span></a>`;
 const tmeta=t=>[t.status==='predict'?'<b style="color:var(--lime,#b6f23a)">PLAY NOW · FREE</b>':t.status==='locked'?'PICKS LOCKED · SEE RESULTS':t.status==='tracked'?'<b style="color:var(--lime,#b6f23a)">TRACKED</b>':t.status==='upcoming'?'UPCOMING':t.status==='ended'?'ENDED':'ON NOW',esc(t.game||''),t.start?new Date(t.start+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'})+(t.end&&t.end!==t.start?' to '+new Date(t.end+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'}):''):''].filter(Boolean).join(' · ');
 const more=(k,l)=>`<a class="smore" href="#" data-more="${k}">${l}</a>`;
 async function run(keep){const v=gs.value.trim();sq=v;if(v.length<2){sr.innerHTML='';return}
  const key=v+'|'+SK+'|'+SW+'|'+SP;run.k=key;
  try{const j=await (await fetch(`/api/search?region=${REGION}&type=${SK}&when=${SW}&prio=${SP}&q=${encodeURIComponent(v)}`)).json();if(run.k!==key)return;
   const C=j.channels||[],G=j.categories||[],TT=j.tournaments||[],V=j.videos||[],L=j.live||[];let h='';
   if(SK==='all'){
    const TH=TT.length?`<div class="h">TOURNAMENTS</div>`+TT.map(t=>`<a class="gc" href="${esc(t.url)}">${art(t.game,t.art)}<span class="n">${esc(t.name)}<small style="display:block;font-weight:500;font-size:12px;color:var(--muted,#8d8ca3);margin-top:2px">${tmeta(t)}</small></span></a>`).join(''):'';
    const GH=G.length?`<div class="h">GAMES & CATEGORIES</div>`+G.map(g=>`<a class="gc" href="${CU(esc(g.slug))}">${art(g.game,g.art)}<span class="n">${esc(g.game)}</span></a>`).join(''):'';
    const top=C.filter(x=>x.by==='name').slice(0,6),ids=new Set(top.map(x=>x.sid));
    const CHH=top.length?`<div class="h">CHANNELS</div>`+top.map(chRow).join('')+(C.length>top.length||top.length>=6?more('channels','All channels'):''):'';
    const LV=L.filter(x=>!ids.has(x.sid)).slice(0,4);
    const LH=LV.length?`<div class="h">LIVE NOW</div>`+LV.map(chRow).join('')+more('live','All live'):'';
    const VH=V.length?`<div class="h">VIDEOS</div>`+V.slice(0,6).map(vRow).join('')+more('videos','All videos'):'';
    h=TH+GH+(j.strong?CHH+LH+VH:LH+VH+CHH);
   }else if(SK==='channels'){h=C.length?C.map(chRow).join(''):''}
   else if(SK==='live'){h=(L.length?`<div class="h">CHANNELS LIVE NOW</div>`+L.map(chRow).join(''):'')+(V.length?`<div class="h">LIVE STREAMS</div>`+V.map(vRow).join(''):'')}
   else{h=V.map(vRow).join('')}
   sr.innerHTML=bar()+(h||`<div class="empty" id="snone">Nothing ${({all:'',channels:'among channels ',live:'live ',videos:'among videos ',shorts:'among Shorts ',recent:'uploaded recently '})[SK]}matching "${esc(v)}" ${WHERE} yet.</div>`);
   // channels this site hasn't seen live, from YouTube, Twitch and Kick: only when few real ones matched, and only real
   // channels (1,000+ subscribers; the exact name 100+), biggest first
   if(v.length>=3&&(SK==='all'||SK==='channels')&&(j.strong||0)<3){const y=await (await fetch('/api/lookup?q='+encodeURIComponent(v))).json();if(run.k!==key)return;
    const shown=new Set(C.map(x=>x.sid));let add='';
    for(const [pl,lab] of [['youtube','MORE ON YOUTUBE'],['twitch','MORE ON TWITCH'],['kick','MORE ON KICK']]){
     const Y=(y[pl]||[]).filter(x=>!shown.has(x.sid));if(!Y.length)continue;Y.forEach(x=>shown.add(x.sid));
     add+=`<div class="h">${lab}</div>`+Y.map(x=>`<a class="row" href="${RP}/ch/${encodeURIComponent(x.sid)}"><span></span>${av({...x,platform:pl})}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${PF[pl]||''}</span>${x.live?' <span class="lv">LIVE</span>':''}</div><div class="ds">${esc([x.handle&&x.handle!==x.name?x.handle:'',x.subs?fmt(x.subs)+' subscribers':x.subs_text].filter(Boolean).join(' · '))}</div></span><span class="vv"></span></a>`).join('')}
    if(add){const n=document.getElementById('snone');if(n)n.remove();sr.insertAdjacentHTML('beforeend',add)}}
  }catch(e){}}
 gs.oninput=()=>{clearTimeout(st);st=setTimeout(()=>run(),250)};
 gs.addEventListener('keydown',e=>{if(e.key==='Enter'){clearTimeout(st);run()}})}
if(CAT)document.getElementById('gcard').style.display='none';
if(!CAT&&!SEC)document.querySelector('.two').style.display='none';
// Home: five-row cards for today (live now, streamers, channels, trending videos, moments), filtered by one category
const HM={slug:CAT||'',j:null,m:null,open:{},key:''},TOPICS=__TOPICS__,ALLG=__ALLG__;
// HM.slug: '' (everything), a game slug, or 't:<YouTube category>'
const hTopic=()=>HM.slug.startsWith('t:')?HM.slug.slice(2):'';
const hGame=()=>{const sl=HM.slug;if(!sl||hTopic())return '';return CAT?CATNAME:(((D&&D.categories)||[]).find(g=>g.slug===sl)||{}).game||(HM.gname||'')};
async function homeLoad(){const sl=HM.slug,tp=hTopic(),gn=hGame();
 try{const [a,b]=await Promise.all([fetch('/api/home?region='+REGION+(tp?'&topic='+encodeURIComponent(tp):sl?'&cat='+encodeURIComponent(sl):'')).then(r=>r.json()),
   fetch('/api/moments?region='+REGION+'&period=today&sort=views'+(gn?'&game='+encodeURIComponent(gn):'')).then(r=>r.json())]);
  if(sl!==HM.slug)return;if(a.building){clearTimeout(HM.t);HM.t=setTimeout(homeLoad,4000)}if(!a.building||a.have)HM.j=a;HM.m=b;renderHome()}catch(e){}}
function hcard(id,title,cap,L,fn,empty,link){const n=L.length,o=HM.open[id],show=o?L.slice(0,50):L.slice(0,5);
 // "See all" scrolls inside the card, so the cards next to it keep their size
 return `<div class="list${o?' open':''}"><div class="lh"><h2>${title}</h2>${link?`<div class="r"><a class="hopen" href="${link}">ALL</a></div>`:''}<div class="cap">${cap}</div></div><div class="hrows">${show.map(fn).join('')||`<div class="empty">${empty}</div>`}</div>${n>5?`<button class="more" data-hm="${id}">${o?'Show top 5':'See all '+Math.min(n,50)}</button>`:''}</div>`}
// The overview's six cards (owner, 25 Nov): live now first (real time is the edge), streamers today, rising today,
// watch parties, games & categories, YouTube today (views / subscribers / trending in one card). Rank arrows on every
// card, a platform filter, World / India, a pulse line, and a trophy on rows that beat their own best day.
HM.plat=HM.plat||'all';HM.yt=HM.yt||'views';
const pbBadge=x=>x.pb?`<span class="pbb" title="New personal best (best day before: ${fmt(x.was)})">&#127942;</span>`:'';
const pfOk=x=>HM.plat==='all'||x.platform===HM.plat;
// place now vs 30 minutes ago among the same rows (NEW when it wasn't live then)
function arrows30(L,val,prev){const P=L.filter(x=>prev(x)!=null).slice().sort((a,b)=>prev(b)-prev(a)),pr=new Map(P.map((x,i)=>[x,i+1]));
 return L.map((x,i)=>({...x,delta:pr.has(x)?pr.get(x)-(i+1):null}))}
function pulse(){const el=document.getElementById('pulse');if(!el)return;const P=D.platforms||[],tot=P.reduce((a,p)=>a+p.viewers,0);
 if(!tot){el.style.display='none';return}el.style.display='';
 const pbs=[...new Map([...(D.board||[]),...(D.live||[])].filter(x=>x.pb).map(x=>[x.sid,x])).values()];
 const W=Math.max((D.kpis||{}).watching||0,tot),S=(D.live_count||0)+(D.twitch_full?Math.max(0,(D.twitch_full.streams||0)-(D.live||[]).filter(x=>x.platform==='twitch').length):0);
 el.innerHTML=`<span><b>${fmt(W)}</b> watching live now</span><span><b>${full(S)}</b> streams</span>`+
  P.map(p=>`<span class="pl"><i style="background:${COL[p.platform]}"></i>${NAMES[p.platform]} <b>${Math.round(100*p.viewers/tot)}%</b></span>`).join('')+
  `<span title="Twitch: every live stream on Twitch${D.twitch_full?'':' (full count pending)'} · YouTube and Kick: the streams this site tracks">&#9432;</span>`+
  (pbs.length?`<button class="pbs" data-share="pb">&#127942; ${pbs.length} NEW PERSONAL BEST${pbs.length>1?'S':''} TODAY · SHARE</button>`:'');
 const b=el.querySelector('[data-share]');if(b)b.onclick=()=>openShare('pb')}
function quick(){const q=document.getElementById('qf');if(!q)return;const here=location.pathname.replace(/^\/(global|india)/,'');
 q.innerHTML=`<div class="seg">${[['all','ALL'],['youtube','YOUTUBE'],['twitch','TWITCH'],['kick','KICK']].map(([v,l])=>`<button data-pf="${v}" class="${HM.plat===v?'on':''}">${l}</button>`).join('')}</div>`+
  `<div class="seg rg"><a href="/global${here}${location.search}" class="${GL?'on':''}">WORLD</a><a href="/india${here}${location.search}" class="${GL?'':'on'}">INDIA</a></div>`;
 q.onclick=e=>{const b=e.target.closest('[data-pf]');if(b){HM.plat=b.dataset.pf;quick();renderHome()}}}
function renderHome(){const box=document.getElementById('hcs');if(!box)return;if(SEC){box.remove();document.getElementById('hbar').remove();return}
 if(CAT||hTopic()){document.getElementById('qf').innerHTML='';document.getElementById('pulse').style.display='none';return renderHomeCat()}
  // the category picker (same as before)
 {const sel=document.getElementById('hcat'),G=[...new Map([...ALLG,...(D.categories||[]).slice(0,150)].map(x=>[x.slug,{slug:x.slug,game:x.game}])).values()].sort((a,b)=>a.game.localeCompare(b.game));
  const opts='<option value="">All categories</option><optgroup label="YouTube categories">'+TOPICS.map(t=>`<option value="t:${esc(t)}">${esc(t)}</option>`).join('')+'</optgroup><optgroup label="Games &amp; streaming categories">'+G.map(x=>`<option value="${esc(x.slug)}">${esc(x.game)}</option>`).join('')+'</optgroup>';
  if(sel._o!==opts){sel.innerHTML=opts;sel._o=opts}sel.value=HM.slug;sel.onchange=()=>{HM.slug=sel.value;HM.gname=sel.selectedOptions[0]?sel.selectedOptions[0].textContent:'';HM.j=HM.m=null;HM.open={};renderHome();homeLoad()};
  document.getElementById('hopen').style.display='none'}
 setT('hbt','Top today');quick();pulse();
 const lm=liveMap(),J=HM.j||{},ld=HM.j?'':'Loading...',chL=c=>`${RP}/ch/${encodeURIComponent(c.sid)}`,PF=x=>`<span class="pf">${NAMES[x.platform]||''}</span>`;
 const R=(i,inner,href,cls)=>`<a class="row${cls?' '+cls:''}" href="${href}"${/^https?:/.test(href)?' target="_blank" rel="noopener"':''}><span class="rk${i<3?' r'+(i+1):''}">${i+1}</span>${inner}</a>`;
 const PL=HM.plat==='all'?'':' on '+NAMES[HM.plat];
 // 1. live now
 const live=arrows30((D.live||[]).filter(pfOk),x=>x.viewers,x=>x.prev);
 // 2. streamers today
 const board=(D.board||[]).filter(pfOk).map(x=>({...x,now:lm[x.sid]||x.now||0})).sort((a,b)=>b.hw-a.hw);
 // 3. rising: watching now against their usual (30-day average) audience
 const rise=arrows30((D.live||[]).filter(x=>pfOk(x)&&x.norm&&x.viewers>=(GL?500:200)&&x.viewers>=1.5*x.norm).map(x=>({...x,ratio:x.viewers/x.norm})).sort((a,b)=>b.ratio-a.ratio),x=>x.ratio,x=>x.prev!=null&&x.norm?x.prev/x.norm:null);
 // 4. watch parties, grouped by what they're watching
 let parties=D.parties||[];
 if(HM.plat!=='all'){const g={};(D.live||[]).filter(x=>pfOk(x)&&x.event).forEach(x=>{const z=g[x.event]=g[x.event]||{event:x.event,kind:x.ekind,viewers:0,streams:0,top:[],prev:0};z.viewers+=x.viewers;z.streams++;z.prev+=x.prev||0;if(z.top.length<4)z.top.push(x)});parties=Object.values(g).sort((a,b)=>b.viewers-a.viewers)}
 const pprev={};(D.live||[]).filter(x=>x.event).forEach(x=>{pprev[x.event]=(pprev[x.event]||0)+(x.prev||0)});
 parties=arrows30(parties,x=>x.viewers,x=>pprev[x.event]||null);
 // 5. games and categories by hours watched today
 let games=(D.games||[]).filter(g=>g.game&&g.game!=='Other'||g.hw>0);
 if(HM.plat!=='all'){const g={};board.forEach(x=>{const z=g[x.game]=g[x.game]||{game:x.game,slug:x.game_slug,hw:0,channels:0};z.hw+=x.hw;z.channels++});games=Object.values(g).sort((a,b)=>b.hw-a.hw).map(z=>({...z,delta:undefined}))}
 // 6. YouTube today
 const yv=J.channels_today||[],ys=J.subs_today||[],yt=(J.trending||[]).map(v=>({...v,vph:v.views/Math.max(1,(Date.now()/1000-v.ts)/3600)})).sort((a,b)=>b.vph-a.vph);
 const cards=[
  hcard('live','Top live now','Most watching at once, right now'+PL+'. Arrows: place 30 minutes ago.',live,(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}${PF(x)}${dl(x.delta)}${pbBadge(x)}</div><div class="ds">${esc(x.game)} · ${esc(x.title)}</div></span><span class="vv">${full(x.viewers)}${x.prev?`<small class="${x.viewers>=x.prev?'up':'dn'}">${x.viewers>=x.prev?'+':''}${Math.round(100*(x.viewers-x.prev)/x.prev)}% 30 min</small>`:''}</span>`,chL(x)),'Nothing live right now.'),
  hcard('board','Top streamers today','Hours watched live in the last 24 hours'+PL+'. Arrows: place yesterday.',board,(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}${PF(x)}${dl(x.delta)}${pbBadge(x)}</div><div class="ds">${x.now?`<span class="lv">LIVE</span>${full(x.now)} · `:''}${esc(x.game)} · peak ${fmt(x.peak)}</div></span><span class="vv">${fmt(x.hw)}h<small>avg ${fmt(x.avg)}</small></span>`,chL(x)),'No streamers recorded today yet.',RP+'/rankings?mode=live'),
  hcard('rise','Rising today','Watching now against their usual audience (30-day average live viewers)'+PL+'.',rise,(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}${PF(x)}${dl(x.delta)}${pbBadge(x)}</div><div class="ds">${full(x.viewers)} watching · usually ${fmt(x.norm)} · ${esc(x.game)}</div></span><span class="vv">${x.ratio>=10?Math.round(x.ratio):x.ratio.toFixed(1)}&times;<small>normal</small></span>`,chL(x)),'Nobody far above their usual audience right now.'),
  hcard('party','Top watch parties now','Streams of the same match or tournament added together'+PL+'.',parties,(g,i)=>R(i,`${g.kind==='esports'?`<span class="av">${art(g.game||g.event,'','')}</span>`:av({logo:(g.top&&g.top[0]||{}).logo,name:g.event})}<span style="min-width:0"><div class="nm">${esc(g.event)}${dl(g.delta)}</div><div class="ds">${g.streams} stream${g.streams>1?'s':''} · ${(g.top||[]).slice(0,3).map(t=>esc(t.name)).join(', ')}</div></span><span class="vv">${fmt(g.viewers)}<small>watching</small></span>`,(g.top&&g.top[0])?chL(g.top[0]):RP),'No watch parties live right now.'),
  hcard('games','Top games & categories today','Hours watched live in the last 24 hours'+PL+'. Arrows: place yesterday.',games,(g,i)=>R(i,`<span class="av">${art(g.game,g.art,'')}</span><span style="min-width:0"><div class="nm">${esc(g.game)}${dl(g.delta)}</div><div class="ds">${g.channels} channel${g.channels>1?'s':''}${g.peak_stream?' · biggest stream '+fmt(g.peak_stream):''}</div></span><span class="vv">${fmt(g.hw)}h<small>watched</small></span>`,g.slug?CU(g.slug):RP),'No games recorded today yet.'),
  hcard('yt',`YouTube today <span class="ytt">${[['views','VIEWS'],['subs','SUBSCRIBERS'],['vids','TRENDING']].map(([v,l])=>`<button data-yt="${v}" class="${HM.yt===v?'on':''}">${l}</button>`).join('')}</span>`,
   HM.yt==='views'?'Channel views gained in the last day (all videos). Arrows: place the day before.':HM.yt==='subs'?'Subscribers gained in the last day. Arrows: place the day before.':'Videos posted in the last 3 days, by views per hour since posting.',
   HM.yt==='views'?yv:HM.yt==='subs'?ys:yt,
   HM.yt==='vids'?(v,i)=>R(i,`<img class="th" src="https://i.ytimg.com/vi/${esc(v.vid)}/mqdefault.jpg" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.visibility='hidden'"><span style="min-width:0"><div class="nm">${esc(v.title)}</div><div class="ds">${esc(v.name)} · ${ago(v.ts)} · ${fmt(v.views)} views${v.short?' · Short':v.live?' · stream':''}</div></span><span class="vv">${fmt(v.vph)}<small>views / hour</small></span>`,(/^[A-Za-z0-9_-]{11}$/.test(v.vid||'')?RP+'/v/'+v.vid:v.url),'v')
   :(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}${dl(x.delta)}</div><div class="ds">${esc([x.topic,x.country==='IN'?'India':''].filter(Boolean).join(' · ')||'YouTube')}${HM.yt==='views'?(x.subs_day?' · '+(x.subs_day>0?'+':'')+fmt(x.subs_day)+' subs':''):(x.views_day?' · +'+fmt(x.views_day)+' views':'')}</div></span><span class="vv">+${fmt(HM.yt==='views'?x.views_day:x.subs_day)}<small>${HM.yt==='views'?'views':'subs'}</small></span>`,chL(x)),
   ld||'Fills in after two daily snapshots of each channel.')];
 const h=cards.join('');if(HM.key!==h){HM.key=h;box.innerHTML=h}
 box.onclick=e=>{const t=e.target.closest('[data-yt]');if(t){e.preventDefault();HM.yt=t.dataset.yt;HM.open.yt=false;renderHome();return}
  const b=e.target.closest('[data-hm]');if(b){HM.open[b.dataset.hm]=!HM.open[b.dataset.hm];renderHome()}};
 if(!HM.j&&!HM._busy){HM._busy=1;homeLoad().finally(()=>{HM._busy=0})}}
function renderHomeCat(){const box=document.getElementById('hcs');if(!box)return;if(SEC){box.remove();document.getElementById('hbar').remove();return}
 const sl=HM.slug,tp=hTopic(),gn=hGame(),lab=tp||gn;
 if(!CAT){const sel=document.getElementById('hcat'),G=[...new Map([...ALLG,...(D.categories||[]).slice(0,150)].map(x=>[x.slug,{slug:x.slug,game:x.game}])).values()].sort((a,b)=>a.game.localeCompare(b.game));
  const opts='<option value="">All categories</option><optgroup label="YouTube categories">'+TOPICS.map(t=>`<option value="t:${esc(t)}">${esc(t)}</option>`).join('')+'</optgroup><optgroup label="Games &amp; streaming categories">'+G.map(x=>`<option value="${esc(x.slug)}">${esc(x.game)}</option>`).join('')+(sl&&!tp&&!G.some(x=>x.slug===sl)?`<option value="${esc(sl)}">${esc(gn||sl)}</option>`:'')+'</optgroup>';
  if(sel._o!==opts){sel.innerHTML=opts;sel._o=opts}sel.value=sl;sel.onchange=()=>{HM.slug=sel.value;HM.gname=sel.selectedOptions[0]?sel.selectedOptions[0].textContent:'';HM.j=HM.m=null;HM.open={};renderHome();homeLoad()};
  const ho=document.getElementById('hopen');ho.style.display=sl?'':'none';
  if(sl){ho.href=tp?RP+'/rankings?mode=channels&platform=youtube&metric=vday&category='+encodeURIComponent(tp)+(GL?'':'&country=IN'):CU(sl);ho.textContent=(tp?'RANK ALL '+tp.toUpperCase()+' CHANNELS':'OPEN '+String(gn).toUpperCase()+' PAGE')+' >'}}
 else document.querySelector('#hbar .hsel').style.display='none';
 setT('hbt',CAT?`${CATNAME}: channels, videos and moments`:lab?`Top today in ${lab}`:'Top today');
 const lm=liveMap(),J=HM.j||{},LS=tp?new Set(J.live_sids||[]):null,keep=x=>tp?LS.has(x.sid):!gn||x.game===gn;
 const M=((HM.m||{}).moments||[]).filter(m=>!tp||LS.has(m.sid));
 const live=(D.live||[]).filter(keep),board=(D.board||[]).filter(keep).map(x=>({...x,now:lm[x.sid]||x.now||0})).sort((a,b)=>b.hw-a.hw);
 const chL=c=>`${RP}/ch/${encodeURIComponent(c.sid)}`,R=(i,inner,href,cls)=>`<a class="row${cls?' '+cls:''}" href="${href}"${/^https?:/.test(href)?' target="_blank" rel="noopener"':''}><span class="rk${i<3?' r'+(i+1):''}">${i+1}</span>${inner}</a>`;
 const ld=HM.j?'':'Loading...',chq=(m,extra)=>RP+'/rankings?mode=channels&platform=youtube&metric='+m+(tp?'&category='+encodeURIComponent(tp):'')+(gn?'&game='+encodeURIComponent(gn):'')+(GL?'':'&country=IN');
 const cards=[];
 const chanCard=()=>hcard('chan','Top YouTube channels today','Channel views gained in the last day (all videos, not only live).',J.channels_today||[],(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span></div><div class="ds">${esc([x.topic,x.country==='IN'?'India':''].filter(Boolean).join(' · ')||NAMES[x.platform]||'')}${x.subs_day?' · '+(x.subs_day>0?'+':'')+fmt(x.subs_day)+' subs':''}</div></span><span class="vv">+${fmt(x.views_day)}<small>views</small></span>`,chL(x)),ld||'Fills in after two daily snapshots of each channel.',chq('vday'));
 const bigCard=()=>{const T=J.channels||[];return hcard('cat','Biggest channels',tp?`YouTube channels in ${esc(tp)}, by subscribers.`:'Channels whose main game is '+esc(gn)+', streamers and uploaders, by subscribers / followers.',T,(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span></div><div class="ds">${NAMES[x.platform]||''}${x.views_day&&x.platform==='youtube'?' · +'+fmt(x.views_day)+' views today':''}</div></span><span class="vv">${x.subs!=null?fmt(x.subs):'-'}<small>${x.platform==='youtube'?'subscribers':'followers'}</small></span>`,chL(x)),ld||'No channels found here yet. Channels are tagged by what they post, so this fills in as they are tracked.',chq('size'))};
 const subsCard=()=>hcard('subs','Most subscribers gained','YouTube subscribers gained in the last day.',J.subs_today||[],(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span></div><div class="ds">${esc([x.topic,x.country==='IN'?'India':''].filter(Boolean).join(' · ')||'YouTube')}${x.views_day?' · +'+fmt(x.views_day)+' views':''}</div></span><span class="vv">+${fmt(x.subs_day)}<small>subs</small></span>`,chL(x)),ld||'Fills in after two daily snapshots of each channel.',chq('size'));
 if(!CAT&&!tp)cards.push(chanCard());
 if(CAT||tp)cards.push(bigCard(),chanCard());
 if(!CAT){cards.push(hcard('live','Top live now','Most watching at once, right now.',live,(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span></div><div class="ds">${gn?'':esc(x.game)+' · '}${esc(x.title)}</div></span><span class="vv">${full(x.viewers)}</span>`,chL(x)),tp&&!HM.j?'Loading...':'Nothing live right now.'));
  cards.push(hcard('board','Top streamers today','Hours watched live in the last 24 hours.',board,(x,i)=>R(i,`${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span>${dl(x.delta)}</div><div class="ds">${x.now?`<span class="lv">LIVE</span>${full(x.now)} · `:''}${gn?'':esc(x.game)+' · '}peak ${fmt(x.peak)}</div></span><span class="vv">${fmt(x.hw)}h<small>avg ${fmt(x.avg)}</small></span>`,chL(x)),'No streamers recorded today yet.',RP+'/rankings?mode=live'))}
 cards.push(hcard('vids','Trending videos','Most viewed videos posted in the last 3 days.',J.trending||[],(v,i)=>R(i,`${v.platform==='youtube'?`<img class="th" src="https://i.ytimg.com/vi/${esc(v.vid)}/mqdefault.jpg" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.visibility='hidden'">`:`<span class="th" style="display:grid;place-items:center;color:${COL[v.platform]};font:600 11px 'Barlow Condensed',sans-serif">${(NAMES[v.platform]||'').toUpperCase()}</span>`}<span style="min-width:0"><div class="nm">${esc(v.title)}</div><div class="ds">${esc(v.name)} · ${ago(v.ts)}${v.short?' · Short':v.live?' · stream':''}</div></span><span class="vv">${fmt(v.views)}<small>views</small></span>`,(/^[A-Za-z0-9_-]{11}$/.test(v.vid||'')?RP+'/v/'+v.vid:v.url),'v'),ld||'No videos tracked for this yet.'));
 if(!CAT)cards.push(subsCard());
 if(false)cards.push(hcard('mom','Top moments today','Biggest viewer jumps today, ranked by peak viewers.',M,(m,i)=>R(i,`${av(m)}<span style="min-width:0"><div class="nm">${esc(m.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[m.platform]||''}</span></div><div class="ds">${esc(m.title)}</div></span><span class="vv">${fmt(m.peak)}<small>+${fmt(m.peak-m.base)}</small></span>`,RP+'/moments?period=today&sort=views&id='+m.id),HM.m?'No moments yet today.':'Loading...',RP+'/moments?period=today'+(gn?'&game='+encodeURIComponent(gn):'')));
 const h=cards.join('');if(HM.key!==h){HM.key=h;box.innerHTML=h}
 box.onclick=e=>{const b=e.target.closest('[data-hm]');if(b){HM.open[b.dataset.hm]=!HM.open[b.dataset.hm];renderHome()}};
 if(!HM.j&&!HM._busy){HM._busy=1;homeLoad().finally(()=>{HM._busy=0})}}
setInterval(()=>{if(!document.hidden&&!SEC)homeLoad()},120000);
// category pages: month by month, like a player-count chart
async function months(){if(!CAT)return;try{const j=await (await fetch('/api/catmonths?cat='+encodeURIComponent(CAT)+'&region='+REGION)).json();const M=j.months||[];if(!M.length)return;
 document.getElementById('monthcard').style.display='';
 setT('monh',`${CATNAME} month by month`);
 setT('mons',`Average watching = hours watched / hours tracked in the month. All-time peak ${j.peak_all?full(j.peak_all.viewers)+' on '+ist(j.peak_all.ts,{day:'numeric',month:'short',year:'numeric'}):'-'}. Recorded since ${ist(j.since,{day:'numeric',month:'short',year:'numeric'})}.`);
 const mn=m=>new Date(m+'-15T12:00:00+05:30').toLocaleDateString('en-IN',{month:'long',year:'numeric'}),g=v=>v==null?'<td class="mu">-</td>':`<td class="${v>=0?'up':'dn'}">${v>=0?'+':''}${full(v)}</td>`,pc=v=>v==null?'<td class="mu">-</td>':`<td class="${v>=0?'up':'dn'}">${v>=0?'+':''}${v.toFixed(2)}%</td>`;
 const L=j.last30;document.getElementById('monb').innerHTML=(L?`<tr><td class="l mu" style="font-style:italic">Last 30 days</td><td>${full(L.avg)}</td><td class="mu">-</td><td class="mu">-</td><td>${full(L.peak)}</td><td class="hide mu">${fmt(L.hw)}h</td></tr>`:'')+
  M.map(r=>`<tr><td class="l">${mn(r.month)}${r.partial?' <span class="mu" style="font-size:12px">(partial)</span>':''}</td><td>${full(r.avg)}</td>${g(r.gain)}${pc(r.pct)}<td>${full(r.peak)}</td><td class="hide mu">${r.hw?fmt(r.hw)+'h':'-'}</td></tr>`).join('')}catch(e){}}
months();
const liveMap=()=>{const m={};(D.live||[]).forEach(x=>m[x.sid]=x.viewers);return m};
const liveList=()=>(D.live||[]).filter(x=>(plat==='all'||x.platform===plat)&&(!q||(x.name+' '+x.title+' '+x.game).toLowerCase().includes(q)));
const dl=d=>d===undefined?'':d===null?'<span class="dl nw">NEW</span>':d>0?`<span class="dl up">&#9650;${d}</span>`:d<0?`<span class="dl dn">&#9660;${-d}</span>`:'';
const boardList=()=>{const lm=liveMap();return (D.board||[]).filter(x=>bplat==='all'||x.platform===bplat).map(x=>({...x,now:lm[x.sid]||x.now||0})).sort((a,b)=>b[sort]-a[sort])};

let OTJ=null;
async function otLoad(){let j;try{j=await (await fetch('/api/tours?region='+REGION)).json()}catch(e){return}OTJ=j;otRender()}
// Tournaments: what is on now in the table, upcoming and just-ended beside it (owner, 29 Nov: side by side, like
// Esports Charts; ended ones were listed under "ongoing")
function otRender(){const j=OTJ;if(!j)return;
 const A=j.tournaments||[],O=j.ongoing_no_streams||[],U=j.upcoming||[];if(!A.length&&!O.length&&!U.length)return;document.getElementById('otcard').style.display='';
 const T=A.filter(t=>!t.done),E=A.filter(t=>t.done).sort((a,b)=>(b.end||'').localeCompare(a.end||''));
 const dd=s=>s?new Date(s+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'}):'';
 const span=t=>t.start?dd(t.start)+(t.end&&t.end!==t.start?' to '+dd(t.end):''):'';
 const live=T.filter(t=>t.live).length;
 setT('ots',`${live?live+' live now · ':''}Every channel carrying a tournament added together: official broadcasts in every language and co-streams.${REGION==='in'?' India: BGMI, PUBG Mobile, Free Fire, Valorant and PUBG.':''}`);
 const href=t=>t.url?esc(t.url):`${RP}/t/${esc(t.slug)}`;
 const tcell=(t,meta)=>`<span class="t">${art(t.game,t.art,'')}<span style="min-width:0"><div class="n">${esc(t.name)}</div><div class="m">${meta}</div></span></span>`;
 setT('otah',`ONGOING ${T.length+O.length}`);
 const rows=T.map((t,i)=>{const meta=(t.live?'<span class="pill l">LIVE</span>':'')+(t.tracked?'<span class="pill k">TRACKED</span>':'')+esc(t.game||'')+(span(t)?' · '+span(t):'')+(t.live?`<span class="mnow"> · <b style="color:#ff4d5e">${fmt(t.viewers)}</b> now</span>`:'');
  return `<a class="otr" href="${href(t)}"><span class="rk">${i+1}</span>${tcell(t,meta)}<span class="c ${t.live?'lv':'mu'} w">${t.live?fmt(t.viewers):'-'}</span><span class="c">${t.peak?fmt(t.peak):'-'}</span><span class="c mu w">${t.hw?fmt(t.hw)+'h':'-'}</span></a>`}).join('')
  +O.map(t=>`<a class="otr nos" href="${RP}/t/${esc(t.slug)}"><span class="rk"></span>${tcell(t,esc(t.game||'')+(span(t)?' · '+span(t):'')+' · no stream seen yet')}<span class="c mu w">-</span><span class="c mu">-</span><span class="c mu w">-</span></a>`).join('');
 setH('ott',(T.length||O.length)?`<div class="oth"><span>#</span><b>TOURNAMENT</b><span class="w">WATCHING NOW</span><span><i class="lg">PEAK VIEWERS</i><i class="sm">PEAK</i></span><span class="w">HOURS WATCHED</span></div>`+rows:'<div class="empty">No tournament on right now.</div>');
 const side=(t,v,lab)=>`<a class="osr" href="${href(t)}">${art(t.game,t.art,'')}<span class="x"><div class="n">${esc(t.name)}</div><div class="m">${esc([t.game,span(t)].filter(Boolean).join(' · '))}</div></span>${v?`<span class="v">${v}<small>${lab}</small></span>`:''}</a>`;
 setH('otside',`<div class="osh">UPCOMING ${U.length}</div>`+(U.length?U.slice(0,8).map(t=>side(t,dd(t.start),'STARTS')).join(''):'<div class="empty">Nothing announced for the next two weeks.</div>')
  +`<div class="gap"></div><div class="osh">RECENTLY ENDED ${E.length}</div>`+(E.length?E.slice(0,8).map(t=>side(t,t.peak?fmt(t.peak):'','PEAK')).join(''):'<div class="empty">None in the last few days.</div>'));
 setT('otmore','Peak: most people watching at once, every channel together. Tournament dates: Liquipedia (CC-BY-SA).')}
function render(){if(!D)return;const K=D.kpis||{};
 updLabel();
 const S=D.sections||[];
 setH('secnav',`<a href="${HOME}" class="${!SEC&&!CAT?'on':''}"><i>${svg('overview',14)}</i>Overview<b>${D.fresh?fmt(D.india_total):''}</b></a>${G6?`<a href="${RP}/c/gta-6" class="g6${CAT==='gta-6'?' on':''}"><i>${svg('gaming',14)}</i>GTA 6<b>${(((D.categories||[]).find(g=>g.slug==='gta-6')||{}).viewers)?fmt(D.categories.find(g=>g.slug==='gta-6').viewers):''}</b></a>`:''}<a href="${RP}/rankings" class="mapl"><i>${svg('rank',14)}</i>Rankings</a><a href="${RP}/charts" class="mapl"><i>${svg('rank',14)}</i>Daily charts</a><a href="/events${GL?'?region=global':''}" class="mapl"><i>${svg('esports',14)}</i>Past events</a><a href="${RP}/categories" class="mapl"><i>${svg('overview',14)}</i>Categories</a><a href="/map" class="mapl"><i>${svg('globe',14)}</i>World map</a><a href="${RP}/compare" class="mapl"><i>${svg('overview',14)}</i>Compare</a>${GL?`<a href="/global/china" class="mapl"><i>${svg('globe',14)}</i>China</a>`:''}`+S.slice().sort((a,b)=>b.viewers-a.viewers).map(s=>`<a href="${SU(s.key)}" class="${SEC===s.key?'on':''}${s.viewers?'':' z'}"><i>${svg(s.key,14)}</i>${esc(s.name)}<b>${s.viewers?fmt(s.viewers):''}</b></a>`).join(''));
 if(!window._navScrolled){const on=document.querySelector('.secnav a.on');if(on&&on.scrollIntoView){on.scrollIntoView({inline:'center',block:'nearest'});window._navScrolled=1}}
 setT('k1l','Watching now'+(CAT||SEC?' · '+(CAT?CATNAME:SECNAME[SEC]):''));if(D.fresh)tw('k1',K.watching,full);else setT('k1','-');
 const tot=K.watching||1;setH('pbar',(D.platforms||[]).map(p=>`<div style="width:${100*p.viewers/tot}%;background:${COL[p.platform]}"></div>`).join(''));
 setH('pleg',(D.platforms||[]).map(p=>`<span title="${p.platform==='twitch'&&D.twitch_full?'Every live Twitch stream ('+full(D.twitch_full.streams)+'), counted every 5 minutes':''}"><span class="sw" style="background:${COL[p.platform]}"></span>${p.name.toUpperCase()} <b>${fmt(p.viewers)}</b>${p.platform==='twitch'&&D.twitch_full?` <small style="opacity:.7">ALL ${fmt(D.twitch_full.streams)} STREAMS</small>`:''}</span>`).join(''));
 if(D.fresh)tw('k2',K.live_channels,full);else setT('k2','-');setT('k2s',CAT||SEC?`${D.india_total?(100*K.watching/D.india_total).toFixed(1):0}% of everyone watching ${WHERE}`:'streaming right now');
 if(K.peak_today==null)setT('k3','...');else tw('k3',K.peak_today,fmt);setT('k3s',K.peak_today_at?'at '+ctm(K.peak_today_at,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})+' '+CZ.lb:'');
 {const p=K.peak_lead;setH('k3p',p?`led by <a href="${esc(p.url)}" target="_blank" rel="noopener"><b style="color:${COL[p.platform]||'inherit'}">${esc(p.name)}</b></a> ${fmt(p.viewers)}`:'')}
 if(K.hw_today==null)setT('k4','...');else tw('k4',K.hw_today,v=>fmt(v)+'h');setT('k4s',SEC==='esports'?`${full(K.channels_today||0)} tournaments today`:K.channels_today==null&&D.building?'loading the last 24 hours':`${full(K.channels_today||0)} channels streamed today`);
 renderEvents();renderHist();renderHome();
 setH('secs',S.slice().sort((a,b)=>b.viewers-a.viewers).map(s=>`<a class="sc${s.viewers?'':' zero'}" href="${SU(s.key)}"><div class="n">${svg(s.key)}${esc(s.name)}</div><div class="v">${fmt(s.viewers)}</div><div class="s">${s.channels} live${s.items&&s.items.length?' · '+s.items.map(i=>esc(i.name)).join(', '):''}</div></a>`).join(''));
 const C=(D.categories||[]);
 setT('gl',SEC?''+SECNAME[SEC]:'Games & categories');setT('gh',SEC?`${SECNAME[SEC]} live now, by ${SEC==='gaming'||SEC==='esports'?'game':'category'}`:'Games & categories live now');
 const PHN=window.innerWidth<600,gw=document.getElementById('grid').clientWidth||1100,gc=Math.max(1,Math.floor((gw+10)/180)),TOPN=PHN?10:gc*Math.ceil(18/gc);   // whole rows only; phones: a list of 10, then Show all (owner, 29 Nov: no sideways swipe)
 const gAll=window._gAll,gN=gAll?C.length:TOPN;
 setH('grid',C.slice(0,gN).map(g=>`<a class="gc" href="${CU(esc(g.slug))}">${art(g.game,g.art)}<span style="min-width:0"><div class="n">${esc(g.game)}</div><div class="v">${fmt(g.viewers)}</div><div class="s">${g.streams} live · ${esc(g.top)}</div></span></a>`).join('')||'<div class="empty">Nothing live here right now.</div>');
 {const gm=document.getElementById('gmore');gm.style.display=C.length>TOPN?'block':'none';gm.textContent=gAll?'Show top '+TOPN:`Show all ${C.length} games & categories`;gm.onclick=()=>{window._gAll=!gAll;render()}}
 seg('plat',[['all','ALL'],['youtube','YOUTUBE'],['kick','KICK'],['twitch','TWITCH']],plat,v=>{plat=v;lAll=false;render()});
 const L=liveList(),ll=lAll||q?L.slice(0,300):L.slice(0,10);
 flipH('live',ll.map((x,i)=>rowX('l',x,`<span class="rk${i<3?' r'+(i+1):''}">${i+1}</span>${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span><span class="car">&#9654;</span></div><div class="ds">${CAT?'':esc(x.game)+' · '}${esc(x.title)}</div></span><span class="vv">${full(x.viewers)}</span>`)).join('')||'<div class="empty">Nothing live right now.</div>');
 const lm=document.getElementById('lmore');lm.style.display=L.length>10&&!q?'block':'none';lm.textContent=lAll?'Show top 10':`Show all ${L.length} live streams`;lm.onclick=()=>{lAll=!lAll;render()};
 seg('per',[['today','24H'],['7d','7D'],['30d','30D']],per,v=>{per=v;bAll=false;load()});
 const PH=window.innerWidth<600;
 setT('bh',(SEC==='esports'?'Biggest tournaments ':'Top streamers ')+PERB[per]);setT('bm',SEC==='esports'?'PEAK VIEWERS':{hw:'HOURS WATCHED',peak:'PEAK VIEWERS',avg:'AVERAGE VIEWERS'}[sort]);
 {const rl=document.getElementById('rlink');rl.style.display=SEC==='esports'?'none':'block';rl.href=RP+'/rankings?period='+({today:'day','7d':'week','30d':'month'}[per])+(CAT?'&cat='+CAT:'')+(SEC?'&sec='+SEC:'');rl.textContent='Full rankings: any day, week or month, by category and country'}
 if(SEC==='esports'){const TD=D.tour_day||[];
  setH('board',TD.slice(0,bAll?50:10).map((x,i)=>`<div class="row"><span class="rk${i<3?' t':''}">${i+1}</span><span class="av"><span class="ph">${svg('esports',16)}</span></span><span style="min-width:0"><div class="nm">${x.named?`<a href="${RP}/t/${esc(x.tslug)}" style="text-decoration:none">${esc(x.name)} &rsaquo;</a>`:esc(x.name)}</div><div class="ds">peak at ${when(x.at)}</div></span><span class="vv">${fmt(x.peak)}</span></div>`).join('')||'<div class="empty">'+(D.building?'Loading the last 24 hours...':'No tournaments seen yet in this period.')+'</div>');
  const bm=document.getElementById('bmore');bm.style.display=TD.length>10?'block':'none';bm.textContent=bAll?'Show top 10':`Show all ${TD.length}`;bm.onclick=()=>{bAll=!bAll;render()}}
 else{const B=boardList(),bb=bAll?B.slice(0,300):B.slice(0,10);
  flipH('board',bb.map((x,i)=>rowX('b',x,`<span class="rk${i<3?' r'+(i+1):''}">${i+1}</span>${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span>${dl(x.delta)}<span class="car">&#9654;</span></div><div class="ds">${x.now?`<span class="lv">LIVE</span>${full(x.now)} watching`:x.last_live?'Last live '+ago(x.last_live):''}${CAT?'':' · '+esc(x.game)} · peak ${fmt(x.peak)}</div></span><span class="vv">${sort==='hw'?fmt(x.hw)+'h':fmt(x[sort])}<small>${sort==='hw'?'avg '+fmt(x.avg):fmt(x.hw)+'h watched'}</small></span>`)).join('')||'<div class="empty">'+(D.building?'Loading the last 24 hours...':'No streamers recorded in this period yet.')+'</div>');
  document.getElementById('bmore').style.display='none'}

 if(SEC==='esports'&&!window._otL){window._otL=1;otLoad();setInterval(otLoad,30000)}
 const T=D.tournaments||[];document.getElementById('tourcard').style.display=(T.length||SEC==='esports')?'':'none';
 setT('th',`Tournaments live now ${WHERE}`);
 setH('tours',T.map(t=>`<div class="tc">${art(t.game,t.art,'ta')}<span style="min-width:0"><div class="tn">${t.named?`<a href="${RP}/t/${esc(t.tslug)}" style="text-decoration:none">${esc(t.name)} &rsaquo;</a>`:esc(t.name)}</div><a class="tg" href="${CU(esc(t.slug))}">${esc(t.game)}</a></span><span class="tv">${fmt(t.viewers)}<small>${t.streams} stream${t.streams>1?'s':''} · peak ${fmt(t.peak)}</small></span>
  <div class="ts">${t.top.slice(0,5).map(x=>`<a href="${esc(x.url)}" target="_blank" rel="noopener">${x.logo?`<img src="${esc(x.logo)}" alt="" referrerpolicy="no-referrer">`:'<span class="ph"></span>'}${esc(x.name)} <b class="mono" style="font-weight:400">${fmt(x.viewers)}</b></a>`).join('')}</div></div>`).join('')||'<div class="empty">No esports tournament is live right now. They show up here the moment one goes live.</div>');
 setT('ch',cmode==='days'?'Day by day':`Viewers over time, ${PER[per]}`);setT('chs',cmode==='days'?'Most watching at once each day (IST). Hours watched under each bar.':'Everyone watching at once, every scan.');
 seg('cmode',[['days','BY DAY'],['line',{today:'24H','7d':'7D','30d':'30D'}[per]+' LINE']],cmode,v=>{cmode=v;render()});drawChart();
 const miss=['kick','twitch'].filter(p=>!(D.keys||{})[p]).map(p=>NAMES[p]);
 setH('note',`<p><b>Watching now</b> is the number of people watching at this moment, added up across every live stream tracked on YouTube, Kick, Twitch and TikTok (each platform's own count). <b>Live channels</b> is how many channels are streaming. <b>Peak</b> is the highest "watching now" in the last 24 hours. <b>Hours watched</b> is viewers multiplied by time live. <b>Tap any streamer</b> for their peak, average viewers, hours watched and hours streamed today, over 7 and 30 days and all time. <b>Total views</b> are not shown: Kick and Twitch don't publish them for live streams, and for YouTube they count replays too, so they aren't comparable across platforms.</p>
  <p><b>What is tracked.</b> ${GL?`Worldwide: the top 500 live streams on Twitch, the top streams on Kick, YouTube's Live page and searches for every big game, esports and category, plus everything found for India. Streams under ${D.min} viewers are left out.`:`India: channels whose YouTube country is India, or whose stream language, script or title is Indian, plus channels added by hand. Streams under ${D.min} viewers are left out.`} TikTok has no public list of live streams, so TikTok covers the official game accounts and the TikTok accounts of channels the site follows. New streams are found every ${Math.round(D.every/60)} minutes. Viewer counts refresh every 2 seconds for every Kick and Twitch stream and the biggest YouTube streams; smaller YouTube streams every ${Math.round(D.every/60)} minutes.</p>
  <p><b>Sections</b> come from the stream's category (Kick, Twitch) or title (YouTube). <b>Esports</b> streams are detected from tournament names in the title (VCT, LCK, IEM, BGIS, PMGC ...) and grouped with their co-streams. <b>Not a census:</b> YouTube has no complete list of live streams, so YouTube totals are a floor.${miss.length?` ${miss.join(' and ')} keys are missing, so those platforms are partly covered.`:''}</p>`);
}
function cdTxt(ns){const l=ns-Date.now()/1000;if(l<=0)return 'STARTING SOON';const d=Math.floor(l/86400),h=Math.floor(l%86400/3600),m=Math.floor(l%3600/60),s=Math.floor(l%60),p=n=>String(n).padStart(2,'0');return (d?d+'D ':'')+`${p(h)}:${p(m)}:${p(s)}`}
function renderEvents(){const E=(D.events||[]).filter(e=>e.state!=='off'&&!(e.state==='ended'&&document.getElementById('past')));   // finished ones: the list with dates (tracker/pastpage.py)

 setH('evwrap',E.length?`<div class="evs">${E.map(e=>`<a class="ev ${e.state}" href="${esc(e.url)}"><span><div class="st">${e.state==='live'?'● LIVE NOW · OUR TRACKER':e.state==='upcoming'?'STARTS IN':'FINISHED'}</div><div class="n">${esc(e.name)}</div></span><span class="v" data-ns="${e.state==='upcoming'?e.next_start:''}">${e.state==='live'?full(e.now):e.state==='upcoming'?cdTxt(e.next_start):'Peak '+fmt(e.peak)}</span></a>`).join('')}</div>`:'')}
function renderHist(){const H=D.history||[];document.getElementById('histcard').style.display=H.length?'':'none';if(!H.length)return;
 const G=D.history_game||CATNAME;setT('hl',G+' viewership till date');setT('hh',`${G} tournaments: peak viewers, every event`);drawHistCanvas()}
const EIMG={};function elogo(u){if(!u)return null;let im=EIMG[u];if(!im){im=EIMG[u]=new Image();im.onload=()=>drawHistCanvas();im.src=u}return im.complete&&im.naturalWidth?im:null}
function drawHistCanvas(){const cv=document.getElementById('hc');if(!cv||!D||!(D.history||[]).length)return;const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;if(!W)return;
 cv.width=W*dpr;cv.height=H*dpr;const x=cv.getContext('2d');x.scale(dpr,dpr);drawHist(x,W,H,1)}
function drawHist(ctx,W,H,fs){const h=D.history,n=h.length,live=(D.events||[]).find(e=>e.state==='live'),cur=e=>live&&e.name===live.name;
 const pl=34*fs,pr=34*fs,LS=Math.min(48*fs,(W-68*fs)/Math.max(1,n-1)*.86),pt=40*fs,pb=LS+28*fs,cw=W-pl-pr,ch=H-pt-pb,mx=Math.max(...h.map(e=>e.peak))*1.15;
 const X=i=>pl+i*cw/Math.max(1,n-1),Y=v=>pt+ch-v/mx*ch,top=h.reduce((a,e,i)=>e.peak>h[a].peak?i:a,0),small=W/fs<620;
 ctx.strokeStyle='#262636';ctx.lineWidth=1;ctx.fillStyle='#8d8ca3';ctx.font=`${11*fs}px "Barlow Condensed",sans-serif`;ctx.textAlign='left';ctx.textBaseline='bottom';
 const stp=mx>1.5e6?5e5:mx>6e5?2e5:1e5;for(let v=stp;v<mx;v+=stp){ctx.beginPath();ctx.moveTo(pl,Y(v));ctx.lineTo(W-pr,Y(v));ctx.stroke();ctx.textAlign='right';ctx.fillText(Math.round(v/1000)+'K',W-2*fs,Y(v)-2);ctx.textAlign='left'}
 ctx.beginPath();h.forEach((e,i)=>i?ctx.lineTo(X(i),Y(e.peak)):ctx.moveTo(X(i),Y(e.peak)));ctx.lineTo(X(n-1),pt+ch);ctx.lineTo(X(0),pt+ch);ctx.closePath();
 const g=ctx.createLinearGradient(0,pt,0,pt+ch);g.addColorStop(0,'rgba(124,92,255,.45)');g.addColorStop(1,'rgba(124,92,255,0)');ctx.fillStyle=g;ctx.fill();
 ctx.beginPath();h.forEach((e,i)=>i?ctx.lineTo(X(i),Y(e.peak)):ctx.moveTo(X(i),Y(e.peak)));ctx.strokeStyle='#b6f23a';ctx.lineWidth=3*fs;ctx.shadowColor='#b6f23a';ctx.shadowBlur=10*fs;ctx.stroke();ctx.shadowBlur=0;ctx.textAlign='center';
 h.forEach((e,i)=>{const hi=i===top,lv=cur(e);ctx.beginPath();ctx.arc(X(i),Y(e.peak),(hi||lv?6:4)*fs,0,7);ctx.fillStyle=lv?'#ff4d5e':'#b6f23a';ctx.fill();
  if(!small||hi||lv||i%2===0){ctx.fillStyle=lv?'#ff4d5e':hi?'#b6f23a':'#eeeef5';ctx.font=`700 ${(small?11:13)*fs}px "Barlow Condensed",sans-serif`;ctx.textBaseline='bottom';ctx.fillText(Math.round(e.peak/1000)+'K',X(i),Y(e.peak)-8*fs)}
  const im=elogo(e.logo),ly=pt+ch+8*fs;
  if(im){const r=Math.min(LS/im.naturalWidth,LS/im.naturalHeight),w=im.naturalWidth*r,hh=im.naturalHeight*r;ctx.drawImage(im,X(i)-w/2,ly+(LS-hh)/2,w,hh)}
  else{ctx.fillStyle='#8d8ca3';ctx.font=`700 ${(small?8:11)*fs}px "Barlow Condensed",sans-serif`;ctx.textBaseline='middle';ctx.fillText(e.series==='LAUNCH'?(small?'LP':'LAUNCH'):e.series,X(i),ly+LS/2)}
  ctx.textBaseline='top';ctx.fillStyle=lv?'#ff4d5e':hi?'#b6f23a':'#8d8ca3';ctx.font=`${(small?10:12)*fs}px "Barlow Condensed",sans-serif`;ctx.fillText((small?'':e.series==='LAUNCH'?'LAUNCH ':e.series+' ')+`'${e.year}`,X(i),ly+LS+4*fs)});
 ctx.textAlign='left';ctx.textBaseline='top';ctx.fillStyle='#b6f23a';ctx.font=`700 ${14*fs}px "Barlow Condensed",sans-serif`;ctx.fillText(`ALL-TIME HIGH ${fmt(h[top].peak)} · ${h[top].name.toUpperCase()}`,pl,6*fs)}
__PANEL_JS__
['live','board'].forEach(id=>document.getElementById(id).addEventListener('click',e=>{const sh=e.target.closest('[data-ch]');if(sh){SHARESID=sh.dataset.ch;openShare('chan');return}if(e.target.closest('.cx'))return;const r=e.target.closest('.row.x');if(r)toggleRow(r.dataset.k)}));
function drawChart(){const cv=document.getElementById('cv'),dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;if(!W)return;
 cv.width=W*dpr;cv.height=H*dpr;const x=cv.getContext('2d');x.scale(dpr,dpr);x.clearRect(0,0,W,H);if(cmode==='days')plotDays(x,W,H,D.daily||[],1);else plot(x,W,H,D.series||[],1)}
function plotDays(x,W,H,S,fs){const pl=8*fs,pr=58*fs,pt=22*fs,pb=40*fs;x.font=`${11*fs}px "Barlow Condensed",sans-serif`;x.fillStyle='#8d8ca3';x.textAlign='left';
 if(!S.length){x.fillText(D.building?'Loading...':'Fills in from the first full day of readings.',pl,H/2);return}
 const n=Math.max(S.length,7),mx=Math.max(...S.map(d=>d.peak))*1.15||1,bw=(W-pl-pr)/n,Y=v=>pt+(H-pt-pb)*(1-v/mx),best=S.reduce((a,d,i)=>d.peak>S[a].peak?i:a,0);
 x.strokeStyle='#262636';x.lineWidth=1;for(let i=0;i<=4;i++){const y=pt+(H-pt-pb)*i/4;x.beginPath();x.moveTo(pl,y);x.lineTo(W-pr,y);x.stroke();x.fillText(fmt(mx*(1-i/4)),W-pr+6*fs,y+4*fs)}
 const every=Math.ceil(S.length/(W/fs<500?6:12));
 S.forEach((d,i)=>{const bx=pl+i*bw+bw*.18,w=bw*.64,y=Y(d.peak),last=i===S.length-1;
  const g=x.createLinearGradient(0,y,0,H-pb);g.addColorStop(0,i===best?'#b6f23a':last?'#c9b8ff':'#7a5cff');g.addColorStop(1,i===best?'rgba(182,242,58,.25)':'rgba(122,92,255,.2)');x.fillStyle=g;x.fillRect(bx,y,w,H-pb-y);
  x.textAlign='center';if(i===best||last||S.length<=10){x.fillStyle=i===best?'#b6f23a':'#eeeef5';x.font=`700 ${12*fs}px "Barlow Condensed",sans-serif`;x.fillText(fmt(d.peak),bx+w/2,y-6*fs)}
  if(i%every===0||last){x.fillStyle='#8d8ca3';x.font=`${11*fs}px "Barlow Condensed",sans-serif`;x.fillText(dshort(d.day),bx+w/2,H-pb+15*fs);x.fillStyle='#5d5c75';x.fillText(fmt(d.hw)+'h',bx+w/2,H-pb+29*fs)}});x.textAlign='left'}
function plot(x,W,H,S,fs){const pl=8*fs,pr=58*fs,pt=14*fs,pb=24*fs;
 x.font=`${11*fs}px "Barlow Condensed",sans-serif`;x.fillStyle='#8d8ca3';x.textAlign='left';
 if(S.length<2){x.fillText('The chart fills in as readings come in (one every 2 minutes).',pl,H/2);return}
 const t0=S[0][0],t1=S[S.length-1][0],mx=Math.max(...S.map(p=>p[1]))*1.12||1,X=t=>pl+(W-pl-pr)*(t-t0)/((t1-t0)||1),Y=v=>pt+(H-pt-pb)*(1-v/mx);
 x.strokeStyle='#262636';x.lineWidth=1;for(let i=0;i<=4;i++){const y=pt+(H-pt-pb)*i/4;x.beginPath();x.moveTo(pl,y);x.lineTo(W-pr,y);x.stroke();x.fillText(fmt(mx*(1-i/4)),W-pr+6*fs,y+4*fs)}
 const span=t1-t0,nt=W<500?2:4;for(let i=0;i<=nt;i++){const t=t0+span*i/nt;x.textAlign=i===0?'left':i===nt?'right':'center';const tz=fs>1?ctm:ist;x.fillText(span>2*86400?tz(t,{day:'numeric',month:'short'}):tz(t,{hour:'numeric',minute:'2-digit'}),X(t),H-6*fs)}x.textAlign='left';
 const g=x.createLinearGradient(0,pt,0,H-pb);g.addColorStop(0,'rgba(182,242,58,.28)');g.addColorStop(1,'rgba(182,242,58,0)');
 x.beginPath();S.forEach((p,i)=>i?x.lineTo(X(p[0]),Y(p[1])):x.moveTo(X(p[0]),Y(p[1])));x.lineTo(X(t1),H-pb);x.lineTo(X(t0),H-pb);x.closePath();x.fillStyle=g;x.fill();
 x.beginPath();S.forEach((p,i)=>i?x.lineTo(X(p[0]),Y(p[1])):x.moveTo(X(p[0]),Y(p[1])));x.strokeStyle='#b6f23a';x.lineWidth=2.2*fs;x.shadowColor='rgba(182,242,58,.6)';x.shadowBlur=10*fs;x.stroke();x.shadowBlur=0;
 const pk=S.reduce((a,p)=>p[1]>a[1]?p:a,S[0]);x.fillStyle='#b6f23a';x.beginPath();x.arc(X(pk[0]),Y(pk[1]),4*fs,0,7);x.fill();
 x.font=`700 ${12*fs}px "Barlow",sans-serif`;const right=X(pk[0])>W-pr-90*fs;x.textAlign=right?'right':'left';x.fillText('PEAK '+fmt(pk[1]),X(pk[0])+(right?-8:8)*fs,Y(pk[1])-6*fs);x.textAlign='left'}
window.addEventListener('resize',()=>{if(D){drawChart();drawHistCanvas()}});
let cur=null;
function loadImg(u){return new Promise(r=>{if(!u||!LOGOS)return r(null);const i=new Image();i.crossOrigin='anonymous';i.onload=()=>r(i);i.onerror=()=>r(null);i.src=/^https:/.test(u)&&!u.startsWith(location.origin)?'/imgp?u='+encodeURIComponent(u):u})}
function base(title,sub){const c=document.createElement('canvas');c.width=2160;c.height=2700;const x=c.getContext('2d');x.scale(2,2);
 x.fillStyle='#0b0b12';x.fillRect(0,0,1080,1350);const g=x.createRadialGradient(860,-60,10,860,-60,700);g.addColorStop(0,'rgba(124,92,255,.22)');g.addColorStop(1,'rgba(124,92,255,0)');x.fillStyle=g;x.fillRect(0,0,1080,1350);
 x.fillStyle='#ffffff';x.font='700 64px "Barlow Condensed",sans-serif';x.fillText(title.slice(0,28),72,146);x.fillStyle='#a9a8be';x.font='600 24px "Barlow Condensed",sans-serif';x.fillText('by letsgrowesports',72,182);const WM='';x.font='600 22px "Barlow Condensed",sans-serif';const wmW=x.measureText(WM).width+28;x.textAlign='right';x.fillStyle='#a9a8be';x.fillText(WM,1008,218);x.textAlign='left';
 x.fillStyle='#8d8ca3';x.font='28px "Barlow Condensed",sans-serif';x.fillText(fitText(x,sub,936-wmW),72,218);
 x.fillStyle='#262636';x.fillRect(72,250,936,2);x.fillStyle='#8d8ca3';x.font='26px "Barlow Condensed",sans-serif';x.fillText(PAGEURL.replace('https://',''),72,1290);
 x.textAlign='right';x.fillText(ctm(Date.now()/1000,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})+' '+CZ.lb,1008,1290);x.textAlign='left';return [c,x]}
function listRows(x,R,avs,box){R.slice(0,10).forEach((r,i)=>{const y=290+i*96;x.fillStyle=i<3?'#b6f23a':'#8d8ca3';x.font='700 34px "Barlow Condensed",sans-serif';x.fillText(String(i+1).padStart(2,'0'),72,y+46);
  const im=avs&&avs[i];let tx=150;
  if(im&&box){const w=48,h=64,sw=im.naturalWidth||im.width||w,sh=im.naturalHeight||im.height||h,k=Math.max(w/sw,h/sh),cw=w/k,ch=h/k;   // game cover: portrait, cropped to fit
   x.save();x.beginPath();x.rect(150,y+2,w,h);x.clip();x.drawImage(im,(sw-cw)/2,(sh-ch)/2,cw,ch,150,y+2,w,h);x.restore();tx=216}
  else if(im){x.save();x.beginPath();x.arc(178,y+34,28,0,7);x.clip();x.drawImage(im,150,y+6,56,56);x.restore();tx=226}
  x.fillStyle='#ffffff';x.font='700 34px "Barlow",sans-serif';let n=r.name;while(x.measureText(n).width>560-(tx-150)&&n.length>3)n=n.slice(0,-2);if(n!==r.name)n+='…';x.fillText(n,tx,y+32);
  x.font='22px "Barlow Condensed",sans-serif';x.fillStyle=r.color||'#8d8ca3';x.fillText((r.tag||'').slice(0,46),tx,y+64);
  x.textAlign='right';x.fillStyle='#ffffff';x.font='700 40px "Barlow Condensed",sans-serif';x.fillText(r.value,1008,y+46);x.textAlign='left';x.fillStyle='#1d1d2b';x.fillRect(72,y+84,936,1)})}
let SHARESID=null;
const hmTxt=h=>{h=+h||0;if(h>=1000)return fmt(h)+'h';const H=Math.floor(h),M=Math.round((h-H)*60);return H?`${H}h ${M}m`:`${M}m`};
function rr(x,X,Y,W,H,r,fill,stroke){x.beginPath();x.moveTo(X+r,Y);x.arcTo(X+W,Y,X+W,Y+H,r);x.arcTo(X+W,Y+H,X,Y+H,r);x.arcTo(X,Y+H,X,Y,r);x.arcTo(X,Y,X+W,Y,r);x.closePath();if(fill){x.fillStyle=fill;x.fill()}if(stroke){x.strokeStyle=stroke;x.lineWidth=2;x.stroke()}}
function icon(x,k,cx,cy,s){x.save();x.strokeStyle='#8d8ca3';x.fillStyle='#8d8ca3';x.lineWidth=2.4;x.lineCap='round';x.beginPath();
 if(k==='peak'){x.moveTo(cx-s,cy+s*.6);x.lineTo(cx-s*.3,cy-s*.1);x.lineTo(cx+s*.2,cy+s*.3);x.lineTo(cx+s,cy-s*.7);x.stroke();x.strokeRect(cx-s,cy-s,s*2,s*2)}
 else if(k==='avg'){[-.6,0,.6].forEach((o,i)=>{x.moveTo(cx+o*s,cy+s);x.lineTo(cx+o*s,cy+s-(i+1)*s*.6)});x.stroke()}
 else if(k==='hw'){x.arc(cx,cy,s,0,7);x.moveTo(cx,cy);x.lineTo(cx,cy-s*.6);x.moveTo(cx,cy);x.lineTo(cx+s*.45,cy+s*.2);x.stroke()}
 else{x.arc(cx,cy,s*.25,0,7);x.fill();x.beginPath();[.6,1].forEach(r=>{x.moveTo(cx-r*s*.7,cy-r*s*.7);x.arc(cx,cy,r*s,Math.PI*1.25,Math.PI*.75,true);x.moveTo(cx+r*s*.7,cy-r*s*.7);x.arc(cx,cy,r*s,-Math.PI*.25,Math.PI*.25)});x.stroke()}
 x.restore()}
function avatar(x,im,name,cx,cy,r,platform){x.save();x.beginPath();x.arc(cx,cy,r,0,7);x.closePath();if(im){x.clip();x.drawImage(im,cx-r,cy-r,r*2,r*2)}else{x.fillStyle='#262636';x.fill();x.fillStyle='#8d8ca3';x.font=`700 ${r*.8}px "Barlow",sans-serif`;x.textAlign='center';x.textBaseline='middle';x.fillText(String(name||'?').replace(/[^A-Za-z0-9]/g,'').slice(0,2).toUpperCase()||'?',cx,cy+2)}x.restore();
 x.beginPath();x.arc(cx,cy,r,0,7);x.strokeStyle='#262636';x.lineWidth=3;x.stroke();
 if(platform){const bx=cx+r*.62,by=cy+r*.62;rr(x,bx-13,by-13,26,26,6,COL[platform]||'#888','#0b0b12');x.fillStyle='#0b0b12';x.font='700 15px "Barlow",sans-serif';x.textAlign='center';x.textBaseline='middle';x.fillText(platform[0].toUpperCase(),bx,by+1)}
 x.textAlign='left';x.textBaseline='alphabetic'}
function fitText(x,t,w){t=String(t||'');if(x.measureText(t).width<=w)return t;while(t.length>2&&x.measureText(t+'…').width>w)t=t.slice(0,-1);return t+'…'}
// portrait (1080x1350) stats card: title, pill, overall statistics, top channels by peak, top channels by hours watched
async function statCard(o){const c=document.createElement('canvas');c.width=2160;c.height=2700;const x=c.getContext('2d');x.scale(2,2);
 x.fillStyle='#0b0b12';x.fillRect(0,0,1080,1350);let g=x.createRadialGradient(980,-80,20,980,-80,820);g.addColorStop(0,'rgba(124,92,255,.32)');g.addColorStop(1,'rgba(124,92,255,0)');x.fillStyle=g;x.fillRect(0,0,1080,1350);
 g=x.createRadialGradient(80,1400,20,80,1400,700);g.addColorStop(0,'rgba(182,242,58,.10)');g.addColorStop(1,'rgba(182,242,58,0)');x.fillStyle=g;x.fillRect(0,0,1080,1350);
 const L=56,R=1024,W=R-L;
 // title
 let tx=L;if(o.logo){const im=await loadImg(o.logo);avatar(x,im,o.title,L+48,100,48);tx=L+120}
 x.fillStyle='#ffffff';x.font='700 66px "Barlow Condensed",sans-serif';x.fillText(fitText(x,o.title.toUpperCase(),R-tx),tx,110);
 const WM='by letsgrowesports';x.font='600 22px "Barlow Condensed",sans-serif';const wmW=x.measureText(WM).width+24;x.textAlign='right';x.fillStyle='#a9a8be';x.fillText(WM,R,146);x.textAlign='left';
 x.fillStyle='#8d8ca3';x.font='26px "Barlow",sans-serif';x.fillText(fitText(x,o.sub||'',R-tx-wmW),tx,146);
 // pill
 x.font='700 26px "Barlow Condensed",sans-serif';const p1=x.measureText(o.pill[0]).width+44,p2=x.measureText(o.pill[1]).width+44;
 rr(x,L,172,p1+p2,48,24,null,'#b6f23a');rr(x,L,172,p1,48,24,'#b6f23a');x.fillStyle='#0b0b12';x.fillText(o.pill[0],L+22,205);x.fillStyle='#ffffff';x.fillText(o.pill[1],L+p1+22,205);
 const head=(t,y)=>{rr(x,L,y,W,46,10,'rgba(255,255,255,.05)');x.fillStyle='#8d8ca3';x.font='600 22px "Barlow Condensed",sans-serif';x.fillText(t,L+22,y+31)};
 // overall statistics
 head('OVERALL STATISTICS',246);
 rr(x,L,302,W,174,14,'#13131c');icon(x,'peak',L+40,346,12);x.fillStyle='#b9b8cc';x.font='600 26px "Barlow Condensed",sans-serif';x.fillText('PEAK VIEWERS',L+68,356);
 x.fillStyle='#ffffff';x.font='700 100px "Barlow Condensed",sans-serif';x.fillText(full(o.peak),L+28,452);
 if(o.peakSub){x.fillStyle='#b6f23a';x.font='600 22px "Barlow Condensed",sans-serif';x.textAlign='right';x.fillText(fitText(x,o.peakSub,520),R-26,356);x.textAlign='left'}
 if(o.now!=null){x.textAlign='right';x.fillStyle='#8d8ca3';x.font='600 22px "Barlow Condensed",sans-serif';x.fillText('WATCHING NOW',R-26,412);x.fillStyle='#ff4d5e';x.font='700 40px "Barlow Condensed",sans-serif';x.fillText(full(o.now),R-26,452);x.textAlign='left'}
 o.rows.forEach(([k,l,v],i)=>{const y=488+i*66;rr(x,L,y,W,56,12,'#13131c');icon(x,k,L+36,y+28,11);x.fillStyle='#b9b8cc';x.font='600 24px "Barlow Condensed",sans-serif';x.fillText(l,L+64,y+37);
  x.textAlign='right';x.fillStyle='#ffffff';x.font='700 40px "Barlow Condensed",sans-serif';x.fillText(v,R-26,y+42);x.textAlign='left'});
 // top channels by peak
 let y=700;head(o.a.label,y);y+=56;const ims=await Promise.all(o.a.rows.map(r=>r.logo?loadImg(r.logo):null));
 o.a.rows.forEach((r,i)=>{rr(x,L,y,W,88,14,'#13131c');
  if(r.badge){rr(x,L+20,y+14,60,60,30,'#262636');x.fillStyle=i===0?'#b6f23a':'#eeeef5';x.font='700 26px "Barlow Condensed",sans-serif';x.textAlign='center';x.fillText('#'+(i+1),L+50,y+53);x.textAlign='left'}
  else avatar(x,ims[i],r.name,L+50,y+44,31,r.platform);
  x.fillStyle='#ffffff';x.font='700 32px "Barlow",sans-serif';x.fillText(fitText(x,r.name,520),L+100,y+42);x.fillStyle='#8d8ca3';x.font='22px "Barlow",sans-serif';x.fillText(fitText(x,r.sub||'',520),L+100,y+70);
  x.textAlign='right';x.fillStyle='#ffffff';x.font='700 44px "Barlow Condensed",sans-serif';x.fillText(r.value,R-26,y+46);x.textAlign='left';
  rr(x,R-246,y+62,220,8,4,'#262636');if(r.frac>0)rr(x,R-26-220*Math.min(1,r.frac),y+62,220*Math.min(1,r.frac),8,4,'#b6f23a');y+=98});
 // top channels by hours watched: three small cards
 if(o.b){y+=-4;head(o.b.label,y);y+=56;const bi=await Promise.all(o.b.rows.map(r=>r.logo?loadImg(r.logo):null)),cw=(W-24)/3;
  o.b.rows.forEach((r,i)=>{const X=L+i*(cw+12);rr(x,X,y,cw,92,14,'#13131c');
   if(r.big!=null){x.fillStyle='#ffffff';x.font='700 44px "Barlow Condensed",sans-serif';x.fillText(r.big,X+20,y+48);x.fillStyle='#8d8ca3';x.font='600 19px "Barlow Condensed",sans-serif';x.fillText(r.sub,X+20,y+76)}
   else{avatar(x,bi[i],r.name,X+44,y+46,27,r.platform);x.fillStyle='#ffffff';x.font='700 25px "Barlow",sans-serif';x.fillText(fitText(x,r.name,cw-96),X+84,y+42);x.fillStyle='#8d8ca3';x.font='20px "Barlow",sans-serif';x.fillText(fitText(x,r.sub||'',cw-96),X+84,y+70)}});y+=92}
 // footer
 x.fillStyle='#262636';x.fillRect(L,1236,W,2);x.fillStyle='#8d8ca3';x.font='22px "Barlow",sans-serif';x.fillText('More live stats on',L,1291);
 const mw=x.measureText('More live stats on ').width;x.fillStyle='#ffffff';x.font='700 22px "Barlow",sans-serif';x.fillText(SITE.replace(/^https?:\/\//,'').toUpperCase(),L+mw,1291);
 x.textAlign='right';x.fillStyle='#8d8ca3';x.font='22px "Barlow",sans-serif';x.fillText('@letsgrowesports',R,1291);x.textAlign='left';
 return [c,x]}
async function card(type){let c,x,text;const sc=SCOPE(),K=D.kpis||{};
 if(type==='chan'){const ch=CH[SHARESID];if(!ch)return card('board');const P=ch.periods,bi=(D.board||[]).findIndex(b=>b.sid===SHARESID),rk=bi>=0?bi+1:null,now=liveMap()[SHARESID]||ch.now,S=ch.stats;
  const best=(ch.days||[]).slice().sort((a,b)=>b.peak-a.peak).slice(0,3),bm=Math.max(1,...best.map(d=>d.peak));
  const pk=P['30d']?'30d':'7d',PK=P[pk]||{},nd=pk==='30d'?30:7;
  [c,x]=await statCard({title:ch.name,logo:ch.logo,sub:[(NAMES[ch.platform]||''),ch.country,S&&S.subs!=null?fmt(S.subs)+' subscribers':''].filter(Boolean).join(' · '),
   pill:['CHANNEL STATS','LAST '+nd+' DAYS'],peak:PK.peak,peakSub:now?`LIVE NOW · ${full(now)} WATCHING`:rk?`#${rk} ${PERB[per].toUpperCase()} ${WHERE.toUpperCase()}`:'',
   rows:[['avg','AVERAGE VIEWERS',full(PK.avg)],['hw','HOURS WATCHED',full(PK.hw)],['air','AIR TIME',hmTxt(PK.hours)]],
   a:{label:'BEST DAYS BY PEAK VIEWERS',rows:best.map(d=>({name:dshort(d.day),sub:d.game+(d.hours?' · '+hmTxt(d.hours)+' live':''),value:full(d.peak),frac:d.peak/bm,badge:'DAY'}))},
   b:{label:'AT A GLANCE',rows:[{big:fmt(P.today.peak),sub:'PEAK TODAY'},{big:fmt(P['7d'].avg),sub:'AVG VIEWERS, 7 DAYS'},P.all?{big:fmt(P.all.peak),sub:'ALL-TIME PEAK'}:{big:fmt(P['7d'].hw),sub:'HOURS WATCHED, 7 DAYS'}]}});
  text=`${ch.name}${rk?` is #${rk} ${WHERE} ${PERB[per]}`:''}: peak ${fmt(PK.peak)} in the last ${nd} days, ${fmt(PK.hw)} hours watched, ${hmTxt(PK.hours)} live.`;return [c,text]}
 if(type==='now'){const B=(D.board||[]).slice(),esp=SEC==='esports'||!B.length;
  const A=esp?(D.tournaments||[]).slice(0,3).map(t=>({name:t.name,sub:t.game+' · '+t.streams+' streams',value:full(t.viewers),logo:t.art,frac:0})):B.sort((a,b)=>b.peak-a.peak).slice(0,3).map(b=>({name:b.name,sub:b.game+' · '+(NAMES[b.platform]||''),value:full(b.peak),logo:b.logo,platform:b.platform}));
  const am=Math.max(1,...A.map(r=>+String(r.value).replace(/\D/g,'')));A.forEach(r=>r.frac=+String(r.value).replace(/\D/g,'')/am);
  const Bh=(D.board||[]).slice().sort((a,b)=>b.hw-a.hw).slice(0,3).map(b=>({name:b.name,sub:fmt(b.hw)+'h · '+(NAMES[b.platform]||''),logo:b.logo,platform:b.platform}));
  const lead=K.peak_lead;
  [c,x]=await statCard({title:CAT?CATNAME:SEC?SECNAME[SEC]:'Live streaming',sub:(GL?'Worldwide':'India')+' · YouTube, Kick and Twitch',
   pill:['LIVE VIEWERSHIP',ctm(Date.now()/1000,{day:'numeric',month:'short',year:'numeric'}).toUpperCase()],
   peak:K.peak_today,peakSub:(K.peak_today_at?'LAST 24H · '+ctm(K.peak_today_at,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}).toUpperCase()+' '+CZ.lb:'LAST 24 HOURS')+(lead?' · LED BY '+lead.name.toUpperCase():''),
   now:K.watching,
   rows:[['avg','AVERAGE VIEWERS',full(K.avg_today!=null?K.avg_today:K.hw_today/Math.max(1,(Date.now()/1000-((D.daily||[]).length?new Date(D.daily[D.daily.length-1].day+'T00:00:00+05:30').getTime()/1000:Date.now()/1000-3600))/3600))],['hw','HOURS WATCHED',full(K.hw_today)],['air','AIR TIME',hmTxt(K.air_today!=null?K.air_today:per==='today'?(D.board||[]).reduce((a,b)=>a+(b.airtime_h||0),0):0)]],
   a:{label:esp?'TOURNAMENTS LIVE NOW':'TOP CHANNELS BY PEAK VIEWERS',rows:A},
   b:Bh.length?{label:'TOP CHANNELS BY HOURS WATCHED',rows:Bh}:null});
  text=`${sc}: peak ${full(K.peak_today)} watching at once today, ${full(K.hw_today)} hours watched, ${full(K.watching)} watching right now on YouTube, Kick and Twitch.`}
 else if(type==='chart'&&cmode==='days'){const S=D.daily||[],b=S.reduce((a,d)=>d.peak>(a?a.peak:0)?d:a,null);[c,x]=base(sc.toUpperCase(),'Day by day, peak watching at once');x.fillStyle='#ff4d5e';x.font='30px "Barlow Condensed",sans-serif';x.fillText('BEST DAY',72,320);
  x.fillStyle='#ffffff';x.font='700 150px "Barlow Condensed",sans-serif';x.fillText(b?fmt(b.peak):'-',64,460);x.fillStyle='#8d8ca3';x.font='28px "Barlow Condensed",sans-serif';x.fillText(b?dshort(b.day):'',72,505);
  x.save();x.translate(40,560);plotDays(x,1000,640,S,1.7);x.restore();text=`${sc}: best day ${b?fmt(b.peak)+' watching at once on '+dshort(b.day):'-'}.`}
 else if(type==='chart'){[c,x]=base(sc.toUpperCase(),`Viewers over time, ${PER[per]}`);x.fillStyle='#ff4d5e';x.font='30px "Barlow Condensed",sans-serif';x.fillText('PEAK, '+PER[per].toUpperCase(),72,320);
  x.fillStyle='#ffffff';x.font='700 150px "Barlow Condensed",sans-serif';x.fillText(D.peak?fmt(D.peak.viewers):'-',64,450);x.fillStyle='#8d8ca3';x.font='28px "Barlow Condensed",sans-serif';x.fillText(D.peak?when(D.peak.ts):'',72,500);
  x.save();x.translate(40,560);plot(x,1000,640,D.series||[],1.7);x.restore();text=`${sc}: peak ${D.peak?full(D.peak.viewers):'-'} watching at once in the ${PER[per]}.`}
 else if(type==='sections'){[c,x]=base('WHAT PEOPLE ARE WATCHING',`${GL?'Worldwide':'India'} · by section, live now`);const R=(D.sections||[]).filter(s=>s.viewers).slice(0,10);
  listRows(x,R.map(s=>({name:s.name,tag:`${s.channels} live · ${(s.items||[]).map(i=>i.name).join(', ')}`,value:fmt(s.viewers)})));text=`What ${GL?'the world':'India'} is watching live right now: ${R.slice(0,3).map((s,i)=>`${i+1}. ${s.name} ${fmt(s.viewers)}`).join(' | ')}.`}
 else if(type==='cats'){const R=(D.categories||[]).slice(0,10);[c,x]=base((SEC?SECNAME[SEC]:'GAMES').toUpperCase()+' LIVE NOW',GL?'Worldwide':'India');const arts=await Promise.all(R.map(g=>loadImg(g.art)));listRows(x,R.map(g=>({name:g.game,tag:`${g.streams} live · top: ${g.top}`,value:fmt(g.viewers)})),arts,1);
  text=`${SEC?SECNAME[SEC]:'Games'} live now ${WHERE}: ${R.slice(0,3).map((g,i)=>`${i+1}. ${g.game} ${fmt(g.viewers)}`).join(' | ')}.`}
 else if(type==='tours'){const T=(D.tournaments||[]).slice(0,10);[c,x]=base('ESPORTS LIVE NOW',`Tournaments ${WHERE} · official + co-streams`);const arts=await Promise.all(T.map(t=>loadImg(t.art)));listRows(x,T.map(t=>({name:t.name,tag:`${t.game} · ${t.streams} streams`,value:fmt(t.viewers)})),arts,1);
  text=`Esports live now ${WHERE}: ${T.slice(0,3).map((t,i)=>`${i+1}. ${t.name} ${fmt(t.viewers)}`).join(' | ')}.`}
 else if(type==='pb'){const L=[...new Map([...(D.board||[]),...(D.live||[])].filter(x=>x.pb).map(x=>[x.sid,x])).values()].sort((a,b)=>Math.max(b.peak||0,b.viewers||0)-Math.max(a.peak||0,a.viewers||0)).slice(0,10);
  [c,x]=base('NEW PERSONAL BESTS TODAY',sc);const avs=await Promise.all(L.map(s=>loadImg(s.logo)));
  listRows(x,L.map(s=>({name:s.name,tag:`${(NAMES[s.platform]||'').toUpperCase()} · ${s.game||''} · BEST DAY BEFORE ${fmt(s.was)}`,color:'#ffd23f',value:fmt(Math.max(s.peak||0,s.viewers||0))})),avs);
  text=`New personal bests ${WHERE} today: ${L.slice(0,3).map(s=>`${s.name} ${fmt(Math.max(s.peak||0,s.viewers||0))} (was ${fmt(s.was)})`).join(' | ')}.`}
 else if(type==='live'){const L=liveList().slice(0,10);[c,x]=base('TOP LIVE STREAMS',sc);const avs=await Promise.all(L.map(s=>loadImg(s.logo)));
  listRows(x,L.map(s=>({name:s.name,tag:`${(NAMES[s.platform]||'').toUpperCase()} · ${s.game} · PEAK TODAY ${fmt(s.peak||s.viewers)}`,color:COL[s.platform],value:fmt(s.viewers)})),avs);text=`Top live streams ${WHERE} right now: ${L.slice(0,3).map((s,i)=>`${i+1}. ${s.name} ${fmt(s.viewers)}`).join(' | ')}.`}
 else if(type==='hist'){const mx=Math.max(...(D.history||[]).map(h=>h.peak)),r=(D.history||[]).find(h=>h.peak===mx);[c,x]=base((D.history_game||CATNAME).toUpperCase()+' VIEWERSHIP TILL DATE','Peak viewers, every event, official + co-streams');
  x.save();x.translate(40,330);drawHist(x,1000,820,1.7);x.restore();text=`${(D.history_game||CATNAME)} viewership till date: all-time high ${r?fmt(r.peak)+' ('+r.name+')':''}.`}
 else{const B=boardList().slice(0,10),lab={hw:'hours watched',peak:'peak viewers',avg:'average viewers'}[sort],val=s=>sort==='hw'?fmt(s.hw)+'h':fmt(s[sort]);[c,x]=base('TOP STREAMERS',`${sc} · ${PERB[per]} · ${lab}`);const avs=await Promise.all(B.map(s=>loadImg(s.logo)));
  listRows(x,B.map(s=>({name:s.name,tag:`${s.delta===null?'NEW · ':s.delta>0?'▲'+s.delta+' · ':s.delta<0?'▼'+(-s.delta)+' · ':''}${(NAMES[s.platform]||'').toUpperCase()} · PEAK ${fmt(s.peak)} · AVG ${fmt(s.avg)}`,color:s.delta>0?'#3ddc84':s.delta<0?'#ff4d5e':COL[s.platform],value:val(s)})),avs);text=`Top streamers ${WHERE}, ${PERB[per]} by ${lab}: ${B.slice(0,3).map((s,i)=>`${i+1}. ${s.name} ${val(s)}`).join(' | ')}.`}
 return [c,text]}
// share studio (/sk.js): each share button's numbers in every design to pick from (peak poster, top channels as bars,
// leaderboard, viewer line, number tiles, platform split, report, achievement cards); the old card stays as Classic
// (owner, 29 Nov: "make similar visualizations for each card, from which i can choose")
function dashStudio(type){const K=D.kpis||{},loc=GL?'en-US':'en-IN',where=GL?'Worldwide':'India',sc=SCOPE(),ttl=CAT?CATNAME:SEC?SECNAME[SEC]:'Live streaming';
 const today=ctm(Date.now()/1000,{day:'numeric',month:'short'}),big=u=>String(u||'').replace(/=s\d+-/,'=s240-');
 const base={kicker:'Live viewership',date:today,title:ttl+' '+(GL?'worldwide':'in India'),sub:'YouTube, Kick and Twitch together',loc,tz:CZ,path:PATH,art:(a=>a&&!/caticon/.test(a)?a:'')(CAT?((D.games||[]).find(g=>g.slug===CAT)||(D.categories||[]).find(g=>g.slug===CAT)||{}).art:'')};
 const plat=(D.platforms||[]).filter(p=>p.viewers>0).map(p=>({name:p.name,key:p.platform,value:p.viewers}));
 const brd=(k,n)=>(D.board||[]).slice().sort((a,b)=>(b[k]||0)-(a[k]||0)).slice(0,n||12);
 const chItem=(b,k)=>({name:b.name,value:b[k],f:k==='hw'?'short':'',img:big(b.logo),plat:b.platform,sub:[b.game,NAMES[b.platform]].filter(Boolean).join(' · ')});
 const avgT=K.avg_today!=null?K.avg_today:null;
 const kStats=[{label:'Watching now',value:K.watching,f:'short'},avgT!=null?{label:'Average viewers',value:avgT,f:'short'}:null,{label:'Hours watched',value:K.hw_today,f:'short'},
  K.live_channels?{label:'Channels live',value:K.live_channels}:null].filter(Boolean);
 const dayBars=(D.daily||[]).slice(-14).map(z=>({label:dshort(z.day),value:z.peak}));
 const badge=(b,i,k,lab)=>({rank:i+1,line:'Ranked',name:b.name,scope:'Top streamers '+(GL?'worldwide':'in India')+' · '+PERB[per],value:b[k],f:k==='hw'?'short':'',metric:lab,avatar:big(b.logo),plat:b.platform});
 if(type==='chan'){const ch=CH[SHARESID];if(!ch)return null;const P=ch.periods||{},pk=P['30d']&&P['30d'].peak?'30d':'7d',PK=P[pk]||{},bi=(D.board||[]).findIndex(b=>b.sid===SHARESID);
  return {designs:['peak','tiles','badge','curve'],file:ch.name,data:{...base,kicker:(NAMES[ch.platform]||'')+' channel',date:pk==='30d'?'Last 30 days':'Last 7 days',title:ch.name,
   sub:[ch.game||'',ch.country||''].filter(Boolean).join(' · '),art:'',avatar:big(ch.logo),hero:{value:PK.peak,label:'Peak viewers',note:pk==='30d'?'last 30 days':'last 7 days'},
   stats:[{label:'Average viewers',value:PK.avg,f:'short'},{label:'Hours watched',value:PK.hw,f:'short'},PK.hours?{label:'Hours live',value:hmTxt(PK.hours)}:null,P.all&&P.all.peak?{label:'All-time peak',value:P.all.peak,f:'short'}:null].filter(Boolean),
   days:(ch.days||[]).slice().sort((a,b)=>a.day<b.day?-1:1).slice(-14).filter(z=>z.peak).map(z=>({label:dshort(z.day),value:z.peak})),
   badge:bi>=0?badge(D.board[bi],bi,'peak','peak viewers'):{line:'Peak viewers',name:ch.name,scope:pk==='30d'?'Last 30 days':'Last 7 days',value:PK.peak,metric:'watching at once',avatar:big(ch.logo),plat:ch.platform}},
   text:`${ch.name}: peak ${fmt(PK.peak)} in the ${pk==='30d'?'last 30 days':'last 7 days'}, ${fmt(PK.hw)} hours watched.`}}
 if(type==='now'||type==='chart'){const B=brd('peak');
  return {designs:type==='chart'?['curve','peak','tiles']:['peak','tiles','bars','curve','board','split'],file:(CAT||SEC||(GL?'global':'india'))+'-'+type,
   data:{...base,hero:{value:K.peak_today,label:'Peak viewers',note:'last 24 hours',at:K.peak_today_at?'at '+ctm(K.peak_today_at,{hour:'numeric',minute:'2-digit'})+' '+CZ.lb+(K.peak_lead?' · led by '+K.peak_lead.name:''):''},
    stats:kStats,items:B.map(b=>chItem(b,'peak')),itemsTitle:'Top channels',metric:'peak viewers',series:(D.series||[]).filter(p=>p[1]>0),days:dayBars,
    split:plat,splitTitle:'Watching now by platform',splitLabel:'watching now',splitF:'short'},
   text:`${sc}: peak ${full(K.peak_today)} watching at once today, ${full(K.hw_today)} hours watched.`}}
 if(type==='live'){const L=liveList().slice(0,12);
  return {designs:['board','bars','peak','split'],file:'top-live',data:{...base,kicker:'Live now',title:'Top live streams '+(GL?'worldwide':'in India'),
   hero:{value:L.reduce((a,s)=>a+(s.viewers||0),0),label:'Top '+L.length+' streams together',note:'watching now'},stats:kStats,
   items:L.map(s=>({name:s.name,value:s.viewers,img:big(s.logo),plat:s.platform,sub:[s.game,NAMES[s.platform]].filter(Boolean).join(' · ')})),itemsTitle:'Top live streams',metric:'watching now',
   split:plat,splitTitle:'Watching now by platform',splitLabel:'watching now',splitF:'short'},
   text:`Top live streams ${WHERE} right now: ${L.slice(0,3).map((s,i)=>`${i+1}. ${s.name} ${fmt(s.viewers)}`).join(' | ')}.`}}
 if(type==='pb'){const L=[...new Map([...(D.board||[]),...(D.live||[])].filter(x=>x.pb).map(x=>[x.sid,x])).values()].sort((a,b)=>Math.max(b.peak||0,b.viewers||0)-Math.max(a.peak||0,a.viewers||0)).slice(0,10);if(!L.length)return null;
  const pbB=s=>({line:'New personal best',name:s.name,scope:[s.game,NAMES[s.platform],today].filter(Boolean).join(' · '),value:Math.max(s.peak||0,s.viewers||0),metric:'peak viewers · best before '+fmt(s.was),avatar:big(s.logo),plat:s.platform});
  return {designs:['badge','board','bars'],variants:L.slice(1,4).map((s,i)=>({id:'pb'+(i+2),name:s.name,design:'badge',data:{badge:pbB(s)}})),file:'personal-bests',
   data:{...base,kicker:'Personal bests',title:'New personal bests today',items:L.map(s=>({name:s.name,value:Math.max(s.peak||0,s.viewers||0),img:big(s.logo),plat:s.platform,sub:'best before '+fmt(s.was)})),
    itemsTitle:'New personal bests',metric:'peak viewers',badge:pbB(L[0])},text:`New personal bests ${WHERE} today: ${L.slice(0,3).map(s=>`${s.name} ${fmt(Math.max(s.peak||0,s.viewers||0))}`).join(' | ')}.`}}
 if(type==='cats'){const R=(D.categories||[]).filter(g=>g.game!=='Other').sort((a,b)=>b.viewers-a.viewers).slice(0,12);
  return {designs:['board','bars','split'],file:'categories',data:{...base,kicker:'Live now',title:(SEC?SECNAME[SEC]:'Games')+' live now',sub:where+' · watching now',
   items:R.map(g=>({name:g.game,value:g.viewers,img:g.art,sq:1,sub:`${g.streams} live · top: ${g.top}`})),itemsTitle:(SEC?SECNAME[SEC]:'Games')+' live now',metric:'watching now',
   split:R.map(g=>({name:g.game,value:g.viewers})),splitTitle:'Share of watching now',splitLabel:'watching now',splitF:'short'},
   text:`${SEC?SECNAME[SEC]:'Games'} live now ${WHERE}: ${R.slice(0,3).map((g,i)=>`${i+1}. ${g.game} ${fmt(g.viewers)}`).join(' | ')}.`}}
 if(type==='tours'){const R=(D.tournaments||[]).slice(0,12);if(!R.length)return null;
  return {designs:['board','bars','peak'],file:'esports-live',data:{...base,kicker:'Esports',title:'Esports live now',sub:where+' · official streams and co-streams together',
   hero:{value:R[0].viewers,label:R[0].name,note:'watching now'},items:R.map(t=>({name:t.name,value:t.viewers,img:t.art,sq:1,sub:`${t.game} · ${t.streams} streams`})),itemsTitle:'Esports live now',metric:'watching now'},
   text:`Esports live now ${WHERE}: ${R.slice(0,3).map((t,i)=>`${i+1}. ${t.name} ${fmt(t.viewers)}`).join(' | ')}.`}}
 if(type==='sections'){const R=(D.sections||[]).filter(z=>z.viewers).slice(0,10);
  return {designs:['split','board','bars'],file:'sections',data:{...base,kicker:'Live now',title:'What people are watching',sub:where+' · by section, live now',
   items:R.map(z=>({name:z.name,value:z.viewers,img:(z.top&&z.top[0]||{}).logo?big(z.top[0].logo):'/caticon/'+z.key+'.svg',sub:`${z.channels} live · top: ${(z.top&&z.top[0]||{}).name||''}`})),itemsTitle:'By section',metric:'watching now',
   split:R.slice(0,6).map(z=>({name:z.name,value:z.viewers})),splitTitle:'What people are watching',splitLabel:'watching now',splitF:'short'},
   text:`What ${GL?'the world':'India'} is watching live right now: ${R.slice(0,3).map((z,i)=>`${i+1}. ${z.name} ${fmt(z.viewers)}`).join(' | ')}.`}}
 if(type==='hist'){const R=(D.history||[]).slice().sort((a,b)=>b.peak-a.peak).slice(0,10);if(!R.length)return null;
  return {designs:['bars','board'],file:'history',data:{...base,kicker:'Till date',title:(D.history_game||CATNAME)+' events',sub:'Peak viewers, official streams and co-streams together',
   items:R.map(h=>({name:h.name,value:h.peak,sub:h.date||h.day||''})),itemsTitle:(D.history_game||CATNAME)+' events',metric:'peak viewers'},text:`${D.history_game||CATNAME} viewership till date.`}}
 const lab={hw:'hours watched',peak:'peak viewers',avg:'average viewers'}[sort],B=boardList().slice(0,12);if(!B.length)return null;
 return {designs:['board','bars','badge'],variants:B.slice(1,3).map((b,i)=>({id:'rank'+(i+2),name:'#'+(i+2)+' '+b.name,design:'badge',data:{badge:badge(b,i+1,sort,lab)}})),file:'top-streamers',
  data:{...base,kicker:'Top streamers',date:PERB[per],title:'Top streamers '+(GL?'worldwide':'in India'),sub:sc+' · by '+lab,items:B.map(b=>chItem(b,sort)),itemsTitle:'Top streamers',itemsSub:sc+' · '+PERB[per],metric:lab,badge:badge(B[0],0,sort,lab),
   takeaways:B.slice(0,4).map((b,i)=>({head:`#${i+1} ${b.name}`,body:`${fmt(b[sort])} ${lab}${sort!=='peak'?' · peak '+fmt(b.peak):''}${b.game?' · '+b.game:''}`}))},
  text:`Top streamers ${WHERE}, ${PERB[per]} by ${lab}: ${B.slice(0,3).map((b,i)=>`${i+1}. ${b.name}`).join(' | ')}.`}}
async function openShare(type){if(!D)return;
 if(window.SK&&!openShare.classic){let st=null;try{st=dashStudio(type)}catch(e){console.log('studio',e)}
  if(st){const cl=async()=>{const[c0]=await card(type);return await new Promise(r=>{try{c0.toBlob(r,'image/png')}catch(e){r(null)}})};
   SK.open({...st,title:st.data.title,text:st.text+' '+PAGEURL+' @letsgrowesports',extra:[{id:'classic',name:'Classic',blob:cl}]});return}}
 try{await document.fonts.ready}catch(e){}const mi=document.getElementById('mimg');mi.removeAttribute('src');mi.alt='Making the image...';cur=null;setT('mhint','');document.getElementById('modal').classList.add('on');
 const name=`${CAT||SEC||(GL?'global':'india')}-${type}.png`,done=(b,text)=>{cur={blob:b,name,text};mi.src=URL.createObjectURL(b)};
 let [c,text]=await card(type);try{c.toBlob(b=>done(b,text),'image/png')}catch(e){LOGOS=false;[c,text]=await card(type);LOGOS=true;c.toBlob(b=>done(b,text),'image/png')}}
document.querySelectorAll('[data-share]').forEach(b=>b.onclick=()=>openShare(b.dataset.share));
document.getElementById('mclose').onclick=()=>document.getElementById('modal').classList.remove('on');
document.getElementById('modal').onclick=e=>{if(e.target.id==='modal')e.target.classList.remove('on')};
document.getElementById('mdl').onclick=()=>{if(!cur)return;const a=document.createElement('a');a.href=URL.createObjectURL(cur.blob);a.download=cur.name;a.click()};
document.getElementById('mcp').onclick=()=>{try{navigator.clipboard.writeText(PAGEURL)}catch(e){}setT('mhint','Link copied: '+PAGEURL)};
async function shareTo(app){if(!cur)return;const f=new File([cur.blob],cur.name,{type:'image/png'}),t=cur.text+' '+PAGEURL+' @letsgrowesports';
 if(/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)&&navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:t});return}catch(e){if(e&&e.name==='AbortError')return}}
 document.getElementById('mdl').click();
 if(app==='x')window.open('https://x.com/intent/post?text='+encodeURIComponent(cur.text+' '+PAGEURL+' via @letsgrowesports'),'_blank','noopener');
 else{window.open('https://www.instagram.com/','_blank','noopener');setT('mhint','Image downloaded. Upload it as a post or story on Instagram.')}}
document.getElementById('mig').onclick=()=>shareTo('ig');document.getElementById('mxb').onclick=()=>shareTo('x');
const QS=()=>'region='+REGION+(SEC?'&sec='+SEC:'')+(CAT?'&cat='+CAT:'');
async function load(){if(window.__F&&per==='today'){const f=window.__F;window.__F=null;const d=await f;if(d){D=d;LASTOK=Date.now();render();again();return}}try{const r=await fetch('/api/scene?'+QS()+'&period='+per+'&t='+Math.floor(Date.now()/20000),{cache:'no-store'});D=await r.json();LASTOK=Date.now();render();again()}catch(e){}}
// the first answer to a slow page is live data only (building): ask again until the 24-hour numbers are in
let AG=0,AGN=0;function again(){clearTimeout(AG);if(D&&D.building&&AGN<40){AGN++;AG=setTimeout(load,2500)}else AGN=0}
let LASTOK=0;function updLabel(){const a=LASTOK?Math.round((Date.now()-LASTOK)/1000):null,old=D&&D.updated&&Date.now()/1000-D.updated>600;
 setT('upd',old?'paused '+Math.round((Date.now()/1000-D.updated)/60)+' min':a===null?'-':a+'s ago')}
// lite=1 (24 Dec, speed): streams the page already has come as numbers only; name, title and logo are kept from
// before. A stream it doesn't have yet without them: the full list once (at most every 5 s).
let FULLAT=0,LBUSY=0;
async function loadLive(){if(!D||document.hidden||Date.now()-LBUSY<20000)return;LBUSY=Date.now();try{const r=await fetch('/api/scene/live?'+QS()+'&lite=1&t='+Math.floor(Date.now()/2000),{cache:'no-store'});const j=await r.json();
 if(j.lite){const old=new Map((D.live||[]).map(x=>[x.sid,x]));let miss=0;
  j.live=(j.live||[]).map(x=>{if(x.name!==undefined)return x;const o=old.get(x.sid);if(!o){miss++;return null}return {...o,...x}}).filter(Boolean);
  if(miss&&Date.now()-FULLAT>5000){FULLAT=Date.now();load()}}
 ['updated','fresh','india_total','live_total','live_count','kpis','sections','platforms','categories','tournaments','live'].forEach(k=>D[k]=j[k]);LASTOK=Date.now();render()}catch(e){}LBUSY=0}
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&D&&Date.now()-LASTOK>60000)load()});
load();setInterval(load,30000);setInterval(loadLive,2000);
setInterval(()=>{if(!D)return;updLabel();
 document.querySelectorAll('.ev .v[data-ns]').forEach(e=>{if(e.dataset.ns)e.textContent=cdTxt(+e.dataset.ns)})},1000);
</script>__SK__</body></html>"""


def hub_strap() -> str:
    """The owner's strap on the India and worldwide hubs, set in /admin/tools/events (kv hub_strap: on, kicker,
    title, text, link). Off unless switched on."""
    try:
        s = events.store.kv_get("hub_strap") or {}
    except Exception:
        return ""
    if not s.get("on") or not s.get("title"):
        return ""
    e = html.escape
    link = s.get("link") or "#"
    if not (link.startswith("/") or link.startswith("https://")):
        link = "#"
    return (f'<a class="hstr" href="{e(link)}"><span class="hk">{e(s.get("kicker") or "")}</span><b>{e(s["title"])}</b>'
            f'<span class="ht">{e(s.get("text") or "")}</span><i>&rarr;</i></a>'
            '<style>.hstr{display:grid;grid-template-columns:1fr auto;gap:2px 12px;margin-top:14px;padding:14px 16px;border:1px solid #3d5a12;'
            'background:linear-gradient(135deg,rgba(182,242,58,.14),rgba(124,92,255,.08));color:#fff;text-decoration:none}'
            '.hstr .hk{grid-column:1;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.1em;color:#b6f23a;text-transform:uppercase}'
            '.hstr b{grid-column:1;font:700 24px "Barlow Condensed",sans-serif;letter-spacing:.03em;text-transform:uppercase}'
            '.hstr .ht{grid-column:1;color:#d8d8e2;font-size:14px}.hstr i{grid-column:2;grid-row:1/4;align-self:center;font-style:normal;font-size:26px;color:#b6f23a}</style>')


def pmgc_banner() -> str:
    """PMGC 2026 Grand Finals on the India and worldwide hubs (owner, 11 Dec), while the event runs: watching now and
    peak (from /e/pmgc/now every 10 s), the 16 teams with flags, and Predict & Win until its picks lock (it removes
    itself at the lock, in the browser too, since this page is cached)."""
    from tracker import pmgcf
    if True:                                     # owner, 14 Dec: "remove the pmgc strap" (the event is over)
        return ""
    if events.PRESETS.get("pmgc", {}).get("ended"):
        return ""
    g = pmgcf.G
    lock = float(g.settings()["lock"])
    logos = "".join(f'<span class="pgt" title="{html.escape(t["n"])}"><img src="{t["logo"]}" alt="" loading="lazy" width="30" height="30">'
                    f'{f"<img class=pgf src={chr(34)}{t[chr(102)]}{chr(34)} alt={chr(34)}{chr(34)} width=14 height=10>" if t["f"] else ""}</span>'
                    for t in g.teams())
    pw = ("" if g.closed() else
          f'<a class="pgp" href="/predict/pmgc" data-until="{int(lock)}"><b>PREDICT &amp; WIN</b><span>Free to play · picks lock '
          f'{html.escape(g.fmt_ist(lock))}</span></a>')
    return ('<div class="pgb"><a class="pgm" href="/e/pmgc/"><span class="pgk">PUBG MOBILE GLOBAL CHAMPIONSHIP</span>'
            '<b class="pgn">PMGC 2026 GRAND FINALS</b><span class="pgs"><span id="pgnow">Official streams + every watch party</span>'
            '<span class="pgg">See the live numbers &rarr;</span></span>'
            f'<span class="pgl">{logos}</span></a>{pw}</div>'
            '<style>.pgb{margin-top:14px;border:1px solid #3a2a12;border-radius:14px;overflow:hidden;background:linear-gradient(90deg,#0b0b10 0,#0b0b10 36%,rgba(11,11,16,.55) 56%,rgba(11,11,16,.05) 100%),url(/elogo/PMGC26ART.webp) right 18%/64% auto no-repeat #0b0b10}.pgm{min-height:200px}'
            '@media(max-width:640px){.pgb{background:linear-gradient(180deg,rgba(9,9,13,.62) 0,rgba(9,9,13,.86) 42%,rgba(9,9,13,.97) 100%),url(/elogo/PMGC26ARTS.webp) center 22%/cover #0d0d12}.pgm{min-height:0}}'
            '.pgm{display:block;padding:16px 16px 12px;color:#fff;text-decoration:none}.pgk{display:block;font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.14em;color:#f5c542}'
            '.pgn{display:block;font:700 clamp(24px,6vw,34px)/1.05 "Barlow Condensed",sans-serif;letter-spacing:.02em;margin-top:4px;overflow-wrap:anywhere}'
            '.pgs{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font-size:14px;color:#e6e4da}.pgs b{color:#fff}.pgg{color:#f5c542;font-weight:600}'
            '.pgl{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}.pgt{position:relative;width:34px;height:34px;border-radius:8px;background:rgba(255,255,255,.06);display:grid;place-items:center}'
            '.pgt img{width:28px;height:28px;object-fit:contain}.pgt .pgf{position:absolute;right:-3px;bottom:-3px;width:14px;height:10px;border-radius:2px;object-fit:cover;box-shadow:0 0 0 1px #0d0d12}'
            '.pgp{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;padding:11px 16px;background:#b6f23a;color:#0b0b12;text-decoration:none}'
            '.pgp b{font:700 18px "Barlow Condensed",sans-serif;letter-spacing:.06em}.pgp span{font-size:13px;font-weight:600}'
            '@media(max-width:420px){.pgt{width:30px;height:30px}.pgt img{width:24px;height:24px}}</style>'
            "<script>(()=>{const f=n=>n>=1e6?(n/1e6).toFixed(2).replace(/\\.?0+$/,'')+'M':n>=1e3?Math.round(n/1e3)+'K':String(n);"
            "async function u(){if(document.hidden)return;try{const j=await (await fetch('/e/pmgc/now')).json();const e=document.getElementById('pgnow');"
            "if(e)e.innerHTML=j.on?'<b>'+f(j.now)+'</b> watching now'+(j.peak?' · peak '+f(j.peak):''):(j.peak?'Peak so far <b>'+f(j.peak)+'</b> · official streams + every watch party':'Official streams + every watch party')}catch(e){}}"
            "u();setInterval(u,10000)})()</script>" + eventpage.HIDE_AT_JS)


def build_html(cat: str = "", cat_name: str = "", region: str = "in", sec: str = "") -> str:
    region = "global" if region == "global" else "in"
    where = "worldwide" if region == "global" else "in India"
    if cat:
        title = f"{cat_name} live {where}: viewers and top streamers"
        desc = f"Every {cat_name} live stream {where} on YouTube, Kick and Twitch: watching now, top streamers today."
    elif sec:
        name = scene.SECTION_NAMES.get(sec, sec)
        title = f"{name} live {where}"
        desc = f"Every {name} live stream {where} on YouTube, Kick and Twitch, updated every 2 seconds."
    else:
        title = "Live Streaming " + ("Worldwide" if region == "global" else "in India") + ", Right Now"
        desc = (f"How many people are watching live streams {where} on YouTube, Kick and Twitch right now: top streams, "
                "top streamers, gaming, esports tournaments, IRL, news and more, updated every 2 seconds.")
    home = "/global" if region == "global" else "/india"
    qs = f"region={region}" + (f"&sec={sec}" if sec else "") + (f"&cat={cat}" if cat else "")
    banner = ""
    if cat == "bgmi" and not events.PRESETS.get("bmic", {}).get("ended"):   # BMIC key art only while it runs (owner, 4 Nov)
        pk = next((p for s, y, p in eventpage.event_peaks() if s == "BMIC" and y == "26"), 0)
        banner = ('<a class="evb" href="/e/bmic/"><img src="/elogo/BMIC26HERO.webp" alt="BMIC 2026" loading="lazy" width="1600" height="900">'
                  f'<span class="evt"><b>BMIC 2026</b><span>{f"Peak {pk}K watching at once · " if pk else ""}Full viewership: official + watch parties &rarr;</span></span></a>'
                  '<style>.evb{display:block;position:relative;margin-top:14px;border:1px solid var(--line);overflow:hidden;aspect-ratio:16/6;max-height:300px;text-decoration:none;color:#fff}'
                  '.evb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 40%}'
                  '.evt{position:absolute;left:0;right:0;bottom:0;padding:22px 14px 12px;background:linear-gradient(transparent,rgba(0,0,0,.85));display:flex;flex-direction:column}'
                  '.evt b{font:700 24px "Barlow Condensed",sans-serif;letter-spacing:.04em}.evt span{font-size:14px;color:#e6e6ee}'
                  '@media(max-width:640px){.evb{aspect-ratio:16/9}}</style>')
    if not cat and not sec:
        banner += pmgc_banner() + hub_strap()
    from tracker import askbox                 # the Ask box: worldwide and India hubs only (hidden until it's on)
    from tracker import ask as _ask       # owner, 5 Dec: not on the site until it is switched on for everyone;
    ask_html = askbox.html(region) if not cat and not sec and _ask.enabled() else ""   # tested on /admin/ask
    from tracker import pastpage
    past = pastpage.widget(cat_name, region, need=bool(cat)) if cat or sec == "esports" else ""
    return (PAGE.replace("__PASTEV__", past).replace("__PASTBTN__", pastpage.BTN if cat else "").replace("__ASKBOX__", ask_html).replace("__SK__", sharekit.TAG).replace("__G6__", "true" if __import__("tracker").scene.gta6_on() else "false").replace("__EVBANNER__", banner).replace("__QS__", qs).replace("__PANEL_JS__", PANEL_JS).replace("__PANEL_CSS__", PANEL_CSS).replace("__TITLE__", html.escape(title)).replace("__DESC__", html.escape(desc))
                .replace("__CATNAME__", json.dumps(cat_name)).replace("__CAT__", json.dumps(cat))
                .replace("__SEC__", json.dumps(sec)).replace("__REGION__", json.dumps(region))
                .replace("__SECTIONS__", json.dumps(scene.SECTIONS)).replace("__ALLG__", json.dumps([{"game": g, "slug": scene.slug(g)} for g, _ in scene.GAMES if scene.shown(g)])).replace("__TOPICS__", json.dumps(__import__("tracker.ytextra", fromlist=["x"]).CATEGORIES)).replace("__HOME__", home)
                .replace("__BRAND__", html.escape(eventpage.BRAND)).replace("__SITEURL__", json.dumps(eventpage.SITE_URL))
                .replace("__SOCIAL__", " · ".join(f'<a href="{html.escape(u, quote=True)}" target="_blank" rel="noopener">{html.escape(h)}</a>'
                                                     for _, u, h in eventpage.SOCIAL)))
