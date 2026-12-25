"""Christmas layer (owner, 24 Dec: "add a christmas theme to the site like snowfall, christmas tree gifts, santa moving").

Light snowfall, a small tree with gifts in the bottom-left corner, and Santa's sleigh crossing under the header now and
then. Site-wide through tracker/polish.head(), so every page built by web._html gets it; embeds (iframes) and share cards
do not. It never blocks a click (pointer-events: none), sits below menus, overlays and sign-in, pauses in background tabs,
and is off with prefers-reduced-motion (the tree stays, still). Visitors can hide it ("Hide snow", remembered on the device).
In season only: 20 Dec to 1 Jan (India time), checked on the server and again in the browser. XMAS=0 turns it off, XMAS=1
forces it on (for testing)."""
import os
import time

SNIPPET = r"""<style id="lgexmas">
#xsnow{position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:24}
#xtree{position:fixed;left:6px;bottom:6px;z-index:25;width:54px;height:69px;pointer-events:none;filter:drop-shadow(0 6px 10px rgba(0,0,0,.45))}
#xtree .tw{animation:xtw 1.6s ease-in-out infinite}#xtree .tw:nth-child(2n){animation-delay:.5s}#xtree .tw:nth-child(3n){animation-delay:1s}
@keyframes xtw{50%{opacity:.25}}
#xbtn{position:fixed;left:8px;bottom:80px;z-index:25;font:600 11px Figtree,system-ui,sans-serif;color:#EDF3FA;background:rgba(16,25,37,.88);border:1px solid #27364A;border-radius:99px;padding:4px 10px;cursor:pointer;min-height:28px}
#xbtn:hover{border-color:#A8B5C8}
body.xoff #xsnow,body.xoff #xtree,body.xoff #xsled{display:none}body.xoff #xbtn{bottom:12px}
#xsled{position:fixed;top:190px;left:0;z-index:26;width:190px;height:64px;pointer-events:none;transform:translateX(110vw);will-change:transform}
#xsled.go{animation:xfly 16s linear forwards}
@keyframes xfly{0%{transform:translateX(110vw) translateY(0)}25%{transform:translateX(75vw) translateY(-10px)}50%{transform:translateX(40vw) translateY(6px)}75%{transform:translateX(10vw) translateY(-8px)}100%{transform:translateX(-220px) translateY(0)}}
@media(max-width:600px){#xtree{width:40px;height:51px;left:6px;bottom:6px;opacity:.9}#xbtn{left:50px;bottom:8px;font-size:10px;padding:3px 8px;min-height:24px}body.xoff #xbtn{left:8px;bottom:8px}#xsled{top:240px;width:140px;height:47px}}
@media(prefers-reduced-motion:reduce){#xsnow,#xsled{display:none}#xtree .tw{animation:none}}
</style>
<script>(function(){try{if(window.top!==window.self)return;var d=new Date(Date.now()+(330+new Date().getTimezoneOffset())*6e4),m=d.getMonth(),t=d.getDate();
if(!__FORCE__&&!((m===11&&t>=20)||(m===0&&t<=1)))return;
function start(){var b=document.body;if(!b||document.getElementById('xtree'))return;
 var RM=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches,off=false;try{off=localStorage.getItem('lge_xmas_off')==='1'}catch(e){}
 if(off)b.classList.add('xoff');
 b.insertAdjacentHTML('beforeend','<canvas id="xsnow" aria-hidden="true"></canvas>'+
 '<svg id="xtree" viewBox="0 0 72 92" aria-hidden="true"><rect x="31" y="68" width="10" height="10" fill="#6b3f1d"/>'+
 '<polygon points="36,8 14,40 58,40" fill="#1f7a45"/><polygon points="36,22 9,56 63,56" fill="#1b6b3d"/><polygon points="36,36 5,72 67,72" fill="#185e36"/>'+
 '<polygon points="36,1 38.4,6.4 44,6.8 39.7,10.4 41.1,16 36,13 30.9,16 32.3,10.4 28,6.8 33.6,6.4" fill="#ffd54a"/>'+
 '<g><circle class="tw" cx="30" cy="32" r="2.2" fill="#ff5a5a"/><circle class="tw" cx="44" cy="36" r="2.2" fill="#ffd54a"/><circle class="tw" cx="24" cy="50" r="2.2" fill="#7cc4de"/>'+
 '<circle class="tw" cx="40" cy="48" r="2.2" fill="#ff5a5a"/><circle class="tw" cx="50" cy="54" r="2.2" fill="#b7f34a"/><circle class="tw" cx="18" cy="66" r="2.2" fill="#ffd54a"/>'+
 '<circle class="tw" cx="34" cy="62" r="2.2" fill="#7cc4de"/><circle class="tw" cx="54" cy="68" r="2.2" fill="#ff5a5a"/></g>'+
 '<rect x="2" y="74" width="16" height="16" rx="2" fill="#d83a3a"/><rect x="9" y="74" width="2.5" height="16" fill="#ffd54a"/><rect x="2" y="80.5" width="16" height="2.5" fill="#ffd54a"/>'+
 '<rect x="50" y="77" width="18" height="13" rx="2" fill="#3b7dd8"/><rect x="57.8" y="77" width="2.5" height="13" fill="#f3f3f3"/><rect x="50" y="82" width="18" height="2.5" fill="#f3f3f3"/>'+
 '<rect x="20" y="80" width="12" height="10" rx="2" fill="#b7f34a"/><rect x="25" y="80" width="2" height="10" fill="#d83a3a"/></svg>'+
 '<svg id="xsled" viewBox="0 0 190 64" aria-hidden="true"><g fill="none" stroke="#c9a27a" stroke-width="1.2"><path d="M70 40 L100 38"/><path d="M38 40 L62 39"/></g>'+
 '<g fill="#8a5a33"><ellipse cx="22" cy="36" rx="13" ry="6"/><rect x="12" y="38" width="2" height="12"/><rect x="28" y="38" width="2" height="12"/><circle cx="9" cy="29" r="4.5"/>'+
 '<ellipse cx="54" cy="36" rx="13" ry="6"/><rect x="44" y="38" width="2" height="12"/><rect x="60" y="38" width="2" height="12"/><circle cx="41" cy="29" r="4.5"/></g>'+
 '<g stroke="#c9a27a" stroke-width="1.4" fill="none"><path d="M8 25 l-3 -6 M8 25 l2 -7 M40 25 l-3 -6 M40 25 l2 -7"/></g><circle cx="5" cy="29" r="1.6" fill="#ff4040"/>'+
 '<path d="M96 30 h52 a10 10 0 0 1 10 10 v4 h-58 z" fill="#c8262c"/><path d="M92 50 h70 a6 6 0 0 0 6 -6" fill="none" stroke="#ffd54a" stroke-width="2.4"/>'+
 '<rect x="134" y="14" width="18" height="18" rx="3" fill="#3b7dd8"/><rect x="142" y="14" width="2.5" height="18" fill="#ffd54a"/>'+
 '<circle cx="118" cy="16" r="6" fill="#f2c7a0"/><path d="M110 14 q8 -12 16 0 z" fill="#c8262c"/><circle cx="126" cy="9" r="2.2" fill="#fff"/><path d="M111 18 q7 9 14 0" fill="#fff"/>'+
 '<rect x="109" y="21" width="18" height="11" rx="4" fill="#c8262c"/><rect x="109" y="25" width="18" height="2.4" fill="#222"/></svg>'+
 '<button id="xbtn" type="button">'+(off?'Show snow':'Hide snow')+'</button>');
 var btn=document.getElementById('xbtn');btn.onclick=function(){off=!off;b.classList.toggle('xoff',off);btn.textContent=off?'Show snow':'Hide snow';try{localStorage.setItem('lge_xmas_off',off?'1':'0')}catch(e){}};
 if(RM)return;
 var cv=document.getElementById('xsnow'),x=cv.getContext('2d'),W=0,H=0,F=[];
 function size(){W=cv.width=innerWidth;H=cv.height=innerHeight;var n=Math.min(90,Math.round(W/16));while(F.length<n)F.push(flake(true));F.length=n}
 function flake(any){return{x:Math.random()*W,y:any?Math.random()*H:-6,r:Math.random()*1.8+.8,s:Math.random()*.6+.35,w:Math.random()*Math.PI*2,a:Math.random()*.45+.35}}
 size();addEventListener('resize',size);
 var run=true;document.addEventListener('visibilitychange',function(){run=!document.hidden;if(run)requestAnimationFrame(tick)});
 function tick(){if(!run)return;if(!off){x.clearRect(0,0,W,H);for(var i=0;i<F.length;i++){var f=F[i];f.y+=f.s;f.w+=.012;f.x+=Math.sin(f.w)*.35;
  if(f.y>H+6){F[i]=flake(false);continue}x.globalAlpha=f.a;x.fillStyle='#fff';x.beginPath();x.arc(f.x,f.y,f.r,0,6.283);x.fill()}x.globalAlpha=1}
  requestAnimationFrame(tick)}requestAnimationFrame(tick);
 var sl=document.getElementById('xsled');function fly(){if(!off&&!document.hidden){sl.classList.remove('go');void sl.offsetWidth;sl.classList.add('go')}}
 setTimeout(fly,3000);setInterval(fly,45000)}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start()}catch(e){}})();</script>"""


def in_season(now=None) -> bool:
    t = time.gmtime((now or time.time()) + 19800)          # India time
    return (t.tm_mon == 12 and t.tm_mday >= 20) or (t.tm_mon == 1 and t.tm_mday <= 1)


def snippet(now=None) -> str:
    flag = os.getenv("XMAS", "")
    if flag == "0" or (flag != "1" and not in_season(now)):
        return ""
    return SNIPPET.replace("__FORCE__", "true" if flag == "1" else "false")
