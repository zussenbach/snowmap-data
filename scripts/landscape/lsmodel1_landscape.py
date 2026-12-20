# Landscape modelling test square (private repo branch landscape-model, owner 20 Dec 2026 21:22-21:25:
# "the current one is not good enough", "Make sure U do geological matching too").
# Run by the Landscape workflow with resort name "lsmodel1". Square (UTM 32N): Corne de Sorebois to the Zinal forest.
# Makes lsmodel1_landscape_part1.zip with:
#   dem05_q0..q3.tif  swissALTI3D 0.5 m, warped to UTM 32N (float32), in four quarters (parts 2-5)
#   geo.tif     GeoCover rock class per 1 m pixel (uint16 index into geo_legend.json), UTM 32N
#   geo_legend.json  index -> every attribute of the GeoCover polygon class (lithology, tectonic unit, description)
#   geo_layers.txt   layer names, fields and value counts of every GeoCover file found (to choose the right field)
#   s2_jan.tif / s2_jan.json  the clearest January Sentinel-2 L2A true colour (10 m) over the square and its date
# Uses the runner's system GDAL (python3-gdal, numpy); nothing else.
import os, json, time, zipfile, urllib.request, subprocess
from osgeo import gdal, ogr, osr
gdal.UseExceptions()
E0, N0, E1, N1 = 390500, 5109300, 394000, 5112600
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
os.makedirs('alti', exist_ok=True); tifs = []
for t, v in sorted(by.items()):
    f = 'alti/%s.tif' % t
    if get(sorted(v)[-1], f): tifs.append(f)
print('alti tiles', len(tifs), flush=True)
gdal.BuildVRT('alti.vrt', tifs)
gdal.Warp('dem05.tif', 'alti.vrt', dstSRS=UTM, outputBounds=(E0, N0, E1, N1), xRes=0.5, yRes=0.5,
          resampleAlg='cubic', outputType=gdal.GDT_Float32, creationOptions=['COMPRESS=DEFLATE', 'PREDICTOR=3', 'TILED=YES'])
# four quarters, so no file in the result branch comes near GitHub's 100 MB limit
xm, ym = (E0 + E1) / 2, (N0 + N1) / 2
for qn, (a, b, c, d) in enumerate([(E0, ym, xm, N1), (xm, ym, E1, N1), (E0, N0, xm, ym), (xm, N0, E1, ym)]):
    gdal.Translate('dem05_q%d.tif' % qn, 'dem05.tif', projWin=(a, d, c, b), creationOptions=['COMPRESS=DEFLATE', 'PREDICTOR=3', 'TILED=YES'])
dems = ['dem05_q%d.tif' % qn for qn in range(4)]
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
W, H = int(E1 - E0), int(N1 - N0)
out = drv.Create('geo.tif', W, H, 1, gdal.GDT_UInt16, ['COMPRESS=DEFLATE'])
out.SetGeoTransform((E0, 1, 0, N1, 0, -1)); out.SetProjection(s32.ExportToWkt()); out.GetRasterBand(1).Fill(0)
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
        if 'visual' in f['assets'] and (best is None or cc < best[0]): best = (cc, f)
if best:
    f = best[1]; print('sentinel', f['id'], best[0], flush=True)
    gdal.Warp('s2_jan.tif', '/vsicurl/' + f['assets']['visual']['href'], dstSRS=UTM, outputBounds=(E0, N0, E1, N1),
              xRes=10, yRes=10, resampleAlg='bilinear', creationOptions=['COMPRESS=DEFLATE'])
    json.dump({'id': f['id'], 'datetime': f['properties'].get('datetime'), 'cloud': best[0]}, open('s2_jan.json', 'w'))
    files += ['s2_jan.tif', 's2_jan.json']
else: print('no sentinel scene found', flush=True)
with zipfile.ZipFile('lsmodel1_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in files: z.write(f)
for qn, f in enumerate(dems):
    with zipfile.ZipFile('lsmodel1_landscape_part%d.zip' % (qn + 2), 'w', zipfile.ZIP_STORED) as z: z.write(f)
for f in os.listdir('.'):
    if f.endswith('.zip') and f.startswith('lsmodel1'): print(f, os.path.getsize(f) // 1048576, 'MB', flush=True)
print('done', files + dems, flush=True)
