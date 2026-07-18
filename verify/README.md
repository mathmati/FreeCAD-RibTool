# RibTool `verify/`: how to run

This tree is the verification package the RibTool README's "Verification
method" section describes:

1. **Headless (`freecadcmd`)**: `headless_regression.py` drives
   `freecad.RibTool.core.make_rib` directly (no GUI): builds a U-bracket
   base (plate + two walls, one solid), draws a straight line profile
   floating between the walls on the mid plane, and asserts the rib
   extends itself to both walls, fuses into one solid, and lands its
   thickness on the expected side(s) of the profile plane. Also covers
   the profile variants (ends already touching, L-shaped two-edge
   profile), the four guards (closed / non-planar / misses body / bad
   thickness), and a parametric `Part::FeaturePython` recompute after a
   Thickness edit. **14 checks.**
2. **GUI driver**: `drivers/rib_driver.py` invokes the real
   `RibCommand.Activated()` (what a toolbar click runs) with the real
   `Gui.Selection` API supplying the body + profile pick and the two Qt
   input dialogs stubbed. **UNVERIFIED as of 2026-07-18**: written but
   never executed (no desktop session in the build environment). Run it
   once manually and fix what breaks before trusting it.

## Requirements

- FreeCAD 1.1+ (`freecadcmd` on PATH for the headless run, `freecad` for
  the GUI driver)
- For the GUI driver: a real desktop session (a window will flash open)

## Run

```bash
# headless regression: the "14/14 checks pass" claim
freecadcmd verify/headless_regression.py
echo $?   # 0 when green; final line prints "14/14 checks pass"

# GUI driver (UNVERIFIED, see above)
freecad verify/drivers/rib_driver.py
```

The GUI driver prints PASS/FAIL, drops a screenshot in
`verify/out/rib_created.png`, and writes a machine-readable
`verify/out/rib_driver.result.txt`. **Use the result file in CI**:
process exit codes from a GUI startup script are not reliable.

## Check inventory (what each README clause maps to)

| README clause | Checks |
|---|---|
| floating line profile extends itself to both walls and fuses | 2-4 |
| exact rib volume (span x height x thickness) | 3 |
| symmetric thickness centred on the profile plane | 5 |
| one-sided thickness lands on the expected side | 6-7 |
| ends already touching the body also work | 8 |
| L-shaped two-edge profile, derived plane normal | 9 |
| guard: closed profile | 10 |
| guard: non-planar profile | 11 |
| guard: profile misses the body | 12 |
| guard: zero/negative thickness | 13 |
| parametric recompute follows Thickness edits | 14 |
| real command via real `Gui.Selection` | `drivers/rib_driver.py` (UNVERIFIED) |

## Notes

- If the headless count ever stops being 14, **update both** the script's
  `EXPECTED_CHECKS` and the README's "14/14 checks pass" line. Keeping
  them pinned together is the whole point.
- `verify/out-headless.txt` is the captured output of the last green
  run, kept as the run log the README cites.
