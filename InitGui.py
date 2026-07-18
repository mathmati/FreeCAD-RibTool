# SPDX-License-Identifier: MIT
"""RibTool addon (GUI-side init).

FreeCAD executes this file at GUI startup for a classic Mod/ install.
Importing freecad.RibTool.init_gui registers the RibTool workbench.
"""
from freecad.RibTool import init_gui  # noqa: F401  (import registers the workbench)
