"""How the Aosta Valley's download map (GeoDownload, DTM/DSM) names its files: saves its scripts and the layer lists they use."""
import json, os, re, urllib.parse, urllib.request, zipfile
os.makedirs('portal', exist_ok=True)
H = 'https://mappe.regione.vda.it'
def get(u, name=None):
    name = name or re.sub(r'[^A-Za-z0-9._-]+', '_', u.split('://')[1])[-140:]
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=25) as r:
            d = r.read(4_000_000); open('portal/' + name, 'wb').write(d); print(u, r.status, len(d), r.headers.get('Content-Type')); return d.decode('latin1')
    except Exception as e:
        print(u, e); return ''
t = ''
for p in ('GeoDownload/GeoDownload.js', 'include/MainFunction.js', 'include/BaseMap.js', 'include/GeoCalcolatore.js'): t += get(H + '/pub/GeoNavITG/' + p)
t += open('portal/' + os.listdir('portal')[0], encoding='latin1').read() if os.listdir('portal') else ''
S = sorted(set(re.findall(r'https?://[^"\'\s?]+/(?:MapServer|FeatureServer|ImageServer)(?:/\d+)?', t)) | {urllib.parse.urljoin(H, s) for s in re.findall(r'["\'](/[^"\'\s?]+/(?:MapServer|FeatureServer)(?:/\d+)?)', t)})
for s in S[:25]:
    j = get(s + '?f=json')
    print(j[:600])
with zipfile.ZipFile('antagnodprobe_landscape_part1.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in os.listdir('portal'): z.write('portal/' + f)
