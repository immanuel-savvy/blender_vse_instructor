import bpy
import math

from .vertex import Vertex
from .edge import Edge
from .face import Face
from .mesh import Mesh
class Capsule(Mesh):

    def __init__(
        self,
        radius,
        height,
        segments=16,
        rings=6,
        cursor=(0, 0, 0)
    ):

        if radius <= 0:
            raise ValueError("Radius must be positive.")

        if height < 2 * radius:
            raise ValueError(
                "Capsule height must be at least twice its radius."
            )

        if segments < 3 or rings < 2:
            raise ValueError(
                "Capsule requires at least 3 segments and 2 rings."
            )

        x, y, z = cursor

        half_cylinder = (height - 2 * radius) / 2

        # =========================================
        # APEXES
        # =========================================

        top_apex = Vertex(
            x,
            y,
            z + half_cylinder + radius
        )

        bottom_apex = Vertex(
            x,
            y,
            z - half_cylinder - radius
        )

        # =========================================
        # RING GENERATION
        # =========================================

        def create_ring(theta, center_z):

            radial = radius * math.sin(theta)
            ring_z = center_z + radius * math.cos(theta)

            result = []

            for i in range(segments):

                angle = 2 * math.pi * i / segments

                result.append(
                    Vertex(
                        x + radial * math.cos(angle),
                        y + radial * math.sin(angle),
                        ring_z
                    )
                )

            return result

        # =========================================
        # TOP RINGS
        # BODY -> TOP APEX
        # =========================================

        top_rings = []

        for i in range(rings, 0, -1):

            theta = math.pi / 2 * i / rings

            top_rings.append(
                create_ring(
                    theta,
                    z + half_cylinder
                )
            )

        # =========================================
        # BOTTOM RINGS
        # BODY -> BOTTOM APEX
        # =========================================

        bottom_rings = []

        if half_cylinder > 0:

            bottom_rings.append(
                create_ring(
                    math.pi / 2,
                    z - half_cylinder
                )
            )

        else:

            # Reuse the upper equator when there is no body.
            bottom_rings.append(top_rings[0])

        for i in range(1, rings):

            theta = (
                math.pi / 2 +
                math.pi / 2 * i / rings
            )

            bottom_rings.append(
                create_ring(
                    theta,
                    z - half_cylinder
                )
            )

        # =========================================
        # BODY RINGS
        # =========================================

        body_rings = (
            (top_rings[0], bottom_rings[0])
            if half_cylinder > 0
            else (top_rings[0],)
        )

        # =========================================
        # EDGE CACHE
        # =========================================

        edge_cache = {}

        def get_edge(a, b):

            key = frozenset((id(a), id(b)))

            if key not in edge_cache:
                edge_cache[key] = Edge(a, b)

            return edge_cache[key]

        def make_face(vertices):

            return Face(*[
                get_edge(
                    vertices[i],
                    vertices[(i + 1) % len(vertices)]
                )
                for i in range(len(vertices))
            ])

        # =========================================
        # TOP LONGITUDINAL SEGMENTS
        # =========================================

        faces = []

        top_segments = [
            [] for _ in range(segments)
        ]

        # Connect adjacent top rings.
        for ring_index in range(len(top_rings) - 1):

            upper = top_rings[ring_index]
            lower = top_rings[ring_index + 1]

            for i in range(segments):

                next_i = (i + 1) % segments

                face = make_face([
                    upper[i],
                    lower[i],
                    lower[next_i],
                    upper[next_i]
                ])

                top_segments[i].append(face)
                faces.append(face)

        # Connect the last top ring to the apex.
        last_top_ring = top_rings[-1]

        for i in range(segments):

            next_i = (i + 1) % segments

            face = make_face([
                top_apex,
                last_top_ring[i],
                last_top_ring[next_i]
            ])

            top_segments[i].append(face)
            faces.append(face)

        # =========================================
        # BODY LONGITUDINAL SEGMENTS
        # =========================================

        body_segments = [
            [] for _ in range(segments)
        ]

        if half_cylinder > 0:

            upper = body_rings[0]
            lower = body_rings[1]

            for i in range(segments):

                next_i = (i + 1) % segments

                face = make_face([
                    upper[i],
                    lower[i],
                    lower[next_i],
                    upper[next_i]
                ])

                body_segments[i].append(face)
                faces.append(face)

        # =========================================
        # BOTTOM LONGITUDINAL SEGMENTS
        # =========================================

        bottom_segments = [
            [] for _ in range(segments)
        ]

        # Connect adjacent bottom rings.
        for ring_index in range(len(bottom_rings) - 1):

            upper = bottom_rings[ring_index]
            lower = bottom_rings[ring_index + 1]

            for i in range(segments):

                next_i = (i + 1) % segments

                face = make_face([
                    upper[i],
                    lower[i],
                    lower[next_i],
                    upper[next_i]
                ])

                bottom_segments[i].append(face)
                faces.append(face)

        # Connect the last bottom ring to the apex.
        last_bottom_ring = bottom_rings[-1]

        for i in range(segments):

            next_i = (i + 1) % segments

            face = make_face([
                bottom_apex,
                last_bottom_ring[next_i],
                last_bottom_ring[i]
            ])

            bottom_segments[i].append(face)
            faces.append(face)

        # =========================================
        # ALL LONGITUDINAL SEGMENTS
        # =========================================

        all_segments = []

        for i in range(segments):

            all_segments.append(
                top_segments[i]
                + body_segments[i]
                + bottom_segments[i]
            )

        # =========================================
        # ALL RINGS
        # TOP APEX -> BOTTOM APEX
        # =========================================

        all_rings = list(reversed(top_rings))

        if half_cylinder > 0:
            all_rings.extend(bottom_rings)
        else:
            # Shared equator must only occur once.
            all_rings.extend(bottom_rings[1:])

        # =========================================
        # MESH
        # =========================================

        super().__init__(faces)

        self._top_apex = top_apex
        self._bottom_apex = bottom_apex

        self._top_rings = tuple(
            tuple(ring) for ring in top_rings
        )

        self._bottom_rings = tuple(
            tuple(ring) for ring in bottom_rings
        )

        self._body_rings = tuple(
            tuple(ring) for ring in body_rings
        )

        self._all_rings = tuple(
            tuple(ring) for ring in all_rings
        )

        self._top_segments = tuple(
            tuple(segment) for segment in top_segments
        )

        self._bottom_segments = tuple(
            tuple(segment) for segment in bottom_segments
        )

        self._body_segments = tuple(
            tuple(segment) for segment in body_segments
        )

        self._all_segments = tuple(
            tuple(segment) for segment in all_segments
        )

        self.name = "Capsule"

    # =============================================
    # APEXES
    # =============================================

    @property
    def top_apex(self):
        return self._top_apex

    @property
    def bottom_apex(self):
        return self._bottom_apex

    # =============================================
    # RINGS
    # =============================================

    @property
    def top_rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._top_rings
        )

    @property
    def bottom_rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._bottom_rings
        )

    @property
    def body_rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._body_rings
        )

    @property
    def all_rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._all_rings
        )

    # =============================================
    # LONGITUDINAL SEGMENTS
    # =============================================

    @property
    def top_segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._top_segments
        )

    @property
    def bottom_segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._bottom_segments
        )

    @property
    def body_segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._body_segments
        )

    @property
    def all_segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._all_segments
        )

    # =============================================
    # COMPLETE REGIONS
    # =============================================

    @property
    def top_segment(self):
        return Face.from_faces(*[
            face
            for segment in self._top_segments
            for face in segment
        ])

    @property
    def bottom_segment(self):
        return Face.from_faces(*[
            face
            for segment in self._bottom_segments
            for face in segment
        ])

    @property
    def body_segment(self):
        return Face.from_faces(*[
            face
            for segment in self._body_segments
            for face in segment
        ])

    @property
    def all_segment(self):
        return Face.from_faces(*[
            face
            for segment in self._all_segments
            for face in segment
        ])

    @property
    def middle(self):
        return self.body_segment
