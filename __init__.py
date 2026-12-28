# SPDX-License-Identifier: GPL-3.0-or-later
"""IFC Quick Tools: viewport helpers for IFC projects opened with Bonsai.

Nothing here writes to the IFC file. Operators only change the Blender
selection, visibility and viewport colours, or write a report to a text block.
"""

import colorsys
import random
import sys
from collections import Counter

import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

# pyright: reportInvalidTypeForm=false
# pyright: reportMissingImports=false

# --- Bonsai access -----------------------------------------------------------


def get_tool():
    """Return bonsai.tool, or None when Bonsai is not enabled."""
    if "bonsai" not in sys.modules:
        return None
    try:
        import bonsai.tool as tool
    except ImportError:
        return None
    return tool


def get_ifc():
    """Return the IFC file open in Bonsai, or None."""
    tool = get_tool()
    return tool.Ifc.get() if tool else None


def element_util():
    import ifcopenshell.util.element

    return ifcopenshell.util.element


# --- Helpers -----------------------------------------------------------------


def split_classes(text):
    return [name.strip() for name in text.split(",") if name.strip()]


def elements_of(ifc, text, include_subtypes):
    """Return unique elements of the comma-separated classes in text.

    Raises ValueError for an empty list or a class missing from the schema.
    """
    names = split_classes(text)
    if not names:
        raise ValueError("Enter at least one IFC class, such as IfcWall")
    found = {}
    for name in names:
        try:
            for element in ifc.by_type(name, include_subtypes=include_subtypes):
                found[element.id()] = element
        except RuntimeError:
            raise ValueError(f"'{name}' is not a class in the {ifc.schema} schema") from None
    return list(found.values())


def objects_of(context, elements):
    """Return the Blender objects of elements that are in the view layer."""
    tool = get_tool()
    in_layer = set(context.view_layer.objects)
    objects = (tool.Ifc.get_object(element) for element in elements)
    return [obj for obj in objects if obj is not None and obj in in_layer]


def ifc_objects(context):
    """Yield (object, element) for every IFC object in the view layer."""
    tool = get_tool()
    for obj in context.view_layer.objects:
        element = tool.Ifc.get_entity(obj)
        if element is not None:
            yield obj, element


def select_objects(operator, context, objects, label):
    """Select objects, respecting the panel options, and report the result."""
    settings = context.scene.ifc_quick_tools
    if not settings.extend:
        for obj in context.selected_objects:
            obj.select_set(False)

    selected = []
    for obj in objects:
        if settings.unhide:
            obj.hide_set(False)
        obj.select_set(True)
        if obj.select_get():  # Hidden objects cannot be selected.
            selected.append(obj)
    if selected:
        context.view_layer.objects.active = selected[0]

    hidden = len(objects) - len(selected)
    message = f"Selected {len(selected)} {label}"
    if hidden:
        message += f" ({hidden} hidden, skipped)"
    operator.report({"INFO"} if selected else {"WARNING"}, message)
    return {"FINISHED"}


def write_report(context, name, lines):
    """Write lines to a text block, and show it in any open Text Editor."""
    text = bpy.data.texts.get(name) or bpy.data.texts.new(name)
    text.clear()
    text.write("\n".join(lines) + "\n")
    text.cursor_set(0)
    if context.screen:
        for area in context.screen.areas:
            if area.type == "TEXT_EDITOR":
                area.spaces.active.text = text


def set_solid_colour_type(context, colour_type):
    if context.screen:
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                shading = area.spaces.active.shading
                shading.type = "SOLID"
                shading.color_type = colour_type


def class_colour(ifc_class):
    """Return an RGBA colour that is always the same for a given class."""
    rng = random.Random(ifc_class)
    return (*colorsys.hsv_to_rgb(rng.random(), rng.uniform(0.45, 0.8), rng.uniform(0.6, 0.95)), 1.0)


# --- Settings ----------------------------------------------------------------


def search_classes(self, context, edit_text):
    ifc = get_ifc()
    if ifc is None:
        return []
    # Complete only the last name, so that several can be typed with commas.
    head, comma, tail = edit_text.rpartition(",")
    prefix = f"{head.strip()}, " if comma else ""
    tail = tail.strip().casefold()
    names = sorted({element.is_a() for element in ifc.by_type("IfcElement")})
    return [prefix + name for name in names if tail in name.casefold()]


def search_storeys(self, context, edit_text):
    ifc = get_ifc()
    if ifc is None:
        return []
    names = {storey.Name for storey in ifc.by_type("IfcBuildingStorey") if storey.Name}
    return sorted(name for name in names if edit_text.casefold() in name.casefold())


