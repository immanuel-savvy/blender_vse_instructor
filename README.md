Blender VSE Instructor - Add-on scaffold

Structure included in this document. Copy each file into the matching path and install the add-on in Blender (Edit -> Preferences -> Add-ons -> Install...).

This add-on includes operators for building and rendering VSE sequences, backend job polling, and a multi-camera viewport streaming panel.

The add-on can:
- load sequence instruction JSON,
- build the VSE timeline,
- render final output,
- poll for remote jobs,
- stream selected scene cameras concurrently to a configured host and port.
- export a versioned JSON configuration of the active Blender scene.

## Export Scene Configuration

In the 3D View, press **N** to open the sidebar and select the **VSE Instructor**
tab. Use its **Scene Configuration** panel to choose
an export folder, filename, and scope, then select **Export Scene
Configuration**. The default scope is **Entire Scene**, which includes hidden
objects. **Viewport Visible** filters against visibility in the active view
layer, and **Selected Objects** exports only selected scene objects. Use
**Data to Include** to choose which object data is exported: location, rotation,
scale, transform matrices, shape/object data, materials, modifiers,
constraints, visibility, relationships, and custom properties. These options
are enabled by default to preserve the complete export. Enable **Detailed Mesh
Geometry** to include vertex coordinates, edges, and polygon indices; it is
disabled by default to keep exports compact, and is only available when shape
data is included.

The output uses schema version `1.0.0`:

- `export_metadata` documents Blender version, export time, coordinate and
  rotation conventions, unit scale, scope, geometry detail, and the selected
  `included_data` options.
- `scene` contains frame/render/unit settings, active camera, active view layer,
  available 3D viewport context, and custom scene properties when enabled.
- `collections` is the actual nested collection tree. Each node has a stable
  export-local ID, parent ID, and child nodes. Directly linked object IDs and
  collection/view-layer visibility follow the **Relationships** and
  **Visibility** checkboxes, respectively.
- `objects` contains one entry per included Blender object. IDs are assigned
  independently of names. Each optional section appears only when its matching
  **Data to Include** checkbox is enabled; transform matrices are independently
  selectable. Relationships use `{ "id", "name", "included" }` references, so
  excluded parents, cameras, or constraint targets are explicitly marked.
- `materials` contains unique materials referenced by included objects when
  **Materials** is enabled. Material-slot records include polygon assignment
  counts; detailed mesh mode also includes per-polygon material indices when
  materials are included.

Coordinates are in Blender units (with `unit_scale_length` and the scene unit
system reported separately); rotations are in radians. The identifier mapping
is stable and unambiguous within each export, but IDs are export-local rather
than persisted Blender UUIDs. Optional RNA properties that cannot be read are
marked with an `unavailable` value instead of aborting the export.

`test/scene_config_smoke.py` creates a representative scene in a fresh Blender
instance, exports it to `test/scene_config_sample.json`, and checks hierarchy,
multi-collection membership, parent references, and inclusion of hidden scene
objects. Run it from the add-on's parent directory with:

```sh
blender --background --factory-startup --python blender_vse_instructor/test/scene_config_smoke.py
```

