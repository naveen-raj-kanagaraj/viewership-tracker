"""Christmas layer, lofi style (owner, 24 Dec: snowfall, tree with gifts, Santa moving; then "something more like lofi
christmas theme, christmas tree santa claus").

Warm string lights with stars along the top, a glowing tree with gifts on a snow mound in the bottom-left corner (sized to
the empty margin on wide screens), Santa's sleigh with Rudolph and a sparkle trail crossing every 40 s, soft snow with a
few out-of-focus flakes, and a faint warm lamp glow. All artwork is original and drawn here as SVG (no image files).

Site-wide through tracker/polish.head(), so every page built by web._html gets it; embeds (iframes) and share cards do
not. It never blocks a click (pointer-events: none), pauses in background tabs, and with prefers-reduced-motion keeps only
the still tree and lights. Visitors can hide it ("Hide Christmas", for this visit only: a saved hide kept the owner's phone blank). In season only: 20 Dec to
2 Jan (India time), gone from 3 Jan 00:00 IST, checked on the server and again in the browser. XMAS=0 turns it off, XMAS=1 forces it on (testing)."""
import json
import math
import os
import time

# ---- original SVG artwork, built once at import ----
def star(cx, cy, R, r, n=5):
    pts=[]
    for i in range(2*n):
        a=-math.pi/2+i*math.pi/n; rr=R if i%2==0 else r
        pts.append(f"{cx+rr*math.cos(a):.1f},{cy+rr*math.sin(a):.1f}")
    return " ".join(pts)
LC=["#ffb648","#ff6b5e","#8fe07a","#7cc8ff","#ffe27a"]
grads="".join(f'<radialGradient id="xl{i}"><stop offset="0" stop-color="{c}" stop-opacity=".85"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>' for i,c in enumerate(LC))
# ---------- tree ----------
T=['<svg id="xtree" viewBox="0 0 160 210" aria-hidden="true"><defs>',grads,
 '<radialGradient id="xtg" cx="50%" cy="58%" r="50%"><stop offset="0" stop-color="#ffb35c" stop-opacity=".38"/><stop offset="1" stop-color="#ffb35c" stop-opacity="0"/></radialGradient>',
 '<radialGradient id="xsg"><stop offset="0" stop-color="#fff1b8" stop-opacity=".95"/><stop offset="1" stop-color="#ffd36b" stop-opacity="0"/></radialGradient>',
 '<linearGradient id="xtr" x1="0" x2="1"><stop offset="0" stop-color="#3a8a5f"/><stop offset=".5" stop-color="#2a6c4d"/><stop offset="1" stop-color="#1d503a"/></linearGradient></defs>',
 '<ellipse cx="80" cy="118" rx="80" ry="96" fill="url(#xtg)"/>',
 '<rect x="72" y="166" width="16" height="26" rx="2" fill="#6e4426"/>']
tiers=[(108,16,178,144,168,180),(80,24,150,136,142,152),(52,34,112,126,106,114),(28,44,78,116,72,80)]
for top,l,by,r,cy,my in tiers:
    T.append(f'<path d="M80 {top} L{l} {by} Q{(l+80)/2:.0f} {cy} 80 {my} Q{(r+80)/2:.0f} {cy} {r} {by} Z" fill="url(#xtr)"/>')
    T.append(f'<path d="M{l} {by} Q{(l+80)/2:.0f} {cy} 80 {my} Q{(r+80)/2:.0f} {cy} {r} {by}" stroke="#eef3f8" stroke-width="3.2" fill="none" stroke-linecap="round" opacity=".92"/>')
for d in ["M52 70 Q80 82 106 66","M44 102 Q80 118 116 98","M34 138 Q80 156 126 134","M26 170 Q80 186 136 166"]:
    T.append(f'<path d="{d}" stroke="#f1cf6a" stroke-width="1.7" fill="none" stroke-dasharray="0.1 4.2" stroke-linecap="round"/>')
