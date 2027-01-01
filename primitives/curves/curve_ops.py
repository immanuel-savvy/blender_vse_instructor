"""Shared numerical operations for spline geometry."""

from __future__ import annotations

import math

from .curve_frame import CurveFrame
from .vector import (
    Vector3,
    add,
    cross,
    dot,
    magnitude,
    multiply,
    normalize,
    rotate_about_axis,
    subtract,
)


def approximate_length(points, *, closed=False) -> float:
    points = tuple(points)
    if len(points) < 2:
        return 0.0
    pairs = zip(points, points[1:])
    length = sum(magnitude(subtract(end, start)) for start, end in pairs)
    if closed:
        length += magnitude(subtract(points[0], points[-1]))
    return length


def bounds(points):
    points = tuple(points)
    if not points:
        return None
    return (
        tuple(min(point[axis] for point in points) for axis in range(3)),
        tuple(max(point[axis] for point in points) for axis in range(3)),
    )


def _initial_normal(tangent: Vector3) -> Vector3:
    axis = min(
        ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        key=lambda candidate: abs(dot(candidate, tangent)),
    )
    return normalize(subtract(axis, multiply(tangent, dot(axis, tangent))))


def parallel_transport_frames(points, tangents, *, closed=False):
    points = tuple(points)
    tangents = tuple(normalize(tangent) for tangent in tangents)
    if len(points) != len(tangents):
        raise ValueError("Each sampled curve point requires one tangent")
    if not points:
        return ()

    first_tangent = tangents[0]
    normal = _initial_normal(first_tangent)
    frames = [CurveFrame(
        first_tangent,
        normal,
        normalize(cross(first_tangent, normal)),
    )]

    for tangent in tangents[1:]:
        previous = frames[-1]
        rotation_axis = cross(previous.tangent, tangent)
        axis_length = magnitude(rotation_axis)
        alignment = max(-1.0, min(1.0, dot(previous.tangent, tangent)))
        if axis_length > 1e-12:
            transported = rotate_about_axis(
                previous.normal,
                multiply(rotation_axis, 1 / axis_length),
                math.atan2(axis_length, alignment),
            )
        elif alignment < 0:
            transported = rotate_about_axis(
                previous.normal,
                previous.normal,
                math.pi,
            )
        else:
            transported = previous.normal

        transported = normalize(
            subtract(transported, multiply(tangent, dot(transported, tangent)))
        )
        frames.append(CurveFrame(
            tangent,
            transported,
            normalize(cross(tangent, transported)),
        ))

    if closed and len(frames) > 2:
        last_normal = frames[-1].normal
        first_normal = frames[0].normal
        angle = math.atan2(
            dot(cross(last_normal, first_normal), first_tangent),
            dot(last_normal, first_normal),
        )
        adjusted = []
        denominator = len(frames)
        for index, frame in enumerate(frames):
            corrected = rotate_about_axis(
                frame.normal,
                frame.tangent,
                angle * index / denominator,
            )
            adjusted.append(CurveFrame(
                frame.tangent,
                normalize(corrected),
                normalize(cross(frame.tangent, corrected)),
            ))
        frames = adjusted

    return tuple(frames)


def frame_from_tangent(tangent: Vector3) -> CurveFrame:
    tangent = normalize(tangent)
    normal = _initial_normal(tangent)
    return CurveFrame(tangent, normal, normalize(cross(tangent, normal)))


def triangulate_polygon(points, *, tolerance=1e-10):
    """Triangulate a simple 2D polygon with ear clipping."""
    return _triangulate_polygon(points, tolerance, check_intersections=True)


def _triangulate_bridged_polygon(points, *, tolerance=1e-10):
    return _triangulate_polygon(points, tolerance, check_intersections=False)


