"""Tests for agilerto.py (the launcher). Standard library only: no FastAPI, Ollama or internet needed.

Each test builds a scratch copy of the project, then runs the real launcher on it. A tiny stand-in server
(tests/fixtures/stub_server.py) replaces uvicorn so crash recovery and stopping can be tested for real.

Run from the backend folder:   python -m unittest tests.test_launcher -v
"""
import contextlib
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT))
import agilerto  # noqa: E402

STUB = Path(__file__).resolve().parent / "fixtures" / "stub_server.py"
GOOD_FAC = ("batangas:test-1,hospital,Test Hospital,13.9411,121.1631,Lipa City,043-000-0000,,Test source 2026-12-01,1\r\n")
HEADER = "ref,type,name,lat,lng,address,phone,capacity,source,verified\r\n"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_tree(dst: Path) -> None:
    shutil.copytree(PROJECT, dst, ignore=shutil.ignore_patterns(
        ".venv", "__pycache__", "node_modules", "release", "backups", "logs", ".agilerto", "libs", "data-edit", "wheels",
        "disaster.db*", "*.pmtiles", "dist", "agilerto.json", "eval_results.csv"))
    (dst / "frontend" / "dist").mkdir(parents=True, exist_ok=True)
    (dst / "frontend" / "dist" / "index.html").write_text("<html>test</html>")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tree = Path(self._tmp.name) / "install"
        make_tree(self.tree)
        self.port = free_port()
        self.crash, self.hang = Path(self._tmp.name) / "crash", Path(self._tmp.name) / "hang"
        self.env = {k: v for k, v in os.environ.items() if k not in ("DISASTER_DB", "TILES_DIR", "OLLAMA_URL")}
        self.env.update({
            "AGILERTO_SERVER_CMD": json.dumps([sys.executable, str(STUB)]),
            "STUB_CRASH_FILE": str(self.crash), "STUB_HANG_FILE": str(self.hang),
            "AGILERTO_HEALTH_GRACE": "1", "AGILERTO_HEALTH_EVERY": "1", "AGILERTO_HEALTH_TIMEOUT": "1",
            "AGILERTO_STOP_TIMEOUT": "10", "OLLAMA_URL": "http://127.0.0.1:9", "PYTHONUTF8": "1",
        })
        self.write_settings()

    def tearDown(self):
        self.run_cli("stop", tree=self.tree)
        self._tmp.cleanup()

    def write_settings(self, **extra):
        s = {"port": self.port, "host": "127.0.0.1", "backup_every_hours": 0, "backup_keep": 30}
        s.update(extra)
        (self.tree / "agilerto.json").write_text(json.dumps(s))

    def run_cli(self, *args, tree=None, ok=None, timeout=90):
        tree = tree or self.tree
        p = subprocess.run([sys.executable, str(tree / "agilerto.py"), *args], cwd=tree, env=self.env,
                           capture_output=True, text=True, timeout=timeout)
        if ok is True:
            self.assertEqual(p.returncode, 0, f"{args} failed:\n{p.stdout}\n{p.stderr}")
        elif ok is False:
            self.assertNotEqual(p.returncode, 0, f"{args} should have failed:\n{p.stdout}")
        return p

    def setup_tree(self):
        self.run_cli("setup", "--no-packages", ok=True)

    def db(self, tree=None):
        c = sqlite3.connect(str((tree or self.tree) / "backend" / "data" / "disaster.db"))
        c.row_factory = sqlite3.Row
        return c

    def one(self, sql, *params):
        c = self.db()
        try:
            return c.execute(sql, params).fetchone()[0]
        finally:
            c.close()

    def wait_health(self, timeout=15):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            h = agilerto.get_json(f"http://127.0.0.1:{self.port}/api/health", 1)
            if h:
                return h
            time.sleep(0.2)
        self.fail("server did not become healthy")


