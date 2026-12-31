import math
import bpy

from .spacial_ordering import SpatialOrdering


class Transform:

    def __init__(self, target):
        self.target = target

    def _collect_vertices(self):
        return SpatialOrdering.vertices(self.target)

    def _apply(self, operation):

        vertices = tuple(self._collect_vertices())
        updates = []

        # Calculate all results before changing any vertex.
        for vertex in vertices:
            x, y, z = operation(
                vertex.x,
                vertex.y,
                vertex.z
            )

            updates.append((vertex, x, y, z))

        changed = False

        # Apply without triggering individual dirty propagation.
        for vertex, x, y, z in updates:
            before = (vertex.x, vertex.y, vertex.z)

            vertex._set_location(
                x, y, z,
                notify=False
            )

            if before != (x, y, z):
                changed = True

        if changed:
            SpatialOrdering.refresh(self.target)
            self.target._mark_dirty()

        return self.target

    def translate(self, displacement):
        dx, dy, dz = displacement

        return self._apply(
            lambda x, y, z: (
                x + dx,
                y + dy,
                z + dz
            )
        )

    def rotate(self, angles, origin=(0, 0, 0)):

        rx, ry, rz = map(math.radians, angles)
        ox, oy, oz = origin

        def rotation(x, y, z):

            x -= ox
            y -= oy
            z -= oz

            # X rotation
            y, z = (
                y * math.cos(rx) - z * math.sin(rx),
                y * math.sin(rx) + z * math.cos(rx)
            )

            # Y rotation
            x, z = (
                x * math.cos(ry) + z * math.sin(ry),
                -x * math.sin(ry) + z * math.cos(ry)
            )

            # Z rotation
            x, y = (
                x * math.cos(rz) - y * math.sin(rz),
                x * math.sin(rz) + y * math.cos(rz)
            )

            return (
                x + ox,
                y + oy,
                z + oz
            )

        return self._apply(rotation)

    def scale(self, factors, origin=(0, 0, 0)):

        if isinstance(factors, (int, float)):
            sx = sy = sz = factors
        else:
            sx, sy, sz = factors

        ox, oy, oz = origin

        return self._apply(
            lambda x, y, z: (
                ox + (x - ox) * sx,
                oy + (y - oy) * sy,
                oz + (z - oz) * sz
            )
        )
