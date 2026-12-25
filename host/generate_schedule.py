import json
from datetime import datetime

STATIONS = {
    "W": [
        "CCG", "MEL", "CYR", "GTR", "BCT", "MX", "PL", "PBHD", "DDR", "MRU",
        "MM", "BA", "KHAR", "STC", "VLP", "ADH", "JOS", "RMAR", "GMN", "MDD",
        "KILE", "BVI", "DIC", "MIRA", "BYR", "NIG", "BSR", "NSP", "VR"
    ],
    "C": [
        "CSMT", "MSD", "SNRD", "BY", "CHG", "CRD", "PR", "DR", "MTN", "SIN",
        "CLA", "VV", "GC", "VK", "KJMG", "BND", "NHU", "MLND", "TNA", "KLVA",
        "MBQ", "DIVA", "DI", "KYN"
    ],
    "H": [
        "CSMT", "MSD", "SNRD", "DKRD", "RRD", "CTGN", "SVE", "GTBN", "VDLR", "KCE",
        "CLA", "TKNG", "CMBR", "GV", "MNKD", "VSH", "SNPD", "JNJ", "NEU", "SWDV",
        "BEPR", "KHAG", "MNQR", "KNDS", "PNVL",
        "KCE_G", "GTR_G", "BA_G", "KHAR_G", "STC_G", "VLP_G", "GMN_G"
    ],
    "TH": [
        "TNA", "AIRL", "RABE", "GNSL", "KPHN", "TUH", "SNPD", "VSH",
        "JNJ", "NEU", "SWDV", "BEPR", "KHAG", "MNQR", "KNDS", "PNVL"
    ],
}

# Average minutes between consecutive stops (simplified)
LINE_STEP_MINS = {"W": 3, "C": 3, "H": 3, "TH": 4}

def is_peak(minute_of_day):
    # Morning peak: 07:30-11:00, Evening peak: 17:00-21:00
    return (450 <= minute_of_day <= 660) or (1020 <= minute_of_day <= 1260)

def generate_trains(weekend=False):
    trains = []
    start_min = 300 if weekend else 240   # 05:00 IST on weekends, 04:00 IST on weekdays
    end_min = 1430                        # 23:50 IST

    for line, st_list in STATIONS.items():
        n = len(st_list)
        step = LINE_STEP_MINS[line]
        # Down (0 -> n-1) and Up (n-1 -> 0)
        for direction in (0, 1):
            dep = start_min
            seq = 1
            while dep <= end_min:
                if direction == 1:
                    stops = [[i, i * step] for i in range(n)]
                    tag = "D"
                else:
                    stops = [[n - 1 - i, i * step] for i in range(n)]
                    tag = "U"

                trains.append({
                    "id": f"{line}{tag}{seq:03d}",
                    "l": line,
                    "d": direction,  # 0=UP (green), 1=DOWN (amber)
                    "dep": dep,
                    "s": stops,
                })
                if weekend:
                    headway = 20  # Slower weekend frequency
                else:
                    headway = 8 if is_peak(dep) else 15
                dep += headway
                seq += 1

    return trains

def main():
    version = int(datetime.now().strftime("%Y%m%d02"))
    schedule = {
        "v": version,
        "st": STATIONS,
        "weekday": generate_trains(weekend=False),
        "weekend": generate_trains(weekend=True),
    }

    out_path = "schedule.json"
    with open(out_path, "w") as f:
        json.dump(schedule, f, separators=(",", ":"))

    total_st = sum(len(v) for v in STATIONS.values())
    print(
        f"Wrote {out_path} | v={version} | stations={total_st} | "
        f"weekday={len(schedule['weekday'])} | weekend={len(schedule['weekend'])}"
    )

if __name__ == "__main__":
    main()

