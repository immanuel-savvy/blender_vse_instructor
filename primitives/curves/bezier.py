"""Polynomial Bezier splines with exact De Casteljau subdivision."""

from __future__ import annotations

from .curve_ops import approximate_length, bounds
from .polyline import Polyline
from .spline import Spline, _sample_count
from .vector import (
    Vector3,
    add,
    as_vector3,
    lerp,
    multiply,
    validate_parameter,
)


def _infer_degree(point_count, closed):
    candidates = {2: 1, 3: 2, 4: 3}
    if point_count in candidates:
        return candidates[point_count]
    if (point_count - 1) % 3 == 0:
        return 3
    if closed and point_count % 3 == 0:
        return 3
    raise ValueError(
        "Specify degree for a multi-segment Bezier control-point sequence"
    )


def _evaluate_controls(points, t):
    work = list(points)
    while len(work) > 1:
        work = [lerp(work[index], work[index + 1], t) for index in range(len(work) - 1)]
    return work[0]


def _split_controls(points, t):
    rows = [list(points)]
    while len(rows[-1]) > 1:
        prior = rows[-1]
        rows.append([
            lerp(prior[index], prior[index + 1], t)
            for index in range(len(prior) - 1)
        ])
    return (
        tuple(row[0] for row in rows),
        tuple(row[-1] for row in reversed(rows)),
    )


class Bezier(Spline):
    def __init__(self, points, *, degree=None, closed=False):
        point_values = tuple(as_vector3(point) for point in points)
        if degree is None:
            degree = _infer_degree(len(point_values), bool(closed))
        if isinstance(degree, bool) or not isinstance(degree, int) or degree < 1:
            raise ValueError("Bezier degree must be a positive integer")
        if closed:
            if len(point_values) < degree + 1 or len(point_values) % degree:
                raise ValueError(
                    "A closed Bezier requires a positive multiple of degree control points"
                )
        elif len(point_values) < degree + 1 or (len(point_values) - 1) % degree:
            raise ValueError(
                "An open Bezier requires 1 + n * degree control points"
            )
        super().__init__(closed=closed)
        self._points = list(point_values)
        self._degree = degree

    @property
    def points(self):
        return tuple(self._points)

    @property
    def degree(self):
        return self._degree

    @property
    def closed(self):
        return self._closed

    @closed.setter
    def closed(self, value):
        value = bool(value)
        count = len(self._points)
        valid = (
            count >= self.degree + 1
            and (
                count % self.degree == 0
                if value
                else (count - 1) % self.degree == 0
            )
        )
        if not valid:
            raise ValueError(
                "Control-point count is incompatible with the requested closure"
            )
        self._closed = value

    @property
    def segments(self):
        return tuple(self._segment_controls(index) for index in range(self.segment_count))

    @property
    def segment_count(self):
        if self.closed:
            return len(self._points) // self.degree
        return (len(self._points) - 1) // self.degree

    @property
    def start(self):
        return self._points[0]

    @property
    def end(self):
        return self._points[0] if self.closed else self._points[-1]

    @property
    def length(self):
        samples = self.sample(257)
        return approximate_length(samples, closed=self.closed)

    @property
    def bounds(self):
        return bounds(self.sample(257))

    def _segment_controls(self, index):
        start = index * self.degree
        if self.closed:
            return tuple(
                self._points[(start + offset) % len(self._points)]
                for offset in range(self.degree + 1)
            )
        return tuple(self._points[start:start + self.degree + 1])

    def evaluate(self, t):
        t = validate_parameter(t)
        if self.closed and t == 1:
            t = 0
        segment_count = self.segment_count
        scaled = t * segment_count
        index = min(int(scaled), segment_count - 1)
        local_t = 1.0 if t == 1 else scaled - index
        return _evaluate_controls(self._segment_controls(index), local_t)

    def derivative(self, t):
        t = validate_parameter(t)
        if self.closed and t == 1:
            t = 0
        segment_count = self.segment_count
        scaled = t * segment_count
        index = min(int(scaled), segment_count - 1)
        local_t = 1.0 if t == 1 else scaled - index
        controls = self._segment_controls(index)
        derivative_points = tuple(
            multiply(
                tuple(end - start for start, end in zip(left, right)),
                self.degree,
            )
            for left, right in zip(controls, controls[1:])
        )
        return multiply(_evaluate_controls(derivative_points, local_t), segment_count)

    def sample(self, count):
        count = _sample_count(count)
        if self.closed:
            return tuple(self.evaluate(index / count) for index in range(count))
        if count == 1:
            return (self.start,)
        return tuple(self.evaluate(index / (count - 1)) for index in range(count))

    def reverse(self):
        controls = [
            tuple(reversed(segment))
            for segment in reversed(self.segments)
        ]
        points = list(controls[0])
        for segment in controls[1:]:
            points.extend(segment[1:])
        if self.closed:
            points.pop()
        self._points = points
        return self

    def split(self, t):
        t = validate_parameter(t)
        if self.closed:
            raise ValueError("Splitting a closed Bezier requires two cut parameters")
        if t in (0, 1):
            raise ValueError("Split parameter must be strictly between zero and one")
        scaled = t * self.segment_count
        index = min(int(scaled), self.segment_count - 1)
        local_t = scaled - index
        if local_t == 0:
            return (
                Bezier(
                    _join_segments(self.segments[:index], self.degree),
                    degree=self.degree,
                ),
                Bezier(
                    _join_segments(self.segments[index:], self.degree),
                    degree=self.degree,
                ),
            )
        left_segment, right_segment = _split_controls(
            self._segment_controls(index),
            local_t,
        )
        left_segments = [*self.segments[:index], left_segment]
        right_segments = [right_segment, *self.segments[index + 1:]]
        return (
            Bezier(_join_segments(left_segments, self.degree), degree=self.degree),
            Bezier(_join_segments(right_segments, self.degree), degree=self.degree),
        )

    def subdivide(self, t):
        return self.split(t)

    def to_polyline(self, resolution=64):
        return Polyline(self.sample(_sample_count(resolution)), closed=self.closed)

    def _control_points(self):
        return tuple(self._points)

    def _replace_control_points(self, points):
        values = [as_vector3(point) for point in points]
        if len(values) != len(self._points):
            raise ValueError("A Bezier transform must preserve its control-point count")
        self._points = values

    def __repr__(self):
        return "Bezier(degree={}, segments={}, closed={})".format(
            self.degree,
            self.segment_count,
            self.closed,
        )


def _join_segments(segments, degree):
    points = list(segments[0])
    for segment in segments[1:]:
        points.extend(segment[1:])
    return points
