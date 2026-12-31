import bpy

from .transform import Transform
from .draw import Draw
class GeometryOp:

    def __init__(self):
        self._deleted = False
        self._owners = []

    @property
    def is_deleted(self):
        return self._deleted

    @property
    def owners(self):
        return tuple(self._owners)

    def delete(self):
        if self._deleted:
            return self

        self._deleted = True

        visited = set()

        for owner in tuple(self._owners):
            owner._mark_dirty(visited)

        return self

    def _add_owner(self, owner):
        if owner is self:
            raise ValueError("A geometry object cannot own itself.")

        if not any(item is owner for item in self._owners):
            self._owners.append(owner)

    def _remove_owner(self, owner):
        self._owners = [
            item for item in self._owners
            if item is not owner
        ]


class Geometry(GeometryOp):

    def __init__(self):
        super().__init__()

        self._material = None
        self._is_dirty = True
        self._auto_draw = None

        self.transform = Transform(self)
        self.draw = Draw(self)

    @property
    def material(self):
        return self._material

    @material.setter
    def material(self, value):
        if self._material is value:
            return

        self._material = value
        self._mark_dirty()

    @property
    def is_dirty(self):
        return self._is_dirty

    @property
    def auto_draw(self):
        return self._auto_draw

    @auto_draw.setter
    def auto_draw(self, value):
        if value not in (None, True, False):
            raise TypeError("auto_draw must be True, False or None.")

        self._auto_draw = value

        if value is True and self.is_dirty:
            self._synchronize_if_drawn()

    @property
    def effective_auto_draw(self):
        if self._auto_draw is not None:
            return self._auto_draw

        for owner in self._owners:
            if hasattr(owner, "effective_auto_draw"):
                return owner.effective_auto_draw

        return False

    def _synchronize_if_drawn(self):
        if (
            self.effective_auto_draw
            and self.draw._context is not None
            and self.draw._context.contains(self)
        ):
            self.draw.update()

    def _mark_dirty(self, _visited=None):

        if _visited is None:
            _visited = set()

        identity = id(self)

        if identity in _visited:
            return self

        _visited.add(identity)

        self._is_dirty = True

        # Propagate first. Shared owners are visited only once.
        for owner in tuple(self._owners):
            owner._mark_dirty(_visited)

        # Synchronize this geometry only after propagation.
        self._synchronize_if_drawn()

        return self

    def _mark_clean(self):
        self._is_dirty = False
        return self

    # COLLECTION INTERFACE

    @property
    def _is_collection(self):
        return False

    @property
    def _collection(self):
        raise TypeError(
            f"{type(self).__name__} does not implement a collection."
        )

    def __len__(self):
        return len(self._collection)

    def __iter__(self):
        return iter(self._collection)

    def __getitem__(self, index):
        return self._collection[index]

    def __contains__(self, item):
        return any(
            candidate is item
            for candidate in self._collection
        )

    # COLLECTION OPERATORS

    def _as_collection(self):
        if self._is_collection:
            return self

        result = self._new_collection()
        result._collection_add(self)
        return result

    def __add__(self, other):
        if not hasattr(other, "_as_collection"):
            return NotImplemented

        result = self._new_collection()
        result._collection_extend(self._as_collection())
        result._collection_extend(other._as_collection())
        return result

    def __iadd__(self, other):
        self._collection_add(other)
        return self

    def __sub__(self, other):
        if not hasattr(other, "_as_collection"):
            return NotImplemented

        result = self._new_collection()
        excluded = list(other._as_collection())

        for item in self._as_collection():
            if not any(item is candidate for candidate in excluded):
                result._collection_add(item)

        return result

    def __isub__(self, other):
        for item in tuple(other._as_collection()):
            self._collection_remove(item)

        return self

    def _new_collection(self):
        raise NotImplementedError

    def _collection_add(self, item):
        raise NotImplementedError

    def _collection_extend(self, items):
        for item in items:
            self._collection_add(item)

    def _collection_remove(self, item):
        raise NotImplementedError
