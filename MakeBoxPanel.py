#!/usr/bin/env python

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2016 execuc                                             *
# *                                                                         *
# *   This file is part of LCInterlocking module.                           *
# *   LCInterlocking module is free software; you can redistribute it and/or*
# *   modify it under the terms of the GNU Lesser General Public            *
# *   License as published by the Free Software Foundation; either          *
# *   version 2.1 of the License, or (at your option) any later version.    *
# *                                                                         *
# *   This module is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with this library; if not, write to the Free Software   *
# *   Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,            *
# *   MA  02110-1301  USA                                                   *
# *                                                                         *
# ***************************************************************************

from FreeCAD import Gui
import FreeCAD
import FreeCADGui
import Part
import os
import math
import Draft
import copy
from panel.box import BoxProperties, TopBottomProperties, DimensionBoxParam, LengthWidthBoxParam, BottomBoxParam, TopBoxParam
from lasercut import makebox

__dir__ = os.path.dirname(__file__)
iconPath = os.path.join(__dir__, 'icons')
from PySide import QtCore, QtGui

DIMENSIONS = ("Length", "Width", "Height", "Thickness")


class GroupBox:
    def __init__(self, obj):
        obj.addProperty("App::PropertyPythonObject", "box_properties").box_properties = BoxProperties()
        obj.addProperty("App::PropertyPythonObject", "top_properties").top_properties = TopBottomProperties()
        obj.addProperty("App::PropertyPythonObject", "bottom_properties").bottom_properties = TopBottomProperties()
        obj.addProperty('App::PropertyPythonObject', 'need_recompute').need_recompute = False
        obj.addProperty('App::PropertyLinkList', 'parts').parts = []
        self.onDocumentRestored(obj)
        obj.Proxy = self

    def onDocumentRestored(self, fp):
        for name in DIMENSIONS:
            if name not in fp.PropertiesList:
                fp.addProperty("App::PropertyLength", name, "Dimensions")
                setattr(fp, name, getattr(fp.box_properties, name.lower()))

    def execute(self, fp):
        document = fp.Document
        properties = copy.deepcopy(fp.box_properties)
        for name in DIMENSIONS:
            setattr(properties, name.lower(), getattr(fp, name).Value)
        computed_parts = makebox.make_box(properties, fp.top_properties, fp.bottom_properties)
        # Older add-on versions read their dimensions from box_properties.
        if any(getattr(fp.box_properties, name.lower()) != getattr(properties, name.lower())
               for name in DIMENSIONS):
            fp.box_properties = properties

        object_list = fp.parts
        if len(computed_parts) != len(object_list):
            for part in object_list:
                document.removeObject(part.Name)
            object_list = [
                document.addObject("Part::Feature", part["name"]) for part in computed_parts
            ]
            fp.parts = object_list

        for obj, part in zip(object_list, computed_parts):
            obj.Shape = part["shape"]


class ViewProviderGroupBox: # self PythonFeatureViewProvider
    def __init__(self, vobj): # vobj = ViewProviderPythonFeature
        vobj.Proxy = self

    def setEdit(self, vobj=None, mode=0):
        if mode == 0:
            FreeCADGui.Control.showDialog(MakeBox(self.Object))
            return True
    
    def unsetEdit(self, vobj, mode=0):
        FreeCADGui.Control.closeDialog()
        return

    def setupContextMenu(self, obj, menu):
        action = menu.addAction("Edit")
        action.triggered.connect(self.setEdit)

    def onChanged(self, vp, prop):
        pass

    def __getstate__(self):
        ''' When saving the document this object gets stored using Python's cPickle module.
        Since we have some un-pickable here -- the Coin stuff -- we must define this method
        to return a tuple of all pickable objects or None.
        '''
        return None

    def __setstate__(self, state):
        ''' When restoring the pickled object from document we have the chance to set some
        internals here. Since no data were pickled nothing needs to be done here.
        '''
        return None

    def attach(self, vobj):
        self.ViewObject = vobj
        self.Object = vobj.Object

    def claimChildren(self):
        return self.Object.parts


