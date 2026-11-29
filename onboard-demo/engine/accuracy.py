import math, numpy as np
import engine as E
from orbits import ll2ecef, doppler_hz, elevation, RE
jt = int(np.argmin(np.abs(E.REL)))
S0 = E.S[jt]; nrm = np.cross(S0, E.S_p[jt]-E.S_m[jt]); nrm/=np.linalg.norm(nrm)
sub = S0/np.linalg.norm(S0)*RE
def at(d_km, h_km=0.0):
    P = sub + d_km*nrm; P = P/np.linalg.norm(P)*(RE+h_km); return P
def pred(P, idx): return doppler_hz(E.S_m[idx], E.S_p[idx], P[None], P[None])
def a95(d, sigma, maxlen=None):
    P = at(d); el = elevation(P[None], E.S); idx = np.where(el>10)[0]
    if maxlen: idx = idx[np.abs(idx-idx.mean())<=maxlen/2/E.STEP]
    p0 = pred(P, idx)
    up = P/np.linalg.norm(P); east=np.cross([0,0,1],up); east/=np.linalg.norm(east); north=np.cross(up,east)
    def pp(dn,de):
        Q=P+dn*north+de*east; Q=Q/np.linalg.norm(Q)*RE; return pred(Q,idx)
    J=np.column_stack([(pp(0.1,0)-p0)/0.1,(pp(0,0.1)-p0)/0.1,np.ones_like(p0)])/sigma
    C=np.linalg.inv(J.T@J); w=np.linalg.eigvalsh(C[:2,:2]); return math.sqrt(5.991*w[1]), len(idx)*E.STEP
def bias(d, kind, val):
    P = at(d); el = elevation(P[None], E.S); idx = np.where(el>10)[0]
    if kind=='alt': meas = pred(at(d, val/1000), idx)
    else: meas = pred(P, idx) + val*(E.REL[idx]-E.REL[idx][0])
    # least squares on flat-earth model (lat/lon/off), GN from truth
    up = P/np.linalg.norm(P); east=np.cross([0,0,1],up); east/=np.linalg.norm(east); north=np.cross(up,east)
    x=np.zeros(3)
    for _ in range(8):
        Q=P+x[0]*north+x[1]*east; Q=Q/np.linalg.norm(Q)*RE; p0=pred(Q,idx)+x[2]
        J=[]
        for v in (north,east):
            Q2=P+(x[0]*north+x[1]*east)+0.1*v; Q2=Q2/np.linalg.norm(Q2)*RE; J.append((pred(Q2,idx)+x[2]-p0)/0.1)
        J=np.column_stack(J+[np.ones_like(p0)]); x+=np.linalg.lstsq(J,meas-p0,rcond=None)[0]
    return math.hypot(x[0],x[1])
print("cross-track km | a95 km for sigma 1/3/10/30/60 Hz | window s")
for d in (30,100,250,500,800,1200):
    r=[a95(-d,s) for s in (1,3,10,30,60)]
    print(d, [round(x[0],3) for x in r], r[0][1])
print("short window 60 s, d=250:", [round(a95(-250,s,60)[0],2) for s in (1,3,10)])
print("altitude error bias km (d=250): 100m",round(bias(-250,'alt',100),3)," 300m",round(bias(-250,'alt',300),3), " 1000m", round(bias(-250,'alt',1000),3))
print("drift bias km (d=250): 0.01Hz/s",round(bias(-250,'drift',0.01),3)," 0.05",round(bias(-250,'drift',0.05),3)," 0.2",round(bias(-250,'drift',0.2),3))
print("1 cm/s velocity err = Hz", 0.01/E.LAM_M)
