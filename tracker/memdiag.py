"""What holds the tracker's memory (owner-only /api/memdiag): the size of each big in-memory structure, and object
counts by type. 9 Dec: after an OOM outage the tracker still grew ~100 MB a minute; this shows which part grows."""
import gc
import sys
import time
from collections import Counter


def _n(x):
    try:
        return len(x)
    except Exception:
        return None


def sizes() -> dict:
    from tracker import scene, ranks, web
    out = {}
    for mod, names in ((scene, ["_SIDX", "_LIVE", "_PREVGAME", "_SWITCH", "_CHSIG", "_GDAY", "_CATM", "_TPK", "_DBUF", "_FPEAK",
                                "_TREV", "_TREP", "_TSEEN", "_YCARD", "_CTD", "_FIRST"]),
                       (ranks, ["_R", "_RNG", "_TOPM", "_PD", "_LR", "_W50"]),
                       (web, ["_MEMO", "_TOPCH_USED", "_GATE"])):
        for nm in names:
            v = getattr(mod, nm, None)
            if v is None:
                continue
            e = {"len": _n(v)}
            if isinstance(v, dict):
                for k in ("rows", "v", "m", "rank", "days"):
                    if k in v and _n(v[k]) is not None:
                        e[k] = _n(v[k])
                if nm == "_SIDX" and v.get("blobs"):
                    e["blob_mb"] = round(sum(len(b["names"][0]) + len(b["titles"][0]) for b in v["blobs"].values()) / 1e6)
                if nm == "_MEMO":
                    try:
                        e["mb"] = round(sum(len(x[1]) if isinstance(x, tuple) and len(x) > 1 and isinstance(x[1], (bytes, str))
                                            else 0 for x in v.values()) / 1e6)
                    except Exception:
                        pass
            out[f"{mod.__name__.split('.')[-1]}.{nm}"] = e
    return out


_LAST = {}


def types(top: int = 25) -> dict:
    """Live objects by type (a full pass over the heap: a few seconds), and the change since the last call."""
    t0 = time.time()
    c = Counter(type(o).__name__ for o in gc.get_objects())
    prev = dict(_LAST)
    _LAST.clear()
    _LAST.update(c)
    grow = sorted(((k, v - prev.get(k, 0)) for k, v in c.items()), key=lambda x: -x[1])[:top] if prev else []
    return {"took_s": round(time.time() - t0, 1), "objects": sum(c.values()), "top": c.most_common(top),
            "grew_since_last": grow, "threads": __import__("threading").active_count()}
