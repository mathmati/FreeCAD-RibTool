# SPDX-License-Identifier: MIT
"""RibTool addon (App-side init).

FreeCAD executes this file at startup for a classic Mod/ install. The
App side needs no registration: the geometry core
(freecad.RibTool.core) is imported lazily by the command and by the
parametric feature when they actually run. GUI-side workbench
registration happens in InitGui.py.
"""
