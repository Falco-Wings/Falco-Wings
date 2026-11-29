"""Orbit and geometry helpers (spherical Earth, circular orbits with J2 nodal drift).

Simplified on purpose: good enough for pass geometry, Doppler curves and coverage.
Swap for SGP4/real ephemerides later without changing the callers.
"""
import math
import datetime as dt
import numpy as np

RE = 6371.0               # km, spherical Earth
RE_EQ = 6378.137          # km, for J2 term
MU = 398600.4418          # km^3/s^2
J2 = 1.08262668e-3
WE = 7.2921159e-5         # rad/s
F_L1 = 1575.42e6          # Hz (GPS L1 / Galileo E1)
LAM_M = 299792458.0 / F_L1


def jd_of(d: dt.datetime) -> float:
    return 2440587.5 + d.replace(tzinfo=dt.timezone.utc).timestamp() / 86400.0


def gmst_rad(jd):
    jd = np.asarray(jd, float)
    d = jd - 2451545.0
    T = d / 36525.0
    g = 280.46061837 + 360.98564736629 * d + 0.000387933 * T * T
    return np.radians(np.mod(g, 360.0))


def sun_ra_rad(jd):
    n = jd - 2451545.0
    L = math.radians((280.460 + 0.9856474 * n) % 360)
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = L + math.radians(1.915) * math.sin(g) + math.radians(0.020) * math.sin(2 * g)
    eps = math.radians(23.439 - 0.0000004 * n)
    return math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))


def sso_inclination(alt_km: float) -> float:
    a = RE + alt_km
    n = math.sqrt(MU / a ** 3)
    need = 2 * math.pi / (365.2422 * 86400)
    cos_i = need / (-1.5 * n * J2 * (RE_EQ / a) ** 2)
    return math.degrees(math.acos(cos_i))


class CircOrbit:
    """Circular orbit. t = seconds since epoch_jd."""

    def __init__(self, a, inc_deg, raan0_deg, u0_deg, epoch_jd, j2=True):
        self.a = a
        self.i = math.radians(inc_deg)
        self.raan0 = math.radians(raan0_deg)
        self.u0 = math.radians(u0_deg)
        self.n = math.sqrt(MU / a ** 3)
        self.raan_dot = (-1.5 * self.n * J2 * (RE_EQ / a) ** 2 * math.cos(self.i)) if j2 else 0.0
        self.epoch = epoch_jd

    def eci(self, t):
        t = np.asarray(t, float)
        u = self.u0 + self.n * t
        O = self.raan0 + self.raan_dot * t
        cu, su, cO, sO = np.cos(u), np.sin(u), np.cos(O), np.sin(O)
        ci, si = math.cos(self.i), math.sin(self.i)
        return self.a * np.stack([cO * cu - sO * su * ci, sO * cu + cO * su * ci, su * si], -1)

    def ecef(self, t):
        t = np.asarray(t, float)
        r = self.eci(t)
        th = gmst_rad(self.epoch + t / 86400.0)
        c, s = np.cos(th), np.sin(th)
        return np.stack([c * r[..., 0] + s * r[..., 1], -s * r[..., 0] + c * r[..., 1], r[..., 2]], -1)


def ll2ecef(lat, lon, h=0.0):
    lat, lon = np.radians(lat), np.radians(lon)
    r = RE + h
    return np.stack([r * np.cos(lat) * np.cos(lon), r * np.cos(lat) * np.sin(lon), r * np.sin(lat)], -1)


def ecef2ll(p):
    p = np.asarray(p, float)
    r = np.linalg.norm(p, axis=-1)
    return np.degrees(np.arcsin(p[..., 2] / r)), np.degrees(np.arctan2(p[..., 1], p[..., 0]))


def elevation(ground, target):
    """Elevation (deg) of target seen from ground point(s). Broadcasts."""
    d = target - ground
    up = ground / np.linalg.norm(ground, axis=-1, keepdims=True)
    return np.degrees(np.arcsin(np.sum(d * up, -1) / np.linalg.norm(d, axis=-1)))


def off_nadir(sat, ground):
    """Angle (deg) at the satellite between nadir and the ground point."""
    d = ground - sat
    nad = -sat / np.linalg.norm(sat, axis=-1, keepdims=True)
    cosv = np.sum(d * nad, -1) / np.linalg.norm(d, axis=-1)
    return np.degrees(np.arccos(np.clip(cosv, -1, 1)))


def ground_dist_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians([lat1, lon1]), np.radians([lat2, lon2])
    a = np.sin((p2[0] - p1[0]) / 2) ** 2 + np.cos(p1[0]) * np.cos(p2[0]) * np.sin((p2[1] - p1[1]) / 2) ** 2
    return 2 * RE * np.arcsin(np.sqrt(a))


def doppler_hz(posA_m, posA_p, posB_m, posB_p, dt_s=1.0):
    """Doppler (Hz, L1) from range rate by central difference. A/B at t-dt/2 and t+dt/2."""
    rm = np.linalg.norm(posA_m - posB_m, axis=-1)
    rp = np.linalg.norm(posA_p - posB_p, axis=-1)
    return -(rp - rm) / dt_s * 1e3 / LAM_M


def walker(n_planes, per_plane, a, inc, raan_off, f_phase, epoch_jd, prefix):
    sats = []
    for p in range(n_planes):
        for k in range(per_plane):
            u = 360.0 * k / per_plane + 360.0 * f_phase * p / (n_planes * per_plane) + 10.0
            sats.append((f"{prefix}{p * per_plane + k + 1:02d}",
                         CircOrbit(a, inc, raan_off + 360.0 * p / n_planes, u, epoch_jd, j2=False)))
    return sats
