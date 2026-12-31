import bpy
import math

from .vertex import Vertex
from .edge import Edge
from .face import Face
from .mesh import Mesh
class Cone(Mesh):

    def __init__(
        self,
        radius,
        height,
        segments=16,
        cursor=(0, 0, 0)
    ):

        if radius <= 0 or height <= 0:
            raise ValueError("Radius and height must be positive.")

        if segments < 3:
            raise ValueError("A cone requires at least 3 segments.")

        x, y, z = cursor
        half_height = height / 2

        bottom = []

        for i in range(segments):

            angle = 2 * math.pi * i / segments

            bottom.append(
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

        # FACES

        base = make_face(list(reversed(bottom)))

        sides = []

        for i in range(segments):

            next_i = (i + 1) % segments

            sides.append(
                make_face([
                    bottom[i],
                    bottom[next_i],
                    apex
                ])
            )

        super().__init__([base] + sides)

        self._base = base
        self._sides = sides
        self._apex = apex

        self.name = "Cone"

    @property
    def base(self):
        return self._base

    @property
    def sides(self):
        return Face.from_faces(*self._sides)

    @property
    def apex(self):
        return self._apex
