# Agilerto

**An offline-first disaster information assistant for Batangas and Calabarzon, Philippines.**

Agilerto shows the nearest hospitals, evacuation centers, fire stations, and police stations, plus weather, earthquakes, advisories, news headlines, and emergency hotlines. A local AI assistant answers questions in English, Tagalog, or Taglish using **only saved data**, and cites every source. Everything is stored locally and labeled with its source and age, so it keeps working when the internet goes down.

> **Safety notice:** Agilerto is an information tool. It does **not** predict disasters or tell anyone whether to evacuate. In an emergency, call **911** and follow your local DRRMO, NDRRMC, PAGASA, and PHIVOLCS.

## Features

- **Offline-first:** the map (local PMTiles), hotlines, safety guides, and AI all run from local files, SQLite, and Ollama.
- **Honest about freshness:** every card shows its source and fetch time. Old data is labeled stale, and an Online/Offline badge shows the sync state.
- **Live information:** weather, earthquakes, advisories (GDACS alerts and the PAGASA cyclone bulletin), and news headlines (GDELT and Philippine RSS feeds). Each source fails on its own, and old data is kept.
- **Cited answers:** the assistant uses only retrieved records, shows numbered citations, and checks every answer in code before showing it.
- **Safety guardrails:** emergencies get hotlines and the nearest help immediately. Evacuation and prediction questions are refused politely. Chat is rate limited per client.
- **Phone-friendly portal:** Home, Find Help, Updates, Safety Guides, and an Emergency Hotlines pop-up, with GPS or municipality selection and a search radius up to 50 km.
- **Easy to maintain:** volunteers can edit hotlines and facilities in Excel, preview the changes, and apply them with backups made automatically.

## Status

| Step | Scope | Status |
|---|---|---|
| 0 to 1 | Schema, seed data, facilities API, map | Done |
| 2 | Weather and earthquake ingestion | Done |
| 3 | AI chat with citations, guardrails, status badge | Done |
| 4 | News and advisory ingestion | Done |
| 5 | Offline map tiles (PMTiles), stronger guardrails, offline tests | Done |
| UI | Civic portal redesign | Done |
| 6 | Launcher, packaging, backups, deployment guide | Built; needs testing on the target computers |

## Quick start (development)

