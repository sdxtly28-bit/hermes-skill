---
name: image-metrology
description: Use when measuring angles or sizes from a photo.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [computer-vision, metrology, measurement, engineering]
    related_skills: [songsee, manuscript-review]
---

# Image metrology (measure physical quantities from photos)

## When to Use

Use when the deliverable is a number about a physical object shown in a photograph:
bending/deflection angle, taper angle, straightness, thickness, length, displacement —
"视觉方法测量", "从图片算出角度/挠度", metrology off a specimen photo, no CAD/DIC data available.

## Deliverable shape

The deliverable shape for this user: a **runnable script file** (quote the absolute path), the
**numbers** (root value, tip value, Δ, uncertainty, pixel values), an **overlay image** with the
extracted boundaries drawn on the photo, and a θ(x) / profile curve. Answer in the user's language.

## Procedure

1. **Look before coding.** Load the photo and crop-inspect it (`vision_analyze` with
   `region=[x1,y1,x2,y2]`) to learn the vertical layer stack (background / face sheet / core /
   holes) and where the ambiguous light and dark bands are. Threshold choice depends on this.
2. **Segment material vs background** with a global Otsu threshold on grayscale. Against a dark or
   black background a through-hole and the background are the *same* dark class, so one threshold
   removes both — that is the "ignore the black cutouts" requirement for free.
3. **Three-way classify inside the material**: `hole/bg < t_dark`, body mid-tone, brightest
   specular `>= P95` (percentile over material pixels). Drop the classes the user told you to
   ignore (typically the lightest white highlight band) from the measurement mask.
4. **Per-column boundary extraction**: take the first and last mask pixel of the column, refine
   sub-pixel by linear interpolation to the threshold, require a minimum run length (>=3 px) to
   reject isolated noise, and drop ~8 px at both image borders. Interpolate over empty columns.
   Sanity check with `thickness = bottom - top`: doubled or wildly varying thickness means the
   mask, not the object, is being measured.
5. **Smooth** with a median filter (kills single-column spikes) *then* Savitzky-Golay (window
   ~15-20 % of image width, poly 2). Median alone leaves steps; SG alone smears the spikes.
6. **Fit and derive the angle.** Robust IRLS quadratic on the axis y_c(x) (reject outliers beyond
   ~2.5·MAD, re-fit). Then `θ(x) = atan(-dy_c/dx)` in image coordinates (y down), so θ > 0 means
   the object rises toward +x. `Δθ = θ(tip) - θ(root)` is the deformation angle; the plain
   linear-fit slope is the *rigid* tilt.
7. **Uncertainty**: bootstrap-resample the columns (~300×) for a 95 % CI on Δθ, *and* rerun the
   whole pipeline in a second variant (e.g. keep vs remove the highlight class) as a systematic
   cross-check. Report the spread across variants, not only the statistical CI.
8. **Emit** the script, `overlay.png` (edges + axis + chord + the numbers burned in),
   `theta_curve.png`, `result.json`; then `vision_analyze` the overlay to confirm the polylines
   really track the object before quoting any number.

`scripts/beam_deflection_angle.py` is a complete parameterized implementation of this pipeline
(Otsu + three-class split → sub-pixel edges → robust quadratic → Δθ + bootstrap CI + overlay).
Run it with
`--image <path> --outdir <dir> [--px-per-mm K] [--white-pct 100 for the keep-highlight cross-check]`.

## Pitfalls

- **Guard the sub-pixel interpolation.** Only interpolate to the threshold when the neighbouring
  pixel is *below* the threshold. Once the brightest class is removed from the mask the neighbour
  is already above threshold, and `(thr-I0)/(I1-I0)` divides by a near-zero gradient — returning
  edges tens to hundreds of pixels off (negative, or beyond the image height), which silently
  wrecks the tilt and the Δθ. Add the `gray[a-1] < thr` condition, `np.clip` the result, and print
  min/max of the extracted boundary as a check.
- **Never present the rigid tilt as the deflection angle.** Whole-image tilt folds in camera and
  mounting angle. Only the change of angle between two stations (root vs tip) is the object's own
  deformation. Report both, labelled, and say which is which.
- **Do not flood-fill holes to get a silhouette when the object spans the full image width.** The
  region below/above the object is not connected to the image corner, so it is counted as an
  interior hole: measured thickness roughly doubles (e.g. 166 px → 222 px). Take first/last mask
  pixel per column instead.
- **Holes and specular rims contaminate local tangents.** Short-window tangents oscillate ±2-3°
  exactly where a cutout approaches the boundary, so a per-station window tangent can disagree
  with the global fit by several degrees. Quote the global robust fit, use the window tangents only
  as a sanity check at 2-3 window lengths, and state the disagreement.
- **Excluding the brightest band can make the top boundary a mix of two interfaces** (outer face
  surface where it is not blown out, top-of-core where it is), which then tilts differently from
  the bottom boundary. Flag it and make the axis the primary result; the top/bottom spread becomes
  the systematic uncertainty.
- **Pixels vs physical units.** Without a scale calibration everything is in pixels — say so, and
  expose a `--px-per-mm` argument rather than implying millimetres.
- **Cross-reference the three reference lines** (top edge, axis, bottom edge). If their Δθ values
  disagree by more than the statistical CI, that disagreement *is* the uncertainty; do not quote
  the most favourable one.
