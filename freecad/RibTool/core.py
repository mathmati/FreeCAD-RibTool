# SPDX-License-Identifier: MIT
"""RibTool core geometry: build a rib (thin wall) from an open profile.

App-side only, no GUI imports, so this module is headless-testable under
freecadcmd. The one public entry point is ``make_rib``.

Supported v1 case: an open, planar profile wire (one or more connected
straight edges) whose natural extension intersects the base body at both
ends, the classic rib-between-two-walls. The profile does not have to
touch the body: each end is extended along its own tangent until it hits
solid material. A profile that already touches the body at both ends
works too (zero-length extension).

Algorithm, all in the profile plane P with normal N:

1. Section the base shape with P -> S, the body cross-section in P.
2. Extend both profile ends along their end-edge directions until each
   ray hits body material, and stop just inside the first material it
   meets (a miss here is the "does not reach the body" refusal).
3. Close the extended profile into a face H on either side of the
   profile (the closing edges run just past the body bounding box), clip
   H to the clip rectangle B in P (the body bounding box grown to cover
   the profile), and score each side by the area of B-side body material
   (G.common(S)). The side with more body material is where the rib
   grows toward.
4. The rib 2D region is G.cut(S): the part of the clipped closing face
   not already occupied by the body. Only region faces that touch the
   profile are kept.
5. Extrude the region along N by the thickness (symmetric: t/2 each
   way; front/back: one-sided), fuse with the base shape, refine with
   removeSplitter(), and validate that the result is a single solid.
"""
import FreeCAD as App
import Part

_TOL = 1e-6  # mm; planarity / touch / area tolerance


class RibError(Exception):
    """A user-facing refusal: this profile/body combination is unsupported."""


def _as_wire(profile):
    """Normalise an Edge / Wire / single-wire Compound to a Part.Wire."""
    if isinstance(profile, Part.Wire):
        return profile
    if isinstance(profile, Part.Edge):
        return Part.Wire([profile])
    wires = profile.Wires
    if len(wires) == 1:
        return wires[0]
    if not wires and profile.Edges:
        return Part.Wire(profile.Edges)
    raise RibError(
        "RibTool: the profile must be a single open wire (got %d wires)."
        % len(wires))


def _profile_plane(wire, points, plane_normal):
    """Return the unit plane normal N, or raise RibError.

    With an explicit normal the wire only has to lie in a plane with that
    normal. Without one the normal is derived from the edge directions,
    which fails for a single straight line (it lies in a fan of planes).
    """
    p0 = points[0]
    if plane_normal is not None:
        n = App.Vector(plane_normal)
        if n.Length < _TOL:
            raise RibError("RibTool: plane_normal must be a non-zero vector.")
        n.normalize()
    else:
        n = None
        d0 = None
        for i in range(len(points) - 1):
            d = points[i + 1] - points[i]
            if d.Length < _TOL:
                continue
            d.normalize()
            if d0 is None:
                d0 = d
                continue
            cross = d0.cross(d)
            if cross.Length > 1e-9:
                n = cross
                n.normalize()
                break
        if n is None:
            raise RibError(
                "RibTool: a single straight line does not define a plane; "
                "draw the profile on a sketch plane or pass plane_normal.")
    for p in points:
        if abs((p - p0).dot(n)) > _TOL:
            raise RibError(
                "RibTool: the profile is not planar; "
                "a rib needs a flat profile plane.")
    return n


def _extension_into_body(base_shape, point, direction):
    """Extension length along ``direction`` that puts the end just inside
    the first body material the ray meets (the midpoint of the first
    ray/body intersection span), or None when the ray misses the body.

    Stopping inside the first material chunk matters: an extension that
    overshoots far past the body drags the closing polygon through body
    material on the wrong side of the profile and distorts the side
    scoring, and one that stops short leaks the region sideways.
    """
    centre = base_shape.BoundBox.Center
    length = 2.0 * (base_shape.BoundBox.DiagonalLength
                    + point.distanceToPoint(centre))
    ray = Part.makeLine(point, point + direction * length)
    common = base_shape.common(ray)
    spans = []
    for edge in common.Edges:
        if edge.Length <= 1e-7:
            continue
        ts = [(vx.Point - point).dot(direction) for vx in edge.Vertexes]
        spans.append((min(ts), max(ts)))
    if not spans:
        if base_shape.distToShape(Part.Vertex(point))[0] <= _TOL:
            return 0.0  # touches the body at a point; nothing to cross
        return None
    t_in, t_out = min(spans)
    return 0.5 * (t_in + t_out)