Requires Python 3.11+, Node.js 20.19+, and [Ollama](https://ollama.com/download).

```bash
# Terminal 1: backend
cd agilerto/backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python seed.py                     # load saved data
python refresh.py                  # fetch weather, quakes, advisories, news (needs internet)
python get_tiles.py                # optional: download the offline map for your area
python -m uvicorn app.main:app --port 8000

# Terminal 2: frontend
cd agilerto/frontend
npm install
npm run dev                        # http://localhost:5173

# One time: the local AI
ollama pull llama3.2:3b
```

For a single-server setup, run `npm run build` in `frontend`, then start the backend with `--host 0.0.0.0`. Phones on the same WiFi can open `http://<computer-ip>:8000`.

## Deploy to a device

Everything runs through one launcher, `agilerto.py`, which needs only Python (no `.exe`). On Windows, double-click `setup.bat`, then `start.bat`.

```bash
cd agilerto
python agilerto.py package --with-tiles --wheels --wheel-platform win_amd64 --wheel-python 3.12   # build the zip
# on the target computer, after unzipping:
python agilerto.py setup            # packages + database (checks the release checksums)
python agilerto.py check            # health check
python agilerto.py start            # restarts itself if it crashes
python agilerto.py autostart --enable
```

Other commands: `stop`, `backup`, `restore`, `validate-data`, `update-data`, `update`. A daily backup runs automatically while the server is up.

Guides:
- [`agilerto/docs/DEPLOYMENT.md`](agilerto/docs/DEPLOYMENT.md): USB kit, install, hall WiFi, power cuts, acceptance test, troubleshooting.
- [`agilerto/docs/DATA_MAINTENANCE.md`](agilerto/docs/DATA_MAINTENANCE.md): for volunteers who edit hotlines and facilities in Excel.

## How it works

1. `seed.py` loads facilities, hotlines, and safety guides from CSV into SQLite (the offline backbone).
2. While online, a scheduler fetches weather (Open-Meteo), earthquakes (USGS), advisories (GDACS, PAGASA bulletin page), and news (GDELT, RSS) every 15 minutes. On failure, old data is kept and the error is recorded per source.
3. The API reads only from SQLite, and the map tiles are served from a local file, so everything works offline.
4. For chat, plain-code safety checks run first, then retrieval, then the local AI, then an answer check. If the check fails or Ollama is down, the saved records are shown instead.

## Project structure

```
agilerto/
├── agilerto.py  setup.bat  start.bat     launcher: setup, start, check, backup, update
├── backend/
│   ├── app/            FastAPI app: routes, ingest (weather, quakes, advisories, news), rag, tiles
│   ├── data/           facilities.csv, emergency_numbers.csv, safety_guides.csv, tiles/
│   ├── tests/          ingest, rag, news and advisories, guardrails, offline, launcher
│   ├── tools/          map tile helpers and offline end-to-end script
│   ├── schema.sql
│   └── seed.py  import_osm.py  refresh.py  get_tiles.py  eval_chat.py  bench_chat.py  offline_check.py
├── frontend/           React + Tailwind + Leaflet / protomaps-leaflet (Vite)
├── deploy/             Linux installer, systemd service, hotspot setup
└── docs/               DEPLOYMENT.md, DATA_MAINTENANCE.md
```

## API

| Endpoint | Description |
|---|---|
| `GET /api/dashboard?lat=&lng=` | Nearest weather, quakes, advisories, news, and source freshness |
| `GET /api/facilities?lat=&lng=&radius_km=&type=` | Facilities nearest-first |
| `GET /api/emergency-numbers` | Hotlines |
| `GET /api/safety-guides?hazard=` | Safety guides |
| `POST /api/chat` | Ask the assistant: `{question, lat, lng}` |
| `GET /api/status` | Online state and last sync per source |
| `GET /api/ai/status` | Whether Ollama and the model are ready |

Interactive docs are at `/docs`.

## Configuration

Development settings are in `backend/app/config.py`. On a deployed device, edit `agilerto.json` (port, model, backups), then stop and start. The most useful environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_MODEL` | `llama3.2:3b` | Model to use (try `qwen2.5:3b`) |
| `REFRESH_MINUTES` | `15` | Time between refreshes |
| `DISASTER_DB` | `backend/data/disaster.db` | SQLite file path |

## Replace the sample data

The bundled CSV data is marked `verified=0` and is not approved for operational deployment; some facility rows are placeholders. Before real use:
The bundled CSV rows are **placeholders** marked `verified=0`. Before real use, follow [`DATA_MAINTENANCE.md`](agilerto/docs/DATA_MAINTENANCE.md):

1. Optionally run `python import_osm.py --replace-samples` for a starting set of real facilities.
2. Add the official evacuation center list and hotlines from your MDRRMO for each city or municipality you cover. Facilities outside Batangas City are still samples.
3. Preview and apply edits with `python agilerto.py update-data` and `--apply`.
4. Set `verified=1` only after checking an official source. `python agilerto.py validate-data --require-verified` lists what is left.

## Data coverage and verification

Not all data in the repository is verified. Check the `verified` column before relying on a record.

| Data | Coverage | Status |
|---|---|---|
| Facilities in Batangas City | Researched and checked against official sources | Verified only where `verified=1` and the `source` names who checked it and when |
| Facilities outside Batangas City | **Sample data** | Placeholders. Do not rely on them. Replace before real use |
| Emergency hotlines | Collected from official sources | **Unverified until someone calls each number** |

**Verifying a hotline.** Call or message the number and confirm that it reaches the named agency. Only then set `verified=1`, and write what you did in the `source` column, for example `Called by <name>, answered by Batangas City CDRRMO, <date>`. Numbers copied from a website, a news article, or a forwarded message stay `verified=0` until someone has called them.

Unverified records still appear in the app, labeled as unverified, and the chat assistant says so when it cites one. See [`DATA_MAINTENANCE.md`](agilerto/docs/DATA_MAINTENANCE.md) for the full verification rule.

## Testing

```bash
cd agilerto/backend
python -m unittest tests.test_ingest tests.test_rag tests.test_news_advisories tests.test_guardrails tests.test_offline tests.test_launcher -v
python eval_chat.py        # tries your real model on sample questions
python bench_chat.py       # measures answer times on this computer
```

The unit tests need no internet or Ollama. After deploying, run the acceptance test in `DEPLOYMENT.md` with the internet unplugged.

## Troubleshooting

| Problem | Fix |
|---|---|
| `uvicorn` not recognized or blocked | Activate the venv, or run `python -m uvicorn ...` |
| "Port 8000 is already used" | Stop the old server, or use `--port 8001` |
| Badge says **AI not ready** | Start Ollama and check `ollama list` |
| "No information" for weather, quakes, or news | Run `python refresh.py` while online |
| Map background is blank | No `.pmtiles` file in `backend/data/tiles/`. Run `python get_tiles.py` |
| GPS button does nothing | GPS needs HTTPS or localhost. Use the place picker. |
| Anything on a deployed device | Run `python agilerto.py check` and read `logs/` |

## Known limitations

- Only some facilities in Batangas City are verified. Facilities outside Batangas City are sample data.
- Emergency hotlines are unverified until each number has been called and confirmed.
- Each question is answered alone, with no conversation memory.
- Advisories cover GDACS and the PAGASA cyclone bulletin page only. Local LGU and NDRRMC advisories are not included.
- PAGASA publishes no data feed, so its page is read directly and may break if the layout changes. For an active bulletin, only a link is saved.
- Weather is model data, not an official PAGASA forecast.
- Earthquake data comes from USGS, which can miss or delay small local events.
- Answers can be slow on laptops without a GPU.
- The deployment steps for Windows (auto-start, firewall, power-cut recovery), Raspberry Pi, and the real AI speed have not been tested on the target computers yet.

## Contributing

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat(backend): ...`). Run the tests and `npm run build` before pushing. Don't commit `.venv/`, `node_modules/`, `dist/`, `disaster.db`, `.pmtiles` files, `agilerto.json`, `backups/`, `logs/`, `data-edit/`, or `release/`. Mark data `verified=1` only after checking an official source. Keep the scope: no predictions and no evacuation advice.

## Acknowledgments

Map data &copy; [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. Weather from [Open-Meteo](https://open-meteo.com/). Earthquakes from [USGS](https://earthquake.usgs.gov/). Alerts from [GDACS](https://www.gdacs.org/), news from [GDELT](https://www.gdeltproject.org/) and Philippine news feeds. Local models via [Ollama](https://ollama.com/).
