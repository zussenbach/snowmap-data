# Individual trees from the swisstopo laser scan for a whole map frame (owner 19 Dec: "laser scan for positions,
# heights"; 20 Dec 00:00 "download what's required"). Generic: any UTM 32N box inside Switzerland.
# Per 1 km LV95 tile: swissSURFACE3D Raster (0.5 m, trees and roofs) - swissALTI3D (0.5 m, ground) = canopy height;
# smooth; drop smooth surfaces (roofs); local maxima with a height-dependent window; watershed crowns -> one tree per
# crown (UTM 32N E, N, height). Trees are grouped in the page's 1 km UTM cells: base64 Uint16 [x dm, y dm from the
# cell's south edge, h dm] (the format of tools/lidar/laser_cells.py in the private repo).
# Usage (inside a venv with numpy, opencv-python-headless, scikit-image, tifffile, imagecodecs, pyproj):
#   lidar_trees.py E0 N0 E1 N1 out.json
import sys, os, json, base64, time, urllib.request, numpy as np, cv2, tifffile
from skimage.segmentation import watershed
from pyproj import Transformer
E0, N0, E1, N1 = map(float, sys.argv[1:5]); OUT = sys.argv[5]
to_wgs = Transformer.from_crs(32632, 4326, always_xy=True); lv2utm = Transformer.from_crs(2056, 32632, always_xy=True)
lo, la = to_wgs.transform([E0, E1, E0, E1], [N0, N0, N1, N1]); bb = '%f,%f,%f,%f' % (min(lo), min(la), max(lo), max(la))
def items(coll):
    url = 'https://data.geo.admin.ch/api/stac/v0.9/collections/%s/items?bbox=%s&limit=100' % (coll, bb); out = []
    while url:
        for k in range(5):
            try: d = json.load(urllib.request.urlopen(url, timeout=120)); break
            except Exception as e: print('retry', e, flush=True); time.sleep(5 + 10 * k)
        out += d['features']; url = next((l['href'] for l in d.get('links', []) if l.get('rel') == 'next'), None)
    return out
def newest(coll):
    by = {}
    for it in items(coll):
        for a in it['assets'].values():
            h = a['href']
            if h.endswith('.tif') and '_0.5_' in h: by.setdefault(h.split('_')[-4], []).append(h)
    return {t: sorted(v)[-1] for t, v in by.items()}
def get(url, f):
    for k in range(5):
        try: urllib.request.urlretrieve(url, f); return True
        except Exception as e: print('retry', url.split('/')[-1], e, flush=True); time.sleep(5 + 10 * k)
    return False
DSM, DTM = newest('ch.swisstopo.swisssurface3d-raster'), newest('ch.swisstopo.swissalti3d')
tiles = sorted(set(DSM) & set(DTM)); print('tiles', len(tiles), flush=True)
cells, t0, ntree = {}, time.time(), 0
for ti, t in enumerate(tiles):
    if not (get(DSM[t], 'dsm.tif') and get(DTM[t], 'dtm.tif')): print('skip', t, flush=True); continue
    try: a = tifffile.imread('dsm.tif').astype(np.float32); b = tifffile.imread('dtm.tif').astype(np.float32)
    except Exception as e: print('read fail', t, e, flush=True); continue
    if a.shape != b.shape: print('shape', t, a.shape, b.shape, flush=True); continue
    h = np.clip(a - b, 0, 60); h[~np.isfinite(h)] = 0; H, W = h.shape; R = 1000.0 / W
    hs = cv2.GaussianBlur(h, (0, 0), 1.0); rough = cv2.blur(np.abs(cv2.Laplacian(h, cv2.CV_32F, ksize=3)), (7, 7))
    veg = cv2.morphologyEx(((hs > 2.0) & (rough > 0.35)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    peak = np.zeros_like(veg)
    for lo_, hi_, k in ((2, 8, 3), (8, 16, 5), (16, 26, 7), (26, 99, 9)):
        mx = cv2.dilate(hs, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        peak |= (hs >= mx - 1e-4) & (hs >= lo_) & (hs < hi_) & veg
    n, lab, st, cen = cv2.connectedComponentsWithStats(peak.astype(np.uint8)); ci = np.round(cen[1:]).astype(int)
    if len(ci) == 0: continue
    mk = np.zeros((H, W), np.int32); mk[ci[:, 1].clip(0, H - 1), ci[:, 0].clip(0, W - 1)] = np.arange(1, len(ci) + 1)
    area = np.bincount(watershed(-hs, mk, mask=veg).ravel(), minlength=len(ci) + 1)[1:] * R * R
    th = hs[ci[:, 1].clip(0, H - 1), ci[:, 0].clip(0, W - 1)]
    edge = (ci[:, 0] < 1) | (ci[:, 1] < 1) | (ci[:, 0] >= W - 1) | (ci[:, 1] >= H - 1)   # a peak on the tile's rim is the neighbour's
    ok = (th >= 3) & (area >= 1.0) & ~edge; ci, th = ci[ok], th[ok]
    x0, y0 = [float(v) * 1000 for v in t.split('-')]                                     # tile name = its south-west corner, km
    X = x0 + (ci[:, 0] + 0.5) * R; Y = y0 + 1000 - (ci[:, 1] + 0.5) * R
    E, N = lv2utm.transform(X, Y); E, N = np.asarray(E), np.asarray(N)
    m = (E >= E0) & (E < E1) & (N >= N0) & (N < N1); E, N, th = E[m], N[m], th[m]; ntree += len(E)
    ce, cn = (E // 1000) * 1000, (N // 1000) * 1000
    for k in set(zip(ce.astype(int), cn.astype(int))):
        s = (ce == k[0]) & (cn == k[1])
        cells.setdefault('%d_%d' % k, []).append(np.c_[np.round((E[s] - k[0]) * 10), np.round((N[s] - k[1]) * 10), np.round(np.minimum(th[s], 60) * 10)].astype('<u2'))
    if ti % 10 == 0: print('tile', ti + 1, '/', len(tiles), t, 'trees so far', ntree, '%.0f s' % (time.time() - t0), flush=True)
out = {k: base64.b64encode(np.vstack(v).ravel().tobytes()).decode() for k, v in cells.items()}
json.dump({'box': [E0, N0, E1, N1], 'cells': out, 'trees': ntree, 'source': 'swisstopo swissSURFACE3D Raster - swissALTI3D (0.5 m)'}, open(OUT, 'w'))
print('done cells', len(out), 'trees', ntree, 'size', os.path.getsize(OUT), '%.0f s' % (time.time() - t0), flush=True)