pts=[(64,62),(96,60),(54,92),(80,98),(106,90),(44,124),(70,132),(96,130),(118,122),(36,160),(62,166),(90,168),(118,160),(80,44)]
T.append('<g>')
for k,(x,y) in enumerate(pts):
    i=k%5; T.append(f'<g class="tw" style="animation-delay:{(k*0.37)%1.8:.2f}s"><circle cx="{x}" cy="{y}" r="7" fill="url(#xl{i})"/><circle cx="{x}" cy="{y}" r="2.3" fill="{LC[i]}"/></g>')
T.append('</g>')
for x,y,c in [(74,78,"#c8423c"),(100,108,"#e3b14f"),(58,112,"#5b86c4"),(84,146,"#c8423c"),(50,148,"#e3b14f"),(112,146,"#9a6cc6"),(70,176,"#5b86c4"),(104,178,"#c8423c")]:
    T.append(f'<circle cx="{x}" cy="{y}" r="4.2" fill="{c}"/><circle cx="{x-1.4}" cy="{y-1.5}" r="1.2" fill="#fff" opacity=".7"/>')
T.append('<circle class="tw2" cx="80" cy="24" r="20" fill="url(#xsg)"/>')
T.append(f'<polygon points="{star(80,24,11,4.6)}" fill="#ffd54a" stroke="#fff3c4" stroke-width=".8"/>')
T.append('<ellipse cx="80" cy="200" rx="78" ry="10" fill="#e6edf5"/><ellipse cx="60" cy="197" rx="30" ry="5" fill="#fff" opacity=".7"/>')
def gift(x,y,w,h,c,rb):
    cx=x+w/2
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2" fill="{c}"/><rect x="{x}" y="{y}" width="{w}" height="{h*0.22:.1f}" rx="2" fill="#000" opacity=".12"/>'
            f'<rect x="{cx-2}" y="{y}" width="4" height="{h}" fill="{rb}"/><rect x="{x}" y="{y+h*0.4:.1f}" width="{w}" height="3.5" fill="{rb}"/>'
            f'<ellipse cx="{cx-4.5}" cy="{y-2.5}" rx="5" ry="3" fill="none" stroke="{rb}" stroke-width="2.2"/><ellipse cx="{cx+4.5}" cy="{y-2.5}" rx="5" ry="3" fill="none" stroke="{rb}" stroke-width="2.2"/>')
T+= [gift(4,170,34,28,"#c4544a","#f0d27a"),gift(120,164,36,34,"#4f78ad","#f3efe6"),gift(38,182,24,17,"#e1b356","#b8453d"),gift(98,184,22,15,"#7f5aa6","#f0d27a")]
T.append('</svg>')
TREE="".join(T)
# ---------- sleigh ----------
def deer(x, nose=False):
    s=[f'<g transform="translate({x} 0)">',
       '<g class="lg"><rect x="8" y="50" width="2.6" height="15" rx="1" fill="#6b4226"/><rect x="26" y="50" width="2.6" height="15" rx="1" fill="#6b4226"/></g>',
       '<g class="lg lg2"><rect x="12" y="50" width="2.6" height="15" rx="1" fill="#7d5030"/><rect x="30" y="50" width="2.6" height="15" rx="1" fill="#7d5030"/></g>',
       '<ellipse cx="21" cy="46" rx="15" ry="7.5" fill="#8a5a33"/><ellipse cx="21" cy="49" rx="9" ry="3.5" fill="#c79a6c" opacity=".6"/>',
       '<path d="M8 44 L3 30 L9 29 L13 42 Z" fill="#8a5a33"/><ellipse cx="4" cy="28" rx="6" ry="4.3" fill="#8a5a33"/>',
       '<path d="M5 25 l-2 -8 m2 8 l4 -7 M3 19 l-3 -2 M7 21 l3 -4" stroke="#d6b48a" stroke-width="1.5" fill="none" stroke-linecap="round"/>',
       '<circle cx="3" cy="26.5" r=".9" fill="#222"/><path d="M36 43 l4 -3" stroke="#8a5a33" stroke-width="3" stroke-linecap="round"/>',
       '<path d="M7 38 q8 6 18 3" stroke="#c8263c" stroke-width="2" fill="none"/><circle cx="16" cy="41.5" r="1.4" fill="#ffd54a"/>']
    if nose: s.append('<circle class="rn" cx="-1.5" cy="29" r="5" fill="url(#xl1)"/><circle cx="-1.5" cy="29" r="1.9" fill="#ff3b3b"/>')
    else: s.append('<circle cx="-1.5" cy="29" r="1.3" fill="#3a2414"/>')
    s.append('</g>'); return "".join(s)
