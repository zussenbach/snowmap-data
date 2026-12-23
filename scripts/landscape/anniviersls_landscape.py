# Whole-valley landscape for Val d'Anniviers (branch landscape-in-test-map of the map repo, 23 Dec 2026), after lsmodel1.
# Run by the Landscape workflow with resort name "anniviersls". Box (UTM 32N) E 383000-399000, N 5106000-5127000.
# Makes anniviersls_landscape_part<k>.zip with:
#   h/<e>_<n>.tif  swissALTI3D 0.5 m averaged to 1 m, UTM 32N, 1 km cells (lower-left km corner), uint16, 2 cm steps above the
#                  offset in heights.json (part 2 on)
#   geo.tif (2 m), geo_legend.json, geo_layers.txt, s2_jan.tif, s2_jan.json   as in lsmodel1 (part 1)
import os, json, time, zipfile, urllib.request
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from osgeo import gdal, ogr, osr
gdal.UseExceptions()
E0, N0, E1, N1 = 383000, 5106000, 399000, 5127000
UTM = 'EPSG:32632'
def j(url, data=None):
    for k in range(6):
        try:
            rq = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'} if data else {})
            return json.load(urllib.request.urlopen(rq, timeout=180))
        except Exception as e: print('retry', url[:90], e, flush=True); time.sleep(5 + 10 * k)
    raise SystemExit('failed ' + url)
def get(url, f):
    for k in range(6):
        try: urllib.request.urlretrieve(url, f); return True
        except Exception as e: print('retry', url.split('/')[-1], e, flush=True); time.sleep(5 + 10 * k)
    return False
s32 = osr.SpatialReference(); s32.ImportFromEPSG(32632); s32.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
w84 = osr.SpatialReference(); w84.ImportFromEPSG(4326); w84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
ct = osr.CoordinateTransformation(s32, w84)
cs = [ct.TransformPoint(x, y)[:2] for x in (E0, E1) for y in (N0, N1)]
lo0, lo1 = min(c[0] for c in cs) - 0.002, max(c[0] for c in cs) + 0.002
la0, la1 = min(c[1] for c in cs) - 0.002, max(c[1] for c in cs) + 0.002
BB = '%f,%f,%f,%f' % (lo0, la0, lo1, la1); print('bbox', BB, flush=True)
def stac_items(coll):
    url = 'https://data.geo.admin.ch/api/stac/v0.9/collections/%s/items?bbox=%s&limit=100' % (coll, BB); out = []
    while url:
        d = j(url); out += d['features']; url = next((l['href'] for l in d.get('links', []) if l.get('rel') == 'next'), None)
    return out
files = []
# 1. swissALTI3D 0.5 m: newest tile per 1 km square
by = {}
for it in stac_items('ch.swisstopo.swissalti3d'):
    for a in it['assets'].values():
        h = a['href']
        if h.endswith('.tif') and '_0.5_' in h: by.setdefault(h.split('_')[-4], []).append(h)
