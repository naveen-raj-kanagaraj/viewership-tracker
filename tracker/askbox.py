"""The Ask box on the worldwide and India hubs (owner, 4 Dec). Hidden until /api/ask/state says it's on for this
person (switched on for everyone, or an admin testing). Streams the reply from POST /api/ask, shows the questions
left, and the locked states: sign in (visitors), the email for more (accounts), resting (spend cap)."""
import json

CHIPS = {"in": ["Biggest live right now", "Top streamer yesterday", "Top BGMI streams now", "Compare two streamers"],
         "global": ["Biggest live right now", "Top streamer yesterday", "Top games this week", "Compare two streamers"]}

CSS = r"""
.ask{position:relative;background:var(--card);border:1px solid var(--line);padding:14px 16px 12px;margin-top:12px;min-width:0;overflow:hidden}
.ask .askt{display:flex;align-items:baseline;gap:10px}.ask h2{margin:0;font:700 19px "Barlow Condensed",sans-serif;letter-spacing:.02em;text-transform:uppercase}
.ask h2 i{font-style:normal;color:var(--lime);margin-right:4px}.ask .askn{margin-left:auto;font:600 12px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.05em;white-space:nowrap}
.askf{display:flex;gap:8px;margin-top:10px}.askf input{flex:1;min-width:0;width:100%;background:#0f0f17;border:1px solid #33334a;color:var(--ink);
font:500 16px "Barlow",sans-serif;padding:10px 12px;outline:none;border-radius:0}.askf input:focus{border-color:var(--lime)}
.askf .btn{font-size:13px;padding:0 18px}
.askc{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}.askc button{background:transparent;border:1px solid var(--line);color:#cfcfe0;
font:500 13px "Barlow",sans-serif;padding:5px 10px;cursor:pointer;white-space:nowrap}.askc button:hover{border-color:var(--lime);color:#fff}
.askbar{position:absolute;left:0;top:0;height:2px;width:100%;overflow:hidden;opacity:0;transition:opacity .2s}.askbar.on{opacity:1}
.askbar:before{content:"";position:absolute;top:0;left:-40%;width:40%;height:100%;background:var(--lime);animation:askbar 1.1s linear infinite}
@keyframes askbar{to{left:100%}}
.asks{color:var(--muted);font:500 12.5px "Barlow",sans-serif;margin-top:8px;min-height:17px}.asks:empty{display:none}
.aska{margin-top:12px;display:none}.aska.on{display:block}.aska.wait{min-height:96px}
.askh{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 12px;border-left:2px solid var(--lime);padding:2px 0 2px 12px}
.askh .who{font:700 15px "Barlow Condensed",sans-serif;letter-spacing:.04em;text-transform:uppercase;color:var(--ink);overflow-wrap:anywhere}
.askh .num{font:700 34px/1 "Barlow Condensed",sans-serif;color:var(--lime);white-space:nowrap}.askh .what{font:600 14px "Barlow Condensed",sans-serif;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.askh.plain{border-left:0;padding-left:0}.askh.plain .who{font:500 15px/1.5 "Barlow",sans-serif;text-transform:none;letter-spacing:0}
.askp{font-size:14.5px;line-height:1.5;color:#d7d7e4;margin-top:8px;overflow-wrap:anywhere}
.askrows{margin:10px -16px 0;border-top:1px solid #1c1c29}.askrows .row{padding:7px 16px}.askrows .row .vv b{color:var(--ink)}
.askmore{display:none;background:none;border:0;color:var(--lime);font:600 13px "Barlow",sans-serif;padding:8px 0 0;cursor:pointer}
.aska.long .askx{display:none}.aska.long .askmore{display:inline-block}
.askf2{display:flex;align-items:center;gap:6px 12px;flex-wrap:wrap;margin-top:10px}.asko{color:var(--muted);font-size:12px}
.askl{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;flex-wrap:nowrap;max-width:100%}.askl::-webkit-scrollbar{display:none}
.askl a{flex:none;color:#cfcfe0;border:1px solid var(--line);padding:4px 9px;font:500 12.5px "Barlow",sans-serif;text-decoration:none;white-space:nowrap}.askl a:hover{border-color:var(--lime);color:var(--lime)}
.askk{margin-top:12px;padding:12px;background:#0f0f17;border:1px solid var(--line);display:none;gap:10px;align-items:center;flex-wrap:wrap}
.askk.on{display:flex}.askk span{flex:1;min-width:200px;font-size:14px}.askk span a{color:var(--lime)}.askk a.btn{color:#0b0b12;text-decoration:none;padding:7px 14px}
.askch{display:flex;flex-direction:column;margin:10px -16px 0;border-top:1px solid #1c1c29}.askch button{display:grid;grid-template-columns:38px minmax(0,1fr);gap:10px;align-items:center;text-align:left;
background:none;border:0;border-bottom:1px solid #1c1c29;color:var(--ink);padding:8px 16px;cursor:pointer;font:500 14px "Barlow",sans-serif;min-width:0}
.askch button:hover{background:#171722}.askch img,.askch i{width:38px;height:38px;border-radius:50%;background:var(--card2);object-fit:cover;border:1px solid var(--line)}
.askch b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.askch small{color:var(--muted);font-size:12px}
.askch .askon{display:inline-block;width:7px;height:7px;border-radius:50%;background:#3ddc84;margin-right:5px}
@media(max-width:640px){.ask{padding:12px 12px 10px}.askrows,.askch{margin:10px -12px 0}.askrows .row,.askch button{padding-left:12px;padding-right:12px}
.askc{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-12px;padding-right:12px}.askc::-webkit-scrollbar{display:none}
.askh .num{font-size:30px}.askf .btn{padding:0 14px}}
"""

