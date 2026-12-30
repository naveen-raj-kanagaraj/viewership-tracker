# Daily review of the India rankings (11:37 PM IST, before the 12:05 AM rankings run)

Goal: the India rankings on Twitch, Kick and YouTube contain only real, Indian streamers, each in the right
category. Decisions go into `overrides.json` (repo root). The server re-reads it from GitHub every 10 minutes,
so a merged change is live for the 12:05 AM run without a deploy.

Budget: this runs every day, so keep it small. Only check channels not reviewed in the last 14 days. Use the
site's own data first; open a platform page only when the data can't decide, and at most 15 pages per run. No
screenshots unless a page can't be read as text. Don't change any code: only `overrides.json`.

## Rules (owner's, 22-24 Nov)

- Indian = based in India, or speaking Indian languages, or Indian abroad ("British Indian"). Not Indian:
  Pakistan, Bangladesh, Nepal, other countries. Twitch's "Hindi" language setting alone is not proof (Pakistani
  streamers pick it: Twitch has no Urdu).
- Rankings are of real streamers. Block: viewbotted channels (live viewers their followers can't explain: peak
  above followers, or average above a quarter of followers; real channels average 1-5% of followers), banned or
  deleted channels, 24/7 restreams of TV shows or matches (Bigg Boss, cricket) with few followers, fakes and
  scams, upload-only channels (no live streams).
- Category = what the channel actually streams (its games / content over 30 days), not the platform's label.
  YouTube categories: Gaming, Sports, News & Politics, Music, Entertainment, People & Blogs. Kick / Twitch:
  Gaming, Esports, Just Chatting, IRL, Music, Sports, News, Devotional, Podcasts & Talk, Other.
  GTA RP, BGMI, Free Fire are Gaming. Chess is Sports (owner, 29 Nov).
- Live stock / options / forex / crypto trading channels are Education, never Gaming, whatever YouTube's label says
  (owner, 30 Nov: Karol SEBI Registered IITian sat in YouTube Gaming). Check the YouTube Gaming top 100 for any channel
  whose streams aren't games (trading, news, talk, music) and set its category.
- Fakes to block on sight (owner, 30 Nov: PRS SOUL sat at #7 in YouTube Gaming; the audit found 30 more): video-game
  "simulations" of real matches sold as the match ("Simulação eFootball", "Full Match | Video Game Simulation", "Madden
  27 simulation"), US college / pro sports "LIVE" streams on Indian channels (NCAA, NFL, NBA: these channels are
  hijacked, stream once for under an hour and delete the video), lottery draws ("LIVE DRAW TOTO MACAU"), fake
  "GTA 6 launch day / world premiere" streams, and match / TV restreams. A channel whose YouTube label says Gaming but
  whose 30-day titles are matches, trading, talks or news is not Gaming: read the titles, not the label. Titles in
  Portuguese / Turkish / German / Urdu, or a bio naming Nepal / Bangladesh / Pakistan -> not_india.
- Looped Shorts-feed "lives" (owner, 6 Dec: NAITIK 09, SANGU IS LIVE and BOSS GAMING passed this review on 30 Nov): one
  recorded clip restreamed again and again as "LIVE" in the YouTube Shorts feed. Signs: the same title and thumbnail on
  every stream ("GTA 5 LIVE 🔥 #shortsfeed #shorts"), 20-60 minutes each, several a day, 7-day views 20x+ the
  subscribers, spam Super Chats (diamond sellers). Block. A real person playing in a vertical / Shorts live (titles and
  games change, facecam, talks to chat) stays.
- Twitch: the owner's Twitch login is connected (followers are read, so the bot test works on Twitch). Twitch India lists
  only channels approved in `india` (owner, 1 Dec). Owner, 20 Dec: "i want all indian twitch channels": every run also
  reads `/api/india/twitch_candidates?auth=1` (Twitch channels the site judges Indian, not yet approved) and checks the
  unreviewed ones like any other channel: Indian (bio, chat language, titles) and real -> add to `india`; foreign ->
  `not_india`; bots -> `block`. The code also drops Twitch channels averaging 50+ viewers that aren't affiliates;
  TV / Bigg Boss restreams on 'study' or 'watchparty' channels -> block. Tournament broadcasts (CEGC, BMSD ...) are Esports on Kick / Twitch.

## Steps

Access: the site shows full rankings and channel data only to signed-in people. The review's browser isn't signed in;
it gets the full answers by adding `auth=1` to every API address, from the owner's own network (trusted automatically
for 7 days each time the owner uses the site signed in: auth.trusted). If the lists still come back empty or `locked`,
the owner hasn't used the site from this network for a week: say so in the notification (open the site signed in once).

