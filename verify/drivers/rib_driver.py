# UNVERIFIED 2026-07-18: written for manual GUI runs but never executed --
# the build environment had no desktop session. Run it once in a real
# FreeCAD GUI session and fix what breaks before trusting it.
# SPDX-License-Identifier: MIT
"""verify/drivers/rib_driver.py -- GUI driver for the real RibTool command.

Run in a real desktop session (a window will flash open):

    freecad verify/drivers/rib_driver.py

What it does: builds the README's U-bracket as a Part::Feature plus a
Sketcher line profile on the mid plane, selects them with the real
Gui.Selection API (body first, profile second), stubs the two Qt input
dialogs (thickness 4 mm, side Symmetric), and invokes the real
RibCommand.Activated() -- exactly what a toolbar click runs. Asserts a
parametric Part::FeaturePython Rib exists with a single solid of the
expected volume, then drops a screenshot in verify/out/rib_created.png
and a machine-readable verify/out/rib_driver.result.txt. Use the result
file to judge success: process exit codes from a GUI startup script are
not reliable.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(_HERE))
_OUT = os.path.join(_REPO_ROOT, "verify", "out")
try:
    import freecad  # FreeCAD's own namespace package
    freecad.__path__ = [os.path.join(_REPO_ROOT, "freecad")] + list(freecad.__path__)
except ImportError:
    sys.path.insert(0, _REPO_ROOT)

import FreeCAD as App  # noqa: E402
import FreeCADGui as Gui  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402  # makes Sketcher::SketchObject creatable
from PySide import QtWidgets  # noqa: E402

from freecad.RibTool import commands  # noqa: E402

RESULT_PATH = os.path.join(_OUT, "rib_driver.result.txt")
SHOT_PATH = os.path.join(_OUT, "rib_created.png")


def pump(count=20):
    for _ in range(count):
        Gui.updateGui()
        QtWidgets.QApplication.processEvents()


def main():
    os.makedirs(_OUT, exist_ok=True)
    doc = App.newDocument("RibToolGuiVerify")

    plate = Part.makeBox(100, 40, 10)
    wall1 = Part.makeBox(10, 40, 20)
    wall1.translate(App.Vector(0, 0, 10))
    wall2 = Part.makeBox(10, 40, 20, App.Vector(90, 0, 10))
    body = doc.addObject("Part::Feature", "BaseBody")
    body.Shape = plate.fuse([wall1, wall2]).removeSplitter()

    sketch = doc.addObject("Sketcher::SketchObject", "RibProfile")
    sketch.Placement = App.Placement(
        App.Vector(0, 20, 0), App.Rotation(App.Vector(1, 0, 0), -90))
    sketch.addGeometry(
        Part.LineSegment(App.Vector(15, -25, 0), App.Vector(85, -25, 0)),
        False)
    doc.recompute()

    # Stub the two input dialogs: thickness 4 mm, side Symmetric.
    QtWidgets.QInputDialog.getDouble = staticmethod(
        lambda *a, **k: (4.0, True))
    QtWidgets.QInputDialog.getItem = staticmethod(
        lambda *a, **k: ("Symmetric", True))

    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(body)
    Gui.Selection.addSelection(sketch)

    command = commands.RibCommand()
    command.Activated()  # exactly what a toolbar click runs
    pump()

    rib = doc.getObject("Rib")
    problems = []
    if rib is None:
        problems.append("no Rib object was created")
    else:
        if rib.TypeId != "Part::FeaturePython":
            problems.append("Rib TypeId is %s" % rib.TypeId)
        if rib.Shape.isNull() or len(rib.Shape.Solids) != 1:
            problems.append("Rib is not a single solid")
        expected = 56000.0 + 80.0 * 15.0 * 4.0
        if abs(rib.Shape.Volume - expected) > expected * 1e-6:
            problems.append("Rib volume %r != %r" % (rib.Shape.Volume,
                                                     expected))

    view = Gui.ActiveDocument.ActiveView
    view.viewAxonometric()
    view.fitAll()
    pump()
    view.saveImage(SHOT_PATH, 1280, 1024, "Current")

    with open(RESULT_PATH, "w") as handle:
        handle.write("PASS\n" if not problems else "FAIL\n")
        for problem in problems:
            handle.write("- %s\n" % problem)
    print("rib_driver: %s (see %s)"
          % ("PASS" if not problems else "FAIL: %s" % problems, RESULT_PATH))
    return 0 if not problems else 1


main()
