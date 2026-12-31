import bpy
import math

from .vertex import Vertex
from .edge import Edge
from .face import Face
from .mesh import Mesh
class Torus(Mesh):

    def __init__(
        self,
        major_radius,
        minor_radius,
        segments=24,
        rings=12,
        cursor=(0, 0, 0)
    ):

        if major_radius <= 0 or minor_radius <= 0:
            raise ValueError("Both radii must be positive.")

        if minor_radius >= major_radius:
            raise ValueError(
                "Minor radius must be smaller than major radius."
            )

        if segments < 3 or rings < 3:
            raise ValueError(
                "Torus requires at least 3 segments and 3 rings."
            )

        x, y, z = cursor

        # VERTICES
        #
        # First index: major circumference.
        # Second index: tube cross-section.

        vertices = []

        for i in range(segments):

            u = 2 * math.pi * i / segments

            vertex_ring = []

            for j in range(rings):

                v = 2 * math.pi * j / rings

                radial = (
                    major_radius +
                    minor_radius * math.cos(v)
                )

                vertex_ring.append(
                    Vertex(
                        x + radial * math.cos(u),
                        y + radial * math.sin(u),
                        z + minor_radius * math.sin(v)
                    )
                )

            vertices.append(vertex_ring)

        # EDGE CACHE

        edge_cache = {}

        def get_edge(a, b):

            key = frozenset((id(a), id(b)))

            if key not in edge_cache:
                edge_cache[key] = Edge(a, b)

            return edge_cache[key]

        # FACE COLLECTIONS

        faces = []

        inner_faces = []
        outer_faces = []

        segments_faces = []
        inner_segments_faces = []
        outer_segments_faces = []

        for i in range(segments):

            next_i = (i + 1) % segments

            segment_faces = []
            inner_segment_faces = []
            outer_segment_faces = []

            for j in range(rings):

                next_j = (j + 1) % rings

                boundary = [
                    vertices[i][j],
                    vertices[next_i][j],
                    vertices[next_i][next_j],
                    vertices[i][next_j]
                ]

                face = Face(*[
                    get_edge(
                        boundary[k],
                        boundary[(k + 1) % 4]
                    )
                    for k in range(4)
                ])

                faces.append(face)
                segment_faces.append(face)

                # Classify the face by its cross-sectional
                # angular midpoint.
                midpoint = (
                    2 * math.pi * (j + 0.5) / rings
                )

                if math.cos(midpoint) >= 0:

                    outer_faces.append(face)
                    outer_segment_faces.append(face)

                else:

                    inner_faces.append(face)
                    inner_segment_faces.append(face)

            segments_faces.append(segment_faces)
            inner_segments_faces.append(inner_segment_faces)
            outer_segments_faces.append(outer_segment_faces)

        super().__init__(faces)

        # RING COLLECTIONS
        #
        # Each ring is a vertex loop around the tube
        # cross-section at one major-angle position.

        ring_vertices = []
        inner_ring_vertices = []
        outer_ring_vertices = []

        for i in range(segments):

            ring = vertices[i]

            inner_ring = []
            outer_ring = []

            for j, vertex in enumerate(ring):

                v = 2 * math.pi * j / rings

                if math.cos(v) >= 0:
                    outer_ring.append(vertex)
                else:
                    inner_ring.append(vertex)

            ring_vertices.append(ring)
            inner_ring_vertices.append(inner_ring)
            outer_ring_vertices.append(outer_ring)

        # STORE FACE REGIONS

        self._inner = inner_faces
        self._outer = outer_faces

        self._segments = segments_faces
        self._inner_segments = inner_segments_faces
        self._outer_segments = outer_segments_faces

        # STORE VERTEX RINGS

        self._rings = ring_vertices
        self._inner_rings = inner_ring_vertices
        self._outer_rings = outer_ring_vertices

        self.name = "Torus"

    # --------------------------------------------------
    # COMPLETE REGIONS
    # --------------------------------------------------

    @property
    def inner(self):
        return Face.from_faces(*self._inner)

    @property
    def outer(self):
        return Face.from_faces(*self._outer)

    @property
    def surface(self):
        return self.faces

    # --------------------------------------------------
    # INDIVIDUAL FACE SEGMENTS
    # --------------------------------------------------

    @property
    def segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._segments
        )

    @property
    def inner_segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._inner_segments
        )

    @property
    def outer_segments(self):
        return tuple(
            Face.from_faces(*segment)
            for segment in self._outer_segments
        )

    # --------------------------------------------------
    # INDIVIDUAL VERTEX RINGS
    # --------------------------------------------------

    @property
    def rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._rings
        )

    @property
    def inner_rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._inner_rings
        )

    @property
    def outer_rings(self):
        return tuple(
            Vertex.from_vertices(*ring)
            for ring in self._outer_rings
        )