def _triangulate_polygon(points, tolerance, *, check_intersections):
    points = tuple((float(point[0]), float(point[1])) for point in points)
    if len(points) < 3:
        raise ValueError("A filled contour requires at least three points")

    area = sum(
        points[index][0] * points[(index + 1) % len(points)][1]
        - points[(index + 1) % len(points)][0] * points[index][1]
        for index in range(len(points))
    ) / 2
    if abs(area) <= tolerance:
        raise ValueError("A filled contour must have non-zero area")
    if check_intersections and _polygon_self_intersects(points, tolerance):
        raise ValueError("A filled contour cannot self-intersect")

    vertices = list(range(len(points)))
    if area < 0:
        vertices.reverse()
    triangles = []

    def orientation(a, b, c):
        return (
            (b[0] - a[0]) * (c[1] - a[1])
            - (b[1] - a[1]) * (c[0] - a[0])
        )

    def inside(point, a, b, c):
        first = orientation(a, b, point)
        second = orientation(b, c, point)
        third = orientation(c, a, point)
        return (
            first >= -tolerance
            and second >= -tolerance
            and third >= -tolerance
        )

    while len(vertices) > 3:
        ear_found = False
        for offset, current in enumerate(vertices):
            previous = vertices[offset - 1]
            following = vertices[(offset + 1) % len(vertices)]
            a, b, c = points[previous], points[current], points[following]
            if orientation(a, b, c) <= tolerance:
                continue
            if any(
                inside(points[candidate], a, b, c)
                and all(
                    math.dist(points[candidate], corner) > tolerance
                    for corner in (a, b, c)
                )
                for candidate in vertices
                if candidate not in (previous, current, following)
            ):
                continue
            triangles.append((previous, current, following))
            del vertices[offset]
            ear_found = True
            break
        if not ear_found:
            raise ValueError("The contour is self-intersecting or cannot be triangulated")

    triangles.append(tuple(vertices))
    return tuple(triangles)


def polygon_area(points):
    return sum(
        points[index][0] * points[(index + 1) % len(points)][1]
        - points[(index + 1) % len(points)][0] * points[index][1]
        for index in range(len(points))
    ) / 2


def _polygon_self_intersects(points, tolerance):
    count = len(points)
    for index, current in enumerate(points):
        previous = points[index - 1]
        following = points[(index + 1) % count]
        incoming = (current[0] - previous[0], current[1] - previous[1])
        outgoing = (following[0] - current[0], following[1] - current[1])
        if (
            math.hypot(*incoming) <= tolerance
            or math.hypot(*outgoing) <= tolerance
        ):
            return True
        if (
            abs(incoming[0] * outgoing[1] - incoming[1] * outgoing[0])
            <= tolerance
            and incoming[0] * outgoing[0] + incoming[1] * outgoing[1]
            < -tolerance
        ):
            return True

    for first_index, first in enumerate(points):
        second = points[(first_index + 1) % count]
        for other_index in range(first_index + 1, count):
            if (
                other_index == first_index
                or other_index == (first_index + 1) % count
                or first_index == (other_index + 1) % count
            ):
                continue
            third = points[other_index]
            fourth = points[(other_index + 1) % count]
            if _segments_intersect_or_touch(
                first,
                second,
                third,
                fourth,
                tolerance,
            ):
                return True
    return False


def _segments_intersect_or_touch(a, b, c, d, tolerance):
    def orientation(first, second, third):
        return (
            (second[0] - first[0]) * (third[1] - first[1])
            - (second[1] - first[1]) * (third[0] - first[0])
        )

    def on_segment(first, second, point):
        return (
            min(first[0], second[0]) - tolerance
            <= point[0]
            <= max(first[0], second[0]) + tolerance
            and min(first[1], second[1]) - tolerance
            <= point[1]
            <= max(first[1], second[1]) + tolerance
        )

    first = orientation(a, b, c)
    second = orientation(a, b, d)
    third = orientation(c, d, a)
    fourth = orientation(c, d, b)
    if first * second < -tolerance and third * fourth < -tolerance:
        return True
    return (
        abs(first) <= tolerance and on_segment(a, b, c)
        or abs(second) <= tolerance and on_segment(a, b, d)
        or abs(third) <= tolerance and on_segment(c, d, a)
        or abs(fourth) <= tolerance and on_segment(c, d, b)
    )


