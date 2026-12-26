#!/usr/bin/env python3
"""Convert the community Mumbai Suburban Rail GTFS feed into Sajid's schedule.json shape.

Output shape (same as lobotomy/host/generate_schedule.py):
  {"v": int, "st": {line: [station codes]}, "t": [{"id","l","d","dep","s":[[stationIndex, minutesSinceDep], ...]}]}
  d: 0 = UP (toward Mumbai end, index decreasing, green), 1 = DOWN (index increasing, amber)
  dep: minutes after midnight IST (can exceed 1440 for after-midnight trips)

Usage: python3 -I convert.py [--feed data/mumbai-suburban-rail-gtfs.zip] [--stations ../../host/schedule.json] [--out out]
Writes out/schedule-weekday.json, -saturday.json, -sunday.json and out/report.md. Stdlib only.
"""
import argparse, collections, csv, io, json, os, zipfile
from datetime import date

ROUTE_LINE = {"WR_WESTERN": "W", "WR_WESTERN_AC": "W", "CR_CENTRAL": "C", "CR_CENTRAL_AC": "C",
              "CR_HARBOUR": "H", "CR_HARBOUR_AC": "H", "CR_TRANSHARBOUR": "TH"}  # CR_PORT not in Sajid's 4 lines
# Sajid's codes that differ from the feed's Indian Railways codes (checked against stops.txt)
ALIAS = {"BCT": "MMCT", "SIN": "SION", "VV": "VVH", "KJMG": "KJRD", "SNPD": "SNCR", "MNQR": "MANR"}
REV = {v: k for k, v in ALIAS.items()}  # feed code -> Sajid code
# Harbour trains on the Goregaon branch use separate "_G" LEDs for stations shared with the Western line
BRANCH_G = {"KCE", "BA", "KHAR", "STC", "VLP", "GMN"}
DAY_SERVICES = {
    "weekday": {"DAILY", "MON_SAT", "MON_FRI", "CR_MON_FRI"},
    "saturday": {"DAILY", "MON_SAT", "SAT_SUN", "CR_SAT_SUN"},
    "sunday": {"DAILY", "SAT_SUN", "SUN", "CR_SAT_SUN"},
}

def minutes(t):
    h, m, s = (int(x) for x in t.split(":"))
    return h * 60 + m + (1 if s >= 30 else 0)

