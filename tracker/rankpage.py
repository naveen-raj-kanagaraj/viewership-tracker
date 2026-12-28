"""/rankings and /india/rankings: leaderboards of channels for any day, week or month (IST), by hours watched, peak
or average viewers or hours streamed, filtered by category, streamer country and platform, with rank moves against
the period before. Data: /api/rank (scene.rankings). Tap a channel for its full analytics (shared with the
dashboard, scenepage.PANEL_JS)."""
import html
import json

from tracker import eventpage, scenepage, sharekit

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__ | __BRAND__ (beta)</title>
<meta name="description" content="Top live streamers __WHERE__ on YouTube, Kick, Twitch and TikTok for any day, week or month: hours watched, peak and average viewers, by category and country.">
<meta property="og:title" content="__TITLE__ | __BRAND__"><meta name="theme-color" content="#07051a">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:#0b0b12;--bg2:#121219;--card:#13131c;--card2:#1a1a26;--ink:#eeeef5;--muted:#8d8ca3;--line:#262636;--lime:#b6f23a;--purple:#a58bff;--red:#ff4d5e}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
body{background:radial-gradient(900px 420px at 85% -15%,rgba(124,92,255,.13),transparent 60%),var(--bg);min-height:100vh}a{color:inherit}
.top{position:sticky;top:0;z-index:30;background:rgba(11,11,18,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .in{max-width:1200px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.brand{color:var(--lime);font:700 18px "Barlow Condensed",sans-serif;text-transform:uppercase;text-decoration:none;letter-spacing:.04em;white-space:nowrap}
.beta{font:700 10px "Barlow Condensed",sans-serif;color:#0b0b12;background:var(--lime);padding:2px 6px;letter-spacing:.08em;margin-left:-6px}
.rg{display:inline-flex;border:1px solid var(--line);font:12px "Barlow Condensed",sans-serif;letter-spacing:.04em}.rg a{padding:4px 10px;text-decoration:none;color:var(--muted)}.rg a.on{background:var(--lime);color:#0b0b12}
.wrap{max-width:1200px;margin:0 auto;padding:0 16px 28px}
.crumb{font:12px "Barlow Condensed",sans-serif;color:var(--muted);margin-top:18px;letter-spacing:.04em}.crumb a{text-decoration:none}
h1{font:700 38px/1.05 "Barlow Condensed",sans-serif;margin:6px 0 4px;text-transform:uppercase}h1 em{font-style:normal;color:var(--purple)}
.intro{color:var(--muted);margin:0}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;align-items:center}
.seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--line);background:var(--card)}.seg button{background:none;border:0;color:var(--muted);font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:7px 11px;cursor:pointer}.seg button.on{background:var(--lime);color:#0b0b12}
select,.dt input,#cq{background:var(--card);border:1px solid var(--line);color:var(--ink);font:500 14px "Barlow",sans-serif;padding:6px 9px;max-width:220px}#cq::placeholder{color:var(--muted)}
.dt{display:inline-flex;align-items:center;border:1px solid var(--line);background:var(--card)}
#cshorts,#cgrow{background:var(--card);border:1px solid var(--line);color:var(--muted);font:600 12px "Barlow",sans-serif;letter-spacing:.05em;padding:7px 10px;cursor:pointer;white-space:nowrap}#cshorts[aria-pressed="true"],#cgrow[aria-pressed="true"]{color:#ffb547;border-color:#ffb547}
#crbtn{background:none;border:0;color:var(--ink);font:600 13px "Barlow",sans-serif;letter-spacing:.04em;padding:7px 10px;cursor:pointer;white-space:nowrap}#crbtn::after{content:"";display:inline-block;margin-left:8px;border:4px solid transparent;border-top-color:currentColor;vertical-align:-1px}
#cal{position:absolute;top:calc(100% + 6px);left:-1px;z-index:60;background:#15151f;border:1px solid var(--line);padding:10px;width:280px;box-shadow:0 10px 30px rgba(0,0,0,.55)}
#cal .calh{display:flex;align-items:center;justify-content:space-between;margin-bottom:6px}#cal .calh b{font:600 15px "Barlow",sans-serif}#cal .calh button{background:none;border:0;color:var(--ink);font-size:20px;line-height:1;padding:4px 12px;cursor:pointer}#cal .calh button:disabled{opacity:.25;cursor:default}
#cal .calg{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center}#cal .calg i{font-style:normal;font-size:11px;color:var(--muted);padding:4px 0}
#cal .calg button{background:none;border:0;color:var(--ink);font:500 14px "Barlow",sans-serif;padding:8px 0;cursor:pointer}#cal .calg button:hover:not(:disabled){box-shadow:inset 0 0 0 1px var(--lime)}
#cal .calg button.in{background:rgba(198,255,61,.14)}#cal .calg button.sel{background:var(--lime);color:#0b0b12;font-weight:700}#cal .calg button.td:not(.sel){text-decoration:underline;text-underline-offset:3px}#cal .calg button:disabled{opacity:.22;cursor:default}
#cal .calf{display:flex;justify-content:space-between;gap:8px;font-size:12.5px;color:var(--muted);margin-top:8px}#cal .calf button{background:none;border:0;color:var(--lime);font:600 12.5px "Barlow",sans-serif;cursor:pointer;padding:0}
@media(max-width:600px){#cal{position:fixed;left:50%;top:auto;bottom:16px;transform:translateX(-50%);width:min(330px,calc(100vw - 32px))}}.dt input{border:0;color-scheme:dark}.dt button{background:none;border:0;color:var(--ink);font-size:16px;padding:4px 10px;cursor:pointer}.dt button:disabled{opacity:.3;cursor:default}
.span{color:var(--muted);font-size:13px;margin-top:10px}
.podium{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.12fr) minmax(0,1fr);gap:10px;margin-top:14px;align-items:end}
.pd{min-width:0;background:var(--card);border:1px solid var(--line);padding:16px 12px 14px;text-align:center;text-decoration:none;position:relative;cursor:pointer;transition:transform .2s,border-color .2s}
.pd:hover{transform:translateY(-3px)}.pd.p1{border-color:#ffd23f;background:linear-gradient(180deg,rgba(255,210,63,.12),var(--card) 60%);padding-top:22px}.pd.p2{border-color:#9aa0b4}.pd.p3{border-color:#c46a2c}
.pd .md{font:700 28px "Barlow Condensed",sans-serif}.pd.p1 .md{color:#ffd23f;font-size:34px}.pd.p2 .md{color:#d9dde8}.pd.p3 .md{color:#ff9f5a}
.pd img,.pd .ph{width:64px;height:64px;border-radius:50%;object-fit:cover;display:grid;place-items:center;margin:6px auto;background:var(--card2);border:2px solid var(--line);font:700 18px "Barlow",sans-serif;color:var(--muted)}.pd.p1 img,.pd.p1 .ph{width:80px;height:80px;border-color:#ffd23f}
.pd .n{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pd .v{font:700 30px "Barlow Condensed",sans-serif;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pd .s{font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.list{background:var(--card);border:1px solid var(--line);margin-top:12px}
.lth{display:grid;grid-template-columns:44px 38px minmax(0,1fr) 90px 90px 90px;gap:10px;padding:8px 14px;border-bottom:1px solid var(--line);font:500 12px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.05em;background:var(--card2)}
.lth span:nth-child(n+3){text-align:right}
.row{display:grid;grid-template-columns:44px 38px minmax(0,1fr) 90px 90px 90px;gap:10px;align-items:center;padding:8px 14px;border-bottom:1px solid #1c1c29}
.row:hover{background:#171722}.rk{font:700 16px "Barlow Condensed",sans-serif;color:var(--muted);display:flex;flex-direction:column;line-height:1.1}
.row .nm{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.row .ds{font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .c{text-align:right;font:600 16px "Barlow Condensed",sans-serif}.row .c.m{color:var(--lime)}.row .c small{display:block;font:400 11px "Barlow",sans-serif;color:var(--muted)}
.lth .lc{grid-column:2 / span 2}
.lth .g,.row .gm{display:none}.grow1 .lth .g1,.grow2 .lth .g{display:block}
.grow1 .lth,.grow1 .row{grid-template-columns:44px 38px minmax(0,1fr) 90px 90px 90px 96px}.grow2 .lth,.grow2 .row{grid-template-columns:44px 38px minmax(0,1fr) 90px 90px 90px 96px 90px}
.dl{font:600 11px "Barlow Condensed",sans-serif}.dl.up{color:#3ddc84}.dl.dn{color:var(--red)}.dl.nw{color:var(--purple)}
.lv{color:var(--red);font:600 10px "Barlow Condensed",sans-serif;margin-right:4px}.lv:before{content:"\25CF ";}
.av{position:relative;width:38px;height:38px}.av img,.av .ph{width:38px;height:38px;border-radius:50%;object-fit:cover;background:var(--card2);border:1px solid var(--line);display:grid;place-items:center;font:700 12px "Barlow",sans-serif;color:var(--muted)}
.av .bd{position:absolute;right:-3px;bottom:-3px;width:15px;height:15px;border-radius:4px;display:grid;place-items:center;font:700 9px "Barlow",sans-serif;color:#0b0b12;border:2px solid var(--card)}.pf{font:500 11px Barlow,sans-serif;color:var(--muted);margin-left:6px;letter-spacing:.02em}
.btn{background:var(--lime);color:#0b0b12;border:0;font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:6px 11px;cursor:pointer;text-decoration:none}
.more{display:block;width:100%;background:var(--card2);border:0;color:var(--ink);font:14px "Barlow",sans-serif;padding:11px;cursor:pointer}.more:hover{color:var(--lime)}
.empty{padding:18px 14px;color:var(--muted)}.lbl{color:var(--red);font:12px "Barlow Condensed",sans-serif;letter-spacing:.06em;text-transform:uppercase}.muted{color:var(--muted)}
.cx [data-ch]{display:none}
.note{color:var(--muted);font-size:12px;margin-top:14px;line-height:1.6}
.busy #podium,.busy .list{opacity:.45;transition:opacity .15s;pointer-events:none}
__PANEL_CSS__
@media(max-width:700px){.wrap{padding:0 12px 20px}.top .in{padding:9px 12px;gap:10px}.brand{font-size:15px}h1{font-size:28px}
.filters{gap:6px}.seg button{padding:6px 8px;font-size:12px}select{max-width:48%}
.podium{gap:6px}.pd{padding:12px 6px}.pd img,.pd .ph{width:48px;height:48px}.pd.p1 img,.pd.p1 .ph{width:58px;height:58px}.pd .v{font-size:22px}.pd .md{font-size:22px}.pd.p1 .md{font-size:26px}.pd .s{display:none}
.lth{grid-template-columns:34px 34px minmax(0,1fr) 72px;gap:8px;padding:7px 10px}.lth span:nth-child(n+4){display:none}
.row{grid-template-columns:34px 34px minmax(0,1fr) 72px;gap:8px;padding:8px 10px}.row .c.x2,.row .c.x3,.row .c.g{display:none}.row .gm{display:block}.grow1 .lth .g,.grow2 .lth .g{display:none}.grow1 .lth,.grow1 .row,.grow2 .lth,.grow2 .row{grid-template-columns:34px 34px minmax(0,1fr) 72px}.av,.av img,.av .ph{width:34px;height:34px}
.cx{padding:10px 12px 12px}.cxc{grid-template-columns:1fr}.cxt td{font-size:14px;padding:4px 3px}.cxt th{padding:4px 3px;font-size:10px}.cxd div{grid-template-columns:52px minmax(0,1fr) 64px 50px}.cxd div span:nth-child(5){display:none}}
</style></head><body>
<div class="top"><div class="in"><a class="brand" href="__HOME__">__BRAND__</a><span class="beta">BETA</span><span class="rg"><a href="/global/rankings" class="__GON__">GLOBAL</a><a href="/india/rankings" class="__ION__">INDIA</a></span></div></div>
<div class="wrap">
<div class="crumb"><a href="__HOME__">__WHERECAP__</a> / RANKINGS</div>
<h1>Top streamers <em>__WHERE__</em></h1>

<div class="filters"><div class="seg" id="mode"></div></div>
<div class="filters" id="cf" style="display:none"><div class="seg" id="cplat"></div><div class="seg" id="cmetric"></div><select id="cper" aria-label="Period"></select><input id="cq" type="search" placeholder="Search channel" aria-label="Search channel" autocomplete="off" style="min-width:160px"><button type="button" id="cshorts" aria-pressed="false" title="Channels streaming in the YouTube Shorts feed, where every swipe counts as a viewer. Never in the views lists.">INCLUDE SHORTS LIVES</button><button type="button" id="cgrow" aria-pressed="false" title="Adds followers (YouTube: subscribers) and views gained in the period to every channel, whatever the list is ranked by.">INCLUDE FOLLOWERS GAINED</button><span class="dt" id="crng" style="display:none;position:relative"><button type="button" id="crbtn" aria-haspopup="dialog" aria-label="Pick dates">DATES</button><div id="cal" role="dialog" aria-label="Pick dates" style="display:none"></div></span>
 <select id="ccat"><option value="">All categories</option></select><span style="position:relative;display:inline-block"><input id="cgame" placeholder="All games (type to search)" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" style="background:var(--card,#16161f);color:inherit;border:1px solid #2a2a3a;border-radius:8px;padding:8px 10px;font:inherit;min-width:220px;width:100%;box-sizing:border-box"><div id="cgsug" style="display:none;position:absolute;left:0;right:0;top:100%;margin-top:4px;z-index:50;background:#16161f;border:1px solid #2a2a3a;border-radius:8px;max-height:280px;overflow-y:auto;-webkit-overflow-scrolling:touch"></div></span><datalist id="cgames"></datalist><select id="cctry"><option value="">All countries</option></select>
 <select id="srange" title="Which ranks to share"></select><button class="btn" id="cshare">SHARE</button></div>
<div class="filters" id="lf">
 <div class="seg" id="period"></div>
 <div class="dt"><button id="prev" aria-label="Earlier">&#8249;</button><input type="date" id="date"><button id="next" aria-label="Later">&#8250;</button></div>
 <div class="seg" id="metric"></div>
 <select id="cat"><option value="">All categories</option></select>
 <select id="country"><option value="">All countries</option></select>
 <div class="seg" id="plat"></div>
 <div class="seg" id="secs"></div>
 <button class="btn" id="share">SHARE TOP 10</button>
</div>
<div class="span" id="span"></div>
<div class="podium" id="podium"></div>
<div class="list"><div class="lth"><span>#</span><span class="lc">STREAMER</span><span id="h1c">HOURS WATCHED</span><span id="h2c">PEAK</span><span id="h3c">AVG</span><span id="h4c" class="g g1"></span><span id="h5c" class="g"></span></div><div id="rows"></div><button class="more" id="more"></button></div>

</div>
<div class="modal" id="modal" style="position:fixed;inset:0;z-index:60;background:rgba(3,2,12,.82);display:none;align-items:center;justify-content:center;padding:16px"><div style="background:var(--bg2);border:1px solid var(--line);padding:14px;max-width:440px;width:100%;max-height:94vh;overflow:auto">
 <div class="seg" id="mfmt" style="margin-bottom:8px"><button data-f="post" class="on">POST 4:5</button><button data-f="story">STORY 9:16</button></div><img id="mimg" alt="Share card" style="width:100%;max-height:70vh;object-fit:contain;display:block;border:1px solid var(--line);margin-bottom:10px"><div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="mshare">SHARE</button><button class="btn" id="mdl">DOWNLOAD</button><button class="btn" id="mcopy">COPY LINK</button><button class="btn" id="mclose" style="background:none;color:var(--muted);border:1px solid var(--line)">CLOSE</button></div></div></div>
<script>
const REGION=__REGION__,GL=REGION==='global',RP=GL?'/global':'/india',SITE=__SITEURL__,WHERE=GL?'worldwide':'in India';
const NAMES={youtube:'YouTube',kick:'Kick',twitch:'Twitch',all:REGION==='in'?'YouTube, Twitch & Kick':'YouTube, Twitch, Kick & TikTok'},   // TikTok is banned in India (owner, 29 Nov)
 // all platforms: the same creator's channel on another platform, folded into one entry (owner, 24 Nov)
 ALSO=(x,f)=>(x.also||[]).map(a=>'also on '+NAMES[a.platform]+(f&&a.value!=null?' '+f(a.value):'')).join(' · '),COL={youtube:'#ff4d5e',kick:'#53fc18',twitch:'#a970ff',tiktok:'#ff2a6d'},MEDAL=['#ffd23f','#d9dde8','#ff9f5a'];
const MET={hw:['HOURS WATCHED',v=>fmt(v)+'h'],peak:['PEAK VIEWERS',v=>fmt(v)],avg:['AVG VIEWERS',v=>fmt(v)],hours:['HOURS LIVE',v=>v+'h'],
 sc:['SUPER CHATS',v=>money(v)],vg:['VIEWS GAINED',v=>'+'+fmt(v)]};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>{n=+n||0;return n>=1e9?(n/1e9).toFixed(2)+'B':n>=1e7?(n/1e6).toFixed(1)+'M':n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e4?(n/1e3).toFixed(1)+'K':Math.round(n).toLocaleString('en-IN')};
const full=n=>Math.round(+n||0).toLocaleString(location.pathname.startsWith('/india')?'en-IN':'en-US');   // worldwide pages: 7,079,086; India: 70,79,086
const ist=(ts,o)=>new Date(ts*1000).toLocaleString('en-IN',Object.assign({timeZone:'Asia/Kolkata'},o));
const CZ=location.pathname.startsWith('/india')?{tz:'Asia/Kolkata',lb:'IST',loc:'en-IN'}:{tz:'America/Chicago',lb:'CT',loc:'en-US'};   // share cards: Central Time on worldwide pages, IST on India
const ctm=(ts,o)=>new Date(ts*1000).toLocaleString(CZ.loc,Object.assign({timeZone:CZ.tz},o));
const ago=ts=>{const s=Date.now()/1000-ts;return s<120?'just now':s<3600?Math.round(s/60)+' min ago':s<86400?Math.round(s/3600)+' h ago':Math.round(s/86400)+' d ago'};
const ini=s=>esc(String(s||'?').replace(/[^A-Za-z0-9]/g,'').slice(0,2).toUpperCase()||'?');
function imgErr(i){if(!i.dataset.r&&i.dataset.sid){i.dataset.r=1;i.src='/api/logo?sid='+encodeURIComponent(i.dataset.sid)}else{const s=document.createElement('span');s.className='ph';s.textContent=i.dataset.ini||'';i.replaceWith(s)}}
const av=x=>`<span class="av">${x.logo||x.sid?`<img src="${esc(x.logo||('/api/logo?sid='+encodeURIComponent(x.sid)))}" alt="" loading="lazy" referrerpolicy="no-referrer" data-sid="${esc(x.logo?x.sid||'':'')}" data-ini="${ini(x.name)}" onerror="imgErr(this)">`:`<span class="ph">${ini(x.name)}</span>`}</span>`;
const dl=d=>d===null?'<span class="dl nw">NEW</span>':d>0?`<span class="dl up">&#9650;${d}</span>`:d<0?`<span class="dl dn">&#9660;${-d}</span>`:'<span class="dl" style="color:var(--muted)">=</span>';
const liveMap=()=>{const m={};(R?R.rows:[]).forEach(x=>{if(x.now)m[x.sid]=x.now});return m};
const JC=new Map();let SEQ=0,CN=25;
async function getJ(u,ttl,force){const h=JC.get(u);if(!force&&h&&Date.now()-h.t<ttl)return h.j;const j=await (await fetch(u)).json();JC.set(u,{t:Date.now(),j});return j}
function pre(u,ttl){const h=JC.get(u);if(h&&Date.now()-h.t<ttl)return;fetch(u).then(r=>r.json()).then(j=>JC.set(u,{t:Date.now(),j})).catch(()=>{})}
const busy=on=>document.body.classList.toggle('busy',on);
const Q=new URLSearchParams(location.search);
let S={period:['day','3d','week','month','3m','6m','ytd','1y','all'].includes(Q.get('period'))?Q.get('period'):'day',metric:Q.get('metric')||'hw',date:Q.get('date')||'',cat:Q.get('cat')||'',country:Q.get('country')||'',platform:Q.get('platform')||'',sec:Q.get('sec')||''};
let R=null,OPEN=null,ALL=false;
// One list (owner, 18 Nov): every channel; streamers carry their live numbers (peak, average, hours watched) and a
// LIVE tag, upload-only channels have none and sit out the live rankings. Old "live streamers" links open the same.
const LIVEQ=Q.get('mode')==='live'||(!Q.get('mode')&&(Q.get('period')||Q.get('cat')||Q.get('sec')));
let MODE='channels',C={platform:['youtube','twitch','kick','all'].includes(Q.get('platform'))?Q.get('platform'):(Q.get('metric')?'youtube':'all'),base:Q.get('platform')||Q.get('metric')?'views':'peak',per:'7d',country:Q.get('country')||(GL?'':'IN'),category:Q.get('category')??'',game:Q.get('game')||''},CR=null;
if(C.platform==='youtube'&&!Q.has('category'))C.category='Gaming';   // YouTube rankings are gaming unless another category is picked
if(MODE==='channels')S.metric='hw';
if(LIVEQ){const PM={day:'24h','3d':'3d',week:'7d',month:'30d','3m':'3m','6m':'6m',ytd:'ytd','1y':'1y',all:'all'},BM={hw:'live',peak:'peak',avg:'avg'};
 C.base=BM[Q.get('metric')]||'live';C.per=PM[Q.get('period')]||'24h';C.platform=['youtube','twitch','kick'].includes(Q.get('platform'))?Q.get('platform'):'all';
 C.metric=C.base+'_'+C.per;if(Q.get('cat'))C.gslug=Q.get('cat')}
const PERS=[['24h','Last 24 hours','24H'],['3d','Last 3 days','3 DAYS'],['7d','Last 7 days','7 DAYS'],['30d','Last 30 days','30 DAYS'],['3m','Last 3 months','3 MONTHS'],['6m','Last 6 months','6 MONTHS'],['ytd','This year','THIS YEAR'],['1y','Last 12 months','12 MONTHS'],['all','Lifetime','LIFETIME'],['range','Pick dates','DATES']];
{const qm=Q.get('metric')||'',LEG={vday:['views','24h'],v7:['views','7d'],growth:['views','30d'],views:['views','all'],size:['subs','all'],live:['live','30d'],eng:['eng','3m'],likes:['likes','3m'],medv:['medv','3m']};
 const mm=qm.match(/^(views|subs|live|peak|avg|eng|likes|medv)_(24h|3d|7d|30d|3m|6m|ytd|1y|all)$/);if(mm){C.base=mm[1];C.per=mm[2]}else if(LEG[qm]){[C.base,C.per]=LEG[qm]}
 if(!['youtube'].includes(C.platform)&&!['subs','live','views','peak','avg'].includes(C.base))C.base='subs';C.metric=C.base+'_'+C.per}
C.shorts=Q.get('shorts')==='1';C.grow=Q.get('grow')==='1';
if(/^\d{4}-\d{2}-\d{2}$/.test(Q.get('from')||'')&&/^\d{4}-\d{2}-\d{2}$/.test(Q.get('to')||'')){C.per='range';C.from=Q.get('from');C.to=Q.get('to');if(!['peak','avg','live','views','subs','eng','likes','medv'].includes(C.base))C.base='peak';C.metric=C.base+'_range'}
const YT=()=>C.platform==='youtube';
// any dates (owner, 29 Nov: "give an option to choose the dates"): IST days, peak / average / hours watched
const ISTD=(o=0)=>new Date(Date.now()+o*864e5).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'});
const RLAB=()=>{if(!C.from||!C.to)return 'DATES';const a=new Date(C.from+'T12:00:00'),b=new Date(C.to+'T12:00:00'),m=d=>d.toLocaleDateString('en-GB',{month:'short'}).toUpperCase();
 return C.from===C.to?`${b.getDate()} ${m(b)} ${b.getFullYear()}`:(a.getMonth()===b.getMonth()&&a.getFullYear()===b.getFullYear()?`${a.getDate()}\u2013${b.getDate()} ${m(b)}`:`${a.getDate()} ${m(a)} \u2013 ${b.getDate()} ${m(b)}`)+' '+b.getFullYear()};
// whole months, for the owner only (owner, 1 Dec: "give me an option to select monthly, only for me as admin"):
// a month is the date view from its 1st to its last day (the current month up to today)
let ADM=false;
(async()=>{try{const A=window.LGE_AUTH;ADM=!A||!A.on?true:!!((await (window.LGE_ME||Promise.resolve({})))||{}).admin}catch(e){ADM=false}if(ADM)setTimeout(()=>{if(MODE==='channels'&&CR)goCh()},0)})();
const MONS=()=>{const out=[],t=ISTD(),[ty,tm]=t.split('-').map(Number);for(let k=0;k<12;k++){const d=new Date(Date.UTC(ty,tm-1-k,1)),y=d.getUTCFullYear(),m=d.getUTCMonth()+1,mm=String(m).padStart(2,'0'),
  last=new Date(Date.UTC(y,m,0)).getUTCDate(),f=`${y}-${mm}-01`,e=`${y}-${mm}-${String(last).padStart(2,'0')}`;if(e<(CR&&CR.history_from||'2026-09-01'))break;
  out.push({v:'mon:'+y+'-'+mm,from:f,to:e>t?t:e,label:d.toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'})+(e>t?' (so far)':'')})}return out};
const MONOF=()=>C.per==='range'&&!C.custom&&MONS().find(m=>m.from===C.from&&m.to===C.to)||null;   // dates picked by hand stay dates, even when they happen to match a month (6 Dec: 1-7 Dec looked like "December" and hid the dates)
const PLAB=p=>p==='range'?(MONOF()?MONOF().label.toUpperCase():RLAB()):(PERS.find(x=>x[0]===p)||[])[2]||'';
const CML=m=>{const [b,p]=m.split('_'),L=PLAB(p);if(b==='views')return YT()?(p==='all'?'TOTAL VIEWS':'VIEWS, '+L):(p==='all'?'PAST STREAM VIEWS':'PAST STREAM VIEWS, '+L);if(b==='subs')return p==='all'?(YT()?'SUBSCRIBERS':'FOLLOWERS'):(YT()?'SUBS GAINED, ':'FOLLOWERS GAINED, ')+L;
 if(b==='live')return 'HOURS WATCHED, '+L;if(b==='peak')return 'PEAK LIVE VIEWERS, '+L;if(b==='avg')return 'AVG LIVE VIEWERS, '+L;return ({eng:'ENGAGEMENT',likes:'LIKE RATE',medv:'TYPICAL VIEWS'})[b]+', '+L};
const CMS=()=>C.per==='range'&&!(MONOF()&&(!CR||CR.month_x))?[['peak','PEAK LIVE'],['avg','AVG LIVE'],['live','HOURS WATCHED']]:C.platform==='all'?[['peak','PEAK LIVE'],['avg','AVG LIVE'],['live','HOURS WATCHED'],...(C.grow?[['subs','FOLLOWERS']]:[])]:YT()?[['views','VIEWS'],['subs','SUBSCRIBERS'],['peak','PEAK LIVE'],['avg','AVG LIVE'],['live','HOURS WATCHED'],['eng','ENGAGEMENT'],['likes','LIKE RATE'],['medv','TYPICAL VIEWS']]:[['peak','PEAK LIVE'],['avg','AVG LIVE'],['live','HOURS WATCHED'],['views','VIEWS'],['subs','FOLLOWERS']];
const CMV=(m,v)=>{if(v==null)return '-';const [b,p]=m.split('_');if(b==='eng'||b==='likes')return (v*100).toFixed(v<.1?2:1)+'%';if(b==='live')return fmt(v)+'h';
 if((b==='views'&&YT()||b==='subs')&&p!=='all')return (v>0?'+':'')+fmt(v);return fmt(v)};
const OTHERS=()=>{const p=C.per,b=C.base;if(b==='subs'&&C.platform==='all')return ['peak_'+p,'live_'+p];if(b==='peak')return ['avg_'+p,'live_'+p];if(b==='avg')return ['peak_'+p,'live_'+p];if(b==='live')return ['peak_'+p,'avg_'+p];return b==='views'&&!YT()?['subs_'+p,'live_'+p]:b==='views'?['subs_'+p,'views_all']:b==='subs'?(YT()?['views_'+p,'subs_all']:['views_'+p,'live_'+p]):b==='views'&&!YT()?['subs_'+p,'live_'+p]:b==='eng'?['likes_'+p,'medv_'+p]:b==='likes'?['eng_'+p,'medv_'+p]:b==='medv'?['eng_'+p,'subs_all']:['subs_'+p,'subs_all']};
// followers and views gained next to any list (owner, 28 Dec: with a category picked "its not showing followers gained etc. it
// can be include/exclude"). Dates picked by hand have no gains, only whole months do
const GROWOK=()=>C.per!=='range'||!!(CR&&CR.month_x),EXTRA=()=>!C.grow||!GROWOK()?[]:['subs_'+C.per,'views_'+C.per].filter(m=>m!==C.metric&&!OTHERS().includes(m)),
 XSH=m=>XLB(m).split(' ')[0].toLowerCase(),XLB=m=>(m[0]==='s'?(YT()?'SUBSCRIBERS':'FOLLOWERS'):'VIEWS')+(C.per==='all'?'':' GAINED'),XV=(m,v)=>v==null?'-':(C.per!=='all'&&v>0?'+':'')+fmt(v);
function setMode(m){m='channels';MODE=m;document.querySelector('h1').innerHTML=(m==='live'?'Top streamers ':'Top channels ')+`<em>${WHERE}</em>`;document.getElementById('lf').style.display=m==='live'?'':'none';document.getElementById('cf').style.display=m==='channels'?'':'none';document.querySelector('.lth .lc').textContent=m==='live'?'STREAMER':'CHANNEL';
 document.getElementById('mode').style.display='none';m==='live'?go():goCh()}
// a calendar for "Pick dates" (owner, 6 Dec): first tap the first day, then the last; days without data are greyed out
let CAL=null,OPENCAL=false;
const P2=n=>String(n).padStart(2,'0');
function calOpen(){const [y,m]=(C.from||ISTD()).split('-').map(Number);CAL={y,m,a:C.from||'',b:C.to||'',pick:0};calDraw();document.getElementById('cal').style.display=''}
function calClose(){const el=document.getElementById('cal');if(el)el.style.display='none';CAL=null}
function calDraw(){const el=document.getElementById('cal'),mn=CR&&CR.history_from||'2026-09-01',mx=ISTD(),ym=CAL.y+'-'+P2(CAL.m);
 const first=new Date(Date.UTC(CAL.y,CAL.m-1,1)),n=new Date(Date.UTC(CAL.y,CAL.m,0)).getUTCDate(),off=(first.getUTCDay()+6)%7,lo=CAL.a,hi=CAL.b||CAL.a;
 let h=`<div class="calh"><button type="button" data-n="-1" aria-label="Earlier month"${ym<=mn.slice(0,7)?' disabled':''}>&#8249;</button><b>${first.toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'})}</b><button type="button" data-n="1" aria-label="Later month"${ym>=mx.slice(0,7)?' disabled':''}>&#8250;</button></div><div class="calg">`
  +['M','T','W','T','F','S','S'].map(x=>`<i>${x}</i>`).join('')+'<span></span>'.repeat(off);
 for(let d=1;d<=n;d++){const s=ym+'-'+P2(d),c=[(s===lo||s===hi)&&lo?'sel':'',lo&&s>lo&&s<hi?'in':'',s===mx?'td':''].join(' ').trim();
  h+=`<button type="button" data-d="${s}"${c?` class="${c}"`:''}${s<mn||s>mx?' disabled':''}>${d}</button>`}
 h+=`</div><div class="calf"><span>${CAL.pick?'Now tap the last day':'Tap the first day'}</span>${CAL.pick?'<button type="button" data-one="1">Just this day</button>':''}</div>`;el.innerHTML=h}
function calSet(a,b){if(b<a)[a,b]=[b,a];calClose();C.per='range';C.custom=true;if(a===C.from&&b===C.to)return;C.from=a;C.to=b;goCh()}
document.addEventListener('click',e=>{const t=e.target;
 if(t.closest&&t.closest('#crbtn')){CAL?calClose():calOpen();return}
 const cal=t.closest&&t.closest('#cal');if(!cal){if(CAL)calClose();return}
 const b=t.closest('button');if(!b||b.disabled||!CAL)return;
 if(b.dataset.n){CAL.m+=+b.dataset.n;if(CAL.m<1){CAL.m=12;CAL.y--}if(CAL.m>12){CAL.m=1;CAL.y++}calDraw();return}
 if(b.dataset.one){calSet(CAL.a,CAL.a);return}
 const d=b.dataset.d;if(!d)return;if(!CAL.pick){CAL.a=d;CAL.b='';CAL.pick=1;calDraw()}else calSet(CAL.a,d)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&CAL)calClose()});
async function goCh(){if(!CMS().some(x=>x[0]===C.base))C.base=CMS()[0][0];C.metric=C.base+'_'+C.per;
 const p=new URLSearchParams({platform:C.platform,metric:C.metric});if(C.per==='range'){p.set('from',C.from);p.set('to',C.to)}if(C.country)p.set('country',C.country);if(C.category)p.set('category',C.category);if(C.game)p.set('game',C.game);if(C.shorts&&C.platform!=='twitch'&&C.platform!=='kick')p.set('shorts','1');
 history.replaceState(null,'',location.pathname+'?'+new URLSearchParams({mode:'channels',...Object.fromEntries(p),...(C.grow?{grow:'1'}:{})}));
 if(CN>100)p.set('limit','1000');
 if(C.q)p.set('q',C.q);
 const my=++SEQ;busy(true);let J;try{J=await getJ('/api/topch?'+p,60000)}catch(e){busy(false);return}if(my!==SEQ)return;busy(false);CR=J;
 if(C.per==='range'&&J.metric&&J.metric!==C.metric){C.metric=J.metric;C.base=J.metric.split('_')[0]}   // that tab isn't there for these dates
 if(!CR.updated){setTimeout(()=>{if(MODE==='channels'){JC.delete('/api/topch?'+p);goCh()}},15000)}
 setTimeout(()=>CMS().forEach(([b])=>{if(b!==C.base){const q=new URLSearchParams(p);q.set('metric',b+'_'+C.per);pre('/api/topch?'+q,60000)}}),600);
 seg('cplat',[['all','ALL PLATFORMS'],['youtube','YOUTUBE'],['twitch','TWITCH'],['kick','KICK']],C.platform,v=>{if(v!==C.platform)C.base=v==='youtube'?'views':'peak';C.platform=v;C.category=v==='youtube'?'Gaming':'';C.game='';goCh()});
 seg('cmetric',CMS(),C.base,v=>{C.base=v;goCh()});
 const cpe=document.getElementById('cper'),MO=MONOF();cpe.innerHTML=PERS.map(([v,l])=>`<option value="${v}"${v===C.per&&!MO?' selected':''}>${l}</option>`).join('')
  +(ADM?'<optgroup label="Months">'+MONS().map(m=>`<option value="${m.v}"${MO&&MO.v===m.v?' selected':''}>${esc(m.label)}</option>`).join('')+'</optgroup>':'');
 cpe.onchange=e=>{const v=e.target.value,mo=MONS().find(m=>m.v===v);if(mo){C.per='range';C.custom=false;C.from=mo.from;C.to=mo.to;goCh();return}
  const was=C.per;C.per=v;if(v==='range'){C.custom=true;if(!(C.from&&C.to)||was!=='range'){C.to=ISTD();C.from=ISTD(-6)}OPENCAL=true}goCh()};
 {const sb=document.getElementById('cshorts');sb.style.display=C.platform==='twitch'||C.platform==='kick'?'none':'';sb.setAttribute('aria-pressed',C.shorts?'true':'false');sb.onclick=()=>{C.shorts=!C.shorts;goCh()}}
 {const gb=document.getElementById('cgrow');gb.style.display=GROWOK()?'':'none';gb.textContent='INCLUDE '+(YT()?'SUBSCRIBERS':'FOLLOWERS')+(C.per==='all'?'':' GAINED');gb.setAttribute('aria-pressed',C.grow?'true':'false');gb.onclick=()=>{C.grow=!C.grow;goCh()}}
 {const cr=document.getElementById('crng');cr.style.display=C.per==='range'&&!MO?'':'none';document.getElementById('crbtn').textContent=RLAB();
  if(OPENCAL&&C.per==='range'&&!MO){OPENCAL=false;calOpen()}}
 const cc=document.getElementById('ccat');cc.innerHTML=`<option value="">${YT()?'All YouTube categories':'All sections'}</option>`+(CR.categories||[]).map(x=>`<option${x===C.category?' selected':''}>${esc(x)}</option>`).join('');
 if(C.gslug){const sl=x=>x.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');const g=(CR.games||[]).find(x=>sl(x)===C.gslug);delete C.gslug;if(g){C.game=g;return goCh()}}
 const cg=document.getElementById('cgame');if(C.game&&!(CR.games||[]).includes(C.game)&&!(CR.games||[]).length){C.game=''}
 document.getElementById('cgames').innerHTML=(CR.games||[]).map(x=>`<option value="${esc(x)}">`).join('');if(document.activeElement!==cg)cg.value=C.game||'';cg.style.display=(CR.games||[]).length?'':'none';
 const ct=document.getElementById('cctry');ct.innerHTML='<option value="">All countries</option>'+(CR.countries||[]).map(x=>`<option value="${x.code}"${x.code===C.country?' selected':''}>${esc(x.name)}</option>`).join('');
 cc.onchange=e=>{C.category=e.target.value;goCh()};cg.onchange=e=>{const v=e.target.value.trim().toLowerCase(),G=CR.games||[];const g=!v?'':G.find(x=>x.toLowerCase()===v)||G.find(x=>x.toLowerCase().startsWith(v))||G.find(x=>x.toLowerCase().includes(v));if(g===undefined){cg.value=C.game||'';return}C.game=g;cg.value=g;goCh()};cg.onfocus=()=>{cg.select();typed=false;sug()};
 // Suggestions drawn by the page (phones don't show <datalist> suggestions while typing)
 let typed=false;const sb=document.getElementById('cgsug'),sug=()=>{const v=typed?cg.value.trim().toLowerCase():'',G=CR.games||[];
  const L=(!v?G:[...G.filter(x=>x.toLowerCase().startsWith(v)),...G.filter(x=>!x.toLowerCase().startsWith(v)&&x.toLowerCase().includes(v))]).slice(0,30);
  sb.innerHTML='<div data-g="" style="padding:10px 12px;cursor:pointer;color:#b6f23a;font-weight:600">All games</div>'+L.map(x=>`<div data-g="${esc(x)}" style="padding:10px 12px;cursor:pointer;border-top:1px solid #222230">${esc(x)}</div>`).join('');
  sb.style.display=''};
 cg.oninput=()=>{typed=true;sug()};cg.onblur=()=>setTimeout(()=>{sb.style.display='none'},200);
 cg.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();const f=sb.querySelector('[data-g]:not([data-g=""])');if(f&&cg.value.trim()){cg.value=f.dataset.g}cg.blur();cg.onchange({target:cg})}};
 sb.onpointerdown=e=>{const d=e.target.closest('[data-g]');if(!d)return;e.preventDefault();sb.style.display='none';cg.value=d.dataset.g;cg.blur();
  if(!d.dataset.g){C.game='';goCh()}else cg.onchange({target:cg})};ct.onchange=e=>{C.country=e.target.value;goCh()};
 const others=OTHERS(),extra=EXTRA();
 document.body.classList.toggle('grow1',extra.length===1);document.body.classList.toggle('grow2',extra.length===2);
 ['h4c','h5c'].forEach((id,i)=>document.getElementById(id).textContent=extra[i]?XLB(extra[i]):'');
 ['h1c','h2c','h3c'].forEach((id,i)=>document.getElementById(id).textContent=CML([C.metric,...others][i]).replace(', '+PLAB(C.per),''));
 document.getElementById('span').textContent=`${full(CR.total)} ${NAMES[C.platform]} channels${C.category?' in '+C.category:''}${C.game?' making '+C.game:''}${C.country?' from '+((CR.countries.find(x=>x.code===C.country)||{}).name||C.country):''} · ranked by ${CML(C.metric).toLowerCase()} · updated ${CR.updated?Math.round((Date.now()/1000-CR.updated)/60)+' min ago':'soon'}`+(()=>{const H=CR.history_from,need={'3d':3,'7d':7,'30d':30,'3m':90,'6m':180,'1y':365}[C.per]??(C.per==='ytd'?Math.floor((Date.now()-new Date(new Date().getFullYear(),0,1))/864e5):0);
  if(!H||!['views','subs'].includes(C.base)||!need)return '';const days=Math.floor((Date.now()-new Date(H+'T00:00:00'))/864e5);return days<need?` · tracking began ${new Date(H+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'})}, so this shows the gain since then`:''})();
 {const q=document.getElementById('cq');if(q&&!q.dataset.on){q.dataset.on=1;q.value=C.q||'';let tq;q.oninput=()=>{clearTimeout(tq);tq=setTimeout(()=>{C.q=q.value.trim();goCh()},350)}}}
 if(C.q)document.getElementById('span').textContent=`${full(CR.matches||0)} channel${CR.matches===1?'':'s'} matching "${C.q}" in ${full(CR.total)} ranked · ${CML(C.metric).toLowerCase()}`+((CR.elsewhere||[]).length?' · not in this list: '+CR.elsewhere.map(e=>`${e.name} (${e.why})`).join('; '):'');
 fillRange();const L=CR.rows||[],P=C.q?[]:L.slice(0,3),ord=P.length===3?[P[1],P[0],P[2]]:P,link=x=>`${RP}/ch/${encodeURIComponent(x.sid)}`;
 document.getElementById('podium').innerHTML=ord.map(x=>`<a class="pd p${x.rank}" href="${link(x)}" style="text-decoration:none"><div class="md">#${x.rank}</div>${x.logo?`<img src="${esc(x.logo)}" alt="" referrerpolicy="no-referrer">`:`<span class="ph">${ini(x.name)}</span>`}<div class="n">${esc(x.name)}</div>${x.shorts_live?'<div style="color:#ffb547;font:700 11px Barlow,sans-serif;letter-spacing:.06em">SHORTS LIVE</div>':''}<div class="v">${CMV(C.metric,x[C.metric])}</div>${extra.filter(m=>x[m]!=null).map(m=>`<div class="pf" style="margin:2px 0 0">${XV(m,x[m])} ${XSH(m)}</div>`).join('')}<div class="s">${esc([x.category,x.game&&x.game!==x.category?x.game:'',x.country_name].filter(Boolean).join(' · '))}</div>${(x.also||[]).length?`<div class="s">${esc(ALSO(x,v=>CMV(C.metric,v)))}</div>`:''}${x.world_rank?`<div class="s" style="color:#b6f23a;font-weight:700">#${x.world_rank} worldwide</div>`:''}</a>`).join('');
 document.getElementById('rows').innerHTML=L.slice(C.q?0:3,C.q?50:CN).map(x=>`<a class="row" href="${link(x)}" style="text-decoration:none"><span class="rk">${x.rank}</span>${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span>${x.now?`<span class="pf" style="color:#ff4d5e;border-color:#ff4d5e">LIVE ${fmt(x.now)}</span>`:''}${x.shorts_live?'<span class="pf" style="color:#ffb547;border-color:#ffb547" title="Streams in the YouTube Shorts feed: every swipe counts as a view, so it is left out of the views rankings">SHORTS LIVE</span>':''}</div><div class="ds">${x.world_rank?`<b style="color:var(--lime,#b6f23a)">#${x.world_rank} worldwide</b> · `:''}${(x.also||[]).length?esc(ALSO(x,v=>CMV(C.metric,v)))+' · ':''}${esc([x.category,x.game&&x.game!==x.category?x.game:'',x.country_name].filter(Boolean).join(' · '))}</div>${extra.length?`<div class="ds gm">${extra.filter(m=>x[m]!=null).map(m=>XV(m,x[m])+' '+XSH(m)).join(' · ')}</div>`:''}</span>`+
  [C.metric,...others].map((m,i)=>`<span class="c${i===0?' m':''} x${i+1}">${CMV(m,x[m])}</span>`).join('')+extra.map(m=>`<span class="c g">${XV(m,x[m])}</span>`).join('')+'</a>').join('')||(L.length?'':`<div class="empty">${!CR.updated?'Rankings are being calculated after a site update. This fills in by itself in a minute.':!YT()&&C.base==='views'?'Views come from each channel\'s past broadcasts on '+(C.platform==='kick'?'Kick':'Twitch')+', read every few hours. They fill in as the lists are read.':['views','subs'].includes(C.base)&&C.per!=='all'?(YT()?'Views and subscribers gained':'Followers gained')+' need two daily readings of a channel, so they fill in from the day after a channel is first read. Try Lifetime meanwhile.':['eng','likes','medv'].includes(C.base)?'No channel posted enough in this period to measure. Try a longer period.':'No channels match these filters yet.'}</div>`);
 const mo=document.getElementById('more'),tot=Math.min(1000,CR.total||L.length),nx=[100,250,500,1000].find(n=>n>CN&&n<=Math.max(100,Math.ceil(tot/100)*100))||0;mo.style.display=tot>25?'block':'none';mo.textContent=nx?`Show top ${Math.min(nx,tot)}`:'Show top 25';mo.onclick=()=>{CN=nx||25;goCh();if(!nx)window.scrollTo(0,0)};
 if(CR.locked){mo.style.display='none';if(CR.locked.what==='filters'){document.getElementById('rows').innerHTML=LOCKCTA(CR.locked);document.getElementById('span').textContent='Members see every platform, game, country and period. Visitors see the default ranking.'}else document.getElementById('rows').insertAdjacentHTML('beforeend',LOCKCTA(CR.locked))}}
function LOCKCTA(k){const nx=encodeURIComponent(location.pathname+location.search);return `<div style="margin:14px 0;padding:22px 18px;border:1px solid #2a2a38;border-radius:12px;background:#0f0f16;text-align:center"><div style="font-weight:800;font-size:19px;margin-bottom:6px">${k.what==='filters'?'Filters and other rankings are for members':'See the full top '+(k.total>100?'100+':k.total||100)}</div><div style="color:#8d8ca3;font-size:14px;margin-bottom:14px">Free account: every platform, game, country and period, the full list and every channel's history.</div><a href="/auth/google?next=${nx}" style="display:inline-block;background:#b6f23a;color:#0b0b12;font-weight:800;padding:11px 20px;border-radius:9px;text-decoration:none">Sign in free with Google</a></div>`}
function seg(id,opts,cur,on){const e=document.getElementById(id);e.innerHTML=opts.map(([v,l])=>`<button data-v="${v}" class="${v===cur?'on':''}">${l}</button>`).join('');e.onclick=ev=>{const b=ev.target.closest('button');if(b)on(b.dataset.v)}}
const shift=(d,n)=>{const t=new Date(d+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10)};
const dshortD=d=>new Date(d+'T12:00:00+05:30').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});
__PANEL_JS__
function rowsHTML(){const L=(R.rows||[]).slice(3,ALL?100:25),M=MET[S.metric];
 return L.map(x=>rowX('r',x,`<span class="rk">${x.rank}${dl(x.delta)}</span>${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span><span class="car">&#9654;</span></div><div class="ds">${x.now?`<span class="lv">LIVE</span>${full(x.now)} · `:''}${(x.also||[]).length?esc(ALSO(x,v=>MET[S.metric][1](v)))+' · ':''}${esc(x.game)}${x.country_name?' · '+esc(x.country_name):''}</div></span>`+
  cols(x).map((c,i)=>`<span class="c${i===0?' m':''} x${i+1}">${c}</span>`).join(''))).join('')}
function cols(x){const order=[S.metric,...['hw','peak','avg','hours'].filter(m=>m!==S.metric)].slice(0,3);return order.map(m=>MET[m][1](x[m]))}
function render(){if(!R)return;const order=[S.metric,...['hw','peak','avg','hours'].filter(m=>m!==S.metric)].slice(0,3);
 ['h1c','h2c','h3c'].forEach((id,i)=>document.getElementById(id).textContent=MET[order[i]][0]);
 const lab={day:'',week:'7 days to ',month:'30 days to ','3d':'3 days to ','3m':'3 months to ','6m':'6 months to ',ytd:'this year to ','1y':'12 months to ',all:'all time to '}[S.period];
 document.getElementById('span').textContent=`${R.total} streamers · ${lab}${dshortD(R.date)}${R.date===R.today&&S.period==='day'?' (today, so far)':''} · ranked by ${MET[S.metric][0].toLowerCase()}`;
 const P=(R.rows||[]).slice(0,3),ord=P.length===3?[P[1],P[0],P[2]]:P;
 document.getElementById('podium').innerHTML=ord.map(x=>`<div class="pd p${x.rank}" data-sid="${esc(x.sid)}"><div class="md">#${x.rank} ${dl(x.delta)}</div>${x.logo?`<img src="${esc(x.logo)}" alt="" referrerpolicy="no-referrer">`:`<span class="ph">${ini(x.name)}</span>`}<div class="n">${esc(x.name)}</div><div class="v">${MET[S.metric][1](x[S.metric])}</div><div class="s">${esc(x.game)} · peak ${fmt(x.peak)}</div>${(x.also||[]).length?`<div class="s">${esc(ALSO(x,v=>MET[S.metric][1](v)))}</div>`:''}</div>`).join('');
 document.querySelectorAll('.pd').forEach(e=>e.onclick=()=>{const k='r:'+e.dataset.sid;if(OPEN!==k)toggleRow(k);setTimeout(()=>{const r=document.querySelector(`[data-k="${CSS.escape(k)}"]`);if(r)r.scrollIntoView({behavior:'smooth',block:'center'})},50)});
 // the top 3 also get a row (hidden behind the podium) so their analytics can open in the list
 const top3=(R.rows||[]).slice(0,3).filter(x=>OPEN==='r:'+x.sid).map(x=>rowX('r',x,`<span class="rk" style="color:${MEDAL[x.rank-1]}">${x.rank}${dl(x.delta)}</span>${av(x)}<span style="min-width:0"><div class="nm">${esc(x.name)}<span class="pf">${({youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'})[x.platform]||''}</span></div><div class="ds">${esc(x.game)}</div></span>`+cols(x).map((c,i)=>`<span class="c${i===0?' m':''} x${i+1}">${c}</span>`).join(''))).join('');
 document.getElementById('rows').innerHTML=(top3+rowsHTML())||(R.rows.length>3?'':`<div class="empty">${R.rows.length?'':'Nobody recorded for this '+(S.period==='day'?'day':'period')+' with these filters.'}</div>`);
 const m=document.getElementById('more');m.style.display=(R.rows||[]).length>25?'block':'none';m.textContent=ALL?'Show top 25':`Show top ${Math.min(100,R.rows.length)}`;m.onclick=()=>{ALL=!ALL;render()}}
function controls(){{const el=document.getElementById('period');el.outerHTML='<select id="period" aria-label="Period">'+[['day','Last 24 hours'],['3d','Last 3 days'],['week','Last 7 days'],['month','Last 30 days'],['3m','Last 3 months'],['6m','Last 6 months'],['ytd','This year'],['1y','Last 12 months'],['all','Lifetime']].map(([v,l])=>`<option value="${v}"${v===S.period?' selected':''}>${l}</option>`).join('')+'</select>';document.getElementById('period').onchange=e=>{S.period=e.target.value;S.date='';go()}}
 seg('metric',[['hw','HOURS WATCHED'],['peak','PEAK'],['avg','AVERAGE'],['hours','HOURS LIVE'],['sc','SUPER CHATS'],['vg','VIEWS GAINED']],S.metric,v=>{S.metric=v;go()});
 seg('plat',[['','ALL'],['youtube','YOUTUBE'],['kick','KICK'],['twitch','TWITCH']],S.platform,v=>{S.platform=v;go()});
 seg('secs',[['','EVERYTHING'],['gaming','GAMING'],['esports','ESPORTS']],S.sec,v=>{S.sec=v;S.cat='';go()});
 const di=document.getElementById('date');if(R){di.max=R.today;di.min=R.first_day||'';di.value=R.date;
  document.getElementById('prev').disabled=!!R.first_day&&R.start<=R.first_day;document.getElementById('next').disabled=R.date>=R.today}
 const cs=document.getElementById('cat');cs.innerHTML='<option value="">All categories</option>'+((R&&R.categories)||[]).slice().sort((a,b)=>a.game.localeCompare(b.game)).map(g=>`<option value="${esc(g.slug)}"${g.slug===S.cat?' selected':''}>${esc(g.game)}</option>`).join('')+(S.cat&&R&&!R.categories.some(g=>g.slug===S.cat)?`<option value="${esc(S.cat)}" selected>${esc(S.cat)}</option>`:'');
 const co=document.getElementById('country');co.style.display=GL?'':'none';co.innerHTML='<option value="">All countries</option>'+((R&&R.countries)||[]).map(c=>`<option value="${c.code}"${c.code===S.country?' selected':''}>${esc(c.name)}</option>`).join('')}
document.getElementById('date').onchange=e=>{S.date=e.target.value;go()};
document.getElementById('prev').onclick=()=>{S.date=shift(R.date,-({day:1,'3d':3,week:7,month:30,'3m':91,'6m':182,ytd:365,'1y':365,all:3650}[S.period]));go()};
document.getElementById('next').onclick=()=>{S.date=shift(R.date,({day:1,'3d':3,week:7,month:30,'3m':91,'6m':182,ytd:365,'1y':365,all:3650}[S.period]));if(S.date>R.today)S.date='';go()};
document.getElementById('cat').onchange=e=>{S.cat=e.target.value;go()};document.getElementById('country').onchange=e=>{S.country=e.target.value;go()};
document.getElementById('rows').addEventListener('click',e=>{if(e.target.closest('.cx'))return;const r=e.target.closest('.row.x');if(r)toggleRow(r.dataset.k)});
async function go(force){const p=new URLSearchParams({region:REGION,period:S.period,metric:S.metric});['date','cat','country','platform','sec'].forEach(k=>{if(S[k])p.set(k,S[k])});
 const u=new URLSearchParams(p);u.delete('region');history.replaceState(null,'',location.pathname+(u.toString()?'?'+u:''));
 const my=++SEQ;busy(true);let J;try{J=await getJ('/api/rank?'+p,45000,force)}catch(e){busy(false);return}if(my!==SEQ)return;busy(false);R=J;OPEN=null;ALL=false;controls();render();
 setTimeout(()=>['hw','peak','avg','hours'].forEach(m=>{if(m!==S.metric){const q=new URLSearchParams(p);q.set('metric',m);pre('/api/rank?'+q,45000)}}),600)}
controls();setMode(MODE);setInterval(()=>{if(!document.hidden&&MODE==='live'&&R&&R.date===R.today)go(true)},60000);
// share: top 10 as an image
let blob=null;
function loadImg(u){return new Promise(r=>{if(!u)return r(null);const i=new Image();i.crossOrigin='anonymous';i.onload=()=>r(i);i.onerror=()=>r(null);i.src=/^https:/.test(u)&&!u.startsWith(location.origin)?'/imgp?u='+encodeURIComponent(u):u})}
let FMT='post';
async function makeCard(logos){const ST=FMT==='story',H=ST?1920:1350,RG=String((document.getElementById('srange')||{}).value||'0').split('-').map(Number),OFF0=Math.max(0,RG[0]||0),END0=RG[1]||OFF0+10;
 const c=document.createElement('canvas');c.width=2160;c.height=H*2;const x=c.getContext('2d');x.scale(2,2);
 x.fillStyle='#0b0b12';x.fillRect(0,0,1080,H);const g=x.createRadialGradient(860,ST?120:-60,10,860,ST?120:-60,760);g.addColorStop(0,'rgba(124,92,255,.24)');g.addColorStop(1,'rgba(124,92,255,0)');x.fillStyle=g;x.fillRect(0,0,1080,H);
 const fit=(t,w)=>{t=String(t||'');while(x.measureText(t).width>w&&t.length>2)t=t.slice(0,-1);return t};
 const shrink=(t,w,px,f)=>{t=String(t||'');let n=px;x.font=f.replace('#',n);while(x.measureText(t).width>w&&n>px*.7){n--;x.font=f.replace('#',n)}return fit(t,w)};
 const CH=MODE==='channels',cat=CH?(C.game||C.category):S.cat?(R.categories.find(g=>g.slug===S.cat)||{}).game||S.cat:'';
 const where=CH?(C.country?((CR.countries.find(z=>z.code===C.country)||{}).name||C.country):'WORLDWIDE'):(GL?'WORLDWIDE':'INDIA');
 const y0=ST?210:64;
  x.fillStyle='#fff';x.font='700 64px "Barlow Condensed",sans-serif';
 x.fillText(shrink(CH?'TOP '+(NAMES[C.platform]||'').toUpperCase()+' CHANNELS':['TOP',S.platform?(NAMES[S.platform]||'').toUpperCase():'',cat?cat.toUpperCase():({gaming:'GAMING',esports:'ESPORTS'})[S.sec]||'','STREAMERS'].filter(Boolean).join(' '),936,64,'700 #px "Barlow Condensed",sans-serif'),72,y0+76);x.fillStyle='#a9a8be';x.font='600 24px "Barlow Condensed",sans-serif';x.fillText('by letsgrowesports',72,y0+108);
 const WM='';x.font='600 22px "Barlow Condensed",sans-serif';const wmW=x.measureText(WM).width+28;
 if(CH){x.fillStyle='#b6f23a';x.fillText(shrink([OFF0?'#'+(OFF0+1)+' TO #'+Math.min(END0,((CH?CR.rows:R.rows)||[]).length):'',cat,where,'BY '+CML(C.metric).replace('PAST STREAM ','')].filter(Boolean).join(' · ').toUpperCase(),936-wmW,34,'700 #px "Barlow Condensed",sans-serif'),72,y0+145)}
 else{x.fillStyle='#8d8ca3';const pl=document.getElementById('period'),pt=pl&&pl.selectedOptions&&pl.selectedOptions[0]?pl.selectedOptions[0].text:'';
  x.fillText(shrink([where,pt+(R.date!==R.today?' TO '+dshortD(R.date):''),'BY '+MET[S.metric][0]].filter(Boolean).join(' · ').toUpperCase(),936-wmW,28,'#px "Barlow Condensed",sans-serif'),72,y0+145)}
 x.textAlign='right';x.fillStyle='#a9a8be';x.font='600 22px "Barlow Condensed",sans-serif';x.fillText(WM,1008,y0+145);x.textAlign='left';
 x.fillStyle='#262636';x.fillRect(72,y0+170,936,2);
 const OFF=OFF0,L=(CH?CR.rows:R.rows).slice(OFF,END0),ims=logos?await Promise.all(L.map(s=>loadImg(s.logo))):[];
 const val=s=>CH?CMV(C.metric,s[C.metric]):MET[S.metric][1](s[S.metric]);
 const sub=s=>CH?[C.platform==='all'?NAMES[s.platform]+((s.also||[]).length?' + '+s.also.map(a=>NAMES[a.platform]).join(' + '):''):'',s.category,s.game&&s.game!==s.category?s.game:'',s.country_name].filter(Boolean).join(' · '):[s.game,'PEAK '+fmt(s.peak)].filter(Boolean).join(' · ');
 const dtxt=d=>d===null?['NEW','#a58bff']:d>0?['▲'+d,'#3ddc84']:d<0?['▼'+(-d),'#ff4d5e']:['=','#8d8ca3'];
 const face=(im,s,cx,cy,r,ring)=>{x.save();x.beginPath();x.arc(cx,cy,r,0,7);x.fillStyle='#1a1a26';x.fill();if(im){x.clip();x.drawImage(im,cx-r,cy-r,2*r,2*r)}else{x.fillStyle='#8d8ca3';x.font=`700 ${Math.round(r*.7)}px "Barlow",sans-serif`;x.textAlign='center';x.fillText(String(s.name||'?').replace(/[^A-Za-z0-9]/g,'').slice(0,2).toUpperCase(),cx,cy+r*.25)}x.restore();
  x.beginPath();x.arc(cx,cy,r,0,7);x.lineWidth=ring?4:2;x.strokeStyle=ring||'#262636';x.stroke()};
 // podium: #2 left, #1 centre (taller), #3 right
 const pTop=y0+190,pH=ST?480:390,W=296,GP=24,O=ST?{rk:66,g:30,n:52,v:66,s:40,r:[86,72]}:{rk:54,g:22,n:44,v:54,s:34,r:[64,54]};
 if(!OFF)[1,0,2].forEach((i,j)=>{const s=L[i];if(!s)return;const bx=72+j*(W+GP),by=pTop+(i?50:0),bh=pH-(i?50:0),cx=bx+W/2,col=MEDAL[i];
  x.fillStyle='#13131c';x.fillRect(bx,by,W,bh);if(!i){const gg=x.createLinearGradient(0,by,0,by+bh*.6);gg.addColorStop(0,'rgba(255,210,63,.16)');gg.addColorStop(1,'rgba(255,210,63,0)');x.fillStyle=gg;x.fillRect(bx,by,W,bh)}
  x.lineWidth=2;x.strokeStyle=col;x.strokeRect(bx+1,by+1,W-2,bh-2);
  x.textAlign='center';x.fillStyle=col;x.font=`700 ${i?50:62}px "Barlow Condensed",sans-serif`;const rt='#'+(i+1);x.fillText(rt,cx,by+O.rk);
  if(!CH){const [t,dc]=dtxt(s.delta);const w=x.measureText(rt).width;x.textAlign='left';x.fillStyle=dc;x.font='700 24px "Barlow Condensed",sans-serif';x.fillText(t,cx+w/2+8,by+O.rk);x.textAlign='center'}
  const r=O.r[i?1:0],cy=by+O.rk+O.g+r;face(ims[i],s,cx,cy,r,col);x.textAlign='center';
  x.fillStyle='#fff';x.fillText(shrink(s.name,W-24,ST?32:28,'700 #px "Barlow",sans-serif'),cx,cy+r+O.n);
  x.font=`700 ${ST?60:50}px "Barlow Condensed",sans-serif`;x.fillText(val(s),cx,cy+r+O.n+O.v);
  if(CH&&s.world_rank){x.fillStyle='#b6f23a';x.font=`700 ${ST?26:23}px "Barlow Condensed",sans-serif`;x.fillText(fit(('#'+s.world_rank+' WORLDWIDE · '+(NAMES[s.platform]||'')).toUpperCase(),W-24),cx,cy+r+O.n+O.v+O.s)}
  else{x.fillStyle='#8d8ca3';x.font=`600 ${ST?22:20}px "Barlow Condensed",sans-serif`;x.fillText(fit(sub(s).toUpperCase(),W-24),cx,cy+r+O.n+O.v+O.s)}x.textAlign='left'});
 // 4 to 10
 const B0=OFF?0:3,rS=OFF?pTop+(ST?20:6):pTop+pH+(ST?36:24),RH=ST?(OFF?118:100):(OFF?100:88);   // 11-30, 31-50 ...: no podium
 if(L.length>10){const PC=Math.ceil(L.length/2),CW=456;            // 15-20 rows: two columns of up to ten, same row height
  L.forEach((s,i)=>{const col=i<PC?0:1,k=col?i-PC:i,x0=72+col*(CW+24),y=rS+k*RH;
   x.textAlign='left';x.fillStyle='#8d8ca3';x.font='700 30px "Barlow Condensed",sans-serif';x.fillText(String(OFF+i+1).padStart(2,'0'),x0,y+44);
   face(ims[i],s,x0+68,y+34,24,null);
   x.fillStyle='#fff';x.fillText(shrink(s.name,CW-210,26,'700 #px "Barlow",sans-serif'),x0+102,y+30);
   x.font='600 18px "Barlow Condensed",sans-serif';x.fillStyle=CH&&s.world_rank?'#b6f23a':'#8d8ca3';
   x.fillText(fit((CH?(s.world_rank?'#'+s.world_rank+' WORLDWIDE':sub(s)):`${(NAMES[s.platform]||'').toUpperCase()} · PEAK ${fmt(s.peak)}`).toUpperCase(),CW-210),x0+102,y+56);
   x.textAlign='right';x.fillStyle='#fff';x.font='700 32px "Barlow Condensed",sans-serif';x.fillText(val(s),x0+CW,y+44);x.textAlign='left';
   x.fillStyle='#1d1d2b';x.fillRect(x0,y+RH-12,CW,1)})}
 else L.slice(B0).forEach((s,k)=>{const i=k+B0,y=rS+k*RH;x.fillStyle='#8d8ca3';x.font='700 40px "Barlow Condensed",sans-serif';x.fillText(String(OFF+i+1).padStart(2,'0'),72,y+46);
  face(ims[i],s,180,y+34,30,null);
  x.fillStyle='#fff';x.font='700 34px "Barlow",sans-serif';x.fillText(fit(s.name,470),232,y+32);
  x.font='600 22px "Barlow Condensed",sans-serif';let sx=232;
  if(!CH){const [t,dc]=dtxt(s.delta);x.fillStyle=dc;x.fillText(t,sx,y+64);sx+=x.measureText(t).width+14}
  if(CH&&s.world_rank){const wt='#'+s.world_rank+' WORLDWIDE · ';x.fillStyle='#b6f23a';x.fillText(wt,sx,y+64);sx+=x.measureText(wt).width}
  x.fillStyle='#8d8ca3';x.fillText(fit((CH?sub(s):`${(NAMES[s.platform]||'').toUpperCase()} · PEAK ${fmt(s.peak)} · AVG ${fmt(s.avg)}`).toUpperCase(),520-(sx-232)),sx,y+64);
  x.textAlign='right';x.fillStyle='#fff';x.font='700 44px "Barlow Condensed",sans-serif';x.fillText(val(s),1008,y+46);
  if(CH){x.font='600 18px "Barlow Condensed",sans-serif';x.fillStyle='#8d8ca3';x.fillText(CML(C.metric),1008,y+70)}x.textAlign='left';x.fillStyle='#1d1d2b';x.fillRect(72,y+RH-12,936,1)});
 x.fillStyle='#8d8ca3';x.font='26px "Barlow Condensed",sans-serif';x.fillText((SITE+location.pathname).replace('https://','')+'  ·  '+new Date().toLocaleString(CZ.loc,{timeZone:CZ.tz,day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'})+' '+CZ.lb,72,H-(ST?230:30));
 return new Promise(r=>{try{c.toBlob(r,'image/png')}catch(e){r(null)}})}
// share studio (/sk.js): the podium card as Classic, and the same ranking as bars, a leaderboard, a report and the
// top three as achievement cards (owner, 29 Nov)
function rkStudio(){const CH=MODE==='channels',L=((CH?CR&&CR.rows:R&&R.rows)||[]).filter(s=>s&&s.name);if(!L.length||!window.SK)return false;
 const lab=CH?CML(C.metric):MET[S.metric][0],raw=s=>+(CH?s[C.metric]:s[S.metric])||0,txt=s=>CH?CMV(C.metric,s[C.metric]):MET[S.metric][1](s[S.metric]);
 const cat=CH?(C.game||C.category):S.cat?((R.categories||[]).find(g=>g.slug===S.cat)||{}).game||S.cat:'',where=CH?(C.country?((CR.countries||[]).find(z=>z.code===C.country)||{}).name||C.country:'worldwide'):(GL?'worldwide':'in India');
 const pl=document.getElementById('period'),pt=!CH&&pl&&pl.selectedOptions&&pl.selectedOptions[0]?pl.selectedOptions[0].text:'';
 const title=CH?(C.game?`Top ${C.game} channels${C.platform!=='all'?' on '+NAMES[C.platform]:''}`:`Top ${NAMES[C.platform]||''} ${C.category&&C.category!=='Gaming'?C.category+' ':C.category?'gaming ':''}channels`):`Top ${S.platform?(NAMES[S.platform]||'')+' ':''}${cat?cat+' ':({gaming:'gaming ',esports:'esports '})[S.sec]||''}streamers`;
 const scope=[title,cat&&CH?cat:'',where,pt].filter(Boolean).join(' · ');
 const per=CH?C.metric.split('_')[1]:'',MO=CH?MONOF():null,ab=CH&&C.base==='live'?'peak':'live';
 const alt=s=>CH&&s[ab+'_'+per]!=null?{value:+s[ab+'_'+per]||0,f:'short',label:ab==='live'?'hours watched':'peak viewers'}:null;
 const items=L.slice(0,15).map(s=>({name:s.name,value:raw(s),label:txt(s),img:s.logo,plat:s.platform,wr:CH&&C.country?s.world_rank||null:null,tag:s.game||s.category||NAMES[s.platform],sub:[NAMES[s.platform],s.game||s.category,s.country_name].filter(Boolean).join(' · '),alt:alt(s)}));
 // a channel's rank is its place in the list the filters pick (platform, country, category, game, dates), also when a
 // search shows only the matches (owner, 3 Dec: a searched rachitroo_1 came out "#1" on the card, he is #12)
 const RK=(s,i)=>+s.rank||i+1,SQ=CH&&!!C.q;
 const bd=(s,i)=>({rank:RK(s,i),line:'Ranked',name:s.name,scope,value:txt(s),metric:lab,avatar:s.logo,plat:s.platform,wr:CH&&C.country?s.world_rank||null:null});
 const hw10=CH?L.slice(0,10).reduce((a,s)=>a+(+s['live_'+per]||0),0):0;
 const data={kicker:MO?'Monthly recap':'Rankings',date:pt||(CH?PLAB(C.metric.split('_')[1]):''),
  stats:CH?[{label:'#1 '+lab.split(',')[0].toLowerCase(),value:raw(L[0]),f:'short'},hw10?{label:'Hours watched, top 10',value:hw10,f:'short'}:null,{label:'Channels ranked',value:CR.total||L.length,f:'full'}].filter(Boolean):[],title:title+' '+where,sub:where+' · by '+lab.toLowerCase(),loc:REGION==='in'?'en-IN':'en-US',tz:CZ,path:location.pathname,
  items,itemsTitle:title,itemsSub:[where,pt].filter(Boolean).join(' · '),metric:lab,badge:bd(L[0],0),
  takeaways:L.slice(0,4).map((s,i)=>({head:`#${RK(s,i)} ${s.name}`,body:`${txt(s)} ${lab.toLowerCase()}${s.game?' · '+s.game:''}`}))};
 if(SQ){data.stats=[];data.takeaways=[]}       // search results are not a top list: one card per match, at its real rank
 SK.open({data,designs:SQ?['badge']:MO?['recap','podium','bars','duo','board','grid','badge']:['board','bars','podium','duo','grid','recap','badge'],
  variants:L.slice(1,SQ?6:3).map((s,i)=>({id:'rank'+(i+2),name:'#'+RK(s,i+1)+' '+s.name,design:'badge',data:{badge:bd(s,i+1)}})),
  extra:SQ?[]:[{id:'podium',name:'Podium',blob:async f=>{const keep=FMT;FMT=f==='story'?'story':'post';try{return await makeCard(true)||await makeCard(false)}finally{FMT=keep}}}],
  file:'rankings',title:title+' '+where,text:(SQ?`${L[0].name}: #${RK(L[0],0)} in ${title} ${where}`:`${title} ${where}: `+L.slice(0,3).map((s,i)=>`${RK(s,i)}. ${s.name}`).join(' | '))+' '+location.href+' @letsgrowesports'});return true}
document.getElementById('share').onclick=async()=>{if(rkStudio())return;const L0=MODE==='channels'?(CR&&CR.rows):(R&&R.rows);if(!L0||!L0.length)return;try{await document.fonts.ready}catch(e){}blob=await makeCard(true)||await makeCard(false);
 document.getElementById('mimg').src=URL.createObjectURL(blob);document.getElementById('modal').style.display='flex'};
document.getElementById('cshare').onclick=()=>document.getElementById('share').onclick();
function fillRange(){const e=document.getElementById('srange');if(!e)return;const n=Math.min(100,((CR&&CR.rows)||[]).length),v=e.value||'0';
 // 1-10 with the podium, then 11-30, 31-50, 51-70 (20 a slide) and 71-85, 86-100 (owner, 24 Nov)
 e.innerHTML=[[0,10],[10,30],[30,50],[50,70],[70,85],[85,100]].filter(([a])=>a<Math.max(n,1)).map(([a,b])=>`<option value="${a}-${b}">TOP ${a+1}-${Math.min(n||b,b)}</option>`).join('');
 e.value=[...e.options].some(o=>o.value===v)?v:'0-10'}
document.getElementById('mfmt').onclick=async e=>{const b=e.target.closest('button');if(!b)return;FMT=b.dataset.f;
 document.querySelectorAll('#mfmt button').forEach(x=>x.classList.toggle('on',x===b));blob=await makeCard(true)||await makeCard(false);document.getElementById('mimg').src=URL.createObjectURL(blob)};
document.getElementById('mcopy').onclick=async e=>{try{await navigator.clipboard.writeText(location.href);e.target.textContent='COPIED'}catch(x){prompt('Copy this link',location.href)}};
document.getElementById('mclose').onclick=()=>document.getElementById('modal').style.display='none';
document.getElementById('mdl').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='rankings.png';a.click()};
document.getElementById('mshare').onclick=async()=>{const f=new File([blob],'rankings.png',{type:'image/png'}),t=(MODE==='channels'?`Top ${NAMES[C.platform]} channels${C.game?' making '+C.game:''} by ${CML(C.metric).toLowerCase()}: `+CR.rows.slice(0,3).map((s,i)=>`${i+1}. ${s.name}`).join(' | ')+' '+location.href+' @letsgrowesports':`Top ${S.platform?NAMES[S.platform]+' ':''}${({gaming:'gaming ',esports:'esports '})[S.sec]||''}streamers ${WHERE}: `+R.rows.slice(0,3).map((s,i)=>`${i+1}. ${s.name}`).join(' | ')+' '+SITE+location.pathname+location.search+' @letsgrowesports');
 if(navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:t});return}catch(e){}}document.getElementById('mdl').click()};
</script>__SK__</body></html>"""


def build_html(region: str = "global") -> str:
    region = "in" if region == "in" else "global"
    where = "worldwide" if region == "global" else "in India"
    return (PAGE.replace("__PANEL_JS__", scenepage.PANEL_JS).replace("__PANEL_CSS__", scenepage.PANEL_CSS)
            .replace("__TITLE__", f"Top streamers {where}: daily, weekly, monthly rankings")
            .replace("__BRAND__", html.escape(eventpage.BRAND)).replace("__REGION__", json.dumps(region))
            .replace("__SITEURL__", json.dumps(eventpage.SITE_URL)).replace("__WHERECAP__", "WORLDWIDE" if region == "global" else "INDIA")
            .replace("__WHERE__", where).replace("__HOME__", "/global" if region == "global" else "/india")
            .replace("__GON__", "on" if region == "global" else "").replace("__ION__", "on" if region == "in" else "").replace("__SK__", sharekit.TAG))
