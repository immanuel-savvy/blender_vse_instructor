bl_info = {
    "name": "Blender Remote",
    "author": "Immanuel Savvy",
    "version": (0, 1, 0),
    "blender": (4, 5, 0),
    "location": "Sequencer and 3D View > Sidebar",
    "description": "Build VSE sequences and manage remote Blender objects",
    "category": "Sequencer",
}

# -----------------------------
# Reload support
# -----------------------------
_needs_reload = "bpy" in locals()

try:
    import bpy
except ModuleNotFoundError:  # pragma: no cover - Blender-only environment
    bpy = None

if bpy is not None:
    from . import ops
    from . import ui
    from .core.vm_runtime import vm_runtime
    # from .core.vse_builder import start_status_worker

    if _needs_reload:
        import importlib
        importlib.reload(ops)
        importlib.reload(ui)
        # importlib.reload(vse_builder)  # uncomment when you use it
        print("Blender Remote reloaded - test change")

# -----------------------------
# Registration
# -----------------------------
def register():
    if bpy is None:
        return
    # start_status_worker()
    ops.register()
    ui.register()
    from .core.vm_runtime import vm_runtime
    vm_runtime.start()
    print("Blender Remote registered")

def unregister():
    if bpy is None:
        return
    from .core.vm_runtime import vm_runtime
    vm_runtime.close()
    ui.unregister()
    ops.unregister()
    print("Blender Remote unregistered")

if __name__ == "__main__":
    register()