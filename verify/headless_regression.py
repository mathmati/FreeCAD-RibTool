# VERIFIED 2026-07-18: 14/14 checks pass on FreeCAD 1.1.1 (1.1.1R20260414),
# bundled Python 3.11.14, Windows 11. Run log: verify/out-headless.txt.
# UPDATED 2026-07-18 (review pass): checks 15-18 added; 18/18 pass on
# FreeCAD 1.1.0 (conda, Linux).
# SPDX-License-Identifier: MIT
"""verify/headless_regression.py -- RibTool headless regression (freecadcmd).

Run from the repo root:

    freecadcmd verify/headless_regression.py

Exit code 0 and a final "18/18 checks pass" line when green.

What this is: the script the RibTool README's "Verification method" section
describes -- it drives ``freecad.RibTool.core.make_rib`` directly (no GUI):
builds a U-bracket base (plate + two walls, one solid), draws a straight
line profile between the walls on the mid plane, and asserts the rib
extends itself to both walls, fuses into one solid, and lands its
thickness on the expected side(s) of the profile plane. The parametric
check builds a real ``Part::FeaturePython`` Rib object (profile from a
Sketcher sketch) and recomputes it after a Thickness change.

The 18 checks, in order (checks share one document on purpose -- they read
as one continuous modeling session, exactly like a user's):

   fixture         1      base U-bracket is one valid solid, 56000 mm3
   full scope      2-5    floating line -> single solid, exact volume,
                          rib touches both walls + plate, symmetric y-span
   one-sided       6-7    front lands on +normal only, back on -normal only
   variants        8-9    ends already touching; L-shaped 2-edge profile
   guards          10-13  closed / non-planar / misses body / bad thickness
   parametric      14     Part::FeaturePython recompute + Thickness edit
   geometry        15-17  arch profile (both ends extend down through the
                          plate); profile poking above the body bounding
                          box (clip rectangle must cover the profile);
                          profile ends farther from the body than 2 x the
                          bbox diagonal (extension length must adapt)
   feature guards  18     multi-wire / disconnected profiles refuse with
                          RibError through the feature path
"""
import os
import sys
import traceback

# --- make the workbench importable from a source checkout ------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
try:
    import freecad  # FreeCAD's own namespace package (present under freecadcmd)
    freecad.__path__ = [os.path.join(_REPO_ROOT, "freecad")] + list(freecad.__path__)
except ImportError:  # extremely defensive: fall back to plain sys.path
    sys.path.insert(0, _REPO_ROOT)

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402  # makes Sketcher::SketchObject creatable

from freecad.RibTool import core  # noqa: E402
from freecad.RibTool.feature import RibFeature  # noqa: E402

EXPECTED_CHECKS = 18

_checks = []


def check(name):
    def deco(fn):
        _checks.append((name, fn))
        return fn
    return deco


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)


def approx(a, b, tol, msg):
    a = getattr(a, "Value", a)  # Quantity -> float
    b = getattr(b, "Value", b)
    if abs(a - b) > tol:
        raise AssertionError("%s (got %r, want %r +/- %r)" % (msg, a, b, tol))


def refused(fn, needle, msg):
    try:
        fn()
    except core.RibError as exc:
        if needle not in str(exc).lower():
            raise AssertionError("%s (unexpected message: %s)" % (msg, exc))
        return
    raise AssertionError("%s (no RibError raised)" % msg)


def line_wire(p1, p2):
    return Part.Wire([Part.makeLine(App.Vector(*p1), App.Vector(*p2))])


# --- shared fixture ---------------------------------------------------------
class Fixture(object):
    """One document + the U-bracket base shape from the README:

    plate 100 x 40 x 10 (z 0..10), walls 10 x 40 x 20 standing on it at
    x 0..10 and x 90..100 (z 10..30). Volume 40000 + 2 x 8000 = 56000.
    """

    BASE_VOLUME = 56000.0

    def __init__(self):
        self.doc = App.newDocument("RibToolVerify")
        plate = Part.makeBox(100, 40, 10)
        wall1 = Part.makeBox(10, 40, 20)
        wall1.translate(App.Vector(0, 0, 10))
        wall2 = Part.makeBox(10, 40, 20, App.Vector(90, 0, 10))
        self.base = plate.fuse([wall1, wall2]).removeSplitter()


def rib_only(fx, result):
    """The material the rib added: result minus the base shape."""
    piece = result.cut(fx.base)
    ok(len(piece.Solids) == 1, "rib material is not a single solid")
    return piece


