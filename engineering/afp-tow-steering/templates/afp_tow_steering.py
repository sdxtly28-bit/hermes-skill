# -*- coding: utf-8 -*-
"""
AFP tow steering on surfaces of revolution (cylinder / cone / dome).

Model
-----
Mold: X(theta, z) = (rho(z) cos theta, rho(z) sin theta, z),  rho(z) = meridian radius.
Tow centerline prescribed by steering-angle law alpha(theta - theta0) (deg),
alpha = angle between path tangent and meridian (0 deg = along meridian).
Path ODE:   d theta / d z = sqrt(1 + rho'(z)^2) / rho(z) * tan(alpha)
Geodesic curvature (Liouville, meridians are geodesics):
    kappa_g = sin(alpha)/rho * ( d alpha/d theta + rho'/sqrt(1+rho'^2) )
Steering constraint: |kappa_g| <= 1/R_min  (R_min = min turning radius of the tow)
Coverage: courses = reference path rotated by constant d_theta0; along a parallel
the tow footprint width is w/sin(alpha), so gap(+) / overlap(-) at height z:
    g(z) = rho(z)*d_theta0 - w/sin(alpha(z))

Demo: conical mandrel, linear angle law, full-coverage courses, publication figures.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import numpy as np
from scipy.integrate import solve_ivp
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

# ---------------- process parameters ----------------
W_TOW   = 6.35        # tow width (mm), 1/4 inch
R_MIN   = 1000.0      # minimum steering radius (mm)
DEG     = np.deg2rad(1.0)

# ---------------- mold profiles (rho(z), rho'(z)) ----------------
def cone(r0, r1, h):
    k = (r1 - r0) / h
    return (lambda z: r0 + k * z), (lambda z: np.full_like(np.asarray(z, float), k)), (0.0, h)

def cylinder(r, h):
    return (lambda z: np.full_like(np.asarray(z, float), r)), (lambda z: np.zeros_like(np.asarray(z, float))), (0.0, h)

def dome_cyl(r_cap, h_cyl, h_dome):
    """cylinder + half-ellipsoid dome; z in [0, h_cyl+h_dome]"""
    def rho(z):
        z = np.asarray(z, float)
        out = np.where(z <= h_cyl, r_cap,
                       r_cap * np.sqrt(np.clip(1 - ((z - h_cyl) / h_dome) ** 2, 1e-9, None)))
        return out
    def drho(z):
        z = np.asarray(z, float)
        t = np.clip((z - h_cyl) / h_dome, 0, 1 - 1e-9)
        return np.where(z <= h_cyl, 0.0, -r_cap * t / (h_dome * np.sqrt(np.clip(1 - t**2, 1e-9, None))))
    return rho, drho, (0.0, h_cyl + h_dome * 0.999)

# ---------------- steering angle laws (deg, local circumferential angle phi in deg) ----------------
def law_constant(a0):
    return (lambda phi: np.full_like(np.asarray(phi, float), a0),
            lambda phi: np.zeros_like(np.asarray(phi, float)))

def law_linear(a0, a1_per_deg):
    """alpha = a0 + a1*phi  (a1 in deg per deg)"""
    return (lambda phi: a0 + a1_per_deg * np.asarray(phi, float),
            lambda phi: np.full_like(np.asarray(phi, float), a1_per_deg))

# ---------------- path integration ----------------
def steer_path(rho, drho, zlim, alpha_law, th0_deg, nz=400):
    a_fn, da_fn = alpha_law
    def rhs(z, th):
        a = a_fn(np.rad2deg(th[0] - np.deg2rad(th0_deg))) * DEG
        a = np.clip(a, 5 * DEG, 175 * DEG)
        return [np.sqrt(1 + drho(z) ** 2) / rho(z) * np.tan(a)]
    sol = solve_ivp(rhs, zlim, [np.deg2rad(th0_deg)], dense_output=True,
                    rtol=1e-10, atol=1e-12)
    zs = np.linspace(*zlim, nz)
    th = sol.sol(zs)[0]
    phi_deg = np.rad2deg(th) - th0_deg
    al = a_fn(phi_deg) * DEG
    dal = da_fn(phi_deg)             # d alpha / d phi  (dimensionless, rad/rad == deg/deg)
    r, rp = rho(zs), drho(zs)
    kg = np.sin(al) / r * (dal + rp / np.sqrt(1 + rp**2))   # 1/mm
    pts = np.column_stack([r * np.cos(th), r * np.sin(th), zs])
    return dict(z=zs, th=th, alpha_deg=np.rad2deg(al), kg=kg, pts=pts,
                rho=r, rmin=np.min(1 / np.maximum(np.abs(kg), 1e-12)))

# ---------------- coverage ----------------
def plan_courses(rho, alpha_law, z_ref, n_guess=None):
    """constant angular shift touching at z_ref"""
    a_fn, _ = alpha_law
    a_ref = a_fn(0.0) * DEG
    dth = (W_TOW / np.sin(a_ref)) / rho(z_ref)         # radians
    n = int(round(2 * np.pi / dth))
    dth = 2 * np.pi / n
    return n, dth

def gap_overlap(path, dth):
    """per-z gap(+)/overlap(-) in mm between adjacent courses (uniform rotation)"""
    return path['rho'] * dth - W_TOW / np.sin(path['alpha_deg'] * DEG)

# ---------------- figures ----------------
def make_figures(mold, paths, dth, tag, out_prefix):
    rho, drho, zlim = mold
    zz = np.linspace(*zlim, 200)

    fig = plt.figure(figsize=(13, 4.4))
    # (a) 3D mold + courses
    ax = fig.add_subplot(131, projection='3d')
    thm = np.linspace(0, 2 * np.pi, 80)
    TT, ZZ = np.meshgrid(thm, zz)
    ax.plot_wireframe(rho(zz)[:, None] * np.cos(TT), rho(zz)[:, None] * np.sin(TT), ZZ,
                      color='0.8', lw=0.4, rstride=8, cstride=12)
    for p in paths[::max(1, len(paths)//24)]:
        ax.plot(p['pts'][:, 0], p['pts'][:, 1], p['pts'][:, 2], 'r-', lw=1.2)
    ax.set_box_aspect((2 * rho(zz[0]), 2 * rho(zz[0]), zlim[1] - zlim[0]))
    ax.set_title('(a) Courses on mold'); ax.set_xlabel('X (mm)'); ax.set_ylabel('Y (mm)'); ax.set_zlabel('Z (mm)')

    # (b) unwrapped development, colored by alpha
    ax = fig.add_subplot(132)
    for p in paths[::max(1, len(paths)//24)]:
        x = np.rad2deg(p['th'])
        pts2d = np.column_stack([x, p['z']])
        seg = np.stack([pts2d[:-1], pts2d[1:]], axis=1)   # (N-1, 2, 2) point pairs
        lc = LineCollection(seg, cmap='viridis', norm=plt.Normalize(0, 90))
        lc.set_array(0.5 * (p['alpha_deg'][:-1] + p['alpha_deg'][1:]))
        lc.set_linewidth(1.4)
        ax.add_collection(lc)
        ax.update_datalim(pts2d)
    ax.autoscale_view()
    sm = plt.cm.ScalarMappable(cmap='viridis', norm=plt.Normalize(0, 90))
    fig.colorbar(sm, ax=ax, label='Steering angle (deg)')
    ax.set_xlabel('Circumferential angle (deg)'); ax.set_ylabel('z (mm)')
    ax.set_title('(b) Unwrapped courses')

    # (c) curvature + gap/overlap of reference course
    ax = fig.add_subplot(133)
    p0 = paths[0]
    ax2 = ax.twinx()
    ax.plot(p0['z'], 1 / np.abs(p0['kg']), 'b-', lw=1.4, label='Steering radius')
    ax.axhline(R_MIN, color='b', ls=':', lw=1, label=f'R_min = {R_MIN:.0f} mm')
    g = gap_overlap(p0, dth)
    ax2.plot(p0['z'], g, 'r-', lw=1.4, label='Gap(+)/Overlap(-)')
    ax2.axhline(0, color='r', ls=':', lw=0.8)
    ax.set_xlabel('z (mm)'); ax.set_ylabel('Steering radius (mm)', color='b')
    ax2.set_ylabel('Gap / overlap (mm)', color='r')
    ax.set_title('(c) Steering constraint & coverage')
    ax.set_yscale('log')
    ln = ax.get_legend_handles_labels()
    ax.legend(ln[0] + ax2.get_legend_handles_labels()[0],
              ln[1] + ax2.get_legend_handles_labels()[1], fontsize=8, loc='lower left')
    fig.suptitle(tag)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out = out_prefix + '.png'
    fig.savefig(out, dpi=180)
    plt.close(fig)
    print('figure:', out)

# ---------------- demo ----------------
if __name__ == '__main__':
    mold = cone(r0=200.0, r1=80.0, h=300.0)
    rho, drho, zlim = mold
    law = law_linear(a0=20.0, a1_per_deg=0.25)     # alpha: 20 deg -> ~42 deg over 90 deg
    ref = steer_path(rho, drho, zlim, law, th0_deg=0.0)
    n, dth = plan_courses(rho, law, z_ref=zlim[0])  # touch at base circle
    paths = [steer_path(rho, drho, zlim, law, th0_deg=np.rad2deg(i * dth)) for i in range(n)]

    g = gap_overlap(ref, dth)
    print(f'mold: cone r=200->80 mm, h=300 mm | tow {W_TOW} mm | R_min {R_MIN} mm')
    print(f'courses: {n}, shift = {np.rad2deg(dth):.3f} deg')
    print(f'steering radius: min = {ref["rmin"]:.0f} mm (limit {R_MIN:.0f}) -> '
          + ('OK' if ref['rmin'] >= R_MIN else 'VIOLATED'))
    print(f'gap/overlap along z: max gap {np.max(g):.2f} mm, max overlap {-np.min(g):.2f} mm')
    make_figures(mold, paths, dth,
                 'Tow steering on conical mandrel (linear angle law)',
                 r'C:/Users/LUH10/AppData/Local/hermes/cache/scratch/afp_cone_demo')
