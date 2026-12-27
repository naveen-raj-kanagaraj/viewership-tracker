"""Nothing goes to Telegram unless TELEGRAM_ALERTS=true (owner, 26 Dec: "i dont want any messages on telegram"), even
with the bot's token set. Run: python tests/test_telegram_off.py"""
import os, sys, tempfile
os.environ.update(TRACKER_DB=tempfile.mkdtemp() + "/a.db", TELEGRAM_BOT_TOKEN="x", OWNER_TELEGRAM_ID="1")
os.environ.pop("TELEGRAM_ALERTS", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import requests
from tracker import eventlog, tunnel

posts = []


class Ok:
    ok = True


requests.post = lambda url, *a, **k: posts.append(url) or Ok()

for off in (None, "", "false", "0"):
    if off is not None:
        os.environ["TELEGRAM_ALERTS"] = off
    assert eventlog._send("x") == "off"
    assert eventlog._send("x", b"1", "a.csv") == "off"
    tunnel._notify("x")
    assert not posts, posts

os.environ["TELEGRAM_ALERTS"] = "true"
assert eventlog._send("x") == "ok"
tunnel._notify("x")
assert len(posts) == 2, posts

# no third sender: a new one has to go through the two that ask telegram_on()
found = {f for f in os.listdir(ROOT + "/tracker") if f.endswith(".py")
         and "api.telegram.org" in open(f"{ROOT}/tracker/{f}", encoding="utf-8").read()}
assert found == {"eventlog.py", "tunnel.py"}, found
print("TELEGRAM OFF OK")
