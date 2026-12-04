# Keeping the hotlines and facilities correct

For volunteers and barangay staff. You do not need to be a programmer. You need Excel (or any spreadsheet program), and someone to run three short commands.

The chatbot answers **only** from what is in these files, and it names the source of every answer. A wrong phone number here becomes a wrong number on people's phones, so accuracy matters more than speed.

## The three files

They live in `backend/data/`. You never edit them there. You edit a copy (see "How to make a change").

| File | What it holds |
|---|---|
| `facilities.csv` | Hospitals, evacuation centers, fire stations and police stations, with map coordinates |
| `emergency_numbers.csv` | Hotlines: national, provincial and each city or municipality |
| `safety_guides.csv` | The safety advice shown on the Safety Guides page (change only from official sources) |

### Columns

**facilities.csv**

| Column | Meaning | Rules |
|---|---|---|
| `ref` | A unique code for this row | Never changed once created. Example: `batangas:hospital-batmc`. No spaces |
| `type` | What it is | Exactly one of: `hospital`, `evacuation_center`, `fire_station`, `police_station` |
| `name` | Official name | |
| `lat`, `lng` | Map position (latitude, longitude) | Numbers with a dot. Latitude comes first. For Batangas lat is about 13.4 to 14.2 and lng about 120.5 to 121.5 |
| `address` | Street, barangay, city | |
| `phone` | Contact number | May be empty |
| `capacity` | People an evacuation center can hold | A whole number, or empty |
| `source` | Where you got this and when | Required. See "Writing a source" |
| `verified` | 1 = checked against an official source, 0 = not checked | See "The verification rule" |

**emergency_numbers.csv:** `ref`, `agency`, `number` (required), `area` (for example `National`, `Batangas Province`, `Lipa City`), `notes`, `priority` (a whole number, lower shows first), `source`, `verified`.

**safety_guides.csv:** `ref`, `hazard` (for example earthquake), `phase` (`before`, `during` or `after`), `title`, `body`, `source`, `verified`.

## How to make a change

Do this on the Agilerto computer, in the Agilerto folder.

1. **Make an editing copy** (only the first time, or after a restore):
   `python agilerto.py update-data --init`
   This creates a folder `data-edit` with the three files.
2. **Edit in Excel.** Open the file from `data-edit`. Change, add or delete rows. Do not rename or reorder the header row.
3. **Save correctly.** Choose **Save As > CSV UTF-8 (Comma delimited) (\*.csv)**. Plain "CSV" can break names with letters like ñ. Keep the same file name. Say Yes if Excel warns about features not supported by CSV.
4. **Preview.** `python agilerto.py update-data`
   It checks every row and, if all is fine, lists what will be **added (+)**, **changed (~)** and **removed (-)**. Nothing has changed yet. If it prints an error, it names the file and line: fix that line and run it again.
5. **Look at the preview.** Is every line something you meant? A "removed" line deletes that place from the app.
6. **Apply.** `python agilerto.py update-data --apply`
   A backup is made first, then the new data is loaded. The running app uses it immediately; there is no restart.
7. **Look at the app.** Open Find Help, choose the place you edited, and check the new row appears (and the removed one does not).

If something looks wrong, go back: `python agilerto.py stop`, then `python agilerto.py restore latest`, then `python agilerto.py start`. `restore --list` shows every backup.

### Add a place

Add a new row at the bottom. Choose a new unique `ref`. Use the pattern `batangas:<type>-<short-name>`, for example `batangas:evac-lipa-central-school`. Fill in every column except the optional ones. Set `verified` to 0 until you have checked it.

### Change a place

Edit the cells of its row. **Leave the `ref` alone.** The ref is how Agilerto knows which row is which. If you change a ref, the old place is deleted and a new one is added, which loses nothing but looks like two changes in the preview.

### Remove a place

Delete the whole row. The preview shows it as "removed", and applying deletes it from the app.

### Getting coordinates

Open Google Maps or OpenStreetMap, find the building, right-click it, and click the numbers that appear: they look like `13.9411, 121.1631`. The **first** number is `lat`, the second is `lng`. The checker catches swapped numbers and numbers that fall outside Batangas.

## Writing a source

The `source` says where the information came from and when you checked it. It is shown to people. Be specific:

