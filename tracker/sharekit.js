/* Share studio: every share button on the site opens this. Several designs of the same numbers (a peak poster, top
   channels as bars, a leaderboard, the viewer line, number tiles, a light report, platform split, a streamer's
   achievement), in post 4:5, square and story 9:16, each downloadable on its own or all together (owner, 29 Nov:
   "make similar visualizations for each card, from which i can choose which i want to share"). Served as /sk.js.

   A page calls SK.open({data, designs, file, text, extra}). data (all optional):
     kicker, title, sub, date, art (game cover), avatar, loc ('en-IN' on India pages), tz {tz, lb}, path
     hero {value, label, note}, stats [{label, value, f, c}], items [{name, sub, value, img, plat, f, label}],
     itemsTitle, metric, series [[ts, v]], days [{label, value}], split [{name, value, c}], splitTitle,
     takeaways [{head, body}], badge {rank, scope, metric, value, name, avatar, plat, line},
     vs {sides [{name, img, plat, sub}], rows [{label, values [..], f, fm, low}]}; items may set sq (a cover, not a face)
   Numbers: f 'full' (12,345), 'short' (12.3K), 'h' (12.3K h), 'pct'; a string value is shown as it is. */
(() => {
  const SK = (window.SK = window.SK || {});
  const C = {bg: '#09090f', ink: '#f1f1f6', mute: '#9a99b0', dim: '#5f5e78', line: 'rgba(255,255,255,.10)', card: 'rgba(255,255,255,.045)',
    lime: '#b6f23a', limeD: '#6f9a12', purple: '#a58bff', cyan: '#4cc9f0', orange: '#ff8a3d', pink: '#ff4f93', red: '#ff4d5e',
    gold: '#ffd23f', silver: '#d9dde8', bronze: '#ff9f5a', paper: '#f2f1ea', pInk: '#111117', pMute: '#6b6a78', pLine: 'rgba(17,17,23,.12)'};
  const PLAT = {youtube: ['YouTube', '#ff3d3d'], twitch: ['Twitch', '#a970ff'], kick: ['Kick', '#53fc18'], tiktok: ['TikTok', '#25f4ee'],
    huya: ['Huya', '#f6a700'], douyu: ['Douyu', '#ff6a3d'], facebook: ['Facebook', '#4c8bf5']};
  const RANKC = [C.gold, C.silver, C.bronze];
  SK.C = C; SK.PLAT = PLAT;
  const F = (w, s) => `${w} ${Math.round(s)}px "Barlow Condensed",sans-serif`, B = (w, s) => `${w} ${Math.round(s)}px "Barlow",sans-serif`;
  let LOC = 'en-US';
  const trimz = s => (s.includes('.') ? s.replace(/0+$/, '').replace(/\.$/, '') : s);
  const full = n => Math.round(+n || 0).toLocaleString(LOC);
  const short = n => {
    n = +n || 0; const a = Math.abs(n);
    if (a >= 1e9) return trimz((n / 1e9).toFixed(a >= 1e10 ? 1 : 2)) + 'B';
    if (a >= 1e6) return trimz((n / 1e6).toFixed(a >= 1e7 ? 1 : 2)) + 'M';
    if (a >= 1e4) return trimz((n / 1e3).toFixed(a >= 1e5 ? 0 : 1)) + 'K';
    return full(n);
  };
  const val = (v, f) => (v == null || v === '' ? '-' : typeof v === 'string' ? v : f === 'short' ? short(v) : f === 'h' ? short(v) + ' hrs' : f === 'pct' ? Math.round(v) + '%' : full(v));
  SK.full = full; SK.short = short; SK.val = val;
  const initials = s => String(s || '?').replace(/[^\p{L}\p{N}]/gu, '').slice(0, 2).toUpperCase() || '?';

  // ---------- images (other sites' images through /imgp, so the canvas can be saved) ----------
  const IMC = new Map();
  // the biggest picture the platform has (owner, 29 Nov: "the quality of the logo is too bad ... for all channels"):
  // YouTube's 88 px avatars become 800 px, Twitch's 300 px ones 600 px; the stored size is the fallback
  const hi = u => String(u || '').replace(/(yt\d\.(?:ggpht|googleusercontent)\.com\/[^?#]*?)=s\d+(?:-[^/?#]*)?$/, '$1=s800-c-k-c0x00ffffff-no-rj')
    .replace(/(static-cdn\.jtvnw\.net\/[^?#]*?)-(?:70x70|150x150|300x300)\.(png|jpe?g|webp)$/i, '$1-600x600.$2');
  const load = u => new Promise(r => {
    const i = new Image(); i.crossOrigin = 'anonymous'; i.decoding = 'async';
    const t = setTimeout(() => r(null), 9000);
    i.onload = () => { clearTimeout(t); r(i); }; i.onerror = () => { clearTimeout(t); r(null); };
    i.src = /^https?:/.test(u) && !u.startsWith(location.origin) ? '/imgp?u=' + encodeURIComponent(u.replace(/^http:/, 'https:')) : u;
  });
  SK.hi = hi;
  SK.img = u => {
    if (!u) return Promise.resolve(null);
    if (IMC.has(u)) return IMC.get(u);
    const h = hi(u), p = h !== u ? load(h).then(i => i || load(u)) : load(u);
    IMC.set(u, p); return p;
  };
  const cover = (x, im, X, Y, W, H) => {
    const iw = im.naturalWidth || im.width, ih = im.naturalHeight || im.height, k = Math.max(W / iw, H / ih), sw = W / k, sh = H / k;
    x.drawImage(im, (iw - sw) / 2, (ih - sh) / 2, sw, sh, X, Y, W, H);
  };
  const blurred = (im, px) => {        // a soft blur that works in every browser: shrink twice, then scale back up
    const step = (src, w) => { const c = document.createElement('canvas'); const iw = src.naturalWidth || src.width, ih = src.naturalHeight || src.height;
      c.width = w; c.height = Math.max(2, Math.round(w * ih / iw)); const g = c.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(src, 0, 0, c.width, c.height); return c; };
    return step(step(im, 96), px);
  };
  let GR = null;
  const grain = (x, W, H, a, mode) => {
    if (!GR) { GR = document.createElement('canvas'); GR.width = GR.height = 200; const c = GR.getContext('2d'), d = c.createImageData(200, 200);
      for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 255 | 0; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; } c.putImageData(d, 0, 0); }
    x.save(); x.globalAlpha = a; x.globalCompositeOperation = mode || 'overlay'; x.fillStyle = x.createPattern(GR, 'repeat'); x.fillRect(0, 0, W, H); x.restore();
  };

  // ---------- text ----------
  const T = (x, t, X, Y, font, col, al, base) => { x.font = font; x.fillStyle = col; x.textAlign = al || 'left'; x.textBaseline = base || 'alphabetic'; x.fillText(t, X, Y); };
  const fit = (x, t, maxW, w, size, min, cond) => {      // shrink to fit, then cut with an ellipsis
    t = String(t ?? ''); const f = cond === false ? B : F; let s = size; x.font = f(w, s);
    while (x.measureText(t).width > maxW && s > min) { s -= 2; x.font = f(w, s); }
    if (x.measureText(t).width > maxW) { while (t.length > 1 && x.measureText(t + '…').width > maxW) t = t.slice(0, -1); t += '…'; }
    return {t, s, font: f(w, s)};
  };
  const spaced = (x, t, X, Y, font, col, sp, al) => {     // letter-spaced capitals (canvas letterSpacing is not everywhere)
    x.font = font; x.fillStyle = col; x.textBaseline = 'alphabetic'; x.textAlign = 'left'; t = String(t);
    const ch = [...t], ws = ch.map(c => x.measureText(c).width), tw = ws.reduce((a, b) => a + b, 0) + sp * Math.max(0, ch.length - 1);
    let cx = al === 'center' ? X - tw / 2 : al === 'right' ? X - tw : X;
    ch.forEach((c, i) => { x.fillText(c, cx, Y); cx += ws[i] + sp; }); return tw;
  };
  const spacedW = (x, t, font, sp) => { x.font = font; const ch = [...String(t)]; return ch.reduce((a, c) => a + x.measureText(c).width, 0) + sp * Math.max(0, ch.length - 1); };
  const wrap = (x, t, maxW, maxLines) => {
    const words = String(t).split(/\s+/).filter(Boolean), lines = []; let cur = '';
    for (const w of words) { const n = cur ? cur + ' ' + w : w; if (x.measureText(n).width <= maxW || !cur) cur = n; else { lines.push(cur); cur = w; } }
    if (cur) lines.push(cur);
    if (lines.length > maxLines) { const keep = lines.slice(0, maxLines); let last = keep[maxLines - 1] + ' ' + lines.slice(maxLines).join(' ');
      while (last.length > 1 && x.measureText(last + '…').width > maxW) last = last.slice(0, -1); keep[maxLines - 1] = last + '…'; return keep; }
    return lines.map(l => { if (x.measureText(l).width <= maxW) return l; while (l.length > 1 && x.measureText(l + '…').width > maxW) l = l.slice(0, -1); return l + '…'; });
  };
  // a channel name on up to `maxLines` lines without cutting it (owner, 29 Nov: names must be readable): long handles
  // break where they naturally do (neyoo_ | gaming, jonathan | gaming, Camel | Case), letters only as a last resort
  const SUFFIX = /(gaming|gamer|games|plays|play|live|official|esports|streams|tv|yt|ff|op|india)$/i;
  const namePieces = w => { const out = []; let rest = w;
    for (let k = 0; k < 3; k++) { const m = rest.length > 5 && rest.match(SUFFIX); if (!m || m.index < 3) break; out.unshift(rest.slice(m.index)); rest = rest.slice(0, m.index); }
    return rest.split(/(?<=[_\-.])|(?<=[a-z])(?=[A-Z])|(?<=[a-zA-Z])(?=\d)/).filter(Boolean).concat(out); };
  const nameLines = (x, t, maxW, maxLines, hard) => {
    const tok = [];
    String(t).split(/\s+/).filter(Boolean).forEach(w => {
      if (x.measureText(w).width <= maxW) return tok.push([w, true]);
      namePieces(w).forEach((p, i) => { while (hard && p.length > 1 && x.measureText(p).width > maxW) { let k = p.length; while (k > 1 && x.measureText(p.slice(0, k)).width > maxW) k--; tok.push([p.slice(0, k), !i && !tok.length]); p = p.slice(k); } tok.push([p, i === 0]); });
    });
    const lines = []; let cur = '';
    for (const [p, sp] of tok) { const n = cur ? cur + (sp ? ' ' : '') + p : p; if (!cur || x.measureText(n).width <= maxW) cur = n; else { lines.push(cur); cur = p; } }
    if (cur) lines.push(cur);
    return lines;
  };
  // one size for every name in a list: the biggest at which all of them fit their lines whole
  const nameSize = (x, names, maxW, maxLines, size, min) => {
    for (let s = size; s >= min; s--) { x.font = B(700, s); if (names.every(n => { const L = nameLines(x, n, maxW, 99); return L.length <= maxLines && L.every(l => x.measureText(l).width <= maxW); })) return s; }
    return min; };
  const titleLines = (x, t, maxW, size, min, maxLines, w) => {    // the biggest size at which the title fits its lines
    for (let s = size; s >= min; s -= 4) { x.font = F(w || 700, s); const L = wrap(x, t, maxW, 99); if (L.length <= maxLines && L.every(l => x.measureText(l).width <= maxW)) return {L, s}; }
    x.font = F(w || 700, min); return {L: wrap(x, t, maxW, maxLines), s: min};
  };

  // ---------- shapes ----------
  const rr = (x, X, Y, W, H, r) => { x.beginPath(); if (x.roundRect) x.roundRect(X, Y, W, H, r); else x.rect(X, Y, W, H); };
  const face = (x, im, cx, cy, r, ring, name) => {
    x.save(); x.beginPath(); x.arc(cx, cy, r, 0, Math.PI * 2); x.closePath(); x.fillStyle = '#1d1d2a'; x.fill();
    if (im) { x.clip(); cover(x, im, cx - r, cy - r, 2 * r, 2 * r); }
    else { T(x, initials(name), cx, cy + r * .28, B(700, r * .78), C.mute, 'center'); }
    x.restore();
    if (ring) { x.beginPath(); x.arc(cx, cy, r + (ring.gap || 0), 0, Math.PI * 2); x.lineWidth = ring.w || 4; x.strokeStyle = ring.c; x.stroke(); }
  };
  const pic = (x, im, cx, cy, r, ring, name, sq) => {     // a face, or (sq) a game / tournament cover as a 3:4 tile
    if (!sq) return face(x, im, cx, cy, r, ring, name);
    const w = r * 1.5, h = r * 2; tile(x, im, cx - w / 2, cy - h / 2, w, h, 6);
    if (!im) T(x, initials(name), cx, cy + r * .28, B(700, r * .7), C.mute, 'center');
    if (ring) { rr(x, cx - w / 2 - (ring.gap || 0), cy - h / 2 - (ring.gap || 0), w + 2 * (ring.gap || 0), h + 2 * (ring.gap || 0), 8); x.lineWidth = ring.w || 4; x.strokeStyle = ring.c; x.stroke(); }
  };
  const tile = (x, im, X, Y, W, H, r) => { x.save(); rr(x, X, Y, W, H, r || 6); x.fillStyle = '#1d1d2a'; x.fill(); if (im) { x.clip(); cover(x, im, X, Y, W, H); } x.restore(); };
  const pill = (x, X, Y, t, o) => {           // a label in a box: o {bg, fg, line, h, size}
    const h = o.h || 40, s = o.size || 22, pad = o.pad || 16, sp = o.sp ?? 2.5, fnt = F(700, s), tw = spacedW(x, t, fnt, sp), w = tw + pad * 2;
    const X0 = o.right ? X - w : X;
    rr(x, X0, Y, w, h, o.r ?? 3); if (o.bg) { x.fillStyle = o.bg; x.fill(); } if (o.line) { x.lineWidth = 2; x.strokeStyle = o.line; x.stroke(); }
    spaced(x, t, X0 + pad, Y + h / 2 + s * .36, fnt, o.fg, sp); return w;
  };
  const platDot = (x, p, X, Y, r) => { const c = (PLAT[p] || [0, C.dim])[1]; x.beginPath(); x.arc(X, Y, r || 7, 0, Math.PI * 2); x.fillStyle = c; x.fill(); };
  const bracket = (x, X, Y, s, dx, dy, c, w) => { x.beginPath(); x.moveTo(X, Y + s * dy); x.lineTo(X, Y); x.lineTo(X + s * dx, Y); x.strokeStyle = c; x.lineWidth = w || 5; x.stroke(); };

  // ---------- page frame ----------
  const FMT = {post: [1080, 1350], square: [1080, 1080], story: [1080, 1920]};
  const layout = fmt => { const [W, H] = FMT[fmt] || FMT.post, st = fmt === 'story', sq = fmt === 'square';
    return {W, H, fmt, st, sq, M: 72, top: st ? 210 : sq ? 60 : 72, bot: st ? H - 250 : sq ? H - 56 : H - 64}; };
  const bgDark = async (x, L, d, o) => {
    const {W, H} = L; x.fillStyle = C.bg; x.fillRect(0, 0, W, H);
    const src = o && o.img !== undefined ? o.img : d.art || d.avatar;
    const im = src ? await SK.img(src) : null;
    if (im && !(o && o.noArt)) {          // the game's cover (or the streamer's picture), soft and dark, behind everything
      const bl = blurred(im, 14); x.save(); x.globalAlpha = .55; x.imageSmoothingQuality = 'high'; cover(x, bl, -60, -60, W + 120, H * .8); x.restore();
      const g = x.createLinearGradient(0, 0, 0, H); g.addColorStop(0, 'rgba(9,9,15,.35)'); g.addColorStop(.42, 'rgba(9,9,15,.88)'); g.addColorStop(1, C.bg);
      x.fillStyle = g; x.fillRect(0, 0, W, H);
    }
    let g = x.createRadialGradient(W * .92, H * .02, 10, W * .92, H * .02, W * .95); g.addColorStop(0, 'rgba(165,139,255,.20)'); g.addColorStop(1, 'rgba(165,139,255,0)'); x.fillStyle = g; x.fillRect(0, 0, W, H);
    g = x.createRadialGradient(W * .05, H, 10, W * .05, H, W * .9); g.addColorStop(0, 'rgba(182,242,58,.10)'); g.addColorStop(1, 'rgba(182,242,58,0)'); x.fillStyle = g; x.fillRect(0, 0, W, H);
    x.strokeStyle = 'rgba(255,255,255,.028)'; x.lineWidth = 1;        // a faint grid, like graph paper
    for (let gx = 72; gx < W; gx += 117) { x.beginPath(); x.moveTo(gx + .5, 0); x.lineTo(gx + .5, H); x.stroke(); }
    for (let gy = 72; gy < H; gy += 117) { x.beginPath(); x.moveTo(0, gy + .5); x.lineTo(W, gy + .5); x.stroke(); }
    bracket(x, 32, 32, 44, 1, 1, C.lime, 5); bracket(x, W - 32, H - 32, 44, -1, -1, C.lime, 5);
    grain(x, W, H, .07);
  };
  const header = (x, L, d, o) => {      // kicker and date, the title (up to two lines), one line under it
    o = o || {}; const {M, W} = L; let y = L.top + (o.dy || 0);
    let px = M;
    if (d.kicker) px += pill(x, px, y, String(d.kicker).toUpperCase(), {bg: o.paper ? C.pInk : C.lime, fg: o.paper ? C.paper : '#0b0b12'}) + 12;
    if (d.date) pill(x, px, y, String(d.date).toUpperCase(), {line: o.paper ? C.pLine : 'rgba(255,255,255,.22)', fg: o.paper ? C.pInk : C.ink});
    y += 40 + (L.sq ? 22 : 30);
    const maxW = W - 2 * M - (o.rightPad || 0);
    const tl = titleLines(x, String(d.title || '').toUpperCase(), maxW - (o.titlePad || 0), o.size || (L.sq ? 84 : 100), o.min || 52, o.lines || 2);
    tl.L.forEach((l, i) => T(x, l, M - 3, y + tl.s * .8 + i * tl.s * .9, F(700, tl.s), o.paper ? C.pInk : C.ink));
    y += tl.s * .8 + (tl.L.length - 1) * tl.s * .9;
    if (d.sub && !o.noSub) { const f = fit(x, d.sub, maxW, 500, 30, 22, false); y += 46; T(x, f.t, M, y, f.font, o.paper ? C.pMute : C.mute); }
    return y;
  };
  const footer = (x, L, d, o) => {
    o = o || {}; const {W, H, M} = L, y = L.st ? H - 150 : H - 46, ink = o.paper ? C.pInk : C.ink, mu = o.paper ? C.pMute : C.mute;
    x.fillStyle = o.paper ? C.pLine : C.line; x.fillRect(M, y - 44, W - 2 * M, 2);
    x.fillStyle = o.paper ? C.pInk : C.lime; x.fillRect(M, y - 21, 14, 14);
    spaced(x, 'LETSGROWESPORTS', M + 26, y - 7, F(700, 26), ink, 2.2);
    const host = (location.hostname.endsWith('letsgrowesports.com') ? location.host : 'live.letsgrowesports.com').replace(/^www\./, '');
    const when = new Date().toLocaleString(LOC, {timeZone: (d.tz || {}).tz || undefined, day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit'}) + ((d.tz || {}).lb ? ' ' + d.tz.lb : '');
    const right = fit(x, when.toUpperCase(), 360, 600, 22, 16);
    T(x, right.t, W - M, y - 7, right.font, mu, 'right');
    const lw = spacedW(x, 'LETSGROWESPORTS', F(700, 26), 2.2) + M + 26 + 18;
    const url = fit(x, host + (d.path || location.pathname), W - M - 360 - lw - 16, 500, 22, 15, false);
    T(x, url.t, lw, y - 7, url.font, mu);
  };
  const statRow = (x, L, y, stats, o) => {      // up to 4 small numbers in a row, with a coloured mark each
    o = o || {}; const {M, W} = L, n = Math.min(4, stats.length); if (!n) return y;
    const cw = (W - 2 * M) / n, ink = o.paper ? C.pInk : C.ink, mu = o.paper ? C.pMute : C.mute;
    x.fillStyle = o.paper ? C.pLine : C.line; x.fillRect(M, y, W - 2 * M, 2);
    stats.slice(0, n).forEach((s, i) => {
      const X = M + i * cw + (i ? 28 : 0);
      x.fillStyle = s.c || [C.lime, C.purple, C.cyan, C.orange][i]; x.fillRect(X, y + 30, 10, 10);
      spaced(x, String(s.label).toUpperCase(), X + 20, y + 41, F(600, 20), mu, 2);
      const v = fit(x, val(s.value, s.f), cw - 36, 700, o.size || 62, 34); T(x, v.t, X, y + 41 + v.s * .95, v.font, ink);
      if (i) { x.fillStyle = o.paper ? C.pLine : C.line; x.fillRect(M + i * cw, y + 28, 2, (o.size || 62) + 30); }
    });
    return y + 41 + (o.size || 62) + 24;
  };
  const items = d => (d.items || []).filter(i => i && i.name);
  const splitOf = d => {      // the slices as given; under half a percent left out; past six, the rest as one 'Others'
    const all = (d.split || []).filter(z => z && z.value > 0), t = all.reduce((a, z) => a + z.value, 0) || 1, keep = all.filter(z => z.value / t >= .005);
    if (keep.length <= 6) return keep;
    const rest = keep.slice(5).reduce((a, z) => a + z.value, 0);
    return keep.slice(0, 5).concat([{name: 'Others', value: rest, c: '#4a4a63'}]);
  };

  // ---------- designs ----------
  const D = {};

  // the line under a list's title: where and when, never the title again ('Top Kick channels' / 'Top Kick channels India')
  const listSub = d => {
    const t = String(d.itemsTitle || d.title || '').trim(); let s0 = String(d.itemsSub || (d.itemsTitle ? d.title : d.sub) || '').trim();
    if (t && s0.toLowerCase().startsWith(t.toLowerCase())) s0 = s0.slice(t.length).replace(/^[\s·,|-]+/, '');
    return s0;
  };
  const metricLine = (x, L, d, y) => { if (!d.metric) return y; const m = fit(x, ('BY ' + d.metric).toUpperCase(), L.W - 2 * L.M, 700, 24, 16); spaced(x, m.t, L.M, y, F(700, m.s), C.lime, 3); return y; };
  D.peak = {name: 'Peak', ok: d => d.hero && d.hero.value, async draw(x, L, d) {
    await bgDark(x, L, d);
    const {M, W} = L; let y = header(x, L, d);
    const ims = await Promise.all(items(d).slice(0, 3).map(i => SK.img(i.img)));
    const gap = L.st ? 150 : L.sq ? 56 : 90;
    y += gap;
    x.fillStyle = C.lime; x.fillRect(M, y - 22, 6, 28);
    spaced(x, String(d.hero.label || 'PEAK VIEWERS').toUpperCase(), M + 20, y, F(700, 28), C.lime, 4);
    if (d.hero.note) { const n = fit(x, d.hero.note, 420, 500, 24, 18, false); T(x, n.t, W - M, y, n.font, C.mute, 'right'); }
    const big = fit(x, val(d.hero.value, d.hero.f), W - 2 * M + 8, 700, L.st ? 330 : L.sq ? 220 : 270, 120);
    x.save(); x.shadowColor = 'rgba(182,242,58,.22)'; x.shadowBlur = 60; T(x, big.t, M - 8, y + big.s * .86, big.font, C.ink); x.restore();
    y += big.s * .86 + (L.sq ? 46 : 56);
    if (d.hero.at) { T(x, d.hero.at, M, y, B(500, 26), C.mute); y += 30; }
    y += L.st ? 70 : L.sq ? 14 : 36;
    if ((d.stats || []).length) y = statRow(x, L, y, d.stats.slice(0, 3), {size: L.sq ? 52 : 62});
    const it = items(d).slice(0, 3);
    const foot = L.st ? L.H - 330 : L.H - 120;
    if (!it.length && foot - y > 200) {          // no channels to show: the viewer line, or peak by day, as a band
      const P0 = spanOk(d) ? d.series.filter(p => p[1] > 0) : [], ds = (d.days || []).slice(-(L.st ? 14 : 10)), Y1 = foot - 40, Y0 = Math.max(y + 60, Y1 - (L.st ? 520 : 300));
      if (P0.length) { const t0 = P0[0][0], t1 = P0[P0.length - 1][0], mx = Math.max(...P0.map(p => p[1])) * 1.1, X = t => M + (W - 2 * M) * (t - t0) / ((t1 - t0) || 1), Y = v => Y1 - (Y1 - Y0) * v / mx;
        const g = x.createLinearGradient(0, Y0, 0, Y1); g.addColorStop(0, 'rgba(182,242,58,.28)'); g.addColorStop(1, 'rgba(182,242,58,0)');
        spaced(x, 'VIEWERS OVER TIME', M, Y0 - 24, F(700, 22), C.mute, 3);
        for (const seg of pieces(P0, 120)) { const P = seg.map(p => [X(p[0]), Y(p[1])]); if (P.length === 1) P.push([P[0][0] + 2, P[0][1]]);
          x.beginPath(); smooth(x, P); x.lineTo(P[P.length - 1][0], Y1); x.lineTo(P[0][0], Y1); x.closePath(); x.fillStyle = g; x.fill();
          x.beginPath(); smooth(x, P); x.strokeStyle = C.lime; x.lineWidth = 4; x.stroke(); }
        x.fillStyle = C.line; x.fillRect(M, Y1, W - 2 * M, 2);
      } else if (ds.length > 1) { const mxd = Math.max(...ds.map(z => z.value || 0), 1), sw = (W - 2 * M) / ds.length;
        spaced(x, 'PEAK BY DAY', M, Y0 - 24, F(700, 22), C.mute, 3);
        ds.forEach((z, i) => { const h = Math.max(4, (Y1 - Y0 - 40) * (z.value || 0) / mxd), bx = M + sw * i + sw * .16, best = z.value === mxd;
          rr(x, bx, Y1 - h, sw * .68, h, [5, 5, 0, 0]); x.fillStyle = best ? C.lime : 'rgba(165,139,255,.7)'; x.fill();
          const v = fit(x, short(z.value), sw - 4, 700, 28, 14); T(x, v.t, bx + sw * .34, Y1 - h - 10, v.font, best ? C.lime : C.mute, 'center');
          const lb = fit(x, z.label, sw - 2, 600, 22, 12); T(x, lb.t, bx + sw * .34, Y1 + 30, lb.font, C.dim, 'center'); }); }
    }
    if (it.length && foot - y > (L.sq ? 150 : 190)) {     // the biggest channels, as faces
      const top = foot - (L.st ? 300 : L.sq ? 150 : 200);
      spaced(x, String(d.itemsTitle || 'TOP CHANNELS').toUpperCase(), M, top, F(700, 22), C.mute, 3);
      const cw = (W - 2 * M) / 3, r = L.st ? 58 : L.sq ? 36 : 46;
      it.forEach((s, i) => {
        const X = M + i * cw, cy = top + 30 + r;
        pic(x, ims[i], X + r, cy, r, {c: i ? 'rgba(255,255,255,.25)' : C.lime, w: i ? 2 : 4, gap: 4}, s.name, s.sq);
        const tx = X + 2 * r + 22, tw = cw - 2 * r - 30;
        const nm = fit(x, s.name, tw, 700, L.st ? 36 : 30, 20, false); T(x, nm.t, tx, cy - 6, nm.font, C.ink);
        const vv = fit(x, val(s.value, s.f), tw, 700, L.st ? 46 : 38, 24); T(x, vv.t, tx, cy + vv.s * .9, vv.font, i ? C.ink : C.lime);
        if (s.plat) platDot(x, s.plat, X + 2 * r - 4, cy + r - 6, 9);
      });
    }
    footer(x, L, d);
  }};

  D.bars = {name: 'Top channels', ok: d => items(d).length >= 3, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W} = L; let y = header(x, L, {...d, title: d.itemsTitle || d.title, sub: listSub(d)}, {size: L.sq ? 76 : 88});
    const n = Math.min(L.st ? 7 : L.sq ? 5 : 6, items(d).length), it = items(d).slice(0, n);
    const ims = await Promise.all(it.map(i => SK.img(i.img)));
    const slot = (W - 2 * M) / n, bw = Math.min(118, slot * .62), r = Math.min(46, slot * .3);
    const nameS = nameSize(x, it.map(s => s.name), slot - 12, 2, slot < 150 ? 22 : slot < 190 ? 25 : 28, 18);
    const lab = y + (L.st ? 90 : L.sq ? 50 : 70), base = L.st ? L.H - 500 : L.H - 250 - (it.some(i => i.wr) ? 26 : 0), top = lab + 30 + 22 + 46 + 2 * r + 24, mx = Math.max(...it.map(i => +i.value || 0), 1);
    x.fillStyle = C.line; x.fillRect(M, base, W - 2 * M, 2);
    for (let k = 1; k <= 3; k++) { const gy = base - (base - top) * k / 3; x.setLineDash([3, 9]); x.strokeStyle = 'rgba(255,255,255,.08)'; x.lineWidth = 1; x.beginPath(); x.moveTo(M, gy); x.lineTo(W - M, gy); x.stroke(); x.setLineDash([]); }
    it.forEach((s, i) => {
      const cx = M + slot * i + slot / 2, h = Math.max(10, (base - top) * (+s.value || 0) / mx), bx = cx - bw / 2, by = base - h;
      const g = x.createLinearGradient(0, by, 0, base);
      if (i === 0) { g.addColorStop(0, C.lime); g.addColorStop(1, 'rgba(182,242,58,.35)'); } else { g.addColorStop(0, 'rgba(165,139,255,.95)'); g.addColorStop(1, 'rgba(165,139,255,.22)'); }
      if (i === 0) { x.save(); x.shadowColor = 'rgba(182,242,58,.45)'; x.shadowBlur = 40; }
      rr(x, bx, by, bw, h, [8, 8, 0, 0]); x.fillStyle = g; x.fill(); if (i === 0) x.restore();
      T(x, String(i + 1), cx, base - 18, F(700, 34), i ? 'rgba(11,11,18,.55)' : 'rgba(11,11,18,.7)', 'center');
      const v = fit(x, s.label || val(s.value, s.f || 'short'), slot - 8, 700, n > 5 ? 38 : 46, 24); T(x, v.t, cx, by - 22, v.font, i ? C.ink : C.lime, 'center');
      const fy = by - 22 - v.s - r - 10;
      pic(x, ims[i], cx, fy - (s.sq ? r * .2 : 0), s.sq ? r * .9 : r, {c: i ? 'rgba(255,255,255,.3)' : C.lime, w: i ? 2 : 4, gap: 3}, s.name, s.sq);
      if (s.plat) platDot(x, s.plat, cx + r * .75, fy + r * .75, 8);
      // every name the same size, on up to two lines (owner, 29 Nov: names must read, not everyone knows the logo)
      x.font = B(700, nameS); let nl = nameLines(x, s.name, slot - 12, 2, true);
      if (nl.length > 2) nl = [nl[0], nl.slice(1).join('')].map(l => { while (l.length > 1 && x.measureText(l).width > slot - 12) l = l.slice(0, -2) + '…'; return l; });
      nl.forEach((l, k) => T(x, l, cx, base + 40 + k * (nameS + 4), B(700, nameS), C.ink, 'center'));
      const tg = s.tag || (s.sub ? String(s.sub).split(' · ')[0] : ''); if (tg) { const sb = fit(x, String(tg).toUpperCase(), slot - 12, 600, 19, 13); T(x, sb.t, cx, base + 40 + 2 * (nameS + 4) + 20, sb.font, C.mute, 'center'); }
      if (s.wr) { const w = fit(x, '#' + s.wr + ' WORLD', slot - 12, 700, 20, 13); T(x, w.t, cx, base + 40 + 2 * (nameS + 4) + 20 + (tg ? 26 : 0), w.font, C.lime, 'center'); }
    });
    metricLine(x, L, d, lab);
    footer(x, L, d);
  }};

  D.board = {name: 'Leaderboard', ok: d => items(d).length >= 4, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W} = L; let y = header(x, L, {...d, title: d.itemsTitle || d.title, sub: listSub(d)}, {size: L.sq ? 72 : 84});
    if (d.metric) { y += 48; metricLine(x, L, d, y); }
    const room = (L.st ? L.H - 240 : L.H - 120) - (y + 40), rh0 = L.st ? 72 : L.sq ? 84 : 92;
    const n = Math.min(items(d).length, Math.max(4, Math.floor(room / rh0)), L.st ? 15 : 10), it = items(d).slice(0, n), rh = Math.min(rh0 * 1.25, room / n);
    const ims = await Promise.all(it.map(i => SK.img(i.img))), mx = Math.max(...it.map(i => +i.value || 0), 1);
    y += 30;
    it.forEach((s, i) => {
      const cy = y + rh * i + rh / 2 - 6, r = Math.min(30, rh * .3);
      T(x, String(i + 1).padStart(2, '0'), M, cy + 13, F(700, 38), i < 3 ? RANKC[i] : C.dim);
      pic(x, ims[i], M + 92, cy, s.sq ? r * .95 : r, i < 3 ? {c: RANKC[i], w: 3, gap: 3} : null, s.name, s.sq);
      if (s.plat) platDot(x, s.plat, M + 92 + r * .75, cy + r * .75, 7);
      const tx = M + 92 + r + 24, vW = 260;
      const nm = fit(x, s.name, W - M - vW - tx, 700, 32, 20, false); T(x, nm.t, tx, s.sub || s.wr ? cy - 2 : cy + 11, nm.font, C.ink);
      // the channel's place worldwide in the same list, in lime, ahead of its platform / game line
      const wrT = s.wr ? '#' + s.wr + ' WORLDWIDE' + (s.sub ? ' \u00b7 ' : '') : '';
      x.font = F(700, 21); const ww = wrT ? x.measureText(wrT).width : 0;
      if (wrT) T(x, wrT, tx, cy + 26, F(700, 21), C.lime);
      if (s.sub) { const sb = fit(x, String(s.sub).toUpperCase(), W - M - vW - tx - ww, 600, 21, 15); T(x, sb.t, tx + ww, cy + 26, sb.font, C.mute); }
      const v = fit(x, s.label || val(s.value, s.f), vW, 700, 42, 26); T(x, v.t, W - M, cy + 14, v.font, i ? C.ink : C.lime, 'right');
      const by = y + rh * (i + 1) - 10; x.fillStyle = 'rgba(255,255,255,.07)'; x.fillRect(tx, by, W - M - tx, 3);
      x.fillStyle = i ? 'rgba(165,139,255,.85)' : C.lime; x.fillRect(tx, by, (W - M - tx) * Math.max(.02, (+s.value || 0) / mx), 3);
    });
    footer(x, L, d);
  }};

  // ---------- monthly / tournament recap designs (owner, 1 Dec: "the share cards should look more good as it's for the
  // entire month ... many options and different graphs with streamers names and logos") ----------
  const valT = s => s.label || val(s.value, s.f || 'short');
  D.podium = {name: 'Podium', ok: d => items(d).length >= 3, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W, H} = L; let y = header(x, L, {...d, title: d.itemsTitle || d.title, sub: listSub(d)}, {size: L.sq ? 70 : 82});
    if (d.metric) { y += 48; metricLine(x, L, d, y); }
    const all = items(d), nMax = Math.min(all.length, L.st ? 10 : L.sq ? 3 : 7), it = all.slice(0, nMax);
    const ims = await Promise.all(it.map(i => SK.img(i.img)));
    const rest = it.slice(3), rh = L.st ? 78 : 66, listH = rest.length ? rest.length * rh + 24 : 0;
    const base = (L.st ? H - 250 : H - 116) - listH, cw = (W - 2 * M) / 3;
    const P = Math.max(110, Math.min(L.st ? 330 : 230, (base - y - 330) * .6)), hs = [1, .7, .52];
    const r1 = Math.min(cw * .3, L.st ? 104 : 86);
    [[1, 0], [0, 1], [2, 2]].forEach(([k, pos]) => {
      const s = it[k]; if (!s) return;
      const bh = P * hs[k], bx = M + pos * cw + 10, bw = cw - 20, by = base - bh, c = RANKC[k], r = k ? r1 * .8 : r1;
      const g = x.createLinearGradient(0, by, 0, base); g.addColorStop(0, c); g.addColorStop(1, 'rgba(255,255,255,.04)');
      x.save(); x.globalAlpha = .9; rr(x, bx, by, bw, bh, [10, 10, 0, 0]); x.fillStyle = g; x.fill(); x.restore();
      T(x, String(k + 1), bx + bw / 2, by + Math.min(bh - 16, 96), F(700, Math.min(110, bh * .7)), 'rgba(11,11,18,.62)', 'center');
      const v = fit(x, valT(s), bw, 700, k ? 46 : 56, 26); T(x, v.t, bx + bw / 2, by - 18, v.font, k ? C.ink : C.lime, 'center');
      x.font = B(700, k ? 26 : 30); const nl = nameLines(x, s.name, bw - 6, 2, true).slice(0, 2);
      const ny = by - 18 - v.s - 12 - (nl.length - 1) * 30;
      nl.forEach((l, j) => T(x, l, bx + bw / 2, ny + j * 30, B(700, k ? 26 : 30), C.ink, 'center'));
      const cy = ny - 30 - r - 8;
      if (!k) { x.save(); x.shadowColor = 'rgba(182,242,58,.45)'; x.shadowBlur = 46; }
      pic(x, ims[k], bx + bw / 2, cy, r, {c, w: k ? 4 : 6, gap: 4}, s.name, s.sq); if (!k) x.restore();
      if (s.plat) platDot(x, s.plat, bx + bw / 2 + r * .72, cy + r * .72, 10);
      const tg = s.tag || (s.sub ? String(s.sub).split(' · ')[0] : '');
      if (tg) { const t2 = fit(x, String(tg).toUpperCase(), bw, 600, 19, 13); T(x, t2.t, bx + bw / 2, base + 26, t2.font, C.mute, 'center'); }
    });
    x.fillStyle = C.line; x.fillRect(M, base, W - 2 * M, 2);
    let ly = base + 44;
    rest.forEach((s, i) => {
      const cy = ly + i * rh + rh / 2 - 10, r = Math.min(24, rh * .32);
      T(x, String(i + 4), M + 6, cy + 11, F(700, 32), C.dim);
      pic(x, ims[i + 3], M + 76, cy, r, null, s.name, s.sq); if (s.plat) platDot(x, s.plat, M + 76 + r * .75, cy + r * .75, 6);
      const nm = fit(x, s.name, W - 2 * M - 360, 700, 30, 18, false); T(x, nm.t, M + 76 + r + 20, cy + 10, nm.font, C.ink);
      const v = fit(x, valT(s), 240, 700, 34, 22); T(x, v.t, W - M, cy + 12, v.font, C.ink, 'right');
      x.fillStyle = 'rgba(255,255,255,.06)'; x.fillRect(M, ly + (i + 1) * rh - 12, W - 2 * M, 2);
    });
    footer(x, L, d);
  }};

  // two numbers per channel side by side (peak viewers and hours watched): who drew the biggest crowd vs who held it
  D.duo = {name: 'Peak vs hours', ok: d => items(d).filter(i => i.alt && +i.alt.value > 0).length >= 3, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W, H} = L; let y = header(x, L, {...d, title: d.itemsTitle || d.title, sub: listSub(d)}, {size: L.sq ? 70 : 82});
    const it = items(d).slice(0, L.st ? 9 : L.sq ? 5 : 7), ims = await Promise.all(it.map(i => SK.img(i.img)));
    const a1 = String(d.metric || 'peak viewers').toUpperCase(), a2 = String((it.find(i => i.alt) || {}).alt.label || 'hours watched').toUpperCase();
    y += 52; x.fillStyle = C.lime; x.fillRect(M, y - 16, 16, 16); let lx = M + 26 + spaced(x, a1, M + 26, y, F(700, 22), C.ink, 2.5) + 34;
    x.fillStyle = C.cyan; x.fillRect(lx, y - 16, 16, 16); spaced(x, a2, lx + 26, y, F(700, 22), C.ink, 2.5);
    const top = y + 34, bottom = L.st ? H - 240 : H - 112, rh = (bottom - top) / it.length;
    const m1 = Math.max(...it.map(i => +i.value || 0), 1), m2 = Math.max(...it.map(i => +(i.alt || {}).value || 0), 1);
    const r = Math.min(34, rh * .28), tx = M + 70 + 2 * r + 18, bw = W - M - tx - 170;
    it.forEach((s, i) => {
      const y0 = top + rh * i, cy = y0 + rh / 2;
      T(x, String(i + 1).padStart(2, '0'), M, cy + 12, F(700, 36), i < 3 ? RANKC[i] : C.dim);
      pic(x, ims[i], M + 70 + r, cy, r, i < 3 ? {c: RANKC[i], w: 3, gap: 3} : null, s.name, s.sq); if (s.plat) platDot(x, s.plat, M + 70 + r * 1.75, cy + r * .75, 7);
      const nm = fit(x, s.name, W - M - tx, 700, Math.min(30, rh * .26), 18, false); T(x, nm.t, tx, cy - rh * .14, nm.font, C.ink);
      const bh = Math.max(10, Math.min(20, rh * .13)), b1 = cy + rh * .04, b2 = b1 + bh + 10;
      const w1 = bw * (+s.value || 0) / m1, w2 = bw * (+(s.alt || {}).value || 0) / m2;
      x.fillStyle = 'rgba(255,255,255,.05)'; rr(x, tx, b1, bw, bh, 4); x.fill(); rr(x, tx, b2, bw, bh, 4); x.fill();
      rr(x, tx, b1, Math.max(4, w1), bh, 4); x.fillStyle = C.lime; x.fill();
      rr(x, tx, b2, Math.max(4, w2), bh, 4); x.fillStyle = C.cyan; x.fill();
      const vs = Math.min(34, bh + 14);
      T(x, valT(s), W - M, b1 + bh - 1, F(700, vs), C.lime, 'right');
      if (s.alt) T(x, val(s.alt.value, s.alt.f || 'short'), W - M, b2 + bh + 2, F(700, vs), C.cyan, 'right');
      if (i < it.length - 1) { x.fillStyle = 'rgba(255,255,255,.06)'; x.fillRect(M, y0 + rh - 1, W - 2 * M, 2); }
    });
    footer(x, L, d);
  }};

  // a wall of faces: 3 across, rank, name, number (a carousel slide)
  D.grid = {name: 'Wall', ok: d => items(d).length >= 6, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W, H} = L; let y = header(x, L, {...d, title: d.itemsTitle || d.title, sub: listSub(d)}, {size: L.sq ? 64 : 80});
    if (d.metric) { y += 44; metricLine(x, L, d, y); }
    const cols = 3, rows = L.st ? 4 : L.sq ? 2 : 3, it = items(d).slice(0, cols * rows), nR = Math.ceil(it.length / cols);
    const ims = await Promise.all(it.map(i => SK.img(i.img)));
    const top = y + 34, bottom = L.st ? H - 230 : H - 108, gap = 18, cw = (W - 2 * M - gap * (cols - 1)) / cols, ch = (bottom - top - gap * (nR - 1)) / nR;
    it.forEach((s, i) => {
      const cx0 = M + (i % cols) * (cw + gap), cy0 = top + Math.floor(i / cols) * (ch + gap), hot = i < 3;
      rr(x, cx0, cy0, cw, ch, 14); x.fillStyle = hot ? 'rgba(182,242,58,.07)' : C.card; x.fill(); x.lineWidth = 2; x.strokeStyle = hot ? 'rgba(182,242,58,.35)' : C.line; x.stroke();
      x.font = B(700, 26); const nl = nameLines(x, s.name, cw - 24, 2, true).slice(0, 2), ns = nl.length > 1 ? 23 : 27;
      const vS = Math.min(46, ch * .15), r = Math.max(22, Math.min(cw * .26, (ch - 24 - 30 - nl.length * (ns + 4) - vS - 34) / 2)), pcy = cy0 + 18 + r + 6;
      pic(x, ims[i], cx0 + cw / 2, pcy, r, hot ? {c: RANKC[i], w: 4, gap: 4} : {c: 'rgba(255,255,255,.18)', w: 2, gap: 3}, s.name, s.sq);
      if (s.plat) platDot(x, s.plat, cx0 + cw / 2 + r * .74, pcy + r * .74, 9);
      rr(x, cx0 + 12, cy0 + 12, 46, 34, 6); x.fillStyle = hot ? RANKC[i] : 'rgba(255,255,255,.12)'; x.fill();
      T(x, '#' + (i + 1), cx0 + 35, cy0 + 37, F(700, 24), hot ? '#0b0b12' : C.ink, 'center');
      nl.forEach((l, j) => { const f = fit(x, l, cw - 24, 700, ns, 15, false); T(x, f.t, cx0 + cw / 2, pcy + r + 22 + ns + j * (ns + 4), f.font, C.ink, 'center'); });
      const v = fit(x, valT(s), cw - 24, 700, vS, 22); T(x, v.t, cx0 + cw / 2, cy0 + ch - 20, v.font, hot ? C.lime : C.ink, 'center');
    });
    footer(x, L, d);
  }};

  // the month (or tournament) in one poster: the headline numbers, number one in the spotlight, the next four
  D.recap = {name: 'Recap', ok: d => items(d).length >= 3, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W, H} = L; let y = header(x, L, d, {size: L.sq ? 72 : 88});
    if ((d.stats || []).length) y = statRow(x, L, y + (L.st ? 60 : 34), d.stats.slice(0, 3), {size: L.sq ? 46 : 54});
    const it = items(d).slice(0, 5), ims = await Promise.all(it.map(i => SK.img(i.img))), s = it[0];
    const bottom = L.st ? H - 240 : H - 110, stripH = L.sq ? 0 : L.st ? 300 : 230, spotTop = y + (L.st ? 50 : 26), spotBot = bottom - stripH - 20;
    const r = Math.max(48, Math.min(L.st ? 130 : 96, (spotBot - spotTop) * .36)), cx = M + r + 12, cy = (spotTop + spotBot) / 2;
    rr(x, M - 12, spotTop, W - 2 * M + 24, spotBot - spotTop, 18); x.fillStyle = 'rgba(182,242,58,.06)'; x.fill(); x.lineWidth = 2; x.strokeStyle = 'rgba(182,242,58,.32)'; x.stroke();
    x.save(); x.shadowColor = 'rgba(182,242,58,.5)'; x.shadowBlur = 50; pic(x, ims[0], cx + 12, cy, r, {c: C.lime, w: 6, gap: 5}, s.name, s.sq); x.restore();
    if (s.plat) platDot(x, s.plat, cx + 12 + r * .74, cy + r * .74, 12);
    const tx = cx + r + 52, tw = W - M - tx, room = spotBot - spotTop - 40, k = Math.min(1, room / (L.st ? 330 : 250));
    const lS = 24 * Math.max(.75, k), nS = (L.st ? 64 : 52) * k, vS = (L.st ? 128 : 100) * k, aS = 26 * Math.max(.75, k);
    const blockH = lS + 12 + nS + 10 + vS * .86 + (s.alt ? 12 + aS : 0); let ty = cy - blockH / 2 + lS;
    spaced(x, '#1 ' + String(d.metric ? 'BY ' + d.metric : '').toUpperCase(), tx, ty, F(700, lS), C.lime, 3);
    const nm = fit(x, s.name, tw, 700, nS, 22, false); ty += 12 + nm.s; T(x, nm.t, tx, ty, nm.font, C.ink);
    const v = fit(x, valT(s), tw, 700, vS, 36); ty += 10 + v.s * .86; x.save(); x.shadowColor = 'rgba(182,242,58,.3)'; x.shadowBlur = 40; T(x, v.t, tx - 4, ty, v.font, C.lime); x.restore();
    if (s.alt) { const a = fit(x, val(s.alt.value, s.alt.f || 'short') + ' ' + (s.alt.label || ''), tw, 600, aS, 15, false); ty += 12 + a.s; T(x, a.t, tx, ty, a.font, C.mute); }
    if (stripH) {
      const rest = it.slice(1), sw = (W - 2 * M) / Math.max(1, rest.length), rr2 = Math.min(44, sw * .22), sy = bottom - stripH + 20;
      spaced(x, 'NEXT UP', M, sy, F(700, 20), C.mute, 3);
      rest.forEach((q, i) => {
        const qx = M + sw * i + sw / 2, qy = sy + 30 + rr2;
        pic(x, ims[i + 1], qx, qy, rr2, {c: RANKC[i + 1] || 'rgba(255,255,255,.25)', w: 3, gap: 3}, q.name, q.sq);
        T(x, '#' + (i + 2), qx - rr2 - 4, qy - rr2 + 6, F(700, 24), RANKC[i + 1] || C.mute, 'right');
        const qn = fit(x, q.name, sw - 14, 700, 24, 15, false); T(x, qn.t, qx, qy + rr2 + 36, qn.font, C.ink, 'center');
        const qv = fit(x, valT(q), sw - 14, 700, 34, 18); T(x, qv.t, qx, qy + rr2 + 36 + qv.s + 8, qv.font, C.ink, 'center');
      });
    }
    footer(x, L, d);
  }};

  const smooth = (x, P) => { x.moveTo(P[0][0], P[0][1]); for (let i = 1; i < P.length; i++) { const a = P[i - 1], b = P[i], cx = (a[0] + b[0]) / 2; x.bezierCurveTo(cx, a[1], cx, b[1], b[0], b[1]); } };
  // a series cut where the readings stop (off air between days), each piece thinned to its highest reading per slot
  const pieces = (P0, slots) => {
    const t0 = P0[0][0], t1 = P0[P0.length - 1][0], st = P0.slice(1).map((p, i) => p[0] - P0[i][0]).sort((a, b) => a - b), med = st[st.length >> 1] || 60;
    const gap = Math.max(1800, med * 15), w = Math.max(1, (t1 - t0) / slots), out = [];
    let cur = [], bk = null;
    P0.forEach((p, i) => {
      if (i && p[0] - P0[i - 1][0] > gap) { if (bk) cur.push(bk); if (cur.length) out.push(cur); cur = []; bk = null; }
      const k = Math.floor((p[0] - t0) / w);
      if (bk && bk.k === k) { if (p[1] > bk[1]) { bk[0] = p[0]; bk[1] = p[1]; } } else { if (bk) cur.push(bk); bk = [p[0], p[1]]; bk.k = k; }
    });
    if (bk) cur.push(bk); if (cur.length) out.push(cur);
    return out;
  };
  const spanOk = d => { const P = (d.series || []).filter(p => p[1] > 0); return P.length > 4 && P[P.length - 1][0] - P[0][0] >= 1500; };   // 25 minutes: Scout's 51-minute stream had no viewer line (1 Jan)
  D.curve = {name: 'Viewer line', ok: d => spanOk(d) || (d.days || []).length > 2, async draw(x, L, d) {
    await bgDark(x, L, d);
    const {M, W} = L, av = d.avatar ? await SK.img(d.avatar) : null, ar = L.sq ? 58 : 66;
    let y = header(x, L, d, {size: L.sq ? 76 : 88, rightPad: 0, lines: av ? 1 : 2, titlePad: av ? 2 * ar + 30 : 0});
    if (av) face(x, av, W - M - ar, L.top + ar, ar, {c: C.lime, w: 4, gap: 5}, d.title);
    const hv = d.hero && d.hero.value; y += L.st ? 120 : L.sq ? 50 : 80;
    if (hv) { spaced(x, String(d.hero.label || 'PEAK VIEWERS').toUpperCase(), M, y, F(700, 24), C.lime, 4);
      const b = fit(x, val(hv, d.hero.f), W - 2 * M, 700, L.st ? 190 : L.sq ? 120 : 150, 80); T(x, b.t, M - 5, y + b.s * .9, b.font, C.ink); y += b.s * .9 + 20; }
    const P0 = spanOk(d) ? (d.series || []).filter(p => p[1] > 0) : [], days = d.days || [];
    const bottom = L.st ? L.H - 330 : L.H - 120, daysH = days.length > 1 && P0.length ? (L.sq ? 0 : 190) : 0,
      st4 = !daysH && P0.length ? (d.stats || []).filter(z => z && z.value).slice(0, 4) : [], statH = st4.length > 1 ? (L.sq ? 130 : 170) : 0;
    const X0 = M, X1 = W - M - 92, Y0 = y + 40, Y1 = bottom - daysH - statH - 70;
    if (P0.length && Y1 - Y0 > 160) {
      const t0 = P0[0][0], t1 = P0[P0.length - 1][0], mx = Math.max(...P0.map(p => p[1])) * 1.18;
      const X = t => X0 + (X1 - X0) * (t - t0) / ((t1 - t0) || 1), Y = v => Y1 - (Y1 - Y0) * v / mx;
      for (let k = 0; k <= 4; k++) { const v = mx * k / 4, gy = Y(v); x.strokeStyle = 'rgba(255,255,255,.07)'; x.lineWidth = 1; x.beginPath(); x.moveTo(X0, gy); x.lineTo(X1, gy); x.stroke(); if (k) T(x, short(v), X1 + 14, gy + 8, F(600, 22), C.dim); }
      const g = x.createLinearGradient(0, Y0, 0, Y1); g.addColorStop(0, 'rgba(182,242,58,.32)'); g.addColorStop(1, 'rgba(182,242,58,0)');
      for (const seg of pieces(P0, 150)) {
        const P = seg.map(p => [X(p[0]), Y(p[1])]); if (P.length === 1) P.push([P[0][0] + 2, P[0][1]]);
        x.beginPath(); smooth(x, P); x.lineTo(P[P.length - 1][0], Y1); x.lineTo(P[0][0], Y1); x.closePath(); x.fillStyle = g; x.fill();
        x.save(); x.shadowColor = 'rgba(182,242,58,.6)'; x.shadowBlur = 18; x.beginPath(); smooth(x, P); x.strokeStyle = C.lime; x.lineWidth = 4; x.lineJoin = 'round'; x.stroke(); x.restore();
      }
      const pk = P0.reduce((a, p) => (p[1] > a[1] ? p : a), P0[0]), px = X(pk[0]), py = Y(pk[1]);
      x.setLineDash([5, 8]); x.strokeStyle = 'rgba(255,255,255,.35)'; x.lineWidth = 2; x.beginPath(); x.moveTo(px, py); x.lineTo(px, Y1); x.stroke(); x.setLineDash([]);
      x.beginPath(); x.arc(px, py, 12, 0, Math.PI * 2); x.fillStyle = C.bg; x.fill(); x.lineWidth = 5; x.strokeStyle = C.lime; x.stroke();
      const tz = (d.tz || {}).tz, multi = t1 - t0 > 86400 * 1.2;
      const fmtT = t => new Date(t * 1000).toLocaleString(LOC, {timeZone: tz, hour: 'numeric', minute: '2-digit'}).toLowerCase();
      const fmtD = t => new Date(t * 1000).toLocaleDateString(LOC, {timeZone: tz, day: 'numeric', month: 'short'});
      const same = typeof hv === 'number' && Math.abs(pk[1] - hv) / hv < .01;
      const lab = (same ? 'PEAK ' : '') + short(pk[1]) + (same ? '' : ' · ' + (multi ? fmtD(pk[0]) : fmtT(pk[0])).toUpperCase());
      x.font = F(700, 30); const lw = x.measureText(lab).width + 28, lx = Math.min(Math.max(px - lw / 2, X0), X1 - lw);
      rr(x, lx, py - 70, lw, 44, 4); x.fillStyle = C.lime; x.fill(); T(x, lab, lx + lw / 2, py - 37, F(700, 30), '#0b0b12', 'center');
      const ticks = []; for (let k = 0; k < 5; k++) { const t = t0 + (t1 - t0) * k / 4, s0 = multi ? fmtD(t) : fmtT(t); if (!ticks.some(z => z[1] === s0)) ticks.push([t, s0]); }
      ticks.forEach(([t, s0], k) => T(x, s0, X(t), Y1 + 36, F(600, 23), C.mute, k === 0 ? 'left' : t === t1 || k === ticks.length - 1 && X(t) > X1 - 60 ? 'right' : 'center'));
    }
    if (statH) statRow(x, L, bottom - statH + 20, st4);      // one stream: its other numbers under the line
    const db = daysH ? bottom - daysH + 10 : P0.length ? 0 : Y0;
    if (days.length > 1 && db && !statH) {     // peak by day, as bars
      const DY0 = db + 30, DY1 = bottom - 46, ds = days.slice(-(L.st ? 14 : 10)), mxd = Math.max(...ds.map(z => z.value || 0), 1), sw = (W - 2 * M) / ds.length;
      spaced(x, 'PEAK BY DAY', M, db, F(700, 22), C.mute, 3);
      ds.forEach((z, i) => { const h = Math.max(4, (DY1 - DY0 - 30) * (z.value || 0) / mxd), bx = M + sw * i + sw * .18, top = DY1 - h; const best = z.value === mxd;
        rr(x, bx, top, sw * .64, h, [4, 4, 0, 0]); x.fillStyle = best ? C.lime : 'rgba(165,139,255,.7)'; x.fill();
        const v = fit(x, short(z.value), sw - 4, 700, daysH ? 22 : 30, 14); T(x, v.t, bx + sw * .32, top - 8, v.font, best ? C.lime : C.mute, 'center');
        const lb = fit(x, z.label, sw - 2, 600, daysH ? 19 : 24, 12); T(x, lb.t, bx + sw * .32, DY1 + 26, lb.font, C.dim, 'center'); });
    }
    footer(x, L, d);
  }};

  const ICON = {    // small line icons for the number tiles (24 x 24 grid)
    eye: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z',
    clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.5 2',
    live: 'M5.5 18.5a9 9 0 0 1 0-13M18.5 5.5a9 9 0 0 1 0 13M8.6 15.4a4.6 4.6 0 0 1 0-6.8M15.4 8.6a4.6 4.6 0 0 1 0 6.8M12 13.2a1.2 1.2 0 1 0 0-2.4 1.2 1.2 0 0 0 0 2.4z',
    users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1M16 3.5a4 4 0 0 1 0 7.5M22 21v-1a6 6 0 0 0-4-5.6',
    trend: 'M3 17l6-6 4 4 8-8M15 7h6v6', trophy: 'M7 4h10v5a5 5 0 0 1-10 0zM7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3M12 14v4M8 21h8M9 18h6',
    play: 'M6 4l14 8-14 8z'};
  const icon = (x, k, X, Y, s, c) => { if (!ICON[k] || typeof Path2D === 'undefined') return; x.save(); x.translate(X, Y); x.scale(s / 24, s / 24); x.strokeStyle = c; x.lineWidth = 1.9; x.lineCap = 'round'; x.lineJoin = 'round'; x.stroke(new Path2D(ICON[k])); x.restore(); };
  D.tiles = {name: 'Numbers', ok: d => (d.stats || []).length >= 3, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W} = L; let y = header(x, L, d, {size: L.sq ? 76 : 90}) + (L.st ? 110 : L.sq ? 44 : 70);
    const S = (d.hero && d.hero.value ? [{label: d.hero.label || 'Peak viewers', value: d.hero.value, f: d.hero.f, icon: 'eye'}] : []).concat(d.stats || []);
    const big = S.slice(0, 3), rest = S.slice(3, 7), cols = [C.lime, C.purple, C.cyan], tw = (W - 2 * M - 2 * 18) / 3;
    const hasSplit = (d.split || []).filter(z => z.value > 0).length > 1, free = (L.st ? L.H - 330 : L.H - 120) - y - (hasSplit ? (L.sq ? 0 : 190) : 0) - (rest.length ? 18 : 0);
    const th = Math.max(L.sq ? 220 : 280, Math.min(L.st ? 720 : 460, free * (rest.length ? .62 : 1)));
    big.forEach((s, i) => {
      const X = M + i * (tw + 18); rr(x, X, y, tw, th, 10); x.fillStyle = cols[i]; x.fill();
      x.save(); rr(x, X, y, tw, th, 10); x.clip(); grain(x, W, L.H, .10, 'multiply'); x.restore();
      icon(x, s.icon || ['eye', 'clock', 'live'][i], X + 26, y + 26, L.sq ? 40 : 54, '#0b0b12');
      const v = fit(x, val(s.value, s.f || (i ? 'short' : 'full')), tw - 44, 700, th > 380 ? 110 : L.sq ? 64 : 86, 34);
      T(x, v.t, X + 24, y + th - (L.sq ? 70 : 86), v.font, '#0b0b12');
      const lb = wrap((x.font = F(700, 22), x), String(s.label).toUpperCase(), tw - 44, 2);
      lb.forEach((l, k) => spaced(x, l, X + 24, y + th - (L.sq ? 38 : 50) + k * 24, F(700, 21), 'rgba(11,11,18,.72)', 1.5));
    });
    y += th + 18;
    if (rest.length) {
      const n = rest.length, cw = (W - 2 * M - (n - 1) * 18) / n, ch = Math.max(L.sq ? 120 : 150, Math.min(L.st ? 300 : 230, free - th - 18));
      rest.forEach((s, i) => { const X = M + i * (cw + 18); rr(x, X, y, cw, ch, 10); x.fillStyle = C.card; x.fill(); x.strokeStyle = C.line; x.lineWidth = 2; x.stroke();
        spaced(x, String(s.label).toUpperCase(), X + 22, y + 40, F(600, 19), C.mute, 2);
        const v = fit(x, val(s.value, s.f), cw - 40, 700, ch > 200 ? 84 : 56, 28); T(x, v.t, X + 20, y + ch - 30, v.font, s.c || C.ink); });
      y += ch + 18;
    }
    const sp = splitOf(d), bottom = L.st ? L.H - 330 : L.H - 120;
    if (sp.length > 1 && bottom - y > 150) {     // the platform (or language) split, one stacked bar
      y += L.st ? 70 : 34; spaced(x, String(d.splitTitle || 'BY PLATFORM').toUpperCase(), M, y, F(700, 22), C.mute, 3); y += 26;
      const tot = sp.reduce((a, s) => a + s.value, 0) || 1; let X = M; const bh = 26;
      sp.forEach((s, i) => { const w = (W - 2 * M) * s.value / tot; x.fillStyle = s.c || (PLAT[s.key] || [])[1] || [C.lime, C.purple, C.cyan, C.orange, C.pink][i % 5]; x.fillRect(X, y, Math.max(2, w - 3), bh); X += w; });
      y += bh + 40; let lx = M;
      sp.slice(0, 5).forEach((s, i) => { const t = `${s.name} ${Math.round(100 * s.value / tot)}%`; x.font = F(600, 26); const w = x.measureText(t).width;
        if (lx + w + 30 > W - M) return; x.fillStyle = s.c || (PLAT[s.key] || [])[1] || [C.lime, C.purple, C.cyan, C.orange, C.pink][i % 5]; x.fillRect(lx, y - 18, 14, 14); T(x, t, lx + 22, y - 3, F(600, 26), C.ink); lx += w + 52; });
    }
    footer(x, L, d);
  }};

  D.split = {name: 'Split', ok: d => (d.split || []).filter(s => s.value > 0).length >= 2, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W} = L; let y = header(x, L, {...d, title: d.splitTitle || d.title, sub: d.splitTitle ? d.title : d.sub}, {size: L.sq ? 72 : 86});
    const sp = splitOf(d), tot = sp.reduce((a, s) => a + s.value, 0) || 1;
    const colr = (s, i) => s.c || (PLAT[s.key] || [])[1] || [C.lime, C.purple, C.cyan, C.orange, C.pink, C.gold][i % 6];
    const side = L.sq, bottom = L.st ? L.H - 330 : L.H - 120, rowH0 = L.st ? 104 : side ? 70 : 78;
    const R = side ? 190 : Math.min(L.st ? 300 : 250, (bottom - y - 90 - sp.length * rowH0 - 40) / 2), cx = side ? M + R + 10 : W / 2, cy = side ? y + 70 + R : y + 60 + R;
    let a = -Math.PI / 2;
    sp.forEach((s, i) => { const da = Math.PI * 2 * s.value / tot, g = sp.length > 1 ? Math.min(.012, da / 4) : 0;
      x.beginPath(); x.arc(cx, cy, R, a + g, a + da - g); x.arc(cx, cy, R * .64, a + da - g, a + g, true); x.closePath(); x.fillStyle = colr(s, i); x.fill(); a += da; });
    const tv = fit(x, val(d.splitTotal != null ? d.splitTotal : tot, d.splitF || 'short'), R * 1.1, 700, R * .42, 30); T(x, tv.t, cx, cy + tv.s * .3, tv.font, C.ink, 'center');
    if (d.splitLabel) spaced(x, String(d.splitLabel).toUpperCase(), cx, cy + tv.s * .3 + 40, F(700, 20), C.mute, 2.5, 'center');
    let lx = side ? cx + R + 70 : M, ly = side ? cy - R + 40 : cy + R + 90; const lw = side ? W - M - lx : W - 2 * M, rowH = rowH0;
    sp.forEach((s, i) => { const yy = ly + i * rowH; x.fillStyle = colr(s, i); x.fillRect(lx, yy - 26, 18, 18);
      const nm = fit(x, s.name, lw - 190, 700, L.st ? 40 : 34, 20, false); T(x, nm.t, lx + 32, yy - 8, nm.font, C.ink);
      T(x, Math.round(100 * s.value / tot) + '%', lx + lw, yy - 6, F(700, L.st ? 48 : 40), colr(s, i), 'right');
      T(x, val(s.value, d.splitF || 'short') + (d.splitUnit ? ' ' + d.splitUnit : ''), lx + 32, yy + 24, F(600, 22), C.mute);
      x.fillStyle = C.line; x.fillRect(lx, yy + 40, lw, 2); });
    footer(x, L, d);
  }};

  D.badge = {name: 'Achievement', ok: d => d.badge && (d.badge.rank || d.badge.value), async draw(x, L, d) {
    const b = d.badge, {M, W, H} = L;
    await bgDark(x, L, d, {img: b.avatar || d.avatar || null});
    const im = await SK.img(b.avatar || d.avatar);
    const r = L.st ? 190 : L.sq ? 100 : 150, blockH = r + 50 + (b.rank ? (L.sq ? 160 : 200) : 90) + (b.line ? (L.sq ? 64 : 84) : 0) + (L.sq ? 50 : 64) + (b.scope ? (L.sq ? 60 : 86) : 0) + (b.wr ? (L.sq ? 44 : 56) : 0) + (b.value != null ? (L.st ? 150 : L.sq ? 90 : 120) * .8 + 46 : 0);
    const cx = W / 2, cy = Math.max(L.top + 60 + r + 50, (L.top + 50 + (L.st ? L.H - 330 : L.H - 120)) / 2 - blockH / 2 + r + 50);
    // a seal: tick marks round the picture, a lime ring, the rank on a ribbon
    for (let k = 0; k < 72; k++) { const a = k / 72 * Math.PI * 2, r1 = r + 26, r2 = r + (k % 6 === 0 ? 50 : 38);
      x.beginPath(); x.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); x.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2); x.strokeStyle = k % 6 === 0 ? C.lime : 'rgba(182,242,58,.35)'; x.lineWidth = k % 6 === 0 ? 4 : 2; x.stroke(); }
    x.save(); x.shadowColor = 'rgba(182,242,58,.5)'; x.shadowBlur = 60; face(x, im, cx, cy, r, {c: C.lime, w: 7, gap: 6}, b.name || d.title); x.restore();
    if (b.rank) {
      const rt = '#' + b.rank; x.font = F(700, L.sq ? 74 : 92); const rw = x.measureText(rt).width + 60, ry = cy + r + 22;
      x.beginPath(); x.moveTo(cx - rw / 2 - 26, ry); x.lineTo(cx + rw / 2 + 26, ry); x.lineTo(cx + rw / 2, ry + (L.sq ? 48 : 58)); x.lineTo(cx + rw / 2 + 26, ry + (L.sq ? 96 : 116)); x.lineTo(cx - rw / 2 - 26, ry + (L.sq ? 96 : 116)); x.lineTo(cx - rw / 2, ry + (L.sq ? 48 : 58)); x.closePath();
      x.fillStyle = b.rank <= 3 ? RANKC[b.rank - 1] : C.lime; x.fill();
      T(x, rt, cx, ry + (L.sq ? 80 : 96), F(700, L.sq ? 74 : 92), '#0b0b12', 'center');
    }
    let y = cy + r + (b.rank ? (L.sq ? 160 : 200) : 90);
    if (b.line) { spaced(x, String(b.line).toUpperCase(), cx, y, F(700, L.sq ? 24 : 28), C.lime, 5, 'center'); y += L.sq ? 18 : 24; }
    const nm = fit(x, String(b.name || d.title || '').toUpperCase(), W - 2 * M, 700, L.st ? 120 : L.sq ? 80 : 104, 48); y += nm.s * .82; T(x, nm.t, cx, y, nm.font, C.ink, 'center');
    y += L.sq ? 50 : 64;
    if (b.scope) { const sc = fit(x, String(b.scope).toUpperCase(), W - 2 * M, 600, 30, 20); T(x, sc.t, cx, y, sc.font, C.mute, 'center'); y += L.sq ? 60 : 86; }
    if (b.wr) { spaced(x, '#' + b.wr + ' WORLDWIDE', cx, y - (L.sq ? 20 : 30), F(700, L.sq ? 24 : 28), C.lime, 4, 'center'); y += L.sq ? 44 : 56; }
    if (b.value != null) {
      const v = fit(x, val(b.value, b.f), W - 2 * M, 700, L.st ? 150 : L.sq ? 90 : 120, 50);
      x.save(); x.shadowColor = 'rgba(182,242,58,.25)'; x.shadowBlur = 40; T(x, v.t, cx, y + v.s * .8, v.font, C.ink, 'center'); x.restore();
      y += v.s * .8 + 46; if (b.metric) spaced(x, String(b.metric).toUpperCase(), cx, y, F(700, 24), C.mute, 4, 'center');
    }
    if (b.plat && PLAT[b.plat]) { const t = PLAT[b.plat][0].toUpperCase(), w = spacedW(x, t, F(700, 20), 2.5) + 32; pill(x, cx - w / 2, L.top, t, {line: PLAT[b.plat][1], fg: PLAT[b.plat][1], h: 38, size: 20}); }
    footer(x, L, d);
  }};

  D.versus = {name: 'Versus', ok: d => d.vs && (d.vs.sides || []).length >= 2 && (d.vs.rows || []).length >= 2, async draw(x, L, d) {
    await bgDark(x, L, d, {noArt: true});
    const {M, W} = L, S = d.vs.sides.slice(0, 4), n = S.length, R0 = d.vs.rows.slice(0, L.sq ? 4 : L.st ? 7 : 5);
    let y = header(x, L, d, {size: L.sq ? 70 : 84});
    const ims = await Promise.all(S.map(s => SK.img(s.img))), cols = [C.lime, C.purple, C.cyan, C.orange];
    const cw = (W - 2 * M) / n, r = L.st ? 110 : L.sq ? 56 : n > 2 ? 58 : 70;
    y += L.st ? 120 : L.sq ? 34 : 50;
    const cy = y + r;
    S.forEach((s, i) => { const cx = M + cw * i + cw / 2;
      x.save(); x.shadowColor = cols[i]; x.shadowBlur = 36; face(x, ims[i], cx, cy, r, {c: s.c || cols[i], w: 5, gap: 5}, s.name); x.restore();
      if (s.plat) platDot(x, s.plat, cx + r * .74, cy + r * .74, 11);
      const nm = fit(x, String(s.name).toUpperCase(), cw - 16, 700, n > 2 ? 34 : L.st ? 50 : 42, 20); T(x, nm.t, cx, cy + r + 54, nm.font, C.ink, 'center');
      if (s.sub) { const sb = fit(x, String(s.sub).toUpperCase(), cw - 16, 600, 20, 14); T(x, sb.t, cx, cy + r + 84, sb.font, C.mute, 'center'); } });
    if (n === 2) { const vw = 76; rr(x, W / 2 - vw / 2, cy - 30, vw, 60, 30); x.fillStyle = '#0b0b12'; x.fill(); x.lineWidth = 2; x.strokeStyle = 'rgba(255,255,255,.25)'; x.stroke(); T(x, 'VS', W / 2, cy + 12, F(700, 34), C.ink, 'center'); }
    y = cy + r + (L.sq ? 106 : 120);
    const bottom = L.st ? L.H - 330 : L.H - 110, maxRows = Math.max(2, Math.floor((bottom - y) / (L.sq ? 96 : 112)));
    const R1 = R0.slice(0, maxRows), rh = Math.min(L.st ? 190 : 150, (bottom - y) / R1.length);
    if (L.st) y += Math.max(0, (bottom - y - rh * R1.length) / 2);
    const ns = Math.max(34, Math.min(L.st ? 80 : 64, rh - 58));
    R1.forEach((row, k) => {
      const Y = y + k * rh, vals = row.values.map(v => (v == null || v === '' ? null : v)), nums = vals.filter(v => typeof v === 'number');
      const best = nums.length > 1 ? (row.low ? Math.min(...nums) : Math.max(...nums)) : null, mx = Math.max(...nums.map(Math.abs), 1);
      x.fillStyle = C.line; x.fillRect(M, Y, W - 2 * M, 2);
      spaced(x, String(row.label).toUpperCase(), W / 2, Y + 30, F(700, 20), C.mute, 3, 'center');
      const base = Y + 30 + 10 + ns * .84;
      vals.forEach((v, i) => { const cx = M + cw * i + cw / 2, win = best != null && v === best;
        const t = fit(x, v == null ? '-' : row.fm ? row.fm(v) : val(v, row.f), cw - 70, 700, ns, 26);
        T(x, t.t, cx, base, t.font, win ? C.lime : v == null ? C.dim : C.ink, 'center');
        if (win) { x.font = t.font; const tw = x.measureText(t.t).width; x.beginPath(); x.arc(cx + tw / 2 + 18, base - t.s * .36, 7, 0, Math.PI * 2); x.fillStyle = C.lime; x.fill(); }
        if (typeof v === 'number' && !row.low && nums.length > 1 && base + 16 < Y + rh - 4) { const bw = (cw - 80) * Math.max(.04, Math.abs(v) / mx); x.fillStyle = win ? C.lime : 'rgba(165,139,255,.55)'; x.fillRect(cx - bw / 2, base + 14, bw, 4); } });
    });
    footer(x, L, d);
  }};

  // All in one (owner, 29 Nov: "in story its eating a lot of space ... give an option with all the achievements together
  // in one story ... and give an option for the users to add whatever they like"): the channel's face and name, then
  // the numbers and ranks picked in the studio (d.mix [{label, value, f, rank, on}]), as tiles that fill the card.
  const MIXMAX = {story: 10, post: 6, square: 4};
  D.mix = {name: 'All in one', ok: d => (d.mix || []).filter(m => m.on !== false).length >= 2, async draw(x, L, d) {
    const {M, W, H} = L, fm = L.st ? 'story' : L.sq ? 'square' : 'post', P = d.mix.filter(m => m.on !== false).slice(0, MIXMAX[fm]);
    await bgDark(x, L, d, {img: d.avatar || null});
    const im = await SK.img(d.avatar);
    let y = L.top;
    if (d.plat && PLAT[d.plat]) { const t = PLAT[d.plat][0].toUpperCase(), w = spacedW(x, t, F(700, 20), 2.5) + 32; pill(x, W / 2 - w / 2, y, t, {line: PLAT[d.plat][1], fg: PLAT[d.plat][1], h: 38, size: 20}); }
    const r = L.st ? 112 : L.sq ? 58 : 78; y += 38 + (L.sq ? 22 : 34) + r;
    x.save(); x.shadowColor = 'rgba(182,242,58,.45)'; x.shadowBlur = 50; face(x, im, W / 2, y, r, {c: C.lime, w: 6, gap: 5}, d.title); x.restore();
    y += r + (L.sq ? 62 : L.st ? 118 : 92);
    const nm = fit(x, String(d.title || '').toUpperCase(), W - 2 * M, 700, L.st ? 96 : L.sq ? 60 : 78, 36); T(x, nm.t, W / 2, y, nm.font, C.ink, 'center');
    y += L.sq ? 30 : 40;
    if (d.sub) { const sb = fit(x, String(d.sub).toUpperCase(), W - 2 * M, 600, 26, 18); T(x, sb.t, W / 2, y, sb.font, C.mute, 'center'); }
    y += L.sq ? 26 : 40;
    const bottom = L.st ? H - 250 : H - 112, cols = 2, rows = Math.ceil(P.length / cols), gap = L.sq ? 12 : 16;
    const cap = L.st ? (rows <= 2 ? 270 : 215) : L.sq ? 150 : (rows <= 2 ? 230 : 196);
    const tw = (W - 2 * M - gap) / cols, th = Math.max(96, Math.min(cap, (bottom - y - gap * (rows - 1)) / rows));
    y += Math.max(0, (bottom - y - (th * rows + gap * (rows - 1))) / 2);           // the tiles sit in the middle of the space left
    P.forEach((m, i) => {
      const last = i === P.length - 1 && P.length % 2, w = last ? W - 2 * M : tw;            // an odd last tile spans the row
      const X = M + (i % cols) * (tw + gap), Y = y + Math.floor(i / cols) * (th + gap);
      rr(x, X, Y, w, th, 14); x.fillStyle = m.rank ? 'rgba(182,242,58,.07)' : 'rgba(255,255,255,.045)'; x.fill();
      x.lineWidth = 1.5; x.strokeStyle = m.rank ? 'rgba(182,242,58,.5)' : 'rgba(255,255,255,.1)'; x.stroke();
      const big = m.rank ? '#' + full(m.rank) : val(m.value, m.f), vs = Math.min(th * .4, L.st ? 104 : L.sq ? 52 : 74);
      const v = fit(x, big, w - 40, 700, vs, 26), ls = L.sq ? 17 : L.st ? 22 : 20; x.font = F(700, ls);
      const ll = wrap(x, String(m.label || '').toUpperCase(), w - 40, 2), bh = v.s * .84 + 12 + ll.length * (ls + 4), oy = Y + Math.max(16, (th - bh) / 2);
      T(x, v.t, X + 22, oy + v.s * .84, v.font, m.rank ? C.lime : C.ink);            // number and label centred in the tile
      ll.forEach((l, k) => T(x, l, X + 22, oy + v.s * .84 + 12 + ls + k * (ls + 4), F(700, ls), m.rank ? C.ink : C.mute));
    });
    footer(x, L, d);
  }};
  SK.designs = D;

  // ---------- rendering ----------
  let FONTS = null;
  const fontsReady = () => FONTS || (FONTS = Promise.all(['700 40px "Barlow Condensed"', '600 40px "Barlow Condensed"', '500 40px "Barlow Condensed"', '700 40px "Barlow"', '600 40px "Barlow"', '500 40px "Barlow"']
    .map(f => document.fonts && document.fonts.load ? document.fonts.load(f).catch(() => 0) : 0)).then(() => document.fonts && document.fonts.ready));
  SK.render = async (id, d, fmt, scale) => {
    await fontsReady(); LOC = d.loc || 'en-US';
    const L = layout(fmt), c = document.createElement('canvas'), s = scale || 2; c.width = L.W * s; c.height = L.H * s;
    const x = c.getContext('2d'); x.scale(s, s); x.imageSmoothingQuality = 'high';
    if (D[id]) await D[id].draw(x, L, d); return c;
  };
  const blobOf = c => new Promise(r => { try { c.toBlob(b => r(b), 'image/png'); } catch (e) { r(null); } });

  // ---------- the studio ----------
  const CSS = `#skm{position:fixed;inset:0;z-index:9999;background:rgba(4,3,10,.9);display:none;font:15px "Barlow",system-ui,sans-serif;color:#eeeef5;-webkit-tap-highlight-color:transparent}
#skm .bx{position:absolute;inset:0;display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:0;max-width:1180px;margin:auto;max-height:100%}
#skm .pv{display:flex;align-items:center;justify-content:center;padding:18px;min-height:0;position:relative}
#skm .pv img{max-width:100%;max-height:calc(100vh - 36px);object-fit:contain;box-shadow:0 20px 60px rgba(0,0,0,.6);border:1px solid #262636;background:#0b0b12}
#skm .pv .ld{position:absolute;font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.1em;color:#8d8ca3}
#skm .sd{background:#101019;border-left:1px solid #262636;display:flex;flex-direction:column;min-height:0}
#skm .hd{display:flex;align-items:center;gap:10px;padding:14px 16px;border-bottom:1px solid #262636}#skm .hd b{font:700 20px "Barlow Condensed",sans-serif;letter-spacing:.06em}
#skm .hd span{color:#8d8ca3;font-size:13px;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#skm .x{background:none;border:1px solid #262636;color:#eeeef5;width:34px;height:34px;font-size:18px;cursor:pointer}
#skm .fm{display:flex;gap:6px;padding:12px 16px 4px}#skm .fm button{flex:1;background:none;border:1px solid #262636;color:#9a99b0;font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.07em;padding:8px 4px;cursor:pointer}
#skm .fm button.on{background:#b6f23a;border-color:#b6f23a;color:#0b0b12}
#skm .gl{padding:10px 16px 4px;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.1em;color:#8d8ca3}#skm .gl span{color:#b6f23a;margin-left:6px}
#skm .ch{display:flex;flex-wrap:wrap;gap:6px;padding:4px 16px 8px;max-height:30vh;overflow-y:auto}
#skm .ch button{background:none;border:1px solid #2e2e40;color:#a9a8be;font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:7px 10px;border-radius:999px;cursor:pointer;text-align:left}
#skm .ch button.on{background:#b6f23a;border-color:#b6f23a;color:#0b0b12}#skm .ch button.full{opacity:.45}
#skm .gr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;padding:6px 16px 16px;overflow-y:auto;min-height:0;flex:1;align-content:start}
#skm .th{background:none;border:2px solid transparent;padding:0;cursor:pointer;text-align:left;color:#9a99b0;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.06em}
#skm .th canvas{display:block;width:100%;height:auto;border:1px solid #262636;background:#0b0b12}#skm .th.on{border-color:#b6f23a;color:#eeeef5}#skm .th span{display:block;padding:5px 2px 2px;text-transform:uppercase}
#skm .ac{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:12px 16px 16px;border-top:1px solid #262636}
#skm .ac button{background:#1a1a26;border:1px solid #262636;color:#eeeef5;font:700 14px "Barlow Condensed",sans-serif;letter-spacing:.07em;padding:12px 6px;cursor:pointer}
#skm .ac .p{background:#b6f23a;border-color:#b6f23a;color:#0b0b12}#skm .ac .w{grid-column:1/-1;background:none}#skm .ac button:disabled{opacity:.5}
@media(max-width:820px){#skm .bx{display:flex;flex-direction:column}#skm .pv{flex:none;height:46vh;padding:10px}#skm .pv img{max-height:100%}
#skm .sd{flex:1;border-left:0;border-top:1px solid #262636}#skm .hd{padding:10px 12px}#skm .fm{padding:8px 12px 2px}#skm .gl{padding:8px 12px 2px}#skm .gr{padding:6px 12px 10px;gap:8px}#skm .ac{padding:10px 12px calc(10px + env(safe-area-inset-bottom))}}`;
  let ST = null;
  const el = id => document.getElementById(id);
  const ensure = () => {
    if (el('skm')) return;
    const s = document.createElement('style'); s.textContent = CSS; document.head.appendChild(s);
    const m = document.createElement('div'); m.id = 'skm'; m.setAttribute('role', 'dialog'); m.setAttribute('aria-label', 'Share');
    m.innerHTML = `<div class="bx"><div class="pv"><span class="ld" id="skld">MAKING YOUR CARD...</span><img id="skimg" alt="Share card"></div>
<div class="sd"><div class="hd"><b>SHARE</b><span id="skt"></span><button class="x" id="skx" aria-label="Close">&times;</button></div>
<div class="fm" id="skf"><button data-f="post" class="on">POST 4:5</button><button data-f="square">SQUARE 1:1</button><button data-f="story">STORY 9:16</button></div>
<div id="skp" style="display:none"><div class="gl">WHAT TO SHOW <span id="skpn"></span></div><div class="ch" id="skc"></div></div>
<div class="gl">PICK A DESIGN</div><div class="gr" id="skg"></div>
<div class="ac"><button class="p" id="sks">SHARE</button><button id="skd">DOWNLOAD</button><button class="w" id="ska">DOWNLOAD ALL</button></div></div></div>`;
    document.body.appendChild(m);
    el('skx').onclick = () => { m.style.display = 'none'; document.documentElement.style.overflow = ''; };
    m.addEventListener('click', e => { if (e.target === m) el('skx').onclick(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && m.style.display !== 'none') el('skx').onclick(); });
    el('skf').onclick = e => { const b = e.target.closest('button'); if (!b || !ST) return; ST.fmt = b.dataset.f; [...el('skf').children].forEach(z => z.classList.toggle('on', z === b)); picker(); thumbs(); show(); };
    el('skd').onclick = async () => { const b = await current(); if (b) save(b, fname(ST.sel)); };
    el('sks').onclick = async () => { const b = await current(); if (!b) return; const f = new File([b], fname(ST.sel), {type: 'image/png'});
      if (navigator.canShare && navigator.canShare({files: [f]})) { try { await navigator.share({files: [f], text: ST.o.text || ''}); return; } catch (e) { if (e && e.name === 'AbortError') return; } }
      save(b, f.name); };
    el('ska').onclick = async e => { const btn = e.target; btn.disabled = true; const t0 = btn.textContent; btn.textContent = 'MAKING ' + ST.list.length + ' CARDS...';
      try { const files = []; for (const id of ST.list) { const b = await blob(id, ST.fmt); if (b) files.push(new File([b], fname(id), {type: 'image/png'})); }
        if (files.length && /Android|iPhone|iPad/i.test(navigator.userAgent) && navigator.canShare && navigator.canShare({files})) { try { await navigator.share({files, text: ST.o.text || ''}); return; } catch (er) { if (er && er.name === 'AbortError') return; } }
        for (const f of files) { save(f, f.name); await new Promise(r => setTimeout(r, 450)); } }
      finally { btn.disabled = false; btn.textContent = t0; } };
  };
  const picker = () => {
    const mx = ST && ST.sel === 'mix' && (ST.o.data || {}).mix, p = el('skp'); p.style.display = mx ? '' : 'none'; if (!mx) return;
    const max = MIXMAX[ST.fmt], n = mx.filter(m => m.on !== false).length, c = el('skc'); c.innerHTML = '';
    el('skpn').textContent = Math.min(n, max) + ' OF ' + max;
    mx.forEach(m => { const b = document.createElement('button'), on = m.on !== false; b.className = on ? 'on' : n >= max ? 'full' : '';
      b.textContent = (m.rank ? '#' + full(m.rank) + ' ' : '') + m.label; b.setAttribute('aria-pressed', on);
      b.onclick = () => { if (!on && n >= max) return; if (on && n <= 2) return; m.on = !on;
        Object.keys(ST.cache).forEach(k => { if (k.startsWith('mix:')) delete ST.cache[k]; }); picker(); show();
        const tb = el('skg').querySelector('[data-id="mix"] canvas');
        if (tb) SK.render('mix', ST.o.data, ST.fmt, .2).then(cv => { const g = tb.getContext('2d'); g.clearRect(0, 0, tb.width, tb.height); g.drawImage(cv, 0, 0); }); };
      c.appendChild(b); });
  };
  const fname = id => `${(ST.o.file || 'letsgrowesports').replace(/[^\w-]+/g, '-').slice(0, 60)}-${id}-${ST.fmt}.png`;
  const save = (b, name) => { const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000); };
  const blob = async (id, fmt) => { const k = id + ':' + fmt; if (!ST.cache[k]) ST.cache[k] = (async () => {
    if (ST.extra[id]) return await ST.extra[id].blob(fmt);
    const v = ST.vars[id]; return await blobOf(await SK.render(v ? v.design : id, v ? {...ST.o.data, ...v.data} : ST.o.data, fmt, 2)); })(); return ST.cache[k]; };
  const current = () => blob(ST.sel, ST.fmt);
  const show = async () => { const my = ++ST.n; el('skld').style.display = ''; el('skimg').style.opacity = .35;
    const b = await current(); if (my !== ST.n || !b) return; const u = URL.createObjectURL(b); el('skimg').onload = () => URL.revokeObjectURL(u); el('skimg').src = u; el('skimg').style.opacity = 1; el('skld').style.display = 'none'; };
  const thumbs = async () => {
    const g = el('skg'); g.innerHTML = ''; const my = ++ST.tn;
    for (const id of ST.list) {
      const b = document.createElement('button'); b.className = 'th' + (id === ST.sel ? ' on' : ''); b.dataset.id = id;
      const ph = document.createElement('canvas'); const [W, H] = FMT[ST.fmt]; ph.width = W * .2; ph.height = H * .2; b.appendChild(ph);
      const sp = document.createElement('span'); sp.textContent = ST.extra[id] ? ST.extra[id].name : ST.vars[id] ? ST.vars[id].name : D[id].name; b.appendChild(sp);
      b.onclick = () => { ST.sel = id; [...g.children].forEach(z => z.classList.toggle('on', z === b)); picker(); show(); }; g.appendChild(b);
    }
    for (const b of [...g.children]) {     // draw the small previews one after another, so the big one comes first
      if (my !== ST.tn) return; const id = b.dataset.id, cv = b.querySelector('canvas');
      try { if (ST.extra[id]) { const bl = await blob(id, ST.fmt); const im = await createImageBitmap(bl); cv.getContext('2d').drawImage(im, 0, 0, cv.width, cv.height); }
        else { const v = ST.vars[id], c = await SK.render(v ? v.design : id, v ? {...ST.o.data, ...v.data} : ST.o.data, ST.fmt, .2); cv.getContext('2d').drawImage(c, 0, 0); } } catch (e) {}
    }
  };
  // SK.open({data, designs: ['peak', ...], variants: [{id, name, design, data}], extra: [{id, name, blob: fmt => Promise<Blob>}],
  //          file, text, title}). Variants are a design drawn with other data (each of a channel's ranks as its own card);
  //          extras are a page's own cards (its classic one), shown last.
  const open0 = o => {
    ensure(); const d = o.data || {};
    const extra = {}, vars = {}; (o.extra || []).forEach(e => { extra[e.id] = e; });
    (o.variants || []).forEach(v => { if (D[v.design] && D[v.design].ok({...d, ...v.data})) vars[v.id] = v; });
    const list = Object.keys(vars).filter(() => o.variantsFirst).concat((o.designs || Object.keys(D)).filter(id => D[id] && D[id].ok(d)),
      Object.keys(vars).filter(() => !o.variantsFirst), Object.keys(extra));
    if (!list.length) return;
    ST = {o, list, extra, vars, sel: list[0], fmt: (ST && ST.fmt) || 'post', cache: {}, n: 0, tn: 0};
    el('skt').textContent = o.title || d.title || '';
    [...el('skf').children].forEach(z => z.classList.toggle('on', z.dataset.f === ST.fmt));
    const m = el('skm'), vv = window.visualViewport;    // a page wider than the phone must not push the buttons off screen
    if (vv && vv.width < window.innerWidth - 1) Object.assign(m.style, {left: vv.offsetLeft + 'px', top: vv.offsetTop + 'px', width: vv.width + 'px', height: vv.height + 'px', right: 'auto', bottom: 'auto'});
    else Object.assign(m.style, {left: '', top: '', width: '', height: '', right: '', bottom: ''});
    m.style.display = 'block'; document.documentElement.style.overflow = 'hidden';
    picker(); show().then(thumbs);
  };

  // ---------- who makes cards (owner, 29 Nov: "lock the media kit, compare, share stats etc if they click that, show
  // an option to sign in / dm @letsgrowesports and we will send the stats") ----------
  // The owner (admin) gets the studio. A signed-in person sends a request with one tap (listed at /admin/requests);
  // a visitor is asked to sign in, or to DM on Instagram.
  SK.can = async () => { const A = window.LGE_AUTH; if (!A || !A.on) return true; if (!A.in) return false;
    try { const j = await (window.LGE_ME || Promise.resolve({})); return !!(j && j.admin); } catch (e) { return false; } };
  const QCSS = `#skq{position:fixed;inset:0;z-index:10000;background:rgba(4,3,10,.88);display:flex;align-items:flex-end;justify-content:center;font:16px/1.45 "Barlow",system-ui,sans-serif;color:#eeeef5}
#skq .bx{background:#101019;border:1px solid #262636;width:100%;max-width:440px;padding:22px 20px calc(20px + env(safe-area-inset-bottom));box-sizing:border-box}
@media(min-width:600px){#skq{align-items:center}}#skq .k{color:#b6f23a;font:700 12px "Barlow Condensed",sans-serif;letter-spacing:.14em}
#skq h3{font:700 26px/1.1 "Barlow Condensed",sans-serif;margin:6px 0 8px;text-transform:uppercase}#skq p{color:#a9a8be;font-size:15px;margin:0 0 6px}
#skq a,#skq button{display:block;box-sizing:border-box;width:100%;text-align:center;padding:14px;margin-top:10px;font:700 16px "Barlow Condensed",sans-serif;letter-spacing:.08em;text-decoration:none;border:1px solid #2a2a38;background:#15151e;color:#eeeef5;cursor:pointer}
#skq .p{background:#b6f23a;border-color:#b6f23a;color:#0b0b12}#skq .x{background:none;border:0;color:#8d8ca3;font-size:14px;padding:10px}`;
  SK.ask = async (o, what) => {
    o = o || {}; const d = o.data || {}, A = window.LGE_AUTH || {}, name = o.title || d.title || document.title;
    const sid = o.sid || d.sid || decodeURIComponent((location.pathname.match(/\/ch\/([^/?#]+)/) || [])[1] || '');
    what = what || o.what || 'Share card';
    if (!el('skqs')) { const st = document.createElement('style'); st.id = 'skqs'; st.textContent = QCSS; document.head.appendChild(st); }
    const old = el('skq'); if (old) old.remove();
    const q = document.createElement('div'); q.id = 'skq'; q.setAttribute('role', 'dialog');
    const nx = encodeURIComponent(location.pathname + location.search), ig = 'https://ig.me/m/letsgrowesports';
    const esc = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
    q.innerHTML = `<div class="bx"><div class="k">${esc(what.toUpperCase())}</div><h3>${esc(name)}</h3>
<p>Share cards and media kits are made by the letsgrowesports team. ${A.in ? "Tap below and we'll send them to your email." : "Sign in and request them, or DM us on Instagram and we'll send them to you."}</p>
${A.in ? '<button class="p" id="skqr">REQUEST THESE STATS</button><p id="skqm"></p>' : `<a class="p" href="/signin?next=${nx}">SIGN IN TO REQUEST</a>`}
<a href="${ig}" target="_blank" rel="noopener">DM @LETSGROWESPORTS</a><button class="x" id="skqx">Close</button></div>`;
    document.body.appendChild(q);
    const close = () => q.remove(); el('skqx').onclick = close; q.addEventListener('click', e => { if (e.target === q) close(); });
    const r = el('skqr');
    if (r) r.onclick = async () => { r.disabled = true; r.textContent = 'SENDING...';
      try { const j = await (await fetch('/api/statreq', {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({sid, name, what, page: location.pathname + location.search})})).json();
        el('skqm').textContent = j.ok ? `Requested. We'll email them to ${j.email} soon.` : (j.error || 'Try again later.');
        r.style.display = j.ok ? 'none' : ''; r.textContent = 'REQUEST THESE STATS'; r.disabled = false; }
      catch (e) { r.disabled = false; r.textContent = 'REQUEST THESE STATS'; } };
  };
  SK.open = async o => { if (await SK.can()) return open0(o); SK.ask(o); };
  // every other share button (a page's older cards) and the media kit link: the same rule, before the page's handler
  const GATED = '#share,#cshare,#chshare,#pshare,#vshare,#wshare,#mshare,[data-share],a[href*="/kit/"]';
  let PASS = false;
  document.addEventListener('click', async e => {
    const b = e.target && e.target.closest && e.target.closest(GATED), A = window.LGE_AUTH;
    if (!b || PASS || !A || !A.on || (A.in && A.admin === true) || location.pathname.startsWith('/predict')) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (A.in && A.admin === undefined && await SK.can()) { PASS = true; try { b.click(); } finally { PASS = false; } return; }
    const kit = b.matches('a[href*="/kit/"]'), h1 = document.querySelector('h1');
    SK.ask({title: kit ? (b.dataset.name || (h1 && h1.textContent) || '') : ((h1 && h1.textContent) || document.title),
            sid: kit ? decodeURIComponent((b.getAttribute('href').match(/\/kit\/([^/?#]+)/) || [])[1] || '') : ''}, kit ? 'Media kit' : 'Share card');
  }, true);
})();
