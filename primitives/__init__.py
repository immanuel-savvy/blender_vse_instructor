"""Blender geometry primitives and topology classes."""

from .curves import Bezier, Curve, Nurbs, Polyline

try:
    import bpy
except ModuleNotFoundError:
    __all__ = ["Bezier", "Curve", "Nurbs", "Polyline"]
else:
    from .capsule import Capsule
    from .cone import Cone
    from .cube import Cube
    from .cylinder import Cylinder
    from .draw import Draw, DrawContext
    from .edge import Edge
    from .edge_loop import EdgeLoop
    from .face import Face
    from .frustum import Frustum
    from .geometry_ops import Geometry, GeometryOp
    from .material import Material
    from .mesh import Mesh
    from .plane import Plane
    from .pyramid import Pyramid
    from .scene import Scene
    from .spacial_ordering import SpatialOrdering
    from .sphere import Sphere
    from .torus import Torus
    from .transform import Transform
    from .tube import Tube
    from .vertex import Vertex

    __all__ = [
        "Bezier", "Capsule", "Cone", "Cube", "Curve", "Cylinder", "Draw",
        "DrawContext", "Edge", "EdgeLoop", "Face", "Frustum", "Geometry",
        "GeometryOp", "Material", "Mesh", "Nurbs", "Plane", "Polyline",
        "Pyramid", "Scene", "SpatialOrdering", "Sphere", "Torus",
        "Transform", "Tube", "Vertex",
    ]
