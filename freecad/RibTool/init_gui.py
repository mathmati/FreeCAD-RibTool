# SPDX-License-Identifier: MIT
"""Workbench registration for the RibTool addon.

Importing this module registers the workbench with Gui.addWorkbench(...).
The repo-root InitGui.py does that import for a classic Mod/ install.
No network access or other expensive work happens at import/startup
time -- the tool only acts on explicit user action (activating the
command with a body and a profile selected).
"""
import os

import FreeCADGui as Gui


class RibToolWorkbench(Gui.Workbench):
    MenuText = "RibTool"
    ToolTip = ("SolidWorks-style ribs: sketch an open profile between "
               "two walls, the rib extends to the body and fuses with it")
    Icon = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "Resources",
        "Icons",
        "ribtool.svg",
    )

    def Initialize(self):
        # Import side effect registers the command with Gui.addCommand.
        from . import commands

        commands.register()
        self.appendToolbar("RibTool", [commands.COMMAND_NAME])
        self.appendMenu("RibTool", [commands.COMMAND_NAME])

    def Activated(self):
        pass

    def Deactivated(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"  # exact string, mandatory, do not change


Gui.addWorkbench(RibToolWorkbench())
