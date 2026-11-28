---
name: solidworks-com-automation
description: Use when driving SolidWorks from Python via COM.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [cad, solidworks, automation, com, pywin32]
    related_skills: [image-metrology]
---

# Driving SolidWorks from Python (COM / pywin32)

## When to Use

Use when the user asks to create or modify a SolidWorks model programmatically ("帮我用 SolidWorks 画一个 …"),
or to batch-build/export parts (SLDPRT/STEP/DXF). Verify the install first:
`reg query "HKLM\SOFTWARE\Classes\CLSID\{0A5BC87B-FDBF-4A0B-BC8A-DE1271220E81}\LocalServer32"` gives the exe path.

## Procedure

1. **Get exact signatures offline first.** `python -m win32com.client.makepy "<install>\SOLIDWORKS\sldworks.tlb"`
   writes generated bindings to `%TEMP%\gen_py\3.12\<guid>x0x29x0.py`; grep the `def Method(self, ...)`
   lines for parameter *names*. This beats guessing argument counts (`InsertProtrusionSwept4` has an
   11-arg IModelDoc2 form and a 20-arg IFeatureManager form, with different behaviour).
2. **Dispatch and open a part from a real template**
   (`C:\ProgramData\SOLIDWORKS\SOLIDWORKS 20XX\templates\gb_part.prtdot`); `sw.GetUserPreferenceStringValue(8)`
   can point at a localized template that does not exist.
3. **Sketches**: select the datum plane with `IFeature.Select2(False, 0)` (never `SelectByID2`), then
   `part.SketchManager.InsertSketch(True)`, `part.SetAddToDB(True)`, draw with
   `CreateCircleByRadius(XC,YC,ZC,R)` / `CreateArc(XC,YC,ZC, X1,Y1,Z1, X2,Y2,Z2, Direction)`, then
   `SetAddToDB(False)` and `InsertSketch(True)` again to close. **All coordinates are metres.**
4. **Identify sketches/planes without hard-coding localized names** (中文界面为「草图1」「前视基准面」):
   snapshot `{FeatureByPositionReverse(i).Name}` before and after the sketch and take the difference.
   Planes: try the Chinese name then the English one; keep the feature object, not the string.
5. **Sweep**: select profile with mark 1 and path with mark 4 (`Select2(append, mark)`), then
   `part.FeatureManager.InsertProtrusionSwept4(...)` (20 args). A two-arc path is accepted even with
   no coincident/tangent relations. Cut sweep is `FeatureManager.InsertCutSwept5(...)` (22 args).
6. **Shell to make a pipe**: `Extension.SelectByRay(ox,oy,oz, dx,dy,dz, radius, TypeWanted=2, append, mark, option)`
   from just outside each open end, aiming along the axis, then `part.InsertFeatureShell(thickness_m, False)`.
7. **Verify with mass properties, not return values** (see pitfalls):
   `part.GetMassProperties` -> `[cx, cy, cz, volume_m3, area_m2, mass_kg, ...]`.
8. **Export**: `part.SaveAs3(path, 0, 2)` handles .SLDPRT/.STEP/.jpg. Reopen the saved SLDPRT with
   `sw.OpenDoc6(path, 1, 0, "", errs, warns)` and check `errs.value == 0` to prove the file is sound.

A worked, tested example (S-bend pipe DN400, sweep + shell, bbox/volume/STEP cross-checks) is in the
`references/s_bend_pipe_sw.md` reference of this skill.

## Pitfalls

- **`IModelDoc2.InsertProtrusionSwept4` (11-arg) returned None and created nothing** on SW2021 while the
  20-arg `IFeatureManager.InsertProtrusionSwept4` worked. If one variant silently fails, switch interfaces
  before assuming the geometry is wrong.
- **A `None` return does not mean failure.** `InsertFeatureShell` returned None while creating 抽壳1.
  Decide success from the feature tree (name diff) plus geometry checks.
- **`Extension.SelectByID2(...)` raises `类型不匹配` (type mismatch) under pywin32** because of the Callout
  argument, regardless of what you pass. Use `IFeature.Select2`, `IFace2.Select2`, or `SelectByRay`.
- **`Get*` members may be properties, not methods** once makepy bindings exist (`GetTitle`, `EditRebuild3`, ...).
  Wrap access: `v = getattr(o, name); return v(*args) if callable(v) else v`.
- `SelectByRay` TypeWanted must be the numeric `swSelectType_e` (2 = faces); the string `"FACE"` fails.
- `IBody2.GetFaces` works but `IFace2.GetSurface` / `IsPlane` / `PlaneParams` could not be resolved by name —
  do not build a feature on face enumeration; use ray selection instead.
- Read geometry back from the **exported STEP** when in doubt: e.g. `TOROIDAL_SURFACE` major/minor radii
  (`1145.9156 / 200 / 208`) prove the bend radius and the bore/OD far more convincingly than a screenshot.

## Deliverable shape

For this user: the saved CAD files (SLDPRT + STEP + preview image) as absolute paths, a parameter table
(centre-line key points, R, span, rise), the numeric verification (bbox / volume vs theory / face count),
a rerunnable parameterized script, and a short markdown build note. Answer in the user's language.
