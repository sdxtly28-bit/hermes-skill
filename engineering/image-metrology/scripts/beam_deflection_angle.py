# -*- coding: utf-8 -*-
"""
Vision-based deflection-angle measurement for a beam / strip in a photo.

Pipeline: Otsu segmentation -> 3-class split (background+cutouts | body | brightest highlight)
-> per-column sub-pixel top/bottom boundary -> median + Savitzky-Golay smoothing -> robust IRLS
quadratic fit of the axis -> theta(x) = atan(-dy/dx) with image y down ->
Delta theta = theta(tip) - theta(root) with bootstrap CI -> overlay.png / theta_curve.png / result.json

Deps: numpy, opencv-python, scipy, matplotlib
Usage: python beam_deflection_angle.py --image IMG.png [--px-per-mm 25] [--outdir .]
       # default: brightest highlight class and black cutouts excluded (the usual request)
       # cross-check keeping the highlight: --white-pct 100
"""
import argparse, json, os
import numpy as np
import cv2
from scipy.signal import savgol_filter, medfilt

AP = argparse.ArgumentParser()
AP.add_argument("--image", required=True, help="input photo")
AP.add_argument("--thr", type=float, default=None, help="material threshold, default Otsu")
AP.add_argument("--white-pct", type=float, default=95.0, help="percentile of the brightest class")
AP.add_argument("--min-run", type=int, default=3, help="min consecutive pixels to accept a run")
AP.add_argument("--medfilt", type=int, default=15, help="median window (px)")
AP.add_argument("--savgol", type=int, default=101, help="Savitzky-Golay window (px)")
AP.add_argument("--boot", type=int, default=300, help="bootstrap resamples")
AP.add_argument("--px-per-mm", type=float, default=None, help="scale calibration")
AP.add_argument("--outdir", default=".")
A = AP.parse_args()
os.makedirs(A.outdir, exist_ok=True)

bgr = cv2.imread(A.image, cv2.IMREAD_COLOR)
assert bgr is not None, "cannot read image: " + A.image
gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float64)
H, W = gray.shape
print(f"[image] {A.image}  {W} x {H} px")

