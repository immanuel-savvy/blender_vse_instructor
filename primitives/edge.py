import bpy

from .geometry_ops import Geometry
from .spacial_ordering import SpatialOrdering

from .vertex import Vertex
class Edge(Geometry):

    def __init__(self, vertice_0=None, vertice_1=None):

        self._is_edge_array = (
            vertice_0 is None and vertice_1 is None
        )

        self._start = None
        self._end = None
        self._vertices = []
        self._edges = []

        super().__init__()

        if not self._is_edge_array:
            if vertice_0 is None or vertice_1 is None:
                raise ValueError(
                    "An Edge requires two vertices."
                )

            self._set_endpoints(
                vertice_0,
                vertice_1,
                notify=False
            )

    @property
    def _is_collection(self):
        return self._is_edge_array

    @property
    def _collection(self):
        if not self._is_edge_array:
            raise TypeError(
                "An individual Edge is not a collection."
            )

        return self._edges

    def _new_collection(self):
        return Edge()

    def _collection_add(self, item):

        if getattr(item, "_is_edge_array", False):
            for edge in item:
                self._collection_add(edge)

            return self

        if not (
            hasattr(item, "_start")
            and hasattr(item, "_end")
            and not getattr(item, "_is_edge_array", False)
        ):
            raise TypeError(
                "An Edge array can only contain individual Edges."
            )

        if not any(edge is item for edge in self._edges):
            self._edges.append(item)

            self._edges[:] = SpatialOrdering.sort(
                self._edges
            )

        return self

    def _collection_remove(self, item):
        index = next(
            (
                i for i, edge in enumerate(self._edges)
                if edge is item
            ),
            None
        )

        if index is not None:
            self._edges.pop(index)

        return self

    @classmethod
    def from_edges(cls, *edges):
        result = cls()

        for edge in edges:
            result._collection_add(edge)

        return result

    def _set_endpoints(self, start, end, notify=True):

        if self._is_edge_array:
            raise TypeError(
                "An Edge array has no endpoints."
            )

        if start is None or end is None:
            raise ValueError(
                "An Edge requires two vertices."
            )

        old_start = self._start
        old_end = self._end

        if old_start is start and old_end is end:
            return self

        if old_start is not None:
            old_start._remove_owner(self)

        if old_end is not None and old_end is not old_start:
            old_end._remove_owner(self)

        self._start = start
        self._end = end

        start._add_owner(self)

        if end is not start:
            end._add_owner(self)

        # Spatially ordered view only.
        # _start and _end retain their directed endpoint roles.
        self._vertices = SpatialOrdering.sort(
            [start, end]
        )

        if notify and hasattr(self, "_owners"):
            self._mark_dirty()

        return self

    @property
    def vertices(self):
        if self._is_edge_array:
            return Vertex.from_vertices(
                *SpatialOrdering.vertices(self)
            )

        return Vertex.from_vertices(*self._vertices)

    @property
    def edges(self):
        return self if self._is_edge_array else Edge()

    @property
    def vertice_0(self):
        if self._is_edge_array:
            raise AttributeError(
                "An edge array has no single vertice_0."
            )

        return self._start

    @property
    def vertice_1(self):
        if self._is_edge_array:
            raise AttributeError(
                "An edge array has no single vertice_1."
            )

        return self._end

    def _contains_point(self, point, tolerance=1e-6):

        a, b = self._start, self._end

        ax, ay, az = a.x, a.y, a.z
        bx, by, bz = b.x, b.y, b.z

        px, py, pz = point

        dx = bx - ax
        dy = by - ay
        dz = bz - az

        length_squared = (
            dx * dx + dy * dy + dz * dz
        )

        if length_squared <= tolerance * tolerance:
            return False

        t = (
            (px - ax) * dx
            + (py - ay) * dy
            + (pz - az) * dz
        ) / length_squared

        if t <= 0 or t >= 1:
            return False

        closest = (
            ax + t * dx,
            ay + t * dy,
            az + t * dz
        )

        distance_squared = sum(
            (p - q) ** 2
            for p, q in zip(point, closest)
        )

        return distance_squared <= tolerance * tolerance

    def split(self, location, tolerance=1e-6):

        if self._is_edge_array:
            raise TypeError(
                "Only an individual Edge can be split."
            )

        if self.is_deleted:
            raise ValueError(
                "A deleted Edge cannot be split."
            )

        if (
            hasattr(location, "x")
            and hasattr(location, "y")
            and hasattr(location, "z")
        ):
            vertex = location

        else:
            if len(location) != 3:
                raise ValueError(
                    "A split location requires three coordinates."
                )

            vertex = Vertex(*location)

        point = (vertex.x, vertex.y, vertex.z)

        if not self._contains_point(point, tolerance):
            raise ValueError(
                "The split vertex must lie inside the edge path."
            )

        original_start = self._start
        original_end = self._end

        loops = tuple(
            owner
            for owner in self._owners
            if hasattr(owner, "_replace_edge")
        )

        # Preserve the original edge as the first segment.
        self._set_endpoints(
            original_start,
            vertex,
            notify=False
        )

        second_edge = Edge(vertex, original_end)

        # Every owning loop receives the same edge objects.
        for loop in loops:
            loop._replace_edge(
                self,
                (self, second_edge)
            )

        self._mark_dirty()

        return Edge.from_edges(self, second_edge)

    def extend(self, vertice):

        if self._is_edge_array:
            raise NotImplementedError(
                "Extending an edge array is not implemented."
            )

        return Edge(self._end, vertice)

    def derive_edge_loop(self, opposite_edge):

        if (
            self._is_edge_array
            or getattr(opposite_edge, "_is_edge_array", False)
        ):
            raise NotImplementedError(
                "Cannot derive an EdgeLoop from an edge array."
            )

        from .edge_loop import EdgeLoop

        side_0 = Edge(
            self._end,
            opposite_edge._end
        )

        side_1 = Edge(
            opposite_edge._start,
            self._start
        )

        return EdgeLoop(
            self,
            side_0,
            opposite_edge,
            side_1
        )

    def extrude(self, displacement):

        if self._is_edge_array:
            raise NotImplementedError(
                "Extruding an edge array is not implemented."
            )

        dx, dy, dz = displacement

        displaced_start = Vertex(
            self._start.x + dx,
            self._start.y + dy,
            self._start.z + dz
        )

        displaced_end = Vertex(
            self._end.x + dx,
            self._end.y + dy,
            self._end.z + dz
        )

        opposite_edge = Edge(
            displaced_start,
            displaced_end
        )

        loop = self.derive_edge_loop(opposite_edge)

        meshes = []

        for edge_loop in tuple(self.owners):
            for face in tuple(edge_loop.owners):
                for mesh in tuple(face.owners):

                    if (
                        hasattr(mesh, "add_face")
                        and not any(
                            item is mesh for item in meshes
                        )
                    ):
                        meshes.append(mesh)

        generated_face = loop.to_face()

        adjacent_faces = [
            face
            for edge_loop in tuple(self.owners)
            for face in tuple(edge_loop.owners)
        ]

        if adjacent_faces:
            generated_face.material = adjacent_faces[0].material

        for mesh in meshes:
            mesh.add_face(generated_face)

        return loop

    def _draw(self, context):
        return self.draw.edge(self)

    def __repr__(self):

        if self._is_edge_array:
            return f"EdgeArray(edges={len(self._edges)})"

        return f"Edge({self._start}, {self._end})"
