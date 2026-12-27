# Live Viewership Tracker

**Real-time audience analytics for creators and live streams across YouTube, Twitch and Kick.**
Live at [live.letsgrowesports.com](https://live.letsgrowesports.com), used by 5,000+ people a day.

> Maintaining it? Start with [docs/HANDOFF.md](docs/HANDOFF.md). How it works under the hood: [docs/TECHNICAL.md](docs/TECHNICAL.md).

![India overview: everyone streaming live in India right now, updated every 2 seconds](docs/site-overview.jpg)

| Event tracker (PMGC 2026) | Watch-party leaderboard |
|---|---|
| ![PMGC 2026 tracker: 4,99,214 peak, official vs watch parties](docs/site-event.jpg) | ![Watch parties ranked, India / outside India, YouTube and Kick merged](docs/site-event-board.jpg) |
| **Rankings, India** | **Worldwide overview** |
| ![Top channels in India by peak live viewers](docs/site-rankings.jpg) | ![Everyone streaming live worldwide](docs/site-global.jpg) |

**Share cards** (made on the site, sized for Instagram posts and stories and for X):

![Leaderboard, streams and streamer rank cards for PMGC 2026](docs/share-cards.jpg)

## The problem

Audience numbers for creators and live events are late, partial and split across platforms.

- Event viewership is usually published days later and often counts only the official broadcast.
- YouTube, Twitch and Kick each report in their own way; nobody adds them up per creator, game or country.
- Channel trackers say little about creators outside the US, about live audiences, or about how a channel's recent videos actually perform.

**GTA 6 launch day (18 Nov 2026):** the site measured **12.7 million people watching live streams at once worldwide**, with GTA 6 alone peaking at **7.08 million** across YouTube, Twitch and Kick, and the top Indian GTA 6 creators (Mythpat 125K, CarryisLive 103K, GamerFleet 90K) ranked against the world.

**PMGC 2026, Day 1 (26 Nov):** the site measured **4,99,214 people watching at once** at 8:21 PM IST across 300 streams, and **73% of them (3.63 lakh) were on watch parties**, led by Snax Gaming at 2,11,073. The official broadcasts peaked at 1.36 lakh.

**What the data showed:** at the peak of BMSD 2026, a national esports final, this site measured **653,067 people watching at once, and 57% of them were on creators' watch parties, not the official stream.** An official-only report would have missed most of the audience.

## Who it's for

| User | What they get |
|---|---|
| Creators and streamers | Growth, rank in their category and country, share cards and a live rank badge for their media kit |
| Brands and agencies | Creators ranked by real, current views; side-by-side compare across platforms |
| Tournament organizers | The true live audience of an event, official broadcast plus watch parties, every 2 seconds |
| Fans and media | What the world (or India) is watching right now, top creators today, the moments everyone jumped in |

## What it does

Two views of the same data: **Worldwide** at `/global` and **India** at `/india`. Every page, share link and card
keeps its region in the address.

- **Live dashboard:** everyone watching right now across YouTube, Twitch and Kick, by platform, category and game, refreshed every 2 seconds. Every live Twitch stream is counted, plus Kick and YouTube: over 100,000 live streams at once (126,100 on 5 Nov 2026).
- **Esports and tournaments:** every tournament on now, grouped by game. Each one has its own page (`/global/t/<name>`, `/india/t/<name>`) that adds up every channel carrying it, in any country or language: official broadcasts, regional channels (for example Garena's country channels for one Free Fire event) and co-streams. Combined watching now, combined peak, today's line, peak by day, hours watched, every channel's own peak, languages, and a share card. League names and editions (FFWS and FFWS 2026, CEGC and CEGC 2026) are one event, never two cards.
- **Event trackers:** the site's own end-to-end trackers for esports (official broadcast plus watch parties every 2 seconds, with the split). Tracked so far: BMSD 2026 (653K peak), BMIC 2026, CEGC 2026, PIC 2026, PMGC 2026 (worldwide; Grand Finals 11-13 Dec). Tracking starts by itself when the official channel goes live; the publisher's own channels are polled directly every minute on every platform (PMGC: 27 PUBG MOBILE YouTube channels, 14 TikTok accounts, Kick and Twitch), and watch parties scheduled in advance are searched for from 3 hours before the start. **Only streams showing the event count:** every title must name the event (official channels too); titles that also name another game or show, or say scrims, rank push, custom rooms, gameplay, highlights, IRL or updates are left out with the reason on the admin page. For worldwide events, watch parties are found across every region, checked against each channel's past PUBG Mobile / BGMI streams (and their chat when unknown), split into India and outside India from the streamer's own bio, and a streamer live on both YouTube and Kick is one row with both peaks. Each stream shows a viewer line, average and peak time; a CSV of the day goes to the owner after every broadcast.
- **GTA 6 launch coverage:** from release (18 Nov 2026, 10:00 UTC) the site sweeps the whole world for GTA 6 streams: every Twitch page of the category (up to 40,000 streams), Kick by viewers and in 16 languages, and 32 YouTube searches across the main countries and languages. The top 1,000 streams are re-read every 2 seconds. Streams count from 1 viewer. A channel is in the GTA 6 lists if even one of its streams was GTA 6. Because YouTube does not label a stream's game in its API, YouTube channels are checked against their own streams: the game card YouTube shows under the video, then the title. Titles that only talk about GTA 6 ("waiting", "countdown", "reaction", `#gta6` tags) and re-streams that copy a bigger channel's title word for word are kept out.
- **Channel pages for any channel:** subscribers, lifetime views, views gained per day, every recent video (sortable by date, views, likes, engagement), past live streams with each stream's peak, best day and time to post, rank in its category and country, the same creator's channels on other platforms, and a live-day share card while the channel is streaming. Kick and Twitch views come from their VODs. Official esports channels (for example Krafton India Esports) show their events first.
- **Rankings:** one list per platform plus **All platforms** (YouTube, Twitch and Kick together), by peak live viewers, average live viewers, hours watched, views gained, engagement, subscribers gained or total views. Channels live right now are tagged LIVE. Every metric has a period: 24 hours, 3 / 7 / 30 days, 3 / 6 months, year to date, 1 year, lifetime, or **any dates from a calendar** (one day, a week, a month). Filter by category, country and any game (a type-to-search box that also works on phones), and search any channel by name to see its real place in the list. India rankings show each channel's **worldwide rank** when it is in the world's top 50. Share cards come in ranges (top 1 to 10, 11 to 20 ... 41 to 50) for posts and stories.
- **Clean lists:** channels that loop a live in the YouTube Shorts feed (huge "live" numbers from people scrolling past) are tagged SHORTS LIVE and left out of the rankings unless "Include Shorts lives" is on. Viewbotted and fake channels found in the daily review are blocked. Country is decided from the channel's own country, chat language, bio and titles; a title alone needs two separate signs of India (an Indian script or regional language counts by itself), and borderline channels go to the owner for review.
- **Categories:** every game and category ranked by watching now, with the change against 24 hours ago, hourly bars, peak and hours watched over the same periods, trending, and share cards with the bar charts.
- **Moments:** sudden audience jumps detected from chat speed and viewer counts, each one playable on the site from 30 seconds before the jump.
- **Search:** any of about 1 million channels, any game or tournament, answered from memory in well under a second (one scan of a pre-joined index). Compare also looks channels up on YouTube, Twitch and Kick at the same time and shows whatever answers within 6 seconds.
- **Share cards and channel badges:** sized for Instagram and X, each carrying the region link (`live.letsgrowesports.com/global` or `/india`). Global cards use US Central time and US number format; India cards use IST. A live channel badge creators can show on their own pages.
- **Always counting:** the time between two scans of a live channel is counted in full (up to 30 minutes, covering the slower scans during big tournaments), the last-seen state survives restarts, and `/api/health` shows when the last scan was saved (a Telegram alert after 45 minutes only with `TELEGRAM_ALERTS=true`).
- **One definition of "today":** every "today" number (peaks, hours watched, top lists, cards) is the last 24 hours, so the overview, rankings and cards always agree.
- **Predict & Win:** a free prediction game per tournament (Google sign-in plus Instagram ID, every question required, picks editable until the lock). PMGC 2026 Grand Finals: 7 questions with team logos and country flags; at the lock the promos leave the site by themselves and the page shows what everyone predicted. **Season table** (`/predict/season`) across BMSD, BMIC, the PMGC Gauntlet and the Grand Finals, each event scaled to 1,000 for its winner. **Referral links** (`?r=handle`): +10 season points per new friend who plays, up to 10 per event, checked by the owner before they count.
- **Compare and the world map.**

<p align="center"><img src="docs/site-mobile.jpg" width="260" alt="The PMGC tracker on a phone"></p>

## Product management

Built with LLM coding tools (Claude, Cursor, Lovable) and tested on the live site before every release. The work below is the product side: what to build, for whom, why, and how to know it worked.

| PM responsibility | What was done here | Evidence |
|---|---|---|
| **Strategy and vision** | Positioned the product where existing trackers are weak: live audiences across three platforms, creators outside the US, and event audiences including watch parties. Set the north star (channel pages viewed per week) and a now / next / later roadmap. | [Roadmap](docs/product/ROADMAP.md), [PRD goals](docs/product/PRD.md#3-goals-and-non-goals) |
| **Voice of the customer** | Defined four users and their jobs to be done. Benchmarked the experience against Social Blade, Playboard, StreamsCharts and Esports Charts. Validated the core problem with data: 57% of the BMSD 2026 peak audience was on watch parties that official-only reports leave out. | [Users and jobs](docs/product/PRD.md#2-users-and-jobs-to-be-done), [Case study](#case-study-bmsd-2026) |
| **Requirements and scoping** | Wrote the PRD with prioritized requirements (P0 to P3), explicit non-goals (no logins, no paid plans in beta) and acceptance criteria for each release. | [PRD](docs/product/PRD.md) |
| **Decisions and trade-offs** | Logged 12 product decisions with the trade-off behind each, for example rejecting impossible readings rather than showing them, and counting every Twitch stream instead of only the top 2,000. | [Decision log](docs/product/DECISIONS.md) |
| **Cross-functional and partners** | Worked within YouTube, Twitch and Kick developer programs; prepared the YouTube API compliance audit and quota extension (privacy policy, terms, architecture and user flow diagrams); used the tournament organizer's official list of permitted watch-party streamers. | [Privacy](https://live.letsgrowesports.com/privacy), [Terms](https://live.letsgrowesports.com/terms) |
| **Go-to-market and launch** | Launched on a live national esports event (BMSD 2026) for an instant audience. Built distribution into the product: share cards sized for Instagram and X, live rank badges creators embed on their own pages, an India-first view for the core market. Free during beta to grow audience and data first. | [Decision 11](docs/product/DECISIONS.md) |
| **Metrics, data and iteration** | One written definition for every number. Instrumented privacy-friendly visitor analytics, data-source health and API usage on an owner dashboard. Iterated from what the data and testing showed: tightened moments after small jumps were flagged, fixed low Twitch totals, added same-day views for new channels. | [Metric definitions](docs/product/METRICS.md) |

**Product manager and product owner.** As product manager: the vision, market positioning, roadmap and success metrics. As product owner: the backlog and the release cadence, with 72 releases merged in 12 days (19 to 30 Oct 2026), each with automated tests and an acceptance check before release.

**Problems worked through**
- **Trust:** impossible readings (lifetime views below a channel's own biggest video, "10.56K" misread as 1,056) are rejected automatically instead of shown.
- **Platform limits:** a background job was using up the daily YouTube API allowance; added a usage meter with priorities, cut the cost per channel, and filed a quota extension so the site can follow 100,000+ channels.
- **Coverage:** Twitch totals looked low next to other trackers because only the top streams were counted; the worldwide view now counts every live Twitch stream.
- **Signal over noise:** moments now need a real audience jump (8% and 1,000 viewers) and skip news streams.
- **Product health:** an owner-only dashboard shows visitors, API use and any data source that failed, so problems are caught by the product, not by users.
- **Regressions:** a release silently dropped every visitor count during BMIC; it was traced, fixed within the day and a test now guards it. Kick's API rate limit is handled by pausing category calls for 10 minutes instead of failing every scan.
- **GTA 6 launch day under load:** pages slowed and live numbers paused. Measured instead of guessed: per-step timings in the logs showed every page rebuilding the same live list and daily totals, and the server showed the database's write-ahead log had grown to 5.25 GB (larger than the 4 GB database) because it never got a quiet moment to reset. Shared the expensive lists across pages, moved checkpoints to a background job, folded the log in once with the tracker stopped (26 seconds), and kept page data across restarts so a deploy never shows blanks.
- **GTA 6 list accuracy:** channels that only mentioned GTA 6 in a title, re-streams, and a channel the owner flagged as a scam appeared in the India GTA 6 lists. Added the stream-level check above. Its first version removed real GTA 6 channels when YouTube returned a page without a title; caught within the hour from the rankings themselves and changed so a channel is removed only on clear evidence.
- **Fake "live" audiences:** channels looping a live in the YouTube Shorts feed showed lakhs of viewers with nobody watching a stream. Detected from their own streams (Shorts tags, views per hour far above what a peak allows), tagged, and left out of rankings by default instead of deleted.
- **Fixing by category, not by question:** the Ask box's held-out questions are never used to tune it. Misses are grouped (name resolution, date ranges, defaults), fixed as a class, and re-run once.
- **Own mistakes caught early:** a stricter country rule would have removed 1,601 real Indian channels; the review list built for it showed this within minutes, and the rule was made tiered. A job moving Indian Kick "PUBG Mobile" days to BGMI also moved PMGC watch parties; every move is logged, so it was undone and the rule now keeps event days.
- **Search speed:** with about 1 million channels, a name search took 2 to 20 seconds (normal, compare and rankings). Now one scan of a joined index, outside lookups in parallel, and only the matching rows built.
- **Event-day product calls:** BMIC Predict & Win locked at 2 PM IST on Day 1 by rule (no late picks), with results made public at close; the 2026 BMSD game was archived with its results page kept.

## Case study: BMSD 2026

Battlegrounds Mobile India Showdown 2026, tracked end to end: 7 broadcast days, 92 streams, one reading every 2 seconds.

| | |
|---|---|
| **Peak concurrent** | **653,067**, Sun 18 Oct, 4:55 PM IST |
| Official broadcast at that moment | 282,071 |
| Watch parties at that moment | 370,996 (57%) |

![BMSD 2026 Grand Finals, concurrent viewers](docs/finals-day.png)

The official broadcast and the watch parties rise and fall together with each match, but watch parties carried more of the audience at all but one of the finals' match peaks. Every figure is reproducible from `exports/bmsd/`.

## How it works

- **Sources:** YouTube Data API (channel and video statistics, read-only), YouTube's public live pages, Twitch and Kick official APIs, and public tournament schedules for which events are on.
- **Freshness:** live counts every 2 seconds for Kick and Twitch channels, also during big events (and for the biggest YouTube streams; every other YouTube stream refreshes with each full scan of all live streams); channel statistics daily plus hourly readings for the most active channels.
- **Accuracy:** sanity checks on every reading, labelled estimates, metered API use, rate limits handled by waiting rather than dropping data.
- **Speed:** pages are built ahead of time and served from memory (the most opened pages, the 40 biggest categories, every live tournament and the top channels in each region), kept across restarts, and refreshed in the background so a visitor never waits for a rebuild. Pages read the database through their own read-only connections, so they never wait for the tracker writing new readings. The live list and daily totals are built once and shared by every page, and the database log is checkpointed in the background so it stays small. Day totals per category and game are kept pre-added (and saved to disk, so a restart doesn't make game pages slow), the rankings' 62 days of per-channel day sums load in the background, and each ranking list is kept for two minutes so a name search inside it is instant. Anything that needs an outside call (a YouTube start time, a channel's first statistics) runs in the background, never inside a page load.
- **Stack:** Python and Flask, SQLite (WAL), Cloudflare in front of a single cloud VM, stdlib-first so updates deploy without new dependencies.
- **Privacy:** no tracking cookies; free accounts (Sign in with Google) only to open full lists, and the Ask box keeps questions with an account or random id. Visitor IP addresses are held in memory for 2 days only (abuse and bots); Predict & Win stores players' IP addresses to stop duplicate accounts. Both are disclosed in the [privacy policy](https://live.letsgrowesports.com/privacy).

- **Ask box (in testing, admin only):** "Ask the tracker", a question box for the worldwide and India pages. Claude answers through twelve lookups that call the same functions the pages use (find a channel, live now, rankings, channel stats, compare, rising, game stats, game rankings, Super Chats, tournaments, watch parties, how the site works), so every number comes from the site's own data, with the time and links to the pages. It never uses its own knowledge for figures and says so when the data can't answer. Names are resolved like a person would (the bigger channel when one is clearly bigger, a short "which one did you mean?" otherwise). Accuracy is checked against two question sets: the release test (38 questions, 100%) and a held-out set of 71 real questions that is never tuned against (94.4%, the misses reviewed). A question that has no answer text after 30 seconds shows a link to the right page instead and isn't counted.

### Ask box: limits and switches

| Setting (`.env` on the server) | Default | What it does |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Needed for any answer. Server only, never in git. |
| `ASK_MODEL` | `claude-sonnet-5-5` | Or `claude-haiku-4-5-20251001`. `"model"` in `tracker/live/ask.json` overrides it without a restart. |
| `ASK_ANON_LIMIT` / `ASK_USER_LIMIT` | 1 / 4 | Questions for visitors / signed-in accounts. Only answered questions count. |
| `ASK_LIMIT_WINDOW` | `lifetime` | Or `daily` (IST day). |
| `ASK_MONTHLY_USD` | 25 | Spend cap. Telegram alert at 80% (only with `TELEGRAM_ALERTS=true`); at the cap the box says "Ask is resting until next month". |
| `ASK_ENABLED` | 1 | 0 turns it off whatever else says. |

`tracker/live/ask.json` `{"enabled": true}` turns it on for everyone (no restart). Admins can always ask, to test. `/admin/ask` (admin only) shows spend, usage, the question log and failed answers, name collisions, and runs the two accuracy tests: `tests/ask_eval.json` (38 questions, expected answers worked out from the database at run time; release at 90%+) and `tests/ask_holdout.json` (71 real questions, never tuned against). Counts and the log are in `data/ask.db` (git-ignored, in the nightly backups).

Details, commands and configuration: [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env      # every setting is optional
python track.py           # tracker + website at http://localhost:8092
```

Keys go in `.env` (never in git). Setup, hosting and every option: [docs/TECHNICAL.md](docs/TECHNICAL.md).

---

Unofficial. Not affiliated with YouTube, Google, Twitch, Kick or any game publisher. Uses YouTube API Services: [YouTube Terms of Service](https://www.youtube.com/t/terms), [Google Privacy Policy](https://policies.google.com/privacy).