For viewport streaming, select cameras directly in the panel. Each selected
camera gets its own FFmpeg process and GPU offscreen buffer; streams remain
allocated while playback is paused and send frames while the timeline plays.
Set each camera's stream resolution (480p through 2160p, or the scene dimensions)
and capture FPS independently of Blender's render settings. Changing either
setting restarts that camera's stream with the new configuration. If FFmpeg
cannot keep up, pending frames are replaced with the newest captured frame to
avoid building an encoder backlog. Encoders use a resolution- and FPS-scaled
bitrate target and a keyframe interval of approximately half a second. Choose
Automatic, Software, Apple VideoToolbox, NVIDIA NVENC, or AMD
AMF per camera. Automatic prefers VideoToolbox on macOS and NVENC/AMF on other
platforms when FFmpeg lists one as available, then falls back to libx264.
Explicit choices fail with an encoder availability error rather than silently
switching. Set `STREAM_DEBUG = True` in `core/stream_capture.py` to enable
capture timings, FFmpeg write/back-pressure timings, periodic metric logs, and
the panel's capture diagnostics. It defaults to `False` so production avoids
diagnostic timing calls, locks, and reporting. Capture tries Blender's GPU
buffer memoryview API on the first
frame and falls back to a preallocated NumPy buffer populated via `to_list()`
when memoryview is unavailable. The selected readback path is cached per
stream. With debug enabled, per-stage capture timings, measured capture rate,
error count, queue drops, and frame-budget usage are reported every five
seconds; FFmpeg stdin write time is measured separately to expose pipe
back-pressure. The panel also shows the selected method, capture and writer
average times, and drop count. Buffer memoryview capability is detected once
per stream.
GPU readback still crosses into host memory; the pipeline does not provide
zero-copy GPU-to-encoder transfer. The Stop All button clears the camera
selections and releases all local stream resources. Startup and runtime stream
failures retry with exponential backoff (2, 4, 8, 16, then 30 seconds); the
delay resets after a successful start.

The streaming backend must implement `POST /streams/start` with a JSON body
containing `cameraId` and `ssrc`, and return `rtpPort` and `rtcpPort`. The
addon sends `POST /streams/stop` with `cameraId` when a camera is deselected.
The addon does not implement or modify the backend.

## Blender Remote Profile

The **Blender Remote** sidebar page is available in both the 3D Viewport and
Video Sequencer. Its page navigation is shared by both editors and can be
extended by registering additional `SidebarPage` entries in
`ui/panel_profile.py`.

The Profile page supports email/password sign-in with `POST /signin` and
profile-key validation with `POST /me` using the profile key directly in the
`Authorization` header. Both endpoints are expected to return
`{ "ok": true, "data": { "firstname": "...", "lastname": "...", "email": "..." } }`.
The API base URL is `https://profile-api.savvyaisolution.com`, or
`http://localhost:4000` when the `DEV` environment variable is set.

The loaded profile and a profile key used for validation are saved in the
Blender add-on preferences until **Sign Out**. Email passwords are not saved.
The profile key is stored in Blender preferences and is not encrypted by this
add-on.
The sign-in response currently supplies profile data only, so email/password
sign-in can restore the displayed profile but cannot renew a server-side
session after Blender restarts unless the API returns a session credential.

## Aircode Blender Primitives

The add-on registers the classes from `blender_remote/primitives` with its
GodProtocol VM at runtime initialization. Primitive construction and Blender
data access are dispatched on Blender's main thread. Mesh primitives created
from Aircode are attached to the active scene and synchronized through their
existing draw/update implementation.

To try a primitive from Blender's Text Editor, run a Python text block like:

```python
import bpy

SOURCE = """\
cube = Cube(2, 3, 4)
cube.vertices[0].location["x"] = -2
display(cube.faces.len())
cube
"""

bpy.ops.blender_remote.run_aircode(
    source=SOURCE,
    path="primitive-smoke.air",
)
```

For a visible end-to-end check, run
[`test/viewport_aircode_smoke.py`](./test/viewport_aircode_smoke.py) from
Blender's Text Editor. It queues Aircode through the add-on, waits for the
named scene and three meshes to appear, verifies their topology, transformed
coordinates, and material shader values, then selects the meshes and frames
them in a 3D Viewport. The VM's `display(...)` output and the script's viewport
status appear in Blender's console. A `wait(1000)` between before/after
messages makes the one-second Aircode delay observable. Execution also logs
resolved Aircode steps, cooperative yields, GodProtocol manager clock ticks,
and VM elapsed time. The showcase waits for the queued VM execution to finish
before checking scene materials and transforms, avoiding validation against
partially-created objects.
The Blender runtime overrides the Account's `wait` callable through
`account.vm.set`; it awaits the add-on's `bpy.app.timers`-backed timer rather
than blocking with Python sleep. Server hosts retain the VM's own async timer
defaults and do not need Blender-specific changes.