# ---------------------------------------------------------------- 1. three-class segmentation
thr, _ = cv2.threshold(gray.astype(np.uint8), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
thr = float(A.thr) if A.thr is not None else float(thr)
mat = gray > thr                                            # material (background & cutouts are dark)
bg_med = float(np.median(gray[~mat])) if (~mat).any() else 0.0
dark_lim = bg_med + (thr - bg_med) * 0.5                    # hole/background < dark_lim
white_lim = float(np.percentile(gray[mat], A.white_pct))    # brightest highlight >= white_lim
core = mat & (gray >= dark_lim) & (gray < white_lim)        # measured body
print(f"[seg] thr={thr:.1f} hole/bg<{dark_lim:.0f} body {dark_lim:.0f}~{white_lim:.0f}; "
      f"body {int(core.sum())} px, highlight excluded {int((mat & (gray >= white_lim)).sum())} px, "
      f"hole+bg excluded {int((~mat).sum())} px")

# ---------------------------------------------------------------- 2. per-column sub-pixel edges
def column_edges(mask_col, gray_col):
    """first/last body pixel of the column, sub-pixel refined to the threshold.
    Only interpolate when the neighbour is BELOW threshold; otherwise (bright class removed)
    (thr-I0)/(I1-I0) divides by a near-zero gradient and returns an absurd edge."""
    run = np.convolve(mask_col.astype(int), np.ones(A.min_run), "same") >= A.min_run
    idx = np.where(run)[0]
    idx = idx[(idx > 8) & (idx < H - 8)]
    if len(idx) < 20:
        return np.nan, np.nan
    a, b = idx[0], idx[-1]
    y_t = (a - (thr - gray_col[a - 1]) / (gray_col[a] - gray_col[a - 1])
           if a > 0 and gray_col[a - 1] < thr and gray_col[a] != gray_col[a - 1] else float(a))
    y_b = (b + (thr - gray_col[b]) / (gray_col[b] - gray_col[b + 1])
           if b < H - 1 and gray_col[b + 1] < thr and gray_col[b] != gray_col[b + 1] else float(b))
    return float(np.clip(y_t, 0, H - 1)), float(np.clip(y_b, 0, H - 1))

T = np.full(W, np.nan); B = np.full(W, np.nan)
for x in range(W):
    T[x], B[x] = column_edges(core[:, x], gray[:, x])
valid = ~np.isnan(T)
X = np.arange(W)
xs_ok = X[valid]
T = np.interp(X, xs_ok, T[valid]); B = np.interp(X, xs_ok, B[valid])
T_raw, B_raw = T.copy(), B.copy()
T = savgol_filter(medfilt(T, A.medfilt), A.savgol, 2)
B = savgol_filter(medfilt(B, A.medfilt), A.savgol, 2)
C = 0.5 * (T + B)                                           # beam axis
print(f"[edges] valid cols {int(valid.sum())}/{W}; thickness {np.mean(B-T):.1f}+-{np.std(B-T):.2f} px; "
      f"edge noise rms top {np.std(T_raw-medfilt(T_raw, A.medfilt)):.2f} "
      f"bottom {np.std(B_raw-medfilt(B_raw, A.medfilt)):.2f} px")

# ---------------------------------------------------------------- 3. robust fit and angles
def robust_fit(x, y, deg, iters=10, k=2.5):
    """IRLS polynomial fit; returns (coeffs, inlier mask)."""
    m = np.ones(len(x), bool)
    c = np.polyfit(x, y, deg)
    for _ in range(iters):
        c = np.polyfit(x[m], y[m], deg)
        r = y - np.polyval(c, x)
        s = 1.4826 * np.median(np.abs(r[m]))
        m = np.abs(r) < k * max(s, 0.3)
        if m.sum() < 50:
            break
    return c, m

def th(slope):
    """image coords, y down: theta > 0 means the object rises toward +x"""
    return float(np.degrees(np.arctan(-slope)))

def ends(c2):
    root = th(c2[1]); tip = th(2 * c2[0] * (W - 1) + c2[1])
    return root, tip, tip - root

c1_t, _ = robust_fit(X, T, 1); c2_t, _ = robust_fit(X, T, 2)
c1_c, _ = robust_fit(X, C, 1); c2_c, _ = robust_fit(X, C, 2)
c1_b, _ = robust_fit(X, B, 1); c2_b, _ = robust_fit(X, B, 2)
rt, tt, d_t = ends(c2_t); rc, tc, d_c = ends(c2_c); rb, tb, d_b = ends(c2_b)
tilt_t, tilt_c, tilt_b = th(c1_t[0]), th(c1_c[0]), th(c1_b[0])

def window_tangent(y, xc, L=100):
    m = (X >= max(0, xc - L // 2)) & (X <= min(W - 1, xc + L // 2))
    return th(np.polyfit(X[m], y[m], 1)[0])
wr, wt = window_tangent(C, 60), window_tangent(C, W - 61)

rng = np.random.default_rng(0)
boot = np.array([ends(np.polyfit(X[i], C[i], 2))[2]
                 for i in (rng.integers(0, W, W) for _ in range(A.boot))])
ci = np.percentile(boot, [2.5, 97.5])

half = max(30, W // 8)
curve = np.full(W, np.nan)
for x in range(half, W - half):
    curve[x] = window_tangent(C, x, 2 * half + 1)

wline = np.polyval(np.polyfit([0, W - 1], [C[0], C[-1]], 1), X)
sag = float(np.ptp(C - wline))

print("\n==================== results ====================")
print(f"rigid tilt (vs image horizontal, includes mounting/camera): "
      f"top {tilt_t:+.3f}  axis {tilt_c:+.3f}  bottom {tilt_b:+.3f} deg")
print(f"root/tip: top {rt:+.3f}->{tt:+.3f}  axis {rc:+.3f}->{tc:+.3f}  bottom {rb:+.3f}->{tb:+.3f} deg")
print(f"deflection angle dtheta: axis {d_c:+.3f} deg (top {d_t:+.3f}, bottom {d_b:+.3f})")
print(f"  window-tangent cross-check: root {wr:+.3f} -> tip {wt:+.3f} = {wt-wr:+.3f} deg")
print(f"  bootstrap CI95 [{ci[0]:+.3f}, {ci[1]:+.3f}] deg (sigma {boot.std():.3f})")
print(f"sagitta vs root-tip chord: {sag:.2f} px")
if A.px_per_mm:
    print(f"[scale] 1 px = {1/A.px_per_mm:.4f} mm; length {W/A.px_per_mm:.1f} mm; "
          f"sagitta {sag/A.px_per_mm:.3f} mm")
print("theta>0 = rising toward +x; dtheta<0 = free end sags relative to the clamped end.")
json.dump(dict(image=os.path.abspath(A.image), size=[W, H], threshold=thr,
               tilt_deg=dict(top=tilt_t, center=tilt_c, bottom=tilt_b),
               theta_deg=dict(root=rc, tip=tc, delta=d_c, delta_top=d_t, delta_bottom=d_b,
                              delta_window=wt - wr),
               delta_ci95=[float(ci[0]), float(ci[1])], delta_sigma=float(boot.std()),
               thickness_px=dict(mean=float(np.mean(B - T)), std=float(np.std(B - T))),
               sagitta_px=sag),
          open(os.path.join(A.outdir, "result.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- 4. visualisation
vis = bgr.copy()
for arr, col in ((T, (0, 0, 255)), (B, (0, 255, 0)), (C, (255, 128, 0))):
    cv2.polylines(vis, [np.stack([X, np.round(arr).astype(int)], 1)], False, col, 1, cv2.LINE_AA)
cv2.line(vis, (0, int(wline[0])), (W - 1, int(wline[-1])), (255, 0, 255), 1, cv2.LINE_AA)
for x0, x1 in ((10, 110), (W - 111, W - 11)):
    cv2.line(vis, (x0, int(C[x0])), (x1, int(C[x1])), (0, 255, 255), 2, cv2.LINE_AA)
for i, s in enumerate([f"axis tilt = {tilt_c:+.2f} deg",
                       f"theta_root = {rc:+.2f}  theta_tip = {tc:+.2f} deg",
                       f"deflection dtheta = {d_c:+.2f}  CI95 [{ci[0]:+.2f},{ci[1]:+.2f}] deg"]):
    cv2.putText(vis, s, (8, 18 + 18 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(vis, s, (8, 18 + 18 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 1, cv2.LINE_AA)
cv2.imwrite(os.path.join(A.outdir, "overlay.png"), vis)

try:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    ax[0].plot(X, T, "r-", lw=1, label="top edge")
    ax[0].plot(X, B, "g-", lw=1, label="bottom edge")
    ax[0].plot(X, C, "b-", lw=1, label="axis")
    ax[0].plot(X, wline, "m--", lw=.8, label="root-tip chord")
    ax[0].invert_yaxis(); ax[0].set_ylabel("y [px]"); ax[0].legend(fontsize=8); ax[0].grid(alpha=.3)
    ax[1].plot(X, curve, "b-", lw=1.2, label="theta(x)")
    ax[1].axhline(0, color="k", lw=.5)
    ax[1].axhline(rc, color="r", ls=":", lw=.8, label=f"theta_root={rc:+.2f}")
    ax[1].axhline(tc, color="g", ls=":", lw=.8, label=f"theta_tip={tc:+.2f}")
    ax[1].set_ylabel("theta [deg]"); ax[1].set_xlabel("x [px]")
    ax[1].legend(fontsize=8); ax[1].grid(alpha=.3)
    fig.tight_layout(); fig.savefig(os.path.join(A.outdir, "theta_curve.png"), dpi=130)
except Exception as e:
    print("[warn] matplotlib failed:", e)
print("[out] " + os.path.join(A.outdir, "overlay.png"))
