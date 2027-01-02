"""Streams of real matches (and video-game 'simulations' passed off as them) are Sports, not Gaming; sports video games
played as games stay games (owner, 30 Nov: PRS SOUL, an eFootball 'match simulation' channel, was #7 in India's
YouTube Gaming). Run: python3 tests/test_sport_titles.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene

CASES = {
    "Buffalo vs Ball State LIVE HD | NCAA College Football WEEK 11 | NCAAF LIVE": "Sports",
    "Kentucky vs Northern Arizona LIVE FHD | NCAA Men's College Basketball LIVE": "Sports",
    "🏈Seahawks vs 49ers LIVE 🏈 | Seattle vs San Francisco | Sunday Night Football": "Sports",
    "🔴 FC Porto x Sporting 2-0 | RESUMO E MELHORES MOMENTOS 🔥 | Liga Portugal 2026 | Simulação eFootball": "Sports",
    "🔴 Dortmund gegen Leverkusen 1 - 2 | HIGHLIGHTS & GOALS | Bundesliga 2026 | eFootball PES 21": "Sports",
    "🔴Arsenal vs Manchester City LIVE | Premier League 2026/27 Epl Match Game Simulation": "Sports",
    "🔴 BROWNS VS RAIDERS LIVE 🏈 | NFL WATCH PARTY | MADDEN 27 SIMULATION": "Sports",
    "DEPORTIVO LA CORUNA VS BARCELONA | LALIGA LIVE REACTION!!": "Sports",
    # games stay games
    "NBA 2K26 MyCareer | Lakers vs Celtics": "Other",
    "eFootball 2026 live | Barcelona vs Real Madrid | La Liga": "Other",
    "EA FC 26 | Arsenal vs City | Premier League": "EA Sports FC",
    "WWE 2K25 LIVE | Kim Jong vs Gandhi ji | Brutal Finish": "Other",
    "Granny vs Grandpa live horror": "Other",
    "BGMI live | team vs team scrims": "BGMI",
    "Free Fire guild war vs football team": "Free Fire",
    "IND vs PAK live cricket": "Cricket",
    "Auction Day | Booyah Premier League 2027 | Free Fire India": "Free Fire",
}
bad = [(t, scene.classify("", t), want) for t, want in CASES.items() if scene.classify("", t) != want]
assert not bad, bad
for t, want in (("Triplo-duplo do Jokic no jogo de ontem", "Other"), ("New multiplayer horror map with friends", "Other"),
                ("NBA | IND vs DET AO VIVO", "Sports"), ("IND vs PAK live", "Cricket"), ("IPL 2027 auction live", "Cricket"), ("ipl2027 live", "Cricket"),
                ("INDIA VS ENGLAND 3rd ODI", "Cricket"), ("T20 World Cup LIVE", "Cricket"), ("#ipl2027 #cricketlovers", "Cricket")):
    assert scene.classify("", t) == want, (t, scene.classify("", t))
assert scene.section_of("Sports") == "sports"
for t, want in (("Celtics, Magic e mais jogos no CrunchTime | NBA AO VIVO COM IMAGENS", "Sports"), ("IND vs AUS T20 LIVE", "Cricket"),
                ("Rangpur vs Dhaka | Bangladesh Premier League", "Cricket"), ("football and cricket talk", "Cricket")):
    assert scene.classify("Cricket", t) == want, t      # YouTube's card is wrong under another sport's title
print("SPORT TITLES OK")
