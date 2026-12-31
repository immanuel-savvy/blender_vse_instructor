import bpy
import math

from .vertex import Vertex
from .edge import Edge
from .face import Face
from .mesh import Mesh
class Tube(Mesh):

    def __init__(
        self,
        outer_radius,
        inner_radius,
        height,
        segments=24,
        cursor=(0, 0, 0)
    ):

        if outer_radius <= 0 or inner_radius <= 0:
            raise ValueError("Both radii must be positive.")

        if inner_radius >= outer_radius:
            raise ValueError(
                "Inner radius must be smaller than outer radius."
            )

        if height <= 0:
            raise ValueError("Height must be positive.")

        if segments < 3:
            raise ValueError("A tube requires at least 3 segments.")

        x, y, z = cursor
        half_height = height / 2

        # VERTICES

        outer_bottom = []
        outer_top = []
        inner_bottom = []
        inner_top = []

        for i in range(segments):

            angle = 2 * math.pi * i / segments

            cosine = math.cos(angle)
            sine = math.sin(angle)

            outer_bottom.append(
                Vertex(
                    x + outer_radius * cosine,
                    y + outer_radius * sine,
                    z - half_height
                )
            )

            outer_top.append(
                Vertex(
                    x + outer_radius * cosine,
                    y + outer_radius * sine,
                    z + half_height
                )
            )

            inner_bottom.append(
                Vertex(
                    x + inner_radius * cosine,
                    y + inner_radius * sine,
                    z - half_height
                )
            )

            inner_top.append(
                Vertex(
                    x + inner_radius * cosine,
                    y + inner_radius * sine,
                    z + half_height
                )
            )

        # EDGE CACHE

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

        faces = []

        outer_faces = []
        inner_faces = []
        top_faces = []
        bottom_faces = []

        for i in range(segments):

            next_i = (i + 1) % segments

            # Outer wall

            face = make_face([
                outer_bottom[i],
                outer_bottom[next_i],
                outer_top[next_i],
                outer_top[i]
            ])

            faces.append(face)
            outer_faces.append(face)

            # Inner wall

            face = make_face([
                inner_bottom[next_i],
                inner_bottom[i],
                inner_top[i],
                inner_top[next_i]
            ])

            faces.append(face)
            inner_faces.append(face)

            # Top annulus

            face = make_face([
                outer_top[i],
                outer_top[next_i],
                inner_top[next_i],
                inner_top[i]
            ])

            faces.append(face)
            top_faces.append(face)

            # Bottom annulus

            face = make_face([
                outer_bottom[next_i],
                outer_bottom[i],
                inner_bottom[i],
                inner_bottom[next_i]
            ])

            faces.append(face)
            bottom_faces.append(face)

        super().__init__(faces)

        self._outer = outer_faces
        self._inner = inner_faces
        self._top = top_faces
        self._bottom = bottom_faces

        self.name = "Tube"

    @property
    def outer(self):
        return Face.from_faces(*self._outer)

    @property
    def inner(self):
        return Face.from_faces(*self._inner)

    @property
    def top(self):
        return Face.from_faces(*self._top)

    @property
    def bottom(self):
        return Face.from_faces(*self._bottom)
