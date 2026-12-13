"""Rebuild a SQLite database from the data repo (tracker/datarepo.py pushes it daily).

    git clone git@github.com:naveen-raj-kanagaraj/viewership-data.git
    python3 scripts/restore_datarepo.py viewership-data restored.db

Tables come from reference/schema.sql; reference/what-each-file-is.csv says which table each file name belongs to
(name.csv, name.csv.gz and their -2, -3 parts). Rows go in with INSERT OR REPLACE, so a row saved twice counts once;
readings files carry their original rowid. Summary files (day-summary, streams-ranked) are not tables and are skipped.
Standard library only."""
import csv
import gzip
import os
import re
import sqlite3
import sys

csv.field_size_limit(1 << 30)
PART = re.compile(r"-\d+$")


def restore(src: str, dst: str) -> dict:
    db = sqlite3.connect(dst)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    schema = open(os.path.join(src, "reference", "schema.sql")).read()
    table_of = {}
    with open(os.path.join(src, "reference", "what-each-file-is.csv"), newline="") as f:
        for row in csv.DictReader(f):
            if row.get("database table"):
                table_of[row["file name"]] = row["database table"]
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
        paths += [os.path.join(base, n) for n in names if n.endswith((".csv.gz", ".csv"))]
    for p in sorted(paths):
        b = os.path.basename(p)
        stem = b[:-7] if b.endswith(".csv.gz") else b[:-4]
        t = table_of.get(stem) or table_of.get(PART.sub("", stem))
        if not t:
            continue
        opener = gzip.open if b.endswith(".gz") else open
        with opener(p, "rt", encoding="utf-8", newline="") as f:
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
