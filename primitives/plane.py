import bpy
import math

from .mesh import Mesh
from .vertex import Vertex
from .edge import Edge
from .face import Face
class Plane(Mesh):

    def __init__(
        self,
        width,
        length,
        subdivisions=(1, 1),
        cursor=(0, 0, 0)
    ):

        if width <= 0:
            raise ValueError("Width must be greater than zero.")

        if length <= 0:
            raise ValueError("Length must be greater than zero.")

        if len(subdivisions) != 2:
            raise ValueError(
                "Subdivisions must contain (width, length)."
            )

        sx, sy = subdivisions

        if (
            not isinstance(sx, int)
            or not isinstance(sy, int)
            or sx < 1
            or sy < 1
        ):
            raise ValueError(
                "Subdivisions must be positive integers."
            )

        x, y, z = cursor

        hw = width / 2
        hl = length / 2

        # =========================================
        # VERTICES
        # =========================================

        vertices = []

        for row in range(sy + 1):

            py = y + hl - (length * row / sy)

            vertex_row = []

            for col in range(sx + 1):

                px = x - hw + (width * col / sx)

                vertex_row.append(
                    Vertex(px, py, z)
                )

            vertices.append(vertex_row)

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
        # FACES
        # =========================================

        faces = []

        for row in range(sy):

            for col in range(sx):

                top_left = vertices[row][col]
                top_right = vertices[row][col + 1]

                bottom_left = vertices[row + 1][col]
                bottom_right = vertices[row + 1][col + 1]

                # Counter-clockwise when viewed from +Z

                boundary = [
                    top_left,
                    bottom_left,
                    bottom_right,
                    top_right
                ]

                edges = []

                for i in range(len(boundary)):

                    start = boundary[i]
                    end = boundary[(i + 1) % len(boundary)]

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

        self.name = "Plane"
