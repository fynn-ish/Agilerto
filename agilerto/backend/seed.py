"""Load the permanent (static) data into SQLite.
"""
import argparse
import csv
from pathlib import Path

from app.chunks import rebuild_static_chunks
from app.db import DB_PATH, connect, init_db

DATA = Path(__file__).parent / "data"


def read_csv(name: str):
    with open(DATA / name, newline="", encoding="utf-8-sig") as f:   # utf-8-sig: Excel adds a BOM
        yield from csv.DictReader(f)


def num(v, cast=float):
    return cast(v) if v not in (None, "") else None


def seed(conn):
    for r in read_csv("facilities.csv"):
        conn.execute(
            """INSERT INTO facilities (ref,type,name,lat,lng,address,phone,capacity,source,verified)
               VALUES (:ref,:type,:name,:lat,:lng,:address,:phone,:capacity,:source,:verified)
               ON CONFLICT(ref) DO UPDATE SET type=excluded.type, name=excluded.name,
                 lat=excluded.lat, lng=excluded.lng, address=excluded.address, phone=excluded.phone,
                 capacity=excluded.capacity, source=excluded.source, verified=excluded.verified,
                 updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')""",
            {**r, "lat": float(r["lat"]), "lng": float(r["lng"]),
             "capacity": num(r["capacity"], int), "phone": r["phone"] or None,
             "verified": int(r["verified"])},
        )
    for r in read_csv("emergency_numbers.csv"):
        conn.execute(
            """INSERT INTO emergency_numbers (ref,agency,number,area,notes,priority,source,verified)
               VALUES (:ref,:agency,:number,:area,:notes,:priority,:source,:verified)
               ON CONFLICT(ref) DO UPDATE SET agency=excluded.agency, number=excluded.number,
                 area=excluded.area, notes=excluded.notes, priority=excluded.priority,
                 source=excluded.source, verified=excluded.verified""",
            {**r, "priority": int(r["priority"]), "verified": int(r["verified"])},
        )
    for r in read_csv("safety_guides.csv"):
        conn.execute(
            """INSERT INTO safety_guides (ref,hazard,phase,title,body,source,verified)
               VALUES (:ref,:hazard,:phase,:title,:body,:source,:verified)
               ON CONFLICT(ref) DO UPDATE SET hazard=excluded.hazard, phase=excluded.phase,
                 title=excluded.title, body=excluded.body, source=excluded.source,
                 verified=excluded.verified""",
            {**r, "verified": int(r["verified"])},
        )

# Facilities imported from OpenStreetMap (ref 'osm:...') live only in the database. The CSV files do not manage them,
# so pruning never deletes them.
PRUNE_KEEP_PREFIX = {"facilities": "osm:%"}
TABLE_CSV = (("facilities", "facilities.csv"), ("emergency_numbers", "emergency_numbers.csv"),
             ("safety_guides", "safety_guides.csv"))


def prune(conn) -> dict:
    """Delete rows that are no longer in the CSV files, so removing a row from a CSV removes it from the app."""
    removed = {}
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS _keep_refs (ref TEXT PRIMARY KEY)")
    for table, csv_name in TABLE_CSV:
        conn.execute("DELETE FROM _keep_refs")
        refs = [r["ref"] for r in read_csv(csv_name)]
        if not refs:                    # an empty CSV is almost certainly a mistake: never wipe a table
            print(f"  skipped pruning {table}: {csv_name} has no rows")
            continue
        conn.executemany("INSERT OR IGNORE INTO _keep_refs (ref) VALUES (?)", [(r,) for r in refs])
        extra = ""
        if table in PRUNE_KEEP_PREFIX:
            extra = f" AND ref NOT LIKE '{PRUNE_KEEP_PREFIX[table]}'"
        cur = conn.execute(f"DELETE FROM {table} WHERE ref NOT IN (SELECT ref FROM _keep_refs){extra}")
        removed[table] = cur.rowcount
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete the database before seeding")
    ap.add_argument("--prune", action="store_true",
                    help="also delete rows that are no longer in the CSV files (OpenStreetMap rows are kept)")
    args = ap.parse_args()

    if args.reset and DB_PATH.exists():
        for suffix in ("", "-wal", "-shm"):
            Path(str(DB_PATH) + suffix).unlink(missing_ok=True)
        print(f"Deleted {DB_PATH}")

    init_db()
    conn = connect()
    try:
        with conn:                      # single transaction
            seed(conn)
            if args.prune:
                removed = prune(conn)
                print(f"  pruned (no longer in the CSVs): {removed}")
            counts = rebuild_static_chunks(conn)
        print(f"Seeded {DB_PATH}")
        for t in ("facilities", "emergency_numbers", "safety_guides", "chunks"):
            print(f"  {t:18} {conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]}")
        print(f"  chunks built: {counts}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
