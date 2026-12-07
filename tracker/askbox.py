"""The Ask box on the worldwide and India hubs (owner, 4 Dec). Hidden until /api/ask/state says it's on for this
person (switched on for everyone, or an admin testing). Streams the reply from POST /api/ask, shows the questions
left, and the locked states: sign in (visitors), the email for more (accounts), resting (spend cap)."""
import json

CHIPS = {"in": ["Who's live and biggest right now?", "Who's rising today?", "Top BGMI streams now", "Compare two streamers"],
         "global": ["Who's live and biggest right now?", "Who's rising today?", "Top BGMI streams now", "Compare two streamers"]}

CSS = r"""
.ask{background:var(--card);border:1px solid var(--line);border-left:2px solid var(--lime);padding:16px;margin-top:12px;min-width:0}
.ask .lbl{display:block}.ask h2{margin:2px 0 2px;font-size:20px}.ask .sub{display:block}
.askf{display:flex;gap:8px;margin-top:12px}.askf input{flex:1;min-width:0;background:#0f0f17;border:1px solid #33334a;color:var(--ink);
font:500 16px "Barlow",sans-serif;padding:10px 12px;outline:none}.askf input:focus{border-color:var(--lime)}
.askf .btn{font-size:13px;padding:0 16px}
.askc{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}.askc button{background:#171722;border:1px solid #2c2c3e;color:#d9d9e6;
font:500 13px "Barlow",sans-serif;padding:6px 10px;border-radius:14px;cursor:pointer}.askc button:hover{border-color:var(--lime);color:#fff}
.aska{margin-top:12px;font-size:15px;line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere;display:none}
.aska.on{display:block}.aska .asof{display:block;color:var(--muted);font-size:13px;margin-top:6px}
.askl{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.askl a{color:var(--lime);border:1px solid #2c2c3e;padding:4px 9px;font-size:13px;
text-decoration:none;border-radius:4px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.askl a:hover{border-color:var(--lime)}
.asks{color:var(--muted);font-size:13px;margin-top:10px;min-height:18px}.asks b{color:var(--ink)}
.askk{margin-top:12px;padding:12px;background:#12121b;border:1px dashed #3a3a4c;display:none;gap:10px;align-items:center;flex-wrap:wrap}
.askk.on{display:flex}.askk span{flex:1;min-width:200px}.askk span a{color:var(--lime)}.askk a.btn{color:#0b0b12}
.askdot{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--lime);margin-right:6px;animation:askp 1s infinite}
@keyframes askp{50%{opacity:.25}}
.askch{display:flex;flex-direction:column;gap:6px;margin-top:10px}.askch button{display:flex;align-items:center;gap:10px;text-align:left;
background:#171722;border:1px solid #2c2c3e;color:var(--ink);padding:8px 10px;cursor:pointer;font:500 14px "Barlow",sans-serif;min-width:0}
.askch button:hover{border-color:var(--lime)}.askch img,.askch i{width:32px;height:32px;border-radius:50%;flex:none;background:#2c2c3e;object-fit:cover}
.askch b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.askch small{color:var(--muted);font-size:12.5px}
.askch .on{display:inline-block;width:7px;height:7px;border-radius:50%;background:#3ddc84;margin-right:5px}
@media(max-width:640px){.ask{padding:14px 12px}.askc{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-12px;padding-right:12px}
.askc::-webkit-scrollbar{display:none}.askc button{white-space:nowrap}}
"""

