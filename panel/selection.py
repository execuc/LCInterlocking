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

import FreeCADGui


def has_shape(obj):
    shape = getattr(obj, "Shape", None)
    return shape is not None and not shape.isNull()


def get_freecad_objects_list():
    return [selected.Object for selected in FreeCADGui.Selection.getSelectionEx()
            if has_shape(selected.Object)]


def get_freecad_faces_objects_list():
    return [
        {'freecad_object': selected.Object, 'face': face, 'name': name}
        for selected in FreeCADGui.Selection.getSelectionEx()
        if has_shape(selected.Object)
        for name, face in zip(selected.SubElementNames, selected.SubObjects)
        if face.ShapeType == "Face"
    ]