def point_in_polygon(point, polygon, *, tolerance=1e-10):
    inside = False
    x, y = point
    for index, start in enumerate(polygon):
        end = polygon[(index + 1) % len(polygon)]
        cross_value = (
            (x - start[0]) * (end[1] - start[1])
            - (y - start[1]) * (end[0] - start[0])
        )
        if (
            abs(cross_value) <= tolerance
            and min(start[0], end[0]) - tolerance <= x <= max(start[0], end[0]) + tolerance
            and min(start[1], end[1]) - tolerance <= y <= max(start[1], end[1]) + tolerance
        ):
            return None
        if (start[1] > y) != (end[1] > y):
            intersection_x = (
                (end[0] - start[0]) * (y - start[1])
                / (end[1] - start[1])
                + start[0]
            )
            if x < intersection_x:
                inside = not inside
    return inside


def contours_intersect(left, right, *, tolerance=1e-10):
    def orientation(a, b, c):
        return (
            (b[0] - a[0]) * (c[1] - a[1])
            - (b[1] - a[1]) * (c[0] - a[0])
        )

    def on_segment(a, b, point):
        return (
            min(a[0], b[0]) - tolerance <= point[0] <= max(a[0], b[0]) + tolerance
            and min(a[1], b[1]) - tolerance <= point[1] <= max(a[1], b[1]) + tolerance
        )

    for index, a in enumerate(left):
        b = left[(index + 1) % len(left)]
        for other_index, c in enumerate(right):
            d = right[(other_index + 1) % len(right)]
            first = orientation(a, b, c)
            second = orientation(a, b, d)
            third = orientation(c, d, a)
            fourth = orientation(c, d, b)
            if (
                first * second < -tolerance
                and third * fourth < -tolerance
            ):
                return True
            if (
                abs(first) <= tolerance and on_segment(a, b, c)
                or abs(second) <= tolerance and on_segment(a, b, d)
                or abs(third) <= tolerance and on_segment(c, d, a)
                or abs(fourth) <= tolerance and on_segment(c, d, b)
            ):
                return True
    return False


def bridge_polygon_holes(outer, holes, *, tolerance=1e-10):
    """Join simple clockwise holes to one counter-clockwise outer contour."""
    polygon = list(outer)
    remaining = sorted(
        (list(hole) for hole in holes),
        key=lambda hole: max(point[0] for point in hole),
        reverse=True,
    )
    all_boundaries = [polygon, *remaining]

    for hole in remaining:
        hole_index = max(
            range(len(hole)),
            key=lambda index: (hole[index][0], -hole[index][1]),
        )
        hole_point = hole[hole_index]
        candidates = []
        for outer_index, outer_point in enumerate(polygon):
            if not _bridge_is_visible(
                hole_point,
                outer_point,
                all_boundaries,
                polygon,
                hole,
                tolerance,
            ):
                continue
            distance = (
                (hole_point[0] - outer_point[0]) ** 2
                + (hole_point[1] - outer_point[1]) ** 2
            )
            candidates.append((distance, outer_index))
        if not candidates:
            raise ValueError("Could not connect a fill hole to its outer contour")
        _distance, outer_index = min(candidates)
        rotated_hole = hole[hole_index:] + hole[:hole_index + 1]
        polygon = (
            polygon[:outer_index + 1]
            + rotated_hole
            + [polygon[outer_index]]
            + polygon[outer_index + 1:]
        )
        all_boundaries = [polygon, *[item for item in remaining if item is not hole]]
    return polygon


def _bridge_is_visible(
    start,
    end,
    boundaries,
    outer,
    hole,
    tolerance,
):
    midpoint = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    if point_in_polygon(midpoint, outer, tolerance=tolerance) is not True:
        return False
    if any(
        point_in_polygon(midpoint, boundary, tolerance=tolerance) is True
        for boundary in boundaries
        if boundary is not outer
    ):
        return False
    for boundary in boundaries:
        for index, first in enumerate(boundary):
            second = boundary[(index + 1) % len(boundary)]
            if (
                first in (start, end)
                or second in (start, end)
            ):
                continue
            if _segments_intersect(start, end, first, second, tolerance):
                return False
    return True


def _segments_intersect(a, b, c, d, tolerance):
    def orientation(first, second, third):
        return (
            (second[0] - first[0]) * (third[1] - first[1])
            - (second[1] - first[1]) * (third[0] - first[0])
        )

    return (
        orientation(a, b, c) * orientation(a, b, d) < -tolerance
        and orientation(c, d, a) * orientation(c, d, b) < -tolerance
    )