class MakeBox:

    def __init__(self, obj_box):
        self.form = []
        self.main_widget = QtGui.QWidget()
        self.main_widget.setWindowTitle("Make box")
        self.parts_vbox = QtGui.QGridLayout(self.main_widget)
        self.form.append(self.main_widget)

        self.preview_button = QtGui.QPushButton('Preview', self.main_widget)
        self.parts_vbox.addWidget(self.preview_button, 0, 0, 1, 2)
        self.preview_button.clicked.connect(self.preview)

        self.obj_box = obj_box
        self.box_properties_origin = copy.deepcopy(self.obj_box.box_properties)
        self.bottom_properties_origin = copy.deepcopy(self.obj_box.bottom_properties)
        self.top_properties_origin = copy.deepcopy(self.obj_box.top_properties)

        self.dimension_values = {name: getattr(obj_box, name).Value for name in DIMENSIONS}
        self.dimension_expressions = dict(obj_box.ExpressionEngine)
        self.dim_box_param = DimensionBoxParam(copy.deepcopy(self.obj_box.box_properties))
        for name, value in self.dimension_values.items():
            setattr(self.dim_box_param.object_property, name.lower(), value)
        self.general_box_param = LengthWidthBoxParam(self.obj_box.box_properties)
        self.bottom_box_param = BottomBoxParam(self.obj_box.bottom_properties)
        self.top_box_param = TopBoxParam(self.obj_box.top_properties)

        self.param_widget = QtGui.QWidget()
        self.param_widget.setWindowTitle("Parameters")
        self.form.append(self.param_widget)
        self.params_vlayout = QtGui.QVBoxLayout(self.param_widget)

        dim_group_box, grid = self.dim_box_param.get_group_box(self.param_widget)
        self.expression_fields = {}
        for row, name in enumerate(DIMENSIONS):
            numeric = self.dim_box_param.get_widget(name.lower())
            expression = QtGui.QLineEdit(dim_group_box)
            expression.setPlaceholderText("Expression (optional)")
            expression.setAccessibleName(name + " expression")
            expression.setText(self.dimension_expressions.get(name, ""))
            expression.textChanged.connect(
                lambda value, spinbox=numeric: spinbox.setEnabled(not value.strip())
            )
            numeric.setEnabled(not expression.text())
            grid.addWidget(expression, row, 2)
            self.expression_fields[name] = expression
        length_group_box, grid = self.general_box_param.get_group_box(self.param_widget)
        top_group_box, grid = self.top_box_param.get_group_box(self.param_widget)
        bottom_group_box, grid = self.bottom_box_param.get_group_box(self.param_widget)

        self.params_vlayout.addWidget(dim_group_box)
        self.params_vlayout.addWidget(length_group_box)
        self.params_vlayout.addWidget(top_group_box)
        self.params_vlayout.addWidget(bottom_group_box)
        if self.preview():
            FreeCADGui.getDocument(obj_box.Document.Name).ActiveView.fitAll()

    def accept(self):
        if not self.preview():
            return False
        FreeCADGui.ActiveDocument.resetEdit()
        return True

    def reject(self):
        self.obj_box.box_properties = self.box_properties_origin
        self.obj_box.bottom_properties = self.bottom_properties_origin
        self.obj_box.top_properties = self.top_properties_origin
        expressions = dict(self.obj_box.ExpressionEngine)
        for name in DIMENSIONS:
            if expressions.get(name) != self.dimension_expressions.get(name):
                self.obj_box.setExpression(name, self.dimension_expressions.get(name))
            if name not in self.dimension_expressions:
                setattr(self.obj_box, name, self.dimension_values[name])
        self.obj_box.Document.recompute()
        FreeCADGui.ActiveDocument.resetEdit()
        return True

    def preview(self):
        previous_expressions = dict(self.obj_box.ExpressionEngine)
        changed = []
        try:
            for name, field in self.expression_fields.items():
                expression = field.text().strip() or None
                if expression != previous_expressions.get(name):
                    self.obj_box.setExpression(name, expression)
                    changed.append(name)
        except (ValueError, RuntimeError) as error:
            for changed_name in reversed(changed):
                self.obj_box.setExpression(changed_name, previous_expressions.get(changed_name))
            QtGui.QMessageBox.warning(self.param_widget, "Invalid " + name + " expression", str(error))
            return False

        self.general_box_param.get_properties()
        self.dim_box_param.get_properties()
        self.top_box_param.get_properties()
        self.bottom_box_param.get_properties()
        self.obj_box.box_properties.outside_measure = self.dim_box_param.object_property.outside_measure
        for name, field in self.expression_fields.items():
            if not field.text().strip():
                setattr(self.obj_box, name, getattr(self.dim_box_param.object_property, name.lower()))
        self.obj_box.touch()
        self.obj_box.Document.recompute()
        return True


class MakeBoxCommand:

    def __init__(self):
        return

    def GetResources(self):
        return {'Pixmap': os.path.join(iconPath, 'box.xpm'),  # the name of a svg file available in the resources
                'MenuText': "Box",
                'ToolTip': "Make box without tab"}

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        groupBox = FreeCAD.ActiveDocument.addObject("Part::FeaturePython", "Box")
        GroupBox(groupBox)
        ViewProviderGroupBox(groupBox.ViewObject)
        FreeCADGui.ActiveDocument.setEdit(groupBox.Name)
        return


Gui.addCommand('make_box_command', MakeBoxCommand())



