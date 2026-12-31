import bpy

from .draw import DrawContext
class Scene:

    def __init__(self, data=None):
        self._data = data or bpy.context.scene

        self._draw_context = DrawContext(
            collection=self._data.collection
        )

        self._auto_draw = False
        self._primitives = {}

    # -------------------------
    # ACCESS
    # -------------------------

    @property
    def data(self):
        return self._data

    @property
    def name(self):
        return self._data.name

    @property
    def objects(self):
        return self._data.objects

    @property
    def auto_draw(self):
        return self._auto_draw

    @auto_draw.setter
    def auto_draw(self, value):
        self._auto_draw = bool(value)

        if self._auto_draw:
            for primitive in tuple(self._primitives.values()):
                if primitive.is_dirty:
                    primitive.draw.update()

    # -------------------------
    # RETRIEVAL
    # -------------------------

    @classmethod
    def current(cls):
        return cls(bpy.context.scene)

    @classmethod
    def get(cls, name):
        data = bpy.data.scenes.get(name)

        if data is None:
            raise ValueError(
                f"Scene '{name}' does not exist."
            )

        return cls(data)

    @classmethod
    def all(cls):
        return [
            cls(data)
            for data in bpy.data.scenes
        ]

    # -------------------------
    # CREATION
    # -------------------------

    @classmethod
    def create(cls, name="Scene", activate=True):
        data = bpy.data.scenes.new(name)

        scene = cls(data)

        if activate:
            scene.activate()

        return scene

    # -------------------------
    # ACTIVATION
    # -------------------------

    def activate(self):
        window = bpy.context.window

        if window is None:
            raise RuntimeError(
                "No active window is available."
            )

        window.scene = self._data

        return self

    # -------------------------
    # NAMING
    # -------------------------

    def rename(self, name):
        if not name:
            raise ValueError("Scene name cannot be empty.")

        self._data.name = name

        return self

    # -------------------------
    # OBJECTS
    # -------------------------

    def add(self, mesh):
        if not hasattr(mesh, "draw"):
            raise TypeError("Expected a drawable primitive.")

        if mesh.is_deleted:
            raise ValueError("Cannot add a deleted primitive.")

        # Associate the mesh with this scene.
        mesh._scene = self

        self._primitives[id(mesh)] = mesh

        mesh.draw(self._draw_context)

        return mesh

    def remove(self, primitive):
        drawn = self._draw_context.unregister(primitive)

        self._primitives.pop(id(primitive), None)

        if hasattr(primitive, "_scene"):
            primitive._scene = None

        if drawn is None:
            return primitive

        if not isinstance(drawn, (list, tuple, set)):
            drawn = [drawn]

        for obj in drawn:
            if obj is not None and bpy.data.objects.get(obj.name) is obj:
                bpy.data.objects.remove(obj, do_unlink=True)

        return primitive

    def clear(self):
        for primitive in self._primitives.values():
            if hasattr(primitive, "_scene"):
                primitive._scene = None

        for obj in list(self._data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)

        self._draw_context.drawn.clear()
        self._primitives.clear()

        return self

    # -------------------------
    # PREPARATION
    # -------------------------

    @classmethod
    def prepare(cls, name="Scene"):
        data = bpy.data.scenes.get(name)

        if data is None:
            data = bpy.data.scenes.new(name)
        else:
            scene = cls(data)
            scene.clear()
            scene.activate()
            return scene

        scene = cls(data)
        scene.activate()

        return scene

    # -------------------------
    # REPRESENTATION
    # -------------------------

    def __len__(self):
        return len(self._data.objects)

    def __repr__(self):
        return (
            f"Scene("
            f"name='{self.name}', "
            f"objects={len(self)}, "
            f"auto_draw={self.auto_draw})"
        )