def read(z, name):
    return list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8")))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", default="data/mumbai-suburban-rail-gtfs.zip")
    ap.add_argument("--stations", default="../../host/schedule.json")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    st = json.load(open(a.stations)); st = st.get("st", st)   # accepts schedule.json or a bare station dict
    idx = {ln: {c: i for i, c in enumerate(lst)} for ln, lst in st.items()}
    z = zipfile.ZipFile(a.feed)
    names = {r["stop_id"]: r["stop_name"] for r in read(z, "stops.txt")}
    trips = {r["trip_id"]: r for r in read(z, "trips.txt")}
    seqs = collections.defaultdict(list)
    for r in read(z, "stop_times.txt"):
        seqs[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], minutes(r["departure_time"])))
    for tid_, l_ in seqs.items():  # unwrap after-midnight times that restart at 00:xx
        l_.sort(); fixed, add, prev = [], 0, -1
        for q, sid, m in l_:
            if m + add < prev: add += 1440
            prev = m + add; fixed.append((q, sid, prev))
        seqs[tid_] = fixed
    version0 = int(date.today().strftime("%Y%m%d01"))
    rep = ["# Conversion report", "", f"Feed: {os.path.basename(a.feed)}. Generated {date.today()}.", ""]
    unmapped = collections.defaultdict(collections.Counter)
    nonmono = collections.defaultdict(collections.Counter)
    for day, services in DAY_SERVICES.items():
        out, kept, dropped = [], collections.Counter(), collections.Counter()
        seen = collections.Counter()
        for tid, tr in trips.items():
            line = ROUTE_LINE.get(tr["route_id"])
            if line is None:
                dropped["port line (not in Sajid's 4 lines)" if tr["route_id"] == "CR_PORT" else "other"] += 1
                continue
            if tr["service_id"] not in services:
                continue
            raw = sorted(seqs[tid])
            branch = line == "H" and any(s == "KCE" for _, s, _ in raw)
            stops = []
            for _, s, m in raw:
                code = REV.get(s, s)
                if branch and code in BRANCH_G:
                    code += "_G"
                i = idx[line].get(code)
                if i is None:
                    if day == "weekday":
                        unmapped[line][f"{s} {names.get(s, '?')}"] += 1
                    continue
                if stops and stops[-1][0] == i:
                    continue
                stops.append((i, m))
            if len(stops) < 2:
                dropped["fewer than 2 mapped stops"] += 1
                continue
            dep = stops[0][1]
            ids = [i for i, _ in stops]
            d = 0 if ids[0] > ids[-1] else 1
            inc = all(b > a for a, b in zip(ids, ids[1:]))
            dec = all(b < a for a, b in zip(ids, ids[1:]))
            if not (inc or dec) and day == "weekday":
                for a_, b_ in zip(ids, ids[1:]):
                    if (d == 1 and b_ < a_) or (d == 0 and b_ > a_):
                        nonmono[line][f"{st[line][a_]} -> {st[line][b_]}"] += 1
            tag = "U" if d == 0 else "D"
            base = f"{line}{tag}{tr['trip_short_name']}"
            seen[base] += 1
            tid_out = base if seen[base] == 1 else f"{base}-{seen[base]}"
            out.append({"id": tid_out, "l": line, "d": d, "dep": dep,
                        "s": [[i, m - dep] for i, m in stops]})
            kept[line] += 1
        out.sort(key=lambda t: (t["l"], t["dep"], t["id"]))
        doc = {"v": version0, "st": st, "t": out}
        path = os.path.join(a.out, f"schedule-{day}.json")
        with open(path, "w") as f:
            json.dump(doc, f, separators=(",", ":"))
        rep.append(f"## {day}: {len(out)} trains, {os.path.getsize(path)//1024} KB")
        rep.append("kept per line: " + ", ".join(f"{k}={v}" for k, v in sorted(kept.items())))
        if dropped:
            rep.append("dropped: " + ", ".join(f"{k}={v}" for k, v in dropped.items()))
        after_mid = sum(1 for t in out if t["dep"] >= 1440)
        rep.append(f"trains with dep >= 24:00 (after midnight): {after_mid}")
        rep.append("")
    wd = json.load(open(os.path.join(a.out, "schedule-weekday.json")))["t"]
    su = json.load(open(os.path.join(a.out, "schedule-sunday.json")))["t"]
    comb = os.path.join(a.out, "schedule-gtfs.json")   # same shape as host/schedule.json: v, st, weekday, weekend (weekend = Sunday service)
    with open(comb, "w") as f:
        json.dump({"v": version0, "st": st, "weekday": wd, "weekend": su}, f, separators=(",", ":"))
    rep += [f"## Combined {os.path.basename(comb)} (weekday + weekend=Sunday): {os.path.getsize(comb)//1024} KB", ""]
    rep += ["## Stations real trains call at that Sajid's lists do not have (weekday trips; count of trips skipping them)", ""]
    for ln in st:
        if unmapped[ln]:
            rep.append(f"- **{ln}**: " + "; ".join(f"{k} ({v})" for k, v in unmapped[ln].most_common()))
    rep += ["", "## Order problems: consecutive stops that run against Sajid's list order (weekday)", ""]
    for ln in st:
        if nonmono[ln]:
            rep.append(f"- **{ln}**: " + "; ".join(f"{k} ({v} trips)" for k, v in nonmono[ln].most_common(8)))
    if not any(nonmono.values()):
        rep.append("- none")
    rep += ["", "## Code aliases applied (Sajid code -> feed code)", ""]
    rep += [f"- {k} -> {v} ({names.get(v, '?')})" for k, v in ALIAS.items()]
    rep += ["", "## Sajid LEDs never used by any train", ""]
    used = collections.defaultdict(set)
    for t in json.load(open(os.path.join(a.out, "schedule-weekday.json")))["t"]:
        used[t["l"]].update(i for i, _ in t["s"])
    for ln, lst in st.items():
        miss = [c for i, c in enumerate(lst) if i not in used[ln]]
        if miss:
            rep.append(f"- **{ln}**: {', '.join(miss)}")
    open(os.path.join(a.out, "report.md"), "w").write("\n".join(rep) + "\n")
    print("\n".join(rep))

if __name__ == "__main__":
    main()
