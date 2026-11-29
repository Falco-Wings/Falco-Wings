import math, numpy as np, json
from orbits import ll2ecef, gmst_rad, RE, MU, J2, RE_EQ
import engine as E
from coverage import PTS, G, up, t, th, maxgap
A = RE+550; n = math.sqrt(MU/A**3)
def vis(P,S,F,inc_deg,elmin=10):
    inc=math.radians(inc_deg); rdot=-1.5*n*J2*(RE_EQ/A)**2*math.cos(inc)
    p=np.repeat(np.arange(P),S); s=np.tile(np.arange(S),P)
    raan=2*math.pi*p/P; u0=2*math.pi*s/S+2*math.pi*F*p/(P*S)
    u=u0[:,None]+n*t[None]; O=raan[:,None]+rdot*t[None]-th[None]
    cu,su,cO,sO=np.cos(u),np.sin(u),np.cos(O),np.sin(O)
    X=A*np.stack([cO*cu-sO*su*math.cos(inc),sO*cu+cO*su*math.cos(inc),su*math.sin(inc)],-1)
    d=X[None]-G[:,None,None]; sinel=np.einsum('pntk,pk->pnt',d,up)/np.linalg.norm(d,axis=-1)
    return (sinel>math.sin(math.radians(elmin))).any(1)
for inc in (50, 60):
    out=[]
    for P in range(2,13):
        for F in sorted({0,1,P//2}):
            for S in range(1,26):
                v=vis(P,S,F,inc); w,a=v.all(0),v.any(0)
                out.append((P*S,P,S,F,maxgap(w),maxgap(a),w.mean(),a.mean()))
                if w.all() or P*S>140: break
    for name,k in (("whole",4),("any",5)):
        for thr in (0,30,60):
            c=[r for r in out if r[k]<=thr]
            if c: r=min(c,key=lambda r:(r[0],r[k])); print(f"i={inc} {name} gap<={thr}: N={r[0]} ({r[1]}x{r[2]},F={r[3]}) gap_whole={r[4]} gap_any={r[5]}")
