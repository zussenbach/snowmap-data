"""Blender: the light (shading) of Antagnod's landscape, rendered straight down. The same picture as Val d'Anniviers' (render_tiles_blender.py of
model-inputs-vercorin: same sun, sky and levels), from the Aosta Valley's own 2 m ground (DTM 2005/2008, CC BY) and Copernicus outside the region.

    python render_tiles_blender.py cells K NJ [SIZE] [SAMPLES]   # 1 km squares
    python render_tiles_blender.py base [SIZE] [SAMPLES]         # the whole map frame, one picture

Runs on GitHub (Actions > Landscape render, resort antagnod) from the branch model-inputs-antagnod, which holds this file, cells.json, ver_common.py and
the three ground files of antagnodterrain_landscape.py. Out: tiles/E_N.jpg, heights/E_N.png (501 x 501, decimetres in red*256+green), base.jpg.
"""
import json, math, os, sys
import numpy as np, tifffile
from PIL import Image
import bpy

sys.path.insert(0, os.getcwd())
import ver_common as J

MODE = sys.argv[1]
if MODE == 'cells':
    K, NJ = int(sys.argv[2]), int(sys.argv[3])
    SIZE = int(sys.argv[4]) if len(sys.argv) > 4 else 1024
    SAMPLES = int(sys.argv[5]) if len(sys.argv) > 5 else 32
else:
    SIZE = int(sys.argv[2]) if len(sys.argv) > 2 else 6144
    SAMPLES = int(sys.argv[3]) if len(sys.argv) > 3 else 32

parts = []
for f in ('ant_dem5m_w.tif', 'ant_dem5m_e.tif'):
    p = tifffile.TiffFile(f).pages[0]; parts.append((p.asarray(), p.tags['ModelTiepointTag'].value[3:5]))
DEM = np.hstack([q[0] for q in parts]).astype(np.float32) / 10.0
OX, OY = parts[0][1]; PX = 5.0
p = tifffile.TiffFile('ant_dtm2m.tif').pages[0]; D2 = p.asarray().astype(np.float32) / 10.0; D2[D2 == 0] = np.nan; X2, Y2 = p.tags['ModelTiepointTag'].value[3:5]


def H5(e, n):
    """height (m) at UTM e, n, bilinear on the 5 m model"""
    c = (np.asarray(e, dtype=np.float64) - OX) / PX - 0.5; r = (OY - np.asarray(n, dtype=np.float64)) / PX - 0.5
    c0 = np.clip(np.floor(c).astype(int), 0, DEM.shape[1] - 2); r0 = np.clip(np.floor(r).astype(int), 0, DEM.shape[0] - 2)
    fc = np.clip(c - c0, 0, 1); fr = np.clip(r - r0, 0, 1)
    return (DEM[r0, c0] * (1 - fc) * (1 - fr) + DEM[r0, c0 + 1] * fc * (1 - fr) +
            DEM[r0 + 1, c0] * (1 - fc) * fr + DEM[r0 + 1, c0 + 1] * fc * fr)


# ---- the region's 2 m ground (only for the 1 km squares)
def safe_dem(e0, n0, e1, n1, step=2):
    """heights on the grid e0..e1, n1..n0 (rows north to south); NaN where not covered"""
    from scipy.ndimage import map_coordinates
    es = np.arange(e0, e1 + 1, step, dtype=float); ns = np.arange(n1, n0 - 1, -step, dtype=float)
    r, c = np.meshgrid((Y2 - ns) / 2 - .5, (es - X2) / 2 - .5, indexing='ij')
    return map_coordinates(D2, [r, c], order=1, cval=np.nan).astype(np.float32)


def mesh(name, E, N, Z, cx, cy, skip=None):
    ny, nx = Z.shape
    verts = np.stack([E - cx, N - cy, Z], -1).reshape(-1, 3).astype(np.float32)
    ii = np.arange((ny - 1) * (nx - 1)); r, c = ii // (nx - 1), ii % (nx - 1)
    if skip is not None:
        ii = ii[~skip[r, c]]; r, c = ii // (nx - 1), ii % (nx - 1)
    a = r * nx + c
    faces = np.stack([a, a + nx, a + nx + 1, a + 1], -1).astype(np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts)); me.vertices.foreach_set('co', verts.ravel())
    me.loops.add(faces.size); me.loops.foreach_set('vertex_index', faces.ravel())
    me.polygons.add(len(faces)); me.polygons.foreach_set('loop_start', np.arange(0, faces.size, 4, dtype=np.int32))
    me.polygons.foreach_set('loop_total', np.full(len(faces), 4, dtype=np.int32))
    me.update(); me.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
    me.materials.append(GROUND)
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def scene():
    global GROUND
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    GROUND = bpy.data.materials.new('ground'); GROUND.use_nodes = True
    b = GROUND.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.55, 0.55, 0.55, 1); b.inputs['Roughness'].default_value = 0.95
    # light: north-west sun (as the map's shading) with real shadows, soft sky light
    w = bpy.data.worlds.new('sky'); sc.world = w
    if not w.node_tree: w.use_nodes = True
    bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (1, 1, 1, 1); bg.inputs['Strength'].default_value = 0.30
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 1.7; sun.angle = math.radians(1.0)
    so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(56), 0, math.radians(135))
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0.0
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_depth = '16'
    sc.render.image_settings.color_mode = 'BW'
    return sc


