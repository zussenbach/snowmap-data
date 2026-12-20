# The photo forest for the Val d'Anniviers frame (owner 20 Dec 02:04); run by the Landscape workflow with resort name
# "photoforest". Fetches the laser trees from the branches landscape-lidar1..4, makes a venv and runs
# scripts/photo_forest.py; zips photoforest_landscape_part1.zip (forest_photo_8192.webp, _4096.webp, preview.jpg, info.json).
import subprocess, sys, os, zipfile, glob
R = 'https://github.com/zussenbach/snowmap-data'
os.makedirs('laser', exist_ok=True)
for i in range(1, 5):
    subprocess.check_call(['git', 'fetch', '-q', '--depth', '1', R, 'landscape-lidar%d' % i])
    subprocess.check_call('git archive FETCH_HEAD | tar -x -C laser', shell=True)
    subprocess.check_call(['unzip', '-o', '-q', 'laser/lidar%d_landscape_part1.zip' % i, '-d', 'laser'])
subprocess.check_call([sys.executable, '-m', 'venv', '/tmp/pv'])
subprocess.check_call(['/tmp/pv/bin/pip', 'install', '-q', 'numpy', 'opencv-python-headless', 'pyproj'])
subprocess.check_call(['/tmp/pv/bin/python', '-u', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'photo_forest.py'), '372000', '5103000', '402000', '5133000', 'laser', 'out'])
with zipfile.ZipFile('photoforest_landscape_part1.zip', 'w', zipfile.ZIP_STORED) as z:
    for f in glob.glob('out/*'): z.write(f, os.path.basename(f))