| Good | Not good |
|---|---|
| `Lipa City CDRRMO Facebook page, checked 2026-12-01` | `Facebook` |
| `Batangas PDRRMO directory (printed, given by Ms. Cruz), 2026-11-20` | `official` |
| `DOH hospital list, checked 2026-12-02; number confirmed by phone call` | `internet` |
| `OpenStreetMap, checked against LGU list 2026-12-03` | blank |

## The verification rule

`verified=1` means: **someone checked this entry against an official source, and the source column says which and when.** Nothing else qualifies.

- Official means the LGU or its disaster office (CDRRMO/MDRRMO), the PDRRMO, NDRRMC, DOH, PNP, BFP or the Red Cross, directly from them (their office, official page, or a call to a number you got from them).
- For hotlines, **call the number** or message it at least once before marking it verified, if you can.
- Anything copied from OpenStreetMap, a news article, a forwarded message or someone's memory stays `verified=0` until checked.
- Unverified rows still appear in the app, and the chatbot says "this record is not yet verified". Rows named SAMPLE are placeholders: replace them, do not verify them.
- Before the system is handed to real users, run `python agilerto.py validate-data --require-verified`. It lists every row that is still unverified. The goal is none.

## Reviewing on a schedule

Phone numbers and shelters change, often after a disaster. Put these in someone's calendar:

| How often | What to check |
|---|---|
| Every month | Call or message the local hotlines (CDRRMO/MDRRMO, police, fire). Fix wrong numbers right away |
| Every 3 months | Evacuation center list and capacities with each MDRRMO. Hospital contact numbers |
| Before the typhoon season (May to June) | Everything above, plus a full test of the system (`DEPLOYMENT.md`, "Acceptance test") |
| After any typhoon, quake, or announcement from an LGU | The affected places: closed or damaged centers, changed numbers |
| Every year | Safety guide wording against the latest official guidance. Read through `check` output and the logs |

Write the date you reviewed a row into its `source` (`... re-checked 2027-03-01`). Keep the finished CSV files from each review somewhere safe: `python agilerto.py backup --to E:\` also saves them.

## Using the collection sheets

The `facilities_TO_FILL.csv` and `emergency_numbers_TO_FILL.csv` sheets list the places and agencies to collect. Fill them in (all columns, with real sources), delete any row you cannot fill, then copy the finished rows into the files in `data-edit` below the header. The preview refuses rows with blank coordinates or numbers, or with placeholder text still in the name.

## Rows from OpenStreetMap

If a technician ran `python backend/import_osm.py`, those facilities have refs starting with `osm:` and exist only in the database, not in the CSV files. `update-data` never deletes them. To manage one yourself, copy its details into `facilities.csv` with your own `ref`, check it, and (with the technician) remove the OSM row. Backups include the database, so they are saved too.

## Error messages you may see

| Message | Fix |
|---|---|
| `the file is not saved as UTF-8` | Re-save in Excel as **CSV UTF-8 (Comma delimited)** |
| `columns are separated by semicolons` | Same: choose **CSV UTF-8 (Comma delimited)** (some Excel language settings save semicolons) |
| `missing column(s): ...` | The header row was changed or deleted. Copy it from the original file |
| `lat and lng look swapped` | Swap the two numbers. Latitude (about 13.9) goes in `lat` |
| `lat '13,94' is not a number` | Use a dot, not a comma: `13.94` |
| `coordinates are outside the Philippines` | A missing minus sign or digit. Check the numbers on the map |
| `coordinates are outside Batangas` (warning) | Fine only if the place really is outside Batangas |
| `lat is blank` / `number is blank` | Fill it in from the official source, or delete the row |
| `source is empty` | Write where it came from and the date |
| `ref ... is already used on line N` | Two rows have the same ref. Give one a new ref, or delete the duplicate |
| `looks like a duplicate of line N` (warning) | The same place twice. Delete one |
| `marked verified=1 but still looks like a sample or placeholder row` | Replace the placeholder text, or set `verified` to 0 |
| `has N values but the header has M` | A comma inside text without quotes. Re-save from Excel, which adds the quotes for you |
| `verified must be 0 or 1` | Only the digits 0 or 1 |