# ------------------------------------------------------------------ data checking
class ValidateData(Base):
    def check_dir(self, name, text, *extra, raw=None):
        d = Path(self._tmp.name) / "edit"
        d.mkdir(exist_ok=True)
        (d / name).write_bytes(raw if raw is not None else text.encode("utf-8"))
        return self.run_cli("validate-data", "--dir", str(d), *extra)

    def only(self, files=("facilities.csv",)):
        # validate-data checks all three files; copy the good ones so only the file under test can fail
        d = Path(self._tmp.name) / "edit"
        d.mkdir(exist_ok=True)
        for n in agilerto.CSV_NAMES:
            if n not in files:
                shutil.copy(self.tree / "backend" / "data" / n, d / n)

    def test_shipped_sample_data_has_no_errors(self):
        p = self.run_cli("validate-data")
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_names_the_exact_bad_lines(self):
        self.only()
        rows = (HEADER +
                GOOD_FAC +
                "batangas:swap,hospital,Swapped,121.1631,13.9411,x,,,Src,1\r\n" +          # line 3
                "batangas:type,clinic,Wrong type,13.9,121.1,x,,,Src,1\r\n" +                # line 4
                "batangas:blank,hospital,No coords,,,x,,,Src,0\r\n" +                        # line 5
                "batangas:nosrc,hospital,No source,13.9,121.1,x,,,,1\r\n" +                  # line 6
                GOOD_FAC +                                                                    # line 7: duplicate ref
                "batangas:comma,hospital,Comma,\"13,94\",121.1,x,,,Src,1\r\n" +             # line 8
                "batangas:far,hospital,Far away,35.0,139.0,x,,,Src,1\r\n" +                  # line 9
                "batangas:ver,hospital,Bad verified,13.9,121.1,x,,,Src,yes\r\n" +            # line 10
                "batangas:cap,hospital,Bad cap,13.9,121.2,x,,many,Src,1\r\n")                # line 11
        p = self.check_dir("facilities.csv", rows)
        out = p.stdout
        self.assertEqual(p.returncode, 1, out)
        for expect in ("line 3: lat and lng look swapped", "line 4: type 'clinic'", "line 5: lat is blank",
                       "line 6: source is empty", "line 7: ref 'batangas:test-1' is already used on line 2",
                       "line 8: lat '13,94' is not a number", "line 9: coordinates are outside the Philippines",
                       "line 10: verified must be 0 or 1", "line 11: capacity 'many'"):
            self.assertIn(expect, out)

    def test_warnings_do_not_fail(self):
        self.only()
        rows = (HEADER + GOOD_FAC +
                "batangas:cavite,hospital,In Cavite,14.2800,120.9000,x,,,Src,0\r\n" +      # outside Batangas box (warning)
                "batangas:near,hospital,Other name,13.94112,121.16311,x,,,Src,0\r\n")       # within 30 m of line 2
        p = self.check_dir("facilities.csv", rows)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("outside Batangas", p.stdout)
        self.assertIn("looks like a duplicate of line 2", p.stdout)

    def test_excel_bom_and_blank_rows_accepted_in_edit_folder(self):
        self.only()
        raw = b"\xef\xbb\xbf" + (HEADER + GOOD_FAC + ",,,,,,,,,\r\n,,,,,,,,,\r\n").encode()
        p = self.check_dir("facilities.csv", "", raw=raw)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("2 empty row(s) will be removed", p.stdout)

    def test_blank_rows_are_errors_in_live_data_because_seed_cannot_load_them(self):
        f = self.tree / "backend" / "data" / "facilities.csv"
        f.write_bytes(f.read_bytes() + b",,,,,,,,,\r\n")
        p = self.run_cli("validate-data")
        self.assertEqual(p.returncode, 1)
        self.assertIn("empty row", p.stdout)

    def test_not_utf8_and_semicolon_files_explain_the_fix(self):
        self.only()
        p = self.check_dir("facilities.csv", "", raw=(HEADER + "batangas:x,hospital,Caf\xe9,13.9,121.1,x,,,S,0\r\n").encode("latin-1"))
        self.assertEqual(p.returncode, 1)
        self.assertIn("not saved as UTF-8", p.stdout)
        self.assertIn("CSV UTF-8", p.stdout)
        p = self.check_dir("facilities.csv", HEADER.replace(",", ";") + GOOD_FAC.replace(",", ";"))
        self.assertIn("separated by semicolons", p.stdout)

    def test_hotline_and_guide_rules_and_require_verified(self):
        self.only(("emergency_numbers.csv",))
        rows = ("ref,agency,number,area,notes,priority,source,verified\r\n"
                "a:1,Good,911,National,,1,Src,1\r\n"
                "a:2,No number,,National,,2,Src,0\r\n"
                "a:3,Bad priority,143,National,,x,Src,0\r\n")
        p = self.check_dir("emergency_numbers.csv", rows)
        self.assertIn("line 3: number is blank", p.stdout)
        self.assertIn("line 4: priority 'x'", p.stdout)
        self.only(("safety_guides.csv",))
        p = self.check_dir("safety_guides.csv", "ref,hazard,phase,title,body,source,verified\r\ng:1,earthquake,sometime,T,B,S,0\r\n")
        self.assertIn("phase 'sometime'", p.stdout)
        self.only()
        p = self.check_dir("facilities.csv", HEADER + GOOD_FAC + GOOD_FAC.replace("test-1", "test-2").replace(",1\r", ",0\r"), "--require-verified")
        self.assertEqual(p.returncode, 1)
        self.assertIn("not verified", p.stdout)

    def test_to_fill_sheets_are_rejected_until_filled(self):
        self.only()
        rows = HEADER + "evac:x,evacuation_center,(FILL: first center),,,Lipa,,,,0\r\n"
        p = self.check_dir("facilities.csv", rows)
        self.assertEqual(p.returncode, 1)
        self.assertIn("lat is blank", p.stdout)