S=['<svg id="xsled" viewBox="0 0 360 100" aria-hidden="true"><defs>',grads,'</defs>',
   '<path d="M40 44 C80 50 110 40 150 46 C175 50 190 48 212 50" stroke="#e0b45a" stroke-width="1.2" fill="none"/>',
   deer(14,True),deer(70),deer(126),
   # sack and gifts
   '<path d="M270 52 Q262 20 288 16 Q312 18 304 52 Z" fill="#8b5e3c"/><path d="M276 22 q12 -6 24 0" stroke="#5e3d24" stroke-width="2" fill="none"/>',
   '<rect x="278" y="8" width="12" height="12" rx="1.5" fill="#4f78ad"/><rect x="283" y="8" width="2.5" height="12" fill="#f3efe6"/>',
   '<rect x="292" y="12" width="10" height="9" rx="1.5" fill="#8fe07a"/><rect x="296" y="12" width="2" height="9" fill="#c8423c"/>',
   # santa
   '<rect x="234" y="30" width="30" height="26" rx="9" fill="#c8262c"/><rect x="234" y="44" width="30" height="4" fill="#2a1a12"/><rect x="246" y="43" width="6" height="6" rx="1" fill="none" stroke="#ffd54a" stroke-width="1.6"/>',
   '<g class="wv"><path d="M238 36 L226 22" stroke="#c8263c" stroke-width="6.5" stroke-linecap="round"/><circle cx="225" cy="20" r="3.8" fill="#2f2f2f"/><path d="M231 30 l-4 -4" stroke="#fff" stroke-width="2.5"/></g>',
   '<circle cx="249" cy="22" r="8" fill="#f2c7a0"/><path d="M240 22 q9 18 18 0 q-2 6 -9 6 q-7 0 -9 -6 z" fill="#fff"/><path d="M243 24 q6 3 12 0" stroke="#fff" stroke-width="3" stroke-linecap="round"/>',
   '<circle cx="246" cy="20" r="1" fill="#2a1a12"/><circle cx="252.5" cy="20" r="1" fill="#2a1a12"/><circle cx="249.3" cy="23" r="1.6" fill="#e89a8a"/>',
   '<path d="M240 17 Q246 2 262 6 Q256 10 258 17 Z" fill="#c8262c"/><rect x="239" y="15" width="20" height="4.5" rx="2.2" fill="#fff"/><circle cx="263" cy="6" r="3" fill="#fff"/>',
   # sleigh
   '<path d="M212 46 Q210 74 240 74 L300 74 Q320 74 322 50 L322 34 Q320 26 312 32 L306 46 Z" fill="#c0392b"/>',
   '<path d="M212 46 L306 46 L312 32 Q320 26 322 34" stroke="#f1cf6a" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
   '<path d="M232 60 q20 -8 40 0 q20 8 40 0" stroke="#f1cf6a" stroke-width="1.4" fill="none" opacity=".8"/>',
   '<path d="M226 74 L226 84 M300 74 L300 84" stroke="#d8b25a" stroke-width="2.2"/><path d="M204 84 L318 84 Q334 84 334 70" stroke="#f1cf6a" stroke-width="3" fill="none" stroke-linecap="round"/>']
for k,(x,y) in enumerate([(330,40),(340,52),(348,34),(338,62),(352,48),(344,26)]):
    S.append(f'<g class="sp" style="animation-delay:{k*0.18:.2f}s"><circle cx="{x}" cy="{y}" r="4" fill="url(#xl4)"/><circle cx="{x}" cy="{y}" r="1.2" fill="#fff6c8"/></g>')
S.append('</svg>')
SLED="".join(S)

