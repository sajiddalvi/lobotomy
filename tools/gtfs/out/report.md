# Conversion report

Feed: mumbai-suburban-rail-gtfs.zip. Generated 2026-12-25.

## weekday: 3111 trains, 493 KB
kept per line: C=870, H=612, TH=262, W=1367
dropped: fewer than 2 mapped stops=41, port line (not in Sajid's 4 lines)=50
trains with dep >= 24:00 (after midnight): 0

## saturday: 3114 trains, 493 KB
kept per line: C=870, H=612, TH=262, W=1370
dropped: fewer than 2 mapped stops=41, port line (not in Sajid's 4 lines)=50
trains with dep >= 24:00 (after midnight): 0

## sunday: 2933 trains, 466 KB
kept per line: C=870, H=612, TH=262, W=1189
dropped: fewer than 2 mapped stops=41, port line (not in Sajid's 4 lines)=50
trains with dep >= 24:00 (after midnight): 0

## Combined schedule-gtfs.json (weekday + weekend=Sunday): 958 KB

## Stations real trains call at that Sajid's lists do not have (weekday trips; count of trips skipping them)

- **W**: VTN Vaitarna (42); SAH Saphale (42); KLV Kelve Road (42); PLG Palghar (42); UOI Umroli (42); BOR Boisar (42); VGN Vangaon (42); DRD Dahanu Road (42)
- **C**: KOPR Kopar (434); THK Thakurli (368); VLDI Vithalwadi (224); ULNR Ulhasnagar (224); ABH Ambarnath (224); SHAD Shahad (152); ABY Ambivli (152); TLA Titwala (152); BUD Badlapur (148); KJT Karjat (88); KDV Khadavli (74); VSD Vasind (74); ASO Asangaon (74); VGI Vangani (70); SHLU Shelu (70); NRL Neral Junction (70); BVS Bhivpuri Road (70); ATG Atgaon (36); KE Khardi (36); OMB Umbermali (36); KSRA Kasara (36); THS Thansit (34); PDI Palasdhari (34); KLY Kelavli (34); DLV Dolavli (34); LWJ Lowjee (34); KHPI Khopoli (34)
- **H**: CHF Chunabhatti (428); MM Mahim Junction (198); ADH Andheri (112); JOS Jogeshwari (112); RMAR Ram Mandir (112)
- **TH**: DIGH Digha Gaon (262)

## Order problems: consecutive stops that run against Sajid's list order (weekday)

- **H**: VDLR -> GTBN (205 trips); GTBN -> VDLR (205 trips); PNVL -> KNDS (9 trips); KNDS -> MNQR (9 trips); MNQR -> KHAG (9 trips); KHAG -> BEPR (9 trips); BEPR -> SWDV (9 trips); SWDV -> NEU (9 trips)

## Code aliases applied (Sajid code -> feed code)

- BCT -> MMCT (Mumbai Central)
- SIN -> SION (Sion)
- VV -> VVH (Vidyavihar)
- KJMG -> KJRD (Kanjur Marg)
- SNPD -> SNCR (Sanpada)
- MNQR -> MANR (Mansarovar)

## Sajid LEDs never used by any train

- **H**: KCE, GTR_G