# ------------------------------------------------------------------ setup, backup, restore
class SetupBackupRestore(Base):
    def test_setup_creates_database_and_keeps_it_next_time(self):
        p = self.run_cli("setup", "--no-packages", ok=True)
        self.assertIn("created and loaded", p.stdout)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), 15)
        c = self.db()
        c.execute("UPDATE facilities SET name='Edited by hand' WHERE ref=(SELECT ref FROM facilities LIMIT 1)")
        c.commit()
        c.close()
        p = self.run_cli("setup", "--no-packages", ok=True)
        self.assertIn("kept as it is", p.stdout)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities WHERE name='Edited by hand'"), 1)

    def test_backups_never_overwrite_and_sort_in_time_order(self):
        self.setup_tree()
        agilerto.set_root(self.tree)
        self.addCleanup(agilerto.set_root, PROJECT)
        with mock.patch.dict(os.environ):
            os.environ.pop("DISASTER_DB", None)
            made = [agilerto.do_backup() for _ in range(6)]       # far faster than one per second
        self.assertEqual(len({p.name for p in made}), 6, "two backups got the same name")
        self.assertEqual([p.name for p in made], sorted(p.name for p in made), "names do not sort in time order")
        self.assertEqual(agilerto.list_backups(), made)
        for p in made:
            with tempfile.TemporaryDirectory() as t:
                agilerto.verify_backup(p, Path(t))

    def test_backup_leaves_out_chat_questions_and_works_while_writing(self):
        self.setup_tree()
        c = self.db()
        c.execute("INSERT INTO chat_log (created_at, outcome, question) VALUES ('2026-12-01T00:00:00Z','no_sources','where is my sister')")
        c.commit()
        stop = {"v": False}

        import threading

        def writer():
            w = sqlite3.connect(str(self.tree / "backend/data/disaster.db"), timeout=30)
            i = 0
            while not stop["v"]:
                w.execute("INSERT INTO chat_log (created_at, outcome) VALUES ('2026-12-01T00:00:01Z','x')")
                w.commit()
                i += 1
            w.close()

        t = threading.Thread(target=writer)
        t.start()
        try:
            p = self.run_cli("backup", ok=True)
        finally:
            stop["v"] = True
            t.join()
        self.assertIn("chat questions are not included", p.stdout)
        z = next((self.tree / "backups").glob("agilerto-backup-*.zip"))
        with tempfile.TemporaryDirectory() as tmp:
            agilerto.set_root(self.tree)
            self.addCleanup(agilerto.set_root, PROJECT)
            agilerto.verify_backup(z, Path(tmp))
            b = sqlite3.connect(str(Path(tmp) / "disaster.db"))
            self.assertEqual(b.execute("SELECT COUNT(*) FROM chat_log WHERE question IS NOT NULL").fetchone()[0], 0)
            self.assertGreaterEqual(b.execute("SELECT COUNT(*) FROM chat_log").fetchone()[0], 1)
            self.assertEqual(b.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            b.close()
        self.assertEqual(self.one("SELECT COUNT(*) FROM chat_log WHERE question='where is my sister'"), 1, "live data must keep it")

    def test_backup_to_usb_folder(self):
        self.setup_tree()
        usb = Path(self._tmp.name) / "usb"
        usb.mkdir()
        self.run_cli("backup", "--to", str(usb), ok=True)
        self.assertEqual(len(list(usb.glob("agilerto-backup-*.zip"))), 1)
        p = self.run_cli("backup", "--to", str(usb / "missing"), ok=False)
        self.assertIn("USB stick", p.stderr)
        self.assertEqual(len(list((self.tree / "backups").glob("agilerto-backup-*.zip"))), 2, "local backup is kept even if the copy fails")

    def test_restore_roundtrip_keeps_old_data_and_rejects_bad_backups(self):
        self.setup_tree()
        self.run_cli("backup", ok=True)
        c = self.db()
        c.execute("DELETE FROM facilities")
        c.commit()
        c.close()
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), 0)

        # a damaged backup is refused and changes nothing
        good = next((self.tree / "backups").glob("agilerto-backup-*.zip"))
        bad = self.tree / "backups" / "agilerto-backup-29990101-000000-01.zip"
        bad.write_bytes(b"this is not a zip file")
        p = self.run_cli("restore", bad.name, "--yes", ok=False)
        self.assertIn("not a valid backup", p.stderr)
        # a backup whose database was changed after the checksums were made is refused
        tampered = self.tree / "backups" / "agilerto-backup-29990101-000000-02.zip"
        with zipfile.ZipFile(good) as zin, zipfile.ZipFile(tampered, "w") as zout:
            for n in zin.namelist():
                data = zin.read(n)
                zout.writestr(n, data + b"x" if n == "disaster.db" else data)
        p = self.run_cli("restore", tampered.name, "--yes", ok=False)
        self.assertIn("does not match its checksum", p.stderr)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), 0, "a rejected restore must not change data")
        bad.unlink()
        tampered.unlink()

        # refuses while the server is running (the supervisor lock is held)
        agilerto.set_root(self.tree)
        self.addCleanup(agilerto.set_root, PROJECT)
        lock = agilerto.SupervisorLock()
        self.assertTrue(lock.acquire())
        try:
            p = self.run_cli("restore", "latest", "--yes", ok=False)
            self.assertIn("Stop it first", p.stderr)
        finally:
            lock.release()

        before = len(list((self.tree / "backups").glob("agilerto-backup-*.zip")))
        p = self.run_cli("restore", "latest", "--yes", ok=True)
        self.assertIn("your current data was saved first", p.stdout)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), 15)
        self.assertEqual(len(list((self.tree / "backups").glob("agilerto-backup-*.zip"))), before + 1)
        self.assertEqual(self.one("PRAGMA integrity_check"), "ok")


