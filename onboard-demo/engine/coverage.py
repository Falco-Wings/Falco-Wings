"""Minimum SSO-550 km constellation for Black Sea coverage. Fast vectorised search."""
import math, json, numpy as np
from orbits import ll2ecef, gmst_rad, sun_ra_rad, sso_inclination, RE, MU, J2, RE_EQ
import engine as E
PTS = np.array([(43.0,28.2),(44.5,29.2),(46.2,30.9),(45.3,32.4),(44.9,36.6),(44.3,37.9),(42.6,41.3),
                (41.7,41.4),(41.4,35.5),(41.3,29.3),(43.3,34.5),(42.0,38.5),(42.3,31.5)])
G = ll2ecef(PTS[:,0], PTS[:,1]); up = G/np.linalg.norm(G,axis=1,keepdims=True)
t = np.arange(0, 24*3600, 60.0)
A = RE+550; inc = math.radians(sso_inclination(550)); n = math.sqrt(MU/A**3)
rdot = -1.5*n*J2*(RE_EQ/A)**2*math.cos(inc); ra = sun_ra_rad(E.JD0); th = gmst_rad(E.JD0+t/86400)
def vis(P, S, F, elmin):
    p = np.repeat(np.arange(P), S); s = np.tile(np.arange(S), P)
    raan = ra - math.pi/2 + math.pi*(p+0.5)/P
    u0 = 2*math.pi*s/S + 2*math.pi*F*p/(P*S)
    u = u0[:,None] + n*t[None]; O = raan[:,None] + rdot*t[None] - th[None]   # Earth-fixed node
    cu, su, cO, sO = np.cos(u), np.sin(u), np.cos(O), np.sin(O)
    X = A*np.stack([cO*cu - sO*su*math.cos(inc), sO*cu + cO*su*math.cos(inc), su*math.sin(inc)], -1)  # (N,T,3)
    d = X[None] - G[:,None,None]                                 # (Pts,N,T,3)
    sinel = np.einsum('pntk,pk->pnt', d, up) / np.linalg.norm(d, axis=-1)
    return (sinel > math.sin(math.radians(elmin))).any(1)        # (Pts,T)
def maxgap(v):
    if v.all(): return 0
    d = np.diff(np.concatenate([[1], v.astype(int), [1]])); st, en = np.where(d==-1)[0], np.where(d==1)[0]
    return int((en-st).max())
if __name__ == "__main__":
    out = []
    for elmin in (10, 20):
        for P in range(1, 15):
            for F in sorted({0, 1, P//2}):
                for S in range(1, 31):
                    v = vis(P, S, F, elmin)
                    w, a = v.all(0), v.any(0)
                    out.append(dict(el=elmin, N=P*S, P=P, S=S, F=F, whole=float(w.mean()), gap_whole=maxgap(w), any=float(a.mean()), gap_any=maxgap(a)))
                    if w.all() or P*S > 160: break
    json.dump(out, open(E.OUT/"coverage.json","w"))
    for elmin in (10, 20):
        for key in ("gap_whole", "gap_any"):
            for thr in (0, 10, 30, 60):
                c = [r for r in out if r["el"]==elmin and r[key] <= thr]
                if c:
                    r = min(c, key=lambda r: (r["N"], r[key]))
                    print(f"el>={elmin} {key}<={thr}min -> N={r['N']} = {r['P']} planes x {r['S']} (F={r['F']}); whole {r['whole']:.3f}, gap_whole {r['gap_whole']} min, any {r['any']:.3f}, gap_any {r['gap_any']} min")
    for N in (1,2,4,6,8,12):
        c=[r for r in out if r["el"]==10 and r["N"]==N]
        if c: r=max(c,key=lambda r:r["any"]); print("N",N,"best any-cover",round(r["any"],3),"gap_any",r["gap_any"],"whole",round(r["whole"],3), f"{r['P']}x{r['S']}")
    