CSS = r'''<style id="lgexmas">
:root{--xt:clamp(58px,calc((100vw - 1190px)/2),150px)}
#xglow{position:fixed;top:0;left:0;right:0;bottom:0;pointer-events:none;z-index:23;background:radial-gradient(ellipse 460px 340px at 0% 100%,rgba(255,168,80,.11),transparent 70%),linear-gradient(180deg,rgba(255,196,120,.07),transparent 110px)}
#xsnow{position:fixed;top:0;left:0;width:100vw;height:100vh;pointer-events:none;z-index:24}
#xlights{position:absolute;top:100%;left:0;width:100%;height:40px;z-index:1;pointer-events:none;overflow:visible}#xlights.xfix{position:fixed;top:0;width:100vw;z-index:101}
#xtree{position:fixed;left:2px;bottom:0;z-index:25;width:var(--xt);height:calc(var(--xt)*1.3125);pointer-events:none;filter:drop-shadow(0 8px 14px rgba(0,0,0,.5))}
.tw{animation:xtw 2.2s ease-in-out infinite}.tw2{animation:xtw 3s ease-in-out infinite}
@keyframes xtw{50%{opacity:.3}}
#xbtn{position:fixed;left:8px;bottom:calc(var(--xt)*1.3125 + 6px);z-index:25;font:600 11px Figtree,system-ui,sans-serif;color:#f6e7cf;background:rgba(30,22,18,.82);border:1px solid rgba(255,190,120,.35);border-radius:99px;padding:4px 10px;cursor:pointer;min-height:28px}
#xbtn:hover{border-color:#ffc27a}
body.xoff #xsnow,body.xoff #xtree,body.xoff #xsled,body.xoff #xlights,body.xoff #xglow{display:none}body.xoff #xbtn{bottom:8px}
#xsled{position:fixed;top:205px;left:0;z-index:26;width:270px;height:75px;pointer-events:none;transform:translateX(110vw);will-change:transform;filter:drop-shadow(0 4px 8px rgba(0,0,0,.45))}
#xsled.go{animation:xfly 15s linear forwards}
@keyframes xfly{0%{transform:translateX(110vw) translateY(0)}25%{transform:translateX(75vw) translateY(-12px)}50%{transform:translateX(40vw) translateY(8px)}75%{transform:translateX(10vw) translateY(-10px)}100%{transform:translateX(-300px) translateY(0)}}
#xsled .lg{transform-box:fill-box;transform-origin:50% 0;animation:xgal .45s ease-in-out infinite alternate}#xsled .lg2{animation-delay:-.225s}
@keyframes xgal{from{transform:rotate(18deg)}to{transform:rotate(-18deg)}}
#xsled .wv{transform-box:fill-box;transform-origin:85% 95%;animation:xwave .7s ease-in-out infinite alternate}
@keyframes xwave{from{transform:rotate(-18deg)}to{transform:rotate(14deg)}}
#xsled .rn{animation:xtw .9s ease-in-out infinite}
#xsled .sp{animation:xsp 1.1s ease-out infinite}
@keyframes xsp{0%{opacity:0;transform:translateX(-10px)}30%{opacity:1}100%{opacity:0;transform:translateX(14px)}}
@media(max-width:600px){:root{--xt:56px}#xbtn{left:62px;bottom:8px;font-size:10px;padding:3px 8px;min-height:24px}body.xoff #xbtn{left:8px}#xsled{top:230px;width:180px;height:50px}}
@media(prefers-reduced-motion:reduce){#xsled{display:none}.tw,.tw2,.lb{animation:none!important}}
</style>'''

