import sqlite3
import unittest
from pathlib import Path

from import_osm import save


class ReplaceSamplesTests(unittest.TestCase):
    def test_keeps_sourced_seed_facilities_and_replaces_sample_rows(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            schema = Path(__file__).parents[1] / "schema.sql"
            conn.executescript(schema.read_text(encoding="utf-8"))
            conn.executemany(
                """INSERT INTO facilities (ref,type,name,lat,lng,source,verified)
                   VALUES (?,?,?,?,?,?,0)""",
                [
                    ("seed:sample", "fire_station", "Sample station", 13.9, 121.1, "SAMPLE (placeholder)"),
                    ("seed:researched", "police_station", "Researched station", 13.9, 121.1, "Agilerto workbook F048"),
                ],
            )

            save(conn, [{
                "ref": "osm:node/1", "type": "hospital", "name": "OSM hospital",
                "lat": 13.9, "lng": 121.1, "address": None, "phone": None,
                "capacity": None, "source": "OpenStreetMap (ODbL)",
            }], replace_samples=True)

            refs = {row["ref"] for row in conn.execute("SELECT ref FROM facilities")}
            self.assertEqual(refs, {"seed:researched", "osm:node/1"})
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
