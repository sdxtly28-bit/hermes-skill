# Worked example: S-bend pipe (S 形弯管), SolidWorks 2021 via pywin32

## Problem

Draw an S-bend pipe: bore DN 400 mm, centre-line length 1000 mm, both ends horizontal
(end-face inclination 0°), mid-section inclination 25°, wall 8 mm.

## Centre-line geometry (two equal reverse arcs)

θ = 25° = 0.4363323 rad; `R = (L/2)/θ = 1145.92 mm` (for `length_mode='span'`: `R = L/(2 sinθ)`).

```
P0 = (0, 0)                             tangent 0°
P1 = (R sinθ, R(1-cosθ))     = (484.28, 107.36)   tangent +25°  (arc1/arc2 junction)
P2 = (2R sinθ, 2R(1-cosθ))   = (968.57, 214.73)   tangent 0°
C1 = (0, R)                  = (0, 1145.92)       arc1 centre, Direction = +1
C2 = (2R sinθ, R(1-2cosθ))   = (968.57, -931.19)  arc2 centre, Direction = -1
```

Useful identities: span `2R sinθ`, rise `2R(1-cosθ)`, arc length `2Rθ`. With both ends horizontal and a
positive mid tangent the curve is monotone rising, so **the two end faces can never be level** — say so
instead of forcing the geometry.

`s_bend_pipe_sw.py` (workspace) implements the whole build:

- profile circle Ø416 on 右视基准面 (x=0, normal +X) so its normal matches the path start tangent;
- path = two `CreateArc` calls on 前视基准面 (XY), Direction +1 then -1;
- `FeatureManager.InsertProtrusionSwept4(True,0,0,False,False,0,0,False,0.0,0.0,0,0,True,False,False,0.0,False,False,0.0,0)`
  after selecting profile mark=1 and path mark=4;
- shell: `SelectByRay(-0.05,0.15,0, 1,0,0, 0.0005, 2, False, 0, 0)` and again from the far end, then
  `InsertFeatureShell(0.008, False)`.

## Verification that actually discriminates

| check | value | theory |
|---|---|---|
| bbox x | 0.00 – 968.57 mm | 0 – 968.57 |
| bbox y | −208.0 – 422.7 mm | −208 – 422.73 |
| volume | 10254.16 cm³ | 10254.2 (tube) vs 135917.9 (solid bar) |
| surface | 25840.5 cm² | 25840.5 |
| STEP `TOROIDAL_SURFACE` | 8× major 1145.9156, minor 200.0 / 208.0 mm | R, Ri, Ro |
| STEP `PLANE` | 2 | the two end faces |

The volume ratio (tube vs solid bar, 13×) is the decisive test that the shell really opened the ends.
Reopening the saved SLDPRT (`OpenDoc6`, `errs.value == 0`) proves the deliverable is sound.

## CLI

```bash
python s_bend_pipe_sw.py                       # defaults
python s_bend_pipe_sw.py --length-mode span     # L = horizontal span instead of arc length
python s_bend_pipe_sw.py --dn 300 --wall 6 --angle 30 --outdir D:\out
```
