import bpy

from .geometry_ops import Geometry
from .spacial_ordering import SpatialOrdering


class _VertexLocation(dict):

    def __init__(self, vertex, values):
        self._vertex = vertex
        super().__init__(values)

    def __setitem__(self, key, value):
        if key not in ("x", "y", "z"):
            raise KeyError(
                "Vertex coordinates must be x, y or z."
            )

        if self.get(key) == value:
            return

        super().__setitem__(key, value)
        self._vertex._mark_dirty()

    def update(self, *args, **kwargs):
        values = dict(*args, **kwargs)

        changed = False

        for key, value in values.items():
            if key not in ("x", "y", "z"):
                raise KeyError(
                    "Vertex coordinates must be x, y or z."
                )

            if self.get(key) != value:
                dict.__setitem__(self, key, value)
                changed = True

        if changed:
            self._vertex._mark_dirty()

    def __delitem__(self, key):
        raise TypeError(
            "Vertex coordinates cannot be deleted."
        )

    def clear(self):
        raise TypeError(
            "Vertex coordinates cannot be cleared."
        )

    def pop(self, *args):
        raise TypeError(
            "Vertex coordinates cannot be removed."
        )

    def popitem(self):
        raise TypeError(
            "Vertex coordinates cannot be removed."
        )

    def setdefault(self, *args):
        raise TypeError(
            "Vertex coordinates are fixed to x, y and z."
        )


class Vertex(Geometry):

    def __init__(self, x=None, y=None, z=None):

        self._is_vertex_array = (
            x is None and y is None and z is None
        )

        self._vertices = []
        self._location = None

        super().__init__()

        if not self._is_vertex_array:
            if x is None or y is None or z is None:
                raise ValueError(
                    "A Vertex requires x, y and z coordinates."
                )

            self._location = _VertexLocation(
                self,
                {
                    "x": x,
                    "y": y,
                    "z": z
                }
            )

    @property
    def _is_collection(self):
        return self._is_vertex_array

    @property
    def _collection(self):
        if not self._is_vertex_array:
            raise TypeError(
                "An individual Vertex is not a collection."
            )

        return self._vertices

    def _new_collection(self):
        return Vertex()

    def _collection_add(self, item):

        if getattr(item, "_is_vertex_array", False):
            for vertex in item:
                self._collection_add(vertex)

            return self

        if not (
            hasattr(item, "location")
            and all(
                axis in item.location
                for axis in ("x", "y", "z")
            )
            and not getattr(item, "_is_vertex_array", False)
        ):
            raise TypeError(
                "A Vertex collection can only contain Vertices."
            )

        if not any(vertex is item for vertex in self._vertices):
            self._vertices.append(item)

            self._vertices[:] = SpatialOrdering.sort(
                self._vertices
            )

        return self

    def _collection_remove(self, item):
        index = next(
            (
                i for i, vertex in enumerate(self._vertices)
                if vertex is item
            ),
            None
        )

        if index is not None:
            self._vertices.pop(index)

        return self

    @classmethod
    def from_vertices(cls, *vertices):
        result = cls()

        for vertex in vertices:
            result._collection_add(vertex)

        return result

    @property
    def location(self):
        if self._is_vertex_array:
            raise AttributeError(
                "A Vertex array has no single location."
            )

        return self._location

    @location.setter
    def location(self, values):
        if self._is_vertex_array:
            raise AttributeError(
                "A Vertex array has no single location."
            )

        if not all(
            axis in values
            for axis in ("x", "y", "z")
        ):
            raise ValueError(
                "A Vertex location requires x, y and z."
            )

        self._location = _VertexLocation(
            self,
            {
                "x": values["x"],
                "y": values["y"],
                "z": values["z"]
            }
        )

        if hasattr(self, "_owners"):
            self._mark_dirty()

    def _set_location(self, x, y, z, notify=True):

        if self._is_vertex_array:
            raise TypeError(
                "Cannot set the location of a Vertex array."
            )

        changed = (
            self.x != x
            or self.y != y
            or self.z != z
        )

        if not changed:
            return self

        # Bypass observable dictionary hooks.
        # Batch transformations can notify owners once.
        dict.__setitem__(self._location, "x", x)
        dict.__setitem__(self._location, "y", y)
        dict.__setitem__(self._location, "z", z)

        if notify:
            self._mark_dirty()

        return self

    @property
    def vertices(self):
        if self._is_vertex_array:
            return self

        return Vertex.from_vertices(self)

    @property
    def x(self):
        if self._is_vertex_array:
            raise AttributeError(
                "A Vertex array has no single x coordinate."
            )

        return self._location["x"]

    @property
    def y(self):
        if self._is_vertex_array:
            raise AttributeError(
                "A Vertex array has no single y coordinate."
            )

        return self._location["y"]

    @property
    def z(self):
        if self._is_vertex_array:
            raise AttributeError(
                "A Vertex array has no single z coordinate."
            )

        return self._location["z"]

    def _draw(self, context):
        if self._is_vertex_array:
            raise NotImplementedError(
                "Draw individual vertices."
            )

        return self.draw.vertex(self)

    def __repr__(self):
        if self._is_vertex_array:
            return f"VertexArray(vertices={len(self._vertices)})"

        return f"Vertex({self.x}, {self.y}, {self.z})"
