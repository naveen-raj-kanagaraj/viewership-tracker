"""/global/china: China's biggest live rooms, games and esports rooms on Huya and Douyu (owner, 29 Nov: "we need
to track China as well"; he picked a separate China section). The numbers are each platform's own popularity score,
not viewers, so they stay on this page and are never added to a viewer total. Data: /api/china (tracker/china.py)."""
import html

from tracker import eventpage, sharekit

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>China live: Huya and Douyu | __BRAND__ (beta)</title>
<meta name="description" content="China's biggest live streams, games and esports rooms on Huya and Douyu right now, by each platform's popularity score.">
<meta name="theme-color" content="#07051a">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:#0b0b12;--bg2:#121219;--card:#13131c;--card2:#1a1a26;--ink:#eeeef5;--muted:#8d8ca3;--line:#262636;--lime:#b6f23a;--purple:#a58bff;--huya:#f6a700;--douyu:#ff6a3d}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.4 "Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
body{background:radial-gradient(900px 420px at 85% -15%,rgba(124,92,255,.13),transparent 60%),var(--bg);min-height:100vh}a{color:inherit}
.top{position:sticky;top:0;z-index:30;background:rgba(11,11,18,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .in{max-width:1100px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.brand{color:var(--lime);font:700 18px "Barlow Condensed",sans-serif;text-transform:uppercase;text-decoration:none;letter-spacing:.04em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.nav{margin-left:auto;display:flex;gap:12px;font:13px "Barlow Condensed",sans-serif;letter-spacing:.04em;flex:none}.nav a{text-decoration:none;color:var(--muted)}.nav a:hover{color:var(--lime)}
.wrap{max-width:1100px;margin:0 auto;padding:0 16px 28px}
.crumb{font:12px "Barlow Condensed",sans-serif;letter-spacing:.08em;color:var(--muted);margin-top:14px;text-transform:uppercase;display:flex;gap:8px}.crumb a{text-decoration:none}.crumb span{margin-left:auto;text-transform:none;letter-spacing:0;font-family:"Barlow",sans-serif}
h1{font:700 34px/1.05 "Barlow Condensed",sans-serif;margin:4px 0 2px;text-transform:uppercase}h1 em{font-style:normal;color:var(--purple)}
.lede{color:var(--muted);margin:0;font-size:13px}
.tiles{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px;margin-top:12px}
.tile{background:var(--card);border:1px solid var(--line);border-top:3px solid var(--huya);padding:9px 12px;min-width:0}.tile.douyu{border-top-color:var(--douyu)}
.tile h3{margin:0;font:700 15px "Barlow Condensed",sans-serif;letter-spacing:.06em;text-transform:uppercase;display:flex;justify-content:space-between}.tile h3 small{font:500 12px "Barlow",sans-serif;color:var(--muted);letter-spacing:0;text-transform:none}
.tile p{margin:3px 0 0;font-size:12px;color:var(--muted);display:flex;gap:5px;white-space:nowrap;min-width:0}.tile p b{color:var(--ink);font-weight:600;overflow:hidden;text-overflow:ellipsis;min-width:0}.tile p em{font-style:normal;flex:none;margin-left:auto}
.cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;align-items:start}
.card{background:var(--card);border:1px solid var(--line);margin-top:14px;padding:12px 14px}
h2{font:700 22px "Barlow Condensed",sans-serif;margin:0 0 4px;text-transform:uppercase;letter-spacing:.02em}h2 small{display:block;color:var(--muted);font:500 12px "Barlow",sans-serif;text-transform:none;letter-spacing:0}
.row{display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #1c1c29;text-decoration:none;min-width:0}.row:last-child{border-bottom:0}.row:hover .mid b{color:var(--lime)}
.rk{width:20px;flex:none;color:var(--muted);font:600 13px "Barlow Condensed",sans-serif;text-align:right}
.av{width:36px;height:36px;border-radius:50%;flex:none;background:var(--card2);object-fit:cover;display:block}.cv{width:30px;height:40px;border-radius:3px;flex:none;background:var(--card2);object-fit:cover;display:block}
.mid{flex:1;min-width:0}.mid b{display:block;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mid span{display:block;color:var(--muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.num{text-align:right;flex:none}.num b{font:700 17px "Barlow Condensed",sans-serif;display:block}.num span{display:block;font-size:11px;color:var(--muted)}
.tg{font:700 10px "Barlow Condensed",sans-serif;letter-spacing:.06em;padding:1px 5px;margin-right:5px;border-radius:2px;color:#0b0b12;vertical-align:1px;display:inline-block}
.tg.huya{background:var(--huya)}.tg.douyu{background:var(--douyu)}.tg.official{background:var(--lime)}.tg.co-stream{background:var(--purple)}.tg.esports{background:#3a3a52;color:var(--ink)}
.gn{display:flex;gap:12px}.gn span{min-width:62px}
.mid .gm{display:none;color:var(--ink);font:600 14px "Barlow Condensed",sans-serif;margin-top:2px}
.more{display:block;width:100%;background:var(--card2);border:0;border-top:1px solid var(--line);color:var(--ink);font:13px "Barlow",sans-serif;padding:10px;cursor:pointer;margin-top:6px}
.chips{display:flex;gap:6px;margin:6px 0 2px}.chips button{background:none;border:1px solid var(--line);color:var(--muted);font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.05em;padding:4px 10px;cursor:pointer}.chips button.on{background:var(--lime);color:#0b0b12;border-color:var(--lime)}
.empty{color:var(--muted);padding:10px 0;font-size:13px}
.shb{float:right;background:var(--lime);color:#0b0b12;border:0;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.06em;padding:6px 12px;cursor:pointer;margin-top:2px}
.modal{position:fixed;inset:0;z-index:60;background:rgba(3,2,12,.82);display:none;align-items:center;justify-content:center;padding:16px}
.modal .bx{background:var(--bg2);border:1px solid var(--line);padding:14px;max-width:440px;width:100%;max-height:94vh;overflow:auto}
.modal img{width:100%;max-height:70vh;object-fit:contain;display:block;border:1px solid var(--line);margin:0 0 10px}
.mb{display:flex;gap:8px}.mb button{flex:1;background:var(--card2);border:1px solid var(--line);color:var(--ink);font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.06em;padding:9px;cursor:pointer}.mb button.p{background:var(--lime);color:#0b0b12;border-color:var(--lime)}
@media(max-width:860px){.cols{grid-template-columns:minmax(0,1fr);gap:0}}
@media(max-width:700px){.wrap{padding:0 12px 20px}.top .in{padding:9px 12px}.nav{display:none}h1{font-size:28px}.card{padding:10px 12px}.rk{display:none}.gn{display:none}.mid .gm{display:block}.num b{font-size:16px}}
</style></head><body>
<div class="top"><div class="in"><a class="brand" href="/global">__BRAND__</a>
<span class="nav"><a href="/global">DASHBOARD</a><a href="/global/rankings">RANKINGS</a><a href="/global/categories">CATEGORIES</a><a href="/map">MAP</a></span></div></div>
<div class="wrap">
<div class="crumb"><a href="/global">WORLDWIDE</a> / CHINA<span id="upd"></span></div>
<h1>China <em>live</em></h1>
<p class="lede">Huya and Douyu, by each platform's own popularity score (人气 / 热度). Scores are not viewers, so they are never added to any viewer total on this site.</p>
<div class="tiles" id="tiles"></div>
<div class="cols">
<div class="card"><button class="shb" data-k="es">SHARE</button><h2>Esports now<small>rooms with a tournament or league in the title</small></h2><div id="es"></div></div>
<div class="card"><button class="shb" data-k="games">SHARE</button><h2>Top games now<small>scores added up per platform</small></h2><div id="games"></div></div>
<div class="card"><button class="shb" data-k="rooms">SHARE</button><h2>Top rooms now<small>the biggest rooms on both platforms</small></h2><div id="rooms"></div></div>
<div class="card"><h2>Today's biggest<small id="daysub">highest score each room reached today</small></h2><div class="chips" id="tchips"><button data-v="" class="on">ALL</button><button data-v="es">ESPORTS</button></div><div id="today"></div></div>
</div>
<p class="lede" style="margin-top:12px;font-size:12px">Bilibili and Douyin are not read yet: their lists need signed requests or a captcha.</p>
</div>
<div class="modal" id="modal"><div class="bx"><img id="mimg" alt="Share card"><div class="mb"><button class="p" id="mshare">SHARE</button><button id="mdl">DOWNLOAD</button><button id="mclose">CLOSE</button></div></div></div>
<script>
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const full=n=>Math.round(+n||0).toLocaleString('en-US');
const CZ={tz:'America/Chicago',lb:'CT',loc:'en-US'};
const tm=ts=>new Date(ts*1000).toLocaleTimeString(CZ.loc,{timeZone:CZ.tz,hour:'numeric',minute:'2-digit'})+' '+CZ.lb;
const PN={huya:'HUYA',douyu:'DOUYU'},KN={official:'OFFICIAL','co-stream':'CO-STREAM',esports:'ESPORTS'};
const px=u=>u&&/^https:/.test(u)?'/imgp?u='+encodeURIComponent(u):(u||'');
const AV="this.onerror=null;this.src='/caticon/other.svg'";
let J=null,OPEN={},TK='';
function roomRow(r,i,peak){const g=r.game||r.game_zh||'';
 return `<a class="row" href="${esc(r.url)}" target="_blank" rel="noopener"><span class="rk">${i+1}</span><img class="av" src="${esc(px(r.logo))}" alt="" loading="lazy" onerror="${AV}">
 <span class="mid"><b>${esc(r.name)}</b><span><i class="tg ${r.p}">${PN[r.p]}</i>${r.kind?`<i class="tg ${r.kind}">${KN[r.kind]}</i>`:''}${esc(g)}${r.title?' · '+esc(r.title):''}</span></span>
 <span class="num"><b>${full(r.score)}</b><span>${peak&&r.at?'at '+tm(r.at):'score'}</span></span></a>`}
function gameRow(g,i){return `<div class="row"><span class="rk">${i+1}</span><img class="cv" src="${esc(px(g.art))}" alt="" loading="lazy" onerror="${AV}">
 <span class="mid"><b>${esc(g.name)}</b><span>${g.zh?esc(g.zh)+' · ':''}${full(g.rooms)} room${g.rooms===1?'':'s'}${g.top?' · top: '+esc(g.top.name):''}</span><span class="gm"><i class="tg huya">HUYA</i>${g.huya?full(g.huya):'-'} &nbsp; <i class="tg douyu">DOUYU</i>${g.douyu?full(g.douyu):'-'}</span></span>
 <span class="gn"><span class="num"><b>${g.huya?full(g.huya):'-'}</b><span>Huya</span></span><span class="num"><b>${g.douyu?full(g.douyu):'-'}</b><span>Douyu</span></span></span></div>`}
function list(id,L,row,empty,n){n=n||10;const el=document.getElementById(id);if(!L.length){el.innerHTML=`<div class="empty">${empty}</div>`;return}
 const all=OPEN[id];el.innerHTML=(all?L:L.slice(0,n)).map(row).join('')+(L.length>n?`<button class="more" data-id="${id}">${all?'Show less':'Show all '+L.length}</button>`:'')}
function render(){if(!J)return;
 const ago=J.updated?Math.max(0,Math.round((Date.now()/1000-J.updated)/60)):null;document.getElementById('upd').textContent=ago==null?'':ago<1?'Updated just now':`Updated ${ago} min ago`;
 document.getElementById('tiles').innerHTML=J.platforms.map(p=>`<div class="tile ${p.p}"><h3>${esc(p.name)}<small>${p.ok?full(p.rooms)+' rooms read':'not answering'}</small></h3><p>${p.top?'Top: <b>'+esc(p.top.name)+'</b><em>'+full(p.top.score)+'</em>':'No rooms yet'}</p></div>`).join('');
 list('es',J.esports,(r,i)=>roomRow(r,i),'No esports rooms among the biggest rooms right now.'+(J.today_esports.length?' Earlier today: see Today\'s biggest, Esports.':''));
 list('games',J.games,gameRow,'Waiting for the first reading.');
 list('rooms',J.rooms,(r,i)=>roomRow(r,i),'Waiting for the first reading.');
 list('today',TK?J.today_esports:J.today,(r,i)=>roomRow(r,i,true),TK?'No esports rooms today yet.':'Nothing yet today.')}
document.addEventListener('click',e=>{const b=e.target.closest('.more');if(b){OPEN[b.dataset.id]=!OPEN[b.dataset.id];render()}});
document.getElementById('tchips').onclick=e=>{const b=e.target.closest('button');if(!b)return;TK=b.dataset.v;document.querySelectorAll('#tchips button').forEach(z=>z.classList.toggle('on',z===b));render()};
async function load(){try{const r=await fetch('/api/china');if(!r.ok)throw 0;J=await r.json();render()}catch(e){setTimeout(load,8000)}}

// share card: the list as on the page (logos, platform, score), the site address and time on the last line
let BLOB=null,KIND='es';
function loadImg(u){return new Promise(r=>{if(!u)return r(null);const i=new Image();i.crossOrigin='anonymous';i.onload=()=>r(i);i.onerror=()=>r(null);i.src=px(u)})}
async function makeCard(){const W=1080,H=1350,c=document.createElement('canvas');c.width=W*2;c.height=H*2;const x=c.getContext('2d');x.scale(2,2);
 x.fillStyle='#0b0b12';x.fillRect(0,0,W,H);const g=x.createRadialGradient(860,-60,10,860,-60,760);g.addColorStop(0,'rgba(124,92,255,.24)');g.addColorStop(1,'rgba(124,92,255,0)');x.fillStyle=g;x.fillRect(0,0,W,H);
 const G=KIND==='games',L=(G?J.games:KIND==='es'&&J.esports.length?J.esports:J.rooms).slice(0,9);
 const fit=(t,w)=>{t=String(t||'');while(x.measureText(t).width>w&&t.length>2)t=t.slice(0,-1);return t};
 x.fillStyle='#eeeef5';x.font='700 72px "Barlow Condensed",sans-serif';x.fillText(G?'TOP GAMES IN CHINA':KIND==='es'&&J.esports.length?'ESPORTS IN CHINA':'TOP ROOMS IN CHINA',72,130);
 x.fillStyle='#a9a8be';x.font='600 24px "Barlow Condensed",sans-serif';x.fillText('by letsgrowesports',72,166);
 x.fillStyle='#b6f23a';x.font='600 30px "Barlow Condensed",sans-serif';x.fillText('HUYA + DOUYU · LIVE NOW · PLATFORM POPULARITY SCORE',72,206);
 x.fillStyle='#262636';x.fillRect(72,228,W-144,2);
 const imgs=await Promise.all(L.map(r=>loadImg(G?r.art:r.logo)));
 const y0=250,rh=Math.min(112,(H-140-y0)/Math.max(1,L.length));
 L.forEach((r,i)=>{const y=y0+i*rh,cy=y+rh/2;if(i%2===0){x.fillStyle='rgba(255,255,255,.025)';x.fillRect(64,y+2,W-128,rh-4)}
  x.fillStyle=i<3?'#b6f23a':'#8d8ca3';x.font='700 30px "Barlow Condensed",sans-serif';x.textAlign='right';x.fillText(i+1,108,cy+10);x.textAlign='left';
  const ah=Math.min(rh-24,84),aw=G?ah*.75:ah,ax=124,ay=cy-ah/2;x.save();x.beginPath();if(G){x.roundRect?x.roundRect(ax,ay,aw,ah,5):x.rect(ax,ay,aw,ah)}else x.arc(ax+aw/2,cy,ah/2,0,7);x.clip();x.fillStyle='#1a1a26';x.fillRect(ax,ay,aw,ah);
  if(imgs[i]){const im=imgs[i],s=Math.max(aw/im.width,ah/im.height);x.drawImage(im,ax+(aw-im.width*s)/2,ay+(ah-im.height*s)/2,im.width*s,im.height*s)}x.restore();
  const tx=ax+aw+20,tw=W-72-260-tx;x.fillStyle='#eeeef5';x.font='600 32px "Barlow",sans-serif';x.fillText(fit(r.name,tw),tx,cy-4);
  x.fillStyle='#8d8ca3';x.font='500 21px "Barlow",sans-serif';x.fillText(fit(G?(r.zh?r.zh+' · ':'')+full(r.rooms)+' rooms':(PN[r.p]+' · '+(r.game||r.game_zh||'')+(r.title?' · '+r.title:'')),tw),tx,cy+26);
  x.textAlign='right';x.fillStyle='#eeeef5';x.font='700 36px "Barlow Condensed",sans-serif';
  if(G){x.fillText(r.huya?full(r.huya):'-',W-72-150,cy+4);x.fillText(r.douyu?full(r.douyu):'-',W-72,cy+4);x.fillStyle='#8d8ca3';x.font='600 19px "Barlow Condensed",sans-serif';x.fillText('HUYA',W-72-150,cy+30);x.fillText('DOUYU',W-72,cy+30)}
  else{x.fillText(full(r.score),W-72,cy+4);x.fillStyle=r.p==='huya'?'#f6a700':'#ff6a3d';x.font='600 19px "Barlow Condensed",sans-serif';x.fillText(PN[r.p]+' SCORE',W-72,cy+30)}x.textAlign='left'});
 x.fillStyle='#8d8ca3';x.font='22px "Barlow",sans-serif';x.fillText('Scores are each platform\'s own popularity number, not viewers.',72,H-74);
 x.font='24px "Barlow Condensed",sans-serif';x.fillText(((location.hostname.endsWith('letsgrowesports.com')?location.host:'live.letsgrowesports.com')+location.pathname).replace(/^www\./,'')+'  ·  '+new Date().toLocaleString(CZ.loc,{timeZone:CZ.tz,day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'})+' '+CZ.lb,72,H-36);
 return new Promise(r=>c.toBlob(r,'image/png'))}
// share studio (/sk.js): every design to pick from, the old card as Classic (owner, 29 Nov)
function chinaStudio(k){const G=k==='games',E=k==='es'&&J.esports.length,L=(G?J.games:E?J.esports:J.rooms).slice(0,12);if(!L.length)return null;
 const ttl=G?'Top games in China':E?'Esports in China':'Top rooms in China',now=new Date().toLocaleDateString('en-US',{timeZone:'America/Chicago',day:'numeric',month:'short'});
 const items=G?L.map(g=>({name:g.name,value:g.huya+g.douyu,f:'short',img:g.art,sq:1,sub:(g.zh?g.zh+' · ':'')+full(g.rooms)+' rooms'}))
  :L.map(r=>({name:r.name,value:r.score,f:'short',img:r.logo,plat:r.p,sub:[PN[r.p],r.game||r.game_zh,KN[r.kind]||''].filter(Boolean).join(' · ')}));
 const P=J.platforms.filter(p=>p.ok);
 return {designs:['board','bars','split','report'],file:'china-'+k,data:{kicker:'China live',date:now,title:ttl,sub:'Huya + Douyu · each platform\'s popularity score, not viewers',
   loc:'en-US',tz:{tz:'America/Chicago',lb:'CT'},path:location.pathname,items,itemsTitle:ttl,itemsSub:'Huya + Douyu · popularity score, not viewers',metric:'popularity score',
   split:P.map(p=>({name:p.name,key:p.p,value:p.score})),splitTitle:'Popularity score by platform',splitLabel:'popularity score',splitF:'short',
   takeaways:L.slice(0,4).map((r,i)=>({head:`#${i+1} ${r.name}`,body:G?`Huya ${full(r.huya)} · Douyu ${full(r.douyu)}`:`${PN[r.p]} score ${full(r.score)}${r.game?' · '+r.game:''}`}))},
  text:'Live in China right now (Huya + Douyu, popularity scores) '}}
document.querySelectorAll('.shb').forEach(b=>b.onclick=async()=>{if(!J)return;KIND=b.dataset.k;
 if(window.SK){const st=chinaStudio(KIND);if(st){const k=KIND;SK.open({...st,title:st.data.title,text:st.text+location.href+' @letsgrowesports',
  extra:[{id:'classic',name:'Classic',blob:async()=>{const kk=KIND;KIND=k;try{return await makeCard()}finally{KIND=kk}}}]});return}}try{await document.fonts.ready}catch(e){}BLOB=await makeCard();document.getElementById('mimg').src=URL.createObjectURL(BLOB);document.getElementById('modal').style.display='flex'});
document.getElementById('mclose').onclick=()=>document.getElementById('modal').style.display='none';
document.getElementById('mdl').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(BLOB);a.download='china-live.png';a.click()};
document.getElementById('mshare').onclick=async()=>{const f=new File([BLOB],'china-live.png',{type:'image/png'}),t='Live in China right now (Huya + Douyu) '+location.href+' @letsgrowesports';
 if(navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:t});return}catch(e){}}document.getElementById('mdl').click()};
load();setInterval(()=>{if(!document.hidden)load()},60000);
</script>__SK__</body></html>"""


def build_html() -> str:
    return PAGE.replace("__BRAND__", html.escape(eventpage.BRAND)).replace("__SK__", sharekit.TAG)
