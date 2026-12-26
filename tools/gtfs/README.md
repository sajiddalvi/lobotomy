<!-- AI INSTRUCTIONS
CONTEXT: Proposal branch (gtfs-converter) for github.com/sajiddalvi/lobotomy. Tools that turn the community Mumbai Suburban Rail GTFS feed (built from the railways' public timetable PDFs) into the schedule.json shape used by host/ and the board. Nothing outside tools/gtfs/ is changed.
CONSTRAINTS: Do not edit host/ or board/ from here; report differences from host/schedule.json "st" instead of silently fixing them. Keep the data credits in ATTRIBUTION.md: the feed, OpenStreetMap coordinates (ODbL) and Wikipedia-derived names (CC BY-SA) are share-alike/attribution data. Never commit the feed zip, railway PDFs, or MQTT credentials. Python stdlib only; run with python3 -I.
TESTING: cd tools/gtfs; python3 -I convert.py; read out/report.md. Sanity: about 190 trains active at 09:00 on a weekday; all stop offsets non-negative; then python3 -I build_map.py.
STYLE: plain and short.
-->

# tools/gtfs: real timetable -> schedule.json

## Use
1. Download `release/mumbai-suburban-rail-gtfs.zip` from https://github.com/TracksideTransport/Mumbai-Suburban-Rail-GTFS into `tools/gtfs/data/` (tested with msr-20261128.6; the zip is git-ignored).
2. `python3 -I convert.py` writes `out/schedule-weekday.json`, `-saturday.json`, `-sunday.json`, `out/schedule-gtfs.json` and `out/report.md`.
   - `schedule-gtfs.json` has the same top-level shape as `host/schedule.json`: `{"v","st","weekday":[...],"weekend":[...]}`. "weekend" is the Sunday service (Saturday is almost identical to weekday in the feed).
   - It is about 960 KB against 306 KB for the current file, so check it against the ESP32 flash partition. A compact form (pattern table plus departure list) is possible.
3. `python3 -I build_map.py` writes `out/map/stations_led_map.csv` (one row per LED slot: line, code, name, lat/lon, proposed LED numbers) and two SVG drawings (LED chains, geographic).

`convert.py` keeps `host/schedule.json`'s station lists and indexes, so existing LED numbers stay valid; stops with no LED are skipped (fast trains skip LEDs). It does not touch `host/`.

## What the data is
Real stop times from the railways' own public timetable PDFs (Western PTT 79 w.e.f. 01.09.2026, Harbour revised w.e.f. 01.05.2026, Central Main line w.e.f. 05.10.2024, Trans-Harbour w.e.f. 13.01.2024, Port line w.e.f. 15.12.2025). Checked: the PDFs on the cr/wr sites are byte-identical to the ones the feed was built from. The Central Main and Trans-Harbour sheets are the newest the railways publish. No holidays or day-to-day changes; no real-time data (none is published).

## Findings against the current station lists (see out/report.md)
- Codes: checked against Indian Railways NTES (enquiry.indianrail.gov.in/mntes station lookup, by hand, 2026-12-25). Current codes: Mumbai Central MMCT (BCT no longer matches), Sion SION, Kanjur Marg KJRD (KJMG no longer matches), Vidyavihar VVH (VV is Valivade), Sanpada SNCR, Mansarovar MANR. `convert.py` maps the old codes (`ALIAS`).
- Missing stations: Kopar and Thakurli (Central), Chunabhatti (Harbour), Digha Gaon (Trans-Harbour), and the Western stops past Virar and Central beyond Kalyan (Kasara and Khopoli branches).
- Harbour: GTBN and VDLR are in the wrong order (real order VDLR then GTBN). KCE is only on the Goregaon branch. The `_G` set has GTR_G where the real branch stops at Mahim, and lacks Andheri, Jogeshwari and Ram Mandir.
- Port line (Nerul to Uran, incl. Targhar and Kharkopar) is not in the four lines. It is in `stations_led_map.csv` as line `P`.
- Times run past midnight (arrivals up to about 25:40), and the publisher needs a day-type switch.

## LED load (weekday, real schedule)
Peak about 204 trains running (139 distinct LEDs lit, since trains at the same station and direction share an LED); average about 118 lit through the day. At 4 mA that is about 550 mA at peak.

## Proposed LED map
`out/map/stations_led_map.csv`: 150 slots (W 37, C 51, H 35, TH 17, P 10) = 300 LEDs, 123 unique stations. UP LED = 2 x slot, DOWN LED = 2 x slot + 1 is a placeholder numbering.

## Change log
- 2026-12-25: added (proposal branch).
