"""Small Blender-independent 3D vector helpers for curve calculations."""

from __future__ import annotations

import math
from typing import Tuple


Vector3 = Tuple[float, float, float]


def as_vector3(value) -> Vector3:
    if hasattr(value, "location"):
        value = value.location
    if isinstance(value, dict):
        value = (value["x"], value["y"], value["z"])
    elif all(hasattr(value, axis) for axis in ("x", "y", "z")):
        value = (value.x, value.y, value.z)
    try:
        result = tuple(float(component) for component in value)
    except (TypeError, ValueError) as error:
        raise TypeError("A curve point must contain three numeric coordinates") from error
    if len(result) != 3 or not all(math.isfinite(component) for component in result):
        raise ValueError("A curve point must contain three finite coordinates")
    return result


def add(left: Vector3, right: Vector3) -> Vector3:
    return tuple(a + b for a, b in zip(left, right))


def subtract(left: Vector3, right: Vector3) -> Vector3:
    return tuple(a - b for a, b in zip(left, right))


def multiply(vector: Vector3, scalar: float) -> Vector3:
    return tuple(component * scalar for component in vector)


def dot(left: Vector3, right: Vector3) -> float:
    return sum(a * b for a, b in zip(left, right))


def cross(left: Vector3, right: Vector3) -> Vector3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def magnitude(vector: Vector3) -> float:
    return math.sqrt(dot(vector, vector))


def normalize(vector: Vector3, *, tolerance=1e-12) -> Vector3:
    length = magnitude(vector)
    if length <= tolerance:
        raise ValueError("Cannot normalize a zero-length vector")
    return multiply(vector, 1 / length)


def lerp(start: Vector3, end: Vector3, amount: float) -> Vector3:
    return add(start, multiply(subtract(end, start), amount))


def rotate_about_axis(vector: Vector3, axis: Vector3, angle: float) -> Vector3:
    axis = normalize(axis)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return add(
        add(multiply(vector, cosine), multiply(cross(axis, vector), sine)),
        multiply(axis, dot(axis, vector) * (1 - cosine)),
    )


def transform_point(point: Vector3, matrix) -> Vector3:
    try:
        rows = tuple(tuple(float(value) for value in row) for row in matrix)
    except (TypeError, ValueError) as error:
        raise TypeError("A transform matrix must be a numeric 4 by 4 matrix") from error
    if len(rows) != 4 or any(len(row) != 4 for row in rows):
        raise ValueError("A transform matrix must be a numeric 4 by 4 matrix")
    if not all(math.isfinite(value) for row in rows for value in row):
        raise ValueError("A transform matrix must contain finite values")
    x, y, z = point
    transformed = tuple(
        row[0] * x + row[1] * y + row[2] * z + row[3]
        for row in rows[:3]
    )
    w = (
        rows[3][0] * x
        + rows[3][1] * y
        + rows[3][2] * z
        + rows[3][3]
    )
    if abs(w) <= 1e-12:
        raise ValueError("The transform maps a point to an invalid homogeneous coordinate")
    return tuple(component / w for component in transformed)


def validate_parameter(value: float) -> float:
    try:
        parameter = float(value)
    except (TypeError, ValueError) as error:
        raise TypeError("Curve parameter must be a finite number in [0, 1]") from error
    if not math.isfinite(parameter) or not 0 <= parameter <= 1:
        raise ValueError("Curve parameter must be in [0, 1]")
    return parameter