# --- 1: fixture -------------------------------------------------------------
@check("fixture: U-bracket base is a single valid solid of 56000 mm3")
def c01(fx):
    ok(fx.base.isValid() and not fx.base.isNull(), "base shape is invalid")
    ok(len(fx.base.Solids) == 1, "base is not a single solid")
    approx(fx.base.Volume, fx.BASE_VOLUME, 1e-6, "base volume")


# --- 2-5: full scope (floating line extends itself to the walls) ------------
@check("rib: floating line profile fuses into a single valid solid")
def c02(fx):
    fx.wire = line_wire((15, 20, 25), (85, 20, 25))
    fx.result = core.make_rib(fx.base, fx.wire, 4.0,
                              plane_normal=App.Vector(0, 1, 0))
    ok(fx.result.ShapeType == "Solid", "result ShapeType is %s"
       % fx.result.ShapeType)
    ok(fx.result.isValid(), "result solid is invalid")


@check("rib: volume grows by span x height x thickness (80 x 15 x 4)")
def c03(fx):
    expected = fx.BASE_VOLUME + 80.0 * 15.0 * 4.0  # 60800
    approx(fx.result.Volume, expected, expected * 1e-6, "fused volume")


@check("rib: touches both walls and sits on the plate (bbox extrema)")
def c04(fx):
    piece = rib_only(fx, fx.result)
    bb = piece.BoundBox
    approx(bb.XMin, 10.0, 1e-6, "rib xmin (wall 1 inner face)")
    approx(bb.XMax, 90.0, 1e-6, "rib xmax (wall 2 inner face)")
    approx(bb.ZMin, 10.0, 1e-6, "rib zmin (plate top)")
    approx(bb.ZMax, 25.0, 1e-6, "rib zmax (profile height)")


@check("symmetric: thickness is centred on the profile plane (y 18..22)")
def c05(fx):
    bb = rib_only(fx, fx.result).BoundBox
    approx(bb.YMin, 18.0, 1e-6, "rib ymin")
    approx(bb.YMax, 22.0, 1e-6, "rib ymax")


# --- 6-7: one-sided thickness -----------------------------------------------
@check("front: one-sided thickness lands on the +normal side only (y 20..24)")
def c06(fx):
    result = core.make_rib(fx.base, fx.wire, 4.0, side="front",
                           plane_normal=App.Vector(0, 1, 0))
    ok(result.isValid() and result.ShapeType == "Solid", "front rib invalid")
    bb = rib_only(fx, result).BoundBox
    approx(bb.YMin, 20.0, 1e-6, "front rib ymin (profile plane)")
    approx(bb.YMax, 24.0, 1e-6, "front rib ymax")


@check("back: one-sided thickness lands on the -normal side only (y 16..20)")
def c07(fx):
    result = core.make_rib(fx.base, fx.wire, 4.0, side="back",
                           plane_normal=App.Vector(0, 1, 0))
    ok(result.isValid() and result.ShapeType == "Solid", "back rib invalid")
    bb = rib_only(fx, result).BoundBox
    approx(bb.YMin, 16.0, 1e-6, "back rib ymin")
    approx(bb.YMax, 20.0, 1e-6, "back rib ymax (profile plane)")


# --- 8-9: profile variants ----------------------------------------------------
@check("rib: ends already touching the walls give the same result")
def c08(fx):
    touching = line_wire((10, 20, 25), (90, 20, 25))
    result = core.make_rib(fx.base, touching, 4.0,
                           plane_normal=App.Vector(0, 1, 0))
    ok(result.ShapeType == "Solid" and result.isValid(), "result invalid")
    expected = fx.BASE_VOLUME + 80.0 * 15.0 * 4.0
    approx(result.Volume, expected, expected * 1e-6, "fused volume")


@check("rib: L-shaped two-edge profile extends both ends to the body")
def c09(fx):
    wire = Part.Wire([
        Part.makeLine(App.Vector(15, 20, 28), App.Vector(50, 20, 28)),
        Part.makeLine(App.Vector(50, 20, 28), App.Vector(50, 20, 22)),
    ])
    # No plane_normal passed: core derives it ((0,1,0)) from the two edges.
    result = core.make_rib(fx.base, wire, 4.0)
    ok(result.ShapeType == "Solid" and result.isValid(), "result invalid")
    expected = fx.BASE_VOLUME + 40.0 * 18.0 * 4.0  # 58880
    approx(result.Volume, expected, expected * 1e-6, "fused volume")
    bb = rib_only(fx, result).BoundBox
    approx(bb.YMin, 18.0, 1e-6, "derived-normal rib ymin")
    approx(bb.YMax, 22.0, 1e-6, "derived-normal rib ymax")


