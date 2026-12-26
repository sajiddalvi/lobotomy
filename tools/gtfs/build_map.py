#!/usr/bin/env python3 -I
"""Build LED-map deliverables (CSV + two SVGs + HTML) from the GTFS feed.
<!-- AI INSTRUCTIONS
CONTEXT: local scratch tool, part of mltm-gtfs-converter. Reads data/*.zip + data/line_stations.csv, writes out/map/*.
CONSTRAINTS: do not push/upload. Keep the OpenStreetMap (ODbL) + Wikipedia (CC BY-SA) credit in the outputs.
STYLE: plain; report differences from Sajid's lists, never silently fix them.
-->
"""
import csv, io, json, zipfile, collections, html, os
ROOT=os.path.dirname(os.path.abspath(__file__))
Z=zipfile.ZipFile(f"{ROOT}/data/mumbai-suburban-rail-gtfs.zip")
rd=lambda n: list(csv.DictReader(io.TextIOWrapper(Z.open(n),encoding="utf-8")))
stops={r["stop_id"]:r for r in rd("stops.txt")}
ROUTE_LINE={"WR_WESTERN":"W","WR_WESTERN_AC":"W","CR_CENTRAL":"C","CR_CENTRAL_AC":"C","CR_HARBOUR":"H","CR_HARBOUR_AC":"H","CR_TRANSHARBOUR":"TH","CR_PORT":"P"}
trip_line={t["trip_id"]:ROUTE_LINE.get(t["route_id"]) for t in rd("trips.txt")}
served=collections.defaultdict(set)
for st in rd("stop_times.txt"):
    l=trip_line.get(st["trip_id"])
    if l: served[l].add(st["stop_id"])
ls=collections.OrderedDict()
for r in csv.DictReader(open(f"{ROOT}/data/line_stations.csv")):
    ls.setdefault((r["line"],r["section"]),[]).append(r["station_code"])
LN={"Western":"W","Central":"C","Harbour":"H","Trans-Harbour":"TH","Port":"P"}
SEC={("Western","Western Suburban line"):"main",
 ("Central","Central line (Main)"):"main",("Central","South-East Section"):"Khopoli branch",("Central","North-East Section"):"Kasara branch",
 ("Harbour","Harbour Main Line (CSMT–Wadala Road)"):"main",("Harbour","Harbour Navi Mumbai Branch Line (Wadala Road–Panvel)"):"Panvel branch",("Harbour","Harbour Salsette Branch Line (Wadala Road–Bandra–Goregaon)"):"Goregaon branch",
 ("Trans-Harbour","Trans-Harbour line"):"main",("Port","Port line"):"main"}
saj=json.load(open(f"{ROOT}/../../host/schedule.json"))["st"]
ALIAS={"MMCT":"BCT","SION":"SIN","VVH":"VV","KJRD":"KJMG","SNCR":"SNPD","MANR":"MNQR"}   # feed -> Sajid code
DM={}   # optional: an older Indian Railways station list for cross-checks is not shipped (no licence); without it code_check says n/a
_ref=f"{ROOT}/data/ref/datameet_stations_2016.json"
if os.path.exists(_ref): DM={f["properties"]["code"]:f["properties"]["name"] for f in json.load(open(_ref))["features"]}
def norm(x): return "".join(ch for ch in x.lower().replace("mumbai","").replace("bombay","").replace(" junction","").replace(" jn","") if ch.isalpha())
def check(code,name):
    if not DM: return "n/a"
    if code not in DM: return "code not in 2016 IR list (new or renamed)"
    a,b=norm(name),norm(DM[code])
    return "2016 IR list agrees" if (a[:5]==b[:5] or a in b or b in a) else "2016 IR list has a DIFFERENT station: "+DM[code]
# Hand-checked on NTES (enquiry.indianrail.gov.in/mntes) station dropdown, 2026-12-25 (a few lookups, no scraping)
NTES={"MMCT":"NTES: MUMBAI CENTRAL - MMCT","SION":"NTES: SION - SION","KJRD":"NTES: KANJUR MARG - KJRD","VVH":"NTES: VIDYAVIHAR - VVH",
 "SNCR":"NTES: SANPADA - SNCR","MANR":"NTES: MANSAROVAR - MANR","URAN":"NTES: URAN - URAN","SWDV":"NTES lists SWDV (SEAWOODSDARAVE) and SWDK (SEAWOODS DARAVE KARAVE)",
 "TRGR":"NTES dropdown: no match for Targhar (suburban-only halt?)","KARP":"NTES dropdown: no match for Kharkopar (suburban-only halt?)"}
