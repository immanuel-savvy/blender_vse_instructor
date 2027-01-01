"""Local orthonormal frame along a curve."""

from dataclasses import dataclass

from .vector import Vector3


@dataclass(frozen=True)
class CurveFrame:
    tangent: Vector3
    normal: Vector3
    binormal: Vector3
