# FreeCAD RibTool

SolidWorks-style ribs for FreeCAD: sketch an open profile (usually a
single straight line) between two walls, give it a thickness, and the
rib extends itself to the body and fuses with it as one parametric
feature. Draw a line, get a wall.

## Why

FreeCAD has no good way to create thin elements. The tracking issue is
[FreeCAD/FreeCAD#10538](https://github.com/FreeCAD/FreeCAD/issues/10538),
"PartDesign: No good way to create walls / thin extrusions / ribs": open
since 2023-09-04, with 9 reactions and 11 comments as of 2026-07-18,
labelled Mod: Part Design, Type: Feature, and GSoC, unassigned and
unbuilt. The workarounds the issue lists (SheetMetal add base,
SubShapeBinder with a filled offset, Part 2D offset, Arch Wall) are all
multi-step detours for what SolidWorks' Rib and Fusion 360's Rib do as
one feature.

Prior art, checked 2026-07-18:

- **Part workbench Thickness** hollows out an existing solid by opening
  selected faces. It works on faces of a solid, not on open profiles,
  and cannot start from a sketch line.
- **Part 2D offset + Pad** can fake a rib from a closed offset loop in
  several steps; it does not extend an open profile to the body.
- **SheetMetal workbench** is a different problem: folded sheet-metal
  parts of constant gauge with flat patterns. A rib between two walls
  is not a sheet-metal bend.
- **PartDesign** has no rib or thin-wall feature at all, which is
  exactly what #10538 asks for.

This addon pairs with my PushPull addon (click a face, drag, done):
PushPull moves existing faces, RibTool turns a drawn line into a new
wall. It is an addon, not a core PR, so it cannot close #10538; it does
cover the everyday rib case today, and the geometry core is the part a
real PartDesign Rib feature would need anyway.

## What it does (v1 scope)

1. Draw the profile: an open, planar wire, typically one straight line,
   on a sketch plane that cuts through the part. The mid plane between
   two walls is the classic case. The line does not have to touch the
   body.
2. Select the body first, then the profile (a sketch, a wire, or a
   single edge), and run **RibTool -> Create rib**.
3. Enter a thickness in the Qt dialog and pick a side: Symmetric (half
   the thickness each way), Front, or Back (all of it on one side of
   the profile plane).
4. The command creates a parametric `Part::FeaturePython` "Rib" with
   properties `Thickness`, `Side`, `Base` (link), and `Profile` (link).
   The geometry extends both profile ends along their end-edge
   direction until they hit solid material, closes the region against
   the body's cross-section in the profile plane, extrudes it by the
   thickness, and fuses everything into one valid solid. Editing
   `Thickness` or `Side` later recomputes it, inside the normal undo
   stack (one "Create rib" transaction per run).

**Shipped scope: the full extend-to-body version, not the fallback.**
Both profile ends are extended until they hit the body; an
ends-already-touching profile is the degenerate case and also works. If
either end cannot reach the body, the command refuses with a message
instead of building a partial wall.

### Guards (friendly messages, not crashes)

- Closed profile -> "the profile must be an open wire, not a closed
  loop."
- Non-planar profile -> "the profile is not planar."
- Profile that misses the body at either end -> "the profile does not
  reach the body at both ends."
- Zero or negative thickness -> "thickness must be greater than zero."
- A bare single line not drawn on a sketch has an ambiguous thickness
  direction; the command takes the plane from the sketch. (`core.make_rib`
  accepts an explicit `plane_normal` for that case.)

## How the rib region is found

The geometry is plain OCC/Part boolean work, all in the profile plane
P: section the body with P to get its cross-section S; extend both
profile ends until each end ray hits body material, stopping just
inside the first material it meets (a miss at either end is a refusal);
close the extended profile into a face on each side of the profile,
clip it to the clip rectangle (the body bounding box grown to cover the
profile), and keep the side
whose clip overlaps more body material (that is the side the rib grows
toward); subtract S, which leaves the void between the profile and the
body, bounded on all other sides by the body; extrude that region by
the thickness, fuse, refine with `removeSplitter()`, and validate a
single solid. Every step is an exact boolean on planar faces, so rib
dimensions come out exact (the regression pins volumes at 1e-6 relative
tolerance).

## Verification method (what was and wasn't synthesized)

Built and verified against a real, installed FreeCAD 1.1 (not a mock),
headless:

- `verify/headless_regression.py`, run with `freecadcmd`, builds a
  U-bracket (100 x 40 x 10 plate, two 10 x 40 x 20 walls, one solid,
  56000 mm3) and a straight profile line floating 5 mm short of each
  wall on the mid plane. Checks: single valid fused solid; exact volume
  56000 + 80 x 15 x 4 = 60800 mm3; rib touches both walls and sits on
  the plate (bounding-box extrema at the wall inner faces and the plate
  top); symmetric thickness centred on the plane (y 18..22 for a 4 mm
  rib); one-sided Front/Back land only on the expected side; an
  ends-already-touching profile gives the identical result; an L-shaped
  two-edge profile extends both ends (one sideways into a wall, one
  down into the plate); the four guards refuse with their messages; a
  parametric `Part::FeaturePython` Rib recomputes and its volume
  follows a Thickness edit from 4 to 6 mm. **14/14 checks pass** on
  FreeCAD 1.1.1 (1.1.1R20260414), bundled Python 3.11.14, Windows 11.
  Run log: `verify/out-headless.txt`. A later review pass added four
  checks (arch profile, profile poking above the body bounding box,
  profile ends farther than twice the bbox diagonal, multi-wire and
  disconnected profile refusals through the feature path); 18/18 pass
  on FreeCAD 1.1.0 (conda, Linux).
- `verify/drivers/rib_driver.py` drives the real GUI command (real
  `Gui.Selection` for the body + profile pick, stubbed Qt dialogs) but
  is **UNVERIFIED as of 2026-07-18**: the build environment had no
  desktop session, so it has never been executed. The GUI-only code
  (selection parsing, the dialogs, the transaction wrapper) is covered
  by inspection and by the code paths it shares with the headless
  feature check, nothing more.

## Requirements

FreeCAD 1.1+ (developed and verified on 1.1.1). No third-party Python
dependencies beyond what FreeCAD itself ships (`PySide` for the
dialogs).

## Known gaps (disclosed up front)

- Scope is the rib-between-two-walls case: an open, planar profile of
  straight edges whose natural extension hits the body at both ends.
  Profiles that would need a curved extension path are refused or
  misbehave; nothing smarter is attempted.
- Curved profile edges (arcs, splines) are untested: the extension
  direction at each end is the chord between the last two vertices, not
  a true curve tangent.
- Not a PartDesign feature: the result is a `Part::FeaturePython` fused
  solid next to the Body tree, not a feature inside it. Real PartDesign
  integration (a Rib that consumes the Body tip and becomes the new
  tip) is future work, and is what #10538 ultimately needs.
- The side the rib grows toward is chosen by where more body material
  lies in the profile plane. A profile placed symmetrically (equal
  material on both sides) picks a side deterministically, but maybe not
  the one you meant.
- One rib per command run; re-invoke for the next one. If the boolean
  region comes out as several faces, only those touching the profile
  are kept.
- Not internationalized (UI strings are plain Python, not
  `QT_TRANSLATE_NOOP`-wrapped).
- No GUI screenshots yet; the GUI driver is unverified (see
  "Verification method" above).

## License

MIT, see `LICENSE`.

## Transparency

Built with AI assistance (Kimi Code CLI); verified against a real
installed FreeCAD 1.1.1 and reviewed by a human.
