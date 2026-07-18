# SPDX-License-Identifier: MIT
"""RibTool workbench package (modern namespaced layout).

Importing this package has no side effects beyond making the submodules
importable -- workbench and command registration happens in init_gui.py,
imported once by FreeCAD when the GUI loads this addon. Nothing here does
GUI work or other expensive work at import time.
"""
