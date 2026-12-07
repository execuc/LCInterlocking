"""Integration tests run with FreeCAD's Python modules on the import path."""

import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import FreeCAD
import FreeCADGui

# Headless FreeCAD does not register workbench commands.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if not FreeCAD.GuiUp:
    FreeCAD.Gui = FreeCADGui
    FreeCADGui.addCommand = lambda *args: None

from MakeBoxPanel import GroupBox
from panel import selection
from panel.crosspiece import CrossPieceGroup
from panel.multiplejoins import MultipleJoinGroup
from lasercut.material import MaterialProperties
from lasercut.tabproperties import TabProperties


class VarSetTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("VarSetTest")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.variables = self.doc.addObject("App::VarSet", "Variables")
        self.variables.addProperty("App::PropertyLength", "PanelLength")
        self.variables.PanelLength = 30
        self.board = self.doc.addObject("Part::Box", "Board")
        self.board.Width = 20
        self.board.Height = 3
        self.board.setExpression("Length", "Variables.PanelLength")
        self.doc.recompute()

    def test_mixed_selection(self):
        mixed_selection = [
            SimpleNamespace(Object=self.variables, SubObjects=(), SubElementNames=()),
            SimpleNamespace(Object=self.board,
                            SubObjects=(self.board.Shape.Face1,),
                            SubElementNames=("Face1",)),
        ]
        original_selection = getattr(FreeCADGui, "Selection", None)
        FreeCADGui.Selection = SimpleNamespace(getSelectionEx=lambda: mixed_selection)
        self.addCleanup(setattr, FreeCADGui, "Selection", original_selection)
        self.assertEqual(selection.get_freecad_objects_list(), [self.board])
        faces = selection.get_freecad_faces_objects_list()
        self.assertEqual([(face["freecad_object"], face["name"]) for face in faces],
                         [(self.board, "Face1")])

    def check_recompute(self, proxy_type):
        joint = self.doc.addObject("Part::FeaturePython", "Joint")
        proxy_type(joint)
        joint.parts.lst.append(MaterialProperties(
            name=self.board.Name, label=self.board.Label, freecad_object=self.board
        ))
        joint.need_recompute = True
        self.doc.recompute()
        output, = joint.generatedParts
        self.assertTrue(math.isclose(output.Shape.BoundBox.XLength, 30))
        downstream = self.doc.addObject("Part::Mirroring", "Mirror")
        downstream.Source = output
        self.doc.recompute()
        self.variables.PanelLength = 45
        self.doc.recompute()
        self.assertAlmostEqual(downstream.Shape.BoundBox.XLength, 45)
        self.assertEqual(joint.generatedParts, [output])
        self.assertTrue(math.isclose(output.Shape.BoundBox.XLength, 45))

    def test_interlocking_recomputes_from_varset(self):
        self.check_recompute(MultipleJoinGroup)

    def test_crosspiece_recomputes_from_varset(self):
        self.check_recompute(CrossPieceGroup)

    def test_box_dimensions_recompute_from_varset(self):
        box = self.doc.addObject("Part::FeaturePython", "Box")
        GroupBox(box)
        box.setExpression("Length", "Variables.PanelLength")
        self.doc.recompute()
        outputs = list(box.parts)
        self.assertTrue(outputs)
        self.assertAlmostEqual(max(p.Shape.BoundBox.XLength for p in outputs), 30)

        self.variables.PanelLength = 45
        self.doc.recompute()
        self.assertEqual(list(box.parts), outputs)
        self.assertAlmostEqual(max(p.Shape.BoundBox.XLength for p in outputs), 45)
        self.assertAlmostEqual(box.box_properties.length, 45)

    def test_legacy_box_dimensions_are_migrated(self):
        box = self.doc.addObject("Part::FeaturePython", "Box")
        proxy = GroupBox(box)
        for name in ("Length", "Width", "Height", "Thickness"):
            box.removeProperty(name)
        box.box_properties.length = 195
        proxy.onDocumentRestored(box)
        self.doc.recompute()
        self.assertAlmostEqual(box.Length.Value, 195)
        self.assertAlmostEqual(max(p.Shape.BoundBox.XLength for p in box.parts), 195)

    def test_tab_and_slot_recompute_after_reopening(self):
        wall = self.doc.addObject("Part::Box", "Wall")
        wall.Length, wall.Width, wall.Height = 3, 20, 30
        wall.Placement.Base.z = -13
        wall.setExpression("Placement.Base.x", "Variables.PanelLength")
        self.doc.recompute()

        joint = self.doc.addObject("Part::FeaturePython", "Joint")
        MultipleJoinGroup(joint)
        for source in (self.board, wall):
            joint.parts.lst.append(MaterialProperties(
                name=source.Name, label=source.Label, freecad_object=source
            ))
        joint.faces.lst.append(TabProperties(
            freecad_obj_name=self.board.Name, face_name="Face2",
            freecad_face=self.board.Shape.Face2, tab_type=TabProperties.TYPE_TAB
        ))
        joint.need_recompute = True
        self.doc.recompute()
        tab, slot = joint.generatedParts
        self.assertGreater(tab.Shape.Volume, self.board.Shape.Volume)
        self.assertLess(slot.Shape.Volume, wall.Shape.Volume)

        with TemporaryDirectory() as directory:
            filename = str(Path(directory) / "VarSet.FCStd")
            self.doc.saveAs(filename)
            joint_name = joint.Name
            output_names = [output.Name for output in joint.generatedParts]
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(filename)

            self.doc.Variables.PanelLength = 45
            self.doc.recompute()
            tab, slot = self.doc.getObject(joint_name).generatedParts
            self.assertEqual([tab.Name, slot.Name], output_names)
            self.assertGreater(tab.Shape.BoundBox.XMax, 45)
            self.assertAlmostEqual(slot.Shape.BoundBox.XMin, 45)
            self.assertLess(slot.Shape.Volume, self.doc.Wall.Shape.Volume)
