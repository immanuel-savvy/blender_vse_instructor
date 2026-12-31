import bpy

from .spacial_ordering import SpatialOrdering

from .geometry_ops import Geometry
from .edge import Edge
from .edge_loop import EdgeLoop
from .vertex import Vertex
class Face(Geometry):

    def __init__(self, *edges):

        self._is_face_array = False
        self._faces = []
        self.edge_loop = None
        self._edges = []

        if not edges:
            self._is_face_array = True

        elif all(
            getattr(item, "_is_face_array", False) is False
            and getattr(item, "edge_loop", None) is not None
            for item in edges
        ):
            self._is_face_array = True
            self._faces = list(edges)
            self._refresh()

        elif (
            len(edges) == 1
            and hasattr(edges[0], "_boundary")
            and hasattr(edges[0], "_replace_edge")
        ):
            self.edge_loop = edges[0]
            self._refresh()

        else:
            self.edge_loop = EdgeLoop(*edges)
            self._refresh()

        super().__init__()

        if not self._is_face_array and self.edge_loop is not None:
            self.edge_loop._add_owner(self)

    @staticmethod
    def _spatial_ordering():
        return SpatialOrdering

    @property
    def _is_collection(self):
        return self._is_face_array

    @property
    def vertices(self):

        if self._is_face_array:
            vertices = []

            for face in self._faces:
                vertices.extend(face.edge_loop.vertices)

            return Vertex.from_vertices(
                *self._spatial_ordering().sort(vertices)
            )

        return self.edge_loop.vertices

    @property
    def _collection(self):

        if not self._is_face_array:
            raise TypeError(
                "An individual Face is not a collection."
            )

        return self._faces

    def _new_collection(self):
        return Face()

    def _collection_add(self, *faces):

        for face in faces:
            if not any(face is item for item in self._faces):
                self._faces.append(face)

        self._faces[:] = self._spatial_ordering().faces(
            self._faces
        )

        return self

    def _collection_remove(self, *faces):

        for face in faces:
            self._faces = [
                item for item in self._faces
                if item is not face
            ]

        self._faces[:] = self._spatial_ordering().faces(
            self._faces
        )

        return self

    @classmethod
    def from_faces(cls, *faces):

        result = cls()

        for face in faces:
            result._collection_add(face)

        return result

    def _refresh(self):

        if self._is_face_array:
            self._faces = self._spatial_ordering().faces(
                self._faces
            )
            return

        if self.edge_loop is not None:
            self._edges = self._spatial_ordering().sort(
                self.edge_loop.boundary
            )

    @property
    def faces(self):

        if self._is_face_array:
            return self

        return Face.from_faces(self)

    @property
    def edges(self):

        if self._is_face_array:

            edges = []

            for face in self._faces:
                edges.extend(face.edge_loop.boundary)

            return Edge.from_edges(
                *self._spatial_ordering().sort(edges)
            )

        return Edge.from_edges(*self._edges)

    @property
    def boundary(self):

        if self._is_face_array:
            raise AttributeError(
                "A Face collection has no single boundary."
            )

        return self.edge_loop

    def _set_edge_loop(self, new_loop):

        if self._is_face_array:
            raise TypeError(
                "A Face array has no single edge loop."
            )

        if self.edge_loop is new_loop:
            return self

        old_loop = self.edge_loop

        if old_loop is not None:
            old_loop._remove_owner(self)

        self.edge_loop = new_loop

        if new_loop is not None:
            new_loop._add_owner(self)

        self._refresh()
        self._mark_dirty()

        return self

    def extrude(self, displacement):

        if self._is_face_array:
            raise NotImplementedError(
                "Extruding a Face collection is not implemented."
            )

        if self.is_deleted:
            raise ValueError(
                "A deleted Face cannot be extruded."
            )

        dx, dy, dz = displacement

        original_loop = self.edge_loop
        original_edges = tuple(original_loop.boundary)

        displaced = {}

        def displace(vertex):

            key = id(vertex)

            if key not in displaced:
                displaced[key] = Vertex(
                    vertex.x + dx,
                    vertex.y + dy,
                    vertex.z + dz
                )

            return displaced[key]

        side_faces = []
        top_edges = []

        for edge in original_edges:

            start = edge._start
            end = edge._end

            displaced_start = displace(start)
            displaced_end = displace(end)

            top_edge = Edge(
                displaced_start,
                displaced_end
            )

            top_edges.append(top_edge)

            side_end = Edge(
                end,
                displaced_end
            )

            side_start = Edge(
                displaced_start,
                start
            )

            side_loop = EdgeLoop(
                edge,
                side_end,
                top_edge,
                side_start
            )

            side_face = Face(side_loop)
            side_face.material = self.material

            side_faces.append(side_face)

        owning_meshes = tuple(
            owner
            for owner in self.owners
            if (
                hasattr(owner, "add_face")
                and hasattr(owner, "_faces")
            )
        )

        self._set_edge_loop(
            EdgeLoop(*top_edges)
        )

        for mesh in owning_meshes:
            for side_face in side_faces:
                mesh.add_face(side_face)

        self._mark_dirty()

        return Face.from_faces(
            self,
            *side_faces
        )

    def _mark_dirty(self, _visited=None):

        if not self._is_face_array:
            self._refresh()

        return super()._mark_dirty(_visited)

    def _draw(self, context):

        if self._is_face_array:
            raise NotImplementedError(
                "Draw individual faces from a Face collection."
            )

        return self.draw.face(self)

    def __repr__(self):

        if self._is_face_array:
            return f"FaceArray(faces={len(self._faces)})"

        return f"Face(edges={len(self._edges)})"
