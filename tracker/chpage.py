"""/ch/<sid> and /india/ch/<sid>: one channel's page. Everything the site recorded (scenepage.PANEL_JS: today / 7 / 30
days / all time, Super Chats, subscribers and views), plus its streams in the last 30 days as the platform lists them
(/api/past, ytextra.past_streams). Search results open here; the Watch button goes to the stream."""
import html
import json

from tracker import eventpage, scenepage, sharekit

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__NAME__ live stats | __BRAND__ (beta)</title>
<meta name="description" content="__NAME__: live viewers, peak, average viewers, hours watched, Super Chats and past streams.">
<meta property="og:title" content="__NAME__ live stats | __BRAND__"><meta name="theme-color" content="#07051a">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:#0b0b12;--bg2:#121219;--card:#13131c;--card2:#1a1a26;--ink:#eeeef5;--muted:#8d8ca3;--line:#262636;--lime:#b6f23a;--purple:#a58bff;--red:#ff4d5e}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
body{background:radial-gradient(900px 420px at 85% -15%,rgba(124,92,255,.13),transparent 60%),var(--bg);min-height:100vh}a{color:inherit}
.top{position:sticky;top:0;z-index:30;background:rgba(11,11,18,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .in{max-width:1000px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.brand{color:var(--lime);font:700 18px "Barlow Condensed",sans-serif;text-transform:uppercase;text-decoration:none;letter-spacing:.04em;white-space:nowrap}
.beta{font:700 10px "Barlow Condensed",sans-serif;color:#0b0b12;background:var(--lime);padding:2px 6px;letter-spacing:.08em;margin-left:-6px}
.nav{margin-left:auto;display:flex;gap:12px;font:13px "Barlow Condensed",sans-serif;letter-spacing:.04em}.nav a{text-decoration:none;color:var(--muted)}.nav a:hover{color:var(--lime)}
.wrap{max-width:1000px;margin:0 auto;padding:0 16px 28px}
.crumb{font:12px "Barlow Condensed",sans-serif;color:var(--muted);margin-top:18px;letter-spacing:.04em}.crumb a{text-decoration:none}
.hd{display:grid;grid-template-columns:84px minmax(0,1fr) auto;gap:16px;align-items:center;margin-top:12px}
.hd img,.hd .ph{width:84px;height:84px;border-radius:50%;object-fit:cover;border:2px solid var(--line);background:var(--card2);display:grid;place-items:center;font:700 26px "Barlow",sans-serif;color:var(--muted)}
.hd.live img,.hd.live .ph{border-color:var(--red);box-shadow:0 0 0 3px rgba(255,77,94,.25)}
h1{font:700 40px/1.05 "Barlow Condensed",sans-serif;margin:0;text-transform:uppercase;word-break:break-word}
.meta{color:var(--muted);font-size:14px;margin-top:4px}.meta b{color:var(--ink);font-weight:600}
.btn{background:var(--lime);color:#0b0b12;border:0;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.05em;padding:9px 16px;cursor:pointer;text-decoration:none;display:inline-block;white-space:nowrap}
.btn.red{background:var(--red);color:#fff}
.card{background:var(--card);border:1px solid var(--line);margin-top:14px}
.dpeer{padding:10px 16px 14px}.dpr{display:grid;grid-template-columns:1fr 2fr 56px;gap:10px;align-items:center;padding:7px 0;border-top:1px solid var(--line);font-size:13px}
.dpr small{display:block;color:var(--muted);font-size:11px}.dbar{position:relative;height:10px;background:var(--card2)}.dbar i{position:absolute;top:0;bottom:0;background:rgba(182,242,58,.25)}
.dbar b{position:absolute;top:-4px;width:3px;height:18px;background:var(--lime)}.dpr{grid-template-columns:1fr 2fr 110px!important}.dpr .pc{font-size:19px!important;padding-right:2px}
@media(max-width:600px){.dpr{grid-template-columns:1fr 96px!important;row-gap:6px}.dpr .dbar{grid-column:1/-1;grid-row:2}.dpr .pc{grid-row:1;grid-column:2}}
.dpr .pc{font:700 22px "Barlow Condensed",sans-serif;text-align:right;line-height:1.05;white-space:nowrap}.dpr .pc small{display:block;font:500 11px "Barlow",sans-serif;color:var(--muted);letter-spacing:0;margin-top:2px;white-space:normal}
.pshare{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:4px 0 12px;font-size:12px;color:var(--muted)}.pshare span{margin-right:4px}
.pshare button{background:var(--lime);color:#0b0b12;border:0;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.05em;padding:6px 11px;cursor:pointer}.pshare button:disabled{opacity:.5}.tl a{display:grid;grid-template-columns:minmax(0,1fr) 120px 120px 120px 70px;gap:10px;align-items:center;padding:12px 0;border-top:1px solid var(--line);color:inherit;text-decoration:none}
.tl a:hover{background:rgba(255,255,255,.02)}.tl b{font-size:15px}.tl small{display:block;color:var(--muted);font-size:12px;margin-top:2px}.tl .n{text-align:right;font-weight:700}.tl .n small{font-weight:400}
.tl .go{text-align:right;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.06em;color:var(--lime)}.tl .hdr{display:grid;grid-template-columns:minmax(0,1fr) 120px 120px 120px 70px;gap:10px;font:600 11px "Barlow Condensed",sans-serif;letter-spacing:.08em;color:var(--muted);padding:6px 0}.tl .hdr span:not(:first-child){text-align:right}
#tlist,#thist{padding:0 16px 10px}.th{margin-top:18px}.th h3{font-size:14px;margin:0 0 8px}.th .r{display:grid;grid-template-columns:150px minmax(0,1fr) 70px;gap:10px;align-items:center;padding:5px 0;font-size:13px}.th .r i{display:block;height:10px;background:#3d5a1a}.th .r.me i{background:var(--lime)}.th .r.me span{color:var(--lime);font-weight:700}.th .r b{text-align:right}
@media(max-width:640px){.tl a,.tl .hdr{grid-template-columns:minmax(0,1fr) 84px 60px}.tl a>:nth-child(3),.tl a>:nth-child(4),.tl .hdr>:nth-child(3),.tl .hdr>:nth-child(4){display:none}.th .r{grid-template-columns:110px minmax(0,1fr) 54px}}
.ptop{margin:10px 0 16px}.ptop:empty{display:none}.ptop span{font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.08em;color:var(--muted)}
.ytab{overflow-x:auto;padding:10px 16px 14px}.ytab table{border-collapse:collapse;width:100%;font-size:13px;min-width:560px}.ytab th{color:var(--muted);font-weight:500;text-align:right;padding:6px 8px;font-size:11px}
.ytab td{text-align:right;padding:6px 8px;border-top:1px solid var(--line);white-space:nowrap}.ytab th:first-child,.ytab td:first-child{text-align:left}
.tcm{padding:10px 16px;border-top:1px solid var(--line);font-size:13px}.tcm small{color:var(--muted);display:block;margin-top:3px;font-size:11px}

.card h2{font-size:19px;margin:0;padding:14px 16px 0}.card .cap{color:var(--muted);font-size:12px;padding:2px 16px 0}
.lv{color:var(--red);font:600 11px "Barlow Condensed",sans-serif;margin-right:4px}.lv:before{content:"\25CF ";}
.av{position:relative;width:38px;height:38px}.av img,.av .ph{width:38px;height:38px;border-radius:50%;object-fit:cover}.av .bd{display:none}
.lbl{color:var(--red);font:12px "Barlow Condensed",sans-serif;letter-spacing:.06em;text-transform:uppercase}.muted{color:var(--muted)}
.cx{border-left:0;background:transparent;padding:6px 16px 16px}.cx .cxh,.cx .cxtt{display:none}
.ps{padding:6px 16px 14px}.ps a{display:grid;grid-template-columns:96px minmax(0,1fr) 80px 80px 90px;gap:10px;padding:9px 0;border-bottom:1px solid #1c1c29;text-decoration:none;align-items:center}
.ps a:hover .t{color:var(--lime)}.ps .d{color:var(--muted);font-size:12px}.ps .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ps .n{text-align:right;font:600 15px "Barlow Condensed",sans-serif}.ps .n small{display:block;font:400 11px "Barlow",sans-serif;color:var(--muted)}
.ps .hdr{display:grid;grid-template-columns:96px minmax(0,1fr) 80px 80px 90px;gap:10px;font:500 11px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.05em;padding:4px 0;border-bottom:1px solid var(--line)}
.ps .hdr span:nth-child(n+3){text-align:right}
.empty{color:var(--muted);padding:12px 16px 16px}
.rks{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.rk{background:var(--card);border:1px solid var(--line);padding:5px 10px;font-size:12px;color:var(--muted);text-decoration:none}
.rk b{font:700 17px "Barlow Condensed",sans-serif;color:var(--ink);margin-right:4px}.rk.g1 b{color:#ffd23f}.rk.g2 b{color:#d9dde8}.rk.g3 b{color:#ff9f5a}.rk:hover{border-color:var(--lime)}
.vk{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;padding:12px 16px 0}.vk div{background:var(--card2);padding:10px 12px;font-size:12px;color:var(--muted)}
.vk b{display:block;font:700 24px "Barlow Condensed",sans-serif;color:var(--ink)}.vk b.up{color:var(--lime)}
.vseg{display:inline-flex;border:1px solid var(--line);margin:12px 16px 0}.vseg button{background:none;border:0;color:var(--muted);font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:6px 10px;cursor:pointer}.vseg button.on{background:var(--lime);color:#0b0b12}
#vchart{display:block;width:calc(100% - 32px);height:200px;margin:10px 16px 0}
.vtools{display:flex;flex-wrap:wrap;gap:0 8px}.vtools .vseg{margin-right:0}
#vidchart{display:block;width:calc(100% - 32px);height:260px;margin:12px 16px 0;cursor:crosshair}
.vtip{position:fixed;pointer-events:none;background:rgba(18,18,25,.96);border:1px solid var(--line);padding:6px 9px;font-size:12px;max-width:280px;display:none;z-index:50}
.vtip b{font:700 15px "Barlow Condensed",sans-serif}
.vl .lvs{display:block;color:var(--lime);font-size:12px;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vl a,.vl .hdr{grid-template-columns:70px minmax(0,1fr) 70px 70px 64px 70px 60px 60px!important}
.vhead{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;padding-right:16px}.vhead .btn{margin-top:14px;flex:none}
.vk.life div{background:linear-gradient(160deg,rgba(124,92,255,.16),var(--card2) 70%)}.vk.life b{font-size:28px}
.ins{display:grid;grid-template-columns:1.3fr 1fr 1fr;gap:8px;padding:12px 16px 0}.ins>div{background:var(--card2);padding:10px 12px;font-size:12px;color:var(--muted)}
.ins h4{margin:0 0 6px;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.05em;color:var(--red);text-transform:uppercase}
.wk{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;align-items:end;height:64px}.wk span{display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;font-size:10px}
.wk i{display:block;width:100%;background:#4a3a9a;border-radius:2px 2px 0 0}.wk span.best i{background:var(--lime)}.wk span.best{color:var(--lime)}
.fr{display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid #1c1c29}.fr b{color:var(--ink);font:600 14px "Barlow Condensed",sans-serif}
.xm{color:var(--lime)}
.lvtag{color:var(--red);font:600 10px "Barlow Condensed",sans-serif;margin-right:4px;letter-spacing:.04em}
.vm{padding:8px 16px 16px;display:flex;flex-wrap:wrap;gap:6px}.vm span{background:var(--card2);padding:5px 9px;font-size:12px;color:var(--muted)}.vm b{color:var(--ink);font-weight:600}
__PANEL_CSS__
@media(max-width:640px){#vidchart{height:210px}.vtools{gap:0}.vseg button{padding:6px 8px;font-size:11px}.vk b{font-size:20px}.vk div{padding:8px 10px}
.ins{grid-template-columns:1fr;padding:10px 12px 0}.vhead{padding-right:12px}.vk.life b{font-size:22px}
#vidchart{width:calc(100% - 24px);margin:10px 12px 0;height:180px}.vtools{padding:0}
.vl a,.vl .hdr{grid-template-columns:52px minmax(0,1fr) 58px 58px!important}.vl a>:nth-child(n+5),.vl .hdr>:nth-child(n+5){display:none}
.vk{grid-template-columns:repeat(2,1fr);padding:10px 12px 0}.vk div:last-child{grid-column:1/-1}#vchart{width:calc(100% - 24px);margin:10px 12px 0;height:170px}.vseg{margin:10px 12px 0}.vm{padding:8px 12px 12px}
.wrap{padding:0 12px 20px}.top .in{padding:9px 12px}.brand{font-size:15px}.nav{display:none}
.hd .act{display:flex;gap:8px}.hd .act .btn{flex:1}.hd{grid-template-columns:60px minmax(0,1fr);gap:12px}.hd img,.hd .ph{width:60px;height:60px}h1{font-size:28px}.hd .act{grid-column:1/-1}.hd .act .btn{width:100%;text-align:center}
.cx{padding:4px 12px 12px}.cxc{grid-template-columns:1fr}.cxt td{font-size:14px;padding:4px 3px}.cxt th{padding:4px 3px;font-size:10px}.cxd div{grid-template-columns:52px minmax(0,1fr) 64px 50px}.cxd div span:nth-child(5){display:none}
.ps{padding:4px 12px 12px}.ps a,.ps .hdr{grid-template-columns:62px minmax(0,1fr) 64px}.ps a>:nth-child(3),.ps .hdr>:nth-child(3),.ps a>:nth-child(5),.ps .hdr>:nth-child(5){display:none}.vl a>:nth-child(3),.vl .hdr>:nth-child(3){display:block}.vl a>:nth-child(n+5),.vl .hdr>:nth-child(n+5){display:none}}
.hd .act{grid-column:1/-1}.plats{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.plats>*{font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.05em;text-transform:uppercase;padding:5px 12px;border:1px solid;border-left-width:3px;text-decoration:none;color:var(--muted)}.plats .on{color:var(--ink);background:var(--card2)}.act{display:flex;gap:8px;flex-wrap:wrap}.btn.ghost{background:transparent;border:1px solid var(--line);color:var(--ink)}
.bopts{display:flex;flex-wrap:wrap;gap:6px;margin:12px 16px 0}.bopts button{background:var(--card2);border:1px solid var(--line);color:var(--muted);font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.03em;padding:6px 10px;cursor:pointer;text-align:left}.bopts button.on{border-color:var(--lime);color:var(--ink)}.bopts b{color:var(--lime);margin-right:4px}
.bprev{margin:14px 16px 0;padding:18px;background:repeating-conic-gradient(#15151f 0 25%,#101018 0 50%) 0 0/16px 16px;border:1px solid var(--line);display:flex;justify-content:center;overflow:hidden}.bprev img{max-width:100%;height:auto;display:block}
.bcode{margin:4px 16px 16px}.bcode textarea{width:100%;margin-top:8px;background:#0b0b12;color:var(--ink);border:1px solid var(--line);font:12px ui-monospace,Menlo,monospace;padding:8px;resize:none}.brow{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
#vidcard.ld>:not(.vhead){display:none}.shim{height:14px;border-radius:6px;margin:8px 0;background:linear-gradient(90deg,#1a1a26 25%,#262636 50%,#1a1a26 75%);background-size:200% 100%;animation:shim 1.2s linear infinite}@keyframes shim{to{background-position:-200% 0}}#vidcard.ld .vhead .btn{display:none}#vidcard.ld .vhead{padding-bottom:16px}
.lvc{border-color:#ff4d5e55;background:linear-gradient(180deg,#1d1220,#13131c 60%)}.lvdot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#ff4d5e;margin-right:8px;vertical-align:middle;animation:lvp 1.2s infinite}@keyframes lvp{50%{opacity:.3}}
.lvbig{padding:6px 16px 0;display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}.lvbig b{font:700 54px/1 "Barlow Condensed",sans-serif;font-variant-numeric:tabular-nums}.lvbig span{font-size:13px}.lvbig .up{color:var(--lime)}.lvbig .dn{color:#ff4d5e}
.vk.lvk{grid-template-columns:repeat(3,1fr)!important}.vk.lvk div:last-child{grid-column:auto!important}#lvchart{display:block;width:calc(100% - 32px);height:220px;margin:12px 16px 16px}@media(max-width:640px){.lvbig b{font-size:42px}#lvchart{height:170px;width:calc(100% - 24px);margin:10px 12px 12px}.lvbig{padding:6px 12px 0}}
.dbd{padding:4px 16px 14px}.dbd .r{display:grid;grid-template-columns:86px minmax(0,1fr) 92px 74px 92px 64px 74px;gap:10px;align-items:center;padding:9px 0;border-bottom:1px solid #1c1c29}
.dbd .r.h{font:500 11px "Barlow Condensed",sans-serif;color:var(--muted);letter-spacing:.05em;padding:4px 0;border-bottom:1px solid var(--line)}.dbd .r>:nth-child(n+3){text-align:right}
.dbd .r .d{font-size:13px;color:var(--muted)}.dbd .r .d b{display:block;color:var(--ink);font-weight:600}.dbd .r .t{min-width:0}.dbd .r .t div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dbd .r .t small{color:var(--muted);font-size:11px}.dbd .r .n{font:600 15px "Barlow",sans-serif;font-variant-numeric:tabular-nums}.dbd .r .n small{display:block;font:400 11px "Barlow",sans-serif;color:var(--muted)}
.dbd .r.today{background:linear-gradient(90deg,#ff4d5e14,transparent 70%)}.dbd .r.best .pk{color:var(--lime)}.dbd .bar{height:4px;background:#262636;border-radius:2px;margin-top:4px;overflow:hidden}.dbd .bar i{display:block;height:100%;background:#a58bff}
.dbd .r.today .bar i{background:#ff4d5e}.dbd .r.best .bar i{background:var(--lime)}
.dsum{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:6px 16px 4px}.dsum div{background:#1a1a26;padding:10px 12px}.dsum b{display:block;font:700 22px/1.15 "Barlow",sans-serif}.dsum span{font-size:12px;color:var(--muted)}.dsum .up{color:var(--lime)}.dsum .dn{color:#ff4d5e}
@media(max-width:640px){.dbd .r .t div{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}.dbd{padding:4px 12px 12px}.dbd .r{grid-template-columns:58px minmax(0,1fr) 78px 70px}.dbd .r>:nth-child(4),.dbd .r>:nth-child(6),.dbd .r>:nth-child(7){display:none}.dsum{grid-template-columns:1fr 1fr;padding:6px 12px 4px}}
</style></head><body>
<div class="top"><div class="in"><a class="brand" href="__HOME__">__BRAND__</a><span class="beta">BETA</span><span class="nav"><a href="__HOME__">DASHBOARD</a><a href="__RP__/rankings">RANKINGS</a><a href="/map">MAP</a></span></div></div>
<div class="wrap">
<div class="crumb"><a href="__HOME__">__WHERECAP__</a> / CHANNEL</div>
<div class="hd" id="hd"><span class="ph">..</span><div><h1>__NAME__</h1><div class="meta">Loading...</div></div></div>
<div class="pshare ptop"><button id="chshare" style="display:none">SHARE YOUR STATS</button></div>
<div class="pshare ptop" id="pshare_top"></div>
<div class="card" id="tcard" style="display:none"><h2>Tournaments</h2><div class="cap" id="tcap">Tournaments this channel broadcast officially. Peak = most watching at once, official streams plus watch parties, recorded by this site.</div><div id="tlist" class="tl"></div><div id="thist"></div></div>
<div class="card lvc" id="lvcard" style="display:none"><div class="vhead"><div><h2><span class="lvdot"></span>Live now</h2><div class="cap" id="lvcap"></div></div><a class="btn red" id="lvwatch" target="_blank" rel="noopener">WATCH</a></div>
 <div class="lvbig"><b id="lvnow">-</b><span id="lvd"></span></div>
 <div class="vk lvk"><div><b id="lvpk">-</b>peak this stream</div><div><b id="lvavg">-</b>average this stream</div><div><b id="lvdur">-</b>live for</div></div>
 <canvas id="lvchart"></canvas></div>
<div class="card" id="dbdcard" style="display:none"><h2>Day by day</h2><div class="cap">Every day this channel was live: the most watching at once, the average while live, hours watched and how long it streamed (recorded by this site), and the views its streams that day have now. Times IST.</div><div class="dsum" id="dsum"></div><div class="dbd" id="dbd"></div></div>
<div class="card" id="vidcard" style="display:none"><div class="vhead"><div><h2>Channel performance</h2><div class="cap" id="vidcap"></div></div><button class="btn" id="vshare">SHARE</button></div>
 <div class="vk life" id="lifek"></div>
 <div class="vtools"><div class="vseg" id="vrange"></div><div class="vseg" id="vkind"></div><div class="vseg" id="vmetric"></div><div class="vseg" id="vsort"></div></div>
 <div class="vk" id="vidk"></div><canvas id="vidchart"></canvas><div class="vtip" id="vtip"></div>
 <div class="ins" id="vins"></div>
 <div class="ps" id="vidlist"></div></div>
<div class="card" id="dcard" style="display:none"><div class="vhead"><div><h2>Benchmarks</h2><div class="cap">How this channel compares with channels of the same size in its category and game. This site's own calculations from YouTube's public counts (medians of the last 30 posts aged 3 to 90 days), not YouTube figures.</div></div></div>
 <div class="vseg" id="dfmt" style="padding:10px 16px 0"></div><div class="vk" id="dk"></div><div id="dpeer" class="dpeer"></div></div>
<div class="card" id="ycard" style="display:none"><h2>This year, month by month</h2><div class="cap" id="ycap">Posts published each month, with the views, likes and comments those posts have now.</div><div id="ytab" class="ytab"></div></div>
<div class="card" id="bvcard" style="display:none"><h2>Best recent videos</h2><div class="cap">Last 90 days, by performance index: the video's views divided by this channel's typical views. 2.0x = twice its usual.</div><div class="ps" id="bv"></div></div>
<div class="card" id="tccard" style="display:none"><h2>Top comments</h2><div class="cap">YouTube's top comments on this channel's videos from the past week, most liked first. Kept for 30 days.</div><div id="tc"></div></div>
<div id="smodal" style="position:fixed;inset:0;z-index:60;background:rgba(3,2,12,.85);display:none;align-items:center;justify-content:center;padding:16px"><div style="background:var(--bg2);border:1px solid var(--line);padding:14px;max-width:440px;width:100%;max-height:94vh;overflow:auto">
 <img id="simg" alt="Share card" style="width:100%;display:block;border:1px solid var(--line);margin-bottom:10px"><div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="sgo">SHARE</button><button class="btn" id="sdl">DOWNLOAD</button><button class="btn" id="sx" style="background:none;color:var(--muted);border:1px solid var(--line)">CLOSE</button></div></div></div>
<div class="card" id="bcard" style="display:none"><div class="vhead"><div><h2>Channel badge</h2><div class="cap">This channel's rankings as an image to post or put in a media kit. Pick which rank to show.</div></div></div>
 <div class="bopts" id="bopts"></div><div class="bprev"><img id="bimg" alt="Badge preview"></div>
 <div class="bcode"><div class="brow"><button class="btn" id="bpng">DOWNLOAD PNG</button></div></div></div>
<div class="card" id="vcard" style="display:none"><h2>Channel views per day</h2><div class="cap">The channel's public counters on YouTube (total views of all its videos, live and uploaded; subscribers), recorded once a day by this site. Views gained = how much the total grew between two days.</div><div id="views"></div></div>
<div class="card" id="lcard"><h2>Live stats on this site</h2><div class="cap">Recorded by this site every 2 seconds while the channel is live.</div><div id="stats"></div></div>
<div class="card" id="mcard" style="display:none"><h2>Moments</h2><div class="cap">Sudden jumps in viewers on this channel, newest first. Opens at the moment.</div><div class="ps" id="moms"></div></div>
<div class="card"><h2>Streams, last 30 days</h2><div class="cap" id="pcap">From the platform's own list of past streams.</div><div class="pshare" id="pshare"></div><div id="pastlive"></div><div id="past"><div class="empty">Loading...</div></div></div>
</div>
<script>
const SID=__SID__,REGION=__REGION__,RP=REGION==='in'?'/india':'/global';
const NAMES={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'},COL={youtube:'#ff4d5e',kick:'#53fc18',twitch:'#a970ff',tiktok:'#ff2a6d'};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>{n=+n||0;return n>=1e9?(n/1e9).toFixed(2)+'B':n>=1e7?(n/1e6).toFixed(1)+'M':n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e4?(n/1e3).toFixed(1)+'K':Math.round(n).toLocaleString('en-IN')};
const full=n=>Math.round(+n||0).toLocaleString(location.pathname.startsWith('/india')?'en-IN':'en-US');   // worldwide pages: 7,079,086; India: 70,79,086
const ist=(ts,o)=>new Date(ts*1000).toLocaleString('en-IN',Object.assign({timeZone:'Asia/Kolkata'},o));
const CZ=location.pathname.startsWith('/india')?{tz:'Asia/Kolkata',lb:'IST',loc:'en-IN'}:{tz:'America/Chicago',lb:'CT',loc:'en-US'};   // share cards: Central Time on worldwide pages, IST on India
const ctm=(ts,o)=>new Date(ts*1000).toLocaleString(CZ.loc,Object.assign({timeZone:CZ.tz},o));
const ago=ts=>{const s=Date.now()/1000-ts;return s<120?'just now':s<3600?Math.round(s/60)+' min ago':s<86400?Math.round(s/3600)+' h ago':Math.round(s/86400)+' d ago'};
const ini=s=>esc(String(s||'?').replace(/[^A-Za-z0-9]/g,'').slice(0,2).toUpperCase()||'?');
function imgErr(i){if(!i.dataset.r&&i.dataset.sid){i.dataset.r=1;i.src='/api/logo?sid='+encodeURIComponent(i.dataset.sid)}else{const s=document.createElement('span');s.className='ph';s.textContent=i.dataset.ini||'';i.replaceWith(s)}}
const av=x=>x.logo||x.sid?`<img src="${esc(x.logo||('/api/logo?sid='+encodeURIComponent(x.sid)))}" alt="" referrerpolicy="no-referrer" data-sid="${esc(x.logo?x.sid||'':'')}" data-ini="${ini(x.name)}" onerror="imgErr(this)">`:`<span class="ph">${ini(x.name)}</span>`;
const liveMap=()=>({});let OPEN=null;function render(){}
__PANEL_JS__
let VR=30,VRANGE='30d',VKIND='all',VMET='views',VSORT=SID.startsWith('yt:')?'top':'new',VID=null,CDATA=null;
if(window.LGE_AUTH&&LGE_AUTH.on&&!LGE_AUTH.in){VR=7;VRANGE='7d'}   // visitors: the last 7 days (sign in for more)
const RANGES=[['7d','7D'],['30d','30D'],['90d','90D'],['6m','6M'],['ytd','YTD'],['1y','1Y'],['all','ALL TIME']];
const KINDC={uploads:'#a58bff',shorts:'#4cc9f0',live:'#ff4d5e'},kindOf=v=>v.live?'live':v.short?'shorts':'uploads',KINDN={uploads:'Videos',shorts:'Shorts',live:'Live'};
const engOf=v=>v.likes!=null&&v.views?100*((v.likes||0)+(v.comments||0))/v.views:null;
const MET={views:['Views',v=>v.views||0,fmt],likes:['Likes',v=>v.likes||0,fmt],comments:['Comments',v=>v.comments||0,fmt],eng:['Engagement',v=>engOf(v)||0,v=>v.toFixed(1)+'%']};
const RNAME={'7d':'last 7 days','30d':'last 30 days','90d':'last 90 days','1w':'last week','1m':'last month','3m':'last 3 months','6m':'last 6 months','ytd':'this year','1y':'last 12 months','all':'all time'};
function renderLife(){const c=CDATA,j=VID;if(!c||!j)return;const S=c.stats||{},V=c.views||{},G=(V.gains||[]).filter(g=>g.views!=null),sum=n=>G.filter(g=>g.day>=new Date(Date.now()-n*864e5).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'})).reduce((a,g)=>a+g.views,0);
 if(c.platform!=='youtube'){const sn=V.snapshots||[],f=(sn[sn.length-1]||{}).subs,fg=n=>G.filter(g=>g.subs!=null&&g.day>=new Date(Date.now()-n*864e5).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'})).reduce((a,g)=>a+g.subs,0),P=c.periods||{};
  document.getElementById('lifek').innerHTML=`<div><b>${f!=null?fmt(f):'-'}</b>followers</div><div><b class="up">${G.length?(fg(30)>=0?'+':'')+fmt(fg(30)):'-'}</b>followers, 30 days</div>${P.all||!P['7d']?`<div><b>${P.all&&P.all.peak?fmt(P.all.peak):'-'}</b>peak live viewers (this site)</div><div><b>${P['30d']?fmt(P['30d'].hw)+'h':'-'}</b>hours watched, 30 days</div>`:`<div><b>${fmt(P['7d'].peak)}</b>peak live viewers, 7 days</div><div><b>${fmt(P['7d'].hw)+'h'}</b>hours watched, 7 days</div>`}<div><b>${full(j.count)}</b>broadcasts listed</div>`;return}
 document.getElementById('lifek').innerHTML=`<div><b>${S.views!=null?fmt(S.views):'-'}</b>lifetime views</div><div><b>${S.subs!=null?fmt(S.subs):'hidden'}</b>subscribers</div><div><b>${S.videos!=null?full(S.videos):'-'}</b>videos, lifetime</div>${G.length?`<div><b class="up">+${fmt(sum(30))}</b>channel views, ${G.length>=30?'30 days':'since '+dshortD(V.first)}</div><div><b class="up">+${fmt((G[G.length-1]||{}).views||0)}</b>channel views, last day</div>`:RVo(V)}`}
function RVo(V){const R=V.recent||{};if(R.views===0)return `<div><b>-</b>channel views: YouTube hasn't refreshed this channel's total yet today</div>`;if(R.views==null)return `<div><b>...</b>channel views per day: first readings taken, the next one within the hour</div>`;
 const h=R.hours>=1?Math.round(R.hours)+' hours':Math.round(R.hours*60)+' min';
 return `<div><b class="up">+${fmt(R.views)}</b>channel views, last ${h}</div>${R.hours>=3?`<div><b class="up">~+${fmt(R.views*24/R.hours)}</b>per day at this pace (estimate)</div>`:''}`}
const YT=SID.startsWith('yt:'),VURL=v=>v.url||'https://www.youtube.com/watch?v='+v.vid,VP=x=>{const i=x.vid||x.id;return /^[A-Za-z0-9_-]{11}$/.test(i||'')?RP+'/v/'+i:x.url};
async function videos(){try{const j=await (await fetch(`/api/videos?sid=${encodeURIComponent(SID)}&range=${VRANGE}&kind=${VKIND}`)).json();VID=j;
 const box=document.getElementById('vidcard');if(!j.oldest){if(j.loading&&(window._vp=(window._vp||0)+1)<40){box.style.display='';box.classList.add('ld');document.getElementById('vidcap').innerHTML='<div class="shim"></div><div class="shim" style="width:70%"></div><div class="shim" style="width:85%;height:60px"></div>';setTimeout(videos,4000)}else box.style.display='none';return}box.style.display='';box.classList.remove('ld');renderLife();
 if(!YT){document.getElementById('vidcap').textContent=`Past broadcasts, highlights and uploads as ${NAMES[CDATA?CDATA.platform:'twitch']||''} lists them, with their total views (replays included). ${SID.startsWith('twitch')?'Twitch keeps past broadcasts for 7 to 60 days, so older streams only show if saved as highlights.':"Read from kick.com's public data (unofficial)."} Likes and comments aren't published.`}else
 document.getElementById('vidcap').textContent=`Lifetime numbers are the channel's own counters. Below: every video, Short and live stream posted in the range, with its totals so far (YouTube, refreshed every 6 hours). Premieres count as videos.`+(j.exact?'':' Dates are approximate ("3 weeks ago") and likes and comments need a YouTube API key on the server.');
 const sg=(id,opts,cur,on)=>{const e=document.getElementById(id);e.innerHTML=opts.map(([v,l])=>`<button data-v="${v}" class="${v===cur?'on':''}">${l}</button>`).join('');e.onclick=ev=>{const b=ev.target.closest('button');if(b)on(b.dataset.v)}};
 sg('vrange',RANGES,VRANGE,v=>{VRANGE=v;videos()});
 sg('vkind',YT?[['all','ALL'],['uploads','VIDEOS'],['shorts','SHORTS'],['live','LIVE']]:[['all','ALL'],['live','PAST BROADCASTS'],['uploads','HIGHLIGHTS & UPLOADS']],VKIND,v=>{VKIND=v;videos()});
 sg('vsort',[['top','TOP'],['new','NEWEST'],['old','OLDEST']],VSORT,v=>{VSORT=v;topList()});
 if(YT)sg('vmetric',[['views','VIEWS'],['likes','LIKES'],['comments','COMMENTS'],['eng','ENGAGEMENT']],VMET,v=>{VMET=v;drawVids();topList()});else{VMET='views';document.getElementById('vmetric').style.display='none'}
 document.getElementById('vidk').innerHTML=`<div><b>${full(j.count)}</b>posted, ${RNAME[VRANGE]} · ${j.per_week}/week</div><div><b class="up">${fmt(j.views)}</b>views on them</div><div><b>${fmt(j.avg)}</b>average per post</div><div><b>${fmt(j.median)}</b>median per post</div><div><b>${j.engagement!=null?j.engagement+'%':'-'}</b>engagement${j.likes!=null?` · ${fmt(j.likes)} likes · ${fmt(j.comments)} comments`:''}</div>`;
 document.getElementById('vidk').insertAdjacentHTML('beforeend',`<div style="grid-column:1/-1;background:none;padding:0 2px">${j.bucket&&j.bucket!=='post'?`Chart: average per post, by ${j.bucket}; purple bars = posts that ${j.bucket}.`:'Chart: one point per post.'}${j.loading?' <span style="color:var(--lime)">Pulling the full history from '+(YT?'YouTube':NAMES[CDATA?CDATA.platform:'twitch'])+'... updates by itself.</span>':''}</div>`);
 {const LD=j.live_days||[];if(YT&&LD.length&&(VKIND==='live'||VKIND==='all')&&j.lives){const b=LD.reduce((a,d)=>d.peak>a.peak?d:a,LD[0]),dl=d=>new Date(d+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'});
  document.getElementById('vidk').insertAdjacentHTML('beforeend',`<div><b class="up">${full(b.peak)}</b>peak live viewers, all streams at once (${dl(b.day)})</div><div><b>${fmt(LD.reduce((a,d)=>a+d.hw,0))}h</b>hours watched live, ${RNAME[VRANGE]}</div>`+
  `<div style="grid-column:1/-1;background:none;padding:0 2px">Live days: ${LD.slice(0,10).map(d=>`${dl(d.day)} <span style="color:var(--ink);font-weight:600">${full(d.peak)}</span> peak, ${fmt(d.hw)}h watched`).join(' · ')}</div>`)}}
 drawVids();insights();topList();
 clearTimeout(window._vpoll);if(j.loading)window._vpoll=setTimeout(videos,6000)}catch(e){}}
function topList(){const j=VID;if(!j)return;const m=MET[VMET],med=j.median||1;
 const L=VSORT==='top'?(j.videos||[]).slice().sort((a,b)=>m[1](b)-m[1](a)).slice(0,15):[...(VSORT==='new'?(j.upcoming||[]):[]),...(j.videos||[]).slice().sort((a,b)=>VSORT==='new'?(b.ts||0)-(a.ts||0):(a.ts||0)-(b.ts||0))].slice(0,VSORT==='new'?20:15);
 document.getElementById('vidlist').className='ps vl';
 document.getElementById('vidlist').innerHTML=L.length?`<div class="hdr"><span>POSTED</span><span>${VSORT==='top'?'TOP BY '+m[0].toUpperCase():VSORT==='new'?'NEWEST FIRST':'OLDEST FIRST'}</span><span>VIEWS</span><span>PEAK</span><span>LIKES</span><span>COMMENTS</span><span>ENGAGE</span><span>VS MEDIAN</span></div>${L.map(v=>`<a href="${esc(VURL(v))}" target="_blank" rel="noopener"><span class="d">${v.ts?(v.approx?'~':'')+ist(v.ts,{day:'numeric',month:'short'}):''}</span><span class="t"><span class="lvtag" style="color:${v.upcoming?'#8d8ca3':KINDC[kindOf(v)]}">${v.upcoming?'UPCOMING':KINDN[kindOf(v)].toUpperCase()}</span>${esc(v.title)}${v.peak?`<small class="lvs">Peak ${full(v.peak)} live${v.peak_at?' at '+ist(v.peak_at,{hour:'numeric',minute:'2-digit'}):''} · avg ${fmt(v.avg_ccv)} · ${v.live_hours}h live · ${fmt(v.hw)} hours watched</small>`:''}</span><span class="n">${v.upcoming?'-':fmt(v.views)}</span><span class="n">${v.peak?full(v.peak):'-'}</span><span class="n">${v.likes!=null&&!v.upcoming?fmt(v.likes):'-'}</span><span class="n">${v.comments!=null?fmt(v.comments):'-'}</span><span class="n">${engOf(v)!=null?engOf(v).toFixed(1)+'%':'-'}</span><span class="n ${(v.views||0)>=2*med?'xm':''}">${v.upcoming?'-':((v.views||0)/med).toFixed(1)+'x'}</span></a>`).join('')}`:'<div class="empty">Nothing posted in this range.</div>'}
function insights(){const el=document.getElementById('vins');if(el){el.innerHTML='';el.style.display='none'}return   // hidden for now (owner, 26 Nov): best day / time to post, views by format
 const I=(VID&&VID.insights)||{};if(!I.weekday){el.innerHTML='';return}
 const DAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],wd=I.weekday,mxw=Math.max(1,...DAYS.map(d=>(wd[d]||{}).avg||0)),bestD=DAYS.reduce((a,d)=>((wd[d]||{}).avg||0)>((wd[a]||{}).avg||0)?d:a,'Mon');
 const hs=Object.entries(I.time||{}).sort((a,b)=>b[1].avg-a[1].avg),fm=I.format||{};
 el.innerHTML=`<div><h4>Best day to post</h4><div class="wk">${DAYS.map(d=>`<span class="${d===bestD?'best':''}" title="${(wd[d]||{}).n||0} posts"><i style="height:${Math.max(3,58*(((wd[d]||{}).avg||0)/mxw))}px"></i>${d[0]}${d[1]}</span>`).join('')}</div><div style="margin-top:6px">${bestD}: <b style="color:var(--ink)">${fmt((wd[bestD]||{}).avg)}</b> average views (IST)</div></div>
  <div><h4>Best time to post (IST)</h4>${hs.slice(0,4).map(([k,o],i)=>`<div class="fr"><span${i?'':' style="color:var(--lime)"'}>${k} · ${o.n}</span><b>${fmt(o.avg)}</b></div>`).join('')}</div>
  <div><h4>Average views by format</h4>${['uploads','shorts','live'].filter(k=>fm[k]).map(k=>`<div class="fr"><span style="color:${KINDC[k]}">${KINDN[k]} (${fm[k].n})</span><b>${fmt(fm[k].avg)}</b></div>`).join('')}</div>`}
const dlab=(t,span)=>new Date(t*1000).toLocaleDateString('en-IN',span>300*86400?{month:'short',year:'2-digit'}:{day:'numeric',month:'short'});
function drawVids(){const cv=document.getElementById('vidchart'),j=VID;if(!cv||!j)return;const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;cv.width=W*dpr;cv.height=H*dpr;const x=cv.getContext('2d');x.scale(dpr,dpr);
 const m=MET[VMET],B=j.bucket&&j.bucket!=='post',PH=W<520,t0=j.since,t1=Date.now()/1000,span=t1-t0,pt=14,pb=PH?20:24,pr=PH?44:54;
 // per post, or per week/month: average per post in that bucket
 const pv=B?{views:z=>z.avg,likes:z=>z.likes/z.posts,comments:z=>z.comments/z.posts,eng:z=>z.eng||0}[VMET]:m[1];
 const L=B?(j.series||[]):(j.videos||[]).filter(v=>v.ts).slice().sort((a,b)=>a.ts-b.ts);
 const vals=L.map(pv),mx=Math.max(1e-9,...vals)*1.15,X=t=>(W-pr)*(t-t0)/(t1-t0||1),Y=v=>pt+(H-pt-pb)*(1-v/mx);
 x.font=`${PH?10:11}px "Barlow Condensed",sans-serif`;x.strokeStyle='#262636';x.fillStyle='#8d8ca3';x.lineWidth=1;
 for(let i=0;i<=3;i++){const y=pt+(H-pt-pb)*i/3;x.beginPath();x.moveTo(0,y);x.lineTo(W-pr,y);x.stroke();x.fillText(m[2](mx*(1-i/3)),W-pr+4,y+4)}
 const nt=PH?3:6;for(let i=0;i<=nt;i++){const t=t0+span*i/nt;x.textAlign=i===0?'left':i===nt?'right':'center';x.fillText(dlab(t,span),X(t),H-5)}x.textAlign='left';
 if(!L.length){x.fillText('Nothing posted in this range.',10,H/2);cv._pts=[];return}
 if(B){const mp=Math.max(1,...L.map(z=>z.posts)),bw=Math.max(1.5,(W-pr)/L.length*.6);x.fillStyle='rgba(165,139,255,.18)';L.forEach(z=>{const h=(H-pt-pb)*.22*z.posts/mp;x.fillRect(X(z.ts)-bw/2,H-pb-h,bw,h)})}
 const P=L.map(v=>[X(v.ts),Y(pv(v)),v]);
 const path=()=>{x.beginPath();x.moveTo(P[0][0],P[0][1]);for(let i=1;i<P.length;i++){const a=P[i-1],b=P[i],cx=(a[0]+b[0])/2;x.bezierCurveTo(cx,a[1],cx,b[1],b[0],b[1])}};
 const g=x.createLinearGradient(0,pt,0,H-pb);g.addColorStop(0,'rgba(182,242,58,.28)');g.addColorStop(1,'rgba(182,242,58,0)');
 path();x.lineTo(P[P.length-1][0],H-pb);x.lineTo(P[0][0],H-pb);x.closePath();x.fillStyle=g;x.fill();
 path();x.strokeStyle='#b6f23a';x.lineWidth=PH?1.8:2.2;x.stroke();
 const sv=vals.slice().sort((a,b)=>a-b),md=sv[Math.floor(sv.length/2)];x.setLineDash([4,4]);x.strokeStyle='rgba(165,139,255,.6)';x.beginPath();x.moveTo(0,Y(md));x.lineTo(W-pr,Y(md));x.stroke();x.setLineDash([]);
 x.fillStyle='#a58bff';x.fillText('median '+m[2](md),4,Y(md)-4);
 const bi=vals.indexOf(Math.max(...vals)),dots=P.length<=(PH?40:70);
 P.forEach((p,i)=>{if(!dots&&i!==bi)return;x.beginPath();x.arc(p[0],p[1],i===bi?5:3,0,7);x.fillStyle=i===bi?'#b6f23a':B?'#a58bff':KINDC[kindOf(p[2])];x.fill();x.strokeStyle='#0b0b12';x.lineWidth=1.5;x.stroke()});
 const b=P[bi],right=b[0]>W-pr-110;x.font='700 12px "Barlow Condensed",sans-serif';x.fillStyle='#b6f23a';x.textAlign=right?'right':'left';x.fillText('BEST '+m[2](vals[bi]),b[0]+(right?-8:8),Math.max(12,b[1]-8));x.textAlign='left';
 cv._pts=P;const tip=document.getElementById('vtip');
 const near=e=>{const r=cv.getBoundingClientRect(),mx_=e.clientX-r.left;let best=null,d=1e9;for(const p of cv._pts){const dd=Math.abs(p[0]-mx_);if(dd<d){d=dd;best=p}}return d<30?best:null};
 const show=(e,p)=>{if(!p){tip.style.display='none';return}const v=p[2];
  tip.innerHTML=B?`${j.bucket==='month'?'Month of':'Week of'} ${new Date(v.ts*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'})}<br><b>${v.posts}</b> posts · <b>${fmt(v.views)}</b> views · ${fmt(v.avg)} per post${v.eng!=null?' · '+v.eng+'%':''}`
   :`<span class="lvtag" style="color:${KINDC[kindOf(v)]}">${KINDN[kindOf(v)].toUpperCase()}</span>${esc(v.title)}<br><b>${fmt(v.views)}</b> views${v.likes!=null?' · '+fmt(v.likes)+' likes · '+fmt(v.comments)+' comments':''}${engOf(v)!=null?' · '+engOf(v).toFixed(1)+'%':''}<br>${v.approx?'~':''}${ist(v.ts,{day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'})} IST`;
  tip.style.display='block';tip.style.left=Math.min(e.clientX+12,innerWidth-290)+'px';tip.style.top=(e.clientY+12)+'px'};
 cv.onmousemove=e=>show(e,near(e));cv.onmouseleave=()=>{tip.style.display='none'};
 cv.onclick=e=>{const p=near(e);if(!p)return;if(B||matchMedia('(hover:none)').matches&&tip.style.display!=='block'){show(e,p);return}window.open(VURL(p[2]),'_blank','noopener')}}
window.addEventListener('resize',()=>{drawVids();if(CDATA)viewsCard(CDATA)});
// ---- share studio (/sk.js): ranks as achievement cards, the channel's numbers, a live day (owner, 29 Nov)
const SKLOC=location.pathname.startsWith('/india')?'en-IN':'en-US',sdl=d=>new Date(d+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'});
async function chStudio(){const c=CDATA;if(!c||!window.SK)return;const P=c.periods||{},pk=['7d','30d','today','all'].map(k=>[k,P[k]]).find(z=>z[1]&&(z[1].peak||z[1].hw));
 const PER={'30d':'last 30 days','7d':'last 7 days','today':'today','all':'all time'},per=pk?PER[pk[0]]:'',p=pk?pk[1]:{};
 let B=[];try{B=await (await fetch('/api/badges?sid='+encodeURIComponent(SID))).json()}catch(e){}
 const plat=NAMES[c.platform]||'',yt_=c.platform==='youtube',st=c.stats||{},g7=st.gain_7d||{},g30=st.gain_30d||{},fol=(c.profile||{}).followers,days=(c.days||[]).slice().sort((a,b)=>a.day<b.day?-1:1).slice(-14);
 const one=(id,name,line,value,metric,f)=>({id,name,design:'badge',data:{badge:{line,name:c.name,scope:[plat,c.game].filter(Boolean).join(' · '),value,f,metric,avatar:c.logo,plat:c.platform}}});
 const plus=v=>'+'+full(v);
 // one number per card, the channel's face and name on each
 const cards=[p.peak?one('peak','Peak viewers','Peak live viewers',p.peak,'watching at once · '+per):null,
  yt_&&g7.views>0?one('views7','Views gained, 7 days','Views gained',plus(g7.views),'channel views · last 7 days'):null,
  yt_&&g30.views>0?one('views30','Views gained, 30 days','Views gained',plus(g30.views),'channel views · last 30 days'):null,
  yt_&&g7.subs>0?one('subs7','Subscribers gained','Subscribers gained',plus(g7.subs),'last 7 days'):null,
  p.hw?one('hw','Hours watched','Hours watched',p.hw,'hours watched live · '+per,'full'):null,
  p.avg?one('avg','Average viewers','Average viewers',p.avg,'live viewers on average · '+per):null,
  yt_&&st.subs?one('subs','Subscribers','Subscribers',st.subs,'on YouTube','short'):!yt_&&fol?one('fol','Followers','Followers',fol,'on '+plat,'short'):null].filter(Boolean);
 const rk=B.filter(o=>o.by&&o.rank<=100).slice(0,4).map((o,i)=>({id:'rank'+i,name:'#'+o.rank+' '+o.title,design:'badge',data:{badge:{rank:o.rank,line:'Ranked',name:c.name,scope:o.title+(o.by?' · '+o.by:''),avatar:c.logo,plat:c.platform}}}));
 const V=rk.concat(cards),first=V[0];
 // All in one (owner, 29 Nov): every rank and number of the channel to pick from; the best two ranks and the main
 // numbers are picked to start with
 const RL=o=>(o.live?(o.s==='country'?'India':'Worldwide'):o.title)+' · '+String(o.by||'').replace(/^by /,'').replace('average live viewers','avg viewers').replace('peak live viewers','peak viewers').replace('hours watched live','hours watched');
 const mix=B.filter(o=>o.by&&o.rank<=100).slice(0,6).map((o,i)=>({label:RL(o),rank:o.rank,on:i<2}))
  .concat(cards.map(cd=>{const b=cd.data.badge;return {label:cd.name+(['peak','hw','avg'].includes(cd.id)&&per?', '+per.replace('last ',''):''),value:b.value,f:b.f,on:['peak','avg','hw','fol','subs'].includes(cd.id)}}));
 const data={kicker:plat+' channel',date:per,title:c.name,sub:[c.game,c.country].filter(Boolean).join(' · '),avatar:c.logo,mix,plat:c.platform,sid:SID,loc:SKLOC,tz:CZ,path:location.pathname,
  hero:p.peak?{value:p.peak,label:'Peak viewers',note:per}:null,
  stats:[p.hw?{label:'Hours watched',value:p.hw,f:'short'}:null,p.avg?{label:'Average viewers',value:p.avg,f:'short'}:null,yt_&&g7.views>0?{label:'Views gained, 7 days',value:g7.views,f:'short'}:null,p.hours?{label:'Hours live',value:Math.round(p.hours)}:null].filter(Boolean),
  days:days.filter(z=>z.peak).map(z=>({label:sdl(z.day),value:z.peak})),series:(c.recent||[]).length>4?c.recent:[],badge:first?first.data.badge:null};
 SK.open({data,sid:SID,designs:['mix','badge','peak','tiles','curve'],variants:V.slice(1),file:c.name,title:c.name,
  text:B[0]?`#${B[0].rank} ${B[0].title} ${B[0].by} on ${location.host}: ${c.name}. ${location.href} @letsgrowesports`:`${c.name} on letsgrowesports. ${location.href} @letsgrowesports`})}
document.getElementById('chshare').onclick=chStudio;
// ---- share card: the channel's performance as an image
function loadImg(u){return new Promise(r=>{if(!u)return r(null);const i=new Image();i.crossOrigin='anonymous';i.onload=()=>r(i);i.onerror=()=>r(null);i.src=/^https:/.test(u)&&!u.startsWith(location.origin)?'/imgp?u='+encodeURIComponent(u):u})}
async function shareCard(withLogo){const c=CDATA,j=VID,S=(c&&c.stats)||{};const cv=document.createElement('canvas');cv.width=2160;cv.height=2700;const x=cv.getContext('2d');x.scale(2,2);
 x.fillStyle='#0b0b12';x.fillRect(0,0,1080,1350);const g=x.createRadialGradient(860,-60,10,860,-60,720);g.addColorStop(0,'rgba(124,92,255,.24)');g.addColorStop(1,'rgba(124,92,255,0)');x.fillStyle=g;x.fillRect(0,0,1080,1350);
 x.fillStyle='#b6f23a';x.font='700 30px "Barlow Condensed",sans-serif';
 const im=withLogo?await loadImg(c.logo):null;let tx=72;if(im){x.save();x.beginPath();x.arc(132,190,60,0,7);x.clip();x.drawImage(im,72,130,120,120);x.restore();tx=220}
 x.fillStyle='#fff';x.font='700 64px "Barlow Condensed",sans-serif';let n=c.name.toUpperCase();while(x.measureText(n).width>1008-tx&&n.length>3)n=n.slice(0,-2);x.fillText(n,tx,195);
 x.fillStyle='#8d8ca3';x.font='28px "Barlow Condensed",sans-serif';x.fillText(`YOUTUBE · ${RNAME[VRANGE].toUpperCase()}${VKIND!=='all'?' · '+KINDN[VKIND].toUpperCase():''}`,tx,240);x.textAlign='right';x.fillStyle='#a9a8be';x.font='600 22px "Barlow Condensed",sans-serif';x.fillText('by letsgrowesports',1008,240);x.textAlign='left';
 const T=[['LIFETIME VIEWS',S.views!=null?fmt(S.views):'-'],['SUBSCRIBERS',S.subs!=null?fmt(S.subs):'-'],['POSTED',full(j.count)],['VIEWS ON THEM',fmt(j.views)],['AVG PER POST',fmt(j.avg)],['ENGAGEMENT',j.engagement!=null?j.engagement+'%':'-']];
 T.forEach(([l,v],i)=>{const X0=72+(i%3)*316,Y0=290+Math.floor(i/3)*170;x.fillStyle='#13131c';x.fillRect(X0,Y0,300,150);x.fillStyle='#ff4d5e';x.font='22px "Barlow Condensed",sans-serif';x.fillText(l,X0+22,Y0+38);x.fillStyle='#fff';x.font='700 64px "Barlow Condensed",sans-serif';x.fillText(v,X0+22,Y0+112)});
 x.fillStyle='#ff4d5e';x.font='24px "Barlow Condensed",sans-serif';x.fillText(MET[VMET][0].toUpperCase()+' PER POST',72,670);
 const L=(j.videos||[]).filter(v=>v.ts).slice().sort((a,b)=>a.ts-b.ts),m=MET[VMET],vals=L.map(m[1]),mx=Math.max(1e-9,...vals)*1.12,t0=j.since,t1=Date.now()/1000,CX=72,CY=690,CW=936,CH_=330;
 const PX=t=>CX+CW*(t-t0)/(t1-t0),PY=v=>CY+CH_*(1-v/mx);
 x.strokeStyle='#262636';x.lineWidth=1;for(let i=0;i<=3;i++){const y=CY+CH_*i/3;x.beginPath();x.moveTo(CX,y);x.lineTo(CX+CW,y);x.stroke()}
 if(L.length){const P=L.map(v=>[PX(v.ts),PY(m[1](v))]);const path=()=>{x.beginPath();x.moveTo(P[0][0],P[0][1]);for(let i=1;i<P.length;i++){const a=P[i-1],b=P[i],cx=(a[0]+b[0])/2;x.bezierCurveTo(cx,a[1],cx,b[1],b[0],b[1])}};
  const gg=x.createLinearGradient(0,CY,0,CY+CH_);gg.addColorStop(0,'rgba(182,242,58,.35)');gg.addColorStop(1,'rgba(182,242,58,0)');path();x.lineTo(P[P.length-1][0],CY+CH_);x.lineTo(P[0][0],CY+CH_);x.closePath();x.fillStyle=gg;x.fill();
  path();x.strokeStyle='#b6f23a';x.lineWidth=4;x.stroke()}
 const best=L.reduce((a,v)=>(v.views||0)>((a&&a.views)||0)?v:a,null);
 if(best){x.fillStyle='#13131c';x.fillRect(72,1060,936,150);x.fillStyle='#ff4d5e';x.font='22px "Barlow Condensed",sans-serif';x.fillText('TOP POST',96,1098);
  x.fillStyle='#fff';x.font='600 32px "Barlow",sans-serif';let t=best.title;while(x.measureText(t).width>660&&t.length>3)t=t.slice(0,-2);if(t!==best.title)t+='…';x.fillText(t,96,1145);
  x.fillStyle='#b6f23a';x.font='700 56px "Barlow Condensed",sans-serif';x.textAlign='right';x.fillText(fmt(best.views),984,1160);x.font='22px "Barlow Condensed",sans-serif';x.fillStyle='#8d8ca3';x.fillText('VIEWS',984,1190);x.textAlign='left'}
 x.fillStyle='#8d8ca3';x.font='26px "Barlow Condensed",sans-serif';x.fillText(((location.hostname.endsWith('letsgrowesports.com')?location.host:'live.letsgrowesports.com')+location.pathname),72,1290);x.textAlign='right';x.fillText(new Date().toLocaleDateString(CZ.loc,{timeZone:CZ.tz,day:'numeric',month:'short',year:'numeric'}),1008,1290);x.textAlign='left';
 return new Promise(r=>{try{cv.toBlob(r,'image/png')}catch(e){r(null)}})}
let SBLOB=null;
// a live day as a share card, in the tournament (BMSD) style: peak with every stream at once, the viewer line, totals, each stream
const cleanT=t=>String(t||'').replace(/^\s*\[[^\]]*\]\s*/,'').replace(/\s*#\S+/g,'').replace(/[|\s]+$/,'').trim();
const tagOf=t=>{const m=String(t||'').match(/^\s*\[([^\]]+)\]/);return m?m[1].toUpperCase():''};
async function dayCard(d,withLogo){const c=CDATA||{},W=1080,H=1350,cv=document.createElement('canvas');cv.width=W*2;cv.height=H*2;const x=cv.getContext('2d');x.scale(2,2);
 // same layout as the tournament cards (CEGC / BMSD)
 const g=x.createRadialGradient(W*.8,0,40,W*.8,0,1200);g.addColorStop(0,'#1f1a3d');g.addColorStop(1,'#0b0b12');x.fillStyle=g;x.fillRect(0,0,W,H);
 x.fillStyle='rgba(255,255,255,.02)';for(let yy=0;yy<H;yy+=4)x.fillRect(0,yy,W,1);
 x.strokeStyle='#b6f23a';x.lineWidth=5;x.beginPath();x.moveTo(40,80);x.lineTo(40,40);x.lineTo(80,40);x.stroke();
 const T=(t,X,Y,font,col,al,mw)=>{x.font=font;if(mw){const w=x.measureText(t).width;if(w>mw){const m=font.match(/(\d+)px/);x.font=font.replace(/\d+px/,Math.max(10,Math.floor(+m[1]*mw/w))+'px')}}x.fillStyle=col;x.textAlign=al||'left';x.textBaseline='top';x.fillText(t,X,Y)};
 const M=s=>`${s}px "Barlow Condensed",sans-serif`,B=s=>`700 ${s}px "Barlow",sans-serif`;
 const S=d.streams||[],full_t=cleanT((S[0]||{}).title),parts=full_t.split('|').map(z=>z.trim()).filter(Boolean),dp=parts.find(z=>/\bday\s*\d+/i.test(z));
 const EV=d.event&&d.event.peak?d.event:null;
 const name=((EV?EV.name:parts.length?parts[0]:(c.name||''))+(dp&&dp!==parts[0]?' '+dp:'')).toUpperCase();
 const PEAK=EV?EV.peak:d.peak,PAT=EV?EV.peak_at:d.peak_at;
 const dt=new Date(d.day+'T12:00:00'),dlab=dt.toLocaleDateString('en-GB',{weekday:'short',day:'2-digit',month:'short'}).replace(',','').toUpperCase();
 const SITE=(location.hostname.endsWith('letsgrowesports.com')?location.host:'live.letsgrowesports.com').replace(/^www\./,'')+RP;
 T(`${name} // ${dlab}`,80,100,B(50),'#eeeef5','left',W-160);T('by letsgrowesports',80,164,M(24),'#a9a8be');
 x.font=M(24);const wmw=0;
 T('// PEAK CONCURRENT VIEWERS',80,205,M(30),'#ff4d5e','left',W-160-wmw-30);
 x.shadowColor='rgba(182,242,58,.35)';x.shadowBlur=30;T(full(PEAK),72,245,B(170),'#ffffff');x.shadowBlur=0;
 const im=withLogo&&c.logo?await loadImg(c.logo):null;
 if(im){const r=64,cx=W-80-r,cy=330;x.save();x.beginPath();x.arc(cx,cy,r,0,7);x.clip();x.drawImage(im,cx-r,cy-r,2*r,2*r);x.restore();x.beginPath();x.arc(cx,cy,r,0,7);x.lineWidth=4;x.strokeStyle='#b6f23a';x.stroke()}
 const P=(EV?EV.series:(d.series||[])).map(p=>[p[0],p[1]]).filter(p=>p[1]>0),avg=P.length?Math.round(P.reduce((a,p)=>a+p[1],0)/P.length):0;
 const box=(X,Y,w,h,lab,val,sub,col)=>{x.fillStyle='rgba(26,26,38,.9)';x.fillRect(X,Y,w,h);x.strokeStyle='#262636';x.lineWidth=2;x.strokeRect(X,Y,w,h);
  T(lab,X+22,Y+20,M(24),'#ff4d5e','left',w-44);T(val,X+22,Y+54,B(56),col,'left',w-44);if(sub)T(sub,X+22,Y+h-44,M(22),'#8d8ca3','left',w-44)};
 const bw=(W-160-40)/3;
 box(80,490,bw,170,'AVERAGE',avg?fmt(avg):'-','while live','#b6f23a');
 if(EV){box(80+bw+20,490,bw,170,'OFFICIAL AT PEAK',EV.official!=null?fmt(EV.official):'-','official streams','#ff8a3d');
  box(80+2*(bw+20),490,bw,170,'WATCH PARTIES',EV.watch!=null?fmt(EV.watch):'-','at peak','#4cc9f0')}
 else{box(80+bw+20,490,bw,170,'TOTAL VIEWS',d.views?fmt(d.views):'-',S.length>1?`all ${S.length} streams`:'the stream','#ff8a3d');
  box(80+2*(bw+20),490,bw,170,'HOURS WATCHED',d.hw?fmt(d.hw):'-','live','#4cc9f0')}
 // chart: grid, y labels, glowing line, peak marker, end tag
 const X0=60,Y0=730,CW=W-120-130,CH=250;
 if(P.length>1){const t0=P[0][0],t1=P[P.length-1][0],top=Math.max(PEAK||0,...P.map(p=>p[1])),mx=top*1.2,X=t=>X0+CW*(t-t0)/((t1-t0)||1),Y=v=>Y0+CH-CH*v/mx;
  x.strokeStyle='rgba(255,255,255,.06)';x.lineWidth=1;for(let k=0;k<=4;k++){const v=mx*k/4,yy=Y(v);x.beginPath();x.moveTo(X0,yy);x.lineTo(X0+CW,yy);x.stroke();T(k?fmt(v):'0',X0+CW+12,yy-12,M(22),'#8d8ca3')}
  const gr=x.createLinearGradient(0,Y0,0,Y0+CH);gr.addColorStop(0,'rgba(182,242,58,.18)');gr.addColorStop(1,'rgba(182,242,58,0)');
  x.beginPath();x.moveTo(X(t0),Y0+CH);P.forEach(p=>x.lineTo(X(p[0]),Y(p[1])));x.lineTo(X(t1),Y0+CH);x.closePath();x.fillStyle=gr;x.fill();
  x.save();x.shadowColor='rgba(182,242,58,.8)';x.shadowBlur=18;x.beginPath();P.forEach((p,k)=>k?x.lineTo(X(p[0]),Y(p[1])):x.moveTo(X(p[0]),Y(p[1])));x.strokeStyle='#b6f23a';x.lineWidth=5;x.lineJoin='round';x.stroke();x.restore();
  const pk=PAT&&PAT>=t0&&PAT<=t1?[PAT,PEAK]:P.reduce((a,p)=>p[1]>a[1]?p:a,P[0]),px=X(pk[0]),py=Y(Math.min(pk[1],top));
  x.setLineDash([6,6]);x.strokeStyle='rgba(255,77,94,.7)';x.lineWidth=2;x.beginPath();x.moveTo(px,py);x.lineTo(px,Y0+CH);x.stroke();x.setLineDash([]);
  x.beginPath();x.arc(px,py,11,0,7);x.fillStyle='#ff4d5e';x.fill();
  const pl='PEAK '+fmt(pk[1]);x.font=B(28);const plw=x.measureText(pl).width;T(pl,Math.min(Math.max(px-plw/2,X0),X0+CW-plw),py-46,B(28),'#ff4d5e');
  const lv=P[P.length-1][1],ly=Y(lv);x.fillStyle='#b6f23a';x.fillRect(X0+CW+4,ly-20,126,40);T(fmt(lv),X0+CW+14,ly-14,B(28),'#0a0a14');
  for(let k=0;k<5;k++){const t=t0+(t1-t0)*k/4;T(ctm(t,{hour:'2-digit',minute:'2-digit',hour12:true}).toLowerCase(),X(t),Y0+CH+16,M(24),'#8d8ca3',k===0?'left':k===4?'right':'center')}}
 // each stream, ranked by views
 let ly=1035;const WP=EV&&EV.watch_parties&&EV.watch_parties.length?EV.watch_parties:null;
 if(WP){T('// WATCH PARTY LEADERS (PEAK)',80,ly,M(26),'#ff4d5e');ly+=42;WP.slice(0,3).forEach((w,k)=>{T(`${k+1}. ${String(w.channel).toUpperCase()}`.slice(0,30),80,ly,B(34),k?'#eeeef5':'#b6f23a','left',W-420);T(full(w.peak),W-80,ly,B(34),k?'#eeeef5':'#b6f23a','right');ly+=46})}
 else{T('// '+(S.length>1?'STREAMS (VIEWS)':'THE STREAM (VIEWS)'),80,ly,M(26),'#ff4d5e');ly+=42}
 if(!WP)S.slice(0,3).forEach((z,k)=>{const tg=tagOf(z.title)||(k?'STREAM '+(k+1):(c.name||'').toUpperCase());T(`${k+1}. ${tg}`.slice(0,30),80,ly,B(34),k?'#eeeef5':'#b6f23a','left',W-420);
  T(z.views!=null?full(z.views):'-',W-80,ly,B(34),k?'#eeeef5':'#b6f23a','right');ly+=46});
 x.fillStyle='#b6f23a';x.fillRect(0,H-130,W,130);T(('LIVE.LETSGROWESPORTS.COM'+RP).toUpperCase(),80,H-108,B(44),'#0a0a14','left',W-160);
 T(`${ctm(P.length?P[P.length-1][0]:Date.now()/1000,{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',hour12:true}).replace(/\b(am|pm)\b/gi,m=>m.toLowerCase())} ${CZ.lb} // @letsgrowesports`,80,H-52,M(24),'#0a0a14');
 return new Promise(r=>{try{cv.toBlob(r,'image/png')}catch(e){r(null)}})}
async function dayShare(day,btn){if(btn)btn.disabled=true;try{const d=await (await fetch(`/api/streamday?sid=${encodeURIComponent(SID)}&day=${day}`)).json();if(!d||!d.day)return;
 if(window.SK){const c=CDATA||{},S=d.streams||[],EV=d.event&&d.event.peak?d.event:null,P=(EV?EV.series:(d.series||[])).filter(p=>p[1]>0).map(p=>p.slice()),avg=!EV&&d.avg||(P.length?Math.round(P.reduce((a,p)=>a+p[1],0)/P.length):0);
  // the line reaches the peak itself: the scan's reading nearest to it is a little lower than the 2-second counter's
  if(!EV&&P.length&&d.peak_at&&d.peak>Math.max(...P.map(p=>p[1]))){const n=P.reduce((a,p)=>Math.abs(p[0]-d.peak_at)<Math.abs(a[0]-d.peak_at)?p:a,P[0]);if(Math.abs(n[0]-d.peak_at)<900)n[1]=d.peak}
  const hm_=t=>ctm(t,{hour:'numeric',minute:'2-digit'}),one=S.length===1&&S[0].ts&&S[0].secs?S[0]:null,
   span=one?hm_(one.ts)+' to '+hm_(one.ts+one.secs):P.length>1?hm_(P[0][0])+' to '+hm_(P[P.length-1][0]):'';
  const ttl=cleanT((S[0]||{}).title)||c.name||'',WP=EV&&(EV.watch_parties||[]).length?EV.watch_parties:null;
  const data={kicker:EV?'Live day':'Live stream',date:sdl(d.day),title:EV?EV.name:c.name||ttl,sub:(EV?[c.name,NAMES[c.platform]]:[S.length>1?S.length+' streams':ttl!==c.name?ttl:'',NAMES[c.platform],span&&span+' '+CZ.lb]).filter(Boolean).join(' · '),avatar:c.logo,loc:SKLOC,tz:CZ,path:location.pathname,
   hero:{value:EV?EV.peak:d.peak,label:'Peak viewers',note:S.length>1?'all '+S.length+' streams at once':'watching at once',at:(EV?EV.peak_at:d.peak_at)?'at '+ctm(EV?EV.peak_at:d.peak_at,{hour:'numeric',minute:'2-digit'})+' '+CZ.lb:''},
   stats:[{label:'Avg viewers',value:avg,f:'short'},d.hw?{label:'Hours watched',value:d.hw,f:'short'}:null,d.views?{label:'Views',value:d.views,f:'short'}:null,!EV&&d.likes?{label:'Likes',value:d.likes,f:'short'}:null,d.live_mins?{label:'Minutes live',value:d.live_mins}:null].filter(Boolean),
   series:P,items:WP?WP.map(w=>({name:w.channel,value:w.peak})):[],itemsTitle:'Watch party leaders',metric:'peak viewers'};
  SK.open({data,designs:EV?['peak','curve','tiles','board']:['curve','peak','tiles','board'],extra:[{id:'classic',name:'Classic',blob:async()=>await dayCard(d,true)||await dayCard(d,false)}],file:(ttl||'live-day')+'-'+d.day,title:ttl,
   text:`${ttl}: peak ${full(data.hero.value)} watching live${S.length>1?' across '+S.length+' streams':''}. ${location.href} @letsgrowesports`});return}
 try{await document.fonts.ready}catch(e){}SBLOB=await dayCard(d,true)||await dayCard(d,false);if(!SBLOB)return;
 const ttl=cleanT(((d.streams||[])[0]||{}).title)||(CDATA&&CDATA.name)||'';window.SHNAME=(ttl||'live-day').replace(/\W+/g,'-').slice(0,60);
 window.SHTXT=`${ttl}: peak ${full(d.event&&d.event.peak?d.event.peak:d.peak)} watching live${(d.streams||[]).length>1?' across '+d.streams.length+' streams':''}, ${fmt(d.views)} views. ${location.href} @letsgrowesports`;
 document.getElementById('simg').src=URL.createObjectURL(SBLOB);document.getElementById('smodal').style.display='flex'}catch(e){}finally{if(btn)btn.disabled=false}}

document.getElementById('vshare').onclick=async()=>{if(!VID||!CDATA)return;
 if(window.SK){const c=CDATA,j=VID,S=c.stats||{},V=(j.videos||[]).slice().sort((a,b)=>(b.views||0)-(a.views||0));
  SK.open({data:{kicker:'YouTube channel',date:RNAME[VRANGE],title:c.name,sub:VKIND!=='all'?KINDN[VKIND]:'videos, shorts and streams',avatar:c.logo,loc:SKLOC,tz:CZ,path:location.pathname,
   hero:{value:j.views,label:'Views on posts',note:RNAME[VRANGE],f:'short'},
   stats:[S.subs!=null?{label:'Subscribers',value:S.subs,f:'short'}:null,{label:'Posted',value:j.count},{label:'Average per post',value:j.avg,f:'short'},j.engagement!=null?{label:'Engagement',value:j.engagement+'%'}:null,S.views!=null?{label:'Lifetime views',value:S.views,f:'short'}:null].filter(Boolean),
   items:V.slice(0,10).map(v=>({name:v.title,value:v.views,f:'short',img:v.vid?'https://i.ytimg.com/vi/'+v.vid+'/mqdefault.jpg':'',sub:KINDN[kindOf(v)]})),itemsTitle:'Top posts',metric:'views'},
   designs:['peak','tiles','board'],extra:[{id:'classic',name:'Classic',blob:async()=>await shareCard(true)||await shareCard(false)}],file:c.name+'-performance',title:c.name,
   text:`${c.name}: ${fmt(j.views)} views on ${j.count} posts, ${RNAME[VRANGE]}. ${location.href} @letsgrowesports`});return}
 try{await document.fonts.ready}catch(e){}window.SHNAME=window.SHTXT='';SBLOB=await shareCard(true)||await shareCard(false);if(!SBLOB)return;
 document.getElementById('simg').src=URL.createObjectURL(SBLOB);document.getElementById('smodal').style.display='flex'};
document.getElementById('sx').onclick=()=>document.getElementById('smodal').style.display='none';
document.getElementById('sdl').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(SBLOB);a.download=(window.SHNAME||(CDATA.name||'channel').replace(/\W+/g,'-'))+'.png';a.click()};
document.getElementById('sgo').onclick=async()=>{const f=new File([SBLOB],'channel.png',{type:'image/png'}),t=window.SHTXT||`${CDATA.name}: ${fmt(VID.views)} views on ${VID.count} posts, ${RNAME[VRANGE]}. ${location.href} @letsgrowesports`;
 if(navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:t});return}catch(e){}}document.getElementById('sdl').click()};
function viewsCard(c){const V=c.views,S=c.stats;const box=document.getElementById('vcard');if(!V||!(V.snapshots||[]).length){box.style.display='none';return}box.style.display='';
 if(c.platform!=='youtube')return followersCard(c);
 const G=(V.gains||[]).filter(g=>g.views!=null),sum=n=>G.filter(g=>g.day>=new Date(Date.now()-n*864e5).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'})).reduce((a,g)=>a+g.views,0),last=G[G.length-1];
 const sg=G.filter(g=>g.subs!=null).slice(-7).reduce((a,g)=>a+g.subs,0);
 const RV=V.recent||{},snap=(V.snapshots||[])[V.snapshots.length-1]||{},tv=(S&&S.views)||snap.views;
 const fh=h=>h>=1?Math.round(h)+(Math.round(h)===1?' hour':' hours'):Math.round(h*60)+' min';
 document.getElementById('views').innerHTML=`<div class="vk"><div><b>${tv!=null?fmt(tv):'-'}</b>total views, lifetime</div>${!last&&RV.views>0?`<div><b class="up">+${fmt(RV.views)}</b>views, last ${fh(RV.hours)}</div>`:''}<div><b class="up">${last?'+'+fmt(last.views):'-'}</b>views, last day</div><div><b class="up">${G.length?'+'+fmt(sum(7)):'-'}</b>views, 7 days</div><div><b class="up">${G.length?'+'+fmt(sum(30)):'-'}</b>views, 30 days${G.length?'':''}</div></div>
  ${G.length?`<div class="vseg" id="vseg">${[[7,'1W'],[30,'1M'],[91,'3M'],[182,'6M'],[Math.ceil((Date.now()-new Date(new Date().getFullYear(),0,1))/864e5),'YTD'],[365,'1Y']].map(([v,l])=>`<button data-v="${v}" class="${v===VR?'on':''}">${l}</button>`).join('')}</div><canvas id="vchart"></canvas>
  <div class="vm">${(V.months||[]).slice(-6).map(m=>`<span>${new Date(m.month+'-15').toLocaleDateString('en-IN',{month:'short',year:'numeric'})} <b>+${fmt(m.views)}</b> views</span>`).join('')}${sg?`<span>Subscribers, 7 days <b>${sg>=0?'+':''}${fmt(sg)}</b></span>`:''}<span>Recorded since ${dshortD(V.first)}</span></div>`
  :`<div class="empty">${RV.views!=null?`+${full(RV.views)} views in the last ${fh(RV.hours)}${RV.subs?` and ${RV.subs>0?'+':''}${full(RV.subs)} subscribers`:''}, from readings this site took since ${ist(RV.since,{hour:'numeric',minute:'2-digit'})} IST.`:`First reading taken ${RV.since?ist(RV.since,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})+' IST':dshortD(V.first)}. The next one is taken within the hour, then views gained show here.`} YouTube doesn't publish a channel's past daily views, so per-day history starts from the day this site began following the channel; tomorrow the daily, weekly and monthly totals start.</div>`}`;
 if(!last&&RV.views==null&&!window._rvp){window._rvp=1;setTimeout(()=>{window._rvp=0;load()},60000)}
 const sg_=document.getElementById('vseg');if(sg_)sg_.onclick=e=>{const b=e.target.closest('button');if(b){VR=+b.dataset.v;viewsCard(c)}};drawViews(G)}
function followersCard(c){const V=c.views,P=NAMES[c.platform]||'';
 document.querySelector('#vcard h2').textContent='Followers on '+P;
 document.querySelector('#vcard .cap').textContent=`The channel's follower count on ${P}, recorded once a day by this site. Followers gained = how much it grew between two days. `+(c.platform==='kick'?"Kick doesn't publish this officially: it's read from Kick's public channel data.":'Twitch only shows follower totals to logged-in accounts: read with the account connected to this site.');
 const G=(V.gains||[]).filter(g=>g.subs!=null).map(g=>({day:g.day,views:Math.max(0,g.subs)})),sum=n=>G.filter(g=>g.day>=new Date(Date.now()-n*864e5).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'})).reduce((a,g)=>a+g.views,0),last=G[G.length-1],tot=(V.snapshots[V.snapshots.length-1]||{}).subs;
 document.getElementById('views').innerHTML=`<div class="vk"><div><b>${tot!=null?fmt(tot):'-'}</b>followers</div><div><b class="up">${last?'+'+fmt(last.views):'-'}</b>followers, last day</div><div><b class="up">${G.length?'+'+fmt(sum(7)):'-'}</b>followers, 7 days</div><div><b class="up">${G.length?'+'+fmt(sum(30)):'-'}</b>followers, 30 days</div><div><b>${dshortD(V.first)}</b>recorded since</div></div>
  ${G.length?`<div class="vseg" id="vseg">${[[7,'7D'],[30,'30D'],[90,'90D']].map(([v,l])=>`<button data-v="${v}" class="${v===VR?'on':''}">${l}</button>`).join('')}</div><canvas id="vchart"></canvas><div class="vm"></div>`
  :`<div class="empty">First count taken ${dshortD(V.first)}. Followers gained per day start showing tomorrow.</div>`}`;
 const sg_=document.getElementById('vseg');if(sg_)sg_.onclick=e=>{const b=e.target.closest('button');if(b){VR=+b.dataset.v;followersCard(c)}};drawViews(G)}
const dshortD=d=>d?new Date(d+'T12:00:00+05:30').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'}):'';
function drawViews(G){const cv=document.getElementById('vchart');if(!cv)return;const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;cv.width=W*dpr;cv.height=H*dpr;const x=cv.getContext('2d');x.scale(dpr,dpr);
 const S=G.slice(-VR),pt=10,pb=22,pr=50,mx=Math.max(1,...S.map(g=>g.views))*1.15,n=Math.max(S.length-1,1),X=i=>(W-pr)*i/n,Y=v=>pt+(H-pt-pb)*(1-v/mx);
 x.font='11px "Barlow Condensed",sans-serif';x.fillStyle='#8d8ca3';x.strokeStyle='#262636';x.lineWidth=1;
 for(let i=0;i<=3;i++){const y=pt+(H-pt-pb)*i/3;x.beginPath();x.moveTo(0,y);x.lineTo(W-pr,y);x.stroke();x.fillText('+'+fmt(mx*(1-i/3)),W-pr+4,y+4)}
 if(!S.length)return;const P=S.map((g,i)=>[S.length===1?(W-pr)/2:X(i),Y(g.views)]),best=S.reduce((a,g,i)=>g.views>S[a].views?i:a,0);
 const path=()=>{x.beginPath();x.moveTo(P[0][0],P[0][1]);for(let i=1;i<P.length;i++){const a=P[i-1],b=P[i],cx=(a[0]+b[0])/2;x.bezierCurveTo(cx,a[1],cx,b[1],b[0],b[1])}};
 const g=x.createLinearGradient(0,pt,0,H-pb);g.addColorStop(0,'rgba(165,139,255,.35)');g.addColorStop(1,'rgba(165,139,255,0)');
 path();x.lineTo(P[P.length-1][0],H-pb);x.lineTo(P[0][0],H-pb);x.closePath();x.fillStyle=g;x.fill();path();x.strokeStyle='#a58bff';x.lineWidth=2.2;x.stroke();
 P.forEach((p,i)=>{if(i===best||i===P.length-1){x.beginPath();x.arc(p[0],p[1],4,0,7);x.fillStyle=i===best?'#b6f23a':'#eeeef5';x.fill();x.textAlign='center';x.fillText('+'+fmt(S[i].views),p[0],Math.max(10,p[1]-8));x.textAlign='left'}});
 S.forEach((g,i)=>{if(i%Math.ceil(S.length/7)===0||i===S.length-1){x.fillStyle='#8d8ca3';x.textAlign=i===0?'left':i===S.length-1?'right':'center';x.fillText(new Date(g.day+'T12:00:00+05:30').toLocaleDateString('en-IN',{day:'numeric',month:'short'}),P[i][0],H-6)}});x.textAlign='left'}
function rankBadges(c){const R=c.ranks||[],LR=c.live_ranks||[];if(!R.length&&!LR.length)return '';
 // its places in the rankings page's all-platform live lists first (owner, 29 Nov: "#5 by average live viewers ... why isnt it showing under his channel?")
 const LBL={avg:'avg live viewers',peak:'peak live viewers',live:'hours watched'},seenM={};
 const live=LR.filter(o=>!seenM[o.metric]&&(seenM[o.metric]=1)).slice(0,3).map(o=>{const [b,p]=o.metric.split('_'),q=new URLSearchParams({mode:'channels',platform:'all',metric:o.metric,...(o.country?{country:o.country}:{})});
  return `<a class="rk g${o.rank<=3?o.rank:0}" href="${o.country==='IN'?'/india':'/global'}/rankings?${q}"><b>#${full(o.rank)}</b>${o.country==='IN'?'India':'worldwide'} · ${LBL[b]}, ${p==='7d'?'7 days':'30 days'}</a>`}).join('');const yt_=c.platform==='youtube',ML={size:yt_?'subscribers':'followers',views:'total views',vday:yt_?'views today':'followers gained today',v7:yt_?'views, 7 days':'followers gained, 7 days',growth:yt_?'views, 30 days':'follower growth, 30 days',live:'live hours, 30 days'};
 const best={};R.forEach(r=>{const k=r.scope;if(!best[k]||r.rank/Math.max(r.of,1)<best[k].rank/Math.max(best[k].of,1))best[k]=r});
 const order=['country','category','game','world'].filter(k=>best[k]);
 return `<div class="rks" style="grid-column:1/-1">${order.map(k=>{const r=best[k],q=new URLSearchParams({mode:'channels',platform:c.platform,metric:r.metric,...(k==='country'?{country:c.country_code||''}:{}),...(k==='category'?{category:r.where}:{})});
  return `<a class="rk g${r.rank<=3?r.rank:0}" href="${RP}/rankings?${q}"><b>#${full(r.rank)}</b>${esc(r.where)} · ${ML[r.metric]}</a>`}).join('')}</div>`.replace('<div class="rks" style="grid-column:1/-1">','<div class="rks" style="grid-column:1/-1">'+live)}
const hm=s=>{s=+s||0;const h=Math.floor(s/3600),m=Math.round(s%3600/60);return h?`${h}h ${m}m`:`${m}m`};
async function load(){try{const r_=await fetch('/api/channel?sid='+encodeURIComponent(SID)+'&t='+Math.floor(Date.now()/15000));if(!r_.ok){setTimeout(load,5000);return}const c=await r_.json();if(!c.sid){setTimeout(load,5000);return}CH[SID]=c;
 const S=c.stats,now=LV.on&&LV.last!=null?LV.last:(LV.checked&&!LV.on?0:c.now);   // the 2-second count wins over the page data (which can be minutes old)
 document.getElementById('hd').className='hd'+(now?' live':'');
 document.getElementById('hd').innerHTML=`${av(c)}<div style="min-width:0"><h1>${esc(c.name)}</h1><div class="meta"><b style="color:${COL[c.platform]}">${NAMES[c.platform]||''}</b>${c.country?' · '+esc(c.country):''}${S&&S.subs!=null?' · <b>'+fmt(S.subs)+'</b> subscribers':''}${now||c.last_live?' · ':''}${now?`<span class="lv">LIVE</span><b id="hdnow">${full(LV.on&&LV.last!=null?LV.last:now)}</b> watching${c.game?' · '+esc(c.game):''}`:c.last_live?'last live '+ago(c.last_live):''}</div>${now&&c.title?`<div class="meta" style="margin-top:6px">${esc(c.title)}</div>`:''}</div>
  ${rankBadges(c)}
  <div class="act"><a class="btn${now?' red':''}" href="${esc(c.url)}" target="_blank" rel="noopener">${now?'WATCH LIVE':'OPEN'} ON ${(NAMES[c.platform]||'').toUpperCase()}</a><a class="btn ghost" href="${RP}/compare?c=${encodeURIComponent(SID)}">COMPARE</a><a class="btn ghost" href="/kit/${encodeURIComponent(SID)}">MEDIA KIT</a></div>`;
 CDATA=c;viewsCard(c);renderLife();dayByDay();document.getElementById('chshare').style.display='';
 {const pl=document.getElementById('pastlive');pl.innerHTML=now?`<div class="ps"><a href="${esc(c.url)}" target="_blank" rel="noopener"><span class="d"><span class="lv">LIVE</span> now</span><span class="t">${esc(c.title||'Live now')}</span><span class="n">-</span><span class="n" id="plnow">${fmt(now)}<small>watching</small></span><span class="n">-</span></a></div>`:'';
  if(now)pl.closest('.card').style.display=''}
 const seen=c.periods&&((c.periods.all&&c.periods.all.days)||c.seen);   // visitors: no all-time column, the flag says
 document.getElementById('lcard').style.display=seen?'':'none';if(seen)document.getElementById('stats').innerHTML=panel(SID)}catch(e){console.error(e);setTimeout(load,8000)}}

// day by day (owner, 12 Dec: "if a stream is going live I want to see the previous days' viewership and peaks"; PGL's
// page spread them over three cards)
let PST=[];
function dayByDay(){const c=CDATA;if(!c)return;const box=document.getElementById('dbdcard');
 const today=new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'});const by={};
 (c.days||[]).forEach(d=>{by[d.day]={day:d.day,peak:d.peak||0,at:d.at,avg:d.avg||0,hw:d.hw||0,hours:d.hours||0,game:d.game||'',views:0,titles:[]}});
 PST.forEach(x=>{if(!x.day)return;const r=by[x.day]||(by[x.day]={day:x.day,peak:x.peak_day||x.peak||0,at:null,avg:0,hw:0,hours:(x.secs||0)/3600,game:'',views:0,titles:[]});
  if(x.views!=null)r.views+=x.views;if(x.title&&!r.titles.includes(x.title))r.titles.push(x.title);if(!r.peak&&(x.peak_day||x.peak))r.peak=x.peak_day||x.peak});
 if(LV.on){const r=by[today]||(by[today]={day:today,peak:0,at:null,avg:0,hw:0,hours:0,game:'',views:0,titles:[]});r.live=true;r.now=LV.last;
  if((LV.peak||0)>r.peak){r.peak=LV.peak;r.at=null}if(LV.title&&!r.titles.length)r.titles.push(LV.title);if(LV.game)r.game=r.game||LV.game}
 const L=Object.values(by).filter(r=>r.peak||r.views||r.live).sort((a,b)=>a.day<b.day?1:-1).slice(0,21);
 if(L.length<2&&!LV.on){box.style.display='none';return}box.style.display='';
 const mx=Math.max(...L.map(r=>r.peak))||1,best=L.reduce((a,r)=>r.peak>a.peak?r:a,L[0]),dl=(d,o)=>new Date(d+'T12:00:00+05:30').toLocaleDateString('en-IN',Object.assign({timeZone:'Asia/Kolkata',day:'numeric',month:'short'},o||{}));
 const t=L.find(r=>r.day===today),prev=L.find(r=>r.day<today);
 const pct=(a,b)=>b?Math.round(100*(a-b)/b):null,P=(v)=>v==null?'':`<span class="${v>=0?'up':'dn'}">${v>=300?(v/100+1).toFixed(0)+'x':(v>=0?'+':'')+v+'%'}</span>`;
 const avg7=L.filter(r=>r.day<today).slice(0,7),a7=avg7.length?Math.round(avg7.reduce((s,r)=>s+r.peak,0)/avg7.length):0;
 const last=t||L[0],before=L[L.indexOf(last)+1],hw7=L.slice(0,7).reduce((s,r)=>s+(r.hw||0),0),wd=d=>dl(d,{weekday:'short'}).replace(',','');
 document.getElementById('dsum').innerHTML=[
  [full(last.peak),`${last.live?'peak today so far':last.day===today?'peak today':'peak, last day live ('+wd(last.day)+')'}${before&&before.peak?' · '+P(pct(last.peak,before.peak))+' vs '+wd(before.day):''}`],
  t&&before?[full(before.peak),`peak ${wd(before.day)}${before.at?' at '+ist(before.at,{hour:'numeric',minute:'2-digit'}):''}`]:[fmt(hw7)+'h',`hours watched, last ${Math.min(7,L.length)} live days`],
  [full(best.peak),'best day: '+wd(best.day)],
  a7?[full(a7),`average peak, last ${avg7.length} live days`]:null].filter(Boolean).map(k=>`<div><b>${k[0]}</b><span>${k[1]}</span></div>`).join('');
 document.getElementById('dbd').innerHTML=`<div class="r h"><span>DAY</span><span>STREAM</span><span>PEAK</span><span>AVERAGE</span><span>HOURS WATCHED</span><span>LIVE FOR</span><span>VIEWS</span></div>`+L.map(r=>{
  const p=L[L.indexOf(r)+1],dp=p&&r.peak&&p.peak?pct(r.peak,p.peak):null;
  return `<div class="r${r.live?' today':''}${r===best?' best':''}"><span class="d"><b>${r.day===today?'Today':dl(r.day,{weekday:'short'}).split(' ')[0].replace(',','')}</b>${dl(r.day)}</span>
  <span class="t"><div>${r.live?'<span class="lv">LIVE</span>':''}${esc(r.titles[0]||r.game||'')}</div><small>${r.titles.length>1?(r.titles.length)+' streams · ':''}${esc(r.titles[0]&&r.game?r.game:'')}${r.live&&r.now!=null?' · '+full(r.now)+' watching now':''}</small><div class="bar"><i style="width:${Math.round(100*r.peak/mx)}%"></i></div></span>
  <span class="n pk">${r.peak?full(r.peak):'-'}<small>${r.at?ist(r.at,{hour:'numeric',minute:'2-digit'}):dp!=null?(dp>=300?(dp/100+1).toFixed(0)+'x':(dp>=0?'+':'')+dp+'%')+' vs day before':''}</small></span>
  <span class="n">${r.avg?fmt(r.avg):'-'}</span><span class="n">${r.hw?fmt(r.hw)+'h':'-'}</span><span class="n">${r.hours?hm(r.hours*3600):'-'}</span><span class="n">${r.views?fmt(r.views):'-'}</span></div>`}).join('')}
async function past(){try{const j=await (await fetch('/api/past?sid='+encodeURIComponent(SID))).json();const L=j.streams||[];PST=L;dayByDay();
 const U=[];if(U.length){
  document.getElementById('ups').innerHTML=`<div class="ps"><div class="hdr"><span>POSTED</span><span>VIDEO</span><span>LENGTH</span><span>VIEWS</span><span></span></div>${U.map(x=>`<a href="${esc(VP(x))}"><span class="d">${x.ts?ist(x.ts,{day:'numeric',month:'short'}):''}${x.when?'<br>'+esc(x.when.replace('Streamed ','')):''}</span><span class="t">${esc(x.title)}</span><span class="n">${x.secs?hm(x.secs):'-'}</span><span class="n">${x.views!=null?fmt(x.views):'-'}</span><span></span></a>`).join('')}</div>`}
 document.getElementById('pcap').textContent=(j.source?'From '+j.source+'. Views = total views of the stream, including replays. Peak live = the most watching that stream at once (from 13 Nov 2026), or for earlier days the peak of all the channel streams at once that day. Recorded by this site.':'')+(j.note?' '+j.note:'');
 document.getElementById('past').innerHTML=L.length?`<div class="ps"><div class="hdr"><span>DATE</span><span>STREAM</span><span>LENGTH</span><span>VIEWS</span><span>PEAK LIVE</span></div>${L.map(x=>`<a href="${esc(VP(x))}"><span class="d">${x.ts?ist(x.ts,{day:'numeric',month:'short'}):esc(x.when)}${x.when&&/ago/.test(x.when)?'<br>'+esc(x.when.replace('Streamed ','')):''}</span><span class="t">${esc(x.title)}</span><span class="n">${x.secs?hm(x.secs):'-'}</span><span class="n">${x.views!=null?fmt(x.views):'-'}</span><span class="n">${x.peak?fmt(x.peak):x.peak_day?fmt(x.peak_day)+(x.same_day>1?'<small>all streams</small>':''):'-'}</span></a>`).join('')}</div>`:'';
 {const days=[...new Set(L.filter(x=>x.day&&x.peak_day).map(x=>x.day))].slice(0,8),dl=d=>new Date(d+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'});
  document.getElementById('pshare').innerHTML=days.length?'<span>Share a live day:</span>'+days.map(d=>`<button data-d="${d}">${dl(d)}</button>`).join(''):'';
  document.getElementById('pshare').onclick=e=>{const b=e.target.closest('button');if(b)dayShare(b.dataset.d,b)};
  const pt=document.getElementById('pshare_top');pt.innerHTML=days.length?'<span>SHARE CARD, LIVE DAY:</span>'+days.slice(0,4).map(d=>`<button data-d="${d}">${dl(d)}</button>`).join(''):'';pt.onclick=document.getElementById('pshare').onclick}document.getElementById('past').closest('.card').style.display=L.length||document.getElementById('pastlive').innerHTML?'':'none'}catch(e){document.getElementById('past').closest('.card').style.display='none'}}
async function moms(){try{const j=await (await fetch('/api/moments?sid='+encodeURIComponent(SID))).json();const L=j.moments||[];if(!L.length)return;
 document.getElementById('mcard').style.display='';
 document.getElementById('moms').innerHTML=L.slice(0,20).map(m=>`<a href="${esc(m.link||c_url)}" target="_blank" rel="noopener"><span class="d">${ist(m.ts,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})}</span><span class="t">${esc(m.title)}</span><span class="n" style="color:var(--lime)">+${fmt(m.peak-m.base)}</span><span class="n">${fmt(m.peak)}<small>peak</small></span><span class="n">${m.embed==='tw_clip'?'clip':m.embed?'replay':'channel'}</span></a>`).join('')}catch(e){}}
let c_url='#';
// live card: like the tournament page, re-read every 2 seconds while the channel is live
let LV={on:false,last:null,t:null,checked:false};
async function liveTick(){clearTimeout(LV.t);let j;try{j=await (await fetch('/api/chlive?sid='+encodeURIComponent(SID)+'&t='+Math.floor(Date.now()/2000))).json()}catch(e){LV.t=setTimeout(liveTick,4000);return}
 LV.checked=true;const box=document.getElementById('lvcard');if(!j.live){box.style.display='none';LV.on=false;return}
 box.style.display='';LV.on=true;
 const d=LV.last!=null?j.now-LV.last:0;LV.last=j.now;
 document.getElementById('lvnow').textContent=full(j.now);{const h=document.getElementById('hdnow');if(h)h.textContent=full(j.now);const p=document.getElementById('plnow');if(p)p.innerHTML=fmt(j.now)+'<small>watching</small>'}   // the header too: the page data can be minutes old (28 Nov: 2,123 vs Kick 5,128)
 document.getElementById('lvd').innerHTML=d?`<span class="${d>0?'up':'dn'}">${d>0?'&#9650; +':'&#9660; '}${full(d)}</span> since last reading`:'watching now';
 document.getElementById('lvpk').textContent=fmt(j.peak);document.getElementById('lvavg').textContent=fmt(j.avg);
 {const was=LV.peak;LV.peak=j.peak;LV.title=j.title;LV.game=j.game;if(!LV.dbt||Date.now()-LV.dbt>15000||j.peak!==was){LV.dbt=Date.now();dayByDay()}}
 document.getElementById('lvdur').textContent=j.start?hm(Date.now()/1000-j.start):'-';
 document.getElementById('lvcap').textContent=(j.game?j.game+' · ':'')+(j.title||'')+` · updates every ${j.every<=2?'2 seconds':Math.round(j.every/60)+' min'}`;
 const w=document.getElementById('lvwatch');if(j.url)w.href=j.url;
 drawLive(j.series||[]);if(!document.hidden)LV.t=setTimeout(liveTick,2000);else LV.t=setTimeout(liveTick,10000)}
function drawLive(S){const cv=document.getElementById('lvchart');const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;if(!W)return;cv.width=W*dpr;cv.height=H*dpr;const x=cv.getContext('2d');x.scale(dpr,dpr);
 if(S.length<2){x.fillStyle='#8d8ca3';x.font='12px Barlow';x.fillText('The chart fills in as readings come in.',4,H/2);return}
 const t0=S[0][0],t1=S[S.length-1][0],vs=S.map(r=>r[1]),mn=Math.min(...vs)*.9,mx=Math.max(...vs)*1.05,pr=46,pb=18,X=t=>(W-pr)*(t-t0)/((t1-t0)||1),Y=v=>6+(H-6-pb)*(1-(v-mn)/((mx-mn)||1));
 x.font='11px "Barlow Condensed",sans-serif';x.strokeStyle='#262636';x.fillStyle='#8d8ca3';
 for(let i=0;i<=3;i++){const v=mn+(mx-mn)*i/3,y=Y(v);x.beginPath();x.moveTo(0,y);x.lineTo(W-pr,y);x.stroke();x.fillText(fmt(v),W-pr+4,y+4)}
 [t0,(t0+t1)/2,t1].forEach((t,i)=>{x.textAlign=['left','center','right'][i];x.fillText(ist(t,{hour:'numeric',minute:'2-digit'}),X(t),H-4)});x.textAlign='left';
 const g=x.createLinearGradient(0,0,0,H);g.addColorStop(0,'rgba(182,242,58,.25)');g.addColorStop(1,'rgba(182,242,58,0)');
 x.beginPath();S.forEach((r,i)=>{const px=X(r[0]),py=Y(r[1]);i?x.lineTo(px,py):x.moveTo(px,py)});x.lineTo(X(t1),H-pb);x.lineTo(X(t0),H-pb);x.closePath();x.fillStyle=g;x.fill();
 x.beginPath();S.forEach((r,i)=>{const px=X(r[0]),py=Y(r[1]);i?x.lineTo(px,py):x.moveTo(px,py)});x.strokeStyle='#b6f23a';x.lineWidth=2;x.stroke();
 const l=S[S.length-1];x.beginPath();x.arc(X(l[0]),Y(l[1]),4,0,7);x.fillStyle='#b6f23a';x.fill()}
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&LV.on)liveTick()});
const SITE=__SITEURL__;

// tournaments this channel broadcast (official), BGMI first; BGMI history chart for BGMI organisers
async function tourneys(){let j;try{j=await (await fetch('/api/chevents?sid='+encodeURIComponent(SID))).json()}catch(e){return}
 const E=j.events||[],H=j.bgmi_history||[];if(!E.length&&!H.length)return;document.getElementById('tcard').style.display='';
 const dr=e=>e.start?new Date(e.start*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',timeZone:'Asia/Kolkata'})+(e.end&&e.end-e.start>86400?' to '+new Date(e.end*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Kolkata'}):''):'not started';
 document.getElementById('tlist').innerHTML=E.length?`<div class="hdr"><span>TOURNAMENT</span><span>PEAK</span><span>OFFICIAL</span><span>WATCH PARTIES</span><span></span></div>`+E.map(e=>`<a href="${esc(e.url)}"><div><b>${esc(e.name)}</b><small>${esc(e.game)} · ${dr(e)}${e.ended?'':' · tracking'}</small></div><span class="n">${e.peak?full(e.peak):'-'}${e.peak_at?`<small>${ist(e.peak_at,{day:'numeric',month:'short'})}</small>`:''}</span><span class="n">${e.official_at_peak!=null?full(e.official_at_peak):'-'}<small>at peak</small></span><span class="n">${e.watch_at_peak!=null?full(e.watch_at_peak):'-'}<small>${e.watch_parties&&e.watch_parties[0]?esc(e.watch_parties[0].channel)+' top':'at peak'}</small></span><span class="go">OPEN</span></a>`).join(''):'';
 if(H.length){const mx=Math.max(...H.map(h=>h.peak)),mine=new Set(E.map(e=>e.name.toUpperCase().replace(/\s+/g,'')));
  document.getElementById('thist').innerHTML=`<div class="th"><h3>BGMI esports, peak viewers by event</h3>${H.map(h=>{const me=mine.has(h.name.toUpperCase().replace(/\s+/g,''));return `<div class="r${me?' me':''}"><span>${esc(h.name)}</span><i style="width:${Math.max(2,100*h.peak/mx)}%"></i><b>${fmt(h.peak)}</b></div>`}).join('')}</div>`}}
async function badges(){try{const O=await (await fetch('/api/badges?sid='+encodeURIComponent(SID))).json();if(!O.length)return;
 document.getElementById('bcard').style.display='';let k=0,f='html';
 const url=o=>SITE+'/badge/'+SID+'.svg?m='+o.m+'&s='+o.s,page=SITE+RP+'/ch/'+SID,alt=o=>`Ranked #${o.rank} ${o.title} ${o.by}`;
 const code=o=>f==='html'?`<a href="${page}" target="_blank" rel="noopener"><img src="${url(o)}" alt="${esc(alt(o))}" height="80"></a>`:f==='md'?`[![${alt(o)}](${url(o)})](${page})`:page;
 const draw=()=>{const o=O[k];document.getElementById('bopts').innerHTML=O.slice(0,12).map((x,i)=>`<button data-i="${i}" class="${i===k?'on':''}"><b>#${full(x.rank)}</b>${esc(x.title)} · ${esc(x.by)}</button>`).join('');
  document.getElementById('bimg').src='/badge/'+SID+'.svg?m='+o.m+'&s='+o.s;
  const fe=document.getElementById('bfmt');if(fe)fe.innerHTML=[['html','HTML'],['md','MARKDOWN'],['link','LINK']].map(([v,l])=>`<button data-v="${v}" class="${v===f?'on':''}">${l}</button>`).join('');
  const bt=document.getElementById('btxt');if(bt)bt.value=code(o)};
 document.getElementById('bopts').onclick=e=>{const b=e.target.closest('button');if(b){k=+b.dataset.i;draw()}};
 if(document.getElementById('bfmt'))document.getElementById('bfmt').onclick=e=>{const b=e.target.closest('button');if(b){f=b.dataset.v;draw()}};
 if(document.getElementById('bcopy'))document.getElementById('bcopy').onclick=async e=>{const t=document.getElementById('btxt');try{await navigator.clipboard.writeText(t.value)}catch(_){t.select();document.execCommand('copy')}e.target.textContent='COPIED';setTimeout(()=>e.target.textContent='COPY CODE',1500)};
 document.getElementById('bpng').onclick=()=>{const im=new Image();im.onload=()=>{const c=document.createElement('canvas'),s=3;c.width=im.naturalWidth*s;c.height=im.naturalHeight*s;const x=c.getContext('2d');x.scale(s,s);x.drawImage(im,0,0);
  c.toBlob(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=(CDATA&&CDATA.name||'badge').replace(/[^\w-]+/g,'_')+'_rank.png';a.click()},'image/png')};im.src=document.getElementById('bimg').src};
 draw()}catch(e){}}
load();past();moms();videos();tourneys();liveTick();setInterval(()=>{if(!document.hidden){load();if(!LV.on)liveTick()}},15000);

(async function deepLoad(){if(!SID.startsWith('yt:'))return;let D;try{D=await (await fetch('/api/deep?sid='+encodeURIComponent(SID))).json()}catch(e){return}
 const pc=x=>x==null?'-':(x*100).toFixed(x<.1?2:1)+'%',F={long:'Videos',short:'Shorts',live:'Live streams'},S=D.standing||{},FM=Object.keys(S.formats||{});
 if(FM.length){let cur=FM.includes('long')?'long':FM[0];const draw=()=>{const f=S.formats[cur];
   document.getElementById('dfmt').innerHTML=FM.map(k=>`<button data-v="${k}" class="${k===cur?'on':''}">${F[k]}</button>`).join('');
   document.getElementById('dk').innerHTML=[[pc(f.eng_rate),cur==='live'?'engagement (likes / views)':'engagement (likes + comments / views)'],[pc(f.like_rate),'like rate'],[cur==='live'?'-':pc(f.comment_rate),cur==='live'?'comment rate (live chat not counted)':'comment rate'],[fmt(f.med_views),'typical views'],[(f.per_week||0).toFixed(1),'posts a week']].map(([v,l])=>`<div><b>${v}</b>${l}</div>`).join('');
   document.getElementById('dpeer').innerHTML=(f.peers||[]).map(p=>{const mx=Math.max(p.p90*1.25,f.eng_rate*1.1)||1,X=v=>Math.min(100,v/mx*100);
     return `<div class="dpr"><div>${esc(p.group)}${p.scope==='in'?' · India':''}<small>${esc(p.size)} subscribers · ${p.n} channels · median ${pc(p.p50)}</small></div><div class="dbar"><i style="left:${X(p.p25)}%;width:${X(p.p75)-X(p.p25)}%"></i><b style="left:${X(f.eng_rate)}%"></b></div><div class="pc" style="color:${p.pct>=50?'var(--lime)':'#ffb347'}">Beats ${p.pct||0}%<small>of these channels</small></div></div>`}).join('')||'<div class="cap" style="padding:0">Peer comparison appears once enough channels like this one have been measured.</div>'};
  draw();document.getElementById('dfmt').onclick=e=>{const b=e.target.closest('button');if(b){cur=b.dataset.v;draw()}};document.getElementById('dcard').style.display=''}
 const M=D.monthly||[];if(M.length){const mn=k=>new Date(k+'-01T00:00:00').toLocaleDateString('en-IN',{month:'short',year:'2-digit'});
  document.getElementById('ytab').innerHTML=`<table><tr><th>Month</th><th>Videos</th><th>Shorts</th><th>Streams</th><th>Hours live</th><th>Views</th><th>Likes</th><th>Comments</th><th>Engagement</th></tr>${M.map(m=>`<tr><td>${mn(m.month)}</td><td>${m.videos}</td><td>${m.shorts}</td><td>${m.streams}</td><td>${m.stream_hours||'-'}</td><td>${fmt(m.views)}</td><td>${fmt(m.likes)}</td><td>${fmt(m.comments)}</td><td>${pc(m.eng_rate)}</td></tr>`).join('')}</table>`;
  document.getElementById('ycard').style.display=''}
 const B=D.best||[];if(B.length){document.getElementById('bv').innerHTML=B.map(v=>`<a class="p" href="${RP}/v/${encodeURIComponent(v.vid)}" style="display:flex;justify-content:space-between;gap:10px;padding:9px 16px;border-top:1px solid var(--line);color:var(--ink);text-decoration:none"><span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(v.title)}<small style="display:block;color:var(--muted)">${fmt(v.views)} views · ${new Date(v.ts*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short'})}</small></span><b style="font:700 22px 'Barlow Condensed',sans-serif;color:var(--lime)">${v.index.toFixed(1)}x</b></a>`).join('');document.getElementById('bvcard').style.display=''}
 const T=D.comments||[];if(T.length){document.getElementById('tc').innerHTML=T.map(c=>`<div class="tcm">${esc(c.text)}<small>${esc(c.author)} · ${fmt(c.likes)} likes · on "${esc(c.title)}"</small></div>`).join('');document.getElementById('tccard').style.display=''}
})();
</script>__SK__</body></html>"""


def build_html(sid: str, name: str, region: str = "global") -> str:
    region = "in" if region == "in" else "global"
    return (PAGE.replace("__PANEL_JS__", scenepage.PANEL_JS).replace("__PANEL_CSS__", scenepage.PANEL_CSS)
            .replace("__NAME__", html.escape(name)).replace("__BRAND__", html.escape(eventpage.BRAND))
            .replace("__SID__", json.dumps(sid)).replace("__SITEURL__", json.dumps(eventpage.SITE_URL)).replace("__REGION__", json.dumps(region))
            .replace("__RP__", "/india" if region == "in" else "/global").replace("__HOME__", "/india" if region == "in" else "/global")
            .replace("__WHERECAP__", "INDIA" if region == "in" else "WORLDWIDE").replace("__SK__", sharekit.TAG))
