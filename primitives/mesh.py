import bpy

from .geometry_ops import Geometry
from .spacial_ordering import SpatialOrdering

from .face import Face
from .edge import Edge
from .vertex import Vertex
class Mesh(Geometry):

    def __init__(self, faces=None):

        self._faces = []
        self._edges = []
        self._vertices = []

        self._name = "Mesh"
        self._scene = None
        self._blender_object = None

        super().__init__()

        if faces is not None:
            self._collection_extend(faces)

    @property
    def _is_collection(self):
        return True

    @property
    def effective_auto_draw(self):

        if self._auto_draw is not None:
            return self._auto_draw

        if self._scene is not None:
            return self._scene.auto_draw

        return False

    # COLLECTION CONTRACT

    @property
    def _collection(self):
        return self._faces

    def _new_collection(self):
        return Mesh()

    def _append_face(self, face):

        if not (
            hasattr(face, "edge_loop")
            and face.edge_loop is not None
            and not getattr(face, "_is_face_array", False)
        ):
            raise TypeError(
                "A Mesh can only contain individual Faces."
            )

        if any(item is face for item in self._faces):
            return False

        self._faces.append(face)
        face._add_owner(self)

        return True

    def _collection_add(self, face):

        if getattr(face, "_is_face_array", False):
            return self._collection_extend(face)

        if self._append_face(face):
            self._mark_dirty()

        return self

    def _collection_extend(self, items):

        changed = False

        for face in items:

            if getattr(face, "_is_face_array", False):
                for item in face:
                    if self._append_face(item):
                        changed = True

            else:
                if self._append_face(face):
                    changed = True

        if changed:
            self._mark_dirty()

        return self

    def _collection_remove(self, face):

        index = next(
            (
                i for i, item in enumerate(self._faces)
                if item is face
            ),
            None
        )

        if index is None:
            return self

        removed = self._faces.pop(index)
        removed._remove_owner(self)

        self._mark_dirty()

        return self

    # FACE REPLACEMENT

    def _replace_face(self, original, replacements):

        index = next(
            (
                i for i, face in enumerate(self._faces)
                if face is original
            ),
            None
        )

        if index is None:
            return False

        if (
            hasattr(replacements, "edge_loop")
            and not getattr(replacements, "_is_face_array", False)
        ):
            generated = [replacements]

        elif getattr(replacements, "_is_face_array", False):
            generated = list(replacements)

        else:
            generated = list(replacements)

        for face in generated:
            if not (
                hasattr(face, "edge_loop")
                and face.edge_loop is not None
                and not getattr(face, "_is_face_array", False)
            ):
                raise TypeError(
                    "Replacement geometry must contain individual Faces."
                )

        if not any(face is original for face in generated):
            original._remove_owner(self)
            self._faces.pop(index)

        for face in generated:
            if not any(item is face for item in self._faces):
                self._faces.append(face)
                face._add_owner(self)

        self._mark_dirty()

        return True

    # TOPOLOGY

    def _collect_topology(self):

        edges = {}
        vertices = {}

        for face in self._faces:

            if face.edge_loop is None:
                continue

            for edge in face.edge_loop.boundary:

                edges[id(edge)] = edge

                for vertex in (edge._start, edge._end):
                    vertices[id(vertex)] = vertex

        self._faces = SpatialOrdering.faces(
            self._faces
        )

        self._edges = SpatialOrdering.sort(
            list(edges.values())
        )

        self._vertices = SpatialOrdering.sort(
            list(vertices.values())
        )

        return self

    # PROPERTIES

    @property
    def faces(self):
        return Face.from_faces(*self._faces)

    @property
    def edges(self):
        return Edge.from_edges(*self._edges)

    @property
    def vertices(self):
        return Vertex.from_vertices(*self._vertices)

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):

        value = str(value)

        if self._name == value:
            return

        obj = self._blender_object

        if obj is not None and bpy.data.objects.get(obj.name) is obj:

            obj.name = value
            self._name = obj.name

            if obj.data is not None:
                obj.data.name = self._name

        else:
            self._blender_object = None
            self._name = value

    # OPERATIONS

    def add_face(self, face):
        return self._collection_add(face)

    def delete_face(self, face):
        return self._collection_remove(face)

    def _mark_dirty(self, _visited=None):

        if _visited is not None and id(self) in _visited:
            return self

        self._collect_topology()

        return super()._mark_dirty(_visited)

    def _draw(self, context):
        return self.draw.mesh(self)

    def __repr__(self):

        return (
            f"Mesh("
            f"vertices={len(self._vertices)}, "
            f"edges={len(self._edges)}, "
            f"faces={len(self._faces)})"
        )