def make_rib(base_shape, profile_wire, thickness, side="symmetric",
             plane_normal=None):
    """Build a rib on ``base_shape`` from ``profile_wire`` and return the
    fused single solid.

    ``side`` is "symmetric" (thickness t/2 each way along the plane
    normal), "front" (all of t along +normal) or "back" (along -normal).
    ``plane_normal`` is required when the profile is a single straight
    line (its plane is then ambiguous); for multi-direction profiles it
    can be omitted and is derived from the profile.

    Raises RibError with a friendly message on unsupported input:
    closed profile, non-planar profile, profile that misses the body,
    zero or negative thickness.
    """
    if thickness <= 0:
        raise RibError("RibTool: thickness must be greater than zero.")
    side_key = str(side).strip().lower()
    if side_key not in ("symmetric", "front", "back"):
        raise RibError(
            "RibTool: side must be 'symmetric', 'front', or 'back'.")

    wire = _as_wire(profile_wire)
    if wire.isClosed():
        raise RibError(
            "RibTool: the profile must be an open wire, not a closed loop.")
    points = [v.Point for v in wire.OrderedVertexes]
    if len(points) < 2 or points[0].distanceToPoint(points[-1]) < _TOL:
        raise RibError(
            "RibTool: the profile is degenerate "
            "(needs at least two distinct points).")

    normal = _profile_plane(wire, points, plane_normal)

    # In-plane axes: u along the profile chord, v = N x u.
    u = points[-1] - points[0]
    if u.Length < _TOL:
        raise RibError(
            "RibTool: the profile is degenerate "
            "(needs at least two distinct points).")
    u.normalize()
    v = normal.cross(u)

    bbox = base_shape.BoundBox
    corners = [App.Vector(x, y, z)
               for x in (bbox.XMin, bbox.XMax)
               for y in (bbox.YMin, bbox.YMax)
               for z in (bbox.ZMin, bbox.ZMax)]
    us = [(c - points[0]).dot(u) for c in corners]
    vs = [(c - points[0]).dot(v) for c in corners]
    # The clip rectangle must cover the profile as well as the body: a
    # profile that pokes past the body bounding box (a rib standing on a
    # flat plate, drawn taller than the plate) still keeps its region.
    us += [(pt - points[0]).dot(u) for pt in points]
    vs += [(pt - points[0]).dot(v) for pt in points]
    umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
    diag = bbox.DiagonalLength

    def uv(uu, vv):
        return points[0] + u * uu + v * vv

    # Both profile ends must reach the body, either by touching it or by
    # a tangent extension ray that hits solid material.
    t_start = points[0] - points[1]
    t_end = points[-1] - points[-2]
    if t_start.Length < _TOL or t_end.Length < _TOL:
        raise RibError(
            "RibTool: the profile is degenerate "
            "(needs at least two distinct points).")
    t_start.normalize()
    t_end.normalize()
    ext_start = _extension_into_body(base_shape, points[0], t_start)
    ext_end = _extension_into_body(base_shape, points[-1], t_end)
    if ext_start is None or ext_end is None:
        raise RibError(
            "RibTool: the profile does not reach the body at both "
            "ends; extend it so both ends point into solid material.")

    # B: the clip rectangle in the profile plane (body bounding box grown
    # to cover the profile).
    b_face = Part.Face(Part.makePolygon(
        [uv(umin, vmin), uv(umax, vmin), uv(umax, vmax),
         uv(umin, vmax), uv(umin, vmin)]))

    # S: the body cross-section in the profile plane.
    section = base_shape.common(b_face)
    s_faces = [f for f in section.Faces if f.Area > _TOL]
    if not s_faces:
        raise RibError(
            "RibTool: the profile plane does not intersect the body.")

    # Extend each end just into the first body material its ray meets and
    # close the region on each side of the profile; the winning side
    # holds more body material.
    q_start = points[0] + t_start * ext_start
    q_end = points[-1] + t_end * ext_end

    def region_on_side(v_close):
        """(clip_face G, body-area score) for closing at v = v_close."""
        polygon = ([q_start] + points + [q_end,
                   uv((q_end - points[0]).dot(u), v_close),
                   uv((q_start - points[0]).dot(u), v_close)])
        deduped = []
        for pt in polygon:
            if not deduped or (pt - deduped[-1]).Length > _TOL:
                deduped.append(pt)
        deduped.append(deduped[0])
        h_face = Part.Face(Part.makePolygon(deduped))
        g_face = h_face.common(b_face)
        score = sum(f.Area for f in g_face.common(section).Faces
                    if f.Area > _TOL)
        return g_face, score

    candidates = []
    for v_close in (vmin - diag, vmax + diag):
        try:
            candidates.append(region_on_side(v_close))
        except Exception:
            continue  # a self-intersecting closing polygon scores zero
    if not candidates:
        raise RibError(
            "RibTool: found no region to fill between the profile "
            "and the body.")
    g_face, _score = max(candidates, key=lambda item: item[1])

    # The rib region: the part of G not already occupied by the body,
    # restricted to faces that actually touch the profile.
    region = g_face.cut(section)
    r_faces = [f for f in region.Faces
               if f.Area > _TOL and f.distToShape(wire)[0] <= _TOL]
    if not r_faces:
        raise RibError(
            "RibTool: found no region to fill between the profile "
            "and the body.")

    tools = []
    for face in r_faces:
        if side_key == "symmetric":
            shifted = face.copy()
            shifted.translate(normal * (-thickness / 2.0))
            tools.append(shifted.extrude(normal * thickness))
        elif side_key == "front":
            tools.append(face.extrude(normal * thickness))
        else:  # back
            tools.append(face.extrude(normal * (-thickness)))

    fused = base_shape.fuse(tools).removeSplitter()
    if fused.isNull() or not fused.isValid():
        raise RibError("RibTool: the rib geometry failed to build "
                       "(invalid result).")
    solids = fused.Solids
    if len(solids) != 1:
        raise RibError(
            "RibTool: the rib did not fuse into a single solid with "
            "the body.")
    return solids[0]
