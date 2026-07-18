# SPDX-License-Identifier: MIT
"""Parametric document object for RibTool ribs.

App-side only (no GUI imports) so a Rib feature recomputes identically
in freecadcmd and in the GUI. The GUI command in commands.py creates
these; the proxy class must stay importable for saved documents to
restore.
"""
import FreeCAD as App
import Part

from . import core


class RibFeature(object):
    """Proxy for a ``Part::FeaturePython`` rib.

    Properties (all on the object, group "Rib"):
      Thickness  App::PropertyLength       rib wall thickness, mm
      Side       App::PropertyEnumeration  Symmetric / Front / Back
      Base       App::PropertyLink         the solid body the rib fuses into
      Profile    App::PropertyLinkSub      sketch/wire/edge(s) open profile
    """

    def __init__(self, obj=None):
        if obj is not None:
            self.attach(obj)

    def attach(self, obj):
        if not hasattr(obj, "Thickness"):
            obj.addProperty("App::PropertyLength", "Thickness", "Rib",
                            "Rib wall thickness").Thickness = 4.0
        if not hasattr(obj, "Side"):
            obj.addProperty("App::PropertyEnumeration", "Side", "Rib",
                            "Which side of the profile plane the thickness "
                            "goes: Symmetric splits it, Front/Back put all "
                            "of it on one side of the plane")
            obj.Side = ["Symmetric", "Front", "Back"]
            obj.Side = "Symmetric"
        if not hasattr(obj, "Base"):
            obj.addProperty("App::PropertyLink", "Base", "Rib",
                            "Solid body the rib is fused into")
        if not hasattr(obj, "Profile"):
            obj.addProperty("App::PropertyLinkSub", "Profile", "Rib",
                            "Open planar profile (sketch, wire, or edges)")

    def onDocumentRestored(self, obj):
        self.attach(obj)

    def execute(self, obj):
        if obj.Base is None:
            raise core.RibError("RibTool: no Base body is linked.")
        base_shape = obj.Base.Shape
        if not base_shape.Solids:
            raise core.RibError("RibTool: Base must be a solid body.")
        profile_obj, subnames = self._profile_link(obj)
        wire = self._profile_wire(profile_obj, subnames)
        obj.Shape = core.make_rib(
            base_shape, wire, obj.Thickness.Value,
            side=obj.Side.lower(),
            plane_normal=self._plane_normal(profile_obj))

    @staticmethod
    def _profile_link(obj):
        link = obj.Profile
        if link is None:
            raise core.RibError("RibTool: no Profile is linked.")
        if isinstance(link, tuple):
            return link[0], list(link[1])
        return link, []

    @staticmethod
    def _profile_wire(profile_obj, subnames):
        shape = profile_obj.Shape
        if subnames:
            edges = [shape.getElement(name) for name in subnames]
            try:
                return Part.Wire(edges)
            except Part.OCCError:
                raise core.RibError(
                    "RibTool: the selected profile edges do not form a "
                    "single connected wire.")
        wires = shape.Wires
        if len(wires) == 1:
            return wires[0]
        if len(wires) > 1:
            raise core.RibError(
                "RibTool: the profile must be a single open wire; "
                "the Profile object has %d wires." % len(wires))
        if shape.Edges:
            try:
                return Part.Wire(shape.Edges)
            except Part.OCCError:
                raise core.RibError(
                    "RibTool: the profile edges do not form a "
                    "single connected wire.")
        raise core.RibError(
            "RibTool: the Profile object has no wire or edges.")

    @staticmethod
    def _plane_normal(profile_obj):
        """The sketch plane normal when the profile is a sketch; else None
        (core derives it, or refuses a bare single line)."""
        if profile_obj.TypeId.startswith("Sketcher::"):
            return profile_obj.Placement.Rotation.multVec(
                App.Vector(0, 0, 1))
        return None
