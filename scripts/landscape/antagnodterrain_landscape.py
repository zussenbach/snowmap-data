"""
Antagnod (Ayas, Valle d'Aosta): the ground for the snow map.
Makes, in ETRS89 / UTM 32N, heights in decimetres (uint16):
  ant_dem5m_w.tif, ant_dem5m_e.tif   the map area at 5 m, in two halves (GitHub's 100 MB limit)
  ant_dtm2m.tif                      the bare ground at 2 m around Antagnod
Sources: Regione Autonoma Valle d'Aosta, DTM 2005/2008, 2 m (one zip for the whole region, offered on its
GeoDownload page), CC BY; Copernicus GLO-30 outside the region.
Runs on GitHub (Actions > Landscape > antagnodterrain, free). Makes antagnodterrain_landscape_part*.zip.
"""
import glob, os, sys, time, urllib.request, zipfile
import numpy as np
from osgeo import gdal, osr
gdal.UseExceptions()
gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR'); gdal.SetConfigOption('CPL_VSIL_CURL_ALLOWED_EXTENSIONS', '.tif')
gdal.SetConfigOption('GDAL_HTTP_TIMEOUT', '120'); gdal.SetConfigOption('GDAL_HTTP_MAX_RETRY', '5')
URL = 'https://geoprodotti.regione.vda.it/download/DTM0508_002/DTM0508_002_UNICO.zip'
B5 = (390000, 5064000, 426000, 5094000)        # the map frame and a margin
B2 = (392000, 5067000, 405000, 5083000)        # the 2 m ground
GLO = ['/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif'.format('Copernicus_DSM_COG_10_N45_00_E%03d_00_DEM' % e) for e in (7, 8)]
SR = osr.SpatialReference(); SR.ImportFromEPSG(25832)

def fetch(url, path):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=120) as r, open(path, 'wb') as f:
                n = 0
                while True:
                    b = r.read(1 << 22)
                    if not b: break
                    f.write(b); n += len(b)
            print(url, round(n / 1e6), 'MB', flush=True); return True
        except Exception as e:
            print('retry', k + 1, e, flush=True); time.sleep(15 * (k + 1))
    return False

if not fetch(URL, 'dtm.zip'): sys.exit('the ground file could not be downloaded')
z = zipfile.ZipFile('dtm.zip'); N = z.infolist(); print(len(N), 'files in it')
for i in N[:60]: print('  ', i.filename, i.file_size)
os.makedirs('dtm', exist_ok=True); z.extractall('dtm'); os.remove('dtm.zip')
src = [f for f in glob.glob('dtm/**/*', recursive=True) if f.lower().endswith(('.tif', '.asc', '.img', '.flt', '.bil', '.adf', '.txt', '.grd'))]
ok = []
for f in src:
    try: d = gdal.Open(f)
    except Exception: continue
    if not ok: print(gdal.Info(d)[:1800])
    ok.append(f)
print(len(ok), 'height grids')

def warp(paths, b, res, alg, srs):
    v = gdal.BuildVRT('/vsimem/s.vrt', paths, outputSRS=srs) if srs else gdal.BuildVRT('/vsimem/s.vrt', paths)
    a = gdal.Warp('', v, format='MEM', dstSRS='EPSG:25832', outputBounds=b, xRes=res, yRes=res, resampleAlg=alg, outputType=gdal.GDT_Float32, dstNodata=-32768, multithread=True).ReadAsArray().astype(np.float32)
    a[(a < 150) | (a > 4900)] = np.nan
    return a

def save(a, name, x, y, res):
    o = gdal.GetDriverByName('GTiff').Create(name, a.shape[1], a.shape[0], 1, gdal.GDT_UInt16, options=['COMPRESS=DEFLATE', 'PREDICTOR=2', 'ZLEVEL=9'])
    o.SetGeoTransform((x, res, 0, y, 0, -res)); o.SetProjection(SR.ExportToWkt()); o.GetRasterBand(1).WriteArray(np.round(np.nan_to_num(a) * 10).astype(np.uint16)); o = None
    print('saved', name, a.shape, round(os.path.getsize(name) / 1e6, 1), 'MB', flush=True)

d2 = warp(ok, B2, 2, 'cubic', 'EPSG:23032'); print('2 m ground: %.1f%% without data' % (100 * np.isnan(d2).mean())); save(d2, 'ant_dtm2m.tif', B2[0], B2[3], 2); del d2
a = warp(ok, B5, 5, 'average', 'EPSG:23032'); g = warp(GLO, B5, 5, 'cubicspline', None); m = np.isnan(a)
print('5 m: %.1f%% outside the region' % (100 * m.mean())); d = (g - a)[~m]; print('Copernicus minus region: median %.1f m, spread %.1f m' % (np.nanmedian(d), np.nanstd(d)))
# the shift between the two that fits best, a check of the change from ED50 (a wrong one would move the ground sideways)
c = slice(2000, 4000); best = min((float(np.nanstd((np.roll(np.roll(g, i, 0), j, 1) - a)[c, c][::3, ::3])), i * -5, j * 5) for i in range(-6, 7) for j in range(-6, 7)); print('best shift of Copernicus (spread m, north m, east m):', best)
# over the last 300 m inside the region the ground passes gently into Copernicus
from scipy.ndimage import distance_transform_edt
w = np.clip(distance_transform_edt(~m) / 60, 0, 1); w = w * w * (3 - 2 * w); a = np.where(m, g, np.nan_to_num(a) * w + g * (1 - w)); h = a.shape[1] // 2
save(a[:, :h], 'ant_dem5m_w.tif', B5[0], B5[3], 5); save(a[:, h:], 'ant_dem5m_e.tif', B5[0] + h * 5, B5[3], 5)
for k, f in enumerate(('ant_dem5m_w.tif', 'ant_dem5m_e.tif', 'ant_dtm2m.tif'), 1):
    with zipfile.ZipFile('antagnodterrain_landscape_part%d.zip' % k, 'w') as o: o.write(f)
print('done')
