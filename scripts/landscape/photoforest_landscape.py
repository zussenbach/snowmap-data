# The photo forest for the Val d'Anniviers frame (owner 20 Dec 02:04); run by the Landscape workflow with resort name
# "photoforest". Fetches the laser trees from the branches landscape-lidar1..4, makes a venv and runs
# scripts/photo_forest.py; zips photoforest_landscape_part1.zip (forest_photo_8192.webp, _4096.webp, preview.jpg, info.json).
import subprocess, sys, os, zipfile, glob
R = 'https://github.com/zussenbach/snowmap-data'
os.makedirs('laser', exist_ok=True)
import urllib.request
for i in range(1, 5):   # the branch files, straight from the public repo
    f = 'laser/lidar%d.zip' % i; urllib.request.urlretrieve(R + '/raw/landscape-lidar%d/lidar%d_landscape_part1.zip' % (i, i), f)
    zipfile.ZipFile(f).extractall('laser'); print('laser part', i, os.path.getsize(f), flush=True)
subprocess.check_call([sys.executable, '-m', 'venv', '/tmp/pv'])
subprocess.check_call(['/tmp/pv/bin/pip', 'install', '-q', 'numpy', 'opencv-python-headless', 'pyproj'])
subprocess.check_call(['/tmp/pv/bin/python', '-u', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'photo_forest.py'), '372000', '5103000', '402000', '5133000', 'laser', 'out'])
with zipfile.ZipFile('photoforest_landscape_part1.zip', 'w', zipfile.ZIP_STORED) as z:
    for f in glob.glob('out/*'): z.write(f, os.path.basename(f))
