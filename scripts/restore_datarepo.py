"""Rebuild a SQLite database from the data repo (tracker/datarepo.py pushes it daily).

    git clone git@github.com:naveen-raj-kanagaraj/viewership-data.git
    python3 scripts/restore_datarepo.py viewership-data restored.db

Tables come from state/schema.sql; every .csv.gz is loaded into its table (INSERT OR REPLACE, so a row exported twice
counts once). Readings files carry their original rowid. Standard library only."""
import csv
import gzip
import os
import re
import sqlite3
import sys

csv.field_size_limit(1 << 30)
NAME = re.compile(r"^(?P<t>[a-z0-9_]+?)(-[rt]\d+)?(\.part\d+)?\.csv\.gz$")


def restore(src: str, dst: str) -> dict:
    db = sqlite3.connect(dst)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    schema = open(os.path.join(src, "state", "schema.sql")).read()
    for stmt in schema.split(";\n"):
        stmt = stmt.strip().rstrip(";")
        if stmt:
            try:
                db.execute(stmt.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1)
                           .replace("CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ", 1)
                           .replace("CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ", 1))
            except sqlite3.Error as e:
                print(f"schema: {e}: {stmt[:80]}")
    counts = {}
    paths = []
    for base, _, names in os.walk(src):
        if "/.git" in base or base.endswith(".git"):
            continue
        paths += [os.path.join(base, n) for n in names if n.endswith(".csv.gz")]
    for p in sorted(paths):
        m = NAME.match(os.path.basename(p))
        if not m:
            continue
        t = m.group("t")
        with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
            r = csv.reader(f)
            head = next(r, None)
            if not head:
                continue
            q = f"INSERT OR REPLACE INTO {t} ({', '.join(head)}) VALUES ({', '.join('?' * len(head))})"
            n = 0
            batch = []
            for row in r:
                batch.append([None if v == "" else v for v in row])
                if len(batch) >= 50000:
                    db.executemany(q, batch)
                    n += len(batch)
                    batch = []
            if batch:
                db.executemany(q, batch)
                n += len(batch)
        counts[t] = counts.get(t, 0) + n
    db.commit()
    db.close()
    return counts


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    for t, n in sorted(restore(sys.argv[1], sys.argv[2]).items()):
        print(f"{t}: {n:,} rows")
