# Daily search for Indian tournaments

Goal: every tournament held in India or for Indian players, any game, is in `tracker/live/tours.json` with the right
dates before it starts. The server re-reads that file by itself (no restart), lists the event under upcoming and makes
its tracker 2 days before it starts; watch parties are found and counted by the tracker. Needed because Liquipedia
refuses the server (HANDOFF 205, 206). Once the health page shows Liquipedia being read, this can go weekly or stop.

Budget (owner: "dont waste my credits"): at most 4 web searches and 4 pages a run. Don't read HANDOFF.md, the code or
the rest of the repo. No new event: stop, one line.

1. `git pull`. Read only the names and dates: `python3 tests/test_tours_file.py --list`.
2. WebSearch (standard), with this month and the next in the query:
   - BGMI / Free Fire tournaments India, dates announced
   - Valorant / CS2 / PUBG / Dota 2 tournaments India, South Asia, dates
   - one other game group, a different one each day: MLBB and Honor of Kings; Call of Duty Mobile and Clash of Clans / Clash
     Royale; EA FC and eFootball; Real Cricket; Pokemon Unite, Tekken, Street Fighter; chess events that are streamed
   - organisers: NODWIN, Skyesports, JioBLAST, KRAFTON India, Upthrust, Tesseract, Red Bull, Predator, iQOO, college cups
   Good sources: talkesport.com, respawn.outlookindia.com, gamingamigos.com, sportskeeda.com, the organiser's own page.
   Never open liquipedia.net (it blocks fast readers) and never name sources on the site.
3. Add an event only when a page gives its start AND end date, it starts within 60 days or is on now, and it will be
   streamed. The dates must be on the organiser's page or on two sites. Unsure: leave it out and name it in the summary.
   Also correct the dates of listed Indian events when they changed or a final was announced.
   Not: registration periods, offline-only qualifiers as events of their own, creators' own custom rooms, finished events.
   One tournament with many stages is ONE row from its first streamed stage to its final, with `"stages": true`.
4. Row: `name` (short name and year), `game` (spelled as in the file), `start`, `end`, `wiki` (pubgmobile, freefire, valorant,
   counterstrike, ... as in the file), `full`, `series`, `alias` (what streamers write in titles; specific, never one
   generic word), `youtube` (official channel ids "UC...", only when certain), `queries` (2 to 4, with "watch party"),
   `"gl": ["IN"]`, `"india": true`.
5. `python3 tests/test_tours_file.py`, then commit only `tracker/live/tours.json` on a branch, open a PR and merge it (the
   owner approved merging, 27 Dec). Nothing else may change.
6. Summary for the owner, no em dashes, at most 5 lines: added, corrected, unsure.
