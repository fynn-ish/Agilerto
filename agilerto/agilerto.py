#!/usr/bin/env python3
"""Agilerto launcher. Python standard library only, no .exe files needed.

  python agilerto.py setup           first-time install (Python packages, database)
  python agilerto.py start           run the server; restarts itself if it crashes (Ctrl+C to stop)
  python agilerto.py start --background
  python agilerto.py stop
  python agilerto.py check           health check: database, data files, map, AI, backups, disk, clock
  python agilerto.py backup [--to E:\\]       make a backup now (a daily one is made automatically)
  python agilerto.py restore latest | FILE | --list
  python agilerto.py validate-data   check the CSV files and name the exact bad line
  python agilerto.py update-data     preview (and with --apply, load) edited CSV files from data-edit/
  python agilerto.py package         build one zip to carry to another computer
  python agilerto.py update ZIP      replace the program, keep your data, map and backups
  python agilerto.py autostart --enable

Your data (backend/data, backups, logs, agilerto.json) is never touched by 'update'.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import logging
import logging.handlers
import math
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

MIN_PYTHON = (3, 11)
CSV_NAMES = ("facilities.csv", "emergency_numbers.csv", "safety_guides.csv")
BACKUP_FORMAT = 1
HEALTH_EVERY = int(os.environ.get("AGILERTO_HEALTH_EVERY", "20"))      # seconds between server health checks
HEALTH_GRACE = int(os.environ.get("AGILERTO_HEALTH_GRACE", "30"))      # seconds after a start before checking
HEALTH_TIMEOUT = int(os.environ.get("AGILERTO_HEALTH_TIMEOUT", "5"))   # seconds to wait for one health answer
STOP_TIMEOUT = int(os.environ.get("AGILERTO_STOP_TIMEOUT", "20"))

DEFAULT_SETTINGS = {
    "port": 8000,
    "host": "0.0.0.0",                  # 127.0.0.1 = this computer only
    "ollama_model": "llama3.2:3b",
    "backup_keep": 30,                  # how many backups to keep
    "backup_every_hours": 24,           # 0 = no automatic backups
    "area_bbox": [13.40, 120.45, 14.25, 121.60],    # south, west, north, east: Batangas with a margin
    "env": {},                          # extra settings for the server, e.g. {"TILES_FILE": "batangas.pmtiles"}
}

# ---------------------------------------------------------------- paths (set_root lets tests use a scratch copy)
ROOT = BACKEND = DATA = BACKUPS = LOGS = STATE = SETTINGS_FILE = EDIT_DIR = LIBS = None


def set_root(root) -> None:
    global ROOT, BACKEND, DATA, BACKUPS, LOGS, STATE, SETTINGS_FILE, EDIT_DIR, LIBS
    ROOT = Path(root).resolve()
    BACKEND, DATA = ROOT / "backend", ROOT / "backend" / "data"
    BACKUPS, LOGS, STATE = ROOT / "backups", ROOT / "logs", ROOT / ".agilerto"
    SETTINGS_FILE, EDIT_DIR, LIBS = ROOT / "agilerto.json", ROOT / "data-edit", ROOT / "libs"


set_root(Path(__file__).parent)


class AgilertoError(Exception):
    """A problem the person can fix. Shown as a plain message, without a traceback."""


def say(msg: str = "") -> None:
    print(msg, flush=True)


def db_path() -> Path:
    return Path(os.environ["DISASTER_DB"]) if os.environ.get("DISASTER_DB") else DATA / "disaster.db"


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def version() -> str:
    f = ROOT / "VERSION"
    return f.read_text(encoding="utf-8").strip() if f.exists() else "dev"


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            user = json.loads(SETTINGS_FILE.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            raise AgilertoError(f"agilerto.json is not valid JSON ({e}). Fix it, or delete it to use the defaults.")
        s.update({k: v for k, v in user.items() if k in DEFAULT_SETTINGS})
    try:
        s["port"] = int(s["port"])
        s["backup_keep"] = max(1, int(s["backup_keep"]))
        s["backup_every_hours"] = float(s["backup_every_hours"])
        if len(s["area_bbox"]) != 4:
            raise ValueError
        s["area_bbox"] = [float(x) for x in s["area_bbox"]]
    except (TypeError, ValueError):
        raise AgilertoError("agilerto.json has a wrong value (port, backup_keep, backup_every_hours or area_bbox).")
    return s


# ---------------------------------------------------------------- small helpers
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never send localhost through a proxy


def get_json(url: str, timeout: float = 3):
    try:
        with _OPENER.open(url, timeout=timeout) as r:
            return json.load(r)
    except Exception:
        return None


def port_listening(port: int, host: str = "127.0.0.1") -> bool:
    """True if something is listening. A connect test, so the short TIME_WAIT after a clean stop never counts."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def local_ips() -> list[str]:
    ips = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:      # no packet is sent
            s.connect(("10.255.255.255", 1))
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass
    return [i for i in ips if not i.startswith("127.")]


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pid_alive(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)           # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259           # STILL_ACTIVE
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        if stat[stat.rindex(")") + 2] == "Z":           # finished but not yet cleaned up by its parent
            return False
    except (OSError, ValueError, IndexError):
        pass
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def force_kill(pid: int) -> None:
    if not pid:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


# ---------------------------------------------------------------- python and packages
def venv_python() -> Path | None:
    for rel in ("Scripts/python.exe", "bin/python"):
        p = BACKEND / ".venv" / rel
        if p.exists():
            return p
    return None


def server_python() -> str:
    vp = venv_python()
    return str(vp) if vp else sys.executable


def server_env(settings: dict | None = None, host: str = "", port: int = 0) -> dict:
    settings = settings or load_settings()
    env = os.environ.copy()
    env.setdefault("OLLAMA_MODEL", settings["ollama_model"])
    for k, v in settings["env"].items():
        env[str(k)] = str(v)
    if LIBS.is_dir():
        env["PYTHONPATH"] = str(LIBS) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    env["AGILERTO_HOST"], env["AGILERTO_PORT"] = host or settings["host"], str(port or settings["port"])
    return env