# ------------------------------------------------------------------ editing data
class UpdateData(Base):
    def edit_facilities(self, fn):
        f = self.tree / "data-edit" / "facilities.csv"
        text = f.read_bytes().decode("utf-8-sig")
        f.write_bytes(b"\xef\xbb\xbf" + fn(text).encode("utf-8"))       # saved by Excel: BOM included

    def test_preview_then_apply_with_backup_and_prune(self):
        self.setup_tree()
        c = self.db()
        c.execute("INSERT INTO facilities (ref,type,name,lat,lng,source,verified) VALUES ('osm:node/1','hospital','From OSM',14.0,121.0,'OSM',0)")
        c.commit()
        c.close()
        self.run_cli("update-data", "--init", ok=True)
        first_ref = self.one("SELECT ref FROM facilities WHERE ref LIKE 'seed:%' ORDER BY id LIMIT 1")
        second_ref = self.one("SELECT ref FROM facilities WHERE ref LIKE 'seed:%' ORDER BY id LIMIT 1 OFFSET 1")

        def edit(text):
            lines = text.splitlines()
            out = [l for l in lines if not l.startswith(first_ref + ",")]                         # remove one row
            out = [l.replace("SAMPLE", "Renamed", 1) if l.startswith(second_ref + ",") else l for l in out]   # change one
            out.append("batangas:new-1,evacuation_center,New Gym,13.8,121.0,Batangas City,,500,City hall list 2026-12-01,1")
            return "\r\n".join(out) + "\r\n,,,,,,,,,\r\n"                                          # + Excel's blank row
        self.edit_facilities(edit)

        p = self.run_cli("update-data", ok=True)                    # preview only
        self.assertIn("1 added, 1 changed, 1 removed", p.stdout)
        self.assertIn("only a preview", p.stdout)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities WHERE ref=?", first_ref), 1, "preview must not change anything")
        self.assertFalse(list((self.tree / "backups").glob("*.zip")))

        p = self.run_cli("update-data", "--apply", ok=True)
        self.assertIn("Making a backup first", p.stdout)
        self.assertEqual(len(list((self.tree / "backups").glob("agilerto-backup-*.zip"))), 1)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities WHERE ref=?", first_ref), 0, "removed row must be deleted")
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities WHERE ref='batangas:new-1'"), 1)
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities WHERE ref='osm:node/1'"), 1, "OSM-imported rows are kept")
        self.assertEqual(self.one("SELECT COUNT(*) FROM chunks WHERE ref_id='batangas:new-1'"), 1, "search data was rebuilt")
        live = (self.tree / "backend/data/facilities.csv").read_bytes()
        self.assertFalse(live.startswith(b"\xef\xbb\xbf"), "BOM must not be copied into the live file")
        self.assertNotIn(b",,,,,,,,,", live, "blank rows must not be copied")
        p = self.run_cli("validate-data")
        self.assertEqual(p.returncode, 0, p.stdout)
        p = self.run_cli("update-data", ok=True)
        self.assertIn("Nothing to change", p.stdout)

    def test_bad_edit_changes_nothing(self):
        self.setup_tree()
        self.run_cli("update-data", "--init", ok=True)
        self.edit_facilities(lambda t: t + "batangas:bad,hospital,Bad,121.1,13.9,x,,,Src,1\r\n")
        live_before = (self.tree / "backend/data/facilities.csv").read_bytes()
        p = self.run_cli("update-data", "--apply", ok=False)
        self.assertIn("look swapped", p.stdout)
        self.assertIn("Nothing was changed", p.stdout)
        self.assertEqual((self.tree / "backend/data/facilities.csv").read_bytes(), live_before)
        self.assertFalse(list((self.tree / "backups").glob("*.zip")))
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), 15)

    def test_init_does_not_overwrite_edits_without_force(self):
        self.setup_tree()
        self.run_cli("update-data", "--init", ok=True)
        (self.tree / "data-edit" / "facilities.csv").write_text("mine")
        self.run_cli("update-data", "--init", ok=False)
        self.assertEqual((self.tree / "data-edit" / "facilities.csv").read_text(), "mine")


