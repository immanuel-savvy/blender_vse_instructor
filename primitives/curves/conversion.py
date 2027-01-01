"""Conversion from mathematical splines to the existing custom Mesh type."""

from __future__ import annotations

import math

from .curve_ops import (
    bridge_polygon_holes,
    contours_intersect,
    frame_from_tangent,
    parallel_transport_frames,
    point_in_polygon,
    polygon_area,
    _triangulate_bridged_polygon,
    triangulate_polygon,
)
from .polyline import Polyline
from .spline import _resolution
from .vector import (
    add,
    cross,
    dot,
    magnitude,
    multiply,
    normalize,
    subtract,
)


def spline_to_mesh(
    spline,
    *,
    resolution,
    profile=None,
    caps=False,
    fill=False,
    samples=None,
):
    if fill and profile is not None:
        raise ValueError("Filled planar conversion cannot also sweep a profile")
    if caps and profile is None:
        raise ValueError("End caps require a sweep profile")
    if fill:
        if not spline.closed:
            raise ValueError("fill=True requires a closed spline")
        return fill_contours_to_mesh(
            [(spline, samples or spline.sample(resolution))],
        )
    if profile is not None:
        return sweep_to_mesh(spline, profile, resolution, caps=caps)
    return wire_mesh([(spline, samples or spline.sample(resolution))])


def curve_to_mesh(
    splines,
    *,
    resolution=64,
    profile=None,
    caps=False,
    fill=False,
):
    resolution = _resolution(resolution)
    if fill and profile is not None:
        raise ValueError("Filled planar conversion cannot also sweep a profile")
    if caps and profile is None:
        raise ValueError("End caps require a sweep profile")
    if not splines:
        return _new_mesh()
    samples = [(spline, spline.sample(resolution)) for spline in splines]
    if fill:
        for spline, _points in samples:
            if not spline.closed:
                raise ValueError("fill=True requires every contour to be closed")
        return fill_contours_to_mesh(samples)
    if profile is None:
        return wire_mesh(samples)

    result = _new_mesh()
    for spline, _points in samples:
        result.merge(sweep_to_mesh(spline, profile, resolution, caps=caps))
    return result


def wire_mesh(spline_samples):
    mesh = _new_mesh()
    from ..edge import Edge
    from ..vertex import Vertex

    for spline, points in spline_samples:
        vertices = [Vertex(*point) for point in points]
        for vertex in vertices:
            mesh.add_vertex(vertex)
        for start, end in zip(vertices, vertices[1:]):
            mesh.add_edge(Edge(start, end))
        if spline.closed and len(vertices) > 1:
            mesh.add_edge(Edge(vertices[-1], vertices[0]))
    return mesh


def sweep_to_mesh(spline, profile, resolution, *, caps=False):
    if not isinstance(profile, Polyline) or not profile.closed:
        raise TypeError("Sweep profile must be a closed Polyline")
    profile_points = list(profile.points)
    if len(profile_points) > 1 and profile_points[0] == profile_points[-1]:
        profile_points.pop()
    if len(profile_points) < 3:
        raise ValueError("Sweep profile must contain at least three distinct points")
    if any(abs(point[2]) > 1e-8 for point in profile_points):
        raise ValueError("Sweep profile points must lie in the local XY plane")
    profile_2d = [(point[0], point[1]) for point in profile_points]
    cap_triangles = triangulate_polygon(profile_2d)

    path_points = spline.sample(resolution)
    if len(path_points) < 2:
        raise ValueError("A sweep path must contain at least two samples")
    parameters = [
        index / (resolution if spline.closed else resolution - 1)
        for index in range(len(path_points))
    ]
    tangents = [
        _stable_tangent(spline, parameter, index, path_points)
        for index, parameter in enumerate(parameters)
    ]
    frames = parallel_transport_frames(
        path_points,
        tangents,
        closed=spline.closed,
    )
    vertices = []
    for center, frame in zip(path_points, frames):
        vertices.append([
            add(
                center,
                add(
                    multiply(frame.normal, point[0]),
                    multiply(frame.binormal, point[1]),
                ),
            )
            for point in profile_points
        ])

    mesh = _new_mesh()
    from ..edge import Edge
    from ..face import Face
    from ..vertex import Vertex

    vertex_rows = [[Vertex(*point) for point in row] for row in vertices]
    edge_cache = {}

    def get_edge(start, end):
        key = frozenset((id(start), id(end)))
        if key not in edge_cache:
            edge_cache[key] = Edge(start, end)
        return edge_cache[key]

    def add_face(points):
        mesh.add_face(Face(*[
            get_edge(points[index], points[(index + 1) % len(points)])
            for index in range(len(points))
        ]))

    for row_index in range(len(vertex_rows)):
        following = (row_index + 1) % len(vertex_rows)
        if not spline.closed and following == 0:
            break
        for point_index in range(len(profile_points)):
            next_point = (point_index + 1) % len(profile_points)
            add_face((
                vertex_rows[row_index][point_index],
                vertex_rows[row_index][next_point],
                vertex_rows[following][next_point],
                vertex_rows[following][point_index],
            ))

    if caps and not spline.closed:
        for triangle in cap_triangles:
            add_face(tuple(vertex_rows[0][index] for index in reversed(triangle)))
            add_face(tuple(vertex_rows[-1][index] for index in triangle))
    return mesh