class IFCQT_Settings(PropertyGroup):
    classes: StringProperty(
        name="IFC Class",
        description="One or more IFC classes, separated by commas",
        default="IfcWall",
        search=search_classes,
    )
    include_subtypes: BoolProperty(
        name="Include Subtypes",
        description="Also match subclasses, such as IfcWallStandardCase for IfcWall",
        default=True,
    )
    extend: BoolProperty(
        name="Add to Selection",
        description="Keep the current selection and add the matches to it",
        default=False,
    )
    unhide: BoolProperty(
        name="Unhide Matches",
        description="Show hidden matches so that they can be selected",
        default=False,
    )
    keyword: StringProperty(
        name="Name",
        description="Text to find in Blender object names, ignoring case",
    )
    storey: StringProperty(
        name="Storey",
        description="Exact name of the building storey",
        search=search_storeys,
    )
    property_name: StringProperty(
        name="Property",
        description="Exact property name, looked up in every property set",
        default="LoadBearing",
    )
    property_value: StringProperty(
        name="Value",
        description="Value to match, ignoring case. Use True or False for yes/no properties",
        default="True",
    )
    minimum_z: FloatProperty(
        name="Minimum Z",
        description="Select objects whose origin is at or above this global height",
        subtype="DISTANCE",
        default=0.0,
    )


# --- Operators ---------------------------------------------------------------


class IfcOperator:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if get_ifc() is None:
            cls.poll_message_set("Open an IFC project with Bonsai first")
            return False
        if context.mode != "OBJECT":
            cls.poll_message_set("Switch to Object Mode first")
            return False
        return True


class IFCQT_OT_select_class(IfcOperator, Operator):
    """Select every object of the given IFC classes"""

    bl_idname = "ifcqt.select_class"
    bl_label = "Select IFC Class"

    classes: StringProperty(
        name="IFC Class",
        description="Classes to select. Uses the class in the panel when empty",
        options={"SKIP_SAVE"},
    )

    def execute(self, context):
        settings = context.scene.ifc_quick_tools
        classes = self.classes or settings.classes
        try:
            elements = elements_of(get_ifc(), classes, settings.include_subtypes)
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        label = f"objects of {', '.join(split_classes(classes))}"
        return select_objects(self, context, objects_of(context, elements), label)


class IFCQT_OT_select_name(IfcOperator, Operator):
    """Select objects whose Blender name contains the text"""

    bl_idname = "ifcqt.select_name"
    bl_label = "Select by Name"

    def execute(self, context):
        keyword = context.scene.ifc_quick_tools.keyword.strip()
        if not keyword:
            self.report({"ERROR"}, "Enter the text to look for")
            return {"CANCELLED"}
        objects = [obj for obj in context.view_layer.objects if keyword.casefold() in obj.name.casefold()]
        return select_objects(self, context, objects, f"objects with '{keyword}' in the name")


class IFCQT_OT_select_storey(IfcOperator, Operator):
    """Select every element on the building storey"""

    bl_idname = "ifcqt.select_storey"
    bl_label = "Select Storey"

    def execute(self, context):
        name = context.scene.ifc_quick_tools.storey
        ifc = get_ifc()
        if name not in {storey.Name for storey in ifc.by_type("IfcBuildingStorey")}:
            self.report({"ERROR"}, f"No storey is named '{name}'" if name else "Choose a storey")
            return {"CANCELLED"}
        util = element_util()
        elements = []
        for element in ifc.by_type("IfcElement"):
            # Ask for the storey itself, so elements placed in a space count too.
            storey = util.get_container(element, ifc_class="IfcBuildingStorey")
            if storey is not None and storey.Name == name:
                elements.append(element)
        return select_objects(self, context, objects_of(context, elements), f"elements on '{name}'")


class IFCQT_OT_select_property(IfcOperator, Operator):
    """Select elements that have the property set to the value"""

    bl_idname = "ifcqt.select_property"
    bl_label = "Select by Property"

    def execute(self, context):
        settings = context.scene.ifc_quick_tools
        name = settings.property_name.strip()
        wanted = settings.property_value.strip().casefold()
        if not name:
            self.report({"ERROR"}, "Enter a property name")
            return {"CANCELLED"}
        util = element_util()
        elements = [
            element
            for element in get_ifc().by_type("IfcElement")
            if any(
                name in properties and str(properties[name]).casefold() == wanted
                for properties in util.get_psets(element).values()
            )
        ]
        label = f"elements with {name} = {settings.property_value.strip()}"
        return select_objects(self, context, objects_of(context, elements), label)


class IFCQT_OT_select_elevation(IfcOperator, Operator):
    """Select IFC objects whose origin is at or above the height"""

    bl_idname = "ifcqt.select_elevation"
    bl_label = "Select Above Elevation"

    def execute(self, context):
        minimum = context.scene.ifc_quick_tools.minimum_z
        objects = [obj for obj, _ in ifc_objects(context) if obj.matrix_world.translation.z >= minimum]
        return select_objects(self, context, objects, f"objects at or above Z = {minimum:.2f} m")