# ------------------------------------------------------------------ running, crashing, stopping
class Supervisor(Base):
    def start_bg(self):
        p = self.run_cli("start", "--background", ok=True, timeout=60)
        self.wait_health()
        return p

    def run_info(self):
        return json.loads((self.tree / ".agilerto" / "run.json").read_text())

    def test_start_restart_after_crash_and_clean_stop(self):
        self.setup_tree()
        self.start_bg()
        info = self.run_info()
        first_child = info["child_pid"]
        self.assertTrue(agilerto.pid_alive(first_child))

        # a second start does not launch a second server
        p = self.run_cli("start", "--background", ok=True)
        self.assertIn("already running", p.stdout)
        self.assertEqual(self.run_info()["supervisor_pid"], info["supervisor_pid"])

        # crash: the supervisor brings it back by itself
        self.crash.write_text("x")
        end = time.monotonic() + 20
        while time.monotonic() < end and self.run_info().get("child_pid") == first_child:
            time.sleep(0.2)
        self.assertNotEqual(self.run_info()["child_pid"], first_child, "server was not restarted")
        self.wait_health()
        log = (self.tree / "logs" / "agilerto.log").read_text()
        self.assertIn("restarting in", log)
        self.assertTrue((self.tree / "logs" / "server.log").exists())

        # clean stop, then an immediate start must work (the old 'port in use right after stop' problem)
        t0 = time.monotonic()
        self.run_cli("stop", ok=True)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertFalse(agilerto.port_listening(self.port), "port still busy after stop")
        self.assertFalse(agilerto.pid_alive(info["supervisor_pid"]))
        self.assertFalse((self.tree / ".agilerto" / "run.json").exists())
        self.start_bg()
        self.run_cli("stop", ok=True)
        p = self.run_cli("stop", ok=True)
        self.assertIn("not running", p.stdout)

    def test_hung_server_is_restarted(self):
        self.setup_tree()
        self.start_bg()
        first = self.run_info()["child_pid"]
        self.hang.write_text("x")
        end = time.monotonic() + 30
        while time.monotonic() < end and self.run_info().get("child_pid") == first:
            time.sleep(0.3)
        self.hang.unlink()
        self.assertNotEqual(self.run_info()["child_pid"], first, "hung server was not restarted")
        self.assertIn("stopped answering", (self.tree / "logs" / "agilerto.log").read_text())
        self.wait_health()

    def test_start_after_power_cut_leaves_no_stale_lock(self):
        self.setup_tree()
        self.start_bg()
        info = self.run_info()
        os.kill(info["supervisor_pid"], signal.SIGKILL)          # no cleanup runs, like losing power
        os.kill(info["child_pid"], signal.SIGKILL)
        end = time.monotonic() + 10
        while time.monotonic() < end and (agilerto.pid_alive(info["supervisor_pid"]) or agilerto.port_listening(self.port)):
            time.sleep(0.2)
        self.assertTrue((self.tree / ".agilerto" / "run.json").exists(), "run.json is left behind, as after a power cut")
        p = self.run_cli("stop", ok=True)
        self.assertIn("not running", p.stdout)
        self.start_bg()
        self.assertNotEqual(self.run_info()["supervisor_pid"], info["supervisor_pid"])

    def test_port_in_use_by_another_program_is_explained(self):
        self.setup_tree()
        with socket.socket() as s:
            s.bind(("127.0.0.1", self.port))
            s.listen()
            p = self.run_cli("start", "--background", ok=False)
        self.assertIn("already used by another program", p.stderr)
        self.assertIn("--port", p.stderr)

    def test_start_without_setup_says_what_to_do(self):
        env = dict(self.env)
        env.pop("AGILERTO_SERVER_CMD")
        p = subprocess.run([sys.executable, str(self.tree / "agilerto.py"), "start"], cwd=self.tree, env=env,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("setup", p.stderr)

    def test_daily_backup_runs_while_serving(self):
        self.setup_tree()
        self.write_settings(backup_every_hours=24)
        self.start_bg()
        end = time.monotonic() + 60
        while time.monotonic() < end and not list((self.tree / "backups").glob("agilerto-backup-*.zip")):
            time.sleep(0.5)
        self.assertEqual(len(list((self.tree / "backups").glob("agilerto-backup-*.zip"))), 1)
        time.sleep(12)
        self.assertEqual(len(list((self.tree / "backups").glob("agilerto-backup-*.zip"))), 1, "must not repeat within 24 h")
        self.assertIn("automatic backup saved", (self.tree / "logs" / "agilerto.log").read_text())


# ------------------------------------------------------------------ health check
class HealthCheck(Base):
    def test_check_reports_each_area(self):
        self.setup_tree()
        p = self.run_cli("check")
        for area in ("Python", "Web page", "Data files", "Database", "Offline map", "Local AI", "Server", "Backups", "Disk space", "Clock"):
            self.assertIn(area, p.stdout)
        self.assertRegex(p.stdout, r"\[ OK \] Database")
        self.assertRegex(p.stdout, r"\[WARN\] Offline map")        # no tiles in the scratch tree
        self.assertRegex(p.stdout, r"\[WARN\] Local AI")           # nothing listens on the Ollama port
        self.assertRegex(p.stdout, r"\[WARN\] Data files .*not verified")

    def test_check_flags_a_clock_that_went_backwards(self):
        self.setup_tree()
        c = self.db()
        c.execute("INSERT INTO chat_log (created_at, outcome) VALUES ('2999-01-01T00:00:00Z','x')")
        c.commit()
        c.close()
        p = self.run_cli("check")
        self.assertEqual(p.returncode, 1)
        self.assertRegex(p.stdout, r"\[FAIL\] Clock .*behind saved data")

    def test_check_flags_bad_data_database_and_missing_map_file(self):
        self.setup_tree()
        f = self.tree / "backend/data/facilities.csv"
        f.write_bytes(f.read_bytes() + b"batangas:swap,hospital,Swapped,121.1,13.9,x,,,Src,1\r\n")
        tiles = self.tree / "backend/data/tiles"
        tiles.mkdir(parents=True, exist_ok=True)
        (tiles / "broken.pmtiles").write_bytes(b"not a map")
        p = self.run_cli("check")
        self.assertEqual(p.returncode, 1)
        self.assertRegex(p.stdout, r"\[FAIL\] Data files .*line \d+")
        self.assertRegex(p.stdout, r"\[FAIL\] Offline map .*not a valid PMTiles")


# ------------------------------------------------------------------ package and update
class PackageAndUpdate(Base):
    def build_release(self, mutate=None):
        dev = Path(self._tmp.name) / "dev"
        make_tree(dev)
        if mutate:
            mutate(dev)
        out = Path(self._tmp.name) / "release"
        self.run_cli("package", "--out", str(out), tree=dev, ok=True)
        return next(out.glob("agilerto-*.zip"))

    def test_package_contents_and_checksums(self):
        z = self.build_release()
        with zipfile.ZipFile(z) as zf:
            names = zf.namelist()
        top = names[0].split("/")[0]
        for must in ("agilerto.py", "setup.bat", "start.bat", "VERSION", "MANIFEST.sha256", "frontend/dist/index.html",
                     "backend/app/main.py", "backend/seed.py", "backend/data/facilities.csv", "backend/requirements.lock.txt"):
            self.assertIn(f"{top}/{must}", names)
        for never in (".venv", "__pycache__", "disaster.db", ".pmtiles", "backups/", "logs/"):
            self.assertFalse([n for n in names if never in n], never)
        # a fresh computer: unzip, then setup (verifies the checksums), works
        fresh = Path(self._tmp.name) / "fresh"
        with zipfile.ZipFile(z) as zf:
            zf.extractall(fresh)
        root = fresh / top
        p = self.run_cli("setup", "--no-packages", tree=root, ok=True)
        self.assertIn("Checking the files against the release checksums", p.stdout)
        self.assertTrue((root / "backend/data/disaster.db").exists())
        # a damaged copy is caught
        broken = Path(self._tmp.name) / "broken"
        with zipfile.ZipFile(z) as zf:
            zf.extractall(broken)
        (broken / top / "backend/app/main.py").write_text("# changed")
        p = self.run_cli("setup", "--no-packages", tree=broken / top, ok=False)
        self.assertIn("do not match their checksums", p.stderr)
        self.assertFalse((broken / top / "backend/data/disaster.db").exists())

    def test_update_keeps_data_and_can_roll_back(self):
        self.setup_tree()
        # make this install different from a fresh one: edited data, a map, settings, a backup
        self.run_cli("update-data", "--init", ok=True)
        f = self.tree / "data-edit" / "facilities.csv"
        f.write_bytes(f.read_bytes() + b"batangas:mine,hospital,My Hospital,13.9,121.1,x,,,Src 2026-12-01,1\r\n")
        self.run_cli("update-data", "--apply", ok=True)
        (self.tree / "backend/data/tiles").mkdir(parents=True, exist_ok=True)
        (self.tree / "backend/data/tiles/mine.pmtiles").write_bytes(b"PMTilesXXXX")
        settings_before = (self.tree / "agilerto.json").read_text()
        csv_before = (self.tree / "backend/data/facilities.csv").read_bytes()
        db_rows = self.one("SELECT COUNT(*) FROM facilities")
        backups_before = len(list((self.tree / "backups").glob("*.zip")))

        def change(dev):
            (dev / "backend/app/NEW_IN_UPDATE.txt").write_text("new")
            (dev / "backend/data/facilities.csv").write_text(HEADER + GOOD_FAC)      # the release ships different data
        z = self.build_release(change)

        # refuses while the server runs
        self.start_bg_quietly()
        p = self.run_cli("update", str(z), ok=False)
        self.assertIn("Stop it first", p.stderr)
        self.assertFalse((self.tree / "backend/app/NEW_IN_UPDATE.txt").exists())
        self.run_cli("stop", ok=True)

        p = self.run_cli("update", str(z), ok=True)
        self.assertIn("Making a backup first", p.stdout)
        self.assertTrue((self.tree / "backend/app/NEW_IN_UPDATE.txt").exists(), "program was not updated")
        self.assertEqual((self.tree / "backend/data/facilities.csv").read_bytes(), csv_before, "update must not touch data files")
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), db_rows)
        self.assertEqual((self.tree / "backend/data/tiles/mine.pmtiles").read_bytes(), b"PMTilesXXXX")
        self.assertEqual((self.tree / "agilerto.json").read_text(), settings_before)
        self.assertEqual(len(list((self.tree / "backups").glob("agilerto-backup-*.zip"))), backups_before + 1)
        self.assertTrue((self.tree / "VERSION").exists())

        # same version again needs --force
        self.run_cli("update", str(z), ok=False)

        self.run_cli("update", "--rollback", ok=True)
        self.assertFalse((self.tree / "backend/app/NEW_IN_UPDATE.txt").exists(), "rollback did not restore the old program")
        self.assertEqual(self.one("SELECT COUNT(*) FROM facilities"), db_rows)

    def start_bg_quietly(self):
        self.run_cli("start", "--background", ok=True, timeout=60)
        end = time.monotonic() + 15
        while time.monotonic() < end and not agilerto.get_json(f"http://127.0.0.1:{self.port}/api/health", 1):
            time.sleep(0.2)

    def test_update_rejects_a_damaged_release_and_changes_nothing(self):
        self.setup_tree()
        z = self.build_release()
        bad = Path(self._tmp.name) / "bad.zip"
        with zipfile.ZipFile(z) as zin, zipfile.ZipFile(bad, "w") as zout:
            for n in zin.namelist():
                data = zin.read(n)
                zout.writestr(n, b"# tampered" if n.endswith("backend/app/main.py") else data)
        before = (self.tree / "backend/app/main.py").read_bytes()
        p = self.run_cli("update", str(bad), ok=False)
        self.assertIn("damaged or incomplete", p.stderr)
        self.assertEqual((self.tree / "backend/app/main.py").read_bytes(), before)
        self.assertFalse((self.tree / "backups").exists() and list((self.tree / "backups").glob("*.zip")), "no backup on a rejected update")
        p = self.run_cli("update", str(Path(self._tmp.name) / "nothing.zip"), ok=False)
        self.assertIn("not found", p.stderr)


