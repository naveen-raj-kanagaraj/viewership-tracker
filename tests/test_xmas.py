"""Christmas layer: in season only, off switch, never blocks clicks, reduced motion respected, not in embeds."""
import os, sys, time, calendar
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import xmas, polish
ist = lambda y, m, d: calendar.timegm((y, m, d, 12, 0, 0)) - 19800
assert xmas.in_season(ist(2026, 12, 25)) and xmas.in_season(ist(2026, 12, 20)) and xmas.in_season(ist(2027, 1, 1)) and xmas.in_season(ist(2027, 1, 2))
assert not xmas.in_season(ist(2026, 12, 19)) and not xmas.in_season(ist(2027, 1, 3)) and not xmas.in_season(ist(2026, 7, 1))
os.environ.pop("XMAS", None)
assert xmas.snippet(ist(2026, 12, 25)) and not xmas.snippet(ist(2026, 3, 3))
os.environ["XMAS"] = "0"; assert not xmas.snippet(ist(2026, 12, 25))
os.environ["XMAS"] = "1"; s = xmas.snippet(ist(2026, 3, 3)); assert s and "true" in s.split("if(!")[1][:12]
os.environ.pop("XMAS")
s = xmas.SNIPPET
assert "pointer-events:none" in s and "prefers-reduced-motion" in s and "window.top!==window.self" in s and "lge_xmas_off" in s and "xlights" in s
assert "lgexmas" in polish.head() or not xmas.in_season()
import calendar as _c
assert not xmas.in_season(_c.timegm((2027, 1, 2, 18, 30, 0)))          # 3 Jan 00:00 IST: off
assert xmas.in_season(_c.timegm((2027, 1, 2, 18, 29, 0)))              # 2 Jan 23:59 IST: on
assert "(m===0&&t<=2)" in s
print("XMAS OK")
