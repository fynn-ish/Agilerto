# Deploying Agilerto

For the person installing Agilerto in a barangay hall, office or home. The goal: a computer that goes from nothing to a working system by following this guide, and keeps working after a reboot with no internet.

> Agilerto only informs. It does not predict disasters or decide evacuations. Keep the on-screen disclaimer and hotline bar.

Everything runs through one file, `agilerto.py`, that needs only Python (no `.exe` of ours). Windows users can double-click `setup.bat` and `start.bat`. All commands below are `python agilerto.py <command>` (on Windows you can write `py -3` instead of `python`).

| Command | What it does |
|---|---|
| `setup` | First-time install: packages, database |
| `start` / `start --background` / `stop` | Run the server. It restarts itself if it crashes |
| `check` | Health check: database, data files, map, AI, backups, disk, clock |
| `backup [--to E:\]` / `restore latest` | Backups (a daily one is automatic) |
| `validate-data` / `update-data` | Check and load edited CSV files (see `DATA_MAINTENANCE.md`) |
| `package` | Build one zip to carry to another computer |
| `update ZIP` / `update --rollback` | New program version, same data |
| `autostart --enable` | Start when the computer starts |

## 1. Plan the installation

**One device, or a hall server?** One laptop for one household or a demo needs no network. For a hall, one computer runs Agilerto and people's phones connect to it over WiFi (section 5).

**Which computer?** A Windows laptop or mini-PC is the easiest. A Raspberry Pi 5 works but answers more slowly and has no clock battery (section 6). The 3B AI models need roughly 4 GB of free RAM; a 7B model about 8 GB or more. These numbers are rough: before choosing a model, run `python backend/eval_chat.py` and `python backend/bench_chat.py` **on the actual computer** and read the answer times. The AI answers one question at a time, so several people asking together will wait in line. After 10 minutes idle the model unloads, so the first question after a quiet period is slow.

**Before real people use it:** the bundled hotlines and facilities are placeholders (`verified=0`). Replace them first (`DATA_MAINTENANCE.md`). The health check reminds you until every row is verified.

## 2. The installer's USB kit

Prepare this on a computer with internet. Everything the target needs travels on the stick, so the hall computer never needs internet.

- [ ] **Python 3.11 or newer** installer from python.org (64-bit). Tick "Add python.exe to PATH".
- [ ] **Ollama** installer from ollama.com, or Ollama's standalone download if your laptop blocks installers (check ollama.com for the current options).
- [ ] **The AI model folder**, pulled once with `ollama pull llama3.2:3b` and copied (section 4, step 5).
- [ ] **The Agilerto release zip**, built for the target (below), with its `.sha256` file.
- [ ] **A printed one-page quick start** (the Wi-Fi name and password, the address `http://<server-ip>:8000`, and "if it is stuck, restart the computer").
- [ ] **A cheap Wi-Fi router** and an Ethernet cable (section 5).

**Build the release** on any computer with the project, Node.js (to build the web page) and internet:

```
python agilerto.py package --with-tiles --wheels --wheel-platform win_amd64 --wheel-python 3.12
```

`--wheels` bundles the Python packages so the target needs no internet. `--wheel-platform` and `--wheel-python` must match the target (use `manylinux2014_aarch64` for a Raspberry Pi; match its Python version). `--with-tiles` adds the offline map from `backend/data/tiles/` (make it first with `python backend/get_tiles.py`). The zip appears in `release/`. Add `--build` to rebuild the web page first.

## 3. Install on Windows

1. Unzip the release to **`C:\Agilerto`**. Do not use Desktop, Documents or any OneDrive folder: cloud sync can damage the database.
2. Install Python, then double-click **`setup.bat`**. It checks the files against their checksums, installs the packages (from the bundle, no internet), checks your data files, and creates the database. If your security policy blocks the virtual-environment Python, it installs into a `libs` folder instead, and tells you so.
3. Install **Ollama**, then copy the model folder (step 5 below).
4. Run `python agilerto.py check` and read it. Everything marked `[FAIL]` must be fixed; `[WARN]` lines are explained on the line.
5. Double-click **`start.bat`**. Windows asks whether to allow Python through the firewall: tick **Private networks** and allow. Open `http://localhost:8000`.
6. `python agilerto.py autostart --enable` so it starts when the user logs in.