def fill_contours_to_mesh(contours, *, planarity_tolerance=1e-6):
    prepared = []
    for spline, points in contours:
        if not spline.closed:
            raise ValueError("Filled contours must be closed")
        points = list(points)
        if len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if len(points) < 3:
            raise ValueError("A filled contour requires at least three points")
        prepared.append(points)
    if not prepared:
        return _new_mesh()

    origin = prepared[0][0]
    normal = _polygon_normal(prepared[0])
    frame = frame_from_tangent(normal)
    projected = []
    scale = max(1.0, max(magnitude(subtract(point, origin)) for contour in prepared for point in contour))
    for contour in prepared:
        projected_contour = []
        for point in contour:
            distance = dot(subtract(point, origin), normal)
            if abs(distance) > planarity_tolerance * scale:
                raise ValueError(
                    "Filled contours must be planar within tolerance {}".format(
                        planarity_tolerance
                    )
                )
            delta = subtract(point, origin)
            projected_contour.append((
                dot(delta, frame.normal),
                dot(delta, frame.binormal),
            ))
        if abs(polygon_area(projected_contour)) <= 1e-10:
            raise ValueError("A filled contour must have non-zero area")
        triangulate_polygon(projected_contour)
        projected.append(projected_contour)

    for index, contour in enumerate(projected):
        for other in projected[index + 1:]:
            if contours_intersect(contour, other):
                raise ValueError("Filled contours may not intersect or touch")

    parents = [None] * len(projected)
    areas = [abs(polygon_area(contour)) for contour in projected]
    for index, contour in enumerate(projected):
        containers = [
            candidate
            for candidate, other in enumerate(projected)
            if candidate != index
            and areas[candidate] > areas[index]
            and point_in_polygon(contour[0], other) is True
        ]
        if containers:
            parents[index] = min(containers, key=lambda candidate: areas[candidate])

    depths = []
    for index in range(len(projected)):
        depth = 0
        parent = parents[index]
        visited = {index}
        while parent is not None:
            if parent in visited:
                raise ValueError("Filled contour containment is ambiguous")
            visited.add(parent)
            depth += 1
            parent = parents[parent]
        depths.append(depth)

    mesh = _new_mesh()
    from ..edge import Edge
    from ..face import Face
    from ..vertex import Vertex

    coordinate_vertices = {}
    edge_cache = {}

    def vertex_for(point):
        key = tuple(point)
        if key not in coordinate_vertices:
            coordinate_vertices[key] = Vertex(*point)
        return coordinate_vertices[key]

    def add_face(points):
        vertices = [vertex_for(point) for point in points]
        edges = []
        for index, start in enumerate(vertices):
            end = vertices[(index + 1) % len(vertices)]
            key = frozenset((id(start), id(end)))
            if key not in edge_cache:
                edge_cache[key] = Edge(start, end)
            edges.append(edge_cache[key])
        mesh.add_face(Face(*edges))

    for index, depth in enumerate(depths):
        if depth % 2:
            continue
        outer = list(projected[index])
        if polygon_area(outer) < 0:
            outer.reverse()
        holes = []
        for hole_index, hole_depth in enumerate(depths):
            if parents[hole_index] == index and hole_depth == depth + 1:
                hole = list(projected[hole_index])
                if polygon_area(hole) > 0:
                    hole.reverse()
                holes.append(hole)
        polygon = bridge_polygon_holes(outer, holes) if holes else outer
        triangles = (
            _triangulate_bridged_polygon(polygon)
            if holes
            else triangulate_polygon(polygon)
        )
        points_3d = [
            add(
                origin,
                add(
                    multiply(frame.normal, point[0]),
                    multiply(frame.binormal, point[1]),
                ),
            )
            for point in polygon
        ]
        for triangle in triangles:
            add_face(tuple(points_3d[vertex_index] for vertex_index in triangle))
    return mesh


def _stable_tangent(spline, parameter, index, points):
    try:
        return spline.tangent(parameter)
    except ValueError:
        if spline.closed:
            direction = subtract(
                points[(index + 1) % len(points)],
                points[index - 1],
            )
        elif index == 0:
            direction = subtract(points[1], points[0])
        elif index == len(points) - 1:
            direction = subtract(points[-1], points[-2])
        else:
            direction = subtract(points[index + 1], points[index - 1])
        return normalize(direction)


def _polygon_normal(points):
    normal = (0.0, 0.0, 0.0)
    for index, current in enumerate(points):
        following = points[(index + 1) % len(points)]
        normal = add(normal, cross(current, following))
    if magnitude(normal) <= 1e-12:
        raise ValueError("A filled contour must have a non-zero plane normal")
    return normalize(normal)


def _new_mesh():
    from ..mesh import Mesh

    return Mesh()
