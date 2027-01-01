"""A piecewise-linear spline."""

from __future__ import annotations

from .curve_ops import approximate_length, bounds
from .spline import Spline, _resolution, _sample_count
from .vector import (
    Vector3,
    add,
    lerp,
    magnitude,
    multiply,
    normalize,
    subtract,
    validate_parameter,
    as_vector3,
)


class Polyline(Spline):
    def __init__(self, points=(), *, closed=False):
        super().__init__(closed=closed)
        self._points = [as_vector3(point) for point in points]

    @property
    def points(self):
        return tuple(self._points)

    @property
    def count(self):
        return len(self._points)

    @property
    def segments(self):
        if len(self._points) < 2:
            return ()
        pairs = list(zip(self._points, self._points[1:]))
        if self.closed:
            pairs.append((self._points[-1], self._points[0]))
        return tuple(pairs)

    @property
    def length(self):
        return approximate_length(self._points, closed=self.closed)

    @property
    def bounds(self):
        return bounds(self._points)

    def evaluate(self, t):
        t = validate_parameter(t)
        if not self._points:
            raise ValueError("Cannot evaluate an empty Polyline")
        if len(self._points) == 1:
            return self._points[0]
        segments = len(self._points) if self.closed else len(self._points) - 1
        if t == 1 and not self.closed:
            return self._points[-1]
        scaled = t * segments
        index = min(int(scaled), segments - 1)
        local_t = scaled - index
        start = self._points[index]
        end = self._points[(index + 1) % len(self._points)]
        return lerp(start, end, local_t)

    def derivative(self, t):
        t = validate_parameter(t)
        segments = len(self._points) if self.closed else len(self._points) - 1
        if segments <= 0:
            raise ValueError("A Polyline needs at least two points for a tangent")
        if t == 1 and not self.closed:
            index = segments - 1
        else:
            index = min(int(t * segments), segments - 1)
        return multiply(
            subtract(
                self._points[(index + 1) % len(self._points)],
                self._points[index],
            ),
            segments,
        )

    def tangent(self, t):
        t = validate_parameter(t)
        if not self._points:
            raise ValueError("Cannot evaluate an empty Polyline")
        if self.length == 0:
            raise ValueError("A zero-length Polyline has no tangent")
        segments = len(self._points) if self.closed else len(self._points) - 1
        index = min(int(t * segments), segments - 1) if t < 1 else segments - 1
        for offset in range(segments):
            candidate = (index + offset) % segments
            start = self._points[candidate]
            end = self._points[(candidate + 1) % len(self._points)]
            direction = subtract(end, start)
            if magnitude(direction) > 1e-12:
                return normalize(direction)
        raise ValueError("A zero-length Polyline has no tangent")

    def sample(self, count):
        count = _sample_count(count)
        if not self._points:
            return ()
        if self.closed:
            return tuple(self.evaluate(index / count) for index in range(count))
        if count == 1:
            return (self._points[0],)
        return tuple(self.evaluate(index / (count - 1)) for index in range(count))

    def add_point(self, point):
        self._points.append(as_vector3(point))
        return self

    def insert_point(self, index, point):
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError("Point index must be an integer")
        self._points.insert(index, as_vector3(point))
        return self

    def remove_point(self, index):
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError("Point index must be an integer")
        return self._points.pop(index)

    def move_point(self, index, point):
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError("Point index must be an integer")
        self._points[index] = as_vector3(point)
        return self

    def reverse(self):
        self._points.reverse()
        return self

    def split(self, t):
        t = validate_parameter(t)
        if self.closed:
            raise ValueError("Splitting a closed Polyline requires two cut parameters")
        if len(self._points) < 2:
            raise ValueError("A Polyline needs at least two points to split")
        if t in (0, 1):
            raise ValueError("Split parameter must be strictly between zero and one")
        scaled = t * (len(self._points) - 1)
        index = min(int(scaled), len(self._points) - 2)
        point = lerp(self._points[index], self._points[index + 1], scaled - index)
        return (
            Polyline((*self._points[:index + 1], point)),
            Polyline((point, *self._points[index + 1:])),
        )

    def _control_points(self):
        return tuple(self._points)

    def _replace_control_points(self, points):
        self._points = [as_vector3(point) for point in points]

    def to_mesh(self, resolution=None, profile=None, caps=False, fill=False):
        from .conversion import spline_to_mesh

        if resolution is None:
            samples = tuple(self._points)
        else:
            samples = self.sample(_resolution(resolution))
        return spline_to_mesh(
            self,
            resolution=max(2, len(samples)),
            profile=profile,
            caps=caps,
            fill=fill,
            samples=samples,
        )

    def __repr__(self):
        return "Polyline(points={}, closed={})".format(
            len(self._points),
            self.closed,
        )