JS = r'''<script>(function(){try{if(window.top!==window.self)return;var d=new Date(Date.now()+(330+new Date().getTimezoneOffset())*6e4),m=d.getMonth(),t=d.getDate();
if(!__FORCE__&&!((m===11&&t>=20)||(m===0&&t<=2)))return;
var ART=__ART__;
function start(){var b=document.body;if(!b||document.getElementById('xtree'))return;
 var RM=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches,off=false;try{localStorage.removeItem('lge_xmas_off')}catch(e){}try{if(/[?&]xmas=on/.test(location.search))sessionStorage.removeItem('lge_xmas_off');off=sessionStorage.getItem('lge_xmas_off')==='1'}catch(e){}
 if(off)b.classList.add('xoff');
 b.insertAdjacentHTML('beforeend','<div id="xglow" aria-hidden="true"></div><canvas id="xsnow" aria-hidden="true"></canvas><svg id="xlights" aria-hidden="true"></svg>'+ART.tree+ART.sled+'<button id="xbtn" type="button">'+(off?'Show Christmas':'Hide Christmas')+'</button>');
 var btn=document.getElementById('xbtn');btn.onclick=function(){off=!off;b.classList.toggle('xoff',off);btn.textContent=off?'Show Christmas':'Hide Christmas';try{sessionStorage.setItem('lge_xmas_off',off?'1':'0')}catch(e){}};
 var L=document.getElementById('xlights');
 var BC=['#ff4a4a','#ffb03a','#45c96a','#4aa3ff','#fff0c4'],BD=['#a3191c','#b0620c','#1b7536','#1a5cab','#c99d4c'],GD='';
 for(var g=0;g<5;g++)GD+='<radialGradient id="xb'+g+'" cx="36%" cy="28%" r="80%"><stop offset="0" stop-color="#fffdf2"/><stop offset=".3" stop-color="'+BC[g]+'"/><stop offset="1" stop-color="'+BD[g]+'"/></radialGradient><radialGradient id="xg'+g+'"><stop offset="0" stop-color="'+BC[g]+'" stop-opacity=".75"/><stop offset=".45" stop-color="'+BC[g]+'" stop-opacity=".22"/><stop offset="1" stop-color="'+BC[g]+'" stop-opacity="0"/></radialGradient>';
 GD+='<linearGradient id="xsgold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff4b8"/><stop offset=".5" stop-color="#ffcc3d"/><stop offset="1" stop-color="#e0961a"/></linearGradient><radialGradient id="xsglw"><stop offset="0" stop-color="#ffd86b" stop-opacity=".8"/><stop offset="1" stop-color="#ffd86b" stop-opacity="0"/></radialGradient>';
 function lights(){var host=document.querySelector('.top')||document.querySelector('.bar'),fix=!host||getComputedStyle(host).position==='static';
  if(!fix&&L.parentNode!==host)host.appendChild(L);L.setAttribute('class',fix?'xfix':'');
  var w=fix?innerWidth:host.clientWidth,mob=w<600,sp=mob?46:72,sag=mob?6:9,sc=mob?.8:1.08,h=Math.ceil(2+sag+20*sc+12),n=Math.ceil(w/sp)+1,o=['<defs>'+GD+'</defs>'],wire='M0 2',i,x0;
  L.setAttribute('viewBox','0 0 '+w+' '+h);L.style.height=h+'px';
  for(i=0;i<n;i++){x0=i*sp;wire+=' Q'+(x0+sp/2)+' '+(2+sag*2)+' '+(x0+sp)+' 2'}
  o.push('<path d="'+wire+'" stroke="#122017" stroke-width="2.2" fill="none"/><path d="'+wire+'" stroke="#3f5f46" stroke-width=".8" fill="none" stroke-dasharray="3 2.2" transform="translate(0 -.5)"/>');
  for(i=0;i<n;i++){x0=i*sp;var x=x0+sp/2,y=2+sag,c=i%5,rot=((i*37)%17)-8,dl=((i*0.53)%2.6).toFixed(2),du=(2+(i%3)*0.7).toFixed(1),an='animation:xtw '+du+'s ease-in-out '+dl+'s infinite';
   if(i%6===5){o.push('<g transform="translate('+x+' '+y+') scale('+sc+')"><rect x="-1" y="-1" width="2" height="4" fill="#122017"/><circle cx="0" cy="11" r="17" fill="url(#xsglw)" style="'+an+'"/>');
    var s='',R=8,r=3.4;for(var q=0;q<10;q++){var a=-Math.PI/2+q*Math.PI/5,rr=q%2?r:R;s+=(rr*Math.cos(a)).toFixed(2)+','+(11+rr*Math.sin(a)).toFixed(2)+' '}
    o.push('<polygon points="'+s+'" fill="url(#xsgold)" stroke="#fff3b8" stroke-width=".7" stroke-linejoin="round"/></g>');continue}
   o.push('<g transform="translate('+x+' '+y+') rotate('+rot+') scale('+sc+')"><circle cx="0" cy="13" r="17" fill="url(#xg'+c+')" style="'+an+'"/>'+
    '<path d="M0 5.5C-4.6 6.5-5.8 12.5-3.4 16.8C-2 19.4 2 19.4 3.4 16.8C5.8 12.5 4.6 6.5 0 5.5Z" fill="url(#xb'+c+')"/>'+
    '<ellipse cx="-1.7" cy="10.6" rx="1" ry="2.7" fill="#fff" opacity=".6" transform="rotate(14 -1.7 10.6)"/>'+
    '<rect x="-2.9" y="-.5" width="5.8" height="7" rx="1.3" fill="#1d3826"/><rect x="-2.9" y="1.6" width="5.8" height=".8" fill="#0f1f15"/><rect x="-2.9" y="3.8" width="5.8" height=".8" fill="#0f1f15"/><rect x="-2.1" y="0" width="1" height="6" fill="#57795e" opacity=".8"/></g>')}
  L.innerHTML=o.join('')}
 lights();var rz;addEventListener('resize',function(){clearTimeout(rz);rz=setTimeout(lights,150)});
 var cv=document.getElementById('xsnow'),x=cv.getContext('2d'),W=0,H=0,F=[];
 function size(){W=cv.width=innerWidth;H=cv.height=innerHeight;var n=Math.min(110,Math.round(W/13));while(F.length<n)F.push(flake(true));F.length=n}
 function flake(any){var bk=Math.random()<.1;return{x:Math.random()*W,y:any?Math.random()*H:-10,r:bk?Math.random()*3+3.5:Math.random()*1.7+.7,s:bk?Math.random()*.35+.5:Math.random()*.55+.3,w:Math.random()*6.28,a:bk?Math.random()*.12+.1:Math.random()*.45+.35}}
 size();addEventListener('resize',size);
 function still(){x.clearRect(0,0,W,H);x.fillStyle='#fff';for(var i=0;i<F.length;i++){var f=F[i];x.globalAlpha=f.a;x.beginPath();x.arc(f.x,f.y,f.r,0,6.283);x.fill()}x.globalAlpha=1}
 if(RM){still();addEventListener('resize',still);return}
 var run=true;document.addEventListener('visibilitychange',function(){run=!document.hidden;if(run)requestAnimationFrame(tick)});
 function tick(){if(!run)return;if(!off){x.clearRect(0,0,W,H);x.fillStyle='#fff';for(var i=0;i<F.length;i++){var f=F[i];f.y+=f.s;f.w+=.011;f.x+=Math.sin(f.w)*.35;
  if(f.y>H+10){F[i]=flake(false);continue}x.globalAlpha=f.a;x.beginPath();x.arc(f.x,f.y,f.r,0,6.283);x.fill()}x.globalAlpha=1}
  requestAnimationFrame(tick)}requestAnimationFrame(tick);
 var sl=document.getElementById('xsled');function fly(){if(!off&&!document.hidden){sl.classList.remove('go');void sl.offsetWidth;sl.classList.add('go')}}
 setTimeout(fly,2500);setInterval(fly,40000)}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start()}catch(e){}})();</script>'''

SNIPPET = CSS + JS.replace("__ART__", json.dumps({"tree": TREE, "sled": SLED, "grads": grads, "lc": LC}).replace("</", "<\\/"))


def in_season(now=None) -> bool:
    t = time.gmtime((now or time.time()) + 19800)          # India time
    return (t.tm_mon == 12 and t.tm_mday >= 20) or (t.tm_mon == 1 and t.tm_mday <= 2)


def snippet(now=None) -> str:
    flag = os.getenv("XMAS", "")
    if flag == "0" or (flag != "1" and not in_season(now)):
        return ""
    return SNIPPET.replace("__FORCE__", "true" if flag == "1" else "false")
