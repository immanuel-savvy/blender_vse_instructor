import bpy

from .geometry_ops import Geometry
from .spacial_ordering import SpatialOrdering
from .edge import Edge
class EdgeLoop(Geometry):

    def __init__(self, *edges):

        self._boundary = []
        self._edges = []

        for edge in edges:

            if getattr(edge, "_is_edge_array", False):
                self._boundary.extend(list(edge))

            elif (
                hasattr(edge, "_start")
                and hasattr(edge, "_end")
            ):
                self._boundary.append(edge)

            else:
                raise TypeError(
                    "An EdgeLoop can only contain Edge objects."
                )

        unique = []

        for edge in self._boundary:
            if not any(item is edge for item in unique):
                unique.append(edge)

        self._boundary = unique

        super().__init__()

        self._refresh_edges()

        for edge in self._boundary:
            edge._add_owner(self)

    @property
    def _collection(self):
        return self._boundary

    def _new_collection(self):
        return EdgeLoop()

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
                "An EdgeLoop can only contain individual Edges."
            )

        if not any(edge is item for edge in self._boundary):
            self._boundary.append(item)
            item._add_owner(self)

        self._refresh_edges()
        self._mark_dirty()

        return self

    def _collection_remove(self, item):

        index = next(
            (
                i for i, edge in enumerate(self._boundary)
                if edge is item
            ),
            None
        )

        if index is None:
            return self

        self._boundary.pop(index)
        item._remove_owner(self)

        self._refresh_edges()
        self._mark_dirty()

        return self

    def _replace_edge(self, original, replacements):

        index = next(
            (
                i for i, edge in enumerate(self._boundary)
                if edge is original
            ),
            None
        )

        if index is None:
            return False

        if (
            hasattr(replacements, "_start")
            and hasattr(replacements, "_end")
            and not getattr(replacements, "_is_edge_array", False)
        ):
            replacements = (replacements,)

        elif getattr(replacements, "_is_edge_array", False):
            replacements = tuple(replacements)

        else:
            replacements = tuple(replacements)

        for edge in replacements:
            if not (
                hasattr(edge, "_start")
                and hasattr(edge, "_end")
                and not getattr(edge, "_is_edge_array", False)
            ):
                raise TypeError(
                    "Edge replacements must be individual Edges."
                )

        new_boundary = (
            self._boundary[:index]
            + list(replacements)
            + self._boundary[index + 1:]
        )

        unique = []

        for edge in new_boundary:
            if not any(item is edge for item in unique):
                unique.append(edge)

        old_edges = tuple(self._boundary)
        new_edges = tuple(unique)

        for edge in old_edges:
            if not any(item is edge for item in new_edges):
                edge._remove_owner(self)

        for edge in new_edges:
            if not any(item is edge for item in old_edges):
                edge._add_owner(self)

        self._boundary = unique
        self._refresh_edges()

        return True

    def _refresh_edges(self):
        self._edges = SpatialOrdering.sort(
            self._boundary
        )

    def _mark_dirty(self, _visited=None):
        self._refresh_edges()
        return super()._mark_dirty(_visited)

    def _boundary_vertices(self):

        if not self._boundary:
            return []

        result = []
        visited = set()

        first_edge = self._boundary[0]

        start = first_edge._start
        current = first_edge._end

        result.append(start)
        visited.add(id(first_edge))

        while current is not start:

            result.append(current)

            available = [
                edge
                for edge in self._boundary
                if (
                    id(edge) not in visited
                    and (
                        edge._start is current
                        or edge._end is current
                    )
                )
            ]

            if len(available) != 1:
                raise ValueError(
                    "Edges do not form a closed, connected loop."
                )

            edge = available[0]
            visited.add(id(edge))

            current = (
                edge._end
                if edge._start is current
                else edge._start
            )

        if (
            len(visited) != len(self._boundary)
            or len(result) < 3
        ):
            raise ValueError(
                "Edges do not form a closed, connected loop."
            )

        return result

    @property
    def edges(self):
        return Edge.from_edges(*self._edges)

    @property
    def vertices(self):

        from .vertex import Vertex

        return Vertex.from_vertices(
            *SpatialOrdering.sort(
                self._boundary_vertices()
            )
        )

    @property
    def boundary(self):
        return self

    def to_face(self):

        from .face import Face

        return Face(self)

    def split_edge(self, edge, vertice):

        if not any(
            item is edge for item in self._boundary
        ):
            raise ValueError(
                "The edge does not belong to this EdgeLoop."
            )

        edge.split(vertice)
        return self

    def _draw(self, context):
        return self.draw.edge_loop(self)

    def __repr__(self):
        return f"EdgeLoop(edges={len(self._boundary)})"