os.makedirs('alti', exist_ok=True); os.makedirs('h', exist_ok=True)
s95 = osr.SpatialReference(); s95.ImportFromEPSG(2056); s95.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
c95 = osr.CoordinateTransformation(s32, s95); offs = {}
print('alti squares found', len(by), flush=True)
for n in range(N1 - 1000, N0 - 1, -1000):   # one row of 1 km cells at a time: the 0.5 m files of the whole box are about 8 GB
    q = [c95.TransformPoint(x, y)[:2] for x in range(E0, E1 + 1, 1000) for y in (n, n + 1000)]
    k0, k1 = int((min(p[0] for p in q) - 20) // 1000), int((max(p[0] for p in q) + 20) // 1000)
    r0, r1 = int((min(p[1] for p in q) - 20) // 1000), int((max(p[1] for p in q) + 20) // 1000)
    want = ['%d-%d' % (a, b) for a in range(k0, k1 + 1) for b in range(r0, r1 + 1)]; want = [t for t in want if t in by]
    with ThreadPoolExecutor(8) as ex: ok = list(ex.map(lambda t: os.path.exists('alti/%s.tif' % t) or get(sorted(by[t])[-1], 'alti/%s.tif' % t), want))
    for f in os.listdir('alti'):
        if f[:-4] not in want: os.remove('alti/' + f)
    gdal.BuildVRT('alti.vrt', ['alti/%s.tif' % t for t, o in zip(want, ok) if o]).FlushCache()
    ds = gdal.Warp('', 'alti.vrt', format='MEM', dstSRS=UTM, outputBounds=(E0, n, E1, n + 1000), xRes=1, yRes=1, resampleAlg='average', outputType=gdal.GDT_Float32, dstNodata=-9999, multithread=True)
    a = ds.ReadAsArray(); print('row', n, 'files', sum(ok), 'of', len(want), 'empty %.4f' % float((a < 0).mean()), 'heights', float(a[a > 0].min()), float(a.max()), flush=True)
    for e in range(E0, E1, 1000):
        b = a[:, e - E0:e - E0 + 1000]; o = float(np.floor(b[b > 0].min())) if (b > 0).any() else 0.0; key = '%d_%d' % (e, n); offs[key] = o
        v = np.where(b > 0, np.clip(np.round((b - o) * 50), 0, 65534), 65535).astype(np.uint16)
        d = gdal.GetDriverByName('GTiff').Create('h/%s.tif' % key, 1000, 1000, 1, gdal.GDT_UInt16, ['COMPRESS=DEFLATE', 'PREDICTOR=2', 'ZLEVEL=9'])
        d.GetRasterBand(1).WriteArray(v); d = None
json.dump(offs, open('heights.json', 'w')); files.append('heights.json')
# 2. GeoCover: every item touching the square; all vector files in it
os.makedirs('geo', exist_ok=True); vecs = []
for it in stac_items('ch.swisstopo.geologie-geocover'):
    for k, a in it['assets'].items():
        h = a['href']; f = 'geo/' + h.split('/')[-1]
        if get(h, f):
            if f.endswith('.zip'):
                d = f[:-4]; os.makedirs(d, exist_ok=True); zipfile.ZipFile(f).extractall(d)
                for r, _, fs in os.walk(d):
                    vecs += [os.path.join(r, x) for x in fs if x.lower().endswith(('.gpkg', '.shp', '.gdb'))]
                vecs += [os.path.join(r) for r, _, _ in os.walk(d) if r.lower().endswith('.gdb')]
            elif f.lower().endswith(('.gpkg', '.shp')): vecs.append(f)
# one GeoPackage per sheet, French version when there is one (the zips also hold a .gdb packed with Windows paths
# and the same data in other languages)
gp = sorted(v for v in set(vecs) if v.lower().endswith('.gpkg'))
pick = {}
for v in gp:
    sheet = v.replace('\\', '/').split('/')[-1]
    if sheet not in pick or '\\fr\\' in v or '/fr/' in v: pick[sheet] = v
vecs = sorted(pick.values()); print('geocover files', vecs, flush=True)
rep = []
for v in vecs:
    try: ds = ogr.Open(v)
    except Exception as e: rep.append('%s: %s' % (v, e)); continue
    if ds is None: continue
    for li in range(ds.GetLayerCount()):
        L = ds.GetLayer(li); dfn = L.GetLayerDefn()
        flds = [dfn.GetFieldDefn(i).GetName() for i in range(dfn.GetFieldCount())]
        rep.append('== %s :: %s  geom=%s  n=%d' % (v, L.GetName(), ogr.GeometryTypeToName(dfn.GetGeomType()), L.GetFeatureCount()))
        rep.append('   fields: ' + ', '.join(flds))
        if L.GetFeatureCount() < 200000:
            cnt = {}
            for fe in L:
                for fl in flds:
                    val = fe.GetField(fl)
                    if isinstance(val, str) and len(val) < 120: cnt.setdefault(fl, {}).setdefault(val, 0); cnt[fl][val] += 1
            for fl, c in cnt.items():
                if 1 < len(c) <= 400: rep.append('   %s: %s' % (fl, json.dumps(sorted(c.items(), key=lambda x: -x[1])[:60], ensure_ascii=False)))
open('geo_layers.txt', 'w').write('\n'.join(rep)); files.append('geo_layers.txt')
# rasterise every POLYGON layer into one class grid: a class = the full attribute tuple of the polygon (minus ids)
cls, legend = {}, []
drv = gdal.GetDriverByName('GTiff')
W, H = int(E1 - E0) // 2, int(N1 - N0) // 2
out = drv.Create('geo.tif', W, H, 1, gdal.GDT_UInt16, ['COMPRESS=DEFLATE'])
out.SetGeoTransform((E0, 2, 0, N1, 0, -2)); out.SetProjection(s32.ExportToWkt()); out.GetRasterBand(1).Fill(0)
mem = ogr.GetDriverByName('Memory').CreateDataSource('m'); ml = mem.CreateLayer('p', s32, ogr.wkbMultiPolygon)
ml.CreateField(ogr.FieldDefn('c', ogr.OFTInteger))
SKIP = ('id', 'uuid', 'objectid', 'shape_', 'fid', 'globalid', 'created', 'modified', 'date', 'datum', 'erst', 'revis')
for v in vecs:
    try: ds = ogr.Open(v)
    except Exception as e: print('skip', v, e, flush=True); continue
    if ds is None: continue
    for li in range(ds.GetLayerCount()):
        L = ds.GetLayer(li); dfn = L.GetLayerDefn()
        if 'POLYGON' not in ogr.GeometryTypeToName(dfn.GetGeomType()).upper(): continue
        src = L.GetSpatialRef()
        x = osr.CoordinateTransformation(src, s32) if src else None
        if src: src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        flds = [dfn.GetFieldDefn(i).GetName() for i in range(dfn.GetFieldCount())]
        keep = [f for f in flds if not any(s in f.lower() for s in SKIP)]
        for fe in L:
            g = fe.GetGeometryRef()
            if g is None: continue
            g = g.Clone()
            if x: g.Transform(x)
            ex = g.GetEnvelope()
            if ex[1] < E0 or ex[0] > E1 or ex[3] < N0 or ex[2] > N1: continue
            key = json.dumps([L.GetName()] + [str(fe.GetField(f)) for f in keep], ensure_ascii=False)
            if key not in cls:
                cls[key] = len(legend) + 1; legend.append({'layer': L.GetName(), **{f: fe.GetField(f) for f in keep}})
            nf = ogr.Feature(ml.GetLayerDefn()); nf.SetField('c', cls[key]); nf.SetGeometry(g); ml.CreateFeature(nf)
print('geo classes', len(legend), 'polygons', ml.GetFeatureCount(), flush=True)
gdal.RasterizeLayer(out, [1], ml, options=['ATTRIBUTE=c'])
out = None
json.dump(legend, open('geo_legend.json', 'w'), ensure_ascii=False, indent=0); files += ['geo.tif', 'geo_legend.json']
# 3. Sentinel-2 L2A, clearest January scene (2023-2026) over the square, true colour 10 m
best = None
for yr in (2026, 2025, 2024, 2023):
    q = {'collections': ['sentinel-2-l2a'], 'bbox': [lo0, la0, lo1, la1], 'datetime': '%d-01-01T00:00:00Z/%d-02-10T23:59:59Z' % (yr, yr),
         'query': {'eo:cloud_cover': {'lt': 10}}, 'limit': 50}
    try: d = j('https://earth-search.aws.element84.com/v1/search', json.dumps(q).encode())
    except SystemExit: continue
    for f in d.get('features', []):
        cc = f['properties'].get('eo:cloud_cover', 99)
        if f['id'].startswith('S2C_32TLS_20250204'): cc = -1   # the scene of the first square
        if 'visual' in f['assets'] and '_32TLS_' in f['id'] and (best is None or cc < best[0]): best = (cc, f)
if best:
    f = best[1]; print('sentinel', f['id'], best[0], flush=True)
    gdal.Warp('s2_jan.tif', '/vsicurl/' + f['assets']['visual']['href'], dstSRS=UTM, outputBounds=(E0, N0, E1, N1),
              xRes=10, yRes=10, resampleAlg='bilinear', creationOptions=['COMPRESS=DEFLATE'])
    json.dump({'id': f['id'], 'datetime': f['properties'].get('datetime'), 'cloud': best[0]}, open('s2_jan.json', 'w'))
    files += ['s2_jan.tif', 's2_jan.json']
else: print('no sentinel scene found', flush=True)
with zipfile.ZipFile('anniviersls_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in files: z.write(f)
k, z, sz = 2, None, 0
for f in sorted(os.listdir('h')):   # under 90 MB a part (GitHub's limit is 100)
    b = os.path.getsize('h/' + f)
    if z is None or sz + b > 80e6:
        if z: z.close(); k += 1
        z = zipfile.ZipFile('anniviersls_landscape_part%d.zip' % k, 'w', zipfile.ZIP_STORED); sz = 0
    z.write('h/' + f); sz += b
z.close()
for f in sorted(os.listdir('.')):
    if f.endswith('.zip') and f.startswith('anniviersls'): print(f, os.path.getsize(f) // 1048576, 'MB', flush=True)
print('done', flush=True)