def run_backend_py(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run([server_python(), *args], cwd=BACKEND, env=server_env(), capture_output=True, text=True)
    if check and p.returncode != 0:
        raise AgilertoError(f"'{' '.join(args[:2])}' failed:\n{(p.stdout + p.stderr).strip()[-1500:]}")
    return p


def check_python() -> None:
    if sys.version_info < MIN_PYTHON:
        raise AgilertoError(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is needed (this is {platform_version()}). "
                            "Install it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH'.")
    try:
        sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE t USING fts5(x)")
    except sqlite3.Error:
        raise AgilertoError("This Python's SQLite has no FTS5 search. Install Python from python.org (it includes FTS5).")


def platform_version() -> str:
    return "%d.%d.%d" % sys.version_info[:3]


def install_packages(wheels: Path | None = None) -> str:
    """Install the Python packages. Uses a virtual environment; if that is blocked or fails, installs into libs/ instead.
    Returns 'venv' or 'libs'."""
    lock, plain = BACKEND / "requirements.lock.txt", BACKEND / "requirements.txt"
    reqs = [r for r in (lock, plain) if r.exists()]
    if not reqs:
        raise AgilertoError("backend/requirements.txt is missing.")
    wheels = wheels or (ROOT / "wheels")
    offline = wheels.is_dir() and any(wheels.glob("*.whl"))
    index_args = ["--no-index", "--find-links", str(wheels)] if offline else []
    if offline:
        say("  using the packages bundled in wheels/ (no internet needed)")

    mode = "libs" if LIBS.is_dir() and not venv_python() else "venv"
    if mode == "venv" and not venv_python():
        r = subprocess.run([sys.executable, "-m", "venv", str(BACKEND / ".venv")], capture_output=True, text=True)
        vp = venv_python()
        usable = bool(vp) and r.returncode == 0 and subprocess.run([str(vp), "-c", "print(1)"], capture_output=True).returncode == 0
        if not usable:
            say("  a virtual environment could not be created or run here (a security policy can block it).")
            say("  installing the packages into the libs folder instead.")
            shutil.rmtree(BACKEND / ".venv", ignore_errors=True)
            mode = "libs"
    if mode == "venv":
        base = [str(venv_python()), "-m", "pip", "install", "--disable-pip-version-check", "-q", *index_args]
    else:
        LIBS.mkdir(exist_ok=True)
        base = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--target", str(LIBS), *index_args]

    last_err = ""
    for req in reqs:
        p = subprocess.run([*base, "-r", str(req)], capture_output=True, text=True)
        if p.returncode == 0:
            break
        last_err = (p.stdout + p.stderr).strip()[-800:]
        if req is lock:
            say("  the pinned versions could not be installed; trying requirements.txt")
    else:
        hint = ("The bundled packages do not fit this computer (different Windows/Linux, CPU type or Python version). "
                "Build the bundle on a matching computer, or connect to the internet once.") if offline else \
               "Is the internet on? For a computer that will never be online, build a bundle with: python agilerto.py package --wheels"
        raise AgilertoError(f"pip could not install the packages.\n{last_err}\n{hint}")

    p = subprocess.run([server_python(), "-c", "import fastapi, uvicorn, httpx"], env=server_env(), capture_output=True, text=True)
    if p.returncode != 0:
        raise AgilertoError("The packages installed but cannot be imported:\n" + p.stderr.strip()[-500:])
    return mode


def ensure_frontend() -> None:
    if (ROOT / "frontend" / "dist" / "index.html").exists():
        return
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise AgilertoError("The web page is not built (frontend/dist is missing). Use a release made with 'python agilerto.py "
                            "package', or install Node.js and run the setup again.")
    say("  building the web page (npm)")
    for cmd in ([npm, "ci"], [npm, "run", "build"]):
        if subprocess.run(cmd, cwd=ROOT / "frontend").returncode != 0:
            raise AgilertoError(f"'{' '.join(cmd[1:])}' failed in the frontend folder.")


# ---------------------------------------------------------------- CSV checking
SPECS = {
    "facilities.csv": ["ref", "type", "name", "lat", "lng", "address", "phone", "capacity", "source", "verified"],
    "emergency_numbers.csv": ["ref", "agency", "number", "area", "notes", "priority", "source", "verified"],
    "safety_guides.csv": ["ref", "hazard", "phase", "title", "body", "source", "verified"],
}
FACILITY_TYPES = {"hospital", "evacuation_center", "fire_station", "police_station"}
PHASES = {"before", "during", "after"}
PH_BOUNDS = (4.0, 21.5, 116.0, 127.0)                    # south, north, west, east
FIX_EXCEL = "In Excel: Save As > CSV UTF-8 (Comma delimited)."


class Report:
    def __init__(self):
        self.errors: list[tuple[str, int, str]] = []
        self.warnings: list[tuple[str, int, str]] = []
        self.stats: dict[str, dict] = {}

    def error(self, f, line, msg):
        self.errors.append((f, line, msg))

    def warn(self, f, line, msg):
        self.warnings.append((f, line, msg))

    def lines(self):
        def fmt(kind, items):
            return [f"  {kind}  {f}{', line ' + str(n) if n else ''}: {m}" for f, n, m in items]
        return fmt("ERROR", self.errors) + fmt("warn ", self.warnings)


def parse_csv(path: Path, rep: Report, cols: list[str], drop_blank: bool):
    """Read a CSV into [(line_number, {column: value})]. Returns None when the file cannot be used at all."""
    name = path.name
    try:
        raw = path.read_bytes()
    except OSError as e:
        rep.error(name, 0, f"cannot read the file: {e}")
        return None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        rep.error(name, raw[:e.start].count(b"\n") + 1, f"the file is not saved as UTF-8 (bad character here). {FIX_EXCEL}")
        return None
    first = text.split("\n", 1)[0]
    if ";" in first and "," not in first:
        rep.error(name, 1, f"columns are separated by semicolons. {FIX_EXCEL}")
        return None
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = [h.strip().lower() for h in next(reader)]
    except StopIteration:
        rep.error(name, 1, "the file is empty")
        return None
    missing = [c for c in cols if c not in header]
    if missing:
        rep.error(name, 1, f"missing column(s): {', '.join(missing)}. The columns must be: {', '.join(cols)}")
        return None
    extra = [h for h in header if h and h not in cols]
    if extra:
        rep.warn(name, 1, f"unknown column(s) are ignored: {', '.join(extra)}")
    rows, blanks = [], 0
    while True:
        start = reader.line_num + 1
        try:
            row = next(reader)
        except StopIteration:
            break
        except csv.Error as e:
            rep.error(name, start, f"bad CSV format ({e})")
            return None
        if all(not c.strip() for c in row):
            blanks += 1
            if not drop_blank:
                rep.error(name, start, "empty row (only commas). Delete it, the app cannot load it")
            continue
        if len(row) != len(header):
            rep.error(name, start, f"has {len(row)} values but the header has {len(header)} (a comma inside a value needs quotes)")
            continue
        rows.append((start, {h: v.strip() for h, v in zip(header, row) if h in cols}))
    if blanks and drop_blank:
        rep.warn(name, 0, f"{blanks} empty row(s) will be removed when you apply")
    return rows


def haversine_m(la1, ln1, la2, ln2) -> float:
    p1, p2 = math.radians(la1), math.radians(la2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(ln2 - ln1) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


def _common(rep, f, line, r, seen, require_verified, label_field):
    ref = r.get("ref", "")
    if not ref:
        rep.error(f, line, "ref is empty (every row needs a unique id, such as batangas:hospital-batmc)")
    elif re.search(r"\s", ref):
        rep.error(f, line, f"ref '{ref}' contains spaces")
    elif ref in seen:
        rep.error(f, line, f"ref '{ref}' is already used on line {seen[ref]}")
    else:
        seen[ref] = line
    if not r.get(label_field):
        rep.error(f, line, f"{label_field} is empty")
    if not r.get("source"):
        rep.error(f, line, "source is empty (write where this came from and the date, e.g. 'Lipa CDRRMO Facebook page, checked 2026-12-01')")
    ver = r.get("verified", "")
    if ver not in ("0", "1"):
        rep.error(f, line, f"verified must be 0 or 1 (it is '{ver}')")
    text = " ".join(r.get(k, "") for k in (label_field, "source")).upper()
    placeholder = "SAMPLE" in text or "(FILL" in text or "TO FILL" in text
    if placeholder and ver == "1":
        rep.error(f, line, "marked verified=1 but still looks like a sample or placeholder row")
    elif placeholder:
        rep.warn(f, line, "sample or placeholder row")
    if require_verified and ver == "0":
        rep.error(f, line, "not verified (verified=0)")
    return ver == "1"


def check_facilities(rows, rep, bbox, require_verified):
    f, seen, places, verified = "facilities.csv", {}, [], 0
    s, w, n, e = bbox

    def in_box(la, ln):
        return s <= la <= n and w <= ln <= e

    for line, r in rows:
        verified += _common(rep, f, line, r, seen, require_verified, "name")
        if r["type"] not in FACILITY_TYPES:
            rep.error(f, line, f"type '{r['type']}' is not one of: {', '.join(sorted(FACILITY_TYPES))}")
        vals = {}
        for k in ("lat", "lng"):
            raw = r[k]
            if raw == "":
                rep.error(f, line, f"{k} is blank (find the place on a map and copy its coordinates, or delete the row)")
                continue
            try:
                vals[k] = float(raw)
            except ValueError:
                rep.error(f, line, f"{k} '{raw}' is not a number (use a dot, like 13.94)")
        if len(vals) == 2:
            la, ln = vals["lat"], vals["lng"]
            if in_box(ln, la):
                rep.error(f, line, f"lat and lng look swapped (lat={la}, lng={ln}). Latitude is the smaller number, about 13 to 14 here")
            elif not (-90 <= la <= 90 and -180 <= ln <= 180):
                rep.error(f, line, f"coordinates out of range (lat={la}, lng={ln})")
            elif not (PH_BOUNDS[0] <= la <= PH_BOUNDS[1] and PH_BOUNDS[2] <= ln <= PH_BOUNDS[3]):
                rep.error(f, line, f"coordinates are outside the Philippines (lat={la}, lng={ln}). Check for a missing minus sign or digit")
            elif not in_box(la, ln):
                rep.warn(f, line, f"coordinates are outside Batangas (lat={la}, lng={ln})")
            places.append((line, r["type"], r["name"].casefold(), la, ln))
        if r["capacity"]:
            if not r["capacity"].isdigit():
                rep.error(f, line, f"capacity '{r['capacity']}' must be a whole number or empty")
    for i, (l1, t1, n1, a1, o1) in enumerate(places):
        for l2, t2, n2, a2, o2 in places[i + 1:]:
            if t1 == t2 and (n1 == n2 or haversine_m(a1, o1, a2, o2) < 30):
                rep.warn(f, l2, f"looks like a duplicate of line {l1} (same type and {'name' if n1 == n2 else 'place within 30 m'})")
    rep.stats[f] = {"rows": len(rows), "verified": verified}


def check_numbers(rows, rep, require_verified):
    f, seen, verified = "emergency_numbers.csv", {}, 0
    for line, r in rows:
        verified += _common(rep, f, line, r, seen, require_verified, "agency")
        num = r["number"]
        if not num:
            rep.error(f, line, "number is blank (fill it in from the official source, or delete the row)")
        elif len(re.findall(r"\d", num)) < 3:
            rep.warn(f, line, f"number '{num}' has fewer than 3 digits")
        elif re.search(r"[A-Za-z]{4,}", num):
            rep.warn(f, line, f"number '{num}' contains words")
        if not r["area"]:
            rep.error(f, line, "area is empty")
        if not r["priority"].isdigit():
            rep.error(f, line, f"priority '{r['priority']}' must be a whole number (lower shows first)")
    rep.stats[f] = {"rows": len(rows), "verified": verified}


def check_guides(rows, rep, require_verified):
    f, seen, verified = "safety_guides.csv", {}, 0
    for line, r in rows:
        verified += _common(rep, f, line, r, seen, require_verified, "title")
        if not r["hazard"]:
            rep.error(f, line, "hazard is empty")
        if r["phase"] not in PHASES:
            rep.error(f, line, f"phase '{r['phase']}' must be before, during or after")
        if not r["body"]:
            rep.error(f, line, "body is empty")
    rep.stats[f] = {"rows": len(rows), "verified": verified}


def validate_dir(folder: Path, bbox, require_verified=False, drop_blank=False, files=CSV_NAMES) -> Report:
    rep = Report()
    for name in files:
        path = folder / name
        if not path.exists():
            rep.error(name, 0, f"file not found in {folder}")
            continue
        rows = parse_csv(path, rep, SPECS[name], drop_blank)
        if rows is None:
            continue
        if name == "facilities.csv":
            check_facilities(rows, rep, bbox, require_verified)
        elif name == "emergency_numbers.csv":
            check_numbers(rows, rep, require_verified)
        else:
            check_guides(rows, rep, require_verified)
    return rep


def print_report(rep: Report, what: str) -> int:
    for name, st in rep.stats.items():
        say(f"  {name}: {st['rows']} rows, {st['verified']} verified")
    if rep.errors or rep.warnings:
        placeholders = [w for w in rep.warnings if "placeholder" in w[2] or "sample" in w[2]]
        tmp = Report()
        tmp.errors, tmp.warnings = rep.errors, [w for w in rep.warnings if w not in placeholders]
        for line in tmp.lines():
            say(line)
        if placeholders:
            say(f"  warn   {len(placeholders)} sample/placeholder row(s) still present (first: {placeholders[0][0]} line {placeholders[0][1]})")
    unverified = sum(st["rows"] - st["verified"] for st in rep.stats.values())
    if unverified:
        say(f"  note   {unverified} row(s) are not verified yet (verified=0)")
    if rep.errors:
        say(f"\n{what}: {len(rep.errors)} error(s) to fix.")
        return 1
    say(f"\n{what}: no errors." + (f" {len(rep.warnings)} warning(s)." if rep.warnings else ""))
    return 0


def write_clean_csv(src: Path, dst: Path, name: str) -> None:
    """Write a tidy copy: only the expected columns in the expected order, no blank rows, no BOM, trimmed spaces."""
    cols = SPECS[name]
    rows = parse_csv(src, Report(), cols, True) or []
    out = io.StringIO(newline="")
    w = csv.writer(out)
    w.writerow(cols)
    for _, r in rows:
        w.writerow([r.get(c, "") for c in cols])
    atomic_write(dst, out.getvalue().encode("utf-8"))


def table_by_ref(path: Path, name: str) -> dict:
    rows = parse_csv(path, Report(), SPECS[name], True) or []
    return {r["ref"]: r for _, r in rows}


def _same(a: str, b: str) -> bool:
    try:
        return float(a) == float(b)
    except ValueError:
        return a == b


def diff_tables(old: dict, new: dict, name: str):
    label = {"facilities.csv": "name", "emergency_numbers.csv": "agency", "safety_guides.csv": "title"}[name]
    added = [(k, new[k][label]) for k in new if k not in old]
    removed = [(k, old[k][label]) for k in old if k not in new]
    changed = []
    for k in new:
        if k in old:
            fields = [c for c in SPECS[name] if c != "ref" and not _same(old[k].get(c, ""), new[k].get(c, ""))]
            if fields:
                changed.append((k, new[k][label], fields))
    return added, changed, removed


def cmd_validate_data(args) -> int:
    bbox = load_settings()["area_bbox"]
    folder = Path(args.dir) if args.dir else DATA
    say(f"Checking the CSV files in {folder}")
    rep = validate_dir(folder, bbox, require_verified=args.require_verified, drop_blank=bool(args.dir))
    return print_report(rep, "validate-data")


def cmd_update_data(args) -> int:
    settings = load_settings()
    if args.init:
        if EDIT_DIR.exists() and not args.force:
            raise AgilertoError("data-edit/ already exists. Use --force to replace it with the current data (your edits there would be lost).")
        EDIT_DIR.mkdir(exist_ok=True)
        for n in CSV_NAMES:
            shutil.copy2(DATA / n, EDIT_DIR / n)
        say(f"Copied the current data to {EDIT_DIR}")
        say("Open those files in Excel, edit, and save as 'CSV UTF-8 (Comma delimited)'. Then run:")
        say("  python agilerto.py update-data        (preview)")
        say("  python agilerto.py update-data --apply (load it)")
        return 0
    src = Path(args.source) if args.source else EDIT_DIR
    if not src.is_dir():
        raise AgilertoError(f"{src} not found. Run 'python agilerto.py update-data --init' first to make an editable copy.")
    files = [n for n in CSV_NAMES if (src / n).exists()]
    if not files:
        raise AgilertoError(f"No CSV files ({', '.join(CSV_NAMES)}) found in {src}.")
    say(f"Checking {src}")
    rep = validate_dir(src, settings["area_bbox"], require_verified=args.require_verified, drop_blank=True, files=files)
    if print_report(rep, "update-data") != 0:
        say("Nothing was changed. Fix the lines above in the CSV file, save it, and run this again.")
        return 1

    total = 0
    say("\nWhat will change:")
    for n in files:
        added, changed, removed = diff_tables(table_by_ref(DATA / n, n), table_by_ref(src / n, n), n)
        total += len(added) + len(changed) + len(removed)
        say(f"  {n}: {len(added)} added, {len(changed)} changed, {len(removed)} removed")
        for k, label in added[:25]:
            say(f"      + {label}  [{k}]")
        for k, label, fields in changed[:25]:
            say(f"      ~ {label}  [{k}]  ({', '.join(fields)})")
        for k, label in removed[:25]:
            say(f"      - {label}  [{k}]  (will be deleted)")
        more = max(0, len(added) - 25) + max(0, len(changed) - 25) + max(0, len(removed) - 25)
        if more:
            say(f"      ... and {more} more")
    if total == 0:
        say("\nNothing to change: the files match the current data.")
        return 0
    if not args.apply:
        say("\nThis was only a preview. Nothing was changed.")
        say("To load it:  python agilerto.py update-data --apply")
        return 0

    if db_path().exists():
        say("\nMaking a backup first...")
        say(f"  {do_backup(reason='pre-data-update', keep=settings['backup_keep']).name}")
    old = {n: (DATA / n).read_bytes() if (DATA / n).exists() else None for n in files}
    try:
        for n in files:
            write_clean_csv(src / n, DATA / n, n)
        run_backend_py(["seed.py", "--prune"])
    except Exception:
        for n, content in old.items():
            if content is not None:
                atomic_write(DATA / n, content)
        say("Loading failed. The CSV files were put back as they were.")
        raise
    say("Done. The app uses the new data right away (no restart needed).")
    say("Reminder: only rows with verified=1 and a real source should be treated as official.")
    return 0


# ---------------------------------------------------------------- backups
def list_backups() -> list[Path]:
    pat = re.compile(r"^agilerto-backup-\d{8}-\d{6}-\d{2}\.zip$")
    return sorted(p for p in BACKUPS.glob("agilerto-backup-*.zip") if pat.match(p.name) and p.stat().st_size > 0) if BACKUPS.is_dir() else []


def latest_backup_age_hours() -> float | None:
    b = list_backups()
    if not b:
        return None
    return (time.time() - max(p.stat().st_mtime for p in b)) / 3600


def _reserve_backup_path() -> Path:
    stamp = utcnow().strftime("%Y%m%d-%H%M%S")
    for n in range(1, 100):         # -01, -02 ...: two backups in one second never overwrite and sort in time order
        p = BACKUPS / f"agilerto-backup-{stamp}-{n:02d}.zip"
        try:
            os.close(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return p
        except FileExistsError:
            continue
    raise AgilertoError("Too many backups in one second.")


def do_backup(reason: str = "manual", to: str | None = None, keep: int | None = None) -> Path:
    db = db_path()
    if not db.exists():
        raise AgilertoError(f"There is no database at {db} to back up. Run setup first.")
    BACKUPS.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".tmp-backup-", dir=BACKUPS))
    final = None
    try:
        copy = work / "disaster.db"
        src = sqlite3.connect(str(db), timeout=30)
        try:
            dst = sqlite3.connect(str(copy))
            try:
                src.backup(dst)                      # consistent copy, even while the server is running
                tables = {r[0] for r in dst.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "chat_log" in tables:             # people's questions are never put in a backup
                    dst.execute("UPDATE chat_log SET question = NULL")
                    dst.commit()
                dst.execute("PRAGMA journal_mode=DELETE")
                dst.execute("VACUUM")
                if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise AgilertoError("The database failed its integrity check, so no backup was made. Restore an earlier backup.")
                counts = {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                          for t in ("facilities", "emergency_numbers", "safety_guides") if t in tables}
            finally:
                dst.close()
        finally:
            src.close()

        members = {"disaster.db": copy}
        for n in CSV_NAMES:
            if (DATA / n).exists():
                members[f"data/{n}"] = DATA / n
        if SETTINGS_FILE.exists():
            members["agilerto.json"] = SETTINGS_FILE
        manifest = {"format": BACKUP_FORMAT, "created_utc": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "reason": reason,
                    "version": version(), "tables": counts, "excluded": ["chat_log.question"],
                    "sha256": {k: sha256_file(v) for k, v in members.items()}}
        final = _reserve_backup_path()
        part = final.with_name(final.name + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for arc, p in members.items():
                z.write(p, arc)
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
        os.replace(part, final)
    except BaseException:
        if final is not None and final.exists() and final.stat().st_size == 0:
            final.unlink()
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if keep:
        for old in list_backups()[:-keep]:
            if old != final:
                old.unlink(missing_ok=True)
    if to:
        dest = Path(to)
        if not dest.is_dir():
            raise AgilertoError(f"The backup was saved as {final}, but the copy folder {dest} was not found (is the USB stick plugged in?).")
        shutil.copy2(final, dest / final.name)
    return final


def verify_backup(zpath: Path, extract_to: Path) -> dict:
    """Check a backup completely before anything is replaced. Returns its manifest."""
    if not zipfile.is_zipfile(zpath):
        raise AgilertoError(f"{zpath.name} is not a valid backup file (not a zip, or damaged).")
    with zipfile.ZipFile(zpath) as z:
        bad = z.testzip()
        if bad:
            raise AgilertoError(f"{zpath.name} is damaged (the file '{bad}' is corrupt).")
        for n in z.namelist():
            if n.startswith(("/", "\\")) or ".." in Path(n).parts:
                raise AgilertoError(f"{zpath.name} contains an unsafe path.")
        if "manifest.json" not in z.namelist():
            raise AgilertoError(f"{zpath.name} has no manifest.json, so it is not an Agilerto backup.")
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("format") != BACKUP_FORMAT:
            raise AgilertoError(f"{zpath.name} has an unknown backup format ({manifest.get('format')}).")
        z.extractall(extract_to)
    for rel, expected in manifest["sha256"].items():
        f = extract_to / rel
        if not f.exists() or sha256_file(f) != expected:
            raise AgilertoError(f"{zpath.name}: '{rel}' does not match its checksum. The backup was changed or damaged.")
    c = sqlite3.connect(str(extract_to / "disaster.db"))
    try:
        if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise AgilertoError(f"{zpath.name}: the database inside fails its integrity check.")
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        c.close()
    missing = {"facilities", "emergency_numbers", "safety_guides", "chunks"} - tables
    if missing:
        raise AgilertoError(f"{zpath.name}: the database is missing table(s): {', '.join(sorted(missing))}.")
    return manifest


def require_stopped(action: str) -> None:
    if supervisor_running():
        raise AgilertoError(f"Agilerto is running. Stop it first ({action} must not run on a live server):\n  python agilerto.py stop")


def cmd_backup(args) -> int:
    s = load_settings()
    p = do_backup(reason="manual", to=args.to, keep=s["backup_keep"])
    say(f"Backup saved: {p}  ({p.stat().st_size / 1024:.0f} KB)")
    if args.to:
        say(f"Also copied to {args.to}")
    say("People's chat questions are not included.")
    return 0


def cmd_restore(args) -> int:
    backups = list_backups()
    if args.list or not args.file:
        if not backups:
            say("No backups yet. Make one with: python agilerto.py backup")
            return 0
        say("Backups (newest last):")
        for p in backups:
            say(f"  {p.name}  {p.stat().st_size / 1024:.0f} KB")
        if not args.list:
            say("\nTo restore:  python agilerto.py restore latest   (or a file name)")
        return 0
    if args.file == "latest":
        if not backups:
            raise AgilertoError("There are no backups to restore.")
        zpath = backups[-1]
    else:
        zpath = Path(args.file)
        if not zpath.exists() and (BACKUPS / args.file).exists():
            zpath = BACKUPS / args.file
        if not zpath.exists():
            raise AgilertoError(f"Backup not found: {args.file}")
    require_stopped("restore")
    work = Path(tempfile.mkdtemp(prefix="agilerto-restore-"))
    try:
        say(f"Checking {zpath.name} ...")
        m = verify_backup(zpath, work)
        say(f"  made {m['created_utc']} (UTC), program version {m.get('version', '?')}, contents {m['tables']}")
        if not args.yes and sys.stdin.isatty():
            if input("Replace the current data with this backup? Your current data is backed up first. [y/N] ").strip().lower() != "y":
                say("Cancelled. Nothing was changed.")
                return 1
        if db_path().exists():
            keep = do_backup(reason="pre-restore")
            say(f"  your current data was saved first as {keep.name}")
        db = db_path()
        db.parent.mkdir(parents=True, exist_ok=True)
        staged = db.with_name(db.name + ".restoring")
        shutil.copy2(work / "disaster.db", staged)
        for suffix in ("-wal", "-shm"):
            Path(str(db) + suffix).unlink(missing_ok=True)
        os.replace(staged, db)
        for n in CSV_NAMES:
            f = work / "data" / n
            if f.exists():
                atomic_write(DATA / n, f.read_bytes())
        if (work / "agilerto.json").exists() and not SETTINGS_FILE.exists():
            atomic_write(SETTINGS_FILE, (work / "agilerto.json").read_bytes())
        run_backend_py(["-c", "from app.db import init_db; init_db()"], check=False)
        say("Restored. Start Agilerto again:  python agilerto.py start")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- running the server
class SupervisorLock:
    """An OS lock held for as long as the supervisor lives. The system drops it if the program dies or power is cut,
    so there is never a stale 'already running' marker."""

    def __init__(self):
        self.fh = None

    def acquire(self) -> bool:
        STATE.mkdir(parents=True, exist_ok=True)
        fh = open(STATE / "supervisor.lock", "a+b")
        try:
            if fh.seek(0, 2) == 0:
                fh.write(b"0")
                fh.flush()
            fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self.fh = fh
        return True

    def release(self) -> None:
        if self.fh:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            self.fh.close()
            self.fh = None


def supervisor_running() -> bool:
    lock = SupervisorLock()
    if lock.acquire():
        lock.release()
        return False
    return True


def read_run() -> dict:
    try:
        return json.loads((STATE / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_run(info: dict) -> None:
    atomic_write(STATE / "run.json", json.dumps(info).encode("utf-8"))


def rotate_file(path: Path, max_bytes: int, keep: int = 3) -> None:
    try:
        if not path.exists() or path.stat().st_size < max_bytes:
            return
        for i in range(keep - 1, 0, -1):
            src = path.with_name(f"{path.name}.{i}")
            if src.exists():
                os.replace(src, path.with_name(f"{path.name}.{i + 1}"))
        os.replace(path, path.with_name(path.name + ".1"))
    except OSError:
        pass


def server_cmd(host: str, port: int) -> list[str]:
    override = os.environ.get("AGILERTO_SERVER_CMD")        # a test hook; not needed in normal use
    if override:
        return json.loads(override)
    return [server_python(), "-m", "uvicorn", "app.main:app", "--host", host, "--port", str(port),
            "--workers", "1", "--no-access-log"]       # one worker: the scheduler lives in the process; no access log: no GPS in logs


def terminate_child(child: subprocess.Popen, wait: float = 10) -> None:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(wait)
        except subprocess.TimeoutExpired:
            child.kill()
    child.wait()                                            # always collect the exit status


def make_logger() -> logging.Logger:
    LOGS.mkdir(exist_ok=True)
    logger = logging.getLogger("agilerto")
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    h = logging.handlers.RotatingFileHandler(LOGS / "agilerto.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(h)
    logger.setLevel(logging.INFO)
    return logger


def maybe_start_backup(settings: dict, logger: logging.Logger, holder: dict) -> None:
    hours = settings["backup_every_hours"]
    t = holder.get("thread")
    if hours <= 0 or (t and t.is_alive()) or not db_path().exists():
        return
    age = latest_backup_age_hours()
    if age is not None and age < hours:
        return

    def work():
        try:
            p = do_backup(reason="auto", keep=settings["backup_keep"])
            logger.info("automatic backup saved: %s", p.name)
        except BaseException as e:      # a failed backup must never stop the server
            logger.error("automatic backup failed: %s", e)

    holder["thread"] = threading.Thread(target=work, daemon=True)
    holder["thread"].start()


def supervise(settings: dict, host: str, port: int) -> None:
    lock = SupervisorLock()
    if not lock.acquire():
        raise AgilertoError("Agilerto is already running.")
    STATE.mkdir(exist_ok=True)
    (STATE / "stop").unlink(missing_ok=True)
    logger = make_logger()
    flag = {"stop": False}

    def on_signal(signum, frame):
        flag["stop"] = True

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)

    def stopping() -> bool:
        return flag["stop"] or (STATE / "stop").exists()

    run = {"supervisor_pid": os.getpid(), "child_pid": None, "host": host, "port": port, "version": version(),
           "started_at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
    write_run(run)
    logger.info("Agilerto %s supervisor started (pid %s), port %s", version(), os.getpid(), port)
    backup_holder: dict = {}
    sup_start = time.monotonic()
    backoff = 1
    try:
        while not stopping():
            rotate_file(LOGS / "server.log", 2_000_000)
            LOGS.mkdir(exist_ok=True)
            log_fh = open(LOGS / "server.log", "ab")
            child = None
            try:
                child = subprocess.Popen(server_cmd(host, port), cwd=BACKEND, env=server_env(settings, host, port),
                                         stdin=subprocess.DEVNULL, stdout=log_fh, stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
                run["child_pid"] = child.pid
                write_run(run)
                logger.info("server started (pid %s)", child.pid)
                started, last_health, fails, hung = time.monotonic(), 0.0, 0, False
                while True:
                    if child.poll() is not None:
                        break
                    if stopping():
                        terminate_child(child)
                        break
                    now = time.monotonic()
                    if now - sup_start > 30 and int(now) % 10 == 0:
                        maybe_start_backup(settings, logger, backup_holder)
                    if now - started > HEALTH_GRACE and now - last_health >= HEALTH_EVERY:
                        last_health = now
                        fails = 0 if get_json(f"http://127.0.0.1:{port}/api/health", HEALTH_TIMEOUT) is not None else fails + 1
                        if fails >= 3:
                            logger.error("server stopped answering (3 failed health checks); restarting it")
                            terminate_child(child)
                            hung = True
                            break
                    time.sleep(0.5)
                uptime = time.monotonic() - started
                code = child.returncode
            finally:
                if child is not None and child.poll() is None:
                    terminate_child(child)
                log_fh.close()
            if stopping():
                break
            if uptime > 60:
                backoff = 1
            logger.error("server %s (code %s) after %.0f s; restarting in %s s", "hung" if hung else "exited", code, uptime, backoff)
            deadline = time.monotonic() + backoff
            while time.monotonic() < deadline and not stopping():
                time.sleep(0.25)
            backoff = min(backoff * 2, 30)
    finally:
        logger.info("Agilerto stopped")
        (STATE / "run.json").unlink(missing_ok=True)
        (STATE / "stop").unlink(missing_ok=True)
        lock.release()
        for h in list(logger.handlers):
            logger.removeHandler(h)
            h.close()


def cmd_start(args) -> int:
    settings = load_settings()
    port = args.port or settings["port"]
    host = "127.0.0.1" if args.local_only else settings["host"]
    if supervisor_running() and not args.supervise:
        info = read_run()
        say(f"Agilerto is already running on port {info.get('port', port)}.")
        return 0
    if port_listening(port):
        raise AgilertoError(f"Port {port} is already used by another program. Close it, or start with a different port: "
                            f"python agilerto.py start --port {port + 1}")
    if not os.environ.get("AGILERTO_SERVER_CMD"):
        if not db_path().exists():
            raise AgilertoError("The database is missing. Run the setup first:  python agilerto.py setup")
        if subprocess.run([server_python(), "-c", "import uvicorn, fastapi"], env=server_env(), capture_output=True).returncode != 0:
            raise AgilertoError("The Python packages are not installed. Run the setup first:  python agilerto.py setup")
        if not (ROOT / "frontend" / "dist" / "index.html").exists():
            say("WARNING: the web page is not built (frontend/dist), so only the API will work.")

    if args.background:
        LOGS.mkdir(exist_ok=True)
        out = open(LOGS / "launcher.out", "ab")
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | \
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
        cmd = [sys.executable, str(ROOT / "agilerto.py"), "start", "--supervise", "--port", str(port)]
        if args.local_only:
            cmd.append("--local-only")
        subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                         creationflags=flags, start_new_session=(os.name != "nt"))
        out.close()
        say("Starting Agilerto in the background ...")
        for _ in range(60):
            time.sleep(0.5)
            if get_json(f"http://127.0.0.1:{port}/api/health", 2) is not None:
                break
            if not supervisor_running() and _ > 4:
                raise AgilertoError("Agilerto stopped while starting. See logs/agilerto.log and logs/launcher.out.")
        else:
            say("It is still starting (the first start can take a while). Check with: python agilerto.py check")
        print_urls(port, host)
        return 0

    print_urls(port, host)
    say("Press Ctrl+C to stop. If the server crashes it restarts by itself.\n")
    supervise(settings, host, port)
    return 0


def print_urls(port: int, host: str) -> None:
    say(f"Open on this computer:  http://localhost:{port}")
    if host != "127.0.0.1":
        for ip in local_ips():
            say(f"Phones on the same WiFi: http://{ip}:{port}")


def cmd_stop(args) -> int:
    info = read_run()
    if not supervisor_running():
        (STATE / "run.json").unlink(missing_ok=True)
        say("Agilerto is not running.")
        return 0
    say("Stopping Agilerto ...")
    STATE.mkdir(exist_ok=True)
    (STATE / "stop").write_text("stop")
    sup, child, port = info.get("supervisor_pid", 0), info.get("child_pid", 0), info.get("port")
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline and supervisor_running():
        time.sleep(0.25)
    if supervisor_running():
        say("  it did not stop in time; forcing it")
        force_kill(sup)
        force_kill(child)
        time.sleep(1)
    (STATE / "stop").unlink(missing_ok=True)
    (STATE / "run.json").unlink(missing_ok=True)
    if port:
        for _ in range(40):
            if not port_listening(int(port)):
                break
            time.sleep(0.25)
    say("Stopped.")
    return 0


# ---------------------------------------------------------------- health check
def cmd_check(args) -> int:
    settings = load_settings()
    results: list[tuple[str, str, str]] = []

    def add(level, name, msg):
        results.append((level, name, msg))

    add("OK", "Python", f"{platform_version()}, SQLite {sqlite3.sqlite_version} with FTS5") if sys.version_info >= MIN_PYTHON \
        else add("FAIL", "Python", f"{platform_version()} is too old (need {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+)")

    if os.environ.get("AGILERTO_SERVER_CMD"):
        add("WARN", "Packages", "test mode (AGILERTO_SERVER_CMD is set)")
    elif subprocess.run([server_python(), "-c", "import fastapi, uvicorn, httpx"], env=server_env(), capture_output=True).returncode == 0:
        add("OK", "Packages", "installed (" + ("virtual environment" if venv_python() else "libs folder" if LIBS.is_dir() else "system Python") + ")")
    else:
        add("FAIL", "Packages", "not installed. Run: python agilerto.py setup")

    add("OK" if (ROOT / "frontend/dist/index.html").exists() else "FAIL", "Web page",
        "built" if (ROOT / "frontend/dist/index.html").exists() else "frontend/dist is missing (use a release made by 'package')")

    # data files
    rep = validate_dir(DATA, settings["area_bbox"])
    unver = sum(s["rows"] - s["verified"] for s in rep.stats.values())
    total = sum(s["rows"] for s in rep.stats.values())
    if rep.errors:
        f, n, m = rep.errors[0]
        add("FAIL", "Data files", f"{len(rep.errors)} error(s), first: {f} line {n}: {m}. Run: python agilerto.py validate-data")
    elif unver:
        add("WARN", "Data files", f"valid, but {unver} of {total} rows are not verified yet (sample or unchecked data)")
    else:
        add("OK", "Data files", f"{total} rows, all verified")

    # database
    db = db_path()
    newest_data = None
    if not db.exists():
        add("FAIL", "Database", f"{db} not found. Run: python agilerto.py setup")
    else:
        try:
            c = sqlite3.connect(str(db), timeout=5)
            try:
                integ = c.execute("PRAGMA integrity_check").fetchone()[0]
                counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("facilities", "emergency_numbers", "safety_guides", "chunks")}
                for t in ("weather", "earthquakes", "advisories", "news"):
                    try:
                        v = c.execute(f"SELECT MAX(fetched_at) FROM {t}").fetchone()[0]
                    except sqlite3.Error:
                        v = None
                    if v:
                        newest_data = max(filter(None, [newest_data, v]))
                try:
                    v = c.execute("SELECT MAX(created_at) FROM chat_log").fetchone()[0]
                    newest_data = max(filter(None, [newest_data, v])) if v else newest_data
                except sqlite3.Error:
                    pass
            finally:
                c.close()
            if integ != "ok":
                add("FAIL", "Database", f"integrity check failed: {integ}. Restore a backup: python agilerto.py restore latest")
            elif counts["facilities"] == 0 or counts["chunks"] == 0:
                add("FAIL", "Database", f"no facilities or search data ({counts}). Run: python agilerto.py setup")
            else:
                add("OK", "Database", ", ".join(f"{k} {v}" for k, v in counts.items()))
        except sqlite3.Error as e:
            add("FAIL", "Database", f"cannot open: {e}")

    if newest_data:
        try:
            age = utcnow() - dt.datetime.fromisoformat(newest_data.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
            hrs = age.total_seconds() / 3600
            add("OK" if hrs < 72 else "WARN", "Live data", f"newest weather/quake/news record is {hrs:.0f} h old" +
                ("" if hrs < 72 else " - connect to the internet once to refresh"))
        except ValueError:
            pass
    else:
        add("WARN", "Live data", "no weather/earthquake/news saved yet (needs the internet once)")

    # map
    tdir = Path(os.environ.get("TILES_DIR") or DATA / "tiles")
    files = sorted(tdir.glob("*.pmtiles")) if tdir.is_dir() else []
    if not files:
        add("WARN", "Offline map", f"no .pmtiles file in {tdir}. The map background will be blank offline (python backend/get_tiles.py)")
    else:
        try:
            with open(files[0], "rb") as fh:
                ok = fh.read(7) == b"PMTiles"
            add("OK" if ok else "FAIL", "Offline map", f"{files[0].name} ({files[0].stat().st_size / 1e6:.0f} MB)" if ok
                else f"{files[0].name} is not a valid PMTiles file")
        except OSError as e:
            add("FAIL", "Offline map", str(e))

    # AI
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    model = os.environ.get("OLLAMA_MODEL", settings["ollama_model"])
    tags = get_json(url + "/api/tags", 3)
    if tags is None:
        add("WARN", "Local AI", f"Ollama is not reachable at {url}. The chat will show saved records instead of written answers")
    else:
        names = [m.get("name", "") for m in tags.get("models", [])]
        if any(n == model or n.split(":")[0] == model for n in names):
            add("OK", "Local AI", f"Ollama is running with model {model}")
        else:
            add("WARN", "Local AI", f"Ollama is running but model {model} is not installed (ollama pull {model}). Installed: {', '.join(names) or 'none'}")

    # server
    info = read_run()
    if supervisor_running():
        port = info.get("port", settings["port"])
        add("OK" if get_json(f"http://127.0.0.1:{port}/api/health", 3) is not None else "WARN", "Server",
            f"running on port {port}" if get_json(f"http://127.0.0.1:{port}/api/health", 3) is not None else f"running but port {port} does not answer yet")
    else:
        add("WARN", "Server", "not running (python agilerto.py start)")

    # backups
    bks = list_backups()
    age = latest_backup_age_hours()
    if not bks:
        add("WARN", "Backups", "none yet (python agilerto.py backup). A daily one is made while the server runs")
    elif settings["backup_every_hours"] > 0 and age > settings["backup_every_hours"] * 2.5:
        add("WARN", "Backups", f"newest is {age / 24:.1f} days old ({len(bks)} kept)")
    else:
        add("OK", "Backups", f"{len(bks)} kept, newest {age:.0f} h ago")

    # disk
    free = shutil.disk_usage(ROOT).free
    add("FAIL" if free < 200e6 else "WARN" if free < 1e9 else "OK", "Disk space", f"{free / 1e9:.1f} GB free")

    # clock
    now = utcnow()
    refs = []
    if newest_data:
        try:
            refs.append(dt.datetime.fromisoformat(newest_data.replace("Z", "+00:00")).astimezone(dt.timezone.utc))
        except ValueError:
            pass
    if bks:
        refs.append(dt.datetime.fromtimestamp(max(p.stat().st_mtime for p in bks), dt.timezone.utc))
    html = ROOT / "frontend/dist/index.html"
    if now.year < 2025:
        add("FAIL", "Clock", f"the computer clock says {now:%Y-%m-%d}, which is wrong. Every 'updated X ago' label depends on it")
    elif refs and now < max(refs) - dt.timedelta(hours=1):
        add("FAIL", "Clock", f"the clock ({now:%Y-%m-%d %H:%M} UTC) is behind saved data/backups ({max(refs):%Y-%m-%d %H:%M} UTC). "
            "It was probably reset by a power cut. Set the correct date and time")
    elif html.exists() and now < dt.datetime.fromtimestamp(html.stat().st_mtime, dt.timezone.utc) - dt.timedelta(days=1):
        add("WARN", "Clock", "the clock is earlier than when this program was built. Check the date and time")
    else:
        add("OK", "Clock", f"{now:%Y-%m-%d %H:%M} UTC (cannot be verified offline: confirm it against a phone)")

    for level, name, msg in results:
        say(f"[{level:^4}] {name:<12} {msg}")
    fails, warns = sum(r[0] == "FAIL" for r in results), sum(r[0] == "WARN" for r in results)
    say(f"\n{len(results) - fails - warns} ok, {warns} warning(s), {fails} problem(s)")
    return 1 if fails else 0


# ---------------------------------------------------------------- setup
def verify_manifest(root: Path) -> list[str]:
    mf = root / "MANIFEST.sha256"
    if not mf.exists():
        return []
    problems = []
    for line in mf.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, rel = line.partition("  ")
        f = root / rel
        if not f.exists():
            problems.append(f"missing: {rel}")
        elif sha256_file(f) != digest:
            problems.append(f"changed or damaged: {rel}")
    return problems


def cmd_setup(args) -> int:
    check_python()
    say(f"Agilerto setup (Python {platform_version()})")
    fresh = not db_path().exists()
    if (fresh or args.verify) and (ROOT / "MANIFEST.sha256").exists():
        say("Checking the files against the release checksums ...")
        bad = verify_manifest(ROOT)
        if bad:
            raise AgilertoError("The release files do not match their checksums (an incomplete or damaged copy). "
                                "Copy the release again.\n  " + "\n  ".join(bad[:10]))
    if not SETTINGS_FILE.exists():
        atomic_write(SETTINGS_FILE, (json.dumps({k: v for k, v in DEFAULT_SETTINGS.items() if k != "area_bbox"}, indent=2) + "\n").encode())
    s = load_settings()
    if args.port:
        s_file = json.loads(SETTINGS_FILE.read_text(encoding="utf-8-sig"))
        s_file["port"] = args.port
        atomic_write(SETTINGS_FILE, (json.dumps(s_file, indent=2) + "\n").encode())
    BACKUPS.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)

    if args.no_packages:
        say("1/4 Python packages: skipped (--no-packages)")
    else:
        say("1/4 Installing Python packages ...")
        say(f"    done ({install_packages()})")
    say("2/4 Web page ...")
    ensure_frontend()
    say("    ready")

    say("3/4 Checking the data files ...")
    rep = validate_dir(DATA, s["area_bbox"])
    if print_report(rep, "data check") != 0:
        raise AgilertoError("Fix the data files first (see above), then run setup again.")

    say("4/4 Database ...")
    if fresh:
        run_backend_py(["seed.py"])
        say("    created and loaded")
    else:
        run_backend_py(["-c", "from app.db import init_db; init_db()"])
        say("    already exists: kept as it is (upgraded if needed)")
    say("\nSetup finished.")
    say("  Start it:        python agilerto.py start     (or double-click start.bat)")
    say("  Check it:        python agilerto.py check")
    say("  Start at boot:   python agilerto.py autostart --enable")
    say("  Local AI:        install Ollama (ollama.com), then:  ollama pull " + s["ollama_model"])
    return 0


# ---------------------------------------------------------------- package and update
PROGRAM_ITEMS = ["agilerto.py", "setup.bat", "start.bat", "VERSION", "MANIFEST.sha256", "deploy", "docs", "frontend/dist",
                 "backend/app", "backend/tests", "backend/tools", "backend/docs", "backend/schema.sql",
                 "backend/requirements.txt", "backend/requirements.lock.txt"]
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", "node_modules", ".git"}


def program_items(root: Path) -> list[str]:
    items = [i for i in PROGRAM_ITEMS if (root / i).exists()]
    items += sorted(f"backend/{p.name}" for p in (root / "backend").glob("*.py")) if (root / "backend").is_dir() else []
    return items


def walk_files(base: Path, rel_prefix: str):
    if base.is_file():
        yield base, rel_prefix
        return
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            if f.endswith(".pyc"):
                continue
            p = Path(dirpath) / f
            yield p, f"{rel_prefix}/{p.relative_to(base).as_posix()}"


def git_version() -> str:
    try:
        r = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except OSError:
        pass
    return dt.datetime.now().strftime("%Y%m%d")


def cmd_package(args) -> int:
    ver = git_version()
    if args.build or not (ROOT / "frontend/dist/index.html").exists():
        npm = shutil.which("npm") or shutil.which("npm.cmd")
        if not npm:
            raise AgilertoError("frontend/dist is missing and npm was not found. Install Node.js on this computer, or copy a built frontend/dist here.")
        say("Building the web page ...")
        for cmd in ([npm, "ci"], [npm, "run", "build"]):
            if subprocess.run(cmd, cwd=ROOT / "frontend").returncode != 0:
                raise AgilertoError(f"'{' '.join(cmd[1:])}' failed.")
    out_dir = Path(args.out) if args.out else ROOT / "release"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"agilerto-{ver}"
    zpath = out_dir / f"{name}.zip"

    files: dict[str, Path] = {}
    for item in ["agilerto.py", "setup.bat", "start.bat", "deploy", "docs", "frontend/dist", "backend"]:
        base = ROOT / item
        if not base.exists():
            continue
        for p, rel in walk_files(base, item):
            parts = rel.split("/")
            if parts[:2] == ["backend", "data"] and len(parts) > 2:
                if parts[2].startswith("disaster.db"):
                    continue
                if parts[2] == "tiles" and not (args.with_tiles and p.suffix == ".pmtiles"):
                    continue
            if rel.startswith("backend/eval_results"):
                continue
            files[rel] = p
    if not any(r.startswith("backend/data/tiles/") for r in files):
        say("Note: no map file included. Add --with-tiles (needs backend/data/tiles/*.pmtiles) so the target has an offline map.")

    tmp = Path(tempfile.mkdtemp(prefix="agilerto-pkg-"))
    try:
        (tmp / "VERSION").write_text(ver + "\n", encoding="utf-8")
        files["VERSION"] = tmp / "VERSION"
        if args.wheels:
            say("Downloading the Python packages for offline install ...")
            cmd = [sys.executable, "-m", "pip", "download", "--disable-pip-version-check", "-q",
                   "-r", str(BACKEND / "requirements.lock.txt"), "-d", str(tmp / "wheels")]
            if args.wheel_platform:
                cmd += ["--platform", args.wheel_platform, "--only-binary=:all:"]
            if args.wheel_python:
                cmd += ["--python-version", args.wheel_python, "--only-binary=:all:"]
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode != 0:
                raise AgilertoError("pip download failed (is the internet on?):\n" + (p.stdout + p.stderr)[-800:])
            for w in sorted((tmp / "wheels").iterdir()):
                files[f"wheels/{w.name}"] = w
            say(f"    {len(list((tmp / 'wheels').iterdir()))} files. They fit: {args.wheel_platform or 'THIS computer'}, "
                f"Python {args.wheel_python or '%d.%d' % sys.version_info[:2]}")
        manifest = "".join(f"{sha256_file(p)}  {rel}\n" for rel, p in sorted(files.items()))
        (tmp / "MANIFEST.sha256").write_text(manifest, encoding="utf-8")
        files["MANIFEST.sha256"] = tmp / "MANIFEST.sha256"
        say(f"Writing {zpath} ...")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, p in sorted(files.items()):
                z.write(p, f"{name}/{rel}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    (out_dir / f"{name}.zip.sha256").write_text(f"{sha256_file(zpath)}  {zpath.name}\n", encoding="utf-8")
    say(f"Done: {zpath}  ({zpath.stat().st_size / 1e6:.1f} MB, {len(files)} files)")
    say("On the other computer: unzip it, then double-click setup.bat (Windows) or run: python agilerto.py setup")
    return 0


def find_release_root(base: Path) -> Path:
    for cand in [base, *sorted(p for p in base.iterdir() if p.is_dir())]:
        if (cand / "agilerto.py").exists() and (cand / "backend" / "app").is_dir():
            return cand
    raise AgilertoError(f"{base} does not look like an Agilerto release (no agilerto.py and backend/app).")


def replace_program(src_root: Path, old_items: list[str], new_items: list[str]) -> None:
    for rel in new_items:
        s, d = src_root / rel, ROOT / rel
        if s.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            d.parent.mkdir(parents=True, exist_ok=True)
            tmp = d.with_name(d.name + ".new")
            shutil.copy2(s, tmp)
            os.replace(tmp, d)
    for rel in set(old_items) - set(new_items):             # a file the new release no longer has
        p = ROOT / rel
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)


def cmd_update(args) -> int:
    rollback = STATE / "rollback"
    require_stopped("update")
    if args.rollback:
        if not rollback.is_dir():
            raise AgilertoError("There is no previous version to go back to.")
        say("Putting the previous program version back ...")
        replace_program(rollback, program_items(ROOT), program_items(rollback))
        run_backend_py(["-c", "from app.db import init_db; init_db()"], check=False)
        say("Done. Your data was not touched.")
        return 0
    if not args.source:
        raise AgilertoError("Give the new release: python agilerto.py update agilerto-XXXX.zip   (or an unzipped folder)")
    src = Path(args.source)
    if not src.exists():
        raise AgilertoError(f"{src} not found.")
    tmp = None
    try:
        if src.is_file():
            if not zipfile.is_zipfile(src):
                raise AgilertoError(f"{src.name} is not a zip file.")
            tmp = Path(tempfile.mkdtemp(prefix="agilerto-update-"))
            with zipfile.ZipFile(src) as z:
                for n in z.namelist():
                    if n.startswith(("/", "\\")) or ".." in Path(n).parts:
                        raise AgilertoError("The zip contains an unsafe path. It was not used.")
                z.extractall(tmp)
            new_root = find_release_root(tmp)
        else:
            new_root = find_release_root(src.resolve())
        if new_root.resolve() == ROOT:
            raise AgilertoError("That is the folder Agilerto is already running from.")
        say(f"Checking the new release ({(new_root / 'VERSION').read_text().strip() if (new_root / 'VERSION').exists() else 'unknown version'}) ...")
        if (new_root / "MANIFEST.sha256").exists():
            bad = verify_manifest(new_root)
            if bad:
                raise AgilertoError("The new release is damaged or incomplete:\n  " + "\n  ".join(bad[:10]))
        else:
            say("  note: no checksums in this release, so it could not be verified")
        if not (new_root / "frontend/dist/index.html").exists() or not (new_root / "backend/app/main.py").exists():
            raise AgilertoError("The new release is missing the web page or the server code. Nothing was changed.")
        old_v, new_v = version(), (new_root / "VERSION").read_text().strip() if (new_root / "VERSION").exists() else "unknown"
        if old_v == new_v and not args.force:
            raise AgilertoError(f"Version {old_v} is already installed. Use --force to install it again.")

        if db_path().exists():
            say("Making a backup first ...")
            say(f"  {do_backup(reason='pre-update', keep=load_settings()['backup_keep']).name}")
        old_items, new_items = program_items(ROOT), program_items(new_root)
        old_req = sha256_file(BACKEND / "requirements.lock.txt") if (BACKEND / "requirements.lock.txt").exists() else ""
        new_req = sha256_file(new_root / "backend/requirements.lock.txt") if (new_root / "backend/requirements.lock.txt").exists() else ""

        shutil.rmtree(rollback, ignore_errors=True)
        rollback.mkdir(parents=True)
        for rel in old_items:                                # keep the old program so --rollback works
            s, d = ROOT / rel, rollback / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")) if s.is_dir() else shutil.copy2(s, d)
        say(f"Replacing the program ({old_v} -> {new_v}); your data, map, backups and settings are kept ...")
        try:
            replace_program(new_root, old_items, new_items)
            if (new_root / "wheels").is_dir() or old_req != new_req or args.reinstall:
                if not args.no_packages:
                    say("Updating Python packages ...")
                    install_packages((new_root / "wheels") if (new_root / "wheels").is_dir() else None)
            run_backend_py(["-c", "from app.db import init_db; init_db()"])
        except Exception:
            say("The update failed. Putting the previous version back ...")
            replace_program(rollback, program_items(ROOT), program_items(rollback))
            raise
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    say("Updated. Start it again:  python agilerto.py start")
    say("If something is wrong:  python agilerto.py update --rollback")
    return 0


# ---------------------------------------------------------------- autostart
def linux_unit(user: str | None) -> str:
    lines = ["[Unit]", "Description=Agilerto disaster information assistant", "After=network.target ollama.service",
             "Wants=ollama.service", "", "[Service]", f"WorkingDirectory={ROOT}",
             f"ExecStart={sys.executable} {ROOT / 'agilerto.py'} start", "Restart=always", "RestartSec=3"]
    if user:
        lines.append(f"User={user}")
    lines += ["", "[Install]", "WantedBy=" + ("multi-user.target" if user else "default.target"), ""]
    return "\n".join(lines)


def windows_startup_script() -> str:
    return "\r\n".join(["@echo off", f'cd /d "{ROOT}"', f'"{sys.executable}" agilerto.py start --background', ""])


def cmd_autostart(args) -> int:
    target = args.target_os or ("windows" if os.name == "nt" else "linux" if sys.platform.startswith("linux") else sys.platform)
    if target == "windows":
        startup = Path(os.environ.get("APPDATA", "~")).expanduser() / "Microsoft/Windows/Start Menu/Programs/Startup"
        script = startup / "Agilerto.cmd"
        if args.print_only:
            say(f"Would write {script}:\n{windows_startup_script()}")
            return 0
        if args.disable:
            script.unlink(missing_ok=True)
            say("Auto-start removed.")
        elif args.enable:
            startup.mkdir(parents=True, exist_ok=True)
            script.write_bytes(windows_startup_script().encode("utf-8"))
            say(f"Auto-start added: {script}")
            say("Agilerto will start when this Windows user logs in. For a computer that restarts by itself after a power cut,")
            say("set this user to log in automatically (see docs/DEPLOYMENT.md, 'Auto-login').")
        else:
            say("Auto-start is " + ("ON" if script.exists() else "OFF") + f"  ({script})")
        return 0
    if target == "linux":
        is_root = hasattr(os, "geteuid") and os.geteuid() == 0
        user = args.user or os.environ.get("SUDO_USER") or None
        if is_root:
            unit_path = Path("/etc/systemd/system/agilerto.service")
            text = linux_unit(user or "root")
        else:
            unit_path = Path.home() / ".config/systemd/user/agilerto.service"
            text = linux_unit(None)
        if args.print_only:
            say(f"Would write {unit_path}:\n{text}")
            return 0
        if args.disable:
            subprocess.run(["systemctl"] + ([] if is_root else ["--user"]) + ["disable", "--now", "agilerto"], capture_output=True)
            unit_path.unlink(missing_ok=True)
            say("Auto-start removed.")
        elif args.enable:
            if unit_path.exists() and str(ROOT) not in unit_path.read_text() and not args.force:
                raise AgilertoError(f"{unit_path} already exists for a different Agilerto folder (an earlier install?). "
                                    "Remove it first (sudo systemctl disable --now agilerto) or use --force.")
            unit_path.parent.mkdir(parents=True, exist_ok=True)
            unit_path.write_text(text)
            sc = ["systemctl"] + ([] if is_root else ["--user"])
            subprocess.run(sc + ["daemon-reload"], check=False)
            r = subprocess.run(sc + ["enable", "--now", "agilerto"], capture_output=True, text=True)
            if r.returncode != 0:
                raise AgilertoError("systemctl failed: " + r.stderr.strip())
            if not is_root:
                subprocess.run(["loginctl", "enable-linger", os.environ.get("USER", "")], capture_output=True)
                say("User service installed. If it does not start after a reboot, run once: sudo loginctl enable-linger $USER")
            say(f"Auto-start enabled ({unit_path}). Logs: journalctl {'--user ' if not is_root else ''}-u agilerto -f")
        else:
            r = subprocess.run(["systemctl"] + ([] if is_root else ["--user"]) + ["is-enabled", "agilerto"], capture_output=True, text=True)
            say("Auto-start is " + ("ON" if r.stdout.strip() == "enabled" else "OFF"))
        return 0
    raise AgilertoError(f"Auto-start is only built for Windows and Linux (this is {target}).")


# ---------------------------------------------------------------- command line
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="agilerto.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"Agilerto {version()}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("setup", help="first-time install")
    p.add_argument("--no-packages", action="store_true", help="skip installing Python packages")
    p.add_argument("--verify", action="store_true", help="check files against the release checksums even if already installed")
    p.add_argument("--port", type=int, help="save a different port in agilerto.json")
    p.set_defaults(fn=cmd_setup)

    p = sub.add_parser("start", help="run the server (restarts itself after a crash)")
    p.add_argument("--background", action="store_true", help="run without keeping this window open")
    p.add_argument("--local-only", action="store_true", help="accept connections from this computer only")
    p.add_argument("--port", type=int)
    p.add_argument("--supervise", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_start)

    sub.add_parser("stop", help="stop the server").set_defaults(fn=cmd_stop)
    sub.add_parser("check", help="health check").set_defaults(fn=cmd_check)

    p = sub.add_parser("backup", help="make a backup now")
    p.add_argument("--to", help="also copy it to this folder, e.g. a USB stick (E:\\ or /media/usb)")
    p.set_defaults(fn=cmd_backup)

    p = sub.add_parser("restore", help="restore a backup (checked first; current data is saved first)")
    p.add_argument("file", nargs="?", help="'latest', a file name in backups/, or a path")
    p.add_argument("--list", action="store_true")
    p.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    p.set_defaults(fn=cmd_restore)

    p = sub.add_parser("validate-data", help="check the CSV files")
    p.add_argument("--dir", help="check another folder (default: backend/data)")
    p.add_argument("--require-verified", action="store_true", help="treat verified=0 rows as errors (use before a real deployment)")
    p.set_defaults(fn=cmd_validate_data)

    p = sub.add_parser("update-data", help="preview/load edited CSV files from data-edit/")
    p.add_argument("--init", action="store_true", help="copy the current data into data-edit/ to edit")
    p.add_argument("--force", action="store_true")
    p.add_argument("--from", dest="source", help="folder with the edited CSV files (default: data-edit)")
    p.add_argument("--apply", action="store_true", help="really load the changes (default is a preview)")
    p.add_argument("--require-verified", action="store_true")
    p.set_defaults(fn=cmd_update_data)

    p = sub.add_parser("package", help="build a zip to install on another computer")
    p.add_argument("--out", help="folder for the zip (default: release/)")
    p.add_argument("--build", action="store_true", help="rebuild the web page first (needs Node.js)")
    p.add_argument("--wheels", action="store_true", help="include the Python packages so the target needs no internet")
    p.add_argument("--wheel-platform", help="packages for another system, e.g. win_amd64, manylinux2014_aarch64")
    p.add_argument("--wheel-python", help="Python version of the target, e.g. 3.12")
    p.add_argument("--with-tiles", action="store_true", help="include the offline map file")
    p.set_defaults(fn=cmd_package)

    p = sub.add_parser("update", help="install a new release over this one; data is kept")
    p.add_argument("source", nargs="?", help="the new release zip or unzipped folder")
    p.add_argument("--rollback", action="store_true", help="go back to the previous program version")
    p.add_argument("--force", action="store_true")
    p.add_argument("--reinstall", action="store_true", help="reinstall Python packages")
    p.add_argument("--no-packages", action="store_true")
    p.set_defaults(fn=cmd_update)

    p = sub.add_parser("autostart", help="start Agilerto when the computer starts")
    p.add_argument("--enable", action="store_true")
    p.add_argument("--disable", action="store_true")
    p.add_argument("--print", dest="print_only", action="store_true", help="show what would be written, change nothing")
    p.add_argument("--user", help="Linux: run the service as this user")
    p.add_argument("--force", action="store_true")
    p.add_argument("--target-os", choices=["windows", "linux"], help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_autostart)
    return ap


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")        # old Windows consoles cannot print every character
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args) or 0
    except AgilertoError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
