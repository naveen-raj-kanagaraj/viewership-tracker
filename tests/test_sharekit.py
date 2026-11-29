"""Share studio (owner, 29 Nov: "make similar visualizations for each card, from which i can choose which i want to
share"): /sk.js is served with a long cache only under its own version, every page with a share button loads it, and
the script parses. Run: python3 tests/test_sharekit.py"""
import os, shutil, subprocess, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web, sharekit, scenepage, catpage, chinapage, comparepage, rankpage, chpage, eventpage

c = web.app.test_client()
r = c.get("/sk.js?v=" + sharekit.VERSION)
assert r.status_code == 200 and r.mimetype == "text/javascript" and b"SK.open" in r.data
assert "immutable" in r.headers["Cache-Control"], r.headers["Cache-Control"]
assert "immutable" not in c.get("/sk.js?v=old").headers["Cache-Control"]
for name, h in [("dashboard", scenepage.build_html(region="global")), ("categories", catpage.build_html("in")),
                ("china", chinapage.build_html()), ("compare", comparepage.build_html("global")),
                ("rankings", rankpage.build_html("in")), ("channel", chpage.build_html("yt:UCx", "X", "global"))]:
    assert sharekit.TAG in h and "__SK__" not in h, name
js = sharekit.JS.decode()
for d in ("peak", "bars", "board", "curve", "tiles", "split", "badge", "versus"):
    assert f"D.{d} = {{name:" in js, d
if shutil.which("node"):
    subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(process.argv[1],'utf8'))", sharekit.PATH], check=True)
assert "D.report" not in js                      # owner, 29 Nov: the takeaways card added nothing
for name, h in [("channel", chpage.build_html("yt:UCx", "X", "global")), ("compare", comparepage.build_html("global"))]:
    assert "'report'" not in h and "of ${full(r.of)}" not in h, name
print("SHAREKIT OK")