JS = r"""
(function(){
const box=document.getElementById('ask');if(!box)return;
const inp=document.getElementById('askq'),ans=document.getElementById('aska'),st=document.getElementById('asks'),lk=document.getElementById('askk'),
 go=document.getElementById('askgo'),bar=document.getElementById('askbar'),cnt=document.getElementById('askn');
const RG=box.dataset.region;let hist=[],busy=false,S=null,lastQ='',FACES={};
const PL={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'};
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const face=n=>FACES[String(n||'').trim().toLowerCase()]||null;
function LBL(u){const p=u.replace('https://live.letsgrowesports.com','').split('?')[0],ind=p.startsWith('/india'),g=p.replace(/^\/(india|global)/,'');
 let m=g.match(/^\/ch\/([^/?#]+)/);if(m){const sid=decodeURIComponent(m[1]);const f=Object.values(FACES).find(x=>x.sid===sid);return f?`${f.name}'s page`:'Channel page'}
 m=g.match(/^\/c\/([^/?#]+)/);if(m)return m[1].replace(/-/g,' ').replace(/\b\w/g,c=>c.toUpperCase())+(ind?' in India':'');
 if(/^\/e\//.test(g))return 'Tournament page';
 if(/^\/rankings/.test(g))return (ind?'India rankings':'Rankings')+(/from=|month=/.test(u)?', these dates':'');
 if(/^\/(games|categories)/.test(g))return ind?'India games':'Games';if(/^\/(events|tournaments)/.test(g))return 'Tournaments';
 if(/^\/predict/.test(g))return 'Predict & Win';return ind?'India live':'Live now'}
function left(n){cnt.textContent=n==null?'':`${n} left`}
function lock(l){if(!l){lk.classList.remove('on');inp.disabled=false;go.disabled=false;return}
 let h=`<span>${esc(l.message)}</span>`;
 if(l.why==='signin')h+=`<a class="btn" href="/signin?next=${encodeURIComponent(location.pathname)}">SIGN IN</a>`;
 if(l.why==='used'&&l.email)h=`<span>${esc(l.message.replace(l.email,'')).trim()} <a href="mailto:${esc(l.email)}">${esc(l.email)}</a></span>`;
 lk.innerHTML=h;lk.classList.add('on');if(l.why!=='slow'){inp.disabled=true;go.disabled=true}}
function busyOn(on,txt){bar.classList.toggle('on',on);if(on){ans.classList.add('on','wait');st.textContent=txt||'Checking live data…'}else ans.classList.remove('wait')}
function headline(L){const i=L.lastIndexOf(' · ');if(i<0)return `<div class="askh plain"><span class="who">${esc(L)}</span></div>`;
 const who=L.slice(0,i).trim(),rest=L.slice(i+3).trim(),m=rest.match(/^([₹$]?[0-9][0-9,.]*\s*(?:crore|lakh|[KMB])?\+?%?\s*h?)\s*(.*)$/i);
 const f=face(who);
 return `<div class="askh"><span class="who">${esc(who)}${f&&PL[f.platform]?`<span class="pf">${PL[f.platform]}</span>`:''}</span>`+
  (m?`<span class="num">${esc(m[1].trim())}</span><span class="what">${esc(m[2])}</span>`:`<span class="num" style="font-size:24px">${esc(rest)}</span>`)+'</div>'}
function row(L){const m=L.match(/^\s*(\d+)[.)]\s+(.+?)\s*\|\s*(.*?)\s*\|\s*(.+)$/);if(!m)return null;
 const f=face(m[2]),rk=+m[1],pf=m[3]||(f&&PL[f.platform])||'';
 const av=f&&f.logo?`<img src="${esc(f.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:`<span class="ph">${esc(m[2].slice(0,1).toUpperCase())}</span>`;
 const v=m[4].match(/^([₹$]?[0-9][0-9,.]*\s*(?:crore|lakh|[KMB])?\+?\s*h?)\s*(.*)$/i);
 return `<a class="row" ${f?`href="/${RG==='in'?'india/':''}ch/${encodeURIComponent(f.sid)}"`:''}><span class="rk ${rk<4?'r'+rk:''}">${rk}</span><span class="av">${av}</span>`+
  `<span style="min-width:0"><div class="nm">${esc(m[2])}</div><div class="ds">${esc(pf)}</div></span>`+
  `<span class="vv">${v?`<b>${esc(v[1])}</b><small>${esc(v[2])}</small>`:esc(m[4])}</span></a>`}
function render(t,final){
 const lines=t.split('\n'),links=[];let asof='',body=[];
 for(const L of lines){const s=L.trim();if(/^https:\/\/live\.letsgrowesports\.com\S*$/.test(s))links.push(s);else if(/^As of /i.test(s))asof=s;else if(s)body.push(s)}
 if(body.length){const z=body[body.length-1].match(/^(.*?)\s*(As of [0-9: ]+IST\.?)$/);if(z){asof=z[2];body[body.length-1]=z[1];if(!z[1])body.pop()}}
 let h='',rows=[],paras=[],first=true;
 for(const L of body){const r=row(L);if(r){rows.push(r);continue}
  if(first&&/[0-9]/.test(L)&&L.includes(' · ')&&L.length<110){h+=headline(L);first=false;continue}
  if(first){h+=headline(L);first=false;continue}paras.push(L)}
 const long=final&&(rows.length>5||paras.join(' ').length>360);
 h+=paras.map((p,i)=>`<div class="askp${i>1?' askx':''}">${esc(p)}</div>`).join('');
 if(rows.length)h+='<div class="askrows">'+rows.map((r,i)=>i>=5?r.replace('class="row"','class="row askx"'):r).join('')+'</div>';
 if(long)h+='<button type="button" class="askmore">Show more</button>';
 if(final&&(asof||links.length))h+=`<div class="askf2">${asof?`<span class="asko">${esc(asof.replace(/\.$/,''))}</span>`:''}`+
  (links.length?'<div class="askl">'+links.slice(0,3).map(u=>`<a href="${esc(u)}">${esc(LBL(u))}</a>`).join('')+'</div>':'')+'</div>';
 ans.innerHTML=h;ans.classList.add('on');ans.classList.toggle('long',long);
 const mb=ans.querySelector('.askmore');if(mb)mb.onclick=()=>{ans.classList.remove('long');mb.remove()}}
async function state(){try{S=await fetch('/api/ask/state',{credentials:'same-origin'}).then(r=>r.json())}catch(e){return}
 if(!S.enabled){box.style.display='none';return}box.style.display='';left(S.left);lock(S.locked)}
function choices(d){const w=document.createElement('div');w.className='askch';
 for(const c of d.choices){const b=document.createElement('button');b.type='button';
  b.innerHTML=(c.logo?`<img src="${esc(c.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:'<i></i>')+
   `<span style="min-width:0"><b>${esc(c.name)}</b><small>${c.seen==='live now'?'<span class="askon"></span>':''}${esc(PL[c.platform]||c.platform)}`+
   `${c.subs_text?' · '+esc(c.subs_text)+(c.platform==='youtube'?' subscribers':' followers'):''}${c.seen?' · '+esc(c.seen):''}</small></span>`;
  b.addEventListener('click',()=>ask(lastQ,{typed:d.typed,sid:c.sid}));w.appendChild(b)}
 ans.appendChild(w)}
async function ask(q,pick){q=(q||'').trim();if(!q||busy)return;if(!pick)lastQ=q;busy=true;go.disabled=true;lock(null);let t='';
 ans.innerHTML='';busyOn(true);
 try{const r=await fetch('/api/ask',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(pick?{q,region:RG,history:[],pick}:{q,region:RG,history:hist})});
  const rd=r.body.getReader(),dec=new TextDecoder();let buf='',done=null;
  while(true){const {value,done:end}=await rd.read();if(end)break;buf+=dec.decode(value,{stream:true});let i;
   while((i=buf.indexOf('\n\n'))>=0){const blk=buf.slice(0,i);buf=buf.slice(i+2);const ev=(blk.match(/^event: (.*)$/m)||[])[1],dl=(blk.match(/^data: (.*)$/m)||[])[1];
    let d=null;try{d=JSON.parse(dl)}catch(e){}
    if(ev==='status')st.textContent=(d&&d.text)||'Looking it up…';
    else if(ev==='delta'){t+=d;st.textContent='Writing the answer…';render(t,false)}else if(ev==='reset'){t='';ans.innerHTML=''}else if(ev==='done')done=d}}
  if(!done)done={error:'Ask couldn\'t answer right now. Try again in a minute.'};
  busyOn(false);st.textContent='';FACES=done.faces||FACES;
  if(done.locked){ans.classList.remove('on');lock(done.locked);left(done.left)}
  else if(done.timeout){ans.innerHTML=`<div class="askp" style="margin-top:0">${esc(done.error)}</div>`+(done.url?`<div class="askf2"><div class="askl"><a href="${esc(done.url)}">${esc(done.label||'Open the page')}</a></div></div>`:'');left(S&&S.left)}
  else if(done.error){ans.innerHTML=`<div class="askp" style="margin-top:0">${esc(done.error)}</div>`;left(S&&S.left)}
  else{render(done.text||t,true);left(done.left);
   if(done.choices&&done.choices.length){choices(done);hist=[];inp.placeholder=inp.dataset.ph;busy=false;go.disabled=false;return}
   hist=done.kind==='clarify'?[{q,a:done.text}]:[];
   if(done.kind==='clarify'){inp.value='';inp.placeholder='Your answer'}else inp.placeholder=inp.dataset.ph;
   if(done.left===0)state()}
 }catch(e){busyOn(false);st.textContent='';ans.innerHTML='<div class="askp" style="margin-top:0">Ask couldn\'t answer right now. Try again in a minute.</div>'}
 busy=false;if(!lk.classList.contains('on'))go.disabled=false}
document.getElementById('askform').addEventListener('submit',e=>{e.preventDefault();ask(inp.value)});
box.querySelectorAll('.askc button').forEach(b=>b.addEventListener('click',()=>{if(b.dataset.fill){inp.value=b.dataset.fill;inp.focus();return}inp.value=b.textContent;ask(b.textContent)}));
state();
})();
"""


def html(region: str = "global") -> str:
    region = "in" if region == "in" else "global"
    chips = "".join(f'<button type="button"{" data-fill=" + json.dumps("Compare ") if c.startswith("Compare") else ""}>{c}</button>'
                    for c in CHIPS[region])
    ph = "Who's rising today?"
    return (f'<style>{CSS}</style>'
            f'<section class="ask" id="ask" data-region="{region}" style="display:none" aria-label="Ask the tracker">'
            '<div class="askbar" id="askbar"></div><div class="askt"><h2><i>//</i>Ask the tracker</h2><span class="askn" id="askn"></span></div>'
            f'<form class="askf" id="askform" autocomplete="off"><input id="askq" maxlength="400" placeholder="{ph}" data-ph="{ph}" '
            'aria-label="Your question" enterkeyhint="search"><button class="btn" id="askgo" type="submit">ASK</button></form>'
            f'<div class="askc">{chips}</div><div class="asks" id="asks" aria-live="polite"></div><div class="aska" id="aska" aria-live="polite"></div>'
            '<div class="askk" id="askk"></div></section>'
            f'<script>{JS}</script>')
