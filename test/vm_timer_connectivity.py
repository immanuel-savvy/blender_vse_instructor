# Paste this file into Blender's Text Editor and run it.
# The addon prepares and owns the VM; this script only submits source.

import bpy

SOURCE = """fn answer(value):
  return value + 1
;
display([41, 42])
answer(41)
"""

bpy.ops.blender_remote.run_aircode(
    source=SOURCE,
    path="text-editor.air",
)