# ------------------------------------------------------------------ installing packages with no internet
def make_wheel(dest: Path, name: str, files: dict, version: str = "0.0.1") -> None:
    """A minimal valid wheel, so pip can install it with no internet (stands in for the real packages)."""
    di = f"{name}-{version}.dist-info"
    with zipfile.ZipFile(dest / f"{name}-{version}-py3-none-any.whl", "w") as z:
        for path, content in files.items():
            z.writestr(path, content)
        z.writestr(f"{di}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
        z.writestr(f"{di}/WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr(f"{di}/RECORD", "".join(f"{p},,\n" for p in [*files, f"{di}/METADATA", f"{di}/WHEEL", f"{di}/RECORD"]))


# Fake 'uvicorn' that checks the launcher passes the right command line, then serves /api/health.
FAKE_UVICORN_MAIN = """
import json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
a = sys.argv[1:]
assert a[0] == "app.main:app", a
assert "--workers" in a and a[a.index("--workers") + 1] == "1", a
assert "--no-access-log" in a, a
assert os.path.exists("app/main.py"), "must run inside the backend folder: " + os.getcwd()
host, port = a[a.index("--host") + 1], int(a[a.index("--port") + 1])
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        b = json.dumps({"status": "ok"}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *x): pass
ThreadingHTTPServer((host, port), H).serve_forever()
"""


class OfflineInstall(Base):
    def setUp(self):
        super().setUp()
        self.env.pop("AGILERTO_SERVER_CMD")                     # use the real command line this time
        self.wheels = self.tree / "wheels"
        self.wheels.mkdir()
        for f in ("requirements.txt", "requirements.lock.txt"):
            (self.tree / "backend" / f).write_text("fastapi==0.0.1\nuvicorn==0.0.1\nhttpx==0.0.1\n")

    def build_wheels(self, skip=()):
        pkgs = {"fastapi": {"fastapi/__init__.py": ""}, "httpx": {"httpx/__init__.py": ""},
                "uvicorn": {"uvicorn/__init__.py": "", "uvicorn/__main__.py": FAKE_UVICORN_MAIN}}
        for name, files in pkgs.items():
            if name not in skip:
                make_wheel(self.wheels, name, files)

    def test_wheels_install_into_a_venv_and_the_real_start_command_runs(self):
        self.build_wheels()
        p = self.run_cli("setup", ok=True, timeout=180)
        self.assertIn("using the packages bundled in wheels/", p.stdout)
        self.assertIn("(venv)", p.stdout)
        self.assertTrue(agilerto_venv_python(self.tree).exists())
        self.assertTrue((self.tree / "backend/data/disaster.db").exists())
        self.run_cli("start", "--background", ok=True, timeout=60)
        self.wait_health()
        c = self.run_cli("check")
        self.assertRegex(c.stdout, r"\[ OK \] Packages +installed \(virtual environment\)")
        self.assertRegex(c.stdout, r"\[ OK \] Server +running on port")
        self.run_cli("stop", ok=True)

    def test_falls_back_to_libs_folder_when_a_virtual_environment_is_not_possible(self):
        self.build_wheels()
        (self.tree / "backend" / ".venv").write_text("a file where the venv folder should go: venv creation fails")
        p = self.run_cli("setup", ok=True, timeout=180)
        self.assertIn("installing the packages into the libs folder instead", p.stdout)
        self.assertIn("(libs)", p.stdout)
        self.assertTrue((self.tree / "libs" / "uvicorn" / "__main__.py").exists())
        self.run_cli("start", "--background", ok=True, timeout=60)
        self.wait_health()
        self.assertRegex(self.run_cli("check").stdout, r"\[ OK \] Packages +installed \(libs folder\)")
        self.run_cli("stop", ok=True)

    def test_wrong_or_missing_wheels_give_a_clear_message_and_no_half_install(self):
        self.build_wheels(skip=("httpx",))
        p = self.run_cli("setup", ok=False, timeout=180)
        self.assertIn("pip could not install the packages", p.stderr)
        self.assertIn("do not fit this computer", p.stderr)
        self.assertFalse((self.tree / "backend/data/disaster.db").exists(), "setup must stop before creating the database")


def agilerto_venv_python(tree: Path) -> Path:
    for rel in ("Scripts/python.exe", "bin/python"):
        if (tree / "backend" / ".venv" / rel).exists():
            return tree / "backend" / ".venv" / rel
    return tree / "backend" / ".venv" / "bin" / "python"


# ------------------------------------------------------------------ auto-start
class Autostart(Base):
    def test_linux_unit_and_windows_script_contents(self):
        p = self.run_cli("autostart", "--enable", "--print", "--target-os", "linux", "--user", "pi", ok=True)
        self.assertIn("ExecStart=", p.stdout)
        self.assertIn(f"{self.tree}", p.stdout)
        self.assertIn("agilerto.py start", p.stdout)
        self.assertIn("User=pi", p.stdout)
        self.assertIn("Restart=always", p.stdout)
        p = self.run_cli("autostart", "--enable", "--print", "--target-os", "windows", ok=True)
        self.assertIn("agilerto.py start --background", p.stdout)
        self.assertIn("Startup", p.stdout)
        self.assertIn("cd /d", p.stdout)

    def test_bat_files_are_crlf_and_call_the_launcher(self):
        for name, cmd in (("setup.bat", "setup"), ("start.bat", "start")):
            raw = (PROJECT / name).read_bytes()
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), f"{name} must use Windows line endings")
            self.assertIn(f"agilerto.py {cmd}".encode(), raw)


if __name__ == "__main__":
    unittest.main()