**Models without internet.** On a computer with internet run `ollama pull llama3.2:3b`. Copy Ollama's model folder to the target: on Windows it is `%USERPROFILE%\.ollama\models`, on a Linux service install `/usr/share/ollama/.ollama/models` (if your Ollama version stores models elsewhere, its documentation lists the current place). Restart Ollama and confirm with `ollama list`.

## 4. Install on Linux or a Raspberry Pi

```
sudo apt install python3 python3-venv     # if not installed
unzip agilerto-*.zip && cd agilerto-*
python3 agilerto.py setup
python3 agilerto.py start                 # test it, then Ctrl+C
python3 agilerto.py autostart --enable    # with sudo for a system service, without for a user service
```

Install Ollama from ollama.com and copy the model as above. The older `deploy/install.sh` (a system-wide install under `/opt`) and `deploy/build_release.sh` still work, but they use a different layout: `backup`, `update-data` and `update` are for the `agilerto.py` layout, so choose one.

## 5. Network for a hall (phones connecting)

**Use a cheap Wi-Fi router as an access point.** It needs no internet. Windows' built-in *Mobile hotspot* is not suitable: it shares an existing internet connection, so it may refuse to start in a hall with none.

1. Power the router. Connect the Agilerto computer to a router **LAN** port with a cable (or to its WiFi).
2. Open the router's admin page. Set a **Wi-Fi name and a strong password** (WPA2 or WPA3). Change the admin password.
3. Give the computer a **fixed address**: in the router, reserve an IP for the computer's address (DHCP reservation), for example `192.168.1.10`. A fixed address means the printed instructions never go stale.
4. Make sure **"AP isolation" / "client isolation"** is OFF. If it is on, phones cannot reach the computer.
5. On a phone: join the WiFi and open `http://192.168.1.10:8000`. Phones often say "no internet, stay connected?". People must choose to stay connected.
6. Print the Wi-Fi name, password and address, and a QR code of the address if you like.

Put the address in your quick-start sheet. `python agilerto.py start` prints the addresses it detects.

