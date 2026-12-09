"""
Val d'Anniviers Landscape: lit pistes and piste netting (OpenStreetMap, ODbL).
Pistes and ski areas with a lit tag (lit, lit:...), street lamps and floodlights (highway=street_lamp, man_made=street_lamp,
light_source, man_made=floodlight / lamp, power=pole with light) and every net or fence that could be piste netting
(barrier~fence|net, fence_type~net|mesh|safety, piste:net, safety_net, sport=skiing + barrier). Makes
anniviers_pistelit_landscape_part1.zip with pistelit.json. Runs on GitHub: Actions > Landscape > anniviers_pistelit.
"""
import json, time, urllib.parse, urllib.request, zipfile
UA = {'User-Agent': 'snowmap-resort-builder/1.0 (personal snow map project)'}
BBOX = '46.05,7.355,46.351,7.74'
SERVERS = ['https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter',
           'https://maps.mail.ru/osm/tools/overpass/api/interpreter']

def overpass(q):
    for attempt in range(4):
        for url in SERVERS:
            try:
                print('asking', url.split('/')[2], flush=True)
                req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=300) as r:
                    return json.loads(r.read().decode('utf-8'))
            except Exception as e:
                print('  ', e, flush=True)
        time.sleep(30)
    raise SystemExit('Overpass did not answer')

Q = f'''[out:json][timeout:300][bbox:{BBOX}];
(
  way["piste:type"]["lit"]; relation["piste:type"]["lit"]; way["landuse"="winter_sports"]["lit"]; relation["landuse"="winter_sports"]["lit"];
  way["piste:type"]["piste:lit"]; way["piste:type"]["lit:time"];
  way["aerialway"]["lit"];
  node["highway"="street_lamp"]; node["man_made"~"^(street_lamp|floodlight|lamp|lighting)$"]; node["light_source"]; node["lamp_type"];
  nw["barrier"="net"]; way["fence_type"~"net|mesh|safety|snow", i]; nw["safety_net"]; way["piste:net"]; way["barrier"]["sport"="skiing"]; way["barrier"]["piste:type"];
  way["barrier"="fence"]["fence_type"!~"."];
);
out geom tags;'''
d = overpass(Q)
feats = []
for e in d['elements']:
    t = e.get('tags', {})
    if e['type'] == 'node': feats.append({'id': f"node/{e['id']}", 'pt': [round(e['lon'], 7), round(e['lat'], 7)], 'tags': t}); continue
    if e['type'] == 'way' and e.get('geometry'): feats.append({'id': f"way/{e['id']}", 'line': [[round(p['lon'], 7), round(p['lat'], 7)] for p in e['geometry']], 'tags': t}); continue
    if e['type'] == 'relation': feats.append({'id': f"relation/{e['id']}", 'members': [[[round(p['lon'], 7), round(p['lat'], 7)] for p in m.get('geometry', [])] for m in e.get('members', []) if m.get('geometry')], 'tags': t})
print(len(feats), 'features', flush=True)
json.dump({'copyright': 'OpenStreetMap contributors (ODbL)', 'osm': feats}, open('pistelit.json', 'w', encoding='utf-8'), ensure_ascii=False)
with zipfile.ZipFile('anniviers_pistelit_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z: z.write('pistelit.json')
