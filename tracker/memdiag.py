"""What holds the tracker's memory (owner-only /api/memdiag): the size of each big in-memory structure, and object
counts by type. 9 Dec: after an OOM outage the tracker still grew ~100 MB a minute; this shows which part grows."""
import gc
import itertools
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


def _deep(x, budget: list, seen: set) -> int:
    """Bytes held by x and what is in it (plain containers only), at most budget[0] objects."""
    if budget[0] <= 0 or id(x) in seen:
        return 0
    seen.add(id(x))
    budget[0] -= 1
    n = sys.getsizeof(x, 0)
    try:
        if isinstance(x, dict):
            for k, v in list(x.items()):
                n += _deep(k, budget, seen) + _deep(v, budget, seen)
        elif isinstance(x, (list, tuple, set, frozenset)) or type(x).__name__ == "deque":
            for v in list(x):
                n += _deep(v, budget, seen)
    except Exception:
        pass
    return n


def _est_mb(x, samples: int = 12) -> float:
    """Rough MB of a container: a few items measured whole, times how many there are."""
    n = _n(x) or 0
    if not n:
        return 0.0
    try:
        step = max(1, n // samples)
        if isinstance(x, dict):
            it = itertools.islice(x.items(), 0, None, step)
        else:
            it = itertools.islice(x, 0, None, step)
        got = [_deep(v, [20000], set()) for v in itertools.islice(it, samples)]
    except Exception:                          # changed while being read
        return 0.0
    return (sys.getsizeof(x, 0) + sum(got) / max(1, len(got)) * n) / 1e6


def estimate(top: int = 20) -> list:
    """[name, items, about MB] of the tracker's biggest module-level containers, and of what sits one level inside the
    small ones ({"rows": ...}). Objects in two containers count twice; an item over 20,000 objects counts as less."""
    out = []
    for mn, m in list(sys.modules.items()):
        if not mn.startswith("tracker."):
            continue
        for k, v in list(vars(m).items()):
            if not (isinstance(v, (dict, list, set)) or type(v).__name__ == "deque") or k.startswith("__"):
                continue
            inner = list(v.items()) if isinstance(v, dict) and 0 < len(v) < 60 else None
            if inner:
                for kk, vv in inner:
                    big_ = [vv] if not isinstance(vv, tuple) else list(vv)[:6]
                    mb = sum(_est_mb(z) for z in big_ if isinstance(z, (dict, list, set, frozenset, tuple)))
                    out.append((f"{mn[8:]}.{k}[{str(kk)[:30]}]", sum(_n(z) or 0 for z in big_ if not isinstance(z, str)), round(mb, 1)))
            else:
                out.append((f"{mn[8:]}.{k}", _n(v), round(_est_mb(v), 1)))
    out.sort(key=lambda x: -x[2])
    return out[:top]


def meter() -> dict:
    """Is it live objects or freed memory the process still holds? blocks = objects Python has now; malloc_used /
    malloc_free = what the C library has given out / keeps for later."""
    out = {"at": int(time.time()), "blocks_m": round(sys.getallocatedblocks() / 1e6, 1)}
    try:
        import ctypes

        class MI(ctypes.Structure):
            _fields_ = [(f, ctypes.c_size_t) for f in ("arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks", "fsmblks",
                                                       "uordblks", "fordblks", "keepcost")]
        fn = ctypes.CDLL("libc.so.6").mallinfo2
        fn.restype = MI
        i = fn()
        out.update(malloc_used=i.uordblks // 10**6, malloc_free=i.fordblks // 10**6, mmapped=i.hblkhd // 10**6)
    except Exception:
        pass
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


def big(minlen: int = 20000) -> list:
    """Every module-level container (and one level inside dicts) with minlen+ items: where the memory sits."""
    out = []
    for mn, m in list(sys.modules.items()):
        if not (mn.startswith("tracker") or mn in ("__main__",)):
            continue
        for k, v in list(vars(m).items()):
            if isinstance(v, (dict, list, set, tuple)):
                n = _n(v)
                if n and n >= minlen:
                    out.append((f"{mn}.{k}", type(v).__name__, n))
                if isinstance(v, dict) and n and n < 5000:
                    for kk, vv in list(v.items())[:200]:
                        if isinstance(vv, (dict, list, set, tuple)):
                            n2 = _n(vv)
                            if n2 and n2 >= minlen:
                                out.append((f"{mn}.{k}[{str(kk)[:40]}]", type(vv).__name__, n2))
                            if isinstance(vv, tuple):
                                for i, x in enumerate(vv[:4]):
                                    n3 = _n(x) if isinstance(x, (dict, list, set)) else None
                                    if n3 and n3 >= minlen:
                                        out.append((f"{mn}.{k}[{str(kk)[:40]}][{i}]", type(x).__name__, n3))
    out.sort(key=lambda x: -x[2])
    return out[:60]


def row_owners(sample: int = 5) -> list:
    """Who holds sqlite3.Row objects: the containers referring to a few of them."""
    import sqlite3
    rows = [o for o in gc.get_objects() if type(o) is sqlite3.Row][:sample * 50:50]
    out = []
    for r in rows[:sample]:
        for ref in gc.get_referrers(r):
            if ref is rows or isinstance(ref, type(sys._getframe())):
                continue
            out.append({"type": type(ref).__name__, "len": _n(ref)})
            for ref2 in gc.get_referrers(ref)[:4]:
                if isinstance(ref2, dict) and "__name__" in ref2:
                    nm = [k for k, v in ref2.items() if v is ref]
                    out.append({"module": ref2.get("__name__"), "names": nm})
                elif type(ref2).__name__ == "frame":
                    out.append({"frame": f"{ref2.f_code.co_filename.split('/')[-1]}:{ref2.f_lineno} {ref2.f_code.co_name}"})
                else:
                    out.append({"held_by": type(ref2).__name__, "len": _n(ref2)})
    return out[:40]


def stacks(minlen: int = 50000) -> dict:
    """What every thread is doing (the tracker's own frames only, grouped), and any local list / dict / iterator of
    minlen+ items a running function holds: 9 Dec a list of 591,625 sqlite Rows was being looped over somewhere."""
    groups, held = Counter(), []
    for tid, f in sys._current_frames().items():
        sig = []
        while f is not None:
            fn = f.f_code.co_filename
            if "/tracker/" in fn:
                where = f"{fn.rsplit('/', 1)[-1]}:{f.f_lineno} {f.f_code.co_name}"
                sig.append(where)
                try:
                    for k, v in list(f.f_locals.items()):
                        n = len(v) if isinstance(v, (list, dict, set, tuple)) else (v.__length_hint__() if type(v).__name__.endswith("iterator") and hasattr(v, "__length_hint__") else 0)
                        if n >= minlen:
                            held.append({"at": where, "local": k, "type": type(v).__name__, "len": n})
                except Exception:
                    pass
            f = f.f_back
        groups[" < ".join(sig[:4]) or "(not tracker code)"] += 1
    return {"threads": sum(groups.values()), "groups": groups.most_common(40), "held": held}
