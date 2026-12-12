"""SOOP and CHZZK readers (owner, 12 Dec: PMGC's Korean broadcasts), on recorded-shape answers. Run: python3 tests/test_korea.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import platforms, events


class R:
    def __init__(self, j, code=200):
        self.j, self.status_code = j, code

    def json(self):
        return self.j


ANS = {
    "chapi.sooplive.co.kr/api/pubgm/station": {"station": {"user_nick": "PUBG MOBILE KR"}, "profile_image": "//p.img/x.jpg",
                                               "broad": {"broad_no": 1, "broad_title": "2026 PMGC 그랜드 파이널 Day 2", "current_sum_viewer": 12345}},
    "chapi.sooplive.co.kr/api/off/station": {"station": {"user_nick": "off"}, "broad": None},
    "sch.sooplive.co.kr/api.php": {"REAL_BROAD": [{"user_id": "PubgM", "user_nick": "PUBG MOBILE KR", "broad_title": "PMGC 2026 Grand Finals", "total_view_cnt": "12,345"},
                                                  {"user_id": "x", "user_nick": "x", "broad_title": "other"}]},
    "api.chzzk.naver.com/service/v2/channels/abc123/live-detail": {"content": {"status": "OPEN", "liveTitle": "PMGC 2026 그랜드 파이널",
                                                                               "concurrentUserCount": 6789, "liveCategoryValue": "배틀그라운드 모바일",
                                                                               "channel": {"channelId": "abc123", "channelName": "펍지 모바일", "channelImageUrl": "https://i/c.png"}}},
    "api.chzzk.naver.com/service/v2/channels/closed/live-detail": {"content": {"status": "CLOSE", "channel": {"channelName": "c"}}},
    "api.chzzk.naver.com/service/v1/search/lives": {"content": {"data": [{"live": {"liveTitle": "PMGC watch", "concurrentUserCount": 321},
                                                                           "channel": {"channelId": "def456", "channelName": "streamer"}}]}},
}


def fake_get(url, **kw):
    for k, v in ANS.items():
        if k in url:
            return R(v)
    return R({}, 404)


platforms._http.get = fake_get
assert platforms._soop_station("pubgm")["viewers"] == 12345 and platforms._soop_station("off") is None
assert platforms.logo("soop:pubgm") == "https://p.img/x.jpg"
s = platforms._kr_search("soop", "PMGC")
assert [x["vid"] for x in s] == ["soop:pubgm"] and s[0]["viewers"] == 12345, s
c = platforms._chzzk_live("abc123")
assert c["viewers"] == 6789 and c["channel"] == "펍지 모바일" and platforms._chzzk_live("closed") is None
assert platforms._kr_search("chzzk", "PMGC")[0]["vid"] == "chzzk:def456"
# through the event: discovery by search words, then counted by id
ev = events.create("pmgc")
rows = platforms.discover(ev, events.preset("pmgc"))
vids = {r["vid"] for r in rows}
assert {"soop:pubgm", "chzzk:def456"} <= vids, vids
platforms._snap.pop("soop", None)
assert platforms.count("soop:pubgm") == 12345
assert platforms.link("chzzk:abc123") == "https://chzzk.naver.com/live/abc123"
print("KOREA OK")
