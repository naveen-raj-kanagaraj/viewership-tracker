"""Logos for share cards come from this site (/imgp), known image hosts only (owner, 29 Nov: share cards had no logos).
Run: python3 tests/test_imgp.py"""
import io, os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/i.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web, platforms
calls = []


class Raw(io.BytesIO):
    def read(self, n=-1, decode_content=False):          # urllib3's response.read
        return super().read(n)


class R:
    def __init__(self, body, ct, code=200):
        self.status_code, self.headers, self.raw = code, {"Content-Type": ct}, Raw(body)

    def close(self):
        pass


def get(u, **k):
    calls.append((u, k.get("allow_redirects")))
    return R(b"\x89PNG..." if "png" in u else b"<svg/>", "image/png" if "png" in u else "image/svg+xml")


platforms._http.get = get
c = web.app.test_client()
r = c.get("/imgp?u=" + "https://static-cdn.jtvnw.net/ttv-boxart/1-144x192.png")
assert r.status_code == 200 and r.data.startswith(b"\x89PNG") and r.headers["Content-Type"] == "image/png", r.status_code
assert "max-age" in r.headers["Cache-Control"] and calls[-1][1] is False          # no redirects followed
assert c.get("/imgp?u=https://yt3.ggpht.com/abc.png").status_code == 200
for bad in ("http://static-cdn.jtvnw.net/x.png", "https://evil.com/x.png", "https://static-cdn.jtvnw.net.evil.com/x.png",
            "https://169.254.169.254/latest", "https://static-cdn.jtvnw.net:8080/x.png", "file:///etc/passwd", ""):
    assert c.get("/imgp?u=" + bad).status_code == 404, bad
assert c.get("/imgp?u=https://yt3.ggpht.com/logo.svg").status_code == 404           # images only, never SVG
n = len(calls)
c.get("/imgp?u=https://static-cdn.jtvnw.net/ttv-boxart/1-144x192.png")
assert len(calls) == n                                                              # kept in memory
print("IMGP OK")
