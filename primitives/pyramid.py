import bpy
import math

from .vertex import Vertex
from .edge import Edge
from .face import Face
from .mesh import Mesh
class Pyramid(Mesh):

    def __init__(
        self,
        radius,
        height,
        sides=4,
        cursor=(0, 0, 0)
    ):

        if radius <= 0 or height <= 0:
            raise ValueError("Radius and height must be positive.")

        if sides < 3:
            raise ValueError("A pyramid requires at least 3 sides.")

        x, y, z = cursor
        half_height = height / 2

        base = []

        for i in range(sides):

            angle = 2 * math.pi * i / sides

            base.append(
                Vertex(
                    x + radius * math.cos(angle),
                    y + radius * math.sin(angle),
                    z - half_height
                )
            )

        apex = Vertex(x, y, z + half_height)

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

        faces = []

        # Base
        faces.append(
            make_face(list(reversed(base)))
        )

        # Triangular sides
        for i in range(sides):

            next_i = (i + 1) % sides

            faces.append(
                make_face([
                    base[i],
                    base[next_i],
                    apex
                ])
            )

        super().__init__(faces)

        self.name = "Pyramid"