class ClassVisibilityOperator(IfcOperator):
    def execute(self, context):
        settings = context.scene.ifc_quick_tools
        try:
            elements = elements_of(get_ifc(), settings.classes, settings.include_subtypes)
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        objects = objects_of(context, elements)
        if not objects:
            self.report({"WARNING"}, f"No objects of {settings.classes} in this project")
            return {"CANCELLED"}
        self.apply(context, objects)
        self.report({"INFO"}, f"{self.done} {len(objects)} objects of {settings.classes}")
        return {"FINISHED"}


class IFCQT_OT_hide_class(ClassVisibilityOperator, Operator):
    """Hide every object of the IFC class"""

    bl_idname = "ifcqt.hide_class"
    bl_label = "Hide IFC Class"
    done = "Hid"

    def apply(self, context, objects):
        for obj in objects:
            obj.hide_set(True)


class IFCQT_OT_show_class(ClassVisibilityOperator, Operator):
    """Show every object of the IFC class"""

    bl_idname = "ifcqt.show_class"
    bl_label = "Show IFC Class"
    done = "Showed"

    def apply(self, context, objects):
        for obj in objects:
            obj.hide_set(False)


class IFCQT_OT_isolate_class(ClassVisibilityOperator, Operator):
    """Show the IFC class and hide all other IFC objects"""

    bl_idname = "ifcqt.isolate_class"
    bl_label = "Isolate IFC Class"
    done = "Isolated"

    def apply(self, context, objects):
        keep = set(objects)
        for obj, _ in list(ifc_objects(context)):
            obj.hide_set(obj not in keep)


class IFCQT_OT_show_all(IfcOperator, Operator):
    """Show every IFC object, including any that were hidden before"""

    bl_idname = "ifcqt.show_all"
    bl_label = "Show All IFC Objects"

    def execute(self, context):
        count = 0
        for obj, _ in list(ifc_objects(context)):
            obj.hide_set(False)
            count += 1
        self.report({"INFO"}, f"Showed {count} IFC objects")
        return {"FINISHED"}


class IFCQT_OT_colour_by_class(IfcOperator, Operator):
    """Give each IFC class its own viewport colour. Replaces the object colours"""

    bl_idname = "ifcqt.colour_by_class"
    bl_label = "Colour by IFC Class"

    def execute(self, context):
        classes = set()
        for obj, element in ifc_objects(context):
            ifc_class = element.is_a()
            obj.color = class_colour(ifc_class)
            classes.add(ifc_class)
        set_solid_colour_type(context, "OBJECT")
        self.report({"INFO"}, f"Coloured {len(classes)} IFC classes")
        return {"FINISHED"}


class IFCQT_OT_reset_colours(IfcOperator, Operator):
    """Set IFC object colours to white and show material colours again"""

    bl_idname = "ifcqt.reset_colours"
    bl_label = "Reset Colours"

    def execute(self, context):
        for obj, _ in ifc_objects(context):
            obj.color = (1.0, 1.0, 1.0, 1.0)
        set_solid_colour_type(context, "MATERIAL")
        return {"FINISHED"}


class IFCQT_OT_inspect(IfcOperator, Operator):
    """Write the IFC data of the selected objects to the text block 'IFC Inspection'"""

    bl_idname = "ifcqt.inspect"
    bl_label = "Inspect Selected"

    def execute(self, context):
        tool = get_tool()
        util = element_util()
        lines = []
        count = 0
        for obj in context.selected_objects:
            element = tool.Ifc.get_entity(obj)
            if element is None:
                continue
            count += 1
            container = util.get_container(element) if element.is_a("IfcObjectDefinition") else None
            lines += [
                "-" * 60,
                f"Class: {element.is_a()}",
                f"Name: {getattr(element, 'Name', None)}",
                f"GlobalId: {getattr(element, 'GlobalId', None)}",
                f"Container: {container.Name if container else None}",
            ]
            for title, options in (("Property sets", {"psets_only": True}), ("Quantities", {"qtos_only": True})):
                lines.append(f"{title}:")
                for set_name, properties in util.get_psets(element, **options).items():
                    lines.append(f"  {set_name}")
                    lines += [f"    {key}: {value}" for key, value in properties.items() if key != "id"]
        if not count:
            self.report({"WARNING"}, "Select at least one IFC object")
            return {"CANCELLED"}
        write_report(context, "IFC Inspection", lines)
        self.report({"INFO"}, f"Inspected {count} objects. See 'IFC Inspection' in the Text Editor")
        return {"FINISHED"}


