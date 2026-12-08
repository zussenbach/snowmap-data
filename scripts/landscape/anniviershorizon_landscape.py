"""The mountains round Val d'Anniviers out to 80 km, for the horizon of the 3D map (user 8 Dec 2026: "I want realistic sky,
not filled halfway through with solid colour"): beyond the edge of the detailed model the view showed a flat colour. This
takes the real terrain (Copernicus GLO-30, 30 m, free) of a 160 x 160 km square centred on the map frame, averaged to 500 m,
as heights in metres (uint16, row 0 = north) in anniviershorizon_landscape_part1.zip (horizon.bin, horizon.json)."""
import json, os, zipfile
import numpy as np
from osgeo import gdal
gdal.UseExceptions()
gdal.SetConfigOption('GDAL_HTTP_TIMEOUT', '120'); gdal.SetConfigOption('GDAL_HTTP_MAX_RETRY', '5')
gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR')
CX, CY, HALF, RES = 388000, 5118000, 80000, 500          # UTM 32N: the map frame's centre, half size, grid step (m)
B = (CX - HALF, CY - HALF, CX + HALF, CY + HALF)
GLO = ['/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N{0:02d}_00_E{1:03d}_00_DEM/'
       'Copernicus_DSM_COG_10_N{0:02d}_00_E{1:03d}_00_DEM.tif'.format(la, lo) for la in (45, 46, 47) for lo in (5, 6, 7, 8, 9)]
ok = []
for u in GLO:
    try:
        gdal.Open(u); ok.append(u); print('tile', u.split('/')[-1])
    except Exception as e:
        print('no tile', u.split('/')[-1])
vrt = gdal.BuildVRT('/vsimem/glo.vrt', ok)
ds = gdal.Warp('/vsimem/h.tif', vrt, dstSRS='EPSG:32632', outputBounds=B, xRes=RES, yRes=RES, resampleAlg='average',
               outputType=gdal.GDT_Float32, dstNodata=-32768, multithread=True)
a = ds.ReadAsArray().astype(np.float64)
a[(a < -100) | (a > 5000)] = np.nan
print('cells', a.shape, 'nodata %.2f%%' % (np.isnan(a).mean() * 100), 'min', np.nanmin(a), 'max', np.nanmax(a))
a = np.nan_to_num(a, nan=float(np.nanmin(a)))
h = np.clip(np.round(a), 0, 65535).astype('<u2')
meta = {'x0': B[0], 'y1': B[3], 'res': RES, 'nx': h.shape[1], 'ny': h.shape[0], 'src': 'Copernicus GLO-30 (ESA), averaged to 500 m'}
with zipfile.ZipFile('anniviershorizon_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('horizon.bin', h.tobytes()); z.writestr('horizon.json', json.dumps(meta))
print('done', meta)