**Raspberry Pi without a router:** `deploy/setup_hotspot.sh` makes the Pi its own WiFi (needs NetworkManager; the Pi's WiFi chip then cannot also reach the internet).

**No HTTPS.** Phone browsers only allow the GPS button on `https://`, so over `http://<ip>:8000` GPS does not work and people use the place picker (already built in). Anyone on the WiFi can reach the app, so keep the WiFi password private. The server does not write GPS coordinates to its logs.

## 6. Power cuts and the clock

- **Start after power returns.** In the computer's BIOS/UEFI find "Restore on AC power loss" and set it to **Power on**. In Windows, set the user to log in automatically (Win+R, `netplwiz`, untick "Users must enter a user name and password"), because auto-start runs at login. Turn off sleep: `powercfg /change standby-timeout-ac 0`. Set Windows Update "active hours" so it does not restart during a disaster.
- **A laptop battery** works as a small UPS. For a mini-PC or Pi use a UPS or power bank if you can. Prefer an SSD to an SD card, which can corrupt after sudden power loss.
- **The clock matters.** Every "updated 5 minutes ago" label and the stale-data warnings depend on the computer's clock. Laptops and mini-PCs keep time on a battery. A **Raspberry Pi does not**: after a power cut with no internet its clock can be wrong. Add an RTC module (for example DS3231), or set the time by hand. `python agilerto.py check` compares the clock with the newest saved data and backups and reports `[FAIL] Clock` when it went backwards. It cannot know the true time offline, so also compare it with a phone.

## 7. Daily care

| Task | How |
|---|---|
| Is it healthy? | `python agilerto.py check` (also run it after any change) |
| Logs | `logs/agilerto.log` (the launcher), `logs/server.log` (the server). Old copies roll over automatically |
| Backups | Automatic once a day while the server runs, kept in `backups/` (the newest 30). Copy to a USB stick: `python agilerto.py backup --to E:\`. Questions typed by people are never included |
| Restore | `python agilerto.py stop`, then `python agilerto.py restore --list`, then `restore latest` (or a file name). The backup is verified first and your current data is saved before anything is replaced |
| Edit hotlines and facilities | `DATA_MAINTENANCE.md` |
| Change a setting | Edit `agilerto.json` (port, `ollama_model`, backup settings), then stop and start. Extra server settings go in its `"env"` section |
| New program version | `python agilerto.py stop`, `python agilerto.py update agilerto-NEW.zip`, then `start`. Your data, map, backups and settings are kept. `update --rollback` goes back |
| Change the port | `python agilerto.py start --port 8080`, or edit `agilerto.json` |
| Stop | `python agilerto.py stop` |

If the server crashes or stops answering for about a minute, it is restarted automatically and the event is written to `logs/agilerto.log`.

## 8. Acceptance test: do this before leaving the hall

With the internet **unplugged** (do not just turn off WiFi on the phone; remove the router's internet cable too):

1. `python agilerto.py check` shows no `[FAIL]`.
2. **Restart the computer.** Do not start anything by hand. Wait a few minutes.
3. From a phone on the hall WiFi, open the address. The home page loads and the badge says offline.
4. Find Help shows the map background (offline tiles) and facilities. Open the hotlines pop-up.
5. Ask the chatbot "What should I do during an earthquake?" and "Who won the basketball game?". The first gives a cited answer, the second says it has no information.
6. Ask "Should we evacuate now?". It declines and points to the hotlines.
7. Pull the power plug while it is running, plug it back in, wait. It comes back by itself and `check` still shows no `[FAIL]` (including the clock).
8. `python agilerto.py backup --to` the USB stick works.

If any step fails, see the table below, then `logs/`.

## 9. Troubleshooting

| Problem | What to do |
|---|---|
| `setup` says Python too old or missing | Install Python 3.11+ from python.org, tick "Add to PATH", open a new window |
| `setup`: pip could not install | The bundle does not fit this computer (different Windows/Linux, CPU type or Python version), or there is no internet and no bundle. Rebuild the zip with matching `--wheel-platform` and `--wheel-python` |
| `setup`: checksums do not match | The copy is incomplete or damaged. Copy the zip again (check the `.sha256`) |
| Setup stops on the data check | Open the CSV file at the line it names and fix it (`DATA_MAINTENANCE.md`) |
| "Port 8000 is already used" | Another program uses it. `python agilerto.py start --port 8001` |
| Phones cannot connect | Same WiFi? AP isolation off? Windows firewall allowed on Private? Correct address (`start` prints it)? Network set to Private in Windows |
| Map background is blank | No `.pmtiles` file in `backend/data/tiles/` (check shows it). Make one with `python backend/get_tiles.py` |
| Chat shows only saved records | Ollama not running or the model is not installed (`ollama list`). The check names which |
| First answer takes a minute | The model is loading after being idle. Use a smaller model, or ask one test question after boot |
| "Stale" labels everywhere | The computer has been offline a while, or its clock is wrong. Run `check` |
| It does not start after a power cut | Is auto-login on? BIOS "power on after AC loss"? `autostart` still enabled? See `logs/launcher.out` |
| Something broke after an update | `python agilerto.py update --rollback` |
| The database is damaged | `python agilerto.py restore latest` |

## 10. What has and has not been tested

Tested automatically on Linux without internet (`cd backend && python -m unittest tests.test_launcher`): setup (including installing from bundled packages into a virtual environment and into the `libs` fallback), the health check, data checking and loading with preview, backup and restore (including damaged and tampered backups), packaging with checksums, update and rollback that keep data, crash and hang recovery, clean stop followed by an immediate start, and starting again after the supervisor was killed without cleanup. The test run uses a small stand-in server, so the real web server and the AI are not part of it.

**Not tested here, so verify them on the real computers** (the acceptance test above covers most): the Windows Startup auto-start and auto-login, the Windows firewall prompt, whether your security policy blocks the virtual-environment Python, the Windows-specific process and lock code, a real power-cut reboot, phones on the router, the real AI and its speed on the hall computer, the real map download, packages built with `--wheel-platform` for another system, a Raspberry Pi, and systemd auto-start on Linux.

**Not included:** HTTPS, caching of the web page in the browser, and a Windows installer program. They need extra tools or certificates, and the place picker already covers the GPS limitation.
