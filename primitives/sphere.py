import bpy
import math

from .mesh import Mesh
from .vertex import Vertex
from .edge import Edge
from .face import Face
class Sphere(Mesh):

    def __init__(
        self,
        radius,
        segments=16,
        rings=8,
        cursor=(0, 0, 0)
    ):

        if radius <= 0:
            raise ValueError(
                "Radius must be greater than zero."
            )

        if segments < 3:
            raise ValueError(
                "A sphere requires at least 3 segments."
            )

        if rings < 3:
            raise ValueError(
                "A sphere requires at least 3 rings."
            )

        x, y, z = cursor

        # =========================================
        # VERTICES
        # =========================================

        top = Vertex(x, y, z + radius)
        bottom = Vertex(x, y, z - radius)

        latitude_rings = []

        for ring in range(1, rings):

            latitude = math.pi * ring / rings

            ring_radius = radius * math.sin(latitude)
            ring_z = z + radius * math.cos(latitude)

            ring_vertices = []

            for segment in range(segments):

                longitude = (
                    2 * math.pi * segment / segments
                )

                px = x + ring_radius * math.cos(longitude)
                py = y + ring_radius * math.sin(longitude)

                ring_vertices.append(
                    Vertex(px, py, ring_z)
                )

            latitude_rings.append(ring_vertices)

        # =========================================
        # SHARED EDGE CACHE
        # =========================================

        edge_cache = {}

        def get_edge(start, end):

            key = frozenset(
                (id(start), id(end))
            )

            if key not in edge_cache:
                edge_cache[key] = Edge(start, end)

            return edge_cache[key]

        def create_face(boundary):

            edges = []

            for i in range(len(boundary)):

                start = boundary[i]
                end = boundary[
                    (i + 1) % len(boundary)
                ]

                edges.append(
                    get_edge(start, end)
                )

            return Face(*edges)

        # =========================================
        # FACE RINGS
        # =========================================

        face_rings = []

        # -----------------------------------------
        # TOP RING
        # -----------------------------------------

        top_faces = []

        first_ring = latitude_rings[0]

        for i in range(segments):

            next_i = (i + 1) % segments

            top_faces.append(
                create_face([
                    top,
                    first_ring[i],
                    first_ring[next_i]
                ])
            )

        face_rings.append(
            Face.from_faces(*top_faces)
        )

        # -----------------------------------------
        # MIDDLE RINGS
        # -----------------------------------------

        for ring in range(len(latitude_rings) - 1):

            upper = latitude_rings[ring]
            lower = latitude_rings[ring + 1]

            band_faces = []

            for i in range(segments):

                next_i = (i + 1) % segments

                band_faces.append(
                    create_face([
                        upper[i],
                        lower[i],
                        lower[next_i],
                        upper[next_i]
                    ])
                )

            face_rings.append(
                Face.from_faces(*band_faces)
            )

        # -----------------------------------------
        # BOTTOM RING
        # -----------------------------------------

        bottom_faces = []

        last_ring = latitude_rings[-1]

        for i in range(segments):

            next_i = (i + 1) % segments

            bottom_faces.append(
                create_face([
                    bottom,
                    last_ring[next_i],
                    last_ring[i]
                ])
            )

        face_rings.append(
            Face.from_faces(*bottom_faces)
        )

        # =========================================
        # MESH INITIALIZATION
        # =========================================

        all_faces = []

        for face_collection in face_rings:
            all_faces.extend(face_collection)

        super().__init__(all_faces)

        self.name = "Sphere"

        # =========================================
        # SPHERE-SPECIFIC COLLECTIONS
        # =========================================

        self._face_rings = tuple(face_rings)

    # =============================================
    # RING ACCESS
    # =============================================

    @property
    def ring_count(self):
        return len(self._face_rings)

    @property
    def faces_by_ring(self):
        return self._face_rings

    def ring_faces(self, index):

        if not isinstance(index, int):
            raise TypeError(
                "Ring index must be an integer."
            )

        if index < 0 or index >= self.ring_count:
            raise IndexError(
                "Sphere ring index out of range."
            )

        return self._face_rings[index]
