# IFC Quick Tools

A Blender add-on for finding your way around IFC models opened with [Bonsai](https://bonsaibim.org/). Select, hide, isolate, colour, inspect and count building elements from a sidebar panel, without writing Python.

It never changes the IFC file. It only changes the selection, visibility and viewport colours in Blender.

![IFC Quick Tools panel in Blender](docs/panel.png)

## Requirements

- Blender 4.2 or later
- The [Bonsai](https://extensions.blender.org/add-ons/bonsai/) add-on, installed and enabled

Tested with Blender 4.3.2 and Bonsai 0.8.5 on Windows.

## Install

1. Download `ifc_quick_tools-1.0.0.zip` from this repository's Releases page. Do not unzip it.
2. In Blender, open **Edit > Preferences > Add-ons**.
3. Open the menu at the top right, choose **Install from Disk**, and pick the zip file.

## Use

Open an IFC project with Bonsai, press **N** in the 3D viewport, and choose the **IFC Tools** tab.

| Panel | What it does |
| --- | --- |
| **IFC Class** | Select, isolate, hide or show one or more classes, for example `IfcWall, IfcSlab`. The field suggests the classes in your model. |
| **Select** | Select walls, slabs or columns with one click, or select by object name, building storey, property value or elevation. |
| **Colour** | Give each IFC class its own viewport colour. A class has the same colour in every project. |
| **Report** | Write the properties and quantities of the selected objects, or a count of elements by class, to a text block in the Text Editor. |

### Good to know

- **Hidden objects** are skipped when selecting. Turn on **Unhide Matches** to include them.
- **Select Storey** includes elements placed in a room on that storey.
- **Select by Property** looks in every property set. For load-bearing elements, use `LoadBearing` and `True`.
- **Select Above Elevation** checks the object's origin, not its lowest or highest point.
- **Show All IFC Objects** also shows objects that were hidden before you used the add-on, such as spaces.
- **Colour by IFC Class** replaces existing object colours. **Reset Colours** sets them to white.

## Build from source

Run this in the repository folder:

```
blender --command extension build
```

## Licence

[GPL-3.0-or-later](LICENSE). This is an independent project, not affiliated with Bonsai, IfcOpenShell or the Blender Foundation.
