# Deploying Agilerto

This guide takes Agilerto from your development laptop to a device that runs by itself: it starts at boot, serves the app to phones over WiFi, and keeps working with no internet.

> Agilerto only informs. It does not predict disasters or decide evacuations. Keep the on-screen disclaimer and hotline bar in any deployment.

## 1. Pick a setup

| | **A. Single device** | **B. Local server** |
|---|---|---|
| What | One laptop runs everything. The person uses its own browser. | A small computer (mini-PC, Raspberry Pi 5) sits in a barangay hall. Phones join its WiFi and open the app. |
| Network | None needed after setup | Device creates its own WiFi (`deploy/setup_hotspot.sh`), or joins the hall's router |
| Good for | Demo, defense, one household | Many phones at once |

The AI answers one question at a time (`MAX_CONCURRENT_LLM = 1`), so a busy server queues questions. Plan for the slowest answer, not the average.

**Hardware.** The 3B models need roughly 4 GB of free RAM; a 7B model needs about 8 GB or more. These are rough numbers. Before you commit to hardware or a model, run `python eval_chat.py` and `python bench_chat.py` **on the target device** and read the answer times. A Raspberry Pi without a GPU will be noticeably slower than a laptop. After 10 minutes idle the model unloads, so the first question after a quiet period is slow while it reloads.

**Power and storage.** Use a UPS or power bank if you can. On a Raspberry Pi prefer an SSD to an SD card, because SD cards wear out and corrupt on sudden power loss. The database is rebuildable (see Backups), so the risk is downtime, not lost data.

**Clock.** A Raspberry Pi has no battery clock. With no internet after a power cut, its clock can be wrong, and every "as of" time and "stale" label in Agilerto depends on that clock. Add a small RTC module (for example DS3231), or set the time by hand (`sudo timedatectl set-time "2026-12-01 14:30:00"` after `sudo timedatectl set-ntp false`) whenever the device boots offline.

## 2. Before you deploy: data checklist

The bundled CSV rows are **placeholders** marked `verified=0`. Do not hand this to real people until:

- [ ] Facilities replaced with real data: `python import_osm.py --replace-samples`, plus your MDRRMO's official evacuation center list added to `data/facilities.csv`
- [ ] Every hotline and safety guide checked against official sources, then set to `verified=1`
- [ ] `CRISIS_LINES` in `app/config.py` confirmed at doh.gov.ph (these numbers can change)
- [ ] Offline map file made (`python get_tiles.py --dry-run`, then without `--dry-run`)
- [ ] Model chosen by testing Tagalog and Taglish questions on the target device (`python eval_chat.py`)

## 3. Build a release (on a computer with internet)

```bash
cd agilerto
./deploy/build_release.sh              # add --wheels for offline installs on a matching device
```

On Windows run this in Git Bash, or build on any Linux machine. The script builds the frontend, then writes `release/agilerto-<version>.tar.gz`. It includes the backend, the built frontend, the install scripts and any `.pmtiles` file from `backend/data/tiles/`. It leaves out `.venv`, `node_modules`, your local database and test output.

Copy the archive to the device by USB drive or `scp`. Check the `.sha256` file if you like.

**Fully offline installs.** Use `--wheels` so the Python packages travel with the release. The device must match the build computer (same OS, CPU type, Python minor version). Building on the same kind of device is the safest way. The AI model needs its own step, in section 7.

## 4. Install on Linux (Raspberry Pi OS, Debian, Ubuntu)

```bash
tar xzf agilerto-<version>.tar.gz
cd agilerto-<version>
sudo ./deploy/install.sh --install-ollama --model llama3.2:3b
```

Leave out `--install-ollama` if Ollama is already installed or you are offline. Other options: `--port 80`, `--skip-ai`, `--skip-refresh`.

The installer, in order: checks Python 3.11+ and SQLite FTS5, creates a locked-down `agilerto` user, copies the program to `/opt/agilerto`, builds a virtual environment, writes `/etc/agilerto/agilerto.env` (first time only), copies map tiles to `/var/lib/agilerto/tiles`, loads the saved data, fetches live data if the internet is up, pulls the AI model if the internet is up, then installs and starts the `agilerto` systemd service. It ends by printing the addresses and whether the data, map and AI are ready.

| What | Where |
|---|---|
| Program | `/opt/agilerto` (read-only to the service) |
| Database and tiles | `/var/lib/agilerto` |
| Settings | `/etc/agilerto/agilerto.env` |
| Service | `agilerto.service` |

Open `http://<device-ip>:8000` from a phone on the same network.

## 5. Make the device its own WiFi (local server setup)

```bash
sudo ./deploy/setup_hotspot.sh --ssid Agilerto
```

This needs NetworkManager. It creates a hotspot that starts at every boot and prints the password (random unless you pass `--password`). Phones then open `http://10.42.0.1:8000`. Print the network name, password and address and post them in the room.

Things to know:

- The WiFi chip becomes the access point, so it cannot also reach the internet. Plug in Ethernet if the device should refresh data.
- Phones often warn "no internet, stay connected?". People must tap to stay connected, otherwise the phone drops back to mobile data.
- Without NetworkManager (for example Ubuntu Server with netplan), set up an access point with `hostapd` and `dnsmasq` instead. Agilerto only needs the phone to reach the device's IP and port.

## 6. Install on Windows (single device)

In PowerShell, from the release or project folder:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1 -Firewall -Autostart
```

Run as Administrator for `-Firewall` (private networks only) and `-Autostart` (starts when you log in). Then start it with `deploy\windows\run.ps1` and open `http://localhost:8000`. Install Ollama from ollama.com and run `ollama pull llama3.2:3b`. To let phones connect, turn on Windows **Mobile hotspot** and use the address the installer prints.

