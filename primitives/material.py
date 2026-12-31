class Material:

    def __init__(
        self,
        name,
        color=(0.8, 0.8, 0.8, 1.0),
        metallic=0.0,
        roughness=0.5,
        properties=None
    ):
        self.name = name
        self.color = tuple(color)
        self.metallic = metallic
        self.roughness = roughness
        self.properties = dict(properties or {})

    def __repr__(self):
        return f"Material({self.name!r})"
