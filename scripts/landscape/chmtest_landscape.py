# Canopy height model (tree heights from the laser scan) for one test square (owner 19 Dec 13:01: "use laser scan
# for positions, heights"; the aerial photo only for the overall look). Generic: CHM_BOX = "E0,N0,E1,N1" in UTM 32N
# metres (env), any area covered by swisstopo. Run by the Landscape workflow (resort name "chmtest").
# Data (free, OGD; source: swisstopo): swissSURFACE3D Raster (surface incl. trees, 0.5 m) and swissALTI3D (bare
# ground, 0.5 m), 1 km tiles in LV95, found through the swisstopo STAC API. CHM = surface - ground, 0-60 m.
# Output: chmtest_landscape_part1.zip with chm_utm32_05m.tif (uint16 decimetres, UTM 32N, 0.5 m) and box.json.
import os, json, math, subprocess, urllib.request, zipfile
from osgeo import gdal, osr
box = [float(v) for v in os.environ.get('CHM_BOX', '389000,5116000,392000,5119000').split(',')]
E0, N0, E1, N1 = box
utm, wgs, lv95 = osr.SpatialReference(), osr.SpatialReference(), osr.SpatialReference()
utm.ImportFromEPSG(32632); wgs.ImportFromEPSG(4326); lv95.ImportFromEPSG(2056)
for s in (utm, wgs, lv95): s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
tw = osr.CoordinateTransformation(utm, wgs)
pts = [tw.TransformPoint(e, n)[:2] for e in (E0 - 100, E1 + 100) for n in (N0 - 100, N1 + 100)]
bb = '%f,%f,%f,%f' % (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
def items(coll):
    url = 'https://data.geo.admin.ch/api/stac/v0.9/collections/%s/items?bbox=%s&limit=100' % (coll, bb); out = []
    while url:
        d = json.load(urllib.request.urlopen(url, timeout=120)); out += d['features']
        url = next((l['href'] for l in d.get('links', []) if l.get('rel') == 'next'), None)
    return out
def fetch(coll, tag):
    fs = []
    by_tile = {}
    for it in items(coll):
        for k, a in it['assets'].items():
            h = a['href']
            if h.endswith('.tif') and '_0.5_' in h:
                tile = h.split('_')[-4]                     # e.g. 2609-1115
                yr = it['id']; by_tile.setdefault(tile, []).append((yr, h))
    for tile, lst in sorted(by_tile.items()):
        yr, h = sorted(lst)[-1]                             # newest year of each tile
        f = '%s_%s.tif' % (tag, tile)
        if not os.path.exists(f): urllib.request.urlretrieve(h, f)
        fs.append(f); print(tag, tile, h.split('/')[-1], flush=True)
    return fs
def mosaic(fs, out):
    gdal.BuildVRT(out + '.vrt', fs)
    gdal.Warp(out, out + '.vrt', dstSRS='EPSG:32632', outputBounds=(E0, N0, E1, N1), xRes=0.5, yRes=0.5,
              resampleAlg='bilinear', outputType=gdal.GDT_Float32, creationOptions=['COMPRESS=LZW', 'TILED=YES'])
dsm, dtm = fetch('ch.swisstopo.swisssurface3d-raster', 'dsm'), fetch('ch.swisstopo.swissalti3d', 'dtm')
print('tiles', len(dsm), len(dtm), flush=True)
mosaic(dsm, 'dsm.tif'); mosaic(dtm, 'dtm.tif')
import numpy as np
a = gdal.Open('dsm.tif').ReadAsArray().astype(np.float32); b = gdal.Open('dtm.tif').ReadAsArray().astype(np.float32)
chm = np.clip(a - b, 0, 60); chm[~np.isfinite(chm)] = 0
ds = gdal.Open('dsm.tif'); drv = gdal.GetDriverByName('GTiff')
o = drv.Create('chm_utm32_05m.tif', chm.shape[1], chm.shape[0], 1, gdal.GDT_UInt16, ['COMPRESS=DEFLATE', 'PREDICTOR=2', 'TILED=YES'])
o.SetGeoTransform(ds.GetGeoTransform()); o.SetProjection(ds.GetProjection()); o.GetRasterBand(1).WriteArray((chm * 10).astype(np.uint16)); o = None
json.dump({'box_utm32': box, 'res_m': 0.5, 'units': 'decimetres', 'source': 'swisstopo swissSURFACE3D Raster - swissALTI3D (0.5 m)',
           'tiles': len(dsm), 'trees_over_3m_share': round(float((chm > 3).mean()), 3)}, open('box.json', 'w'))
with zipfile.ZipFile('chmtest_landscape_part1.zip', 'w', zipfile.ZIP_STORED) as z:
    z.write('chm_utm32_05m.tif'); z.write('box.json')
print('done', chm.shape, 'tree share', round(float((chm > 3).mean()), 3), os.path.getsize('chmtest_landscape_part1.zip'))