The Windows scripts were written alongside the Linux ones but have had less testing. Run the checks in section 8 after installing.

## 7. Models without internet

Pull the model once on a computer with internet (`ollama pull llama3.2:3b`), then copy Ollama's model folder to the device:

- Linux service install: `/usr/share/ollama/.ollama/models`
- Per-user install (Windows, macOS, Linux desktop): `~/.ollama/models` (Windows: `%USERPROFILE%\.ollama\models`)

Copy the contents into the same folder on the device, fix ownership (`sudo chown -R ollama:ollama /usr/share/ollama/.ollama`), restart Ollama (`sudo systemctl restart ollama`), then check `ollama list`. If your Ollama version stores models elsewhere, `ollama --help` and the Ollama docs list the current location.

## 8. Verify

1. Service is up: `systemctl status agilerto` and `curl http://localhost:8000/api/health`
2. Open the app once while online. Under **Find Help**, the map status should say **Offline map ready (PMTiles)**.
3. Unit tests (no internet or Ollama needed, they use scratch databases):
   ```bash
   cd /opt/agilerto/backend
   sudo -u agilerto /opt/agilerto/venv/bin/python -m unittest tests.test_ingest tests.test_news_advisories tests.test_rag tests.test_guardrails tests.test_offline
   ```
4. **Unplug the internet**, then run `python offline_check.py --url http://localhost:8000` and go through `backend/docs/OFFLINE_TEST_PLAN.md` (section B).
5. Source failures: set a source URL to a dead address in the settings file, for example `GDACS_URL=http://127.0.0.1:9/`, restart, and confirm the Updates page marks that source as failing while everything else works. Remove the line afterwards.
6. Hallucination check: ask something with no data ("Who won the basketball game?"). The answer must be "I don't have that information in my saved data".
7. Reboot the device and confirm Agilerto comes back by itself, with the internet still unplugged.

## 9. Running it

| Task | Command |
|---|---|
| Status, logs | `systemctl status agilerto` · `journalctl -u agilerto -f` |
| Restart after editing settings | `sudo systemctl restart agilerto` |
| Change AI model | `sudo ./deploy/install.sh --model qwen2.5:3b` (or edit `OLLAMA_MODEL`, restart) |
| Refresh data now | The **Refresh now** button, or `sudo -u agilerto bash -c 'set -a; . /etc/agilerto/agilerto.env; cd /opt/agilerto/backend; /opt/agilerto/venv/bin/python refresh.py --force --show'` |
| Update to a new release | Copy the new release over, run `sudo ./deploy/install.sh` from it. Settings and the database are kept. |
| Add a map file | Put the `.pmtiles` file in `/var/lib/agilerto/tiles/` and restart |
| Uninstall | `sudo systemctl disable --now agilerto && sudo rm -rf /etc/systemd/system/agilerto.service /opt/agilerto /etc/agilerto` (add `/var/lib/agilerto` to also delete data) |

**Updating data files.** The installer re-runs `seed.py` on every update, which loads `facilities.csv`, `emergency_numbers.csv` and `safety_guides.csv` from the release. Edit those CSVs in your project and build a new release. Do not edit them only on the device: the next update replaces them. Rows are matched by `ref`, so removing a row from a CSV does not delete it from an existing database. To start clean, stop the service and delete `/var/lib/agilerto/disaster.db*`, then run the installer again.

**Backups.** Live data (weather, news) re-downloads itself and the static data comes from the CSVs, so the database can always be rebuilt. Back up your CSV files, the `.pmtiles` file and `/etc/agilerto/agilerto.env`.

## 10. Known limits of this deployment

- **No HTTPS.** Browsers only allow the GPS button on `https://` or `localhost`. Over plain `http://<ip>:8000` on a phone, GPS will not work and people use the place picker (already built in). Adding HTTPS means a local certificate authority installed on every phone, which is usually not worth it.
- **No login.** Anyone on the same WiFi can use the app. That is intended for a public information tool. Use a WiFi password if you want to limit who can join.
- **Location privacy.** The service runs with `--no-access-log` so coordinates in URLs are not written to the system log.
- **One worker.** Do not raise `--workers`. The refresh scheduler and rate limiter live inside the process, and extra workers would each fetch data and count questions separately.
- **Scraped sources can break.** News and PAGASA pages change. The app keeps the last good data and labels its age. Check `refresh.py --force` output now and then while online.

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| Installer says Python too old | Need 3.11+. Raspberry Pi OS Bookworm and Ubuntu 24.04 have it. |
| `pip` fails during install | No internet and no bundled wheels. Connect once, or rebuild the release with `--wheels` on a matching device. |
| Service does not start | `journalctl -u agilerto -n 50`. Look for a port already in use (change `PORT`) or a missing file. |
| Phones cannot connect | Same WiFi? Firewall (`sudo ufw allow 8000/tcp` if ufw is on)? `HOST=0.0.0.0` in the settings? |
| Map background is grey | No `.pmtiles` in `/var/lib/agilerto/tiles/`, or an old Protomaps schema. Check `curl localhost:8000/api/tiles/info`. |
| Badge says **AI not ready** | `systemctl status ollama`, `ollama list`, and `OLLAMA_MODEL` matches an installed model. |
| First answer takes a minute | The model is loading after idle. Raise `OLLAMA_TIMEOUT`, use a smaller model, or send a test question after boot. |
| "Stale" labels everywhere | Device has been offline a while, or its clock is wrong. Check `date`. |
| Times are wrong after power cut | Raspberry Pi has no clock battery. See section 1, "Clock". |
