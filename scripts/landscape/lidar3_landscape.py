# Laser trees, part 3 of the Val d'Anniviers frame (owner 20 Dec 00:00, "download what's required"); run by the
# Landscape workflow with resort name "lidar3". Box (UTM 32N): (372000, 5118000, 387000, 5133000). Makes its own venv (no clash with the
# runner's GDAL/numpy), runs scripts/lidar_trees.py and zips lidar3_landscape_part1.zip (laser_part3.json).
import subprocess, sys, zipfile, os
B = (372000, 5118000, 387000, 5133000)
subprocess.check_call([sys.executable, '-m', 'venv', '/tmp/lv'])
subprocess.check_call(['/tmp/lv/bin/pip', 'install', '-q', 'numpy', 'opencv-python-headless', 'scikit-image', 'tifffile', 'imagecodecs', 'pyproj'])
subprocess.check_call(['/tmp/lv/bin/python', '-u', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lidar_trees.py')] + [str(v) for v in B] + ['laser_part3.json'])
with zipfile.ZipFile('lidar3_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z: z.write('laser_part3.json')
