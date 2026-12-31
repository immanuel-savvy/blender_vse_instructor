# GodProtocol VM / Blender Timer Connectivity Test

This test verifies that the extension's Blender wheel environment can initialize
the GodProtocol VM, compile and execute Aircode, and drive VM clock waits from
`bpy.app.timers`. It does not create or change Blender scene objects.

## 1. Build and validate

```sh
cd /Users/mac/Creature/Products/blender_addon/blender_remote
/Applications/Blender.app/Contents/MacOS/Blender --command extension validate
/Applications/Blender.app/Contents/MacOS/Blender --command extension build
```

The result is `blender_remote-1.0.3.zip`.

## 2. Install the ZIP in Blender

1. Fully quit all Blender instances first, so the old Python package is not
   still loaded in memory.
2. Open Blender 4.5.
3. Choose **Edit > Preferences > Get Extensions**.
4. Open the extensions menu and choose **Install from Disk**.
5. Select `blender_remote-1.0.3.zip`.
6. Enable or update **Blender Remote**.

Do not copy the wheels manually or install them with `pip`.

## 3. Run the Text Editor test

1. Open Blender's **Scripting** workspace.
2. In **Text Editor**, choose **Open**.
3. Select `test/vm_timer_connectivity.py`.
4. Press **Run Script**.

The addon initializes the GodProtocol VM and Aircode compiler during
`register()`. The Text Editor script only submits source through the addon
operator:

```python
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
```

The addon timer pumps the Python asyncio loop and provides `now()` plus
asynchronous `sleep()` to the GodProtocol `Manager` clock. VM execution stays
inside Blender's event loop rather than a background worker thread. Blender
scene APIs are not used by this test. The complete source defines and calls
`answer(41)`; the addon passes the compiled module to the VM and logs the value
returned by the VM execution cycle (`42`).

## 4. Expected log output

Open **System Console** or Blender's **Debug Logs** panel. The result should
include messages similar to:

```text
[INFO] GodProtocol VM initialized
[INFO] Worker pool: {'enabled': False, 'workers': 0, 'queued_jobs': 0}
[INFO] Compiling text-editor.air
[INFO] Aircode module loaded
[INFO] Executing complete Aircode module in VM
[INFO] [41, 42]
[INFO] VM execution cycle returned: 42
```

The test source calls `answer(41)`. The result is `42`.

Aircode `display(...)` writes VM values as readable literals through the
configured addon logger, which prints to the Blender console and Debug Logs
panel. For example, `display([41, 42])` logs `[41, 42]`.

If the script reports that the extension is not enabled, enable Blender Remote
and rerun the script. If it reports that the wheels are not installed, uninstall
and reinstall the ZIP; do not launch the source directory as a replacement for
the installed extension.
