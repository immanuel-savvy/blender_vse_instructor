import bpy
import math

from .vertex import Vertex
from .edge import Edge
from .face import Face
from .mesh import Mesh
class Frustum(Mesh):

    def __init__(
        self,
        bottom_radius,
        top_radius,
        height,
        segments=16,
        cursor=(0, 0, 0)
    ):

        if bottom_radius <= 0 or top_radius <= 0:
            raise ValueError("Both radii must be positive.")

        if height <= 0:
            raise ValueError("Height must be positive.")

        if segments < 3:
            raise ValueError("A frustum requires at least 3 segments.")

        x, y, z = cursor
        half_height = height / 2

        bottom = []
        top = []

        for i in range(segments):

            angle = 2 * math.pi * i / segments

            cosine = math.cos(angle)
            sine = math.sin(angle)

            bottom.append(
                Vertex(
                    x + bottom_radius * cosine,
                    y + bottom_radius * sine,
                    z - half_height
                )
            )

            top.append(
                Vertex(
                    x + top_radius * cosine,
                    y + top_radius * sine,
                    z + half_height
                )
            )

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

        bottom_face = make_face(list(reversed(bottom)))
        top_face = make_face(top)

        sides = []

        for i in range(segments):

            next_i = (i + 1) % segments

            sides.append(
                make_face([
                    bottom[i],
                    bottom[next_i],
                    top[next_i],
                    top[i]
                ])
            )

        super().__init__([bottom_face, top_face] + sides)

        self._bottom = bottom_face
        self._top = top_face
        self._sides = sides

        self.name = "Frustum"

    @property
    def bottom(self):
        return self._bottom

    @property
    def top(self):
        return self._top

    @property
    def sides(self):
        return Face.from_faces(*self._sides)
