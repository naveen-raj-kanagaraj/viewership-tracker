"""YouTube froze Techno Gamerz's view counter 7-11 Dec 2026 and added +62.5M on the 12th: the day's gain is the jump
spread over the frozen days, not 62.5M in one day."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tracker.ytextra import frozen_start

V = [10, 17139569484, 17139569484, 17139569484, 17139569484, 17139569484, 17202027185]
L = [("yt:x", f"2026-12-{6 + i:02d}", 54200000, v) for i, v in enumerate(V)]
a = frozen_start(L, 1, 3)
assert a[1] == "2026-12-07", a
gain = (L[-1][3] - a[3]) / 5
assert 12_400_000 < gain < 12_600_000, gain
# normal channel: the last two snapshots
N = [("yt:y", "2026-12-10", 1, 100), ("yt:y", "2026-12-11", 1, 150), ("yt:y", "2026-12-12", 1, 210)]
assert frozen_start(N, 1, 3)[1] == "2026-12-11"
# no change at all: stays the last pair (gain 0)
Z = [("yt:z", "2026-12-10", 1, 5), ("yt:z", "2026-12-11", 1, 5), ("yt:z", "2026-12-12", 1, 5)]
assert frozen_start(Z, 1, 3)[1] == "2026-12-11"
print("ok frozen views")
