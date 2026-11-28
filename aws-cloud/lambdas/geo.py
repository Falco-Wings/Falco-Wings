"""Geometry helpers + single-pass Doppler geolocation (pure Python, no numpy)."""
import math

F0 = 1575.42e6          # Hz, E1/L1 carrier the interferer sits on
C = 299792.458          # km/s
H_SAT = 525.0           # km, Falco orbit altitude
V_SAT = 7.6             # km/s ground-track speed (flat-earth approx)
KM_LAT = 111.32


def km_per_deg_lon(lat):
    return KM_LAT * math.cos(math.radians(lat))


def to_enu(lat, lon, lat0, lon0):
    return ((lon - lon0) * km_per_deg_lon(lat0), (lat - lat0) * KM_LAT)


def from_enu(x, y, lat0, lon0):
    return (lat0 + y / KM_LAT, lon0 + x / km_per_deg_lon(lat0))


def dist_km(lat1, lon1, lat2, lon2):
    x, y = to_enu(lat2, lon2, lat1, lon1)
    return math.hypot(x, y)


def ellipse_norm_dist(lat, lon, e):
    """Normalised distance of a point from the search-area centre (1.0 = on the edge).
    Works for the 95% error ellipse and for a lat/lon box (shape='box')."""
    if e.get("shape") == "box":
        b = e["bounds"]  # [lon_min, lat_min, lon_max, lat_max]
        hw, hh = (b[2] - b[0]) / 2 or 1e-9, (b[3] - b[1]) / 2 or 1e-9
        return max(abs(lon - (b[0] + b[2]) / 2) / hw, abs(lat - (b[1] + b[3]) / 2) / hh)
    x, y = to_enu(lat, lon, e["lat"], e["lon"])
    az = math.radians(e["azimuth_deg"])           # clockwise from north, major axis
    # unit vectors: major axis (sin az, cos az), minor axis (cos az, -sin az)
    u = x * math.sin(az) + y * math.cos(az)
    v = x * math.cos(az) - y * math.sin(az)
    return math.sqrt((u / e["a_km"]) ** 2 + (v / e["b_km"]) ** 2)


def ellipse_polygon(e, n=72):
    az = math.radians(e["azimuth_deg"])
    pts = []
    for i in range(n + 1):
        t = 2 * math.pi * i / n
        u, v = e["a_km"] * math.cos(t), e["b_km"] * math.sin(t)
        x = u * math.sin(az) + v * math.cos(az)
        y = u * math.cos(az) - v * math.sin(az)
        la, lo = from_enu(x, y, e["lat"], e["lon"])
        pts.append([round(lo, 5), round(la, 5)])
    return pts


# ---------------- Doppler model -----------------
def _sat_pos(t, track):
    """Satellite ground position (km, local ENU) at time t (s from TCA)."""
    az = math.radians(track["azimuth_deg"])
    vx, vy = V_SAT * math.sin(az), V_SAT * math.cos(az)
    return track["x0"] + vx * t, track["y0"] + vy * t, vx, vy


def doppler(t, x, y, b, track):
    sx, sy, vx, vy = _sat_pos(t, track)
    dx, dy = sx - x, sy - y
    r = math.sqrt(dx * dx + dy * dy + H_SAT * H_SAT)
    rdot = (dx * vx + dy * vy) / r
    return -F0 / C * rdot + b


def _solve3(A, g):
    """Solve 3x3 A p = g (Cramer); also return inverse of A."""
    a = A
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
           - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    inv = [[0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            m = [[a[r][c] for c in range(3) if c != i] for r in range(3) if r != j]
            inv[i][j] = ((-1) ** (i + j)) * (m[0][0] * m[1][1] - m[0][1] * m[1][0]) / det
    p = [sum(inv[i][k] * g[k] for k in range(3)) for i in range(3)]
    return p, inv


def fit_emitter(samples, track, x0=0.0, y0=0.0, iters=25):
    """Gauss-Newton fit of emitter (x, y) km and frequency offset b (Hz).
    samples: list of [t_s, f_hz]. Returns dict with estimate + 2x2 position covariance."""
    x, y, b = x0, y0, 0.0
    h = 1e-3
    for _ in range(iters):
        JtJ = [[0.0] * 3 for _ in range(3)]
        Jtr = [0.0] * 3
        for t, f in samples:
            m = doppler(t, x, y, b, track)
            r = f - m
            J = [(doppler(t, x + h, y, b, track) - m) / h,
                 (doppler(t, x, y + h, b, track) - m) / h,
                 1.0]
            for i in range(3):
                Jtr[i] += J[i] * r
                for j in range(3):
                    JtJ[i][j] += J[i] * J[j]
        dp, inv = _solve3(JtJ, Jtr)
        x, y, b = x + dp[0], y + dp[1], b + dp[2]
        if abs(dp[0]) + abs(dp[1]) < 1e-5:
            break
    res = [f - doppler(t, x, y, b, track) for t, f in samples]
    dof = max(1, len(samples) - 3)
    s2 = sum(r * r for r in res) / dof
    cov = [[inv[0][0] * s2, inv[0][1] * s2], [inv[1][0] * s2, inv[1][1] * s2]]
    return {"x": x, "y": y, "b": b, "cov": cov, "rms_hz": math.sqrt(s2)}


def cov_to_ellipse(cov, k=2.4477):
    """95% ellipse (2 dof): semi-axes km + azimuth of major axis (deg cw from north)."""
    a, bb, c = cov[0][0], cov[0][1], cov[1][1]
    tr, det = a + c, a * c - bb * bb
    l1 = tr / 2 + math.sqrt(max(0.0, tr * tr / 4 - det))
    l2 = tr / 2 - math.sqrt(max(0.0, tr * tr / 4 - det))
    # eigenvector for l1: (bb, l1 - a) in (x=east, y=north)
    ex, ey = (bb, l1 - a) if abs(bb) > 1e-12 else ((1.0, 0.0) if a >= c else (0.0, 1.0))
    az = math.degrees(math.atan2(ex, ey)) % 180
    return k * math.sqrt(max(l1, 1e-9)), k * math.sqrt(max(l2, 1e-9)), az