1. Repo: `/home/claude/viewership-tracker` (clone `naveen-raj-kanagaraj/viewership-tracker` if missing), `git pull`.
   Read `overrides.json`: `reviewed` holds the date each channel was last checked.
2. Site data, in the built-in browser on `https://live.letsgrowesports.com` (one `javascript_exec` per platform):
   `/api/topch?platform=twitch&metric=peak_7d&country=IN&limit=100&auth=1`, the same for `kick`, and for `youtube` both
   `metric=peak_7d` and `metric=views_7d&category=Gaming`. For each row not reviewed in 14 days, fetch
   `/api/channel?sid=<sid>&auth=1` and keep only: name, title, `india_why`, `profile` (followers, bio, links, gone),
   `periods['30d']` (peak, avg, hours, games), and the row's category / game. Return compact JSON.
3. Decide from that data:
   - followers known and the bot test fails, or `profile.gone` -> block.
   - `india_why` rests on weak evidence (a title word, a tag, the name) and the bio / title / games say another
     country -> not_india. Clear Indian evidence (Hindi / Indian-language chat share, Indian bio, Indian events)
     -> nothing to do.
   - category doesn't match the 30-day games / content -> set `category[sid]`.
   - Only if still unsure: open the channel page as text (`twitch.tv/<login>/about`, `kick.com/<slug>/about`,
     `youtube.com/channel/<id>/about`) and read followers, bio, country, recent streams. 15 pages at most.
3b. Data checks (owner, 24 Nov: "check the data regularly so there's no discrepancies"), in the same
   `javascript_exec`, on the top 10 of each platform list from step 2 (their `/api/channel` you fetch anyway):
   - the ranking's `peak_7d` must not be above the channel page's `periods['7d'].peak` (same window and rule since
     24 Nov; the channel page may be higher only if the channel streamed after the rankings' update time);
   - `avg <= peak`; hours watched within 10% of average x hours live; YouTube views gained in 7 / 30 days at most
     60% of lifetime views; no follower / subscriber count of 0 on a channel with a peak;
   - `/api/compare?c=<the two biggest YouTube streamers>&range=7d`: each `growth` within 5% of the ranking's
     `views_7d`, and `live.peak` equal to the channel page's 7-day peak.
   A failed check is a code or data bug, not an override: don't touch code, list it for the owner with the sid, both
   numbers and the URL. Budget: no extra page opens; these are API reads only.
4. Edit `overrides.json`: add to `india` / `not_india` / `block` / `category`, set `reviewed[sid]` to today's
   date for every channel checked (also the ones that were fine), and a short reason in `notes[sid]`
   ("634 followers, peak 17,184: viewbots"). A broadcaster or event channel whose big audience is real but comes
   from outside its subscribers (JioBLAST: 43K peak on 24K subs) goes in `real` instead: it skips the follower test.
   Known streamers (owner, 31 Dec: "if streamers are previously in any week list and if they hit new peak you can just
   add them"): a channel already reviewed as fine, or already in an earlier week's list, that now fails the follower
   test only because of a new peak (no loop, restream or fake signs) goes straight into `real` with a note. Don't ask
   the owner. New or unknown channels still get the full bot test. Keep sids lowercase for Kick / Twitch, exact for YouTube (`yt:UC...`).
5. `python3 tests/test_overrides.py` must pass. Commit on a branch, open a PR, squash-merge (the session's
   attribution lines). No deploy is needed.
6. Tell the owner in a few lines: how many channels checked, what was blocked / moved / re-categorised and why,
   any failed data check, and anything only they can decide. If nothing changed, say so in one line.

Never write the live database, never print secrets, never log in to accounts, don't scrape TwitchTracker.
