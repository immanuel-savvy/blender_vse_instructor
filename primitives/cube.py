import bpy
import math

from .mesh import Mesh
from .vertex import Vertex
from .edge import Edge
from .face import Face
class Cube(Mesh):

    def __init__(
        self,
        width,
        length,
        height,
        cursor=(0, 0, 0)
    ):

        if width <= 0:
            raise ValueError("Width must be greater than zero.")

        if length <= 0:
            raise ValueError("Length must be greater than zero.")

        if height <= 0:
            raise ValueError("Height must be greater than zero.")

        x, y, z = cursor

        hw = width / 2
        hl = length / 2
        hh = height / 2

        # =========================================
        # VERTICES
        # =========================================

        vertices = [

            # Bottom
            Vertex(x - hw, y - hl, z - hh),  # 0
            Vertex(x + hw, y - hl, z - hh),  # 1
            Vertex(x + hw, y + hl, z - hh),  # 2
            Vertex(x - hw, y + hl, z - hh),  # 3

            # Top
            Vertex(x - hw, y - hl, z + hh),  # 4
            Vertex(x + hw, y - hl, z + hh),  # 5
            Vertex(x + hw, y + hl, z + hh),  # 6
            Vertex(x - hw, y + hl, z + hh),  # 7
        ]

        # =========================================
        # EDGE CACHE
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
        # FACES
        # =========================================

        face_indices = [

            (0, 3, 2, 1),  # Bottom (-Z)
            (4, 5, 6, 7),  # Top (+Z)

            (0, 1, 5, 4),  # Back (-Y)
            (1, 2, 6, 5),  # Right (+X)
            (2, 3, 7, 6),  # Front (+Y)
            (3, 0, 4, 7),  # Left (-X)
        ]

        faces = []

        for indices in face_indices:

            edges = []

            for i in range(len(indices)):

                start = vertices[indices[i]]
                end = vertices[
                    indices[(i + 1) % len(indices)]
                ]

                edges.append(
                    get_edge(start, end)
                )

            faces.append(
                Face(*edges)
            )

        # =========================================
        # MESH INITIALIZATION
        # =========================================

        super().__init__(faces)

        self.name = "Cube"
