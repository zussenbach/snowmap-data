"""
Antagnod (Ayas, Valle d'Aosta): everything the map needs from OpenStreetMap (ODbL), and a look at how the
region's download service (Geoportale SCT, DTM/DSM, CC BY) names its files.

Makes antagnodosm_landscape_part1.zip:
  ski.geojson, land.geojson   pistes, lifts, roads, rivers, places / buildings, forest, water, rock (osm_fetch.py)
  extras.json                 bridges, tunnels, fences, car parks, food, huts, hotels, churches, bus stops, ski tours
  portal/*                    the download page of the region and its scripts
Runs on GitHub: Actions > Landscape > antagnodosm (free, public repository).
"""
import json, os, re, sys, urllib.parse, urllib.request, zipfile
sys.path.insert(0, os.getcwd())
import osm_fetch as O

BBOX = (45.74, 7.57, 45.98, 7.83)      # south, west, north, east: the map frame 390-408 / 5067-5091 km (UTM 32N) and a margin
O.fetch_osm(BBOX, 'ski.geojson', 'land.geojson')
q = '''[out:json][timeout:300][bbox:%s];
(
  way["highway"]["bridge"]; way["railway"]["bridge"]; way["highway"]["tunnel"]; way["railway"]["tunnel"];
  way["man_made"="bridge"]; way["barrier"~"^(fence|guard_rail|wall|retaining_wall|city_wall|hedge)$"];
  nw["amenity"~"^(parking|restaurant|cafe|bar|place_of_worship|pharmacy|clinic|doctors)$"];
  nw["tourism"~"^(hotel|guest_house|chalet|apartment|hostel|alpine_hut|wilderness_hut|viewpoint|information)$"];
  node["highway"="bus_stop"]; way["piste:type"]; relation["piste:type"]; relation["route"="ski"];
  way["aerialway"]; node["aerialway"]; nw["aerialway"="station"]; way["natural"="cliff"]; node["natural"="tree"];
);
out body geom;''' % ','.join(map(str, BBOX))
json.dump(O.overpass(q), open('extras.json', 'w'))

os.makedirs('portal', exist_ok=True)
def get(u, name):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=90) as r:
            d = r.read(3_000_000); open('portal/' + name, 'wb').write(d); print(u, r.status, len(d), r.headers.get('Content-Type')); return d
    except Exception as e:
        print(u, e); return b''
base = 'https://mappe.regione.vda.it/pub/geonavitg/'
for i, c in enumerate(('DTM0508', 'DSM0508')):
    get(base + 'geodownload.asp?carta=' + c, 'asp_%s.html' % c)
d = get(base + 'GeoDownload.htm?carta=DTM0508', 'GeoDownload.htm').decode('latin1')
seen = set()
def scripts(d, b, depth=0):
    for s in re.findall(r'(?:src|href)\s*=\s*["\']([^"\']+\.(?:js|asp|htm|xml|json)[^"\']*)', d, re.I):
        u = urllib.parse.urljoin(b, s)
        if u in seen or 'regione.vda.it' not in u or len(seen) > 60: continue
        seen.add(u); t = get(u, re.sub(r'[^A-Za-z0-9._-]+', '_', u.split('regione.vda.it/')[1])[-120:]).decode('latin1')
        if depth < 2: scripts(t, u, depth + 1)
scripts(d, base + 'GeoDownload.htm')
with zipfile.ZipFile('antagnodosm_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in ['ski.geojson', 'land.geojson', 'extras.json'] + ['portal/' + f for f in os.listdir('portal')]: z.write(f)
print('done')