rows=[]; seen=set(); slot=0
for L in ("W","C","H","TH","P"):
    seq=0
    for (ln,sec),codes in ls.items():
        if LN.get(ln)!=L: continue
        for c in codes:
            if c not in stops or c not in served[L]: continue
            if SEC[(ln,sec)]=="Goregaon branch" and c=="VDLR": continue   # junction already on the main row
            key=(L,c, "Goregaon branch" if SEC[(ln,sec)]=="Goregaon branch" else "")
            if key in seen: continue          # junction station repeated across sections
            seen.add(key); seq+=1
            s=stops[c]; sj=ALIAS.get(c,c)
            in_s = sj in saj.get(L,[]) or (SEC[(ln,sec)]=="Goregaon branch" and sj+"_G" in saj.get(L,[]))
            rows.append(dict(slot=slot,line=L,section=SEC[(ln,sec)],seq=seq,code=c,name=s["stop_name"],lat=s["stop_lat"],lon=s["stop_lon"],
              code_check=check(c,s["stop_name"]),ntes_check=NTES.get(c,""),led_up=2*slot,led_down=2*slot+1,in_sajid_list="yes" if in_s else "NO",sajid_code=sj if sj!=c else ""))
            slot+=1
os.makedirs(f"{ROOT}/out/map",exist_ok=True)
with open(f"{ROOT}/out/map/stations_led_map.csv","w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
per=collections.Counter(r["line"] for r in rows)
print("slots per line:",dict(per),"total",len(rows),"LEDs",2*len(rows),"unique stations",len({r['code'] for r in rows}))
print("not in Sajid's lists:",collections.Counter(r["line"] for r in rows if r["in_sajid_list"]=="NO"))
COL={"W":"#e07b00","C":"#1f5fbf","H":"#0a8f7a","TH":"#8a3fbf","P":"#d6336c"}
NAME={"W":"Western","C":"Central","H":"Harbour","TH":"Trans-Harbour","P":"Port (Nerul-Uran)"}
esc=html.escape
short=lambda n: "CSMT" if n.startswith("Chhatrapati Shivaji") else ("Seawoods-Darave" if n.startswith("Seawoods") else n)
# ---------- geographic SVG ----------
import math
lat=[float(r["lat"]) for r in rows]; lon=[float(r["lon"]) for r in rows]
la0,la1,lo0,lo1=min(lat)-.03,max(lat)+.03,min(lon)-.12,max(lon)+.12
S=3200; k=math.cos(math.radians(19.4))
W=(lo1-lo0)*k*S; H=(la1-la0)*S
P=lambda la,lo:((lo-lo0)*k*S,(la1-la)*S)
g=[f'<svg xmlns="http://www.w3.org/2000/svg" id="geo" viewBox="0 0 {W:.0f} {H+90:.0f}" width="{W:.0f}" font-family="sans-serif">','<rect width="100%" height="100%" fill="#fff"/>']
bysec=collections.OrderedDict()
for r in rows: bysec.setdefault((r["line"],r["section"]),[]).append(r)
hub={}
for (L,sec),rs in bysec.items():
    pts=[P(float(r["lat"]),float(r["lon"])) for r in rs]
    # connect branch to its junction station so the branch is drawn attached
    j={"Khopoli branch":"KYN","Kasara branch":"KYN","Panvel branch":"VDLR","Goregaon branch":"VDLR"}.get(sec)
    if j and j in stops: pts.insert(0,P(float(stops[j]["stop_lat"]),float(stops[j]["stop_lon"])))
    g.append(f'<polyline fill="none" stroke="{COL[L]}" stroke-width="5" stroke-opacity=".75" points="'+" ".join(f"{x:.1f},{y:.1f}" for x,y in pts)+'"/>')
for r in rows: hub.setdefault(r["code"],[]).append(r)
side={"W":-1,"C":1,"H":1,"TH":1,"P":1}
for r in rows:
    x,y=P(float(r["lat"]),float(r["lon"])); L=r["line"]; multi=len(hub[r["code"]])>1
    g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{9 if multi else 6}" fill="#fff" stroke="{COL[L]}" stroke-width="3"/>')
    sd=side[L]; dy={"W":0,"C":-6,"H":8,"TH":4,"P":10}[L]
    anchor="end" if sd<0 else "start"
    g.append(f'<text x="{x+sd*14:.1f}" y="{y+4+dy:.1f}" font-size="13" text-anchor="{anchor}" fill="#222">{esc(r["name"])} <tspan fill="{COL[L]}" font-weight="bold">{r["slot"]}</tspan></text>')
for i,(L,n) in enumerate(NAME.items()):
    pass
leg=[(L,NAME[L]) for L in NAME]
for i,(L,n) in enumerate(leg):
    g.append(f'<rect x="30" y="{H+12+i*18-10:.0f}" width="22" height="6" fill="{COL[L]}"/><text x="60" y="{H+12+i*18:.0f}" font-size="14">{n} ({per[L]} stations)</text>')
g.append(f'<text x="330" y="{H+24:.0f}" font-size="12" fill="#555">Number after each name = LED slot (up LED = 2×slot, down LED = 2×slot+1). Ring = station shared by more than one line.</text>')
g.append(f'<text x="330" y="{H+44:.0f}" font-size="12" fill="#555">Positions: © OpenStreetMap contributors (ODbL). Station names/codes/order: Wikipedia (CC BY-SA 4.0). Unofficial; from the community GTFS feed.</text>')
g.append('</svg>')
open(f"{ROOT}/out/map/map-geographic.svg","w").write("\n".join(g))
# ---------- LED chain (stylized) SVG ----------
DX=46; ROWH=150; M=60; svgrows=[]; y=40; out=[]
for L in ("W","C","H","TH","P"):
    secs=[(s,rs) for (l,s),rs in bysec.items() if l==L]
    out.append(f'<text x="{M}" y="{y}" font-size="22" font-weight="bold" fill="{COL[L]}">{NAME[L]} line — {per[L]} stations, {2*per[L]} LEDs</text>'); y+=14
    for sec,rs in secs:
        y+=ROWH
        out.append(f'<text x="{M}" y="{y-ROWH+28}" font-size="12" fill="#666">{esc(sec)}</text>')
        x0=M+10; yy=y-48
        out.append(f'<line x1="{x0}" y1="{yy}" x2="{x0+DX*(len(rs)-1)}" y2="{yy}" stroke="{COL[L]}" stroke-width="7" stroke-linecap="round"/>')
        for i,r in enumerate(rs):
            x=x0+i*DX; multi=len(hub[r["code"]])>1; no=r["in_sajid_list"]=="NO"
            out.append(f'<circle cx="{x}" cy="{yy}" r="{9 if multi else 6}" fill="#fff" stroke="{COL[L]}" stroke-width="3"/>')
            out.append(f'<circle cx="{x-5}" cy="{yy-22}" r="4" fill="#2e9e44"/><circle cx="{x+5}" cy="{yy-22}" r="4" fill="#f0a000"/>')
            out.append(f'<text x="{x}" y="{yy-32}" font-size="9" text-anchor="middle" fill="#444">{r["slot"]}</text>')
            out.append(f'<text transform="translate({x+4},{yy+16}) rotate(55)" font-size="11" fill="{"#c00" if no else "#222"}">{esc(short(r["name"]))}</text>')
    y+=60
Hh=y+90
out.append(f'<text x="{M}" y="{Hh-60}" font-size="12" fill="#444">Each station = one green (UP) + one amber (DOWN) LED; number = LED slot. Red name = not in Sajid\'s current list. Ring = interchange (same station on several lines).</text>')
out.append(f'<text x="{M}" y="{Hh-40}" font-size="12" fill="#444">Branches (Khopoli, Kasara, Panvel, Goregaon) are separate rows that start from the junction station. Station data © OpenStreetMap contributors (ODbL) / Wikipedia (CC BY-SA 4.0). Unofficial.</text>')
Wd=M+20+DX*max(len(rs) for rs in bysec.values())+120
open(f"{ROOT}/out/map/map-led-chains.svg","w").write(f'<svg xmlns="http://www.w3.org/2000/svg" id="chain" viewBox="0 0 {Wd} {Hh}" width="{Wd}" font-family="sans-serif"><rect width="100%" height="100%" fill="#fff"/>'+"\n".join(out)+'</svg>')
open(f"{ROOT}/out/map/index.html","w").write(f'''<!doctype html><meta charset="utf-8"><title>Mumbai LED map (local draft)</title>
<body style="font-family:sans-serif;margin:16px"><h2>Mumbai LED map: local draft (not sent anywhere)</h2>
<p>Zoom <input id="z" type="range" min="20" max="300" value="60"> <span id="zv"></span></p>
<h3>1. LED chains (stylized)</h3><div style="overflow:auto;border:1px solid #ccc"><img id="a" src="map-led-chains.svg"></div>
<h3>2. Geographic</h3><div style="overflow:auto;border:1px solid #ccc;height:90vh"><img id="b" src="map-geographic.svg"></div>
<script>const z=document.getElementById("z"),zv=document.getElementById("zv"),a=document.getElementById("a"),b=document.getElementById("b");
function f(){{zv.textContent=z.value+"%";a.style.width=(z.value*20)+"px";b.style.width=(z.value*40)+"px"}}z.oninput=f;f();</script></body>''')
