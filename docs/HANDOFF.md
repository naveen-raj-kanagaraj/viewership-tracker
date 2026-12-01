# Handoff: how this project works and where it stands

Read this first if you are picking the project up in a new chat or as a new person. It is the single place that
explains what exists, where it runs, how to operate it and what is unfinished. Keep it current: update the
"Current state" section whenever something changes.

## What it is

`live.letsgrowesports.com`, run by letsgrowesports (Indian gaming media brand). Two products on one site, one
Python process, one SQLite file:

1. **India live streaming rankings** (the front page `/`): every Indian live stream we can find on YouTube, Kick and
   Twitch, sorted into games and categories (BGMI, Free Fire, GTA V, Valorant, News, Devotional, Music, Cricket ...),
   with live-now, viewers over time, and top streamers today / 7 days / 30 days. One page per category at
   `/c/<slug>` (`/c/bgmi`, `/c/free-fire`, `/c/news`). Shareable image cards on every section.
2. **Tournament trackers** (`/e/<key>/`): Esports-Charts-style live dashboards for one event (BGMI tournaments so
   far: BMSD 2026 finished at 653K peak, BMIC 2026 upcoming). Counts the official broadcast plus permitted watch
   parties every 2 seconds, history chart, by-day breakdown, share cards, Predict & Win game.

## Where it runs

| Thing | Where |
|---|---|
| Code | GitHub `naveen-raj-kanagaraj/viewership-tracker` (public repo; never commit secrets or player data) |
| Running copy | Owner's Mac: `~/Downloads/Projects/viewership-tracker` |
| Python | `~/my-agent/venv/bin/python` (shared venv with the owner's separate agent repo) |
| Database | `data/tracker.db` in the running copy (git-ignored). Back it up before risky changes. |
| Public link | Cloudflare tunnel (`tracker/tunnel.py`, env `EVENT_TUNNEL_NAME` / `EVENT_PUBLIC_URL`) to port 8092 |
| Secrets | `.env` in the running copy (git-ignored). Names are in `.env.example`; values never go in chat or git |

Start / update on the Mac:

```bash
cd ~/Downloads/Projects/viewership-tracker && git pull
~/my-agent/venv/bin/python track.py            # Ctrl+C to stop; runs counter + discovery + India scan + web
```

The owner's other repo, `naveen-raj-kanagaraj/strategic-agent` (cloned at `~/my-agent` on the Mac), is a separate
Telegram/news agent. It used to contain this tracker; the tracker was split out and the agent's copy disabled
(`EVENT_WEB_ENABLED=false` there). Do not run git commands for one repo inside the other's folder (that wiped the
tracker folder once; it was re-cloned).

Hosting (since 26 Oct 2026): Oracle Cloud, us-chicago-1, VM.Standard.A1.Flex (2 OCPU / 12 GB, Always Free) on a Pay As You Go account, Ubuntu 24.04, `tracker` systemd service in `/home/ubuntu/viewership-tracker`. Deployed with `scripts/deploy_oracle.sh`; managed from the Mac with `scripts/oracle.sh` (server IP and key path are in the Mac's git-ignored `.server`). The Mac copy must stay stopped. YouTube scraping works from the server (checked at deploy). Nightly backups land on the server; `oracle.sh backup` copies the newest to the Mac.

Backups and moving: the database is copied every night to `backups/` (`tracker/backup.py`, newest 3, git-ignored);
`python track.py backup` makes one now. `docs/MOVING.md` is the step-by-step for a new machine, server or domain
(code from GitHub + `data/tracker.db` + `.env`). The site's own address comes from `EVENT_PUBLIC_URL`.

## Rules (owner's standing instructions)

- Never print `.env` values, never ask the owner to paste keys into chat, never commit secrets. Repo stays public.
- Predict & Win player data (Instagram handles, picks) never goes to GitHub: `exports/private/` is git-ignored.
- Never write the live SQLite database from another machine or over a shared/mounted folder (it corrupted the `kv`
  index once; fixed with `REINDEX kv`). Give the owner `sqlite3` or `track.py` commands to run on the Mac instead.
- Test before shipping: `python tests/test_plat.py` and `python tests/test_scene.py` (mocked platforms, temp database), then render pages in headless Chromium (desktop and
  390px phone), check for page errors, then PR and merge. Owner wants it accurate, efficient, no filler.
- Style of the site: dark (`#0b0b12`), lime `#b6f23a`, red labels `// LIKE THIS`, fonts Chakra Petch + Share Tech
  Mono, Indian number format (`1,82,200`). No emojis or em dashes in copy.

## Code map

| File | What it does |
|---|---|
| `track.py` | CLI and entry point. `python track.py` runs everything; see its docstring for all commands |
| `tracker/events.py` | Tournament tracking: `PRESETS` (per-event config), YouTube discovery (`poll`, every 60s), live counter (`fast_tick`, every 2s), `stats()` |
| `tracker/platforms.py` | Kick and Twitch connectors (ids `kick:<slug>`, `twitch:<login>`), batched counts, keys from `.env` |
| `tracker/eventpage.py` | Tournament dashboard HTML/JS (one big template), share cards, history chart (`HIST`) |
| `tracker/scene.py` | India scan: one `cycle()` every 2 min, game/category classifier (`GAMES`), YouTube searches (`QUERIES`), storage, `data()` for the pages |
| `tracker/scenepage.py` | Front page and category pages (same template; `CAT` empty on the hub), share cards |
| `tracker/web.py` | Flask routes, response cache (`_memo`), CDN cache headers |
| `tracker/eventlog.py` | Telegram alerts (NOT LIVE roster alert), xlsx log |
| `tracker/dataexport.py` | CSV/xlsx exports every 10 minutes to `exports/<event>/` |
| `tracker/predict.py`, `predictpage.py`, `crowd.py`, `crowdpage.py` | Predict & Win game and its results page |
| `tracker/store.py` | SQLite connection (WAL) and the `kv` table |
| `tracker/tunnel.py` | Cloudflare tunnel |

## Site layout (owner's brief, 26 Oct: "a user must understand it at a glance")

Every page: sticky top bar (brand, INDIA | GLOBAL, updated), section menu (Overview, Gaming, Esports, IRL, Just
Chatting, News, Music, Sports, Devotional, Podcasts & Talk, Other with live viewers), breadcrumb, one-line intro,
KPI row (Watching now with platform split, Live channels, Peak today, Hours watched today, Biggest stream now).
Overview adds section cards and games grid; then Top live streams | Top streamers today (LIVE + viewers, or
"Last live 2 h ago"), Live tournaments, chart, "How these numbers are counted". Section pages (`/s/<key>`) show their
games/categories; Esports ranks tournaments. Numbers move every 2s (`/api/scene/live`), rankings every 30s.

Phones are the main audience (owner, 26 Oct). Under 600px: section menu becomes icon pills (active one scrolled into
view), KPIs in a 3-column grid, sections as compact tiles (empty ones hidden), games and tournaments as swipeable rows,
list controls shortened. A BETA badge sits next to the brand while the site is being tested. Check every UI change at
390px wide (no horizontal overflow) as well as desktop.

## Updates without touching the Mac

`tracker/autoupdate.py`: the running tracker checks GitHub every `AUTO_UPDATE_MIN` (10) minutes, fast-forwards to
origin/main if the folder has no hand edits, checks everything compiles (else rolls back), and restarts itself in
place. Never during a live tournament broadcast. `AUTO_UPDATE=false` turns it off. So: merge to main = live on the
site within ~10 minutes. New Python packages in requirements.txt still need `pip install` by hand.

## Site routes

| Route | Page |
|---|---|
| `/` | Worldwide overview (default). `track.py home bmic` makes an event the front page for a tournament day; `track.py home hub` switches back |
| `/india`, `/india/s/<key>`, `/india/c/<slug>` | India overview, sections, games |
| `/s/<key>` | One section worldwide (gaming, esports, irl, just-chatting, news, music, sports, devotional, podcasts, other) |
| `/c/<slug>` | One game/category worldwide |
| `/api/scene?period=today\|7d\|30d&cat=<slug>` | JSON behind the hub and category pages (cached 20s) |
| `/e/<key>/` (+ `data`, `series`, `daystreams/<date>`) | One tournament dashboard |
| `/events` | List of tournaments |
| `/predict` | Predict & Win (results page when `PREDICT_OPEN=0`) |
| `/data`, `/series`, `/daystreams/<date>` | Data for the home event (old links) |

## Data (SQLite, `data/tracker.db`)

| Table | Holds | Kept |
|---|---|---|
| `kv` | JSON settings: `events`, `scene_seeds`, `scene_blocked`, `site_home`, `event_home`, `event_next:<key>`, `event_stop:<key>` ... | always |
| `ev_streams`, `ev_samples`, `ev_fine`, `ev_ticks`, `ev_anomalies` | Tournament streams, 30s per-stream readings, 2s readings, 2s totals, flagged jumps | always |
| `sc_channels` | Every channel the India scan has seen (`yt:<channel id>`, `kick:<slug>`, `twitch:<login>`) | always |
| `sc_samples` | Each live channel's viewers per scan | `SCENE_KEEP_DAYS` (14) |
| `sc_daily` | Per IST day, channel and category: peak, minutes live, hours watched | always (leaderboards) |
| `sc_cat` | Per scan: total viewers and streams per category and India (`__all__`) | always (charts, peaks) |
| `pw_*` | Predict & Win players and picks (private) | always |

## India and Global (owner's choice, 26 Oct: the site opens on Global; India is the INDIA tab; track everything)

One scan finds both. Every channel is stored with `sc_channels.india` (1/0). Global pages (`/`, `/s/<key>`, `/c/<slug>`) show
everything; India pages (`/india`, `/india/s/<key>`, `/india/c/<slug>`) show india=1. Old `/global...` links redirect. Global sources: Twitch top
`SCENE_TWITCH_PAGES`x100 streams + official esports channels (`ESPORTS_TWITCH`), Kick top 100, YouTube's Live page
(US edition) and `GLOBAL_QUERIES` (US edition). Non-Indian streams under `SCENE_GLOBAL_MIN` (100) are left out.
Per-scan totals: India in `sc_cat`, Global in `sc_reg` (region 'global'), tournaments in `sc_reg` ('tour:in',
'tour:global'). Raw readings kept `SCENE_KEEP_DAYS` (3: the global scan writes ~1,000+ rows per scan).

**Live tournaments:** `tournament(title, game)` matches named tournaments (`TOURNAMENTS`: VCT, LCK, IEM, BLAST, PGL,
TI, EWC, PMGC, BGIS, BMIC, FFWS, MPL, RLCS ...; add new ones there) or a generic tournament word plus a match word
(Grand Final + vs/Day/Stage...), never scrims/ranked. Streams of the same tournament (official + co-streams) are
grouped; `TOUR_GAME` sets the game. Shown in the "Live tournaments" section with today's peak.

## How the India scan counts (`tracker/scene.py`)

Every `SCENE_SEC` (120s):
1. Kick and Twitch (needs the platform keys): every live stream in `SCENE_LANGS` (default `hi`), plus the top 100
   overall and in the main Indian categories (`SCENE_KICK_CATS`, `SCENE_TWITCH_CATS`) whose title is in an Indian
   script or names India/Hindi/Tamil/BGMI/Indian cities (`INDIA_MARK`). No platform exposes country.
   Plus channels added by hand (`track.py scene add kick <slug>`; Kick works without keys via its public pages).
2. YouTube (no key needed): YouTube's own Live page for India + ~38 India-localised live searches (games, languages,
   news, devotional, music, cricket, talk) every `SCENE_YT_SEC` (300s; 15 min while a tournament broadcast is live so
   the 2s tournament counter keeps priority). Every YouTube stream already found is re-counted each scan from the
   live counter. Hand-added `@handles` are checked every 10 min.
Between scans, every live Kick/Twitch channel is re-read every `SCENE_FAST_SEC` (2s, one batched request per
   platform, backs off to 30s on errors) and the page polls `/api/scene/live` every 2s; rankings and charts every 30s.
   The platforms refresh their own counts about every 30-60s, so the 2s readings often repeat. The biggest
   `SCENE_YT_FAST_N` (25) YouTube channels are re-counted every 2s from the live counter (`yt_fast_once`, every 10s
   while a tournament broadcast is live, backs off if YouTube refuses); the rest once per scan (2 min).
   Logos: YouTube channel page picture (`events.avatar`), Twitch users API, Kick users API (fallback: public page).
   Category art (`resolve_art`): exact names only. Twitch box art by the game's Twitch name (`TWITCH_NAMES`), else
   Kick's category image by exact name (`KICK_NAMES`), else initials; never a near match (BGMI, PUBG: Battlegrounds
   and PUBG Mobile are separate games and covers). `NO_ART` names that cover several games (Call of Duty, EA Sports
   FC, Cricket games) get no art. Files in `static/gameart/<slug>.png|webp|jpg` win over everything. Cached in kv
   `cat_art2:<game>` (delete the key to refetch). `scene probe` prints where each main game's cover comes from.
