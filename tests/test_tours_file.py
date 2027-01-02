"""tracker/live/tours.json is well formed (the daily event search edits it: docs/EVENT_SEARCH.md).
Run: python3 tests/test_tours_file.py   (--list: the events on now and coming, one per line)"""
import json, os, re, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = json.load(open(os.path.join(ROOT, "tracker", "live", "tours.json"), encoding="utf-8"))["tours"]
if "--list" in sys.argv:
    for t in sorted(T, key=lambda t: t["start"]):
        if not t.get("end") or t["end"] >= date.today().isoformat():
            print(t["start"], t.get("end") or "open", t["game"], "|", t["name"], "| India" if t.get("india") or t["game"] == "BGMI" else "")
    sys.exit()
WIKIS = set(re.findall(r'^    "(\w+)": \("', open(os.path.join(ROOT, "tracker", "liquipedia.py"), encoding="utf-8").read(), re.M)) | {"", "chess"}
seen = set()
for t in T:
    n = t["name"]
    assert n and n.lower() not in seen, f"twice: {n}"
    seen.add(n.lower())
    assert t["game"] and t.get("wiki", "") in WIKIS, f"{n}: wiki {t.get('wiki')}"
    s = date.fromisoformat(t["start"])
    assert not t.get("end") or date.fromisoformat(t["end"]) >= s, f"{n}: ends before it starts"
    assert all(re.fullmatch(r"UC[\w-]{22}", c) for c in t.get("youtube") or []), f"{n}: youtube ids"
    assert all(len(a) >= 5 for a in t.get("alias") or []), f"{n}: alias too short"
    for k in ("alias", "queries", "gl", "youtube", "twitch"):
        assert isinstance(t.get(k, []), list), f"{n}: {k}"
print(f"TOURS FILE OK: {len(T)}")
