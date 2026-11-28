# -*- coding: utf-8 -*-
# 3-PRS / 3-RRS parallel manipulator kinematics — verified working template.
# Change the geometry block and the pose lists for your mechanism; keep the pipeline.
import sys
sys.stdout.reconfigure(encoding='utf-8')
import numpy as np
import sympy as sp
from scipy.optimize import fsolve

# ---------------- geometry parameters (EDIT HERE) ----------------
Rb, Rm = 0.20, 0.08            # base / platform radius (m)
L      = 0.25                  # 3-PRS link length (m)
l1, l2 = 0.15, 0.25            # 3-RRS upper arm / forearm (m)
ANG = np.deg2rad([0.0, 120.0, 240.0])

# ---------------- symbolic pose ----------------
x, y, z, al, be, ga = sp.symbols('x y z al be ga', real=True)
q = sp.symbols('q0:3', real=True)          # actuator variables (slider z or arm angle)
Rx = sp.Matrix([[1,0,0],[0,sp.cos(al),-sp.sin(al)],[0,sp.sin(al),sp.cos(al)]])
Ry = sp.Matrix([[sp.cos(be),0,sp.sin(be)],[0,1,0],[-sp.sin(be),0,sp.cos(be)]])
Rz = sp.Matrix([[sp.cos(ga),-sp.sin(ga),0],[sp.sin(ga),sp.cos(ga),0],[0,0,1]])
R  = Rz*Ry*Rx
p  = sp.Matrix([x, y, z])

def leg_eqs(theta, kind):
    ct, st = float(np.cos(theta)), float(np.sin(theta))
    Bi = sp.Matrix([Rb*ct, Rb*st, 0.0])
    ui = sp.Matrix([Rm*ct, Rm*st, 0.0])
    ni = sp.Matrix([-st, ct, 0.0])         # tangential (revolute axis / plane normal)
    ri = sp.Matrix([ct, st, 0.0])          # radial
    P  = p + R*ui                          # platform attachment point in base frame
    if kind == 'prs':
        S = Bi + sp.Matrix([0, 0, q[0]])   # slider (actuated vertically)
        v = P - S
        return [sp.expand(v.dot(v) - L**2),        # link length
                sp.expand(P.dot(ni))]              # leg plane constraint
    else:  # rrs
        C = Bi + l1*(sp.cos(q[0])*ri + sp.Matrix([0, 0, sp.sin(q[0])]))  # elbow
        v = P - C
        return [sp.expand(v.dot(v) - l2**2),       # forearm length
                sp.expand(P.dot(ni))]              # whole leg in radial-vertical plane

def build(kind):
    eqs = []
    for i, th in enumerate(ANG):
        e1, e2 = leg_eqs(th, kind)
        e1 = e1.subs(q[0], q[i]); e2 = e2.subs(q[0], q[i])
        eqs += [e1, e2]
    return eqs

ALL = [x, y, z, al, be, ga, q[0], q[1], q[2]]

prs_eqs = build('prs')
rrs_eqs = build('rrs')
print('=' * 70)
print('3-PRS leg-1 constraints (sympy):')
print('  length:', sp.simplify(prs_eqs[0].subs({be:0, ga:0})))
print('  plane :', sp.expand(prs_eqs[1]))
print('3-RRS leg-1 constraints (sympy):')
print('  length:', sp.simplify(rrs_eqs[0].subs({be:0, ga:0})))
print('  plane :', sp.expand(rrs_eqs[1]))
print('=' * 70)

prs_f = sp.lambdify(ALL, prs_eqs, 'numpy')
rrs_f = sp.lambdify(ALL, rrs_eqs, 'numpy')

def solve(f, unknown_idx, known, guess):
    def fun(u):
        args = [0.0]*9
        for k, v in known.items(): args[k] = v
        for k, v in zip(unknown_idx, u): args[k] = v
        return f(*args)
    sol, info, ier, msg = fsolve(fun, guess, full_output=True)
    if ier != 1 or max(abs(np.asarray(fun(sol)))) > 1e-8:
        raise RuntimeError('not converged: ' + msg)
    return sol

# index map: 0 x,1 y,2 z,3 al,4 be,5 ga, 6..8 q
def inverse(f, z_d, al_d, be_d, guess6):
    return solve(f, [0,1,5,6,7,8], {2:z_d, 3:al_d, 4:be_d}, guess6)

def forward(f, qv, guess6):
    return solve(f, [0,1,2,3,4,5], {6:qv[0], 7:qv[1], 8:qv[2]}, guess6)

mm = 1000.0; deg = np.deg2rad(1.0)

def run(name, f, home_q, poses):
    print(f'\n----- {name} -----')
    guess = np.array([0.0, 0.0, 0.0, *home_q])
    for (zd, ad, bd) in poses:
        sol = None
        # chained guess first, then a retry grid; all-fail = unreachable pose
        for gdeg in ([None] + ([85, 70, 100, 60, 110] if name == '3-RRS' else [60, 10, 100])):
            g = guess if gdeg is None else np.array([0.0, 0.0, 0.0] + [np.deg2rad(gdeg)]*3 if name=='3-RRS' else [0.0,0.0,0.0] + [gdeg/1000.0]*3)
            try:
                sol = inverse(f, zd, ad, bd, g); break
            except RuntimeError:
                continue
        if sol is None:
            print(f'target z={zd*mm:6.1f}mm a={np.rad2deg(ad):5.1f}deg b={np.rad2deg(bd):5.1f}deg -> UNREACHABLE')
            guess = np.array([0.0, 0.0, 0.0, *home_q])
            continue
        guess = sol
        xs, ys, gas, qv = sol[0], sol[1], sol[2], sol[3:]
        pf = forward(f, qv, np.array([xs, ys, zd, ad, bd, gas]))
        err = max(abs(pf[2]-zd), abs(pf[3]-ad), abs(pf[4]-bd))
        qshow = np.round(qv*mm, 4) if name == '3-PRS' else np.round(np.rad2deg(qv), 3)
        print(f'target z={zd*mm:6.1f}mm a={np.rad2deg(ad):5.1f}deg b={np.rad2deg(bd):5.1f}deg')
        print(f'  actuators q = {qshow}' + (' mm' if name=='3-PRS' else ' deg'))
        print(f'  parasitic   x={xs*mm:7.3f}mm y={ys*mm:7.3f}mm gamma={np.rad2deg(gas):7.4f}deg')
        print(f'  forward round-trip err = {err:.2e}' + ('  OK' if err < 1e-6 else '  !!!'))

poses_prs = [
    (0.250, deg*0,  deg*0),
    (0.250, deg*5,  deg*0),
    (0.250, deg*5,  deg*3),
    (0.280, deg*0,  deg*-4),
]
run('3-PRS', prs_f, [0.06, 0.06, 0.06], poses_prs)

poses_rrs = [
    (0.369, deg*0,  deg*0),
    (0.369, deg*5,  deg*0),
    (0.369, deg*5,  deg*3),
    (0.400, deg*0,  deg*-4),   # beyond workspace -> expected UNREACHABLE
]
run('3-RRS', rrs_f, [deg*85, deg*85, deg*85], poses_rrs)
