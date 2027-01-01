"""Common Blender-independent spline interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .curve_frame import CurveFrame
from .curve_ops import approximate_length, bounds, frame_from_tangent, parallel_transport_frames
from .vector import transform_point, validate_parameter


class Spline(ABC):
    def __init__(self, *, closed=False):
        self._closed = bool(closed)

    @property
    def closed(self):
        return self._closed

    @closed.setter
    def closed(self, value):
        self._closed = bool(value)

    @property
    @abstractmethod
    def points(self):
        raise NotImplementedError

    @property
    def length(self):
        return approximate_length(
            self.sample(129),
            closed=self.closed,
        )

    @property
    def bounds(self):
        return bounds(self.sample(129))

    @abstractmethod
    def evaluate(self, t):
        raise NotImplementedError

    @abstractmethod
    def derivative(self, t):
        raise NotImplementedError

    def tangent(self, t):
        from .vector import magnitude, normalize, subtract

        parameter = validate_parameter(t)
        try:
            derivative = self.derivative(parameter)
            if magnitude(derivative) > 1e-12:
                return normalize(derivative)
        except ValueError:
            pass

        delta = 1e-5
        left = max(0.0, parameter - delta)
        right = min(1.0, parameter + delta)
        if self.closed and left == right:
            left, right = max(0.0, parameter - delta), min(1.0, parameter + delta)
        direction = subtract(self.evaluate(right), self.evaluate(left))
        if magnitude(direction) <= 1e-12:
            raise ValueError("A zero-length spline has no tangent")
        return normalize(direction)

    def sample(self, count):
        count = _sample_count(count)
        if count < 2:
            raise ValueError("Sampling an open spline requires at least two points")
        end = count if self.closed else count - 1
        divisor = count if self.closed else count - 1
        return tuple(self.evaluate(index / divisor) for index in range(end))

    def evaluate_by_distance(self, distance):
        try:
            distance = float(distance)
        except (TypeError, ValueError) as error:
            raise TypeError("Distance must be a finite number") from error
        if not 0 <= distance <= self.length:
            raise ValueError("Distance must be between zero and the spline length")
        if distance == 0:
            return self.evaluate(0)
        if distance == self.length:
            return self.evaluate(0 if self.closed else 1)
        return _evaluate_by_distance(self, distance)

    def evaluate_by_ratio(self, ratio):
        ratio = validate_parameter(ratio)
        return self.evaluate_by_distance(self.length * ratio)

    def normal(self, t):
        return self.frame(t).normal

    def frame(self, t) -> CurveFrame:
        parameter = validate_parameter(t)
        count = max(16, int(parameter * 64) + 1)
        if parameter == 0:
            return frame_from_tangent(self.tangent(0))
        parameters = [parameter * index / (count - 1) for index in range(count)]
        points = [self.evaluate(value) for value in parameters]
        tangents = [self.tangent(value) for value in parameters]
        return parallel_transport_frames(points, tangents)[-1]

    def to_polyline(self, resolution=64):
        from .polyline import Polyline

        return Polyline(self.sample(_resolution(resolution)), closed=self.closed)

    def to_mesh(self, resolution=64, profile=None, caps=False, fill=False):
        from .conversion import spline_to_mesh

        return spline_to_mesh(
            self,
            resolution=_resolution(resolution),
            profile=profile,
            caps=caps,
            fill=fill,
        )

    def transform(self, matrix):
        self._replace_control_points(
            tuple(transform_point(point, matrix) for point in self._control_points())
        )
        return self

    def _evaluate_by_distance(self, distance):
        return _evaluate_by_distance(self, distance)

    @abstractmethod
    def _control_points(self):
        raise NotImplementedError

    @abstractmethod
    def _replace_control_points(self, points):
        raise NotImplementedError

    @abstractmethod
    def reverse(self):
        raise NotImplementedError

    @abstractmethod
    def split(self, t):
        raise NotImplementedError

    def subdivide(self, t):
        return self.split(t)


def _sample_count(count):
    if isinstance(count, bool) or not isinstance(count, int):
        raise TypeError("Sample count must be an integer")
    if count < 1:
        raise ValueError("Sample count must be positive")
    return count


def _resolution(resolution):
    resolution = _sample_count(resolution)
    if resolution < 2:
        raise ValueError("Resolution must be at least two")
    return resolution


def _evaluate_by_distance(spline, distance):
    sample_count = max(129, min(2049, int(spline.length * 16) + 129))
    divisor = sample_count if spline.closed else sample_count - 1
    count = sample_count if spline.closed else sample_count
    samples = [
        (index / divisor, spline.evaluate(index / divisor))
        for index in range(count)
    ]
    previous_t, previous = samples[0]
    traversed = 0.0
    for current_t, current in samples[1:]:
        from .vector import magnitude, subtract

        segment = magnitude(subtract(current, previous))
        if traversed + segment >= distance:
            fraction = 0.0 if segment == 0 else (distance - traversed) / segment
            return spline.evaluate(previous_t + (current_t - previous_t) * fraction)
        traversed += segment
        previous_t, previous = current_t, current
    if spline.closed and samples:
        from .vector import magnitude, subtract

        segment = magnitude(subtract(samples[0][1], previous))
        if traversed + segment >= distance:
            fraction = 0.0 if segment == 0 else (distance - traversed) / segment
            return spline.evaluate(previous_t + (1 - previous_t) * fraction)
    return spline.evaluate(1)
