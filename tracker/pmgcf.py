"""Predict & Win: PMGC 2026 Grand Finals (from 11 Dec 2026; 16 teams from 11 countries).

The game code is the Gauntlet's (tracker/pmgc.py), loaded a second time as its own module G with the finals' teams,
questions and lock, so both games run side by side with their own entries (pg_entries game 'pmgc26f'), settings,
caches and admin page. Use pmgcf.G the way you'd use pmgc (G.state, G.submit, G.closed, ...).

Owner, 11 Dec: 7 questions, all required; Google sign-in; picks can be changed until the lock, 11 Dec 5:30 PM IST.
At the lock the Predict & Win banners leave the site by themselves and the page shows what everyone predicted.
"""
import importlib.util
import os
from datetime import datetime

_spec = importlib.util.spec_from_file_location("tracker.pmgc_finals_game", os.path.join(os.path.dirname(__file__), "pmgc.py"))
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

TEAMS = [   # name, logo slug (static/pmgclogos), Liquipedia pages (unused: the owner's logos are in static/)
    ("Team SouL", "team-soul", []), ("S2G Esports", "s2g", []), ("Gaming Stars", "gaming-stars", []),
    ("BRX MSM Esports", "brx-msm", []), ("ULF Esports", "ulf", []), ("Dplus KIA", "dplus-kia", []),
    ("Nongshim RedForce", "ns-redforce", []), ("eArena", "earena", []), ("Sharper Esports", "sharper", []),
    ("Alpha7 Esports", "alpha7", []), ("All Gamers", "all-gamers", []), ("AK Gold Esports", "ak-gold", []),
    ("4Thrives Esports", "4thrives", []), ("Nigma Galaxy", "nigma-galaxy", []), ("OLD NOT", "old-not", []),
    ("Team Flash", "team-flash", []),
]
FLAGS = {"Team SouL": "in", "S2G Esports": "tr", "Gaming Stars": "tr", "BRX MSM Esports": "tr", "ULF Esports": "tr",
         "Dplus KIA": "kr", "Nongshim RedForce": "kr", "eArena": "th", "Sharper Esports": "th", "Alpha7 Esports": "br",
         "All Gamers": "cn", "AK Gold Esports": "id", "4Thrives Esports": "pk", "Nigma Galaxy": "ae", "OLD NOT": "uz",
         "Team Flash": "vn"}
NAMES = [t[0] for t in TEAMS]
PEAKS = ["Under 700K", "700K-900K", "900K-1.1M", "1.1M-1.3M", "1.3M+"]
SOUL_PLACE = ["Top 3", "4th-8th", "9th-12th", "13th-16th"]
QUESTIONS = [
    {"id": "q1", "kind": "team", "tag": "CHAMPION", "title": "Who wins PMGC 2026?", "options": NAMES},
    {"id": "q2", "kind": "rank", "pick": 3, "tag": "TOP 3", "title": "Pick the top 3 of the Grand Finals, in order",
     "sub": "Tap teams in order: first tap is #1, then #2, then #3. Tap a team again to remove it.", "options": NAMES},
    {"id": "q3", "kind": "choice", "tag": "TEAM SOUL", "title": "Where will Team SouL finish?", "options": SOUL_PLACE,
     "ph": "Select a range"},
    {"id": "q4", "kind": "choice", "tag": "SOUL DINNERS", "title": "How many chicken dinners will Team SouL win?",
     "sub": "Across all Grand Finals matches.", "options": [str(i) for i in range(0, 19)], "num": True,
     "unit": ["chicken dinner", "chicken dinners"], "ph": "Select a number"},
    {"id": "q5", "kind": "team", "tag": "MOST FINISHES", "title": "Which team gets the most finishes overall?",
     "sub": "Total eliminations across the Grand Finals.", "options": NAMES},
    {"id": "q6", "kind": "choice", "tag": "PEAK VIEWERS", "title": "What will the Grand Finals' peak live viewership be?",
     "sub": "Most people watching at once, all platforms together: official streams and watch parties.", "options": PEAKS,
     "ph": "Select a range"},
    {"id": "q7", "kind": "yesno", "tag": "3+ DINNERS", "title": "Will any team win 3 or more chicken dinners?",
     "options": ["Yes", "No"]},
]

G.GAME = "pmgc26f"
G.NAME = "PMGC 2026 Grand Finals"
G.SET_KEY = "pg_" + G.GAME
G.TEAMS = TEAMS
G.TEAM_NAMES = NAMES
G.SLUG = {t[0]: t[1] for t in TEAMS}
G.FLAGS = FLAGS
G.PEAKS = PEAKS
G.QUESTIONS = QUESTIONS
G.QMAP = {q["id"]: q for q in QUESTIONS}
G.RANK_Q = "q2"
G.TIE_QS = ("q5",)                     # most finishes: a tie counts for every tied team
G.FINAL = {}
G.TRACKER_DAYS = ((2026, 12, 11), (2026, 12, 14))
G.PEAK_EDGES = [700, 900, 1100, 1300]
G.LOCKED_MSG = "Picks are locked. The Grand Finals have started."
G.DEFAULTS = {"lock": datetime(2026, 12, 11, 17, 30, tzinfo=G.IST).timestamp(), "answers": {}, "show_lb": False,
              "prize": "Top predictors win free UC, cash prizes, gift cards and coupons. Winners are announced after the Grand Finals.",
              "logo_urls": {}}


def results_on_once() -> bool:
    """Owner, 14 Dec: "show me the winners of both predict and win". The Grand Finals results are in; show its
    leaderboard on /predict/pmgc once (the same switch as the admin page, which can turn it off again)."""
    st = G.store
    if st.kv_get("pg_pmgc26f_lb_on_v1"):
        return False
    s = G.settings()
    if not all(G._ans(q["id"], s) is not None for q in G.QUESTIONS):
        return False
    G.save(show_lb=True)
    st.kv_set("pg_pmgc26f_lb_on_v1", {"ts": int(__import__("time").time())})
    return True