Who counts as Indian (`verdict()`): YouTube channels by their own country setting (YouTube Data API with
   `YOUTUBE_API_KEY`, else the channel's About page; cached in `sc_channels.country`): India = yes, another country =
   no. No country set, and all Kick/Twitch (no country exposed): Hindi language tag (Kick/Twitch), or an Indian script
   or Indian words in the title/name. Hand-added (`scene add`) and `scene allow` always count; `scene block` never.
   Rejected channels are kept in `sc_channels` with `india=0` and hidden. `scene clean` re-judges everything and
   deletes non-Indian readings. Twitch's Hindi tag is small and partly mis-tagged (Japanese/Korean channels), so
   Indian Twitch streamers mostly need adding by hand.
3. Streams under `SCENE_MIN_VIEWERS` (20) are dropped. A channel is one streamer; two streams at once are summed.
4. Category = platform category (Kick/Twitch) or title keywords (YouTube), first match in `GAMES`; else `Other`.

It is not a census. YouTube has no "all live streams in India" list; anything not on the Live page, in the searches
or added by hand is missed. The page says totals are a floor. To widen it: add to `QUERIES`, add channels by hand,
add Kick/Twitch keys and languages.

Commands: `track.py scene top [today|7d|30d]`, `scene probe`, `scene add|remove <youtube|kick|twitch> <channel>`,
`scene block|unblock <name>`.

## How tournaments work (`tracker/events.py`)

A tournament is a preset in `PRESETS` (name, match words, YouTube searches, official channel ids, permitted
watch-party allow-list, `always_check` handles, `next_start` countdown in IST, `hist` place in the BGMI history
chart, `roster`, `ended`). Lifecycle:

1. Add the preset, `track.py create <key>`. The dashboard shows a countdown until the official stream is live.
2. While live it records only when the official broadcast is live (`need_official`). Between days, on the Mac:
   - next countdown: `sqlite3 data/tracker.db "INSERT INTO kv(key,value) VALUES('event_next:bmic','\"2026-10-31 13:00\"') ON CONFLICT(key) DO UPDATE SET value=excluded.value;"`
   - stop recording after the show until an epoch time: same with `'event_stop:bmic','<epoch>'`, or `track.py pause bmic` / `resume bmic`.
3. After the last day set `"ended": True`; it stops searching and the page shows history + by-day breakdown.

Other games and platforms: `track.py new <key> "<Name>" --game ...`, then `track.py kick|twitch <key> official|add|category ...`.

## Current state (update this)

- 30 Nov (59): owner: "i still couldnt see them". The event page's watch-party table only covers the last broadcast, so Day 1-only watch parties (PIC: s8ul_sid) showed only after tapping 'By day'. New card 'Watch party streamers, all days' (off air, events with 2+ days): every non-official channel at its best peak, day, average, logo (stats channels now carry vid / channel_id / peak_at; eventpage wp_all). Titles the corrections couldn't read (Kick keeps none; Psy Hub's video wasn't in the scan's list) filled once from the channels' own titles that day (scanfix.TITLES, kv fix_titles_v1). tests/test_tour_merge.py is flaky on main too (background-build timing).
- 1 Dec (60): owner: "why is peak live for snax still showing 247.6k? its more than that". The rankings read sc_daily; Snax's 27 Nov row had peak 943,115 (the live feed from the tracker added a channel's streams up, stale ones included) with 44 min / 83K hours watched (the scan missed most of his 4-hour watch party), so ranks' 8x rule dropped it and peak_30d fell back to 247,622; his one stream that day peaked at 287,238. Fixes: _feed_scene takes a channel's biggest stream (the scan's own reading still covers two real streams at once); events.sync_scene (from scanfix.run_once, own thread, kv ev_scene_sync:<day>, last 40 days on the first run, then each finished IST day once) gives every channel the tracker followed that day (YouTube, Kick, Twitch) the tracker's numbers where bigger: hours and minutes topped up from ev_samples (the channel's biggest stream at each moment, 2-minute gap cap), peak raised to the stream peak (ev_streams), a scan peak over 1.25x the tracker's set back when the tracker read that channel within 2 minutes of it and for 20+ minutes that day, a row added for a known channel with none. tests/test_scene_sync.py. Same day, second pass (kv ev_scene_sync2:<day>, all 40 days redone): the per-stream sums run in SQLite (LEAD / FIRST_VALUE window functions; the first version loaded millions of readings per day into Python and took minutes a day), a channel's streams overlapping 10+ min count once (the biggest), and a scan peak over 1.25x the tracker's is also set back when the rankings had dropped it as a spike (the hours added would otherwise make Snax's 943,115 count) or when it is 3x+ the tracker's. Third pass (kv ev_scene_sync3:<day>): the 943,115 was in the tracker itself (one event's ev_streams peak for Snax's 27 Nov stream at 17:01, its 30-second readings max 287,238), so the second pass took it as the tracker's peak and the hours it added made it count in the rankings for ~40 min; a stream's ev_streams peak now counts only up to 1.5x its biggest 30-second reading that day. Status: /api/health fixes.scene_sync / scene_sync_err; /api/syncdays (full access) per day, with 'kept': scan peaks over 1.25x the tracker's left alone (outside the tracker's span, under 3x); /api/chdays?sid=&auth=1&tday=YYYY-MM-DD shows the tracker's own per-stream readings of that channel.
- 1 Dec (61): the date view of the rankings (from / to) was too slow for a monthly recap: November ran a 2-minute GROUP BY over sc_daily, three people asking at once ran it three times and all timed out at Cloudflare. ranks._range_base: one straight read of the range's rows (PK day range, no GROUP BY: that walked the (sid, day) index for 4+ min) summed in Python per (sid, game) serves every game filter, one build per range at a time (others wait for it), finished ranges cached 6 hours; Even that read the rows by random lookups off the (day, sid, game) key and still took minutes, so the rankings job (one sequential pass over sc_daily every ~30 min) now also sums the last calendar month per (sid, game); it runs in a child process, so the sums travel in the rankings cache file as _R["month"] and _range_base serves them: last month in the date view is a cache hit. ranks.warm_last_month (web._warm_rankings, store.protected) keeps it and the last 7 days ready; other ranges are built on demand (slow for long ranges).
- 30 Nov (58): health minutely_at showed the minute loop in eventlog.check -> events.stats: the day log (Telegram summary + xlsx) computes PMGC's full stats, longer than the loop can wait, and each restart killed it before its flag was set, so it started over every time. The day log now runs in its own thread (one per event at a time).
- 30 Nov (57): owner: "some streamer logo not showing ... no sid". The scan corrections stored Kick / Twitch / TikTok streams with no channel id, so PIC's s8ul_sid and mrzgoku (and FFWS's TikTok additions) had no logo. scanfix now stores 'kick:slug'; a one-time fill (kv fix_fill_ids_v1) sets channel_id=vid for those rows; events.avatar falls back to the site scan's logo (sc_channels). Day boards list everything that isn't official (a player's POV, 'community', e.g. P.K. GAMER on PIC) with the watch parties, not under the official broadcast. Auto-update's on-air check (the cause of the evening's held updates, seen via health on_air): PMGC's PT-BR channels stayed live for hours after the main broadcast ended; it now needs the 2-second counter to be recording too (or < 10 min since start). tests/test_on_air.py.
- 30 Nov (56): the minute loop still sat in 'event checks' after (55): eventlog.check and check_roster computed events.stats() (every tick and reading since the event began) for every event every minute. They now gate on the event page's cached copy and compute fresh stats only when a day log is due. /api/health on_air lists the official streams in _LIVE (what makes auto-update say 'a tournament broadcast is live'; on 30 Nov it said so with no event recording ticks).
- 30 Nov (55): the minute loop sat in 'event checks' for hours (again right after the 18:01 UTC restart): dataexport.viewership reads every ev_fine row of an event (PMGC: millions) every 10 min, inside the loop, so the corrections / imports / daily CSV behind it waited. dataexport.tick now writes in its own thread (one per event at a time); track.py's forced export stays inline.
- 30 Nov (54): deployed (53) with [live] on the owner's OK (12:00 CST): autoupdate said 'a tournament broadcast is live' but no event page had a live stream and the minutely loop had sat in 'event checks' since 15:49 UTC; the 28 Nov scan readings expire 1 Dec ~13:30 UTC.
- 30 Nov (53): PIC 2026 watch parties (owner: "missed a lot of streamers and watch party ... 8bit binks, rakazone ... did you check kick"). The PIC preset had no Kick / Twitch and only 'pic 2026' / 'pubg india cup' as title words, so on the Grand Finals it missed RakaZone Gaming (YouTube, 'PUBG PIC Finals Watchparty', 7,944 on 28 Nov, 5,127 on 29 Nov), s8ul_sid (Kick, 'PIC GRAND FINALS WATCHPARTY', 4,491 on 28 Nov), mrzgoku (Kick, 'PIC 2026 - GRAND FINALS WATCH PARTY', 28 + 29 Nov) and Psy Hub (323); 8bit Binks was only counted on Day 2 (his only PIC stream). Preset: PIC_RX (whole words, 'EPIC FINAL' isn't PIC) as scene_match (the site scan's Kick / Twitch / YouTube streams) and title_rx (events.relevant), all_watch, always_check RakaZone / MortaL / 8bit Binks. scanfix generalised: JOBS [(event, day, tour)] plan from the scan's 3-day readings (sc_tour_ch + the live list's hand-checked "count"), saved every 30 min on /api/health fixes.jobs, applied when tracker/live/<event>.json "fix" has "apply-<day>" (no restart). PIC 28 Nov readings expire 1 Dec ~19:00 IST, 29 Nov on 2 Dec. tracker/live/pic.json count: kick:mrzgoku, Psy Hub. tests/test_pic_watch.py. Group-stage days (12-26 Nov): the scan's readings are gone; the scan filed no notable watch party under PIC then.
- 30 Nov (52): India YouTube audit (owner: "prs soul in youtube is a football channel ... do a full audit"). Checked 832 channels (top 200 of 10 YouTube Gaming lists + top 100 of 7 all-India lists) against their YouTube Live tab titles and bio (read in the owner's browser from youtube.com, no load on the server; /api/videos triggers full history reads and slowed the site, don't loop it). overrides.json: 30 blocks (6 eFootball / Madden "match simulation" channels incl. PRS SOUL, 16 hijacked channels with one fake NCAA / NFL "LIVE" stream, 2 TOTO MACAU lottery, 4 fake GTA 6 launch streams the owner flagged 19 Nov, 2 restreams), 8 not_india (Laka Gaming and Kennyyy ff: Nepal; 3 Bangladesh; 2 Pakistan; PRS SOUL), The Trade Room -> Education. Code: scene.classify files a title naming a real match plus a league / sport (NCAA, NFL, Premier League, Liga Portugal, football ...) as 'Sports' when no game matched; sports video games played as games (NBA 2K, eFootball, EA FC) stay games unless the title passes a simulation off as the match (highlights, full match, simulação). New streams only; old days keep their game. tests/test_sport_titles.py. DAILY_REVIEW.md: block rules for these fakes.
- 30 Nov (51): owner: "snax was 287k". The tournament tracker (2-second readings) had Snax's Gauntlet Day 2 watch party at 287,238; the rankings had 241,055 from the site scan. events._feed_scene: every tracker tick hands each channel's summed viewers to scene._fast_seen, so daily peaks (sc_daily) and the rankings take the 2-second peak. events.backfill_scene_peaks (once, 5 min after start, kv ev_scene_peaks_v1): the last 14 IST days' tracker peaks raise that channel's biggest row of the day where the tracker saw more. Log line 'Event peaks to scene: N ...' on health. tests/test_event_peaks.py.
- 29 Nov (50): worldwide places back, defined as the place on the Global rankings page (owner: "snax ranked 30th in peak live viewership ... i want you to also show 30th entire world"; Kick's kaashplays #8 was right). ranks.WORLD_RANKS on (default): world_rank = place in the same platform + measure + period + game list worldwide with NO section filter (the YouTube Gaming filter made Snax '#1 worldwide'), top 100 (WORLD_TOP), blocked and not-streamed rows left out and creators merged as on the page. Live-list ranks include worldwide again. Places in a section / game across countries stay off (CROSS_RANKS=1 to bring back) except BGMI.
- 29 Nov (49): worldwide places OFF (owner: "wdym this is worldwide rank 1? ... hows snax number 1 in the world in gaming?"). The site tracks every Indian channel but only part of the world, so 'worldwide' / cross-country category and game places were places among tracked channels. ranks.WORLD_RANKS (env WORLD_RANKS=1 to bring back): no world_rank on rankings rows, podium or share cards (top, top_range), live-list ranks India only, for_channel / badges keep the country scope and games only India plays (BGMI).
- 29 Nov (48): profiles reader: Twitch in chunks of 50 (stored as read), then Kick in 25s, then missing pictures (logos moved last: they ran first and every restart today sent the loop back before the Twitch reads). Progress on /api/health twitch_login.reader {phase, done, of, error, last}.
- 29 Nov (47): the nightly review (built-in browser, not signed in) got empty rankings and 3-stream channel pages after sign-in gating. Owner: "let it work here locally? my ip should work". auth.trusted: each time an admin loads the site signed in (/auth/me), their network is trusted for 7 days (kv trusted_nets, at most 5; IPv4 exact, IPv6 by /64; client IP from CF-Connecting-IP behind the tunnel; loopback and private addresses never trusted). auth.full() = auth=1 and (signed in or trusted). auth=1 answers are never cached by Cloudflare. DAILY_REVIEW.md: every API address carries &auth=1, and what to say if it still comes back locked. No admin pages or share studio through it. tests/test_trust_net.py.
- 29 Nov (46): profiles.run_forever reads Twitch profiles (up to 400) in their own batch before Kick (up to 200): a mixed batch wrote nothing until the slow Kick pages were done, so Twitch follower counts stalled at 313 after (45). Log: 'Profiles: N of M twitch profiles read in Xs'.
- 29 Nov (45): profiles.due also reads every Kick / Twitch channel in India's rankings (ranks._R country IN) and the overrides 'india' list, whatever their stored India flag: after the Twitch login 313 Twitch channels had follower counts but some ranked ones (InvadingDarkness, beaststatsofficial) weren't due, so the viewbot test skipped them. Health twitch_login.with_followers shows progress.
- 29 Nov (44): owner's review of shares. LOCK: share cards and media kits are made by the team: sharekit SK.open opens the studio only for admins (window.LGE_AUTH.admin from /auth/me 'admin'; everyone when sign-in is off); others get SK.ask: signed in -> 'Request these stats' (POST /api/statreq, tracker/statreq.py table stat_req, 30 a day each), visitors -> sign in or DM @letsgrowesports (ig.me/m/letsgrowesports). A capture click handler gates every older share button (#share, #cshare, #chshare, #pshare, #vshare, #wshare, #mshare, [data-share]) and media kit links; /kit pages and /api/kit answer non-admins with the request page. Predict pages keep their own share. /admin/requests (new admin tab): who (email), which streamer, what, when; mark sent. Compare: signed in only (as before), its share button only for admins. ALL IN ONE card (sharekit D.mix): the channel's face and name with picked numbers and ranks as tiles; the studio shows 'WHAT TO SHOW' chips for it (up to 6 post / 4 square / 10 story); channel pages open on it (best two ranks + peak, average, hours watched, followers picked). LIVE RANKS: ranks.live_ranks_build (after each rankings warm-up) keeps every channel's places in the top 100 of the all-platform peak / average / hours watched lists, 7 and 30 days, India and worldwide; badge.options puts them first (channel share cards) and the channel page shows them as chips (owner: Jonathan is #5 by average viewers but his channel didn't say). Logos on cards: YouTube avatars loaded at 800 px, Twitch at 600 px (SK.hi), stored size as fallback. Rankings share: title names the category / game ('Top YouTube gaming channels', 'Top BGMI channels'); India's all-platform name drops TikTok (banned). Compare: phone layout (sticky channel header, one block per number, best starred, bars), one-tap 'Add one more' from the week's top channels, compare blocks served up to 30 min old while refreshed behind (ytextra.blocks) and the 40 biggest India channels' compare data kept built (web._warm_more). Health: twitch_login {connected, with_followers, with_type}; log lines for Profiles / Twitch / Rankings warm / Live ranks / Slow compare kept. tests/test_share_lock.py.
- 29 Nov (43): Twitch connect without the callback (owner opened /admin/twitch-callback by hand: "its not working ... just run this"). /admin/twitch-connect (owner: admin Google sign-in or ?key=) now uses Twitch's device code: the page shows a code and an 'Open Twitch' button (twitch.tv/activate with the code filled in), refreshes itself every 4 s and says when it's connected; nothing to register at dev.twitch.tv. On success: kv twitch_user (JSON text {refresh, login}), every Twitch ch_profile without followers is re-read on the next profile run, so the viewers-vs-followers test covers Twitch. /admin/twitch-callback without state redirects to the connect page. platforms / moments read twitch_user saved either as JSON text or as an object (track.py twitch-login saved an object, which made platforms.twitch_user_token raise). tests/test_twitch_connect.py.
- 29 Nov (42): owner: "twitch is still kinda sus? some channels have no live streams, some looks like bot or fake", "give an option to choose the dates", "why the world wide rank is not showing? ... for stories as well". Twitch follower counts need the owner's Twitch login (/admin/twitch-connect, not connected), so the follower viewbot test never ran on Twitch. New: profiles keeps Twitch broadcaster type and creation date (ch_profile btype / created; Twitch channels without a type are read first); ranks: a Twitch channel averaging TW_PLAIN_MAX_AVG (50)+ viewers over 30 days that isn't even an affiliate is not ranked (ranks._not_affiliate_bot; overrides 'india' exempt). Kick / Twitch rows of a period list must have streamed in that period (ranks._streamed). Blocked Twitch Bigg Boss restreams studywithvandu1220, oneandonlyveduu. Any dates: rankings page period 'Pick dates' (two date inputs, IST days), /api/topch?from=&to= (signed in; peak / avg / live), ranks.top_range (same channels and exclusions as the rankings, values from sc_daily with the rankings' peak rule, world_rank top 50). Share cards: world rank (#N WORLDWIDE) on board / bars / badge in every size; bar names keep whole: one size for all, long handles break at _ / CamelCase / known endings (gaming, plays, live ...). tests/test_rank_dates.py.
- 29 Nov (41): checked live after (40): India's 7-day board (the weekly/monthly report source) still listed UH Sports, Cr7 HORAA and the blocked YouTube channels. overrides.json blocks only reached boards for Kick/Twitch (by login name) and not_india only through the stored flag. Now scene.blocked() includes every blocked id (YouTube too) and India's live list, period boards (_day_rows_read '_bad') and leaderboards (scene.rankings) skip overrides' not_india ids directly (scene.not_india_ids). tests/test_overrides.py covers it.
- 29 Nov (40): owner's review of the share cards and India data before the weekly/monthly reports. Cards: 'report' (key takeaways) removed everywhere; list cards (bars, board) say the metric in a lime 'BY PEAK VIEWERS ...' line and no longer repeat the title in the subtitle (sharekit listSub/metricLine); bar names are one size, two lines; the story board shows 15 rows (rankings share 15); no 'of N channels' / 'TOP x%' anywhere (badge.py, rank chips, badge design). Channel page: one card per number (peak, hours watched, average, views/subs gained 7/30 days, followers) plus up to 4 ranks within the top 100; the 'Channel badge' section is hidden. Compare: no rank rows (two #1s made no sense), title 'A vs B' only when short, else 'Creator face-off'. India data (overrides.json, owner: 'cr7hora and sky hora etc are from nepal', 'chess is Sports'): Nepal's HORAA family and clones, ZEVEN LIVE ([NP] feed), Walee Esports (Pakistani org) not_india; blocked: Briq EED, Shahid Sonmarag, Powerplay Central (average above a quarter of subscribers), Guruwadibani, SRA Bhojpuri Film, BHUVANESH GAMING, Jk Tamim Tv (fake US sports 'LIVE' scoreboards), CrissCross India (Bigg Boss restreams); ChessBase India category Sports (DAILY_REVIEW rule changed). Kick check against the 8bit Creatives / TAG rosters: soulviper, soulzeref, teameliteofficial (Pahadi), 8bit_thug, akygaming1215, harshkhelraay were judged not Indian: now india; the PMGC live list's india / not_india verdicts copied into overrides.json so the site-wide rankings agree. BUG fixed: not_india did not beat YouTube's self-set country 'India' (UH Sports, not_india since 24 Nov, was #15 in India's rankings): ranks.compute applies overrides to the country and scene.mark_known_india (hourly) sets the stored India flag from overrides for YouTube too. Rankings tabs slow (owner): every new rankings set (every 30 min) got new /api/topch keys, so each tab was built cold. web._warm_rankings builds every India tab (each platform's metrics, 24h/7d/30d), the world's defaults and any view opened in 3 days right after new rankings, one at a time, pausing while overloaded, and drops the old copies. Tests: test_rank_warm.py, test_overrides.py (YouTube country), test_sharekit.py.
- 29 Nov (39): phones: the India rankings podium was 461px wide on a 390px phone (long Indian-format numbers in 1fr columns), which also pushed the share studio's buttons off screen: minmax(0,..) columns, ellipsis; the studio also fits the visible area if a page is ever wider. Liquipedia answered HTTP 429 to the read after the restarts (crossfire, deltaforce and four more); those wikis are now read again after 30 minutes, up to 3 times (health 'liquipedia' shows it).
- 29 Nov (38): share studio (owner: "my share card looks so bad, make similar visualizations for each card, from which i can choose ... downloadable ... graphs"). tracker/sharekit.js, served as /sk.js (sharekit.TAG, ?v= its hash, cached a year). Every SHARE button opens it: one set of numbers drawn as up to nine designs (peak poster, top channels as bars, leaderboard, viewer line with peak by day, number tiles, platform split donut, a light 'key takeaways' report, achievement badge for a streamer's rank or personal best, and versus for compare), in post 4:5, square and story 9:16; pick one, share or download it, or download all. The page's old card stays as 'Classic'. Pages give SK.open({data, designs, variants, extra, file, text}); each page's adapter: scenepage dashStudio(type), tourpage skData, chpage chStudio (badges from /api/badges), rankpage rkStudio, eventpage trkStudio, catpage catStudio, chinapage chinaStudio, comparepage cmpStudio. Images go through /imgp so the canvas can be saved. Checked with live data on a bench (pages from this checkout, data from the live site) at every size. tests/test_sharekit.py.
- 29 Nov (37): Battlin Open (KRAFTON's BGMI platform; owner: "why this aint showing? watch parties n all?"). It was tracked (lp-battlin-open-8abb) but co-streams titled 'Battlin Grand Finals' (no 'Open') were missed and a PMGO S2 stream was in it. Live list tracker/live/lp-battlin-open-8abb.json counts kick:snaxgaming and drops CHQv9ctbV5Q (applied without restart). Code: scene._lp_match no longer treats a number as a tournament's own word ('Season 2' matched 'Track 2'); a tournament whose name starts with a brand of its own (6+ letters, not a common word: _NOT_BRAND) matches a title with that brand plus a broadcast word (finals, day N, watch party ...: _EVENT_WORDS) for its game; liquipedia._BGMI includes 'battlin' and tours() relabels stored PUBG Mobile entries; autoev.load() moves such trackers to BGMI (Kick/Twitch BGMI categories). Health 'liquipedia': each wiki's last read for crossfire/deltaforce and any wiki with an error. Merged only after the Battlin finals ended (no restarts during broadcasts). tests/test_battlin_match.py. Also events.poll: a YouTube stream taken off by hand (live list exclude, event excluded) is no longer carried over from earlier polls (it kept counting).
- 29 Nov (36): owner's answers. Kuttush (kick:kuttush17) is Bangladeshi: overrides.json not_india. Honor of Kings official TikTok accounts added to tracker/live/tiktok_scene.json (hokglobal, hokphofficial, hoklatam, hokbrasil, honorofkings.og.id, hok.esports.my; found by web search, 29 Nov). The four weaker Twitch India channels stay (all have Indian evidence). CrossFire and Delta Force tournaments: Liquipedia wikis 'crossfire' and 'deltaforce' added to liquipedia.WIKIS; a wiki missing from the saved list is now read once at start (fetch_once(only=...), keeps the 6-hour schedule). China reads every 2 minutes (was 5; owner) and also reads the CrossFire and Delta Force lists on both platforms (ids learned from the main lists: Huya gid, Douyu cid2), about 20 requests a read, 1.5 s apart.
- 29 Nov (35): China (owner: "we need to track China as well"; he picked a separate China section). tracker/china.py reads Huya (cache.php LiveList, pages 1-4 + Honor of Kings gameId 2336 pages 1-2) and Douyu (gapi/rkc/directory/mixList 0_0 pages 1-4 + 2_181 pages 1-2) every 5 min, 1.5 s apart, started from track.py (CHINA=false stops it). The numbers are each platform's popularity score (Huya totalCount, Douyu ol), NOT viewers (one room shows 2.5M-5M): they live only on /global/china (chinapage.py, /api/china) and must never be added to a viewer total, tournament peak, ranking or chart. Kept in memory + kv china_now / china_day (today's highest score per room and game, IST day). Esports rooms: title/name regex (总决赛, 联赛, KPL, LPL ...; 决赛圈 and 赛季 excluded), tagged official (官方/赛事 in the name), co-stream (陪看, 二路, 解说) or esports. Chinese game names map to the site's names (china.GAMES) for covers. Avatars via /imgp (msstatic.com, douyucdn.cn added). A platform that fails keeps its last rooms. Bilibili's list needs wbi signatures (-352) and Douyin shows a captcha: not read. Secnav 'China' link on worldwide pages; /china redirects to /global/china. tests/test_china.py.
- 29 Nov (34): mobile and share cards (owner). Phones: the games grid is a vertical list of 10 with 'Show all N games & categories' (was a sideways strip); 'Tournaments live now' cards stack. Share cards: every page's loadImg goes through /imgp?u= (web.imgp: Twitch / Kick / YouTube / TikTok image hosts only, https, no redirects, images only, 3 MB, kept in memory, cached a day) because YouTube and Kick images don't allow a canvas to be saved, so share cards fell back to no logos. Rankings page: intro line and notes paragraph removed. Top bar: one line, 'BETA · Live numbers are exact. History and rankings still filling in.' Twitch India (12 channels, owner's screenshot): all have evidence (chat language, bio, titles; InvadingDarkness is the owner's 'Indian' override, British Indian). China: platprobe now checks Huya, Douyu and Bilibili live lists and Douyin from the server (health platform_probe, with JSON key shapes) before a reader is built.
- 29 Nov (33): owner's review against Esports Charts. (1) Chess is Sports, not Gaming (scene._SEC_FIXED; ChessBase India was #2 in India YouTube Gaming). (2) Rankings speed: overrides.blocked_names() rebuilt its set on every call (once per channel per request); ranks.top now indexes channels by (platform, country) once per set of rankings (_subset), caches the game list, creator keys, blocked sids and the worldwide top 50; /api/topch keeps a result until the next rankings (key has ranks._R['at']). A worldwide all-platform list took 29 s on the server. (3) Logos: resolve_art also tries the name without an edition ('... - Special Edition', '(2005)') and Twitch's category search with an exact match once case, accents and punctuation are set aside; 'Call of Duty' / 'EA Sports FC' categories use their current game's cover (ART_AS). (4) Esports page: ongoing tournaments in the table, UPCOMING and RECENTLY ENDED in a column beside it (ended ones were listed as ongoing). (5) PGL Major Singapore 2026 had no Liquipedia dates, so readings from 27-31 Oct (another event) stayed under it: 631K peak on 31 Oct vs Esports Charts 547,502. tracker/live/tour_dates.json gives hand dates (live list); liquipedia.tours() applies them, and merge_aliases moves readings from before the start back to the league ('PGL'). (6) Honor of Kings events on the Arena of Valor wiki get game 'Honor of Kings' (Nation Clash's HoK streams had been taken off as another game). Not done: Twitch / Kick India rankings beyond the top 25 need sign-in; asked the owner for a screenshot.
- 28 Nov (32): scanfix plan 1 (deployed b268e6d, not applied) had the FFWS final at 906,083 at 9:21 PM: the scan saved every 20 minutes during the final, plan 1 joined readings only under 10 minutes apart and counted each for 2.5 minutes, so the added TikTok viewers came and went. Plan 2 (kv fix_ffws_final_plan2): JOIN 25 minutes, EDGE 10 minutes (half a scan apart), and only streams the tracker never counted in the window (partly counted ones, mostly Kick with counter gaps, keep the tracker's readings). Apply stays the live list's "fix": ["apply-1"].
- 28 Nov (31): owner's OKs (28 Nov, 22:31 UTC): correct the FFWS final, use the tracker's 117,225 for CEGC worldwide, keep 2 backups. tracker/scanfix.py, run once from the minutely loop (events.run_fast_forever): (1) CEGC: each 3 Nov 'tour:global' sc_reg reading above the cegc tracker's total at the same moment (within 2 min) is capped to it, sc_tour global peak recomputed (kv fix_cegc_3nov_v1). (2) FFWS final (lp-ffws-global-17ea, IST day 2026-11-28, events.broadcast_windows): every sc_tour_ch channel of that day that the tracker's rules accept (events.relevant with the title the scan had; YouTube: only videos in sc_vstreams whose title passes, within the video's time; elsewhere left out when live over 1.5 x its minutes on the event + 15 that day) has its scan readings (joined in a line under 10 min apart) added to each 2-second total where the tracker had no reading of it within 90 s; kind by events.kind_of; ev_samples / ev_streams rows added, event_peak_break rebuilt, page copies dropped. Two steps: the plan is saved first (kv fix_ffws_final_plan, /api/health fixes.ffws_plan) and applied only when tracker/live/lp-ffws-global-17ea.json has "fix": ["apply-1"] (live-list commit, no restart); kv fix_ffws_final_v1 when done. Test: tests/test_scanfix.py. (3) Backups: BACKUP_COPIES (default 2) replaces BACKUP_KEEP (3 in .env made from the example, no longer read); backup.prune() at start. Also: tournament page and esports table use the tracker's own peak and day peaks where it covers the region (worldwide tracker on worldwide pages, India tracker on India pages); the table shows a tracker not counting as off air (0, no streams) like the page.
- 28 Nov (30): tournament pages' peak by day from the tracker no longer depends on someone having opened the tracker page since the last restart: scene._trk_history falls back to the copy saved on disk (eventpage._disk_load, under 6 h old), else starts eventpage._refresh in the background. (CEGC India page: 3 Nov 46,365 from the scan vs its tracker's 117,225.) After the 29 Nov 03:00 IST work: WAL reset (5 MB), disk 15.5 GB free, nightly backup made in ~2 minutes with the one-step copy. Known, not changed: CEGC worldwide peak 125,648 (3 Nov 09:56 UTC, scan, still includes the Portuguese channel the tracker dropped on 3 Nov; that day's per-scan readings are gone, so fix_tours can't recompute it) vs the tracker's 117,225.
- 28 Nov (29): disk. 03:06 IST 29 Nov the nightly backup and the weekly zip ran together and free disk fell from 9.2 to 3.8 GB (DB 6.4 GB, WAL 2.3 GB, 3 backups kept). backup.make: copies in ONE step (pages=-1: one consistent read; in pieces every tracker write restarted the copy from page 1, so it could run for hours), refuses when free < DB + WAL + 3 GB (RuntimeError, logged as 'Nightly backup failed: not enough disk'), and removes *.part (half-made copies, as big as the database) at start, on failure and when the tracker starts. reportzip: tick() doesn't start a zip below 6 GB free; a build stops below 3 GB (not sent, tried again in 30 min). Test: tests/test_backup_disk.py. Owner decision pending: keep 2 backups instead of 3 (BACKUP_KEEP) or move them off the server; at ~6.5 GB each, 3 backups + DB + WAL leave little room on the 48 GB disk.
- 28 Nov (28): after the FFWS final. (1) The first weekly report zip (Sunday 00:00 IST = 18:30 UTC Sat) read each table in one statement; one read of the week held the WAL for hours (1.9 GB and growing ~30 MB/min, 'reset busy' with 352,352 pages copied, disk 9 GB free), and the checkpointer, finding the log over INTERRUPT_PAGES, interrupted every page read and held writes ~15 s every 2 minutes, so heavy pages never rebuilt. reportzip now reads in slices (_by_rowid: 100,000 rowids per read with the period filter; sc_samples hourly one hour per read on its ts index); a restart re-runs the zip (flag not set) with the sliced reads. (2) store.checkpointer: after an interrupt round still finds the reset busy (an un-interruptible reader: zip, rankings), it waits CALM_SEC (30 min) before interrupting again. (3) eventpage._settled: a cached copy that says live but whose last reading is over 10 minutes old (and no live-counter memory) shows off air: the FFWS page showed 12 streams 'live' with frozen numbers for 2 hours after the final. (4) A tournament with a tracker is live only while its tracker counts: tour_data shows now 0 / no live streams and _tour_list leaves it out when _trk_merge gives None (the esports table already did; after the final the FFWS page had 8 leftover streams, 194 viewers). Known, not changed: FFWS peak on the tournament page / table 885,028 (scan, 15:49 UTC, includes TikTok VN/BR ~47K the tracker missed) vs the tracker's 877,877 (15:56 UTC, 130 streams, no VN/BR TikTok): both undercount; a correction (adding the scan's TikTok readings to the tracker's ticks) needs the owner's OK. The overview's categories list is capped at 200 (worldwide the tail under ~500 viewers, ~0.9M in all, is not listed, so the list sums below the total by design).
- 28 Nov (27): file-handle leak, the cause of the 28 Nov FFWS final outage (site stopped answering ~7:08 PM IST, watchdog restart 7:13, tracker not counting 13:38-13:49 UTC) and very likely of earlier hangs during broadcasts. store._READERS was a plain set holding every per-thread read connection, so each short-lived pool thread (events.poll makes new pools every poll) left its connection open for the life of the process: about 2 handles each, past systemd's default soft limit of 1024 within about an hour of a busy broadcast ('Too many open files' in the log 65 minutes after the restart). Now a WeakSet of _RConn (sqlite3.Connection subclass, which can be weakly referenced): a connection closes with its thread. track.py raises the soft RLIMIT_NOFILE to min(hard, 65536) at start. /api/health gains open_files {n, limit}. Test: tests/test_reader_leak.py (old code: 381 connections held after 60 pools; now 0). Note: SQLite keeps a few closed handles on the db file for reuse, so n settles around 100-200 rather than 0.
- 28 Nov (26): audit, part 2 (tournaments). Tournament pages, the esports table and the live tournament strip now take the site's tracker of the event as the source while it is counting (scene._trk_merge, _trk_now from events._MEMROWS): a worldwide tracker (preset scene_world) gives the list and counts on worldwide pages and its Indian streams (events.stream_india, the tracker page's INDIA filter) on India pages; an India tracker gives them on India pages and adds to the scan's list on worldwide ones. A worldwide tracker's peak is no longer shown as India's (India's table had FFWS 557,997 now / 633,467 peak and PMGC 594,305, all worldwide; India's own PMGC peak from the scan is about 315K). Worldwide pages now list the trackers too (_tracked_events was India only). Peak by day and today's line come from the tracker page's copy in memory (_trk_history, no database read). FFWS at the time: tournament page 63 streams, tracker 145. TikTok on automatic trackers: a TikTok title the site's tournament matcher puts on the event counts (events._tour_named; 13 FFWS TikTok streams, ~47K, were on the tournament page but not the tracker, whose match words are longer). _T_NOT += tier list, podcast (TABBY 'PMGC FINALS TIER LIST' was PMGC's only 'live' stream). Public wording names TikTok. The a0a0024 India 'now' override was replaced before it deployed. tests/test_tour_merge.py; test_tours extended; test_pmgc_verify reasons updated.
- 28 Nov (25): site audit (owner: 'everything should be proper without discrepancies'). Checked: overview vs live card vs channel page for 32 top channels (overview and /api/chlive agree; /api/channel 'now' was minutes to hours old: the channel page now uses the 2-second count for its header and live row, chpage LV.checked); India totals = sections = categories = platforms (exact); category counts vs category pages; India flags (Bangla news channels correctly Indian); game vs title (clean); rankings (no duplicates); 25 main pages 200 and under 1.3 s. Fixed: worldwide total had 337K of small Twitch streams (_TWFULL tail) in the total but in no section (sections now include it under Other, live_total too); one category name per spelling (scene._canon_cat: Twitch 'ROB RUN' vs Kick 'Rob Run' made the category page show the wrong list); a Kick/Twitch channel the platform still shows live but one scan's listing missed stays in for up to 30 min (rows 'carried', 'found'); tournament pages use the site's tracker's watching-now when larger (FFWS 154K tracker vs 14K scan).
- 28 Nov (24): owner OK'd a deploy during the FFWS Global Finals ('start tracking from now, it's live'): forced with [live] so the regional searches and official/watch-party rule from (23) run during the final.
- 28 Nov (23): owner (FFWS event page): 'Official & live streams' listed creators; no Brazilian co-streamers. Automatic trackers (autoev v3): official_rx per game (autoev.OFFICIAL_RX: the publisher's channels by name, e.g. Garena / Free Fire Esports / FF Esports; PUBG MOBILE / KRAFTON) with official_strict: everything else, Liquipedia-listed creators too, is a watch party (events.kind_of); stored streams re-labelled once (events.relabel_once, kv ev_relabel3:<key>). world_queries per game (autoev.WORLD: BR, MX, ID, TH, VN, BD, PK, SA ... in local words: 'ao vivo', 'mundial free fire', 'nobar', 'izle'). FFWS regex also matches Portuguese/Spanish 'mundial de free fire', 'final mundial ff', 'copa do mundo de free fire'. Automatic trackers drop titles matching scene._T_NOT (players naming the event). Test: tests/test_autoev_kind.py.
- 28 Nov (22): TikTok across the site (tracker/tiktok.py, own thread): follows SEED official accounts + every TikTok linked from Kick/Twitch profiles (ch_profile.links) and YouTube About links (kv ev_about) + tracker/live/tiktok_scene.json add/remove (no restart). Live accounts re-read each minute, the rest in turn, 2 requests/s; pauses 10 min if TikTok keeps refusing. scene.cycle reads tiktok.rows() (no network in the scan); TikTok is never Indian (india_why: banned in India), so it shows on the worldwide pages and rankings. /api/health 'tiktok'. Channel/API sid regex accepts tiktok:. Moments links removed from the event and category navs.
- 28 Nov (21): owner: Esports Charts' PMGC peak 754,696 vs ours 594,305; track Facebook, TikTok and other sites. tracker/platprobe.py (health platform_probe, every 30 min or when tracker/live/tiktok_check.json changes) showed: TikTok's public room JSON (api-live/user/room) answers from the server (the /@x/live page shows a captcha: not used); Facebook redirects every logged-out request to its login page (not tracked: needs a Meta app with Page Public Content Access, or a login, which we don't do); loco.com and rooter.gg answer. TikTok added as a platform (platforms.py: tiktok:<handle>, listed accounts only, count every 10 s; userCount = watching now). PMGC preset tiktok.official: pubgmobile, pubgmobileesports, pubgmobilethailand, pubgmobile.latam, pubgmobile.esports.id (their last lives were Gauntlet Day 2). A TikTok account counts only while its title names the event (events.relevant). Live list key 'tiktok' adds more. Test: tests/test_tiktok.py. The channel page header now follows /api/chlive.
- 28 Nov (20): follow-up to (19): _canon no longer merges the bare league ('VCT') into a regional edition (merge_aliases had been pulling every VCT co-stream into 'VCT Pacific: Kickoff SA'). Clean-up flag now scene_fix_tours_28nov_c (also run from the events minutely loop; result in /api/health tour_fix). VCT SA: 31 channels to 5 Indian ones; its 23-25 Nov totals still include the old readings (raw readings kept 3 days only). FFWS lost cr7horaa and 2 others. PIC 2026 and CEGC lists unchanged: no rule proves them wrong; titles now recorded per channel for checking.
- 28 Nov (19): owner: the site's other tournaments (PIC 2026, FFWS, ...) list wrong channels. Found: 'VCT' alone was filed under the one active edition 'VCT Pacific: Kickoff SA' (Brazil, Taiwan, Japan, EU co-streams); a league tag on another game's stream counted ('FFWS' on a PUBG Mobile stream); people playing the game who name the event ('12 H DE FREE FIRE ... FINAL FFWS'). scene: _region_ok (a regional edition needs its region in the title, both in _lp_match below strength 4 and in _canon), _game_clash (league tag vs the stream's esports game), _T_NOT += rank push, gameplay, rush, conqueror, road to, 'N h de', marathon, subathon, TDM. sc_tour_ch has a title column now (the title that filed it), shown under each channel on the tournament page. fix_tours_once (kv scene_fix_tours_28nov, run from merge_aliases): channels of active tournaments playing another esports game, or outside South Asia for an SA edition, taken off; totals recomputed from the readings still kept (KEEP_DAYS=3; older totals stay).
- 28 Nov (18): owner: PMGC watch parties include streams not doing a watch party, and some are missed. Audit of Day 1/2 (700 rows): every title names PMGC/Gauntlet and peaks fall inside the broadcast; 12 small streams named another game/show (Bigg Boss, Last of Us, Vanguard, FFWS, GTA6, rank push, upskilling, #shorts live, Classic): now caught by events.OTHER_SHOW (checked before the watch-party words) and NOT_WP, and the 12 put on the live list exclude. Scan cross-check (/api/tour?t=pmgc-2026): only 3 non-official channels the event missed (RAZR DANI YT, MGhost, kick jonathaangaming1), added to the live list import.
- 28 Nov (17): PMGC Gauntlet Predict & Win answers, final top 10 and notes saved in docs/predict-pmgc-gauntlet.md for the owner's end-of-tournament recap (he will ask for it later). Winners share card: button under the list on /predict/pmgc.
- 28 Nov (16): PMGC Gauntlet Predict & Win results. The owner's admin save did not reach the site (public state had no answers; cause unknown, the admin action now reports any server error instead of failing silently). pmgc.FINAL holds the results and is used when no answers are saved in kv (an admin save still wins). The public page shows a FINAL RESULTS winners card (podium top 3, ranks 4-10, the 8 answers) once all 8 are settled (board 'final'). Top 3 from the owner's CSV: why.ranveer 847, bunty_bgmi17 644, atash_20_09 639.
- 28 Nov (15): live list key "import": [yt:UC id / kick:slug]. events.import_scan (minutely loop, every 10 min) copies the live scan's readings (sc_samples, every few minutes) into ev_samples (and ev_fine when that day has it) for each broadcast day that ended (events.broadcast_windows: first official reading to the last at >=10% of the day's official peak; 30 min before, 10 min after). YouTube needs the scan's video (sc_vstreams); Kick uses kick:slug. Only gaps are filled where the counter has readings (into the counter's own vid). Once per streamer per day (kv ev_imp:<event>:<sid>:<day>). Totals (ev_ticks) and already-sent daily CSVs are not changed. First use: MazyisLive (PMGC titles without 'PMGC'). Also eventpage keeps a disk copy (data/evcache/<event>.json, at most once a minute, served up to 6h old after a restart while the first build runs). Test: tests/test_scan_import.py.
- 27 Nov (14): deep.lifetime_once (every 10 min, 12 channels a round): every past video / Short / live stream since the channel started for ranked channels whose 2026 backfill is done, biggest first; YouTube only while over 60% of the API allowance is left (up to 3,000 videos a channel, _api_videos 60 pages); Kick / Twitch from their own APIs. Marked kv life:<sid>. Progress in /api/health "lifetime_videos". YouTube gives no past subscriber / view history and no past live-viewer peaks: those exist only from when this site started reading (27 Oct).
- 27 Nov (13): Channel pages load instantly more often: /api/channel cache ttl 15 -> 30 s, so a built page is served up to 6 h old while it rebuilds and is kept across restarts (the long saved cache); _warm_more also builds India's top 400 and the world's top 200 channels (rankings, 7-day peak) when their copy is over 2 h old, never while an event is on air.
- 27 Nov (12): tracker/reportzip.py: weekly (Sunday 00:00 IST, the 7 days before) and monthly (1st 00:00 IST, the month before) zip of every table as CSV to the owner's Telegram bot, from the minutely loop on its own thread; read-only sqlite connection, CSVs streamed to data/reports/<label>.tmp, big tables split per 1M rows, zips split under 45 MB. Left out: users (emails), api keys, kv, Predict & Win players / picks, ev_fine; sc_samples comes as hourly peak / avg per channel. Status in /api/health "report_zip". tests/test_reportzip.py.
- 27 Nov (11): Daily CSV to the owner's Telegram bot (TELEGRAM_BOT_TOKEN / OWNER_TELEGRAM_ID in the server .env): eventlog.send_day_csv, from the minutely thread, 15 min after each broadcast ends, once per broadcast (kv ev_csv_sent:<event>:<start>; retried every minute until Telegram says ok). One row per stream: date, rank, channel, platform, type, region, peak, peak time, average, link. The result shows in /api/health "recent" as "Daily CSV <file>: ok / no bot / telegram 4xx".
- 27 Nov (10): Streams share card: the blue bar is replaced by a small viewer line per stream (peak marked) and "avg X · peak 9:42 PM" under the number (owner's pick). Data: eventpage out["spark"] (top 15 streams per region, 60 points each, served with the series). Story 9:16: the streams and leaderboard cards are drawn tall with 15 rows; other cards keep the centred card.
- 27 Nov (9): Owner: logos missing on the streams card, no story ratio, add "by letsgrowesports" under each title. The streams card preloaded logos for the top 10 of all streams, not the picked region (fixed: .filter(inReg)). Every share card has a small "by letsgrowesports" line under its title (event, history, channel, tournament, predict, crowd results, India / sector, rankings, compare, category). The event share window has POST 4:5 / STORY 9:16: toStory() puts the same card into 1080x1920 (content centred at 284 px, the green bar at the bottom, the background carried on). Don't redesign the cards again without the owner asking.
- 27 Nov (8): Owner: the five new straps look worse than the green bar, and "letsgrowesports" is repeated too much. The green bar stays (strap.js keeps only it; the new straps and the logo loading are gone, the font loading stays). Every share card now names the brand once, in its strap or footer: the top "LETSGROWESPORTS" line and the "For more: live.letsgrowesports.com" line are gone from the event, channel, tournament, predict, India / sector, rankings, compare and category cards; the India / sector footer no longer repeats the name before the site. The X / Instagram share texts still carry @letsgrowesports.
- 27 Nov (7): Share cards restyled to the rankings card look the owner likes (Barlow Condensed 700 numbers and titles, 600 labels); the event leaderboard card is a #1/#2/#3 podium with logos plus rows 4-10. The bottom strap is shared: static/brand/strap.js (served at /brand/strap.js with the transparent wordmark /brand/lge-white.png, same origin so the canvas is never tainted) draws lgeStrap(ctx, W, H, {when}); lgeReady() loads the logo and the card fonts first (a font the page hasn't drawn yet fell back to Arial). Styles a-e are the options sent to the owner; "old" (the green bar) stays the default until he picks, then set the default in strap.js and move every card on the site to lgeStrap (chpage, tourpage, predictpage, crowdpage, scenepage, rankpage, comparepage, catpage still draw their own). Previews: install Barlow from npm @fontsource and route fonts.googleapis.com in Playwright, else they render in Arial.
- 27 Nov (6): Share cards follow the India / outside India choice (owner: "if I choose India and click share it shows the entire category"). wpByPeak(all) merges YouTube + Kick by who and filters by the picked region (all=true for the total / split cards); the board, streamer, champion (battle) and streams cards and their X texts say the region (title line "... // IN INDIA", rank "of N watch parties in India"); the streams card marks Kick / Twitch streams; the board text no longer reads the empty roster.
- 27 Nov (5): A stream taken off by hand (tracker/live/<event>.json exclude) now also leaves the last-broadcast leaderboard and the by-day lists (events.taken_off), not only the count: Gamezo Tech still showed on Day 1's board with 15 viewers from before it was excluded.
- 27 Nov (4): Ended streams and the end of the day. PMGC Day 1 public data showed streams counted after they ended, with the video's TOTAL views as the number (Snax 199,552 from 22:32 to 22:37 IST, Cr7 HORAA 14,122 flat for 15 min, Barış G 11,263, ZGOD 2,922 for 17 min): the live counter said "N views" (not live), the fallback watch page (yt-dlp) still said live with total views, or failed and the "err" never counted as a miss, so the stream stayed with its old search-result number. The total spiked to 4.06 lakh at 22:36 (the day peak 4.99 lakh at 20:21 is not from this). events._count_one: once the counter says not live, the page's number counts only within 1.3x (+300) of the last live count (_LASTC, 10 min), and a page error means ended. check_video also requires live_status is_live. events.broadcast_over: once the official passed 20,000, official under 10% of this broadcast's official peak = the main broadcast is over (Day 1: the 136K English stream ended 22:33, a 1,282 regional stream kept the day on air until 22:47 while LoLzZz streamed scrims and reached 44,672 at 22:47); on Day 1 the official never fell under 24% before the end. fast_tick and the poll record nothing then, stats shows off air (is_over). EVENT_OVER_PCT changes 10%. Leaderboard: the other platform's peak sits on a small second line ("YT / KICK 4.5K") so the table fits a phone. tests/test_ended_streams.py. Day 1's stored numbers are not corrected yet (needs the owner's OK).
- 27 Nov (3): Bios and the same streamer on YouTube + Kick (owner: "Ansh YT clearly says Nepali"; "if a streamer streams in both Kick and YT merge them, show the peak in whichever it is and a slash with the other"). YouTube country settings are wrong for Nepali streamers (Ansh YT, Cr7 HORAA, SuKu, ZEVEN all set India). events.yt_about reads a YouTube channel's About page (description, links, handle) in the background, 1.5 s apart, kept 7 days in kv ev_about:<cid>. events.who_map(event) maps every Kick / Twitch stream to the same streamer's YouTube channel: the YouTube About link kick.com/<slug>, the Kick profile's YouTube link (profiles.links), or the same name (_norm_name); rebuilt every 10 min (1 min while About pages are still being read). stream_india order now: live list (also matched on the merged streamer) > cache > bio says Nepal / Bangladesh / Pakistan / Sri Lanka / Bhutan (BIO_ABROAD, unless it also says India) > bio says India (BIO_INDIA) > country > same-name YouTube > tournament verdict > scan; a verdict made before the About page is read is kept 1 min, not 30. eventpage puts "who" on every stream (split events); wpBoard groups by who: one row, the bigger number, "/ KICK 4.5K" after it (row and share card). tests/test_pmgc_split.py covers all of it. Corrections still go in tracker/live/pmgc.json not_india / india (no restart).
- 27 Nov (2): India / outside India accuracy: events.stream_india now goes owner live list (tracker/live/<event>.json india / not_india, no restart) > YouTube channel country (sc_channels, persisted) > a YouTube channel of the same name for Kick / Twitch (_norm_name: anshyt = Ansh YT) > the live scan's verdict for the tournament (sc_tour_ch.india) > the scan's current verdict > title rules. First version (scan memory only) put Star Anonymous (PK) in India and 8bit Thug out after a restart.
- 27 Nov: PMGC watch-party rankings split India / outside India (owner: the split only there). Worldwide events (preset scene_world) get split_in; every stream in live / last_broadcast.streams carries 'in' from events.stream_india (the site-wide scan's own India verdict for the channel when it has it live, else scene.india_why; cached 30 min per channel). Event page: ALL / INDIA / OUTSIDE INDIA on the stream list and the watch party leaderboard (which, for an event without a hand-made roster, now lists every watch party: live now, or the last broadcast's peaks) and its share card. last_broadcast keeps 300 streams (was 100). Fix: PMGC's Kick list and its official / watch-party streams no longer mark channels Indian on the India pages (_curated / india_known skip scene_world presets; amigomvp, 3lok, PUBG MOBILE Türkiye were counted Indian).
- 26 Nov (22): Watchdog (autoupdate.watchdog, WATCHDOG=false to stop): every 30 s the tracker asks its own web server for /api/health; 4 misses in a row (2+ min, not in the first 6 min after a start) logs where every thread is stuck ('Watchdog: ...') and restarts in place. Back at 19:03 IST after the second hang (self-update restart).
- 26 Nov (21): The site stopped answering again at ~18:55 IST (even /api/health; cause not seen: no server access from here). Guard: after a restart with a tournament on air the worldwide scan waits 3 minutes; while a tracker counts 100+ streams it runs every 20 min (SCENE_BUSY_SEC 1200); PMGC feeds capped at 110 a poll, trusted channels 10 a poll.
- 26 Nov (20): Site stopped loading at 18:40 IST (PMGC Day 1, 200 streams): the worldwide scan (8,000 streams, 328 s a cycle, store 148 s holding the write lock), WAL 3.1 GB, load 8, and eventpage.data() rebuilding the stats in the request once its copy was 5 minutes old, so request threads piled up. Now eventpage.data() always answers from its copy and rebuilds in the background; scene.run_forever runs the worldwide scan every SCENE_BUSY_SEC (600) instead of back to back while a tracker counts 100+ streams. Deployed with [live] (site was down). Also seen: YouTube answers yt-dlp watch-page checks with 'Sign in to confirm you're not a bot' from the server.
- 26 Nov (19): autoupdate no longer stops on files the tracker rewrites itself (exports/ etc.): only a local edit to a file the incoming commits change blocks it (named in the log). On Day 1 the self-update silently never ran, so [live] commits needed a manual deploy.
- 26 Nov (18): No restarts while people are on the site (owner). Live lists: tracker/live/<event>.json (youtube / kick / twitch channels to check every poll, exclude = video or channel ids taken off, count = counted without checks), read again when the file changes (events.live_list, 10 s cache; preset() merges its Kick/Twitch channels). autoupdate checks every minute (AUTO_UPDATE_MIN 1): commits that only touch tracker/live/ are pulled with no restart, on air or not; code waits for the broadcast to end ([live] in a commit subject still forces it: only with the owner's OK). To add a watch party mid-broadcast: edit tracker/live/pmgc.json, merge, live in ~1-2 min. Installed during Day 1 with the owner's OK (one restart, 26 Nov ~17:40 IST).
- 26 Nov (17): Fixes during a live broadcast without the owner: autoupdate now checks every 3 min (AUTO_UPDATE_MIN) and, while a tournament is on air, still updates when a new commit's subject contains [live] (restart ~30 s). Tournament pages (/e/, /t/) never show the sign-in popup (owner: anyone can see PMGC stats). PMGC Kick list + ghatak, mortal, sinisterplayss, mafianinja, deltapubgm, engineerytgaming, amigomvp, 3lok, bloodthrust, rohanmodhera, leovent18, regaltos, dynamo, 8bitthug, lolzzzgaming.
- 26 Nov (16): PMGC Day 1 live fixes. (a) The event writer fell behind (2-second writes for 130+ streams, plus a per-tick kv read and 130 ev_streams updates) and the DB history stopped at 16:55 IST while the live counter ran on: _writer now writes everything queued in one hold of the lock (up to 200), ev_streams is updated only on a new stream peak or every 30 s (_PKMEM), the peak make-up kv is read once (_BEST); 'Event writes behind: N queued' is logged past 300. (b) recover_once(): tracker/recover/*.json (the site's own /e/pmgc/data totals + every live stream's viewers, saved every 2 min from 17:09 IST while the queue was lost to the restart) written back once (kv event_recover_v1:<file>). (c) Coverage: always_check + 14 YouTube watch parties found live by hand that searches missed (SOUL Regaltos, Dynamo, Amya, Kafan, OSAL, SiNiSTER, NERXOx, MAFIA_IS_LIVE, DELTA, ROBIN SA, DrChemist, DOBBY, Anny, SAVA); every poll now reads the feed of every channel that carried this event in the last day (_event_channels) and 30 trusted channels in turn (_trusted_slice), up to 160; /live page checks only for listed channels not found (10 a poll). (d) Load: world queries 7 a poll, scheduled counts only -90..+20 min of their start (60), card reads 10 a poll, chat checks 6, trust checks 3. (e) official_rx: PUBG MOBILE's regional channels (YouTube / Twitch / Kick names starting 'PUBG MOBILE' / 'pubgmobile', Korean, Arabic) are official. (f) NOT_WP: 'leaks' (Gamezo Tech). (g) Live list shows only streams with viewers > 0.
- 26 Nov (15): Scheduled watch parties (owner: add the scheduled streams now). events.scheduled_search: YouTube's plain search (wptrust._search_past, upcomingEventData = scheduled + start time) for the preset's first 6 queries + all world_queries; scheduled streams starting within -3 h..+6 h whose title passes relevant() go into events._SCHED (max 200; dropped 3 h after their start if never live). Runs in a thread on the 1st and every 5th poll from 3 hours before next_start and while on air. Each full poll asks every scheduled one (up to 150) for its live count, so it is counted from its first live minute even when the live search ranks it low. Their channels' history (wptrust Live tab) is read before they start (_candidates includes _SCHED). Admin tracker page lists them (start time, channel status, Exclude).
- 26 Nov (14): Watch-party trust (owner: check channels before they go live; chat only for sus ones). tracker/wptrust.py: a YouTube channel is trusted when it carried a PUBG Mobile / BGMI tournament before: a counted watch party in this site's trackers (ev_streams, not today's pmgc), a PUBG Mobile / BGMI tour in sc_tour_ch, a past live stream ('Streamed ... ago') found by 33 YouTube searches of PMGC 2025/2024, PMWC, PMSL, PMPL, PMNC, BGIS, BMPS in each region's words (QUERIES), the presets' always_check streamers, or, for a channel that shows up unknown, its own Live tab (last ~30 streams, read once). PAST_RX decides what counts as a PUBG Mobile / BGMI tournament. Kept in kv wp_trust, searched again daily. events.chat_due now reads chat only for 'new' channels (checked, no such history); trusted ones and not-yet-checked ones are skipped. Title check still applies to everyone. Admin tracker page shows trusted (with the evidence) / checking / new channel + chat state. Thread started in track.py.
- 26 Nov (13): PMGC chat check (owner: read the chat). events.run_chat_checks (thread started in track.py) reads the recent live chat of every counted non-official YouTube stream of a verify tracker (ytextra._chat_start, the popout page, no quota) every 3 min (10 min once it is about the match), 12 at a time, last 150 messages per stream in _CHATV. chat_judge: 2+ messages naming PMGC / the Gauntlet / a team / chicken dinner = about the match; 0 of 40+ readable messages (or 0 of 20+ with 3+ about room IDs, custom rooms, rank push) = not a watch party: taken off the counter at once and rejected with the reason (relevant() -> chat_says_no keeps later searches from re-adding it). Chats mostly in Arabic, Thai, Cyrillic, Devanagari, Bengali, CJK scripts are not judged. Only removes, never adds; the owner's Count it wins. Admin tracker page shows each stream's chat state. Kick/Twitch: title check only.
- 26 Nov (12): PMGC watch-party check (owner: a PMGC title is not enough). Presets with "verify" run events.wp_check on every non-official stream that names the event: counted when the title says watch party / co-stream / watching / commentary (also nobar, izliyoruz, assistindo, viendo ...); left out when the event is only in hashtags or the channel name, when the title says gameplay, rank push, ranked, custom rooms, scrims, TDM, 1v4, podcast, tier list, preview, practice, 24/7, or another game, or when YouTube's game card (scene._YCARD, read once per video by _card_filter) is another game. Official channels and streams counted by hand skip it. Left-out streams are kept 30 min in events._REJ; /admin/trackers/<key> lists counted (Exclude) and left out with the reason (Count it), events.set_stream writes ev videos/excluded and takes effect at once (past readings stay). Worldwide: preset world_queries, 21 searches from each region's YouTube (ID, MY, TH, VN, TR, SA/AE, BR, MX, PK, NP, BD, MN, RU, UZ, PH, US, GB) in local words, all every poll in the first hour on air then 4 per poll in turn. Streams carried over from the last 15 min are re-checked too.
- 26 Nov (11): Visitor limits that don't hurt growth (owner: only visitor and signed in, limit visitors but not page growth). Visitors now get today and the last 7 days on channel pages (auth.trim_channel keeps periods today/7d and the 7d window of days, 'seen' flag for chpage); 30 days and all time show a 'Sign in free' cell in the stats table (scenepage panel, LK), share card falls back to 7 days. Rankings default view: top 25 (FREE_ROWS). Popup (auth.page_js pop/show): never on the landing page, on the 2nd page of a visit (pages under 30 min apart) or after 30 s, at most once a day (localStorage lgePopAt), never for bots, link previews, headless or webdriver; closing the lock bar hides it for the day (lgeBarX). Compare, filters, 30d/all-time, older streams, Super Chats, deep stats stay locked.
- 26 Nov (10): Admin Overview in detail (adminpage.overview): headline cards (on the site now and visitors today, each split signed in / not, most at once, accounts, sign-up rate today, signed in today, PMGC entries, live scan, server load, YouTube quota, code); a PMGC Predict & Win block (entries, today, last hour, changed picks, lock, entries by hour, newest 8 with IG handle and email, crowd picks with counts and % for Gauntlet #1, #1 in top 3, Team SouL, most chicken dinners, finalists, peak viewers: pmgc.admin_stats); traffic (14 days with signed-in share, new visitors by IST hour, devices, countries now/today, referrers, pages now/today with channel names); accounts (sign-ups 14 days, by country, newest 8, CSV link); trackers; site health. Reloads every 60 s, 2 cards a row on phones. Visitor stats know who is signed in: /hit passes the lge_in cookie, visitors.hit marks the session member, kv visitors_member_days keeps the daily count (starts from this deploy, earlier days show 0).
- 26 Nov (9): PMGC Predict & Win locks at the set time only (26 Nov 5 PM IST), no longer when the official stream starts (owner); pmgc.official_start is unused. store.main() publishes the shared connection only after its tables exist (a reader could see _conn set before kv existed: 'no such table: kv', the 1-in-5 test failure). IG creatives for the game (story 1080x1920, post 1080x1350) were made outside the repo (HTML + Playwright with the team logos).
- 26 Nov (8): Speed: public answers carry stale-while-revalidate (10x max-age, 30-600 s) for browsers and Cloudflare, so an expired copy shows at once while a fresh one loads; web._gate builds the full answer once and trims the visitor copy from it (single-flight), visitor rankings drop the 'games' list (169 KB -> small); pmgc._db no longer waits for the write lock when its table exists (first /predict/pmgc/api/state after a restart took 14 s behind a 25 s scan write); automatic (Liquipedia) trackers off air poll every 3rd minute. Visitors: rankings default view with peak / average / hours watched (auth.default_ranking), channel videos and past streams = newest 3 (auth.trim_videos, no history chart). Channel pages: 'best day / time to post' and 'average views by format' hidden for everyone (chpage insights() returns early; data still computed). Weekly-email line removed from the sign-in screen, popup ('Free · Privacy Policy') and the Predict page; the privacy policy still says it.
- 26 Nov (7): PMGC team logos: the owner's 16 Liquipedia logos (zip) trimmed, squared, 320 px webp in static/pmgclogos/<slug>.webp (Gaming Stars' black background keyed out, Aurora's wordmark cut to its mark, Hatyara Crew = Hustler Crew); pmgc.logo_file uses them first, so the Liquipedia fetch never runs. Predict & Win locks by itself when the official broadcast starts: pmgc.closed() reads the PMGC tracker's first official tick after 26 Nov 12:00 IST (ev_ticks official>0) and moves the lock to it; the page re-checks every 20 s. After the lock everyone (signed in or not) sees the overall results: every option's percentage, never counts (MIN_CROWD 1). Prize panel (Free UC, cash, gift cards, coupons) and default prize line. Search: scene.search returns 'tournaments' (search_tours: trackers -> /e/<key>/, Liquipedia and recorded tournaments -> /t/<slug>, 'predict'/'pmgc' -> /predict/pmgc), shown first in the site search. Tournament table: a hand-made tracker and its Liquipedia edition (CEGC + 'CEGC 2026' streamed > 3 days ago) are one row now (the older-streams rows are added before the tracker merge; tags of hand-made trackers hide their editions from no-stream/upcoming), named after the edition.
- 26 Nov (6): PMGC 2026 Gauntlet Predict & Win at /predict/pmgc (tracker/pmgc.py game, tracker/pmgcpage.py page, admin /admin/pmgc tab 'PMGC Predict'; the old BMIC admin is 'BMIC Predict'). Sign in with Google required, Instagram ID + display name, 8 questions (6 finalists multi, #1, SouL Y/N, most dinners, 3+ dinners Y/N, peak bucket 250K-350K ... 1M+, different winners 1-12, top 3 ranked), Submit enabled only with all 8 + Instagram; picks editable until the lock (default 26 Nov 17:00 IST, changeable in admin); one entry per Google account and per Instagram ID (pg_entries in tracker.db, game 'pmgc26g'). Scoring like BMIC (100 + underdog bonus; finalists per team /6; top 3 per slot /3; q4 accepts ties). Admin: results form (shows the tracker's 26-27 Nov peak and its bucket), lock time, prize line, leaderboard switch, entries (hide/unhide), CSV with emails. Team logos: server fetches each team's Liquipedia page raw (|imagedark= then |image=) and the file from Liquipedia's hashed image path, into data/teamlogos/ (served /pmgc/logo/<slug>, 1-day cache); untested from here (Liquipedia blocks this sandbox), so missing ones show initials and the owner can paste an image link per team in admin. Event page /e/pmgc/ has a Play banner. Visitor limits tightened: rankings = the default view only (all platforms, peak 7 days, top 10; any filter -> locked 'filters' with an in-page sign-in card), /api/rank locked, channel pages = live/today + last 3 streams (no 7d/30d/all totals, days, views history, Super Chats), compare locked. Sign-in popup now on every page load and new tab (no 'once per session'), not on /predict pages.
- 26 Nov (5): No links out (owner): tournament rows (ongoing, no-stream, upcoming) open the site's own /t/<slug> page; the Liquipedia credit is plain text; event pages drop links to Liquipedia / Esports Charts / Streams Charts; auto trackers carry no links. Ongoing tournaments streamed earlier than 3 days ago now show as rows with their peak and hours (were 'no stream seen yet'). Sign-in: no tick box; the sign-in screen and popup say every account gets the weekly top-stats email (unsubscribe any time: one-click link, /account); new accounts weekly=1, a returning person who unsubscribed stays unsubscribed. Visitor popup (auth.page_js pop): on opening any public page when not signed in, 'Sign in to see the full stats' with Continue with Google (straight to /auth/google), Maybe later / close / Esc / tap outside; once per browser session (sessionStorage); bottom sheet on phones; never inside frames (the home map iframe) or on sign-in, account, admin, legal, embed pages.
- 26 Nov (4): Admin portal at /admin (tracker/adminpage.py): Overview (visitors now/today, accounts, weekly-report list, live scan, load, code, trackers on air, sign-ups by day, newest accounts, visitors by country and referrer), People (search, CSV of the weekly-report list with unsubscribe links, CSV of everyone), Trackers (every tournament tracker: on air / searching / watching official, streams, viewers, peak), and the older Traffic, Health and Predict & Win pages with the same top bar. Access: an admin Google account (kv admin_emails, or ADMIN_EMAILS in .env); bind yours once by opening /admin?key=<ADMIN_KEY> while signed in (then the key leaves the address bar and isn't needed). ?key= alone still works for every admin page (_owner = key or admin session). /admin/health itself stays public (as before). All admin answers no-store, noindex.
- 26 Nov (3): Sign in with Google (tracker/auth.py, setup steps docs/SIGNIN.md). OFF until GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are in .env (owner adds them himself); then visitors get the top 25 of rankings (/api/topch, /api/rank), 7 days of a channel's history (/api/channel 30d/all totals and older days removed, /api/past, /api/videos ranges over 7d answered with 7d, /api/deep locked) and no compare; signed in = everything as before. Live pages, share cards, tournament and event pages stay open. Locks are server-side (web._gate): Cloudflare caches by URL, so signed-in pages add auth=1 to the locked APIs (page_js wraps fetch when the lge_in cookie is set) and those answers are no-store; the plain URL is always the visitor copy. OIDC code flow with PKCE/state/nonce, claims checked; users in data/users.db (backed up nightly as backups/users-*.db), session cookie lge_s signed with data/.session_key (HttpOnly, Secure, 30 days, SESSION_REFRESH_EACH_REQUEST off). Weekly report: unticked consent box at sign-in, /account toggle, auth.weekly_list(), signed one-click unsubscribe (auth.unsub_link); sending needs an email service (not chosen yet). /account: download (JSON) and delete. Privacy page gains an Accounts section when sign-in is on. Header: Sign in / avatar button on every page (person icon on phones; BETA and 'updated' hidden there so the row fits: the home search button was off-screen at 390 px before). Categories table no longer overflows on phones. Test: tests/test_auth.py.
- 26 Nov (2): Esports tournament table (owner: organisers listed as tournaments, India full of Dota, missing covers, 20 next to 400K). scene.tour_show decides what is listed everywhere (tournament table, live tournaments card, esports board tour_day, 'N tournaments today'): a real edition on Liquipedia (_lp_named) or one of this site's trackers; never '<game> tournaments', league names added up over months (VCT, LCS, FNCS ...) or organisers (Sky Esports / Upthrust Esports regexes removed from TOURNAMENTS). India lists INDIA_GAMES only (BGMI, PUBG Mobile, Free Fire, Valorant, PUBG); trackers outside them aren't shown in India. tours_overview returns one table: trackers merged with their edition (exact Liquipedia name for auto trackers, tag for hand-made; best of both peaks), sorted by peak, plus Liquipedia ones on now with no stream (incl. starting today) and 'upcoming' (next 14 days). Page (scenepage otRender): ONGOING / UPCOMING tabs, columns # / tournament (cover, game, dates, LIVE / TRACKED / ENDED) / watching now / peak / hours watched; phones keep tournament + peak (live count in the line under the name). Covers: tour_art (Call of Duty -> Black Ops 7, EA Sports FC -> FC 26, fighting games -> SF6), TWITCH_NAMES for Overwatch 2 and Rainbow Six Siege, empty cover lookups retried daily. autoev: an Indian event on the PUBG Mobile wiki (country=India / BGMI in the page) is BGMI; trackers made before re-read their page once (v 2).
- 26 Nov: tournament trackers run themselves. events.poll has two modes (events.on_air): off air it only reads the official channels (PMGC: 11 YouTube channels, in parallel; Kick/Twitch official by API); when one is live with a title naming the event (official_title), or the scheduled start is < 30 min away, or it went off < 20 min ago, the full search runs: YouTube via scene.yt_search_pages (innertube, 3 pages, IN + US for scene_world events; yt-dlp only as fallback), all queries every poll in the first hour on air then the first 4 + 2 in turn, the site-wide scan (scene_matches; scene_world = any country's YouTube), Kick/Twitch channels + categories (platforms cfg 'category' can be a list; PMGC: Kick PUBG Mobile / BGMI, Twitch PUBG MOBILE), listed channels by their RSS feed + live counter every poll (feed_live, handle -> UC id kept in kv ev_handle_ids) and a third of them through yt-dlp /live per poll. Streams found before but missed by search are kept from the 2-second counter or one live-counter request; the Data API only when the counter is failing (quota). Replays, highlights and titles naming only another year never count (events.not_live_coverage). 2-second counter: every stream every 2 s (was: under-50 viewers every 30 s) up to EVENT_ALL_FAST_MAX=150 live in all trackers, and at most EVENT_FAST_BUDGET=160 YouTube counts per round (official first, then oldest, then biggest); count_live readings under 1.5 s old are shared with the site-wide counter. Trackers poll in parallel (3). tracker/autoev.py: every 6 h (after each Liquipedia read) ongoing/upcoming (within 2 days) tournaments of BGMI / PUBG Mobile / Free Fire / PUBG, or any with 5,000+ India peak in 3 days, get a tracker (kv auto_presets merged into events.PRESETS; key lp-<name>-<hash>; official channels from the Liquipedia page's |youtube= |twitch= |kick=; none listed -> need_official False, on air while the scan sees it); max AUTO_EVENTS_MAX=4, hand-made presets win (scene.tour_tag), marked ended a day after the end date; with the server overloaded they poll every 3rd minute. AUTO_EVENTS=0 turns it off. Accuracy: PMGC's first 'broadcast' (26 Nov 06:53 IST, 240) was PUBG MOBILE Brasil's Power Camp: deleted at startup (kv ev_pmgc_clean_v1). scene.merge_aliases moves league readings onto an edition only from its Liquipedia start date and moves earlier ones back (PMGC 2026 showed a 26K peak from Nov 10, before it began); a league card folds into its edition only with what is live now. Tests: tests/test_pmgc.py, tests/test_autoev.py, tests/test_tours.py.
- 25 Nov (6): PMGC 2026 tracker (events.PRESETS['pmgc'], auto, /e/pmgc/, shows in Esports > tournaments while it runs; scene's 'PMGC' tour card folds into it). Official = PUBG MOBILE's 11 YouTube channels (main English + Pakistan, South Asia, MEA, NA, Viet Nam, Turkiye, Indonesia, Thailand, LATAM, Brasil), by channel id; streams count when the title names the event. Every other stream carrying it is a watch party (all_watch): YouTube search (5 queries), 25 channels checked directly each poll (Indian: Snax, LoLzZz, Neyoo, JokerKiHaveli, Mr Spike, Sheek, Ayogi, SID, Engineer, Spark Akhil, Crypto, Soul Aman, MortaL, Dynamo, Bixi, Shreeman, Vaadhiyaar, Mizo, iPreeet, Lady Predator; others: the three HORAA channels, Xifan, RawalPINDIZ), 14 Kick channels (one API call, PMGC titles only) and the site-wide live scan (Indian YouTube, Kick, Twitch). Titles like '2026 GC League | Gauntlet Day 1' count (scene TOURS + scene_match). Official channels are now checked in parallel (events.poll). Countdown to 26 Nov 17:00 IST (owner's time). Set 'ended': True after the finals (13 Dec). Test: tests/test_pmgc.py.
- 25 Nov (5): worldwide Twitch total = tracked Twitch streams now (2-second readings) + the long tail from the last full count (scene._TWFULL tail = full count minus tracked at count time). The full count (every Twitch stream, ~1,000 API calls) still runs every 5 min, 20 during a launch sweep; _with_full keeps it for 2 intervals + 5 min (it was 15 min while counted every 20: Twitch fell to the tracked 1.49M of 2.14M).
- 25 Nov (4): one look (owner first chose classic, then the newer clean one): polish.THEME defaults to clean (SITE_THEME=classic brings the other back), no switch link, no ?theme / localStorage. Stale profile pictures: a picture that fails to load asks /api/logo?sid= once (web.fresh_logo reads the current one from YouTube's channel page / Twitch helix / Kick's page, keeps it a day, writes it to sc_channels), then shows initials (imgErr in scenepage, rankpage, chpage, mappage).
- 25 Nov (3): overview 'Top today' rebuilt to the owner's six cards (scenepage renderHome; category / YouTube-category pages keep the old cards in renderHomeCat): Top live now (rank arrows vs 30 min ago, live rows carry `prev` from scene._prev30), Top streamers today (arrows vs yesterday), Rising today (viewers / 30-day average live viewers `norm` from ranks rows, 50+), Top watch parties now (scene._parties: tournaments + 'A x B' matches in titles, grouped; live rows carry `event`), Top games & categories today (data.games with `delta` vs yesterday from _prev_ranks '__games__'), YouTube today with VIEWS / SUBSCRIBERS / TRENDING tabs (home_lists rows carry `delta` vs the day before; trending sorted by views per hour). Platform filter (ALL / YOUTUBE / TWITCH / KICK) and WORLD / INDIA next to Category; pulse line (watching, streams, platform split); trophy on rows that beat their best day before today (scene.personal_best, built once a day) and a 'pb' share card. YouTube streams naming no game are filed under the channel's YouTube category (scene.yt_category_game; Sports, Entertainment, News ...) instead of Other, and refile_games moves the last 30 days' 'Other' rows the same way. profiles.logo_fill stores missing Twitch / Kick profile pictures in sc_channels every 30 min.
- 25 Nov (2): accuracy. Game lists (ranks.top / _world50 with a game, compare ranks, scene.rankings boards) only take a channel whose main 30-day game it is, or that game is 25%+ of its hours watched over the list's period, 7 or 30 days (ranks.plays, GAME_SHARE). This replaces 18 Nov's 'one stream of the game is enough' (owner: Free Fire / BGMI streamers in GTA lists). game_live peaks use the rankings' peak rule. YouTube game cards (the game YouTube shows under a stream) are kept in yt_card; scene.refile_games moves an Indian YouTube channel's day to the card's game when every stream that day has a card naming one game: 30 days once (kv games_refile_v1), then 3 days daily, paced by scene.overloaded. YouTube viewbots (peak above subscribers, or average above a quarter of them) are left out of the rankings like Kick / Twitch ones. Tests: tests/test_games.py, tests/test_rank_game.py.
- 25 Nov: lag and zeros. Live site: load 21 on 4 cores, scans 13-14 min (designed 2 min), write lock held 225 s by the scan's _store, WAL 1.2 GB, /api/scene builds for global categories 570-680 s. The live lists use the scan's collection time and went blank (all 0, sections empty) past SCENE_FRESH_SEC=900; now 3600, so a late scan shows the last numbers instead of zeros. scene.overloaded() (load > 2.5x cores, or a scan running past 2x SCENE_SEC) pauses the background warm-ups (_warm_more skips; _warm_forever keeps only the first 12 WARM pages); _warm_more now warms 15 India / 10 worldwide categories (was 40 each) and 40 channel pages (was 120). Health shows scan.fetch_s / store_s / overloaded: check them to see which half of the scan is slow before the next fix.
- 24 Nov (4): channel page 'Streams, last 30 days' (ytextra.past_streams): dates are exact, not YouTube's 'N ago' text ('2 weeks ago' put JONATHAN GAMING's 4 Nov stream on 11 Nov, so its peak showed '-'): start = sc_vstreams.first_ts (this site saw it go live), else yt_videos.ts (API actualStartTime) when it fits the text, else the text. Day peak = the best of the days the stream spans (past midnight), rankings' peak rule. Kept 10 min when the channel streamed in the last 12 h (else 1 h); /api/past memo and CDN 300 s. The stream on right now shows on top as LIVE (chpage #pastlive). video_stats_once reads streams that just ended first: a scheduled stream keeps its scheduling date in yt_videos until then. Test: tests/test_past.py.
- 24 Nov (3): all-platform lists show each creator once: ytextra.one_per_creator folds the same creator's other-platform channel (hand links in kv chan_links, or the same name / Kick slug / Twitch login once spaces and symbols are dropped, 5+ characters, different platform) into the best row as `also` (shown 'also on Kick 22.9K'); used by ranks.top / _world50 (platform=all) and scene.rankings (no platform). Owner saw LoLzZz Gaming (YouTube) #2 and lolzzzgaming (Kick) #3. Test: tests/test_one_creator.py.
- 24 Nov (3): compare loads per channel with every range at once (/api/compare?c=<sid>&ranges=all -> ytextra.compare_all / _block, kept 2 min in _CB, built in parallel): adding a channel reads only that one; switching range, swapping or removing is instant in the page. channel_videos(wait=False) never makes compare wait for a first YouTube read (the page re-asks every 7 s while `loading`). Chips have a grip (pointer events: mouse and touch) to drag one onto another and swap. Table fits four channels (fixed layout, label column wraps). Charts: average views per post, hours watched live running total, growth running total; the share card's chart is the hours-watched running total with each channel's name and total at its line's end. Old /api/compare?c=...&range=... still answers (one range) from the same blocks.
- 24 Nov (2): compare is fair and fast. Rank = place in the rankings page for the range (hours watched, same platform + country, channels streaming its game; non-gaming: its category), shown '#1 BGMI' (no 'of N'); ytextra._rank, cached 10 min per list. Per live day numbers (day with 10+ min live): days live, average peak per live day, hours watched / streamed per live day; average views per past stream (posts.savg). compare() no longer builds the full channel page or videos_summary per channel (live site: 81-96 s for three channels): _head (sc_channels row), _posts, _window, views_series only; logs 'Slow compare' with per-step times over 3 s. Page keeps each range's answer and fetches the other ranges in the background, so switching range is instant. Share card: RANK row first (#1 gold, #2 silver, #3 bronze like the rankings card), then peak, average live viewers, average views per video, growth, days live, peak / watch hours per live day.
- 24 Nov: compare page (/india/compare, /global/compare). Ranges 1D / 3D / 7D / 30D / 90D / 6M / 1Y / ALL. Up / down arrows = change against the same length of time just before (ytextra.compare returns `prev`, `done`, `done_g`). Kept honest: totals scaled to the days they actually cover (today counts in part), growth arrows need a whole day, 1D peaks not compared, per-post view arrows only from 90D (new posts still gaining views), posts arrows only for YouTube (Twitch / Kick VODs expire), no live arrows if the channel wasn't tracked (sc_channels.first_seen) through the earlier range. Growth = views gained (YouTube) / followers gained (Twitch / Kick) from sc_chstats; ytextra._gain returns None when readings cover < 3/4 of the range and splits a gain spanning missed days. views_series: a gain that is negative or > 60% of lifetime views is None (a missing / broken reading: LoLzZz showed '+1.04B in 30 days'). Share card (SHARE CARD button, POST 4:5 / STORY 9:16): channels, key numbers with arrows and bars, growth-per-day chart (or average views per post when YouTube and Twitch / Kick are mixed). Test: tests/test_compare.py.
- 24 Nov: one definition of '7 / 30 days' for live numbers everywhere: the rankings' window (today + the n IST days before). scene.channel periods 7d / 30d used today + n-1 before and counted spike peaks; now both match the rankings (scene.peak_ok: 10+ minutes live, not 8x+ the day's average; a stream live right now counts from its first minutes on the channel page). Compare uses the same.
- 24 Nov: manual decisions moved to overrides.json (repo root): india / not_india / block / category / reviewed / notes. tracker/overrides.py: server fetches it from GitHub raw every 10 min (OVERRIDES_URL) into data/overrides.json, used by scene.india_why, scene.name_blocked, ranks (blocked out, category override). Daily review at 23:37 IST (scheduled task) follows docs/DAILY_REVIEW.md and only commits overrides.json.
- 24 Nov: bots. Checked on twitch.tv: sazof36, pepewwwpew, crazystuff21, kendra_shepard992, biggbosstelugulives, sane1oo, venomstechgaming (live viewers >> followers) and rexar_live (banned) -> NAME_BLOCK. Rankings: a day row's peak ignored if < 10 min live or > 8x that row's average; ranks._viewbot: peak > followers or avg > 25% of followers (avg >= 30 / peak >= 50) -> not ranked; ch_profile.gone (Twitch no longer returns the login) -> not ranked. Followers: Kick from kick.com JSON; Twitch needs the owner's login: /admin/twitch-connect?key=ADMIN_KEY (callback <site>/admin/twitch-callback must be added in dev.twitch.tv), refresh token in kv 'twitch_user'. Share cards: 1-10 podium, then 11-30, 31-50, 51-70 (two columns of 10), 71-85, 86-100.
- 23 Nov: saved page copies (memo_cache.pkl) now record the code commit; on startup pages saved by other code are dropped (API answers kept), so a deploy never shows old pages (CarryisLive kept the removed platform row). Tournament page (/india/t/...) uses this site's own event tracker when one matches: its game (CEGC = BGMI, not Liquipedia's PUBG Mobile) and its peak if bigger. Esports pill invisible when selected with 0 live (.secnav a.on.z) fixed.
- 23 Nov: channel page video list has a PEAK column. YouTube: sc_vstreams per stream. Kick/Twitch past broadcasts: ytextra._broadcast_peaks from sc_daily day totals, only when it was the day's only broadcast and the day's peak fell inside it (else '-'). Linked Kick/Twitch/YouTube row removed from channel pages (wrong channels).
- 23 Nov: Twitch 'Hindi' language setting no longer decides (Twitch has no Urdu; Pakistani streamers pick Hindi; owner: sig07tv, nozyGOAT not Indian -> NOT_INDIA_SIDS); Tamil/Telugu/Malayalam/Kannada/Marathi/Gujarati/Odia still do. langsig counts Pakistani (Urdu) spellings (kia, hy, sy, ny, bohat...; chat_lang.urd): 20%+ of the Indian-looking messages -> not Indian. Twitch sweep by language (SCENE_SWEEP_LANGS hi,ta,te,ml,kn,mr,gu,or; SCENE_LANG_PAGES 5 pages each), and hinted small channels stay in _LIVE so their chat gets read.
- 23 Nov manual audit of India Twitch/Kick lists: Twitch 'Hindi'/'Tamil' tags alone no longer decide (drtyeyeball: English Tarkov streamer tagged Hindi; NevilPeasy, katchi_irl, LokiAround, Kitanas are English channels) - tags only make the chat get read. Titles in Portuguese/Spanish/French/German are foreign (India_Noob_ is Brazilian). Z4X4R is Russian (bio) - caught by profiles. Twitch's own language setting 'hi' checked OK (chessvidya, sig07tv, nozyGOAT are Hindi channels). Don't scrape TwitchTracker (their terms).
- 23 Nov: tracker/profiles.py keeps Kick/Twitch bios + social handles (Twitch helix description; Kick public API channel_description + kick.com user bio/instagram/twitter/...) in ch_profile, refreshed weekly for possibly-Indian channels; india_why uses the bio after chat (city / 'India' / +91 / Indian script there = Indian; another country = not). Indians abroad count: DIASPORA ('British Indian', 'Indian-American', 🇬🇧🇮🇳). /api/channel shows profile {bio, links} for manual checks. Test: tests/test_profiles.py.
- 23 Nov: YouTube streamer's ranking category = what it streams (top game by hours watched, 30 d -> section), both ways; YouTube's own label only when its streams don't say (CarryisLive: label Entertainment, streams GTA 6 -> Gaming). Test: tests/test_ranks_category.py.
- 23 Nov: past-titles rule needs 2+ Indian titles AND 20%+ of the channel's saved titles (Greek had 2 odd ones among 910 Apex streams). scene.INDIA_SIDS = owner's 'Indian' list (invadingdarkness), next to NOT_INDIA_SIDS.
- 23 Nov: india_known no longer takes every ev_streams channel (event trackers record streams they merely came across: Greek, an Apex streamer, got in via a 'WATCH PARTY' title). Only kind='official' or titles naming the Indian event / game (INDIA_STRONG). Each known channel keeps its source (_KNOWN['why']), shown in india_why.
- 23 Nov: langsig decides by confidence, not a fixed 150 messages (small channels never get there): Wilson 95% range of the Indian share above 15% = Indian (5 of 15 is enough), below 8% = not (0 of 45). Counts add up across streams and are saved.
- 23 Nov: Kick chat moved from Pusher (key 32cbd69e... now rejected: 'not in this cluster') to Centrifugo. chat.run_kick: POST web.kick.com/api/v1/realtime/auth/connection {client_id} -> guest token; wss://realtime.us-west-2.platform.kick.com/connection/websocket; {id:1,connect:{token,name:'js'}}; subscribe chatrooms.<chatroom id>.v2 (chatroom id from kick.com/api/v2/channels/<slug>); '{}' = ping, answer '{}'; reconnect every 40 min. Verified in a browser 23 Nov; server reachability of web.kick.com unverified (health chat_lang.kick shows it). India flag reasons: scene.india_why, /api/channel india_why.
- 23 Nov: rankings are streamers only: ranks._rows skips any channel that never streamed live to 10+ viewers on our records (Short Malouniya, an uploader, was #2 India YouTube Gaming). YouTube channels with no country set are judged by their live chat languages (chat_stream via langsig.yt_load / yt_verdict, hourly in mark_known_india).
- 23 Nov: Kick/Twitch India also decided by chat language (tracker/langsig.py): chat.py's Twitch IRC / Kick Pusher readers judge each message of possibly-Indian channels (Hindi/Hinglish/Indian script vs other; counters only, no text) — 20%+ Indian of 150+ msgs = Indian, <3% of 300+ = not; beats titles, loses to foreign signs / owner lists. Chats read: top CHAT_TWITCH/CHAT_KICK + up to CHAT_IN (250) hinted channels. Counts in table chat_lang (saved every 5 min). Also Twitch/Kick stream tags (sc_channels.tags) and past VOD titles (scene._past_titles_india, 2+ Indian titles) count. /api/health chat_lang shows progress.
- 23 Nov: India flag on Kick/Twitch rebuilt (scene.verdict / foreign_sign / _ind_letters). Was: kaomoji digits (୨୧ ੭ ಠ_ಠ ദ്ദി) counted as Indian script, Bengali/'Bangla' (Bangladesh FFWS streams), Spanish 'odia', any 'India' mention (travellers, 'Indian TTS'), one Hindi word. Now: foreign signs (other flags, Bangladesh/Nepal/Pakistan, EN/DE-type language tags, Bengali-only, other scripts) beat everything except hand-curated lists; Indian-scene marks (Bigg Boss, Scout OP, CEGC, Soulcity, S8UL, Battlin...) count; Kick/Twitch need 2 Hindi words. NOT_INDIA_SIDS = owner's 'not Indian' list (guddu_kim, olivescrossing). Hourly mark_known_india now re-judges known channels too. Test: tests/test_india_verdict.py (real 23 Nov titles).
- 23 Nov: verified live: India YouTube Gaming rankings fresh (Techno Gamerz #1, +125.2M in 7 days). Rankings run every 30 min and always at 00:05 IST (ranks._next_wait, owner's request). Test: tests/test_ranks_daily.py.
- 23 Nov: separate-process rankings run took 127 s (191,220 channels). But /api/topch kept serving the pre-restart memo copy (stale-while-revalidate, rebuild queue busy). The topch memo key now includes int(ranks._R['at']), so new rankings are served immediately.
- 23 Nov: on the server the single-pass reads were still slow (chstats pass 12 min) because the job shared the tracker's GIL with ~100 threads at load ~4/4 cores. ranks.SEPARATE (set in track.py) runs _compute in its own `python -c 'from tracker import ranks; ranks._child()'` process (read-only; writes data/ranks_cache.pkl), then the tracker load_cache()s it. Test: tests/test_ranks_separate.py.
- 23 Nov: after the sc_daily fix the job moved on to 8 GROUP BY reads of sc_chstats (latest + first reading per period), 2+ min each. Now one NOT INDEXED scan of sc_chstats (5 s per 3M rows locally); tests/test_ranks_pass.py checks it matches the old queries.
- 23 Nov: rankings job sat 20+ min on `SELECT sid, SUM(hw) FROM sc_daily WHERE day>=? GROUP BY sid` (walks the (sid, day) index through millions of 1-viewer rows) every run; rankings stayed 57 h old. ranks._rows now does one straight `SELECT ... FROM sc_daily WHERE peak >= 10` (SCAN) and sums periods, 30-day hours and top game in Python (3.6 s per 3M rows locally).
- 23 Nov: saved rankings (ranks_cache.pkl) had YouTube views gained = lifetime views (first reading missing: Rajat khiladi +2.29B of 2.29B). ranks._clean drops any YouTube views_* > 60% of views_all, on load_cache and after every compute. Test: tests/test_views_clean.py.
- 23 Nov: rankings page showed 0 channels for hours after a deploy: /api/topch answers built before ranks.load_cache finished (updated=0) were kept in the memo and at Cloudflare. web.api_topch now never keeps an updated=0 answer (dropped from _MEMO, X-Short-Cache) and drops a stale empty copy once rankings exist. Test: tests/test_topch_empty.py.
- 23 Nov: health showed `Ranks: interrupted` (the checkpointer's reader interrupt) after a 30-min run; the 2-day-old cache was also refused, so rankings went blank. `store.protected()` keeps a thread's reads out of the interrupt list; ranks.compute runs inside it. load_cache now loads any age.

- 22 Nov: rankings still not updating after 74d777c: ranks.compute ranks every channel for every metric and scope in Python, and the GTA 6 sweep added hundreds of thousands of 1-viewer channels, so a run never finished. Channels that never reached 10 viewers and have under 1,000 subs/followers (or no YouTube stats) are now left out. /api/health has a `rankings` block (updated_min_ago, started/done/failed minutes ago, took, rows, error) and Ranks lines are kept in its recent warnings.

- 22 Nov: rankings were 51 h stale (the checkpointer's reader interrupt killed ranks.compute's all-history sc_daily read every time). Interrupting now only happens when the WAL is over WAL_INTERRUPT_PAGES (375,000 pages, ~1.5 GB), and ranks._rows reads only sc_daily rows with peak >= 10. Views gained needs a starting count > 0 and at most 60% of lifetime views (new channels showed their total as gained: MinevidZ +368M of 368M). YouTube rankings default to the Gaming category.

- 21 Nov 02:20 (verified on the live site after 2629712: India sections fine, global sections still timing out): `_day_rows` for the global overview read millions of 2-day rows on every scan and every section page waited on it. Now it keeps only channel-games with peak >= RANK_MIN_PEAK, keyed (d0, region, game) and, for big reads, serves the previous scan's rows while the new ones are read in the background. `_prev_ranks` (rank arrows) is cached an hour and filtered the same way.

- 21 Nov 02:00, measured by sampling /api/health busy threads for 40 s: the page-build pools were saturated by `_rank_base_build` (7/30-day sc_daily windows: millions of rows since the GTA 6 sweep counts 1-viewer streams, looped in Python per rankings request) and by scene.data's per-row loop with regex checks. Now: ranking windows keep only channel-game rows with peak >= RANK_MIN_PEAK (10) and are cached 300 s; _day_rows precomputes `_sec`/`_bad` once per scan; boards skip streams under RANK_MIN_PEAK (they still count in game totals).

- 21 Nov 01:00: section pages (Gaming, News ...) timed out: every page waited on the global live list, whose build read today's peaks from sc_daily under its lock after each scan; that read now runs in the background (`_scan_peaks`). `ytextra.rss_once` held the write lock 86 s: now `store.write_slices` (500 rows). The checkpointer's interrupt step also closes and reopens the shared main connection (a half-read cursor on it pinned the log even after readers were interrupted).

- 21 Nov: Moments removed at the owner's request: no detection in the 2-second loop (moments.observe no longer called), no nav link or overview card, /moments and /india/moments redirect to the overviews, /api/moments returns an empty list, and the moments table is dropped once on startup (kv `moments_dropped`). All Moments code stays: MOMENTS=1 in .env switches detection, /api/moments and the pages back on (the nav link and overview card in scenepage.py were taken out; put them back too). moments.py also serves the Twitch login helper.

- 20 Nov night: the WAL kept growing ~70 MB/min (health: long page reads in _rank_base_build, _gl_build, _live_base_build, _chan_rows, _day_rows always running, so no reset ever found a moment without old readers). After two busy resets in a row the checkpointer now interrupts and closes every read connection (`store._READERS`, generation `_RGEN`), with writes held, and resets; the interrupted page builds fail once and are served from their last copy. Tested (tests/test_wal_interrupt.py). A cursor left half-read but idle can't be released this way; none seen so far. Visitors: kv writes moved out of visitors._lock (the owner's visitors page waited on DB writes).

- 20 Nov: /admin/health caught the pause: `deep.period_metrics` held the write lock 837 s (one DELETE + INSERT OR REPLACE of every channel's period metrics). `store.write_slices` / `store.delete_slices` take the lock per 1,000/2,000 rows; deep.py's ch_metrics, ch_period, ch_bench and yt_comments writes use them. Use them for any bulk write.

- 20 Nov: after the 19 GB WAL was folded in (scripts/wal_reset.sh, 204 s) the checkpointer reported `0 copied, reset busy` with the WAL growing ~25 MB/min: something held an old snapshot. Per-thread read connections are now replaced every 60 s (at the start of a reading block), and before each reset an uncommitted write left open on the main connection is committed (logged). Watch /admin/health: WAL should stay under ~100 MB.

- 20 Nov: WAL back at 19 GB; the forced reset held writes 5 s every ~35 s and still failed (a reader is always active), and each restart spent 6 min in SQLite WAL recovery (`Slow write lock: 368s held by store.py:115 main`) = the Cloudflare 530 outages. Now: normal reset every 2 min with a 2 s wait; when the WAL is over ~1 GB, one 20 s attempt every 10 min. Run scripts/wal_reset.sh (tracker stopped) when it is huge. Open issue: some long read transactions keep the WAL from resetting; find them with /admin/health busy threads.

- 20 Nov: health without ssh. `/api/health` (public JSON, no secrets or data) and `/admin/health` (auto-refreshing page): last scan saved, scan running for / last took, who holds the write lock right now (`store.HOLDER`) and for how long, WAL and DB size, disk free, memory, load, YouTube 2-second round, what each busy thread is doing (from sys._current_frames, tracker frames only), and the last 40 warning lines (stdout tee). Check this first when the site says paused.

- 20 Nov: neyoo's 46,043 GTA 6 peak was his first GTA 6 reading right after switching from a 47K watch party (readings checked on the server). After a mid-stream category switch (same channel seen within 30 min under another game), the new game's peak is not set for SCENE_SWITCH_GRACE (900 s); minutes and hours watched still count. One-time `fix_switch_peaks2()` (kv `g6_peaks_v2`) applies the same rule to GTA 6 days since launch.

- 19 Nov: in-between 2-second peaks (`_FPEAK`, per channel) were booked to whatever game the next scan saw, so a channel that switched category between scans got its old stream's peak on the new game (neyoo: a ~40K Bigg Boss watch party showed as a GTA 6 peak). `_store` now drops the in-between peak when the game changed since the last scan (`_PREVGAME`). One-time `fix_switch_peaks()` (kv `g6_peaks_v1`) resets GTA 6 day peaks to the highest GTA 6 reading where they were >1.25x it and another game that day reached 80%+ of the peak.

- 19 Nov: saved /api/topch answers made under older listing rules were served for hours (fakes still in 7-day GTA 6 lists after they were removed). The memo key now carries `scene.RULES_V` (hash of GAME_NOT, NAME_BLOCK and the title/news patterns), so a rules change never shows old lists. `ranks.game_live` builds once (lock) and serves the last answer while it refreshes in the background (cold GTA 6 builds were timing out at Cloudflare's 100 s). GTA 6 ranking lists (peak/avg/hours, 24h/7d, India/global) are in the warm-up list. The owner's built-in browser can read live.letsgrowesports.com/api/* for checks.

- 19 Nov: news channels appeared in GTA 6 (their "GTA 6 launch LIVE" bulletins matched the play words added that morning, and unfile_g6 moved their Other rows). Now `_G6NEWS`/`_NEWSW` (news, bulletin, trailer, reaction, stores, crowd, Aaj Tak ...) always win: News or Other, never GTA 6. Any channel with a News/Devotional day since 1 Nov (`_news_sids`) is never in a game's lists. One-time `unnews_g6()` (kv `g6_unnews_v1`) moved their GTA 6 rows back to News. Owner-flagged fakes in `GAME_NOT`. News/TV channel names (`_NEWSNAME`: DD News, Bangla Tribune, Somoy TV ...) are never in a game's lists.

- 19 Nov audit (scripts/audit_gta6.py, read-only) found: scan gaps of 10-24 min overnight 18/19 Nov and 287 min (VM froze, 16:16-21:02 IST 19 Nov; VM since resized to 4 OCPU / 24 GB); Eagle Gaming (kick:eaglegaming, 22.6K GTA 6 peak) not flagged Indian -> added to ALWAYS; Red parasite's 19 Nov stream (title never says GTA 6) filed Other. New: YouTube game cards (`_YCARD`, `cards_once` every 60 s for Indian or 1,000+ streams) set the category before classify; `refile_cards()` (one-time, kv `g6_cards_v1`) moves past Indian YouTube streams whose card is GTA VI from Other to GTA 6. cloudflared runs as a child of the tracker (tunnel.py), not as its own systemd unit.

- 19 Nov bug + repair: `_G6NOT` had generic words (until, till, before, soon, coming, giveaway, vs) that filed real GTA 6 streams as Other ("Playing GTA 6 Until i Finish It": Casetoo; "UNTIL FINISHING GTA 6"). Now only clearly-not-playing words, and `_G6PLAY` (playing, gameplay, part N, day N, marathon, finish, vice city ...) always wins; all 21 real India titles in the list classify as GTA 6. `unfile_g6()` (one-time, kv `g6_unfile_v1`) moves those channels' Other rows/samples since 19 Nov 00:00 UTC back to GTA 6; verifier verdicts restarted (`g6_check3`).

- 19 Nov: YouTube middle tier in `yt_fast_once`: beyond the 2-second set (top 40 + top 40 Indian), up to SCENE_YT_MID_N (400) more streams (Indian from 300 watching, others from 2,000) are re-counted every SCENE_YT_MID_SEC (20 s), so their in-between peaks reach `_FPEAK` and the daily rows. Before this, smaller YouTube streams were only read once per full scan (4+ min) and peaks were missed (Red parasite ~4,900 shown as ~2,200).

- 19 Nov (deployed 1011135, verified): WAL reset done (5.25 GB -> 0), checkpointer keeps it small. Live numbers stay up to SCENE_FRESH_SEC (900 s) after the last scan instead of going blank; scans over 2x SCENE_SEC log "Scan took". India GTA 6 top 10 by peak/avg/hours checked on the server: Mythpat, CarryisLive, GamerFleet lead; world rank only when <= 50 (`ranks._world50`, heap). Mobile game search has its own suggestion list.

- 19 Nov fix: the first GTA 6 check removed real GTA 6 channels (Mythpat, CarryisLive, GamerFleet ...) from avg/hours lists: a watch page read without its title counted as "not GTA 6". Now only clear evidence removes a channel (another game's card on every stream, or real titles that aren't GTA 6, or a copied title); unreadable pages leave it in. Verdicts restarted under kv `g6_check2`.

- 19 Nov: every hard restart (systemctl restart kills the process without closing SQLite) rebuilds the WAL index, so the whole 5 GB WAL was copied again after each deploy while serving, starving the disk ("paused"). `scripts/wal_reset.sh` folds it in once with the tracker stopped; afterwards the checkpointer keeps it small and restarts are cheap.

- 19 Nov: `scene.verify_g6()` (every 15 min, web.run) checks the top 400 YouTube channels in GTA 6 lists against their own streams since launch (sc_vstreams vids): YouTube's game card says GTA VI → kept; another game → out; no card → title must be about playing GTA 6, and a title copied word for word from a bigger channel (re-streams) → out. Results in kv `g6_check`; `not_in_game(name, game, sid)` applies them. `#gta6` hashtags no longer count. Checkpointer logs progress (`WAL checkpoint: ... reset done/busy`); the WAL file only shrinks when a reset succeeds.

- 19 Nov: titles that only talk about GTA 6 (waiting, countdown, trailer, reaction, soon ...: `_G6NOT`) no longer file a stream as GTA 6 (GTA V if it's RP/GTA 5, else Other); a GTA VI platform category still always counts. `scene.GAME_NOT` keeps named channels out of one game's lists (Willy Gaming, GTA 6). The one-time `refile_gta6` startup repair is off (it used today's title for past days). India rankings show the worldwide rank only when it is #50 or better.

- 19 Nov ROOT CAUSE of slow reads: the WAL file was 5.25 GB (database 4 GB) because it never reset with readers always open, and commits under the write lock did the checkpoint copying (40 s holds). Now `store.checkpointer()` (started in web.run) checkpoints every 30 s on its own connection and TRUNCATEs when it can; the main connection has wal_autocheckpoint=0 and journal_size_limit 256 MB. Memo capped at MEMO_MB (default 500 MB): the process was at 9.3 GB RSS, 76% of RAM, leaving no page cache. Server: no swap, ~17% CPU steal.

- 19 Nov: `scene.NAME_BLOCK` removes channels by name from rankings, live lists and boards on every platform (owner: Dino Prasad). India rankings page podium shows "#N worldwide". Game daily rows and `_daily` cached per scan; chat_aud writes in 5000-row slices (one write held the lock 48 s).

- 19 Nov speed (2): the step log showed live=7-12 s and daily_rows=16 s per scene.data build, repeated by every page and section. Now `_live_base(region)` (everyone live, 2-second viewers) is built once per 2 s for all pages, and `_day_rows` (2-day per-channel rows without a game) once per scan; per-category 24h/7d/30d stats (`_CS`, 4-15 s: sc_reg has no ts-first index) once per scan per region and period. Pages only filter them.

- 19 Nov speed: /api/scene (overview/section/game data) took 20-40 s to build and was not saved across restarts, so pages showed blanks after every deploy. Now page data (memo ttl 10-29 s) is saved every minute to memo_cache.pkl.live and served up to 30 min old while it rebuilds; 2-second answers have their own pool (_FAST_POOL); dataexport reads no longer hold the write lock (held it 44 s). scene.data logs "Slow scene.data ... step=seconds" when a build takes over 5 s: use it to find the slow query.

- India rankings (page and share cards) show each channel's place worldwide in the same list (`world_rank` from `ranks.top` when a country is set): podium line "#N WORLDWIDE · PLATFORM", rows prefixed the same way.

- 19 Nov 2026 (2): ROOT CAUSE of "paused" after restarts on GTA 6 day (py-spy): chatstats.overlap_once ran its
  chat_aud self-join (millions of chatters) inside store._lock, holding the write lock 10+ minutes; scans, moments,
  kv and visitors all waited. The join now runs on a reader; the lock is taken only for the prune and the result write.
- 19 Nov 2026: "today" on overview / section / game pages and their share cards = the LAST 24 HOURS for both regions
  (KPIs: peak, hours watched, average from the exact last 24 h of sc_totals/sc_reg; channel lists: sc_daily of yesterday
  and today, the same as the rankings' 24h). The Central-day rollup (_CTD) is kept but not used. Labels: "Peak, last 24
  hours", card "LAST 24H · <date, time>". Reason: right after IST midnight the India card showed only the last hour.
- 18 Nov 2026 (12): the 2-second KPIs (scene.live_data) also use the Central day on worldwide pages (the page showed
  "peak today 6.20M at 12:10 am IST, led by Rubius" while the full data said 7.08M at 10:07 AM CT, HoneyMad); the
  peak-today label uses CT/IST by page; the GTA 6 countdown is hidden after 18 Nov 10:00 UTC.
- 18 Nov 2026 (11): _store wrote every live channel to sc_channels every scan (100K+ on GTA 6 day: "Slow write lock:
  62 s held by _store"). Now only new/changed channels, plus last_live every 10 min (_CHSIG). sc_daily can be buffered
  (_DBUF, SCENE_DAILY_FLUSH seconds; default 0 = every scan) if writes are still slow.
- 18 Nov 2026 (10): scene.ct_seed reads sc_samples in 10-minute slices and adds up in Python (a single GROUP BY over a
  day of readings sorted 10M+ rows on disk and coincided with scans stalling after the restart).
- 18 Nov 2026 (9): worldwide pages and cards write numbers the US way (7,079,086); India keeps 70,79,086 (full() in
  each page picks en-US / en-IN from the address). Tournament trackers stay en-IN.
- 18 Nov 2026 (8): worldwide "today" (overview, sections, game pages, their share cards) is the US Central day:
  scene keeps an in-memory rollup per (channel, game) since Central midnight (_CTD, updated in _store, rebuilt from
  sc_samples by ct_seed at start; data()/_kpis use it when region=global and period=today). India keeps the IST day.
  Before, the worldwide GTA 6 card's "today" began at 12:30 PM CT and its top 3 disagreed with the 7-day rankings.
  tests/test_ctday.py.
- 18 Nov 2026 (7): rankings default to ALL PLATFORMS by PEAK LIVE (platform=all in /api/topch and ranks.top: YouTube,
  Twitch and Kick in one list for peak / average / hours watched; categories hidden). Share has a range picker
  (#srange: 1-10, 11-20 ... up to 100) for post and story; ranges after the first are ten rows without the podium.
  tests/test_rank_all.py. tests/test_vstreams.py fails around IST midnight (its samples straddle the day): known.
- 18 Nov 2026 (6): rankings page is one list (owner): the Channels/Live streamers toggle is gone; old ?mode=live links
  map to the channel list (hw->HOURS WATCHED, peak, avg; day->24h, week->7d, month->30d; cat slug -> game). Rows show
  "LIVE n" when the channel is live now (ranks._now_live from scene._LIVE). The game picker is a type-to-search box
  (input + datalist). Upload-only channels have no live numbers, so they are not in PEAK/AVG/HOURS lists.
- 18 Nov 2026 (5): per-game channel rankings no longer precomputed (that made ranks.compute build a dict per channel
  per game for millions of sc_daily rows, and it never finished on the server): ranks.game_live(game) reads only that
  game's sc_daily rows (index sc_daily_game) when a game is chosen, cached 10 min (~0.8 s cold on the 270K-row test
  DB). web._memo: rebuilds started by the background warm-up (header X-Warm: 1) go to _WARM_POOL (3) and are skipped
  when 20 are queued; visitors' rebuilds use _SLOW_POOL (4), so a visitor's page is never hours old (a rankings answer
  was 5 h stale behind the warm-up queue).
- 18 Nov 2026 (4): channel rankings with a game chosen and a live metric (peak/avg/hours) rank each channel by what it
  did while streaming that game (ranks rows carry games_live from sc_daily per game, gaming/esports games only);
  before, the game filter used the channel's main game of the week, so GamerFleet (90K in GTA 6, mostly GTA V that
  week) was left out of GTA 6. The game list includes every game a channel streamed. Owner rule: one stream of a game
  is enough to be in that game's list, for every metric (views, subscribers ... too). tests/test_rank_game.py.
- 18 Nov 2026 (3): GTA 6 launch audit vs YouTube's live search. Live counts matched (Mythpat 43K/44K, Carry 79K/82K,
  Speed 274K/265K) but streams read without a title (YouTube's Live page, live counter) were filed under Other: Kai
  Cenat Live (~115K) and TheBurntPeanut (~116K) were missing from GTA 6. Now _yt_add never wipes a known title
  (_YTITLE), scene.fill_titles() looks up missing titles via oEmbed (60 biggest a scan, no quota), classify() also
  matches "GTA VI🌴" (_G6RX), and a one-time startup repair (refile_gta6, kv refile_g6_v1, 7 min after start) moves
  launch-day 'Other' sc_daily rows of YouTube channels now titled GTA 6 to GTA 6. sc_reg_day (category totals) is not
  re-filed. tests/test_titles.py.
- 18 Nov 2026 (2): share cards on worldwide pages show US Central time ("CT", America/Chicago, en-US format); India
  pages keep IST. Each page's JS has CZ/ctm() (decided by the address: /india = IST); only card drawing uses it (overview,
  category, rankings, channel live-day, tournament cards). Page text and IST day boundaries are unchanged. GTA 6 YouTube
  sweep drops search results clearly about another game (classify(title) not GTA 6, '' or Other). test_gta6 pins the
  release a day ahead so it passes after launch day.
- 18 Nov 2026: event trackers (CEGC) never wait on the database: fast_tick keeps the last totals and stream counts in
  memory (events._MEMT/_MEMROWS) and queues its writes to one writer thread (events._WQ, events.flush() in tests);
  eventpage.live_data overlays those on the full stats, which rebuild in the background every 6 s (eventpage._refresh),
  and /e/<k>/data is no longer memo-cached. Kick/Twitch count errors no longer slow the loop (YouTube only).
  Site-wide 2-second reads: Twitch top 1000 + 300 more Indian (SCENE_FAST_TW / _IN_TW), Kick top 300 + 200 Indian
  (SCENE_FAST_KICK / _IN_KICK; halves for 10 min on 429), YouTube top 40 + 40 Indian on their own 16 threads
  (_YFPOOL); one platform failing no longer stops the other. During the GTA 6 sweep the full Twitch count runs every
  20 min at ~240 calls/min and the sweep at <=300/min, leaving Twitch's 800/min for the 2-second reads.
  tests/test_fast.py; test_plat.py fixed (default event rule changed earlier).
- 17 Nov 2026 (4): ROOT CAUSE of "DELAYED"/frozen pages after every restart: _memo started one thread per stale page
  rebuild; after a restart every cached page is stale at once (and _warm_more asks for ~400), so hundreds of builds ran
  together and each took 420 s; the CEGC tracker kept counting but /e/cegc/data was served stale. Background rebuilds
  now go through two bounded pools in web.py: _LIVE_POOL (6, answers with ttl < 30 s) and _SLOW_POOL (4, the rest).
  Diagnose freezes with py-spy (installed on the server): sudo <venv>/bin/py-spy dump --pid <MainPID>.
- 17 Nov 2026 (3): CEGC (owner): official = Sky Esports' Kick channels only (skyesports, skyesports_2/-2); every
  other stream carrying CEGC is a watch party ("all_watch"), listed or not. Unlisted ones come from the site-wide live
  scan by title (preset "scene_match" regex, events.scene_matches; YouTube ones must be Indian channels). kick_only and
  the allow list were dropped. tests/test_cegc_watch.py.
- 17 Nov 2026 (2): the GTA 6 sweep (switched on early with GTA6_SWEEP=1) read 18 Kick lists per category every scan,
  hit Kick's rate limit, and CEGC's 2-second Kick counts stalled ("DELAYED"). Now per scan: by viewers, newest and 2
  languages in turn (all 16 every 8 scans), re-reads capped (500, 200 while a tournament is live on Kick), and while a
  tracked tournament is live on Kick (scene._event_on_kick) the category lists run every 3rd scan only.
- 17 Nov 2026: GTA 6 sweep memory. Kick lists only 100 streams per query with no next page, and YouTube search shows
  only top results, so every stream the sweep finds is remembered (scene._kick_known / _yt_known, 6 h) and re-read
  each scan until it ends: Kick by broadcaster id, 50 a call; YouTube from the live counter (no quota), biggest first,
  up to SCENE_SWEEP_YT_RECOUNT (800) a scan, dropped after 3 empty counts, 5-minute rest if YouTube refuses.
  /api/sweep shows which games are swept and per-source counts (scene.sweep_status). Twitch sweep paced at 0.1 s a
  page; the 5-minute full Twitch count runs every 10 minutes while a sweep is on. Release unlocks are midnight local
  per region, earliest New Zealand 18 Nov 11:00 UTC; GTA6_RELEASE (10:00 UTC) is an hour before.
- 16 Nov 2026: rakazone and tbone_gaming (Kick) were recorded but not Indian ("Big Boss", "YatraRP" titles): INDIA_MARK
  has yatrarp, HINGLISH matches "big boss"; both added to scene.ALWAYS. "bolo" removed from HINGLISH (chessbrah was
  counted Indian). mark_known_india() now re-judges every Kick/Twitch channel from its stored title, language and
  country with the current rules (outside the write lock), so a rule change applies to offline channels within the
  hour (and at start), and ranks recompute when flags change.
- 15 Nov 2026 (8): Indian-script check (scene._ind_script) needs 2+ Indian letters, Om signs don't count, and must
  outnumber another non-Latin script ("ૐ Витус Бритва" was counted Indian). india_known() also includes the Kick seeds
  and the allow list; the hourly india_marks thread unflags Kick/Twitch channels wrongly marked by a foreign-script title
  and recomputes ranks right away when flags change. Home nav back to one "Rankings" link (owner).
- 15 Nov 2026 (7): checked the worldwide Kick top 100 (week and month, by peak and hours) against India: kaashplays
  (79.8K peak), regaltos (34.7K), neyoo_gaming were missing; added to scene.ALWAYS. Kick/Twitch titles in Hinglish
  (scene.HINGLISH: bhai, yaar, aaj, kya, khelenge, bigg boss ...) count as Indian unless they say Pakistan (NOT_INDIA).
- 15 Nov 2026 (6): scene.india_known(): every channel the Indian event trackers ever recorded (ev_streams, all events,
  YouTube/Kick/Twitch), the events' Kick lists, and every channel that has streamed BGMI count as Indian in each scan;
  web.run's india_marks thread sets sc_channels.india=1 for them hourly so their past days count in India rankings
  (neyoo_gaming, lolzzzgaming, snaxgaming ... on Kick were missing).
- 15 Nov 2026 (5): rntxrohit and jonathangaming (Kick) added to scene.ALWAYS (tracked and always Indian); Kick seeds stay
  "seeded" when the worldwide list finds them too (_KSEED); any BGMI stream counts as Indian (verdict). Their past
  days join India rankings once sc_channels.india flips on their next live scan.
- 15 Nov 2026 (4): channel ranks: a YouTube channel whose own category is Gaming but whose live hours are mostly a
  non-gaming section (Cricket, News, Music ...) is ranked under that section's category (CricTalks -> Sports).
- 15 Nov 2026 (3): channel rankings (Rankings > Channels, /api/topch) have peak_<period> and avg_<period> (peak and
  average live viewers from sc_daily, every period) for YouTube, Kick and Twitch; buttons PEAK LIVE / AVG LIVE. Kick and
  Twitch open on PEAK LIVE when switching platform. Home nav has Top creators and Top streamers instead of Rankings.
- 15 Nov 2026 (2): rankings, live streamers mode: EVERYTHING / GAMING / ESPORTS buttons (sec=) next to the platform
  buttons; share card title follows the filters ("TOP KICK GAMING STREAMERS", "INDIA · LAST 7 DAYS · BY HOURS
  WATCHED"). scene._rank_base serves a window's rows while it refreshes in the background (up to 3 h old) instead of
  making a visitor wait for the 7-day sc_daily scan (a cold build was 37 s on the live site).
- 15 Nov 2026: speed pass. Every read-only `with store._lock` block across the code (60 of them: channel extras,
  deep stats, predict, exports, chat stats ...) now uses store.reading(), so no page waits behind a tracker write.
  ytextra.linked() builds its channel-name map in a background thread (warmed at start) instead of scanning
  sc_channels inside a channel page. moments.recent() no longer calls YouTube inside a page load (start-time lookups
  are queued to a background thread, at most once an hour per video; own-reading estimates are cached). Event data
  off air is cached 30 s instead of 1.5 s. /api/cats defaults to 24h (what the page asks for). More warm keys
  (today's moments, /e/pic/data). web._memo_build logs "Slow page build: Ns <key>" for any build over 2 s: check
  `journalctl -u tracker | grep "Slow page"` after a deploy. scene._canon also maps a league name to an edition that
  ended in the last 7 days (replays after LoL Worlds), and the tournament list folds a bare league card into its only
  edition card (MPL into MPL Cambodia Season 11). README rewritten for the current features. tests/test_plat.py was
  already failing before this change (events.get default preset expectation); not touched.
- GTA 6 launch (14 Nov 2026; owner launches the site with GTA 6, 19 Nov): scene.gta6_on() switches GTA 6 on by itself
  at scene.GTA6_RELEASE (18 Nov 2026 10:00 UTC, an hour before New Zealand's midnight); GTA6_SHOW=1/0 in .env forces
  it. From then the worldwide sweep runs every scan (scene.sweep_games, SWEEP_GAMES): every Twitch page of "Grand Theft
  Auto VI" (up to 40,000 streams), Kick by viewers, newest and 16 languages, and 32 YouTube searches in the main
  languages/countries with up to 6 pages each; all in their own threads (_SPOOL/_YPOOL) so the scan doesn't wait.
  GTA 6 streams count from 1 viewer (MIN_VIEWERS/GLOBAL_MIN don't apply). Streams under SAMPLE_MIN (10) are not
  written scan-by-scan to sc_samples (disk), but count in every total, daily peak and live list: pages read the latest
  scan from memory (_SCANMEM). Twitch 429s wait for the reset. Load test: 30,000 GTA 6 streams per scan -> store 0.2 s,
  live list 0.2 s per page build (cat_art / slug / section_of are now cached). GTA6_SWEEP=1 starts the sweep early
  (a dry run on the pre-release category); GTA6_SWEEP=0 stops it.
- 14 Nov 2026 (4): one card per event. A known league name (FFWS, CEGC, LoL Worlds, VCT, MPL ...) resolves to the
  edition on now (scene._canon: 'FFWS' -> 'FFWS Global Finals 2026'); readings already stored under the league name are
  merged onto it (scene.merge_aliases: per-scan totals added, channel rows merged; runs at start and after every
  tournament list refresh). On India's esports page this site's own trackers (PIC 2026, CEGC) absorb the matching
  tournament card. Owner: no Liquipedia mention on the pages (removed the links and credit lines).
- 14 Nov 2026 (3): kv_get never takes the write lock (thread's read-only connection), so pages no longer stall
  behind long background writes; events.stats/stream_series/day_streams, the remaining read-only blocks in web.py and
  moments read in parallel too. store._Lock logs "Slow write lock: Ns held by file:line function" when a writer holds
  it over 2 s: check `journalctl -u tracker | grep "Slow write lock"` to find what makes the site wait.
- 14 Nov 2026 (2): category bars come from sc_reg_day (each category's peak per IST day and region, kept by every
  scan; backfilled once at start by scene.backfill_reg_day, kv reg_day_v1): /api/cats 5-11 s -> under 0.2 s.
  The region's first-reading time is remembered for an hour. Readers are autocommit (isolation_level=None) so a
  failed write can never pin one to an old snapshot. A channel never read before gets its YouTube stats in the
  background (ytextra._first_stats) instead of the page waiting. PIC 2026 Day 1 (12 Nov) was added to the PIC tracker
  once from KRAFTON INDIA ESPORTS' own readings (events.backfill_pic_day1, kv pic_day1_v1): official streams only,
  peak 17,448; no per-stream rows for that day.
- Speed (14 Nov 2026): (1) store.reading(): read-only page work gets the thread's own read-only SQLite connection
  (WAL) instead of queueing behind store._lock; a write inside it raises, and taking store._lock inside it switches back
  to the read-write connection. Converted: scene page/channel/category/ranking reads, ytextra past/stream_day/videos,
  deep reads, kit data, eventpage reads, ranks._rows. New read paths should use `with store.reading():`.
  (2) scene._db/events._db run their CREATE TABLE scripts once per process, not on every call. (3) Search is in
  memory (scene._SIDX, rebuilt every 5 min by search_index_loop): milliseconds instead of 2-3 s. (4) web._memo serves a
  non-live answer up to 6 h old at once while rebuilding it; built answers are saved to data/memo_cache.pkl every
  10 min and loaded at start, so deploys don't make every page cold. (5) web._warm_more builds the 40 biggest
  categories, every section, live tournaments and the 120 biggest live channels in both regions every ~4 min.
- Tournaments (14 Nov 2026): tracker/liquipedia.py reads Liquipedia's tournament lists (25 game wikis, every 6 h, one
  page every 4 s, kv lp_tours). scene.tournament() matches titles to Liquipedia's current tournaments first (name,
  series name, tag like FFWS, or two of its words for loose co-stream titles; game must fit), then the known league
  regexes, then '<game> tournaments' only for esports games (no more volleyball/radio in Esports). Tables: sc_tour_ch
  (tournament x channel x day: peak, hours) and sc_tour (all-time peak / hours per tournament and region). Pages:
  /global/t/<slug>, /india/t/<slug> (tourpage.py: all channels together, live now, every channel's peak, languages,
  share card); APIs /api/tour, /api/tours. Esports section pages show "Ongoing tournaments" (India: this site's own
  trackers like CEGC/PIC first, linking to /e/<key>/). Liquipedia is CC-BY-SA: keep the credit links.
- Kick / Twitch views (13 Nov 2026): rankings have VIEWS for Kick and Twitch = total views of the channel's past
  broadcasts streamed in the period (yt_videos rows from their VOD lists; ranks.vod). ytextra.prefetch_once re-reads
  the VOD lists of Kick/Twitch channels live in the last 3 days every 6 hours (30 per run, free). Twitch keeps VODs
  7 to 60 days, so long periods only count what is still listed. "LIVE HOURS" is renamed "HOURS WATCHED" (it always
  was hours watched). Share-card watermarks on regional pages read live.letsgrowesports.com/global or /india.
- Worldwide pages live under /global (13 Nov 2026, owner), like India's under /india: /global, /global/categories,
  /global/rankings, /global/c/<game>, /global/ch/<sid>, /global/s/<section>, /global/moments, /global/compare,
  /global/kit/<sid>. web._GlobalPaths (WSGI) strips /global and hands the request to the existing handler; old
  worldwide links (/categories, /c/..., /ch/..., /s/..., /kit/..., /rankings, /moments, /compare) 301 to /global/....
  "/" still serves the worldwide page (or the home event) and the browser shows /global (history.replaceState), so old
  cached /global -> / redirects can't loop. India time-zone visitors arriving at /global from outside go to /india.
  /map, /e/, /predict, /api and other non-regional pages are unchanged. Pages use RP='/global' for worldwide links.
- Channel pages of official broadcasters (13 Nov 2026): a "Tournaments" card near the top lists the tracked events
  where the channel is in the preset's official channels (BGMI first, newest first) with peak, official and watch
  parties at the peak, linking to /e/<key>/; BGMI organisers also get the BGMI peak-by-event history
  (eventpage.HIST_BASE, now the single source for the tournament pages' history chart, + event_peaks()). API:
  /api/chevents (eventpage.channel_events). The live-day share card uses the tournament's numbers (official + watch
  parties, watch party leaders) when the day was a tracked tournament day (eventpage.day_event). "Creator badge" is
  now "Channel badge" with only a PNG download (no embed code).
- Share cards always print live.letsgrowesports.com (or the letsgrowesports.com host they're on), never localhost or
  a tunnel address. The live-day card on channel pages now uses the tournament card layout (CEGC/BMSD): title //
  date, // PEAK CONCURRENT VIEWERS, glowing number, AVERAGE / TOTAL VIEWS / HOURS WATCHED boxes, chart with peak
  marker and end tag, streams ranked by views, lime footer with time IST // @letsgrowesports.
- Live-day share card (13 Nov 2026): channel page "Streams, last 30 days" has "Share a live day" buttons. The card
  (BMSD tournament style) shows the peak with all the channel's streams at once (sc_daily), the viewer line
  (sc_samples, kept 3 days, so days older than that have no line), total views, likes, hours watched, length and each
  stream's views (and own peak from sc_vstreams when recorded). Data: /api/streamday?sid=&day= (ytextra.stream_day).
  Past streams list: per-stream peak when recorded, else the day peak marked "all streams". Benchmarks: "Beats N% of
  these channels" instead of TOP/BOTTOM; live streams show no comment rate (live chat isn't counted).
  QA note: chpage's PAGE is a plain Python string; an apostrophe inside a JS '...' string breaks the whole page
  script. Check every served <script> with node --check after edits.
- No tournament slowdown (13 Nov 2026, owner): YouTube live counts are read every 2 s and new YouTube streams are
  searched every SCENE_YT_SEC even while a tournament is on air (scene.yt_fast_once, scene.cycle). The only slowdown
  left is the automatic back-off when YouTube refuses requests.
- Per-stream live numbers (13 Nov 2026): sc_vstreams (vid, sid, peak, peak_at, hw, first/last seen) is written by
  scene._store for every YouTube stream (2-second peaks via _VPEAK). The channel page video list shows peak CCV, time,
  average, length and hours watched under each LIVE row, plus "Live days" (sc_daily: all the channel's streams at once).
  Only streams from 13 Nov on have per-stream numbers; earlier days have the per-day combined peak only.
  Video list: TOP / NEWEST / OLDEST sort; scheduled streams (live, 0 views) are tagged UPCOMING and left out of the
  chart, average and median. Event preset "pic" (PIC 2026, PUBG India Cup, KRAFTON INDIA ESPORTS) is auto-created
  on restart at /e/pic/ (not the home page). Test: tests/test_vstreams.py.
- GTA 6 hidden until release (12 Nov 2026, owner): no nav tab, chip, pin, category row, game option or /c/gta-6
  page (404). Titles saying "GTA 6" count as GTA V; the Twitch/Kick "Grand Theft Auto VI" category counts as Other and
  is not scanned. Old GTA 6 rows stay in the database, just not shown. On release day add GTA6_SHOW=1 to .env and
  restart: everything comes back (tab, countdown page, pin). Test: tests/test_gta6.py.
- Category tiles and share cards (12 Nov 2026): categories without box art (News, Devotional, Music, Other ...) get
  an icon tile (tracker/caticon.py, /caticon/<section>.svg) from scene.cat_art instead of two-letter initials.
  /categories has SHARE on Trending and Top categories: a 4:5 or 9:16 card with art, watching now, 24h change and
  the same bars / 48-hour line as the page, filtered by the chosen section and search.
- Ranking periods (12 Nov 2026): channel rankings are metric (views, subscribers, engagement, like rate, typical
  views, live hours) x period dropdown (24h, 3d, 7d, 30d, 3m, 6m, this year, 12 months, lifetime). API metric names are
  `base_period` (ranks.PMETRICS, e.g. views_7d, subs_3m); old URLs (vday, v7, growth, size ...) map to the new ones.
  Gains for a period longer than tracking show the gain since tracking began (page says so; history_from in
  /api/topch). Engagement per period comes from deep.period_metrics -> ch_period. Games dropdown lists real games only
  and hides for non-Gaming YouTube categories. Live streamer rankings take the same periods (scene.RANK_PERIODS, ytd).
  Test: tests/test_periods.py.
- Clean look (12 Nov 2026, owner asked for Streams Charts-style type and tables): polish.CLEAN, injected with the
  polish layer: Figtree sentence-case headings, near-black ground, bordered quiet panels, compact segmented
  controls. Previous look kept: footer link "Classic look" / ?theme=classic (remembered per browser), or
  SITE_THEME=classic in .env for the whole site. Share cards (rankings, dashboard / categories, stat card, channel,
  event, Predict) print "For more: <site address>" at the right of the subtitle line, because creators crop off the brand
  line and footer.

- Design polish from BMIC fan feedback (12 Nov 2026, 993 responses: 92 asked for player pick lists, ~30 for less
  clutter / better contrast / fonts / motion / "looks AI generated"): tracker/polish.py is injected into every
  HTML page by web._html: brighter grey text, borderless rounded cards with more space, sideways-scrolling
  segmented controls on phones, one-time card fade-in (never on rows: pages rebuild those), hover / press / focus
  states, reduced-motion respected. Predict & Win: a question card being typed in is no longer redrawn by the
  20-second board refresh (it closed the phone keyboard after a few letters), and "Answered" updates while typing.
  Next Predict: player dropdown for MVP / IGL questions (top request).

- API allowance priority (12 Nov 2026): exact numbers for new videos (video_stats_once) may use up to 92% of the
  day; top-tier channel refresh 85%; long-tail refresh only below 55%; comments 50%; history backfill 45%;
  discovery charts 50%, new-channel reads 60%. Seen live: new uploads arriving via the playlist fallback but all
  still approximate, i.e. the allowance was spent before exact video reads ran.

- Brand tools (12 Nov 2026): tracker/chatstats.py reads every chat the Super Chat reader polls: per stream
  (chat_stream) messages, unique chatters, top words / emotes, language by script (+ Hinglish), mood (word + emoji
  lists, approximate). chat_aud keeps a salted hash (kv chat_salt or CHAT_SALT) of a fixed quarter of chatters per
  channel for 30 days; chat_overlap daily for the top OVERLAP_TOP=300 audiences. paid_items now tells renewals
  ("milestone") from new members. tracker/kit.py: /kit/<sid> media kit (print = PDF), /shortlist (browser
  localStorage, CSV), /api/kit, data API /api/v1/{creator,rankings,streamers,live,search} with keys
  (`track.py scene apikey create "Name" [per day]` / list / revoke <prefix>), docs /api/docs. Channel pages link
  MEDIA KIT. Membership money is estimated at the lowest common price (MEMBER_PRICE_USD). tests/test_kit.py.

- New uploads (12 Nov 2026): YouTube's channel RSS feeds returned 404 for every channel (seen 12 Nov), so new
  videos stopped arriving. ytextra._latest_posts now falls back to the public uploads playlist page
  (playlist?list=UU..., newest ~100 posts) plus the Shorts playlist (UUSH...) to mark Shorts; after 20 feed
  failures it stops trying the feed for 30 min. Ranked channels are re-read hourly (top tier) / 6-hourly, others
  daily; rss_once 800 channels per 5 min. video_stats_once re-reads videos under 2 days old every 3 h.
  tests/test_uploads.py.

- Deep data (12 Nov 2026, tracker/deep.py, started from track.py): ranked set = top 1,000 per YouTube category and
  per game / topic (scene.GAMES), worldwide and India, plus top 1,000 overall (world, India) and live channels.
  Subscribers / total views: tier A hourly, tier B every 3 h (sc_intra kept INTRA_DAYS=35). History: every post
  since BACKFILL_FROM=2026-01-01 for ranked channels, biggest first (API while under 70% of quota, then free pages,
  approximate). Metrics every 3 h: ch_metrics (medians over last 30 posts aged 3-90 d per format: views, like rate,
  comment rate, engagement, posts/week, views per sub), ch_bench (p25/50/75/90 per scope / category or game / size
  band / format). Top comments (yt_comments, text deleted after 30 days). /api/deep?sid= feeds the channel page
  cards (Benchmarks, This year by month, Best recent videos, Top comments). Rankings: ENGAGEMENT, LIKE RATE,
  TYPICAL VIEWS (channels 10K+ subs). Super Chats now on every YouTube stream with 50+ viewers (SUPERCHAT_MAX 400,
  small chats polled every 30 s). catfill now fills India and worldwide groups (worldwide keeps channels with
  50K+ subs). Not recoverable for the past: subscriber history, concurrent viewers of past streams, daily view
  gains before the site started. Progress: `track.py scene deep`, `track.py scene catfill`. Tests: test_deep.py.
  Quota note: 10,000 units/day backfills roughly 500 channels a day; a quota increase speeds this up.

- Top Indian channels per YouTube category (12 Nov 2026, tracker/catfill.py, runs inside ytextra.run_stats every
  15 min): target FILL_TARGET=1000 per category (keeps finding until 1.5x, then tops up). Sources: India most-popular
  chart per category (API, each category every 6 h, ~240 units/day max), YouTube channel search 25 pages deep with
  per-category keywords in Indian languages (free), Channels-tab links of big Indian channels (free). New channels
  are read at once (API) and kept only if Indian (country IN, or no country and Indian language / script:
  ytextra.looks_indian, Bengali excluded); FILL_MAX_NEW=3000 per call. Progress: `track.py scene catfill`.
  Channels page lists up to 1,000 (/api/topch?limit=, 25 -> 100 -> 250 -> 500 -> 1000). tests/test_catfill.py.

- YouTube API compliance (11 Nov 2026, ToS Violations Report V.1, project 869573729233): the reviewer flagged the
  small coloured platform badge on avatars (a red square with "Y") as a non-compliant YouTube icon (III.F.2a).
  Removed on every page; the platform is now plain text next to the name (.pf). Filter buttons say YOUTUBE, not YT.
  Rule from now on: never draw YouTube's logo or an imitation of it; plain text "YouTube" only, unabbreviated.

- Game and accuracy fixes (11 Nov 2026): a bare "PUBG" title is PUBG: Battlegrounds (PC), no longer PUBG Mobile
  (which Indian channels turn into BGMI). CarryisLive's PUBG PC streams had been filed as BGMI; startup migration
  scene_mig_pubgpc moves his readings, daily rows and category totals (scene._move_game, scene.PUBG_PC_FIX).
  YouTube 2-second counts now cover the top 25 worldwide plus the top 25 Indian streams (SCENE_YT_FAST_IN);
  Super Chats are read for the top 50 worldwide plus the top 50 Indian streams (SUPERCHAT_TOP_IN).
  tests/test_pubg.py covers both.

- Speed and accuracy pass (11 Nov 2026): /api/rank reads sc_daily once per date window (scene._rank_base, cached 90 s
  for windows including today, 1 h for past ones) and applies game/platform/section/country filters in memory;
  Super Chats / views gained are read only when ranking by them. Rankings page caches answers in the browser,
  drops stale responses, shows a loading state and pre-loads the other metrics. Daily peaks now include the
  2-second readings (scene._FPEAK), not only the 2-minute scans, so short spikes are no longer missed (only from
  this deploy on; older days keep their scan-only peaks). Channel ranks are saved to data/ranks_cache.pkl and
  loaded on start (previously empty for minutes after every restart). Twitch follower counts fall back to Twitch's
  public website API when no account is connected (ytextra._twitch_followers_public). GTA 6 tab in the dashboard
  nav. Share cards (post and story) show a top-3 podium. tests/test_plat.py fails on main at the BMIC home-preset
  assertion (BMIC is marked ended); not yet updated.

As of 26 Oct 2026:
- BMSD 2026: finished, peak 653K. Results and Predict & Win winners published.
- BMIC 2026: countdown to 30 Oct 2026 12:30 IST. 22 permitted watch parties (owner's list, 29 Oct): events.ROSTER_BMIC,
  preset "allowed" tokens. Streamers listed without a handle are found by YouTube search on startup (kv
  roster_ids:bmic) and their channels are checked directly every minute. Demo: eventpage.build_demo_html(key="bmic").
- Hosting: Oracle Cloud (us-chicago-1, A1.Flex, Ubuntu 24.04), systemd service `tracker`; the Mac copy stays
  stopped. Code reaches the server by itself: tracker/autoupdate.py pulls merged commits every 10 min.
- Site: worldwide dashboard at `/`, India at `/india`, sections `/s/<sec>`, games `/c/<slug>` (India: `/india/...`).
  Fonts: Barlow + Barlow Condensed (replaced Chakra Petch / Share Tech Mono on 26 Oct, owner wanted a less generic look).
- Overview event cards show only live/upcoming tournaments (BMSD 2026 finished, so it moved off the front page).
  Game pages list that game's tournaments (BGMI: BMIC countdown, BMSD finished) and the all-time peaks chart from
  `scene.GAME_HISTORY` (moved from the event page; tracked events add their recorded peak by their `hist` key).
- Peak today shows the channel that led at that moment (`peak_lead` in `scene._kpis`).
- Search (top-bar magnifier, or `/` key): `/api/search?q=&region=` over every channel ever seen live (sc_channels).
- `/map`: 3D globe (d3 orthographic on canvas, d3/topojson/world-atlas from jsdelivr), data `/api/geo`
  (`scene.geo`). Country = YouTube channel country, India-detected streams = India, Kick/Twitch by single-country
  language (`scene.LANG_COUNTRY`, marked estimated); the rest is counted as unknown and disclosed on the page.
- Front page (27 Oct, owner said it felt overwhelming): 4 KPIs + a spinning globe card (iframe `/map?embed=1`),
  empty sections hidden, tournaments card only when one is live, "Day by day" bar chart (`data()["daily"]`: peak and
  hours watched per IST day, 30 days) with the old line as a toggle.
- Tap any streamer row: analytics drops open under it (`/api/channel?sid=`, `scene.channel`): today / 7 / 30 days /
  all time peak, average, hours watched, hours streamed, days live, 30-day bars, last-3-days line, recent days.
  Total views are not shown: Kick/Twitch don't publish them for live streams.
- Game history chart on game pages is the event page's original line chart with event logos (`/elogo/`).
- Globe: spins 24 deg/s, labels countries (top 3 ranked gold/silver/bronze), faint names for big empty countries,
  per-country categories filter that country's stream list (India links to `/india/c/<slug>`).
  `LANG_COUNTRY` also places pt->BR, de->DE, fr->FR, ru->RU, nl->NL (estimated).
- All pages (event, predict, crowd too) use Barlow / Barlow Condensed.
- 27 Oct fix: YouTube counts shown rounded ("10.56K watching") were read by stripping non-digits (= 1,056). Now
  `platforms.parse_count` handles K/M/lakh/crore, and the live counter prefers YouTube's exact originalViewCount.
  Peaks recorded before this fix can be 10x too low for YouTube channels in the 1K-100K range.
- Rankings: `/rankings`, `/india/rankings` (rankpage.py, `/api/rank`, `scene.rankings`): day / week / month to any
  date, by hours watched / peak / average / hours live, filtered by category, streamer country, platform; podium, rank
  arrows vs the previous period, share-top-10 image. The dashboard's board shows the top 10 with arrows and links here.
- Streamer panel has SHARE: a 1080x1350 card with rank, peak, 7d average, 30d hours, all-time peak, 30-day bars.
- Worldwide scan also reads YouTube's Live page for 20 countries (`SCENE_YT_COUNTRIES`), so the globe fills in.
- Categories without cover art get an icon tile (cricket, football, news ...), never letters.
- Numbers count up and list rows glide to new ranks (FLIP); off with prefers-reduced-motion.
- Super Chats (tracker/ytextra.py): live chat of the top `SUPERCHAT_TOP`=50 YouTube streams is read every 5-15s
  (chat popout page -> youtubei live_chat/get_live_chat). Paid messages, stickers, memberships, gifts stored once each
  in `sc_superchat`, converted with open.er-api.com daily rates (built-in fallback). Shown in the streamer panel and
  as the "Super Chats" ranking. Check from the server: `track.py scene superchat <video id> 60`.
  Not verified against live YouTube from the build environment (no access): if the probe finds nothing on a stream
  with visible Super Chats, the chat page format changed.
- Channel stats: `sc_chstats` daily snapshot (subs, total views, videos) of YouTube channels seen live, most watched
  first, up to `CHANNEL_STATS_MAX`=3000/day; YouTube Data API if YOUTUBE_API_KEY, else About pages (~120 every
  15 min). "Views gained" ranking + panel. Check: `track.py scene stats @handle`. Only channels that have gone live
  are covered; channels that never stream are not discovered.
- Channel pages `/ch/<sid>` (`/india/ch/<sid>`, chpage.py): header + Watch button, the full analytics panel, and
  "Streams, last 30 days" from the platform (`/api/past`, `ytextra.past_streams`: YouTube channel Live tab HTML,
  Twitch helix/videos archives; Kick has no public list). Search matches channel names and stream titles and opens
  these pages. Third-party trackers (Playboard, Streams Charts) are not scraped: their terms forbid it.
- 28 Oct: search froze the site (per-row MAX(peak) over sc_daily with no sid index, under the DB lock). Indexes
  sc_daily(sid, day) and sc_samples(sid, ts) added. Search also asks YouTube's channel search (`/api/ytsearch`);
  opening any YouTube channel adds it (sc_channels.tracked=1) and snapshots its subscribers/total views daily, first.
  Channel page "Channel views on YouTube": daily views gained chart, 7/30-day and monthly totals.
- Coverage: Twitch top 2000 (SCENE_TWITCH_PAGES=20, stops under 100 viewers), Kick top 100 + top 100 in its 12
  biggest categories, YouTube Live page + 4 "more" pages per country edition.
- CEGC countdown: preset `cegc` (auto-created at startup), Kick `cegc` official, starts 2026-11-03 13:30 IST.
  Its game isn't set: add "game" to the preset when known.
- India esports page shows the BGMI tournament history chart.
- Moments (tracker/moments.py, momentpage.py, `/moments`, `/api/moments`): every 2s reading of the top Kick/Twitch
  and YouTube streams is watched for jumps (>= 25% and >= 1,500 over ~1 min, base >= 1,000, stream live 5+ min, one
  per channel per 15 min). YouTube links/embeds start 30s before (stream start from the watch page); Twitch gets a
  real clip when an account is connected (`track.py twitch-login`, device code, tokens in kv twitch_user, max 20
  clips/hour), else the replay at the time; Kick links the channel. `track.py moments` lists them.
- Per-scan totals (sc_cat, sc_reg) older than 35 days are compacted to the highest reading per 10 minutes, hourly,
  a few days at a time (kv scene_compacted).
- Moments v2 (28 Oct): chat speed (tracker/chat.py: Twitch anonymous IRC for the top 150, Kick Pusher websocket for
  the top 80 (needs chatroom ids from kick.com/api/v2, may be blocked), YouTube from the Super Chat reader) plus
  viewers, both judged against the stream's own normal (robust z-scores). Raids, first 10 minutes and recovery after a
  break excluded. `track.py scene chat 60` shows the chat readers working.
- Lookup for any channel: `/api/lookup` (YouTube channel search, Twitch helix/search/channels, Kick exact slug).
  Opening a channel follows it daily: YouTube subs/total views (sc_chstats), Twitch followers (needs the connected
  account from twitch-login), Kick followers (kick.com/api/v2, unofficial). Channel page shows views/followers gained
  and YouTube's latest uploads. `track.py scene lookup <name>` checks it.
- YouTube players on the site need a referrer: iframes set referrerpolicy=strict-origin-when-cross-origin (the
  site-wide header is no-referrer, which makes YouTube show "Video player configuration error").
- Channel videos (29 Oct): `yt_videos` table, `ytextra.channel_videos/videos_summary`, `/api/videos`. A year of
  uploads and past live streams per YouTube channel (refreshed every 6 h when the page is opened). With
  YOUTUBE_API_KEY: uploads playlist + videos.list (exact dates, views, likes, comments; ~1 quota unit per 50 videos).
  Without: the Videos/Live tabs with "load more" continuations (dates approximate, views only). Channel page: range
  1W/1M/3M/6M/YTD/1Y, all/uploads/live, chart by post date, engagement = (likes + comments) / views.
- About-page reader fix: total views are read only inside aboutChannelViewModel (it used to grab a video tile's
  views). Old About-based YouTube snapshots were deleted once (kv chstats_fix_about).
- Channel performance (29 Oct): video kind from YouTube's per-channel playlists UULV<id> (live streams) and
  UUSH<id> (Shorts); premieres are normal videos (the API gives them liveStreamingDetails too). yt_videos.short
  added; all rows re-read once (kv ytv_fix_premieres). Channel page: lifetime row, range/kind/metric pickers, line
  chart per post with median, best day/time (IST) and format insights, "vs median", 1080x1350 share card.
  Engagement = (likes + comments) / views over the posts in range.
- Speed (29 Oct): web._memo is stale-while-revalidate (expired copies served instantly, rebuilt in a background
  thread); web._warm_forever keeps the busiest pages/APIs built every 10 s; pages get Chrome speculation-rules
  prerender on hover and a prefetch-on-touch fallback (web.FASTNAV); the dashboard starts its data fetch in <head>.
- Channel videos for YouTube, Twitch (helix/videos type=all) and Kick (kick.com/api/v2/channels/<slug>/videos);
  first visit fetches the whole history (YouTube with key: up to 3,000), then served from the DB with background
  refresh (last 60 days every 6 h, everything weekly; kv vids:<sid>). "ALL TIME" range.
- Ranks (tracker/ranks.py): every 30 min, per platform: size (subs/followers), growth (YouTube views / followers
  gained, 30 d), live (hours watched, 30 d), worldwide / country / category (YouTube topic tags via the API) / game,
  among channels tracked. Channel page badges; Rankings page "Channels" mode (`/api/topch`).
- Discovery: ytextra.discover_once adds channels from YouTube channel search (games/topics x countries), 2 searches
  every 15 min; daily stats now up to 2,000 channels per run with the API key (CHANNEL_STATS_MAX 50,000/day).
- Kick seeds always include `skyesports` and `cegc` (`scene.ALWAYS`); "CEGC" is also a tournament name.
- v16 (29 Oct): Home = KPIs, then "Top today" cards of 5 (live now, streamers today, YouTube channels by views
  gained in the last day, trending videos of the last 3 days, top moments) with a category dropdown that filters all
  of them (`/api/home?region=&cat=`), then games live, tournaments, chart. On phones the globe moves below the cards.
  Nav: Overview, Rankings, Moments, World map, Compare, sections. Category pages add Biggest channels (main game =
  this one, uploaders and streamers), channels today, trending videos, moments. yt_videos.game is tagged by
  scene.classify; a channel's game = most common game of its last 40 posts.
- Same creator on several platforms: `ytextra.linked` (hand links in kv chan_links via `track.py scene link A B` /
  `unlink`, else exact normalized-name match of 5+ chars). Channel page shows platform pills and COMPARE.
- `/compare?c=sid,sid` (up to 4, any platform): lifetime, posts in range, live, ranks, avg views per post chart,
  per-day growth chart (`/api/compare`). Channel range default is 30D (7D/30D/90D/6M/YTD/1Y/ALL).
- Moments: sort by peak viewers by default (MOST WATCHED / BIGGEST JUMP / HYPE / NEWEST); a YouTube moment only
  embeds when its start offset is known and the stream has ended (else "replay when it ends"), never from 0:00.
- Daily channel views: no public source gives past days. Every tracked channel is snapshotted daily from now on;
  "views per day" fills in after two snapshots. Gains are divided by the day gap and >25%-of-total jumps ignored.
- Back button (29 Oct): web.FASTNAV adds a BACK arrow to the top bar of every page except / and /india (goes back
  in history when the visitor came from this site, else to the dashboard). Phones: channel page hides the top links,
  map hides GLOBAL/INDIA and the clock so nothing overflows.
- v18 (29 Oct): YouTube categories are YouTube's own 15 (ytextra.YT_CATS / CATEGORIES, alphabetical): a channel's
  category = the categoryId most of its last 40 videos carry (sc_channels.ytcat, needs the API key), else its topic
  tags mapped to the nearest one (topic_of). Home dropdown: "YouTube categories" + "Games & categories live now",
  both alphabetical; a YouTube category filters every card (`/api/home?topic=`). Home leads with "Top YouTube channels
  today" (views gained). Rankings opens on CHANNELS (YouTube: views today / 7d / 30d / total views / subscribers / live
  hours; Twitch, Kick: followers and follower gains), filters: YouTube category, game, country. ranks.METRICS adds
  views, vday, v7. Live streamers stay one tab away (`/rankings?mode=live`).
- Creator badges (tracker/badge.py): `/badge/<sid>.svg?m=<metric>&s=<scope>`, a live image of one rank (only ranks
  among 10+ channels), cached 30 min. Channel page "Creator badge" card: pick a rank, copy HTML / Markdown / link,
  download PNG. `/api/badges?sid=`.
- Home event cards: upcoming tournaments sorted soonest first (BMIC 30 Oct, then CEGC 3 Nov).
- v19 (29 Oct): Visitors are now counted on every page (web.FASTNAV pings /hit every 30 s; event pages keep their
  own ping). Owner page `/admin/visitors?key=<ADMIN_KEY>`: 404 unless ADMIN_KEY (16+ chars) is set in .env.
  India visitors land on /india: WEB.REGIONJS runs in <head> of "/" and redirects when the device time zone is
  Asia/Kolkata, unless the visitor picked GLOBAL/INDIA before (localStorage lge_region). Done in the browser so the
  CDN can keep one cached copy of "/".
- Tournament cards (BMIC, CEGC) only on India pages. Home: 6 cards (adds "Most subscribers gained"), "See all"
  scrolls inside the card. Category dropdown always lists every game in scene.GAMES (BGMI, Free Fire ...) plus
  whatever is live, alphabetical. Channel lines show the YouTube category, not the live game.
- Same-day views: sc_intra keeps readings for 3 days (daily stats + a fresh reading when a channel page is opened,
  at most hourly, 1 API unit). views_series()["recent"] = views/subs gained between the first and latest reading.
- Search results (`/api/lookup`) are followed at once (ytextra.track_found, tracked=1): daily stats start without
  anyone opening them. /api/videos while still loading is cached 3 s, not 5 min (X-Short-Cache), and the channel
  page polls until the videos arrive. Day-over-day gains ignore jumps over 25% (views and subscribers).
- v20 (29 Oct): Accuracy. ytextra._sane drops impossible YouTube readings (lifetime views below the channel's own
  biggest video, or a total down >2%); stored ones were deleted once (kv chstats_fix_below_video). intra_once takes
  hourly readings of up to 1,250 channels per 15-minute run (25 API units), so channels show "views, last N hours"
  the same day. Twitch full count (scene.twitch_full_once, every 5 min, all live streams) replaces the tracked Twitch
  number on the worldwide overview (_with_full); peak today takes the full total into account (kv allpeak).
- v21 (29 Oct): YouTube API quota is metered (events._metered_get, kv ytq, YOUTUBE_QUOTA default 10,000, shown on
  /admin/visitors). Optional work stops early: watch list at 90%, prefetch at 70%, hourly readings at 60%.
  The old prefetch pulled whole histories (8 channels x ~50 units every 15 min) and used up the day's quota;
  prefetch now reads the last 60 days only (~4 units, uploads playlist = "UU" + channel id, no channels call);
  the whole history is read when a page is opened.
- scene watch list (yt_watch_once): RSS feeds of ~400 Indian / followed / roster channels every 4 min, new videos
  checked with videos.list; live ones join the scan (fixes known streamers missing from search, e.g. LoLzZz).
- Moments: at least 8% and 1,000 viewers (chat bursts too, judged when the 3-minute follow ends); news and
  devotional streams skipped.
- Channel page "Live now" card: /api/chlive (scene.live_now), re-read every 2 s; opening a page puts the channel on
  the 2-second YouTube count (scene.HOT). /api/channel never fails silently (falls back to the stored row; the page
  retries). Site-wide "UNDER CONSTRUCTION" strip (web.WIP).
- v22 (29 Oct): /privacy and /terms (tracker/legalpage.py; contact = CONTACT_EMAIL in .env, else the X/Instagram
  accounts) and a footer line on every page (web.LEGAL: Uses YouTube API Services, Terms, Privacy, Google Privacy
  Policy). Built for the YouTube API quota extension request. Scale: CHANNEL_STATS_MAX 300,000/day, up to 5,000
  channels per 15-min run while under 85% of quota; prefetch scales with YOUTUBE_QUOTA (quota/600 channels per run);
  discovery 6 searches per run. Raise YOUTUBE_QUOTA in .env when Google grants more.
- v33 (29 Oct): /categories and /india/categories (tracker/catpage.py, /api/cats -> scene.categories): every game and
  category by watching now, 24-hour change (against the same time yesterday), last 48 hours, daily peaks for 30 days,
  30-day peak and hours watched; Trending = biggest 24-hour rise among categories with 2,000+ watching (300+ India).
  Category pages add "month by month" (/api/catmonths -> scene.category_months): average watching = hours watched /
  hours tracked in the month, gain on the month before, peak, hours watched, all-time peak. Nav: Categories link.
- v34: category ranges appear only once that much history exists.
- v35 (29 Oct): categories default to 24H (hourly bars, peak and hours watched for the last 24 hours = readings x
  scan interval); no text placeholders (a line from the last 48 hours, or the current value as a dot); phone rows get a
  mini chart. Every channel read by default: ytextra.rss_once(400) every 15 min reads the public feed (free, latest 15
  posts with views/likes) of every YouTube channel with nothing stored; prefetch_once does Twitch/Kick without YT quota
  (30/run) and stops YouTube at 60% quota. API errors (quotaExceeded) now raise and fall back to the free channel pages;
  a failed read sets _VFAIL so the page stops "loading" (history_loading). First visit to a channel with no daily stats
  reads them on the spot (channel_extra). Channel page: no "hasn't seen live" text (live card hidden), loading shows a
  skeleton, empty past-streams card hidden.
- v36: category search box on /categories (filters as you type, keeps overall rank); /api/cats returns up to 200 live categories.
- v45 (1 Nov): BMIC ended (preset ended, no countdown); history charts take every tracked event's measured peak (eventpage.event_peaks, ev_ticks), so BMIC 2026 joins the BGMI chart; BGMI page shows a BMIC 2026 banner with its peak linking to /e/bmic/.
- v44: Predict & Win hard-closed Fri 30 Oct 2 PM IST (predict.HARD_CLOSE): no joins or picks after, /predict shows the crowd split to everyone, BMIC banner says picks closed.
- v38: CEGC hidden (preset hidden/ended, skipped in scene._events); picks lock Fri 30 Oct 2 PM IST; peak options 250K-300K ... 700K+ (two columns); back on /predict goes to the previous page or /e/bmic/.
- v37 (30 Oct): Predict & Win switched to BMIC 2026 (predict.EVENT_KEY "bmic", settings in kv pw_settings_bmic). On first
  start the BMSD questions/picks move to pw_bmsd_questions / pw_bmsd_picks and the BMSD results page is frozen in kv
  pw_bmsd_crowd (served at /predict/bmsd); players are kept. 9 questions: champion, 2 PMGC teams, top 3 (ranked), PMGC
  countries (single pick from 6 pairs, UI taps a country once or twice = x2), MVP / best IGL / best clutch (free text),
  peak buckets (auto-resolved), feedback (kind "feedback": private, unscored, listed for the owner). Picks lock Sat 31 Oct
  12:00 IST by default (lock_day "2"); change it on the owner page. Game is open unless PREDICT_OPEN_BMIC=0.
  Owner dashboard: /admin/predict?key=ADMIN_KEY (players with IP, picks, crowd split, set answers, lock time, show
  leaderboard, remove/release accounts, feedback, CSV at /admin/predict.csv). Player IPs stored (ip, last_ip); site
  visitors' IPs kept in memory 2 days and shown on /admin/visitors (privacy policy updated). BMIC page: key art + logo
  (static/eventlogos/BMIC26*.webp, preset "hero"). Team logos for all 16 BMIC teams in static/teamlogos. Predict page
  follows the system light/dark theme. Channel feeds (rss_once) now every 5 min in their own thread; channel_stats falls
  back to the free About pages when the API refuses (quota).

## Ideas not built yet

- YouTube Data API key path for channel country (to confirm a channel is Indian) and exact counts.
- More Indian platforms (Loco, Rooter) if they expose live counts.
- Per-streamer pages (`/s/<sid>`) with their history.
- Weekly auto-posted share cards.