# --- 10-13: guards ------------------------------------------------------------
@check("guard: a closed profile is refused with the 'open wire' message")
def c10(fx):
    v = [App.Vector(20, 20, 15), App.Vector(40, 20, 15), App.Vector(30, 20, 25)]
    closed = Part.makePolygon(v + [v[0]])
    refused(lambda: core.make_rib(fx.base, closed, 4.0), "open wire",
            "closed profile")


@check("guard: a non-planar profile is refused with the 'planar' message")
def c11(fx):
    wire = Part.Wire([
        Part.makeLine(App.Vector(15, 20, 25), App.Vector(50, 20, 25)),
        Part.makeLine(App.Vector(50, 20, 25), App.Vector(50, 20, 22)),
        Part.makeLine(App.Vector(50, 20, 22), App.Vector(80, 24, 22)),
    ])
    refused(lambda: core.make_rib(fx.base, wire, 4.0), "planar",
            "non-planar profile")


@check("guard: a profile missing the body is refused")
def c12(fx):
    missing = line_wire((15, 20, 35), (85, 20, 35))  # above the walls
    refused(lambda: core.make_rib(fx.base, missing, 4.0,
                                  plane_normal=App.Vector(0, 1, 0)),
            "reach the body", "profile above the body")


@check("guard: zero and negative thickness are refused")
def c13(fx):
    refused(lambda: core.make_rib(fx.base, fx.wire, 0.0,
                                  plane_normal=App.Vector(0, 1, 0)),
            "thickness", "zero thickness")
    refused(lambda: core.make_rib(fx.base, fx.wire, -2.0,
                                  plane_normal=App.Vector(0, 1, 0)),
            "thickness", "negative thickness")


# --- 14: parametric feature ---------------------------------------------------
@check("parametric: Rib feature recomputes and follows Thickness changes")
def c14(fx):
    base_obj = fx.doc.addObject("Part::Feature", "BaseBody")
    base_obj.Shape = fx.base
    sketch = fx.doc.addObject("Sketcher::SketchObject", "RibProfile")
    # Sketch plane y=20 with normal +Y: local (lx, ly) -> global (lx, 20, -ly).
    sketch.Placement = App.Placement(
        App.Vector(0, 20, 0), App.Rotation(App.Vector(1, 0, 0), -90))
    sketch.addGeometry(
        Part.LineSegment(App.Vector(15, -25, 0), App.Vector(85, -25, 0)),
        False)
    rib = fx.doc.addObject("Part::FeaturePython", "Rib")
    rib.Proxy = RibFeature(rib)
    rib.Base = base_obj
    rib.Profile = sketch
    fx.doc.recompute()
    ok(rib.Shape.ShapeType == "Solid" and rib.Shape.isValid(),
       "feature shape invalid")
    ok(rib.Side == "Symmetric", "Side is %r" % rib.Side)
    expected = fx.BASE_VOLUME + 80.0 * 15.0 * 4.0
    approx(rib.Shape.Volume, expected, expected * 1e-6, "feature volume")
    rib.Thickness = 6.0
    fx.doc.recompute()
    ok(rib.Shape.ShapeType == "Solid" and rib.Shape.isValid(),
       "feature shape invalid after Thickness edit")
    expected = fx.BASE_VOLUME + 80.0 * 15.0 * 6.0  # 63200
    approx(rib.Shape.Volume, expected, expected * 1e-6,
           "feature volume after Thickness=6")


# --- 15-17: extension and clipping geometry -----------------------------------
@check("rib: arch profile (ends pointing down) fills under the arch exactly")
def c15(fx):
    arch = Part.Wire([
        Part.makeLine(App.Vector(20, 20, 15), App.Vector(20, 20, 25)),
        Part.makeLine(App.Vector(20, 20, 25), App.Vector(80, 20, 25)),
        Part.makeLine(App.Vector(80, 20, 25), App.Vector(80, 20, 15)),
    ])
    result = core.make_rib(fx.base, arch, 4.0)
    ok(result.ShapeType == "Solid" and result.isValid(), "result invalid")
    expected = fx.BASE_VOLUME + 60.0 * 15.0 * 4.0  # 59600
    approx(result.Volume, expected, expected * 1e-6, "fused volume")
    bb = rib_only(fx, result).BoundBox
    approx(bb.XMin, 20.0, 1e-6, "arch rib xmin")
    approx(bb.XMax, 80.0, 1e-6, "arch rib xmax")
    approx(bb.ZMin, 10.0, 1e-6, "arch rib zmin (plate top)")
    approx(bb.ZMax, 25.0, 1e-6, "arch rib zmax")


