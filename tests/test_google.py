"""Google listing: only the main pages open, everything else closed; icon, sitemap and canonical in place."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web
c = web.app.test_client()
t = c.get("/robots.txt").get_data(as_text=True)
g, rest = t.split("User-agent: *", 1)
assert "Allow: /$" in g and "Allow: /india$" in g and "Disallow: /\n" in g and "Disallow: /" in rest
assert not any(x in g for x in ("/api", "/admin", "/events", "/ch/"))
from tracker import plaintext
assert all(f"/e/{k}/" in {f"/e/{x}/" for x in plaintext.EVENTS} for k in __import__("re").findall(r"Allow: /e/([^/]+)/\$", g))
assert c.get("/sitemap.xml").get_data(as_text=True).count("<loc>") == len(web._listed())
for u, m in (("/favicon.ico", "image/x-icon"), ("/icon.png", "image/png"), ("/og.png", "image/png")):
    r = c.get(u); assert r.status_code == 200 and r.mimetype == m, u
import re, html
for u in web.LISTED + ["/global"]:
    r = c.get(u); h = r.get_data(as_text=True); h = h[:h.find("</head>")]; k = "/" if u == "/global" else u
    one = lambda rx: (lambda m: (html.unescape(m[0]) if len(m) == 1 else m))(re.findall(rx, h))
    T, D = web.META[k]
    assert r.status_code == 200 and 'rel="icon"' in h and "noindex" not in h, u
    assert one("<title>([^<]*)</title>") == T and one('property="og:title" content="([^"]*)"') == T, u
    assert one('name="description" content="([^"]*)"') == D and one('property="og:description" content="([^"]*)"') == D, u
    assert one('rel="canonical" href="([^"]*)"') == web.SITE + k and one('property="og:image" content="([^"]*)"') == web.SITE + "/og.png", u
assert c.get("/google7e45e5642a19373a.html").get_data(as_text=True).strip() == "google-site-verification: google7e45e5642a19373a.html"
print("GOOGLE OK")
