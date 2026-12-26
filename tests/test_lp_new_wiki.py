"""A game added to Liquipedia's wiki list (owner, 29 Nov: CrossFire, Delta Force) is read at the next start, not up to
6 hours later, and that read doesn't move the 6-hour schedule. Run: python3 tests/test_lp_new_wiki.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import liquipedia, store, events

assert liquipedia.WIKIS["crossfire"][0] == "CrossFire" and liquipedia.WIKIS["deltaforce"][0] == "Delta Force"
store.kv_set("lp_tours", {"ts": 1000.0, "tours": [{"id": "valorant/x", "wiki": "valorant", "game": "Valorant", "name": "x"}]})
asked = []


class R:
    status_code = 200

    def json(self):
        return {"query": {"pages": [{"revisions": [{"slots": {"main": {"content": "*"}}}]}]}}


def get(url, **k):
    asked.append(url.split("/")[3])
    return R()


events._http.get = get
liquipedia.GAP = 0
liquipedia.parse = lambda wiki, text: [{"id": f"{wiki}/t", "wiki": wiki, "game": liquipedia.WIKIS[wiki][0], "name": "t"}]
assert liquipedia.fetch_once(only=["crossfire", "deltaforce"]) == 2 and asked == ["crossfire", "deltaforce"]
have = store.kv_get("lp_tours")
assert have["ts"] == 1000.0 and {t["wiki"] for t in have["tours"]} == {"valorant", "crossfire", "deltaforce"}, have
asked.clear()
liquipedia.fetch_once()
assert len(asked) == len(liquipedia.WIKIS) and store.kv_get("lp_tours")["ts"] > 1000
# a wiki Liquipedia refused with 429 shows on health with its error, and the 6-hour list keeps its last good copy
class R429:
    status_code, headers = 429, {}
tries = []
events._http.get = lambda url, **k: tries.append(url) or R429()
liquipedia.fetch_once()
assert len(tries) == 1 and liquipedia.cool_left() > 3000            # one refusal: nobody else is asked, an hour's rest
STEP = store.kv_get("lp_cool")["step"]
store.kv_set("lp_cool", {"until": 0, "step": STEP}); liquipedia.fetch_once(only=["crossfire"])
assert store.kv_get("lp_cool")["step"] == 2 * STEP                   # refused again: twice as long
assert liquipedia.STATUS["crossfire"]["error"] == "HTTP 429" and any(t["wiki"] == "crossfire" for t in store.kv_get("lp_tours")["tours"])
print("LP NEW WIKI OK")