@check("rib: profile poking above the body bounding box keeps its region")
def c16(fx):
    plate = Part.makeBox(100, 40, 10)
    arch = Part.Wire([
        Part.makeLine(App.Vector(30, 20, 12), App.Vector(30, 20, 20)),
        Part.makeLine(App.Vector(30, 20, 20), App.Vector(70, 20, 20)),
        Part.makeLine(App.Vector(70, 20, 20), App.Vector(70, 20, 12)),
    ])
    result = core.make_rib(plate, arch, 4.0)
    ok(result.ShapeType == "Solid" and result.isValid(), "result invalid")
    expected = 100.0 * 40.0 * 10.0 + 40.0 * 10.0 * 4.0  # 41600
    approx(result.Volume, expected, expected * 1e-6, "fused volume")
    piece = result.cut(plate)
    bb = piece.BoundBox
    approx(bb.ZMin, 10.0, 1e-6, "plate rib zmin (plate top)")
    approx(bb.ZMax, 20.0, 1e-6, "plate rib zmax (arch top)")


@check("rib: profile ends farther than 2 x diag still close against the body")
def c17(fx):
    high = Part.Wire([
        Part.makeLine(App.Vector(40, 20, 250), App.Vector(40, 20, 260)),
        Part.makeLine(App.Vector(40, 20, 260), App.Vector(60, 20, 260)),
        Part.makeLine(App.Vector(60, 20, 260), App.Vector(60, 20, 250)),
    ])
    result = core.make_rib(fx.base, high, 4.0)
    ok(result.ShapeType == "Solid" and result.isValid(), "result invalid")
    expected = fx.BASE_VOLUME + 20.0 * 250.0 * 4.0  # 76000
    approx(result.Volume, expected, expected * 1e-6, "fused volume")
    bb = rib_only(fx, result).BoundBox
    approx(bb.ZMin, 10.0, 1e-6, "blade rib zmin (plate top)")
    approx(bb.ZMax, 260.0, 1e-6, "blade rib zmax (arch top)")


# --- 18: feature-path profile guards ------------------------------------------
@check("guard: multi-wire and disconnected profiles refuse via the feature")
def c18(fx):
    e1 = Part.makeLine(App.Vector(15, 20, 25), App.Vector(40, 20, 25))
    e2 = Part.makeLine(App.Vector(60, 20, 25), App.Vector(85, 20, 25))
    obj = fx.doc.addObject("Part::Feature", "TwoWireProfile")
    obj.Shape = Part.Compound([Part.Wire([e1]), Part.Wire([e2])])
    refused(lambda: RibFeature._profile_wire(obj, []), "single open wire",
            "two-wire profile object")
    refused(lambda: RibFeature._profile_wire(obj, ["Edge1", "Edge2"]),
            "connected wire", "disconnected picked edges")


def main():
    fx = Fixture()
    passed = 0
    failures = []
    for idx, (name, fn) in enumerate(_checks, 1):
        try:
            fn(fx)
        except Exception as exc:  # noqa: BLE001 - report and continue
            failures.append((idx, name, exc))
            print("[FAIL %2d] %s" % (idx, name))
            traceback.print_exc()
        else:
            passed += 1
            print("[ ok  %2d] %s" % (idx, name))
    total = passed + len(failures)
    print("-" * 64)
    print("%d/%d checks pass" % (passed, total))
    if total != EXPECTED_CHECKS:
        print("WARNING: ran %d checks, expected %d -- update EXPECTED_CHECKS"
              % (total, EXPECTED_CHECKS))
    if failures:
        print("FAILURES:")
        for idx, name, exc in failures:
            print("  %2d. %s: %s" % (idx, name, exc))
        return 1
    return 0


# Not guarded by __name__ == "__main__": stock freecadcmd (for example the
# conda-forge 1.1.0 build) does not set __name__ that way, so a guarded
# harness silently runs zero checks and still exits 0. Run unconditionally;
# os._exit propagates the code without tripping freecadcmd's SystemExit
# handling, and the flush beats freecadcmd's buffered stdout.
rc = main()
sys.stdout.flush()
os._exit(rc)