def ortho(sc, w, h, px_w, px_h):
    cam = bpy.data.cameras.new('cam'); cam.type = 'ORTHO'; cam.ortho_scale = max(w, h); cam.clip_end = 30000
    co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co); sc.camera = co
    co.location = (0, 0, 9000); co.rotation_euler = (0, 0, 0)
    sc.render.resolution_x = px_w; sc.render.resolution_y = px_h; sc.render.resolution_percentage = 100


def finish(png, out):
    """fixed levels for every picture (so squares match): flat sunny ground near
    white, shade and shadow darker, a gentle shoulder keeps sunlit detail"""
    a = np.asarray(Image.open(png)).astype(np.float32) / 65535
    o = np.clip(a / 0.72, 0, 1) ** 1.4
    Image.fromarray((o * 255 + 0.5).astype(np.uint8)).save(out, quality=92, optimize=True)
    os.remove(png)


if MODE == 'cells':
    allc = sorted(tuple(c) for c in json.load(open('cells.json')))
    cells = allc[K * len(allc) // NJ:(K + 1) * len(allc) // NJ]      # neighbours together: shared downloads
    os.makedirs('tiles', exist_ok=True); os.makedirs('heights', exist_ok=True)
    M2, MS = 100, 5000        # 2 m margin, 10 m shadow surround
    for i, (e, n) in enumerate(cells, 1):
        out = f'tiles/{e}_{n}.jpg'
        if os.path.exists(out): continue
        cx, cy = e + 500, n + 500
        sc = scene()
        # fine: 2 m (5 m where swissALTI3D has no data)
        es = np.arange(e - M2, e + 1000 + M2 + 1, 2.0); ns = np.arange(n + 1000 + M2, n - M2 - 1, -2.0)
        E, N = np.meshgrid(es, ns)
        Z2 = safe_dem(e - M2, n - M2, e + 1000 + M2, n + 1000 + M2)
        if Z2 is None: Z2 = np.full(E.shape, np.nan, np.float32)
        bad = ~np.isfinite(Z2)
        if bad.any(): Z2[bad] = H5(E[bad], N[bad])
        print(f'  {e}_{n}: 2 m coverage {100 * (1 - bad.mean()):.1f} %', flush=True)
        mesh('fine', E, N, Z2, cx, cy)
        # heights of the square itself for the 3D landscape (2 m, decimetres)
        k0 = M2 // 2; q = np.round(Z2[k0:k0 + 501, k0:k0 + 501] * 10).clip(0, 65535).astype(np.uint32)
        Image.fromarray(np.stack([q >> 8, q & 255, np.zeros_like(q)], -1).astype(np.uint8)).save(f'heights/{e}_{n}.png', optimize=True)
        # surround: 10 m, with a hole under the fine part
        es = np.arange(e - MS, e + 1000 + MS + 1, 10.0); ns = np.arange(n + 1000 + MS, n - MS - 1, -10.0)
        E, N = np.meshgrid(es, ns); Z = H5(E, N)
        inner = (E[:-1, :-1] >= e - M2 + 20) & (E[1:, 1:] <= e + 1000 + M2 - 20) & (N[1:, 1:] >= n - M2 + 20) & (N[:-1, :-1] <= n + 1000 + M2 - 20)
        mesh('surround', E, N, Z, cx, cy, skip=inner)
        ortho(sc, 1000, 1000, SIZE, SIZE)
        sc.render.filepath = os.path.abspath(f'tiles/{e}_{n}.png')
        bpy.ops.render.render(write_still=True)
        finish(f'tiles/{e}_{n}.png', out)
        print(f'{i}/{len(cells)} {out}', flush=True)
else:
    cx, cy = (J.X0 + J.X1) / 2, (J.Y0 + J.Y1) / 2
    w, h = J.X1 - J.X0, J.Y1 - J.Y0
    sc = scene()
    es = np.arange(J.X0 - 5000, J.X1 + 5001, 15.0); ns = np.arange(J.Y1 + 5000, J.Y0 - 5001, -15.0)
    E, N = np.meshgrid(es, ns)
    mesh('terrain', E, N, H5(E, N), cx, cy)
    ortho(sc, w, h, SIZE, int(round(SIZE * h / w)))
    sc.render.filepath = os.path.abspath('base.png')
    bpy.ops.render.render(write_still=True)
    finish('base.png', 'base.jpg')
    print('base.jpg', flush=True)