The result is a real Blender mesh object. This example logs `6`, changes one
vertex through the primitive's public `location` mapping, and returns the
primitive instance to the VM. The returned instance can be stored and used by
subsequent Aircode expressions. Geometry collection properties retain their
native nested structures; for example, `cube.faces` is a face collection and
`cube.vertices` is a vertex collection.
The current Aircode parser does not accept a direct class-method expression
such as `Scene.current()`; call it through an instance as `Scene().current()`.

### Curve geometry

The add-on also registers Blender-independent `Polyline`, `Bezier`, `Nurbs`,
and `Curve` classes with the VM. Curve evaluation, editing, transforms, frames,
and subdivision use Python math and do not access `bpy`. A `Curve` retains its
individual spline instances in order; it does not flatten their topology.

An Aircode script can evaluate a spline, convert it to the add-on's custom
`Mesh`, and add that mesh to the active Blender scene:

```aircode
path = Polyline([[0, 0, 0], [0, 0, 2]])
curve = Curve([path])
display(curve.evaluate(0.5))

mesh = path.to_mesh()
mesh.name = "AircodeCurve"
scene = Scene().current()
scene.auto_draw = true
scene.add(mesh)
mesh
```

`Polyline` accepts points directly. `Bezier` infers the degree for a single
quadratic or cubic segment (or a chained cubic); `Nurbs(points, degree)` accepts
an optional degree as its second argument. Set `spline.closed = true` to close
a polyline or NURBS curve; a closed NURBS requires its first and last control
points to coincide. Conversion defaults to a wire mesh. To sweep a closed
profile in the local XY plane, pass it as the second argument and set the third
argument to `true` to cap an open path:

```aircode
profile = Polyline([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]])
profile.closed = true
mesh = path.to_mesh(32, profile, true)
scene = Scene().current()
scene.auto_draw = true
scene.add(mesh)
```

Planar fills accept a closed spline or a `Curve` containing closed contours.
Nested contours are interpreted as holes using even/odd containment; contours
must be planar and may not intersect or touch. Aircode passes `null` for the
unused profile argument:

```aircode
outer = Polyline([[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0]])
outer.closed = true
hole = Polyline([[1, 1, 0], [3, 1, 0], [3, 3, 0], [1, 3, 0]])
hole.closed = true
mesh = Curve([outer, hole]).to_mesh(32, null, false, true)
scene = Scene().current()
scene.auto_draw = true
scene.add(mesh)
```

The profile sweep currently requires a closed `Polyline` whose points lie in
local XY. The fill converter triangulates simple contours; self-intersecting,
touching, or non-planar contours raise an error rather than producing a
success-shaped mesh. `test/test_curves.py` exercises spline math without
Blender, and `test/test_curve_blender.py` verifies Aircode registration,
wire/sweep/fill conversion, returned native mesh instances, and Blender mesh
synchronization. The Blender test leaves its three generated mesh objects in a
uniquely named `AircodeCurveTest_*` collection, selects them, and frames them
when a 3D View is available. From the add-on's parent directory, run the tests
with:

```sh
PYTHONPATH=. python -m unittest blender_remote.test.test_curves
blender --background --factory-startup --python blender_remote/test/test_curve_blender.py
```

Run the integration smoke test from this add-on's parent directory with:

```sh
blender --background --factory-startup --python blender_remote/test/test_native_primitives.py
```

This checks Aircode construction and return values, topology access, scene
creation and membership, Cube/Cylinder/Sphere mesh generation, transform
synchronization, material assignment and shader properties, scene cleanup,
and dispatch of Blender datablock access from a worker thread.