JS = r"""
(function(){
const box=document.getElementById('ask');if(!box)return;
const inp=document.getElementById('askq'),ans=document.getElementById('aska'),st=document.getElementById('asks'),lk=document.getElementById('askk'),go=document.getElementById('askgo');
const RG=box.dataset.region;let hist=[],busy=false,S=null,lastQ='';
const STEP={find_channel:'Finding the channel',live_now:'Checking who is live',rankings:'Reading the rankings',channel_stats:'Reading the channel',compare:'Comparing channels',rising:'Checking who is rising',game_stats:'Reading the game',game_rankings:'Ranking the games',superchats:'Adding up Super Chats',tournament_summary:'Reading the tournament',watch_parties:'Checking watch parties',site_info:'Checking how the site works'};
const LBL=u=>{const p=u.replace('https://live.letsgrowesports.com','').split('?')[0];const g=p.replace(/^\/(india|global)/,'');
 if(/^\/ch\//.test(g))return 'Channel page';if(/^\/c\//.test(g))return 'Game page';if(/^\/e\//.test(g))return 'Tournament page';
 if(/^\/rankings/.test(g))return /from=|month=/.test(u)?'Rankings for these dates':'Rankings';if(/^\/games/.test(g))return 'Games';
 if(/^\/events/.test(g)||/^\/tournaments/.test(g))return 'Tournaments';if(/^\/predict/.test(g))return 'Predict & Win';
 return p.startsWith('/india')?'India live':'Live now'};
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function left(n,signed){st.innerHTML=n==null?'':`Questions left: <b>${n}</b>${signed||n>0?'':''}`}
function lock(l){if(!l){lk.classList.remove('on');inp.disabled=false;go.disabled=false;return}
 let h=`<span>${esc(l.message)}</span>`;
 if(l.why==='signin')h+=`<a class="btn" style="text-decoration:none;padding:7px 14px" href="/signin?next=${encodeURIComponent(location.pathname)}">SIGN IN</a>`;
 if(l.why==='used'&&l.email)h=`<span>${esc(l.message.replace(l.email,'')).trim()} <a href="mailto:${esc(l.email)}">${esc(l.email)}</a></span>`;
 lk.innerHTML=h;lk.classList.add('on');if(l.why!=='slow'){inp.disabled=true;go.disabled=true}}
function render(t,final){
 const lines=t.split('\n'),links=[],body=[];let asof='';
 for(const L of lines){const s=L.trim();if(/^https:\/\/live\.letsgrowesports\.com\S*$/.test(s))links.push(s);else if(/^As of /i.test(s))asof=s;else body.push(L)}
 const m=body.join('\n').trim().match(/^(.*?)(As of [0-9: ]+IST\.?)\s*$/s);let txt=body.join('\n').trim();if(m){txt=m[1].trim();asof=m[2]}
 let h=esc(txt);if(asof)h+=`<span class="asof">${esc(asof)}</span>`;
 if(links.length)h+='<div class="askl">'+links.slice(0,3).map(u=>`<a href="${esc(u)}">${esc(LBL(u))} &rarr;</a>`).join('')+'</div>';
 if(!final)h+='<span class="askdot"></span>';ans.innerHTML=h;ans.classList.add('on')}
async function state(){try{S=await fetch('/api/ask/state',{credentials:'same-origin'}).then(r=>r.json())}catch(e){return}
 if(!S.enabled){box.style.display='none';return}box.style.display='';left(S.left,S.signed_in);lock(S.locked)}
const PL={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'};
function choices(d){const w=document.createElement('div');w.className='askch';
 for(const c of d.choices){const b=document.createElement('button');b.type='button';
  b.innerHTML=(c.logo?`<img src="${esc(c.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:'<i></i>')+
   `<span style="min-width:0"><b>${esc(c.name)}</b><small>${c.seen==='live now'?'<span class="on"></span>':''}${esc(PL[c.platform]||c.platform)}`+
   `${c.subs_text?' · '+esc(c.subs_text)+(c.platform==='youtube'?' subscribers':' followers'):''}${c.seen?' · '+esc(c.seen):''}</small></span>`;
  b.addEventListener('click',()=>ask(lastQ,{typed:d.typed,sid:c.sid}));w.appendChild(b)}
 ans.appendChild(w)}
async function ask(q,pick){q=(q||'').trim();if(!q||busy)return;if(!pick)lastQ=q;busy=true;go.disabled=true;lock(null);let t='';
 ans.classList.add('on');ans.innerHTML='<span class="askdot"></span>';st.textContent='Thinking';
 try{const r=await fetch('/api/ask',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(pick?{q,region:RG,history:[],pick}:{q,region:RG,history:hist})});
  const rd=r.body.getReader(),dec=new TextDecoder();let buf='',done=null;
  while(true){const {value,done:end}=await rd.read();if(end)break;buf+=dec.decode(value,{stream:true});let i;
   while((i=buf.indexOf('\n\n'))>=0){const blk=buf.slice(0,i);buf=buf.slice(i+2);const ev=(blk.match(/^event: (.*)$/m)||[])[1],dl=(blk.match(/^data: (.*)$/m)||[])[1];
    let d=null;try{d=JSON.parse(dl)}catch(e){}
    if(ev==='status')st.innerHTML=`<span class="askdot"></span>${esc(STEP[d]||'Looking it up')}`;
    else if(ev==='delta'){t+=d;render(t,false)}else if(ev==='reset'){t='';render(t,false)}else if(ev==='done')done=d}}
  if(!done)done={error:'Ask couldn\'t answer right now. Try again in a minute.'};
  if(done.locked){ans.classList.remove('on');lock(done.locked);left(done.left)}
  else if(done.timeout){ans.innerHTML=esc(done.error)+(done.url?`<div class="askl"><a href="${esc(done.url)}">${esc(done.label||'Open the page')} &rarr;</a></div>`:'');left(S&&S.left)}
  else if(done.error){ans.innerHTML=esc(done.error);left(S&&S.left)}
  else{render(done.text||t,true);left(done.left);
   if(done.choices&&done.choices.length){choices(done);hist=[];inp.placeholder=inp.dataset.ph;busy=false;go.disabled=false;return}
   hist=done.kind==='clarify'?[{q,a:done.text}]:[];
   if(done.kind==='clarify'){inp.value='';inp.placeholder='Your answer';inp.focus()}else inp.placeholder=inp.dataset.ph;
   if(done.left===0)state()}
 }catch(e){ans.innerHTML='Ask couldn\'t answer right now. Try again in a minute.'}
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
    ph = "Ask about live streams, streamers, rankings, tournaments"
    return (f'<style>{CSS}</style>'
            f'<section class="ask" id="ask" data-region="{region}" style="display:none" aria-label="Ask about live streaming">'
            '<div class="lbl">// Ask</div><h2>Ask about live streaming</h2>'
            '<div class="sub">Answers come from this site\'s own numbers, with links to the pages.</div>'
            f'<form class="askf" id="askform" autocomplete="off"><input id="askq" maxlength="400" placeholder="{ph}" data-ph="{ph}" '
            'aria-label="Your question"><button class="btn" id="askgo" type="submit">ASK</button></form>'
            f'<div class="askc">{chips}</div><div class="aska" id="aska" aria-live="polite"></div>'
            '<div class="askk" id="askk"></div><div class="asks" id="asks"></div></section>'
            f'<script>{JS}</script>')
