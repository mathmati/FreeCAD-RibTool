# SPDX-License-Identifier: MIT
"""GUI command for RibTool: "RibTool: create rib".

Flow: read the current selection (first a solid body, then a sketch,
wire, or edge profile), prompt for a thickness and a side with plain Qt
input dialogs, then create a parametric ``Part::FeaturePython`` Rib
(feature.py) inside an undoable document transaction. The geometry lives
in core.py; refusals come back as RibError and are shown as friendly
messages, never tracebacks.
"""
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from . import core
from .feature import RibFeature

COMMAND_NAME = "RibTool_CreateRib"


def _icon_path():
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))),
        "Resources", "Icons", "ribtool.svg")


def _warn(text):
    App.Console.PrintWarning(text + "\n")
    QtWidgets.QMessageBox.warning(None, "RibTool", text)


def _parse_selection(sel):
    """(body_obj, profile_obj, edge_subnames) or (None, error_message)."""
    if len(sel) < 2:
        return (None,
                "RibTool: select the body first, then the rib profile "
                "(a sketch, wire, or edge), in that order.")
    body = sel[0].Object
    if not hasattr(body, "Shape") or not body.Shape.Solids:
        return (None,
                "RibTool: the first selection must be a solid body "
                "(an object with a solid shape).")
    profile_sel = sel[1]
    profile_obj = profile_sel.Object
    if not hasattr(profile_obj, "Shape"):
        return (None,
                "RibTool: the second selection must be a sketch, wire, "
                "or edge profile.")
    # SelectionObject carries SubElementNames in 1.1.1; SubNames is the
    # older/console alias. Accept either.
    raw_subs = getattr(profile_sel, "SubNames", None)
    if raw_subs is None:
        raw_subs = getattr(profile_sel, "SubElementNames", [])
    subnames = [name for name in raw_subs if name.startswith("Edge")]
    if not subnames:
        shape = profile_obj.Shape
        if len(shape.Wires) > 1:
            return (None,
                    "RibTool: the profile must be a single open wire; "
                    "the selected object has %d wires." % len(shape.Wires))
        if not shape.Wires and not shape.Edges:
            return (None,
                    "RibTool: the selected profile object has no wire "
                    "or edges.")
    return ((body, profile_obj, subnames), None)


class RibCommand(object):
    """Create a parametric rib from a body + open profile selection."""

    def GetResources(self):
        return {
            "MenuText": "Create rib",
            "ToolTip": "Create a rib: select a body, then an open profile "
                       "(sketch, wire, or edge) between two walls; the rib "
                       "extends itself to the body and fuses with it",
            "Pixmap": _icon_path(),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        doc = App.ActiveDocument
        if doc is None:
            return
        parsed, error = _parse_selection(Gui.Selection.getSelectionEx())
        if parsed is None:
            _warn(error)
            return
        body, profile_obj, subnames = parsed

        thickness, accepted = QtWidgets.QInputDialog.getDouble(
            None, "RibTool", "Rib thickness (mm):", 4.0, 0.001, 10000.0, 2)
        if not accepted:
            return
        sides = ["Symmetric", "Front (+plane normal)", "Back (-plane normal)"]
        side_text, accepted = QtWidgets.QInputDialog.getItem(
            None, "RibTool", "Thickness side:", sides, 0, False)
        if not accepted:
            return
        side = side_text.split(" ")[0]  # "Symmetric" / "Front" / "Back"

        doc.openTransaction("Create rib")
        try:
            rib = doc.addObject("Part::FeaturePython", "Rib")
            rib.Proxy = RibFeature(rib)
            rib.Base = body
            rib.Profile = (profile_obj, subnames) if subnames else profile_obj
            rib.Thickness = thickness
            rib.Side = side
            doc.recompute()
            if rib.Shape.isNull() or len(rib.Shape.Solids) != 1:
                raise core.RibError(
                    "RibTool: the rib did not recompute to a single solid; "
                    "see the report view for details.")
        except core.RibError as exc:
            doc.abortTransaction()
            _warn(str(exc))
            return
        except Exception:
            doc.abortTransaction()
            raise
        doc.commitTransaction()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(rib)


def register():
    Gui.addCommand(COMMAND_NAME, RibCommand())
