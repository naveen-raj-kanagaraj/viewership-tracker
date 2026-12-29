"""Visitor copies of locked pages are rebuilt in the background (29 Dec: the rebuild asked for a request it did not have,
failed, and visitors got channel pages up to 6 hours old)."""
import json
import os
import sys
import tempfile
import time

d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/t.db", USERS_DB=d + "/u.db", GOOGLE_CLIENT_ID="cid", GOOGLE_CLIENT_SECRET="s", SESSION_SECRET="k")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web

n = [0]


def build():
    n[0] += 1
    return {"v": n[0], "pad": "x" * 3000}


def trim(d):
    return {"v": d["v"], "pad": d["pad"][:2000]}


def ask():
    with web.app.test_request_context("/api/channel?sid=yt:x", headers={"Accept-Encoding": "identity"}):
        return json.loads(web._gate("/t:x", 30, build, trim).get_data())["v"]


def age(sec):
    for k in ("/t:x", "/t:x:visitor"):
        t, b, z = web._MEMO[k]
        web._MEMO[k] = (time.time() - sec, b, z)


def wait(v):
    for _ in range(100):
        if ask() == v:
            return True
        time.sleep(0.05)
    return False


assert ask() == 1 and ask() == 1 and n[0] == 1
age(3600)
assert ask() == 1                     # the old copy at once
assert wait(2), "the visitor copy was not rebuilt"
assert n[0] == 2                      # one build serves both
age(3600)                             # the full copy is being rebuilt by someone else: no waiting, the copy at hand
web._MLOCK["/t:x"].acquire()
t0 = time.time()
assert web._memo_full("/t:x", 30, web._jdump(build))[0] < time.time() - 3000 and time.time() - t0 < 1
web._MLOCK["/t:x"].release()
assert wait(3) or wait(4)
print("test_visitor_copy: all OK")
