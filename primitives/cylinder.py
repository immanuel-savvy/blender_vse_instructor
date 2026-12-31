import bpy
import math

from .mesh import Mesh
from .vertex import Vertex
from .edge import Edge
from .face import Face
class Cylinder(Mesh):

    def __init__(
        self,
        radius,
        height,
        segments=32,
        cursor=(0, 0, 0)
    ):

        if radius <= 0:
            raise ValueError(
                "Radius must be greater than zero."
            )

        if height <= 0:
            raise ValueError(
                "Height must be greater than zero."
            )

        if segments < 3:
            raise ValueError(
                "A cylinder requires at least 3 segments."
            )

        x, y, z = cursor
        hh = height / 2

        # =========================================
        # VERTICES
        # =========================================

        bottom = []
        top = []

        for i in range(segments):

            angle = 2 * math.pi * i / segments

            px = x + radius * math.cos(angle)
            py = y + radius * math.sin(angle)

            bottom.append(
                Vertex(px, py, z - hh)
            )

            top.append(
                Vertex(px, py, z + hh)
            )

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

        # =========================================
        # BASE FACES
        # =========================================

        base_faces = []

        # Bottom face (-Z)
        bottom_edges = []

        for i in range(segments):

            bottom_edges.append(
                get_edge(
                    bottom[(i + 1) % segments],
                    bottom[i]
                )
            )

        bottom_face = Face(*bottom_edges)
        base_faces.append(bottom_face)

        # Top face (+Z)
        top_edges = []

        for i in range(segments):

            top_edges.append(
                get_edge(
                    top[i],
                    top[(i + 1) % segments]
                )
            )

        top_face = Face(*top_edges)
        base_faces.append(top_face)

        # =========================================
        # SIDE FACES
        # =========================================

        side_faces = []

        for i in range(segments):

            next_i = (i + 1) % segments

            side_face = Face(
                get_edge(
                    bottom[i],
                    bottom[next_i]
                ),
                get_edge(
                    bottom[next_i],
                    top[next_i]
                ),
                get_edge(
                    top[next_i],
                    top[i]
                ),
                get_edge(
                    top[i],
                    bottom[i]
                )
            )

            side_faces.append(side_face)

        # =========================================
        # MESH INITIALIZATION
        # =========================================

        super().__init__(
            base_faces + side_faces
        )

        self.name = "Cylinder"

        # =========================================
        # CYLINDER-SPECIFIC COLLECTIONS
        # =========================================

        self._base_faces = Face.from_faces(
            *base_faces
        )

        self._side_faces = Face.from_faces(
            *side_faces
        )

    @property
    def base_faces(self):
        return self._base_faces

    @property
    def side_faces(self):
        return self._side_faces
