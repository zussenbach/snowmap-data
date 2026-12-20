# The photo forest for a whole map frame (owner 20 Dec 02:04: "try aerial photo as the forest everywhere and 3d trees
# and bake on rides"). One RGBA picture over the frame (UTM 32N, north up): rgb = winter forest colour from the swisstopo
# SWISSIMAGE orthophoto (summer photo -> the owner's reel palette; bright green deciduous crowns -> bare larch tones),
# a = tree cover from the LASER trees (crown discs, no photo shadows or leaning trees: the 15 Dec streaks), so the photo
# gives the look and the laser gives where the trees stand (owner 19 Dec 13:01).
# Usage (venv with numpy, opencv-python-headless, pyproj): photo_forest.py E0 N0 E1 N1 laser_dir outdir
#   laser_dir holds laser_part*.json (scripts/lidar_trees.py). Writes forest_photo_8192.webp, _4096.webp, preview.jpg.
import sys, os, json, glob, base64, time, urllib.request, numpy as np, cv2
from pyproj import Transformer
E0, N0, E1, N1 = map(float, sys.argv[1:5]); LD, OD = sys.argv[5], sys.argv[6]; os.makedirs(OD, exist_ok=True)
S0 = 8192; RES = (E1 - E0) / S0; W = S0; H = int(round((N1 - N0) / RES)); t0 = time.time()   # work at the final grid (3.66 m for 30 km)
u2l = Transformer.from_crs(32632, 2056, always_xy=True); l2u = Transformer.from_crs(2056, 32632, always_xy=True)
X, Y = u2l.transform([E0, E1, E0, E1], [N0, N0, N1, N1]); lx0, ly0 = int(min(X) // 1000) * 1000, int(min(Y) // 1000) * 1000; lx1, ly1 = int(max(X) // 1000 + 1) * 1000, int(max(Y) // 1000 + 1) * 1000
photo = np.zeros((H, W, 3), np.uint8); n = 0
for ly in range(ly0, ly1, 1000):
    for lx in range(lx0, lx1, 1000):
        url = ('https://wms.geo.admin.ch/?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=ch.swisstopo.swissimage&STYLES=&CRS=EPSG:2056'
               '&BBOX=%d,%d,%d,%d&WIDTH=500&HEIGHT=500&FORMAT=image/jpeg' % (lx, ly, lx + 1000, ly + 1000))
        for k in range(5):
            try: b = urllib.request.urlopen(url, timeout=60).read(); break
            except Exception as e: print('retry', lx, ly, e, flush=True); time.sleep(3 + 5 * k); b = None
        if not b: continue
        im = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
        if im is None: continue
        # the tile's 4 corners in the target UTM pixel grid; LV95 -> UTM is near-affine over 1 km, a perspective warp is exact enough
        ce, cn = l2u.transform([lx, lx + 1000, lx + 1000, lx], [ly + 1000, ly + 1000, ly, ly])
        dst = np.float32([[(e - E0) / RES, (N1 - nn) / RES] for e, nn in zip(ce, cn)]); src = np.float32([[0, 0], [500, 0], [500, 500], [0, 500]])
        x0, y0 = int(max(0, dst[:, 0].min() - 2)), int(max(0, dst[:, 1].min() - 2)); x1, y1 = int(min(W, dst[:, 0].max() + 2)), int(min(H, dst[:, 1].max() + 2))
        if x1 <= x0 or y1 <= y0: continue
        M = cv2.getPerspectiveTransform(src, dst - np.float32([x0, y0])); wim = cv2.warpPerspective(im, M, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA)
        msk = cv2.warpPerspective(np.full((500, 500), 255, np.uint8), M, (x1 - x0, y1 - y0)) > 128
        sub = photo[y0:y1, x0:x1]; sub[msk] = wim[msk]; n += 1
        if n % 50 == 0: print('photo tiles', n, '%.0f s' % (time.time() - t0), flush=True)
print('photo tiles done', n, flush=True)
O = cv2.cvtColor(photo, cv2.COLOR_BGR2RGB).astype(np.float32)
# laser cover: every tree a crown disc (radius from its height), antialiased (4x subpixel)
cov = np.zeros((H, W), np.float32); nt = 0
for f in sorted(glob.glob(os.path.join(LD, 'laser_part*.json'))):
    d = json.load(open(f))
    for k, v in d['cells'].items():
        ce_, cn_ = map(int, k.split('_')); q = np.frombuffer(base64.b64decode(v), '<u2').reshape(-1, 3).astype(np.float32)
        E = ce_ + q[:, 0] / 10; N = cn_ + q[:, 1] / 10; h = q[:, 2] / 10; r = np.minimum(0.9 + 0.12 * h, 5.0)
        px = (E - E0) / RES; py = (N1 - N) / RES; nt += len(q)
        for x, y, rr in zip(px, py, r / RES):
            if 0 <= x < W and 0 <= y < H: cv2.circle(cov, (int(x * 4), int(y * 4)), max(1, int(rr * 4)), 1.0, -1, cv2.LINE_AA, 2)
print('laser trees drawn', nt, '%.0f s' % (time.time() - t0), flush=True)
a = np.clip(cov, 0, 1)
# winter colour from the photo: crown light only (the photo's slope sun/shade removed), the reel palette;
# bright green crowns (deciduous: larch, birch) -> bare-larch tones
L = O.mean(2); g = O[..., 1] - (O[..., 0] + O[..., 2]) / 2
t = np.clip(0.5 + (L - cv2.blur(L, (9, 9))) / 50, 0, 1).astype(np.float32)[..., None]
dark, mid, lit = np.array([40, 48, 62.], np.float32), np.array([81, 92, 110.], np.float32), np.array([131, 138, 153.], np.float32)
c = np.where(t < np.float32(0.5), dark + (mid - dark) * (t / 0.5), mid + (lit - mid) * ((t - 0.5) / 0.5))
dec = ((L > 80) & (g > 16)).astype(np.float32); dec = cv2.blur(dec, (5, 5))[..., None]
bare = np.array([118, 106, 96.], np.float32) * (0.8 + 0.4 * t)
c = c * (1 - dec) + bare * dec; a = a * (1 - 0.45 * dec[..., 0])                      # a bare larch hides less snow
rgba = np.dstack([c, a[..., None] * 255]).clip(0, 255).astype(np.uint8)
for S in (8192, 4096):
    out = rgba if S == W else cv2.resize(rgba, (S, int(round(S * H / W))), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(OD, 'forest_photo_%d.webp' % S), cv2.cvtColor(out, cv2.COLOR_RGBA2BGRA), [cv2.IMWRITE_WEBP_QUALITY, 90])
snow = np.array([242, 246, 251.]); pv = cv2.resize(rgba, (2048, 2048), interpolation=cv2.INTER_AREA).astype(np.float32); al = pv[..., 3:4] / 255
cv2.imwrite(os.path.join(OD, 'preview.jpg'), cv2.cvtColor((pv[..., :3] * al + snow * (1 - al)).astype(np.uint8), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
json.dump({'box_utm32': [E0, N0, E1, N1], 'res_m_8192': (E1 - E0) / 8192, 'res_m_4096': (E1 - E0) / 4096, 'photo_tiles': n, 'laser_trees': nt,
           'cover_mean': round(float(a.mean()), 3), 'source': 'swisstopo SWISSIMAGE (look) + swissSURFACE3D/swissALTI3D laser trees (cover)'}, open(os.path.join(OD, 'info.json'), 'w'))
print('done', '%.0f s' % (time.time() - t0), flush=True)