class IFCQT_OT_count(IfcOperator, Operator):
    """Count the elements of each IFC class, and write them to the text block 'IFC Class Count'"""

    bl_idname = "ifcqt.count"
    bl_label = "Count by IFC Class"

    def execute(self, context):
        counts = Counter(element.is_a() for element in get_ifc().by_type("IfcElement")).most_common()
        total = sum(count for _, count in counts)
        lines = [f"{ifc_class}: {count}" for ifc_class, count in counts]
        write_report(context, "IFC Class Count", [*lines, f"Total: {total} IFC elements"])

        def draw(popup, _context):
            for line in lines[:30]:
                popup.layout.label(text=line)
            if len(lines) > 30:
                popup.layout.label(text=f"{len(lines) - 30} more in the Text Editor")

        if not bpy.app.background:
            context.window_manager.popup_menu(draw, title=f"{total} IFC elements")
        self.report({"INFO"}, f"Counted {total} elements. See 'IFC Class Count' in the Text Editor")
        return {"FINISHED"}


# --- Panels ------------------------------------------------------------------


class IfcPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "IFC Tools"


class IFCQT_PT_main(IfcPanel, Panel):
    bl_idname = "IFCQT_PT_main"
    bl_label = "IFC Quick Tools"

    def draw(self, context):
        layout = self.layout
        if get_tool() is None:
            layout.label(text="Enable the Bonsai add-on", icon="ERROR")
        elif get_ifc() is None:
            layout.label(text="Open an IFC project", icon="INFO")


class IfcSubPanel(IfcPanel):
    bl_parent_id = "IFCQT_PT_main"

    @classmethod
    def poll(cls, context):
        return get_ifc() is not None


class IFCQT_PT_class(IfcSubPanel, Panel):
    bl_label = "IFC Class"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.ifc_quick_tools
        layout.prop(settings, "classes", text="")
        layout.prop(settings, "include_subtypes")
        grid = layout.grid_flow(columns=2, even_columns=True, align=True)
        grid.operator("ifcqt.select_class", text="Select", icon="RESTRICT_SELECT_OFF")
        grid.operator("ifcqt.isolate_class", text="Isolate", icon="ZOOM_SELECTED")
        grid.operator("ifcqt.hide_class", text="Hide", icon="HIDE_ON")
        grid.operator("ifcqt.show_class", text="Show", icon="HIDE_OFF")
        layout.operator("ifcqt.show_all")


class IFCQT_PT_select(IfcSubPanel, Panel):
    bl_label = "Select"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.ifc_quick_tools
        row = layout.row(align=True)
        for label, ifc_class in (("Walls", "IfcWall"), ("Slabs", "IfcSlab"), ("Columns", "IfcColumn")):
            row.operator("ifcqt.select_class", text=label).classes = ifc_class

        for properties, operator in (
            (("keyword",), "ifcqt.select_name"),
            (("storey",), "ifcqt.select_storey"),
            (("property_name", "property_value"), "ifcqt.select_property"),
            (("minimum_z",), "ifcqt.select_elevation"),
        ):
            column = layout.column(align=True)
            for name in properties:
                column.prop(settings, name)
            column.operator(operator)

        layout.prop(settings, "extend")
        layout.prop(settings, "unhide")


class IFCQT_PT_colour(IfcSubPanel, Panel):
    bl_label = "Colour"

    def draw(self, context):
        column = self.layout.column(align=True)
        column.operator("ifcqt.colour_by_class", icon="COLOR")
        column.operator("ifcqt.reset_colours")


class IFCQT_PT_report(IfcSubPanel, Panel):
    bl_label = "Report"

    def draw(self, context):
        column = self.layout.column(align=True)
        column.operator("ifcqt.inspect", icon="VIEWZOOM")
        column.operator("ifcqt.count", icon="LINENUMBERS_ON")


classes = (
    IFCQT_Settings,
    IFCQT_OT_select_class,
    IFCQT_OT_select_name,
    IFCQT_OT_select_storey,
    IFCQT_OT_select_property,
    IFCQT_OT_select_elevation,
    IFCQT_OT_hide_class,
    IFCQT_OT_show_class,
    IFCQT_OT_isolate_class,
    IFCQT_OT_show_all,
    IFCQT_OT_colour_by_class,
    IFCQT_OT_reset_colours,
    IFCQT_OT_inspect,
    IFCQT_OT_count,
    IFCQT_PT_main,
    IFCQT_PT_class,
    IFCQT_PT_select,
    IFCQT_PT_colour,
    IFCQT_PT_report,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ifc_quick_tools = PointerProperty(type=IFCQT_Settings)


def unregister():
    del bpy.types.Scene.ifc_quick_tools
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
