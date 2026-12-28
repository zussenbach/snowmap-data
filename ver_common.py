"""Map frame for Antagnod (Ayas, Valle d'Aosta), UTM 32N, the same map scale as the other resorts: the Champoluc sheet of the map."""
from pyproj import Transformer
X0, X1 = 392000.0, 424000.0
Y0, Y1 = 5065000.0, 5091000.0
S = 0.018339746807451394
W = round((X1 - X0) * S)
H = round((Y1 - Y0) * S)
to_utm = Transformer.from_crs(4326, 32632, always_xy=True)
def mx(x): return (x - X0) * S
def my(y): return (Y1 - y) * S
def ll_to_map(lon, lat):
    x, y = to_utm.transform(lon, lat)
    return mx(x), my(y)
