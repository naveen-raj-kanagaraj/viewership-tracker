"""The Predict & Win season page (/predict/season): top 20 across BMSD, BMIC, the PMGC Gauntlet and Grand Finals
(tracker/season.py), the signed-in player's own row and a share card ("I'm #N in the season")."""
from tracker import eventpage

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Predict &amp; Win Season · letsgrowesports</title><meta name="description" content="The Predict &amp; Win season table: BMSD, BMIC, the PMGC Gauntlet and the PMGC Grand Finals together.">
<meta property="og:title" content="Predict &amp; Win Season"><meta property="og:url" content="__SITE__/predict/season"><meta name="theme-color" content="#07070b">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Barlow:wght@500;600;700;800&family=Barlow+Condensed:wght@600;700;800;900&display=swap" rel="stylesheet">
<style>
:root{--bg:#07070b;--card:#101018;--card2:#161621;--line:#22222f;--ink:#f3f2fa;--mut:#9897ad;--lime:#b6f23a;--gold:#f5c542}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 Barlow,system-ui,sans-serif}
a{color:var(--lime)}main{max-width:760px;margin:0 auto;padding:0 16px 60px}
.top{position:sticky;top:0;z-index:5;background:rgba(7,7,11,.9);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .in{max-width:760px;margin:0 auto;padding:12px 16px;display:flex;gap:10px;align-items:center}.brand{font:800 18px "Barlow Condensed",sans-serif;letter-spacing:.06em;color:var(--lime);text-decoration:none}
.pill{font:700 11px "Barlow Condensed",sans-serif;letter-spacing:.08em;padding:2px 7px;border-radius:4px;background:var(--lime);color:#0b0b12;white-space:nowrap}
.hero{position:relative;margin:12px -16px 0;padding:26px 16px 18px;overflow:hidden;isolation:isolate;border-radius:0 0 18px 18px}
.hero:before{content:"";position:absolute;inset:0;z-index:-2;background:url(/elogo/PMGC26ARTS.webp) center 30%/cover}
.hero:after{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(180deg,rgba(7,7,11,.55),rgba(7,7,11,.85) 50%,#07070b)}
@media(min-width:700px){.hero{margin:12px 0 0;border-radius:18px;padding:30px 24px 20px}.hero:before{background-image:url(/elogo/PMGC26ART.webp)}}
.kick{font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.14em;color:var(--gold)}h1{font:900 42px/1 "Barlow Condensed",sans-serif;text-transform:uppercase;margin:6px 0 8px}h1 span{color:var(--lime)}
.facts{color:#dcdbe8}.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px;margin-top:14px}
.me{border-color:#3a5a12;background:#10160a}.me .r{font:900 54px/1 "Barlow Condensed",sans-serif;color:var(--lime)}.me .row{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;gap:8px;background:var(--lime);color:#0b0b12;border:0;border-radius:10px;padding:11px 16px;font-weight:800;cursor:pointer;font-size:15px}
table{width:100%;border-collapse:collapse}td,th{padding:10px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.12em;color:var(--mut)}
td.n,th.n{text-align:right;white-space:nowrap}.rk{font:800 20px "Barlow Condensed",sans-serif;color:var(--gold);width:34px}.h b{overflow-wrap:anywhere}
.bd{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.bd span{font-size:11.5px;font-weight:700;padding:2px 7px;border-radius:6px;background:#1d2a10;color:var(--lime)}
.ev{color:var(--mut);font-size:12.5px;margin-top:2px}.mut{color:var(--mut)}.rules li{margin:6px 0;color:#d6d5e2}
@media(max-width:520px){.hide{display:none}h1{font-size:36px}}
</style></head><body>
<div class="top"><div class="in"><a class="brand" href="/india">LETSGROWESPORTS</a><span class="pill">PREDICT &amp; WIN</span></div></div>
<main><section class="hero"><div class="kick">BMSD · BMIC · PMGC GAUNTLET · PMGC GRAND FINALS</div><h1>The <span>Season</span> Table</h1>
<div class="facts">Every event counts the same: each is scaled to 1,000 points for its winner. Play more events, climb higher.</div></section>
<div id="me"></div><div class="card"><table id="tb"><tr><td class="mut">Loading…</td></tr></table><div class="mut" id="foot" style="margin-top:10px"></div></div>
<section class="card"><b>How the season works</b><ul class="rules">
<li>Your points in each event are scaled: (your points ÷ the event winner's points) × 1,000.</li>
<li>Season points = your scaled events + referral points (+10 for every new friend who plays through your link, up to 10 per event, confirmed after the event).</li>
<li>Ties go to more events played, then whoever played first.</li>
<li>Players are matched across events by Instagram ID.</li></ul><a href="/predict/pmgc">Play PMGC Grand Finals Predict &amp; Win &rarr;</a></section></main>
<script>
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let D=null;const N=n=>Number(n||0).toLocaleString('en-IN');
function evs(r){return Object.entries(r.events).map(([k,v])=>D.names[k]+' '+N(v)).join(' · ')}
function row(r){return `<tr><td class="rk">${r.rank}</td><td class="h"><b>@${esc(r.handle)}</b><div class="ev">${esc(evs(r))}</div>${r.badges.length?`<div class="bd">${r.badges.map(b=>`<span>${esc(b)}</span>`).join('')}</div>`:''}</td><td class="n hide">${r.played}</td><td class="n hide">${r.ref?'+'+r.ref:'-'}</td><td class="n"><b>${N(r.pts)}</b></td></tr>`}
async function load(){try{D=await (await fetch('/predict/season/api/state',{cache:'no-store',credentials:'same-origin'})).json()}catch(e){$('tb').innerHTML='<tr><td>Could not load. Refresh.</td></tr>';return}
 if(D.building){$('tb').innerHTML='<tr><td class="mut">Adding up the season… refresh in a minute.</td></tr>';setTimeout(load,15000);return}
 $('tb').innerHTML='<tr><th>#</th><th>Player</th><th class="n hide">Events</th><th class="n hide">Referrals</th><th class="n">Points</th></tr>'+D.top.map(row).join('');
 $('foot').textContent=N(D.players)+' players in the season';
 const m=D.me;$('me').innerHTML=m?`<div class="card me"><div class="row"><span class="r">#${m.rank}</span><div><b>@${esc(m.handle)}</b><div class="mut">${N(m.pts)} season points · ${m.played} event${m.played>1?'s':''}${m.ref?' · +'+m.ref+' referrals':''}</div></div></div><div style="margin-top:12px"><button class="btn" id="sc">Share my rank</button></div></div>`
  :(D.signed?'':`<div class="card"><b>Sign in to see your rank.</b> <a href="/auth/google?next=%2Fpredict%2Fseason">Sign in with Google</a></div>`);
 const b=$('sc');if(b)b.onclick=shareCard}
async function card(){const W=1080,H=1350,c=document.createElement('canvas');c.width=W;c.height=H;const x=c.getContext('2d');const m=D.me;
 await document.fonts.ready;const img=new Image();img.src='/elogo/PMGC26ART.webp';await new Promise(r=>{img.onload=r;img.onerror=r});
 x.fillStyle='#07070b';x.fillRect(0,0,W,H);if(img.width){const s=H*0.62/img.height,w=img.width*s;x.drawImage(img,(W-w)/2,0,w,H*0.62)}
 const g=x.createLinearGradient(0,0,0,H);g.addColorStop(0,'rgba(7,7,11,.45)');g.addColorStop(.3,'rgba(7,7,11,.6)');g.addColorStop(.5,'rgba(7,7,11,.95)');g.addColorStop(1,'#07070b');x.fillStyle=g;x.fillRect(0,0,W,H);
 const T=(t,X,Y,f,col,mw)=>{x.font=f;if(mw){const w=x.measureText(t).width;if(w>mw){const k=f.match(/(\d+)px/);x.font=f.replace(/\d+px/,Math.floor(+k[1]*mw/w)+'px')}}x.fillStyle=col;x.textBaseline='top';x.fillText(t,X,Y)};
 T('LETSGROWESPORTS',64,60,'800 34px "Barlow Condensed"','#fff');T('PREDICT & WIN · SEASON',64,560,'700 36px "Barlow Condensed"','#f5c542');
 T("I'M #"+m.rank,60,610,'900 220px "Barlow Condensed"','#b6f23a',960);T('@'+m.handle,64,850,'700 56px Barlow','#fff',950);
 T(N(m.pts)+' season points · '+m.played+' event'+(m.played>1?'s':''),64,925,'600 38px Barlow','#d9d8e6',950);
 T('of '+N(D.players)+' players across BMSD, BMIC and PMGC',64,980,'500 32px Barlow','#9897ad',950);
 x.fillStyle='#b6f23a';x.fillRect(64,1150,952,130);T('THINK YOU CAN BEAT ME?',94,1168,'900 50px "Barlow Condensed"','#0b0b12');T('live.letsgrowesports.com/predict/pmgc',94,1228,'700 32px Barlow','#0b0b12');
 return c}
async function shareCard(){const c=await card();const blob=await new Promise(r=>c.toBlob(r,'image/png'));const f=new File([blob],'my-season-rank.png',{type:'image/png'});
 if(navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:"I'm #"+D.me.rank+" in the Predict & Win season "+location.origin+"/predict/pmgc?r="+encodeURIComponent(D.me.handle)});return}catch(e){if(e&&e.name==='AbortError')return}}
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=f.name;a.click()}
load();
</script></body></html>"""


def build_html() -> str:
    return PAGE.replace("__SITE__", eventpage.SITE_URL)